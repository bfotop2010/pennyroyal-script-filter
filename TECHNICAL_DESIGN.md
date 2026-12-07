# Technical design — how the production patch works

This document describes the mechanism that is **running in production today**
on Pennyroyal 3.2.0 (Qwen3.8-Flash-Next NVFP4, RTX PRO 6000). It is not the
proposed upstream architecture (that is `UPSTREAM_INTEGRATION.md`); it is the
working reference implementation the proposal is based on.

## 1. Policy: which tokens are banned

`implementation/build_script_ban_ids.py` derives the exclusion list **from the
tokenizer** (`tokenizer.json`), with zero model knowledge:

1. Every vocabulary token whose decoded text contains a letter of a
   non-Greek, non-Latin writing system is banned:
   - explicit Unicode ranges: Han (incl. CJK Extension B), Kana, Hangul
     (+Jamo), CJK punctuation/fullwidth forms, Cyrillic (+supplement),
     Arabic (+presentation forms), Hebrew, Thai, Devanagari/Bengali block;
   - name-based families for the long tail (Armenian, Georgian, Ethiopic,
     Tibetan, Khmer, Lao, Myanmar, Sinhala, Tamil, Telugu, Kannada,
     Malayalam, Gujarati, Gurmukhi, Oriya, Syriac, Cherokee, Canadian
     aboriginal, Runic, Yi, Bopomofo, Tifinagh, Javanese, Balinese,
     Sundanese, …).
2. Byte-fallback tokens (invalid UTF-8 on their own) are banned **only if
   they carry a lead byte of those ranges** (0xD0–0xD4, 0xD6–0xDB, 0xE0,
   0xE3–0xED).

Everything else is kept: Greek (basic and Extended/polytonic), Latin with
diacritics, digits, punctuation, symbols, emoji, ZWJ sequences, and special
tokens. For Qwen3.8-Flash-Next this yields **103,330 of 248,044 ids**.

The list is regenerable: `build_script_ban_ids.py tokenizer.json out.json`
reproduces the shipped list **byte-identically** (asserted by
`tests/test_unicode_coverage.py`). When a future model ships a different
tokenizer, the list is rebuilt from *its* tokenizer — no hardcoded vocabulary
IDs, no model assumptions.

## 2. Delivery: in-memory patch of the sampling batch info

The image and every file inside it stay untouched. The operator bind-mounts
three read-only files (standard container bind mounts):

```
zz_office_script_ban.pth          -> <venv>/site-packages/zz_office_script_ban.pth
office_script_ban_hook.py         -> <venv>/site-packages/office_script_ban_hook.py
script_ban_ids.json               -> /opt/pennyroyal/configs/office/script_ban_ids.json
```

and sets one environment variable pointing at the id file. The `.pth` runs at
**every** Python interpreter start of the engine (server process and the
spawned scheduler subprocess alike), and — only when the env var is set —
installs a meta-path import finder. When
`sglang.srt.sampling.sampling_batch_info` is first imported, the finder reads
the real file, applies a **pure-text patch** to it, compiles and executes the
patched source in memory, and primes `linecache` so tracebacks show the
patched text.

The patch is deliberately tiny and surgical. In v3.2.0 the upstream code is
(lines 135–141 of `sglang/srt/sampling/sampling_batch_info.py`):

```python
logit_bias = None
if any(r.sampling_params.logit_bias is not None for r in reqs):
    logit_bias = torch.zeros(len(reqs), vocab_size, device=device)
    for i, r in enumerate(reqs):
        if r.sampling_params.logit_bias is not None:
            for key, value in r.sampling_params.logit_bias.items():
                logit_bias[i, int(key)] = value
```

The patch replaces those three lines (keeping the rest of the file — and
therefore every other line number — identical) with a call that first
computes the set of rows to filter (all rows except those whose request
carries `custom_params={"script_ban": false}`), then creates the tensor and
applies the ban with **one vectorized indexed assignment**:

```python
lb[torch.tensor(rows)[:, None], ban_index[None, :]] = -10000.0
```

The ban tensor lives inside the existing `SamplingBatchInfo.logit_bias`
dataflow. It is therefore applied by:
- the ordinary sampling path (the logits processor adds the bias before
  sampling), **and**
- the NEXTN speculative **verification** path (`eagle_utils.eagle_sample`),
  which consumes the same batch info — this is why MTP acceptance is
  unaffected (measured: 24.90 % → 25.06 %, noise),
- batch filtering and merging of `SamplingBatchInfo` objects require no
  changes, because they already carry the tensor around.

Transient cost: the ban tensor is `batch × vocab_size` floats, created only
when the batch contains a filtered row — ≤ ~1 MB × batch size × (draft+1),
bounded and tiny next to the KV pool.

## 3. Why not a client-side `logit_bias`?

The upstream materialization loop (shown above) performs **one scalar GPU
write per bias key, in Python**. A ~100K-key dict therefore stalls the
scheduler for every concurrent stream. Measured in a pre-deployment canary:
**max inter-token gap 816 ms vs 27 ms** (~800 ms stall for all streams).
With the engine-level patch the same ban costs one tensor fill and one
scatter — no measurable decode impact (Greek battery median 207.6 → 207.3
tok/s, −0.1 %).

This measured comparison is the single strongest argument for doing script
filtering **inside the engine** rather than through the API surface.

## 4. Operability: fail-open, diagnostics, opt-out, upgrades

- **Fail-open by design.** If the upstream anchors are gone (upgrade moved the
  code), or the id file is missing/unreadable, the engine **still starts** —
  it loads the unpatched module and writes
  `[office-script-ban] WARNING NOT APPLIED …` to stderr. Availability always
  wins over the filter.
- **Startup diagnostics.** On success every engine process logs
  `[office-script-ban] ON: 103330 token ids …` and
  `[office-script-ban] applied to sglang.srt.sampling.sampling_batch_info`.
  A post-cutover probe (7 checks: tool call, XML leak, TTFT, Greek answer,
  image OCR, /version, script ban with positive control) fails loudly when
  the filter is expected but absent.
- **Per-request opt-out.** `custom_params={"script_ban": false}` disables the
  filter for that request only (the operator's gateway passes it through).
  Verified live in a mixed batch: 3 ON + 3 OFF requests, zero
  cross-contamination, OFF arm reproduces the requested foreign text exactly.
- **Global off.** Unset the env var + recreate the container.
- **Upgrades.** The hook re-applies itself to whatever sampling_batch_info the
  new image ships. Only three things can require maintenance: the anchor
  moved (re-port two short strings), the venv Python version changed (update
  two bind targets), the tokenizer changed (rebuild the id list). A
  GPU-less container of the production image validates all four patch modes
  (`test_hook_in_container.py`) before any deployment.
- **Upgrade safety net.** A static "not applied" state is also caught by the
  post-cutover probe's script-ban check.

## 5. Rejected earlier designs (lessons)

1. **Whole-file bind mount of a pre-patched module.** Rejected before deploy:
   it silently goes stale on upstream upgrades (the bind shadows the new
   code), and the image path was not writable by the operator uid. The import
   hook removes both problems: the patch is applied to whatever source the
   image actually ships, in memory.
2. **v2: ban all partial-byte tokens** (closes the byte-level holes, see
   `KNOWN_LIMITATIONS.md`). Statically it achieved "0 reachable banned
   codepoints", but the one-sided verification hid the cost: it made most of
   Greek Extended, Latin diacritics, combining marks, math, currency, emoji
   and every ZWJ sequence unrepresentable. **NO-GO.** The finding that a ban
   list must be verified two-sided (banned scripts unreachable AND allowed
   coverage intact) is, we believe, the most reusable lesson of this work.
