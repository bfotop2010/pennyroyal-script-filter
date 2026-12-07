# Upstream integration proposal — native, optional Unicode script filtering

The current implementation (§`TECHNICAL_DESIGN.md`) is deliberately external:
an operator-side import hook with no upstream changes. It proved the concept
in production, but it is not where this feature should live long-term. This
document sketches how the same capability could become a **native, optional,
off-by-default** part of Pennyroyal. It is a design proposal for discussion —
**naming, placement and configuration keys are the maintainer's call**; none
of the names below are prescriptions.

## 1. Design goals

1. **Disabled by default.** A vanilla Pennyroyal launch behaves exactly as
   today. Zero cost when off (no tensor, no config parsing, no log noise).
2. **Configurable Unicode script exclusion policy.** The operator selects
   which script families to exclude (e.g. "all non-Greek-non-Latin", or a
   named set: cjk, cyrillic, arabic, …). The shipped policy is a
   starting point, not a law.
3. **Tokenizer-derived ID generation.** The exclusion id list is computed at
   engine startup from the loaded tokenizer (same logic as
   `build_script_ban_ids.py`), cached to a file or memory. **No hardcoded
   vocabulary IDs anywhere** — the same code path serves Qwen3.8-Flash-Next
   today and any future tokenizer (Qwen4-Flash, others) tomorrow.
4. **Tokenizer fingerprint validation.** The cache is keyed by a hash of the
   tokenizer (e.g. SHA-256 over the sorted vocab or the tokenizer.json bytes);
   a fingerprint mismatch silently rebuilds. This prevents the classic
   failure of a stale id list surviving a model change.
5. **Efficient per-row mask application.** Materialize the ban as a
   `[vocab_size]` index tensor **once** at startup; per batch, apply with a
   single vectorized scatter into the existing per-row `logit_bias` tensor —
   never a Python loop, never one write per key. (This is the measured core
   of the design; see the ~800 ms client-side stall comparison in
   `BENCHMARKS.md`.)
6. **Per-request enable/disable.** A request parameter (the existing
   `custom_params` channel, or an explicit request field) opts out; the
   engine default applies otherwise.
7. **Concurrent mixed-policy requests.** Requests with and without the filter
   coexist in one batch with no cross-contamination — already proven by the
   reference implementation (the filter is per-row by construction).
8. **Native NEXTN integration.** The filter rides the existing batch-info
   tensor, so the speculative verify path consumes it with no extra code.
   The acceptance measurements (no draft-rejection change) come for free in
   a native implementation.
9. **Explicit startup diagnostics.** One clear log line: policy, id count,
   tokenizer fingerprint, applied/not-applied, and the opt-out parameter
   name.
10. **Config validation at boot.** Unknown script names, an unreadable
    policy file, or a malformed id cache must fail **open** (filter off +
    warning), never fail the engine start — matching the reference
    implementation's availability-first behavior.
11. **Clear precedence rules with client-provided `logit_bias`.** Define and
    document the interaction: our reference implementation lets a
    client-provided bias for a banned id win (we never override the client).
    A native implementation should pick the rule explicitly and document it —
    either client-wins (safest for API compatibility) or a merge policy.
12. **Regression tests.** The two offline tests shipped here
    (`test_unicode_coverage.py`, `test_byte_sequences.py`) are
    tokenizer-only, engine-free, and cheap — ideal for CI. They should run
    on every tokenizer change. The **two-sided** property (banned scripts
    unreachable AND allowed coverage intact) is the acceptance criterion;
    do not regress to one-sided checks (see `KNOWN_LIMITATIONS.md` §8).

## 2. Suggested shape (illustrative only)

```
server config:
  unicode_script_filter:
    enabled: false                       # off by default
    policy: builtin:non-greek-non-latin  # or a named set / user file
    id_cache: auto                       # derived + fingerprint-keyed
    penalty: -10000.0
    log: true

request:
  custom_params: {"unicode_script_filter": false}   # per-request opt-out
```

The startup flow would be: load tokenizer → fingerprint → build/load id
list → build the device index tensor once → patch the existing
`logit_bias` creation path (natively, not via an import hook) → log the
policy. Per batch, rows are selected by the request flag and the scatter is
applied when any selected row exists (zero cost otherwise).

## 3. Model-agnosticism: a design goal, not a claim

Because the id list is derived from the loaded tokenizer and the application
path is the generic `logit_bias` tensor, the mechanism is architecturally
model-agnostic. It has been **tested on exactly one model**
(Qwen3.8-Flash-Next NVFP4). We explicitly present support for future models
(Qwen4-Flash, other vocabularies) as a **design goal**, not a verified
feature: a different tokenizer changes the id list; a different sampling
stack changes the patch point; both are handled by design but neither has
been exercised.

## 4. What upstream does NOT need to decide (open questions for discussion)

- **Policy granularity.** Whole-script families (our current policy) vs
  per-script toggles vs allow-lists. Our production policy is coarse on
  purpose; a native feature could start coarse and stay coarse.
- **Placement.** Sampling layer (our choice, benefits MTP verify) vs
  detokenizer/output layer (would also catch byte/encoding residuals, at
  the cost of touching every output path and losing the MTP property).
  Our recommendation: sampling layer for the token ban; a **separate,
  optional output-layer monitor** for the byte/encoding residuals — the two
  layers have different failure models and should not be fused.
- **Whether the policy should also cover the reasoning stream.** We do it
  (leaks occur there too) and measure no regression; an upstream default
  could be answer-only with an option.

## 5. Relationship to qwen4-langfix

[yi-sudo/qwen4-langfix](https://github.com/yi-sudo/qwen4-langfix) solves a
wider problem (language-conditional correction from the model's hidden
state, 24 languages, soft penalty) at the cost of a per-model fit and a
hidden-state probe. A tokenizer-derived hard exclusion list is cruder but
has no probe, no fit, no per-model artifact, and — in our measurements —
removes the script leakage entirely for the configured policy while
preserving every allowed coverage class. The two approaches are
**complementary**, not competing: a hard script filter for operators who
know they never emit certain scripts, and a language-conditional correction
for those who need most languages available. An upstream Pennyroyal could,
in principle, host both behind one configuration surface; that is for the
maintainer to judge.
