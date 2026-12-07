# Text for the GitHub discussion — feature proposal to jpezzulli/sglang-rtxpro6000

> Ready-to-paste text (English). Post as the discussion body or as the first
> comment under the existing Discussion #216. Category: **Ideas**.
> Title: **Feature proposal: Optional engine-level Unicode script filtering for Flash-Next — production-tested on Pennyroyal 3.2.0**

---

Hi John,

First of all, thank you for your excellent work on Pennyroyal — we run
Flash-Next NVFP4 on a single RTX PRO 6000 Blackwell 96 GB in a production
accounting and tax-advisory environment in Greece, and the runtime has been
rock-solid for us.

We would like to propose an optional, engine-level Unicode script filtering
feature, and to share the production measurements behind it.

## The problem

On Qwen3.8-Flash-Next, Greek answers from long-context sessions kept picking
up words from unrelated writing systems — «την相应 άδεια», «χρειается». Across
3,494 Greek answers from our production history we measured CJK characters in
39.2 % of answers, Cyrillic in 4.6 %, Arabic 1.2 %, Kana 0.8 %, Thai 0.4 % —
while 0 of 7,394 user messages contained those scripts. The rate grows with
prompt and answer length.

We first studied the community's qwen4-langfix effort, which we greatly
admire — it correctly identifies the same symptom family and provides a
language-conditional correction derived from the hidden state. For our
deployment it was not directly usable (the probe expects a different hidden
dimension, and refitting requires a capture server we cannot fit on a
96 GB card alongside production), and we needed a harder guarantee: our
office writes Greek and Latin, and nothing else.

## What we built instead

A tokenizer-derived **hard exclusion list** applied at the sampling layer,
with no model modification at all:

- the id list is built from `tokenizer.json` at deploy time (Han/Kana/
  Hangul, Cyrillic, Arabic, Hebrew, Thai, Indic, and the long tail of
  Asian/African scripts; Greek, Latin, digits, math, currency, emoji kept) —
  103,330 of 248,044 vocabulary ids for Qwen3.8-Flash-Next;
- it is applied by filling the **existing per-row
  `SamplingBatchInfo.logit_bias` tensor** with a single vectorized scatter
  (logit penalty −10000) — so batch filter/merge and the **native NEXTN
  verify path** consume it unchanged;
- per-request opt-out via `custom_params: {"script_ban": false}`;
- no weight changes, no fine-tuning, no neural probe, no new checkpoint, no
  Docker image modification;
- fail-open by design with explicit startup diagnostics;
- the patch is applied in memory by an import hook, so it survives upgrades
  or fails loudly.

An important implementation finding: delivering the same ban as a
**client-side `logit_bias` dict** (~100K keys) stalls the scheduler for
every concurrent stream — we measured a max inter-token gap of **816 ms vs
27 ms** (~800 ms stall), because the current code materializes the dict with
one GPU write per key. The engine-level scatter has no measurable cost.

## Production validation (Pennyroyal 3.2.0, RTX PRO 6000, NVFP4, native NEXTN)

| Test | Result |
|---|---|
| Normal Greek responses without CJK/Cyrillic leakage | 328/328 |
| Controlled 67K-context responses | 0/64 leakage |
| Same prompt set before the patch | 8/32 CJK |
| Greek quality battery | 44/44 |
| Exact name reproduction | 100/100 |
| Gateway API contract | 23/23 |
| OCR functional regression | 28/28 |
| Greek median decode, before / after | 207.6 / 207.3 tok/s |
| MTP acceptance, OFF / ON | 24.90 % / 25.06 % |
| Shared KV pool | 1,153,600 tokens, unchanged |
| Mixed ON/OFF requests in one batch | PASS |
| Production errors / restarts during acceptance | 0 |

The acceptance suite ran under five concurrent streams alongside a live
production workload. Caveats, which we want to state plainly: these tests
are not a universal proof of zero degradation; organic and synthetic leak
rates are not directly equivalent; the OCR tests are functional regression
tests, not character-accuracy benchmarks; a large-scale organic
re-measurement is pending; and HiCache ON/OFF was not compared.

## Known limitations (the honest part)

- Foreign-language **words** in Latin script («έχειAlready») are untouched —
  that is a different problem.
- The ban is not complete at the byte level: 4,237 banned codepoints stay
  reachable through 281 allowed partial-byte tokens; an adversarial prompt
  reproduced one live (U+20EA0, CJK Ext B).
- JSON `\uXXXX` escapes, HTML entities and percent-encoding can represent
  banned characters as pure ASCII — not closable at token level.
- It is not a security boundary; a client `logit_bias` entry for a banned
  id wins.
- The filter also applies to the reasoning stream (deliberately); we
  measured no regression, but a theoretical effect cannot be excluded.
- Banning the partial-byte tokens too (our "v2") closes the byte holes
  statically (0 reachable) but destroys legitimate coverage — polytonic
  Greek, Latin diacritics, combining marks, math operators, currency
  symbols, emoji and all ZWJ sequences become unrepresentable. We rejected
  it. The lesson we'd like to share: a ban list must be verified
  **two-sided** — banned scripts unreachable AND allowed coverage intact.

## What we propose upstream

An optional, off-by-default, configurable engine-level script filter (design
sketch in the attached material): tokenizer-derived ids with fingerprint
validation, one-time index tensor, vectorized per-row application,
per-request opt-out, mixed-policy batches, native NEXTN, explicit
diagnostics, config validation, documented precedence with client
`logit_bias`, and the two offline regression tests in CI. Because the ids
are derived from the loaded tokenizer, the design is model-agnostic — we
present future-model support (e.g. Qwen4-Flash) as a design goal, not a
verified feature: it has been tested on exactly one model so far.

We are not claiming our implementation is superior in general — it suits a
specific, strict production requirement (an office that only writes Greek
and Latin). It is complementary to approaches like qwen4-langfix, which
preserve most languages with a soft, language-conditional correction.

We are available to contribute code and tests as a pull request, adapted to
your conventions — naming, configuration keys and placement are yours to
decide. Full material (design docs, benchmarks, the four regression tests,
the sanitized code) is attached to this discussion.

Thank you for Pennyroyal — and for considering this.

Vasilis Fotopoulos
Greece

---

*Notes to the poster (delete before publishing):*
- *The raw benchmark data contains private office material and stays with us;
  the attached `sanitized_results.json` is the public aggregate.*
- *Signature is personal (no company name) per the operator's decision.*
