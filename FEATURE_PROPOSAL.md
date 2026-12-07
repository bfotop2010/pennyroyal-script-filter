# Feature proposal — Optional engine-level Unicode script filtering for Pennyroyal

**Status:** production-tested on Pennyroyal 3.2.0 since 2026-12-06 ·
**Target:** Flash-Next (and, by design, any future tokenizer) ·
**Default:** OFF when not configured · **Nature:** quality-of-output control,
not a security boundary.

## Problem

Models served with a long context occasionally mix unrelated writing systems
into an answer: a Greek answer acquires a Chinese word (`«την相应 άδεια»`), a
Russian answer a Cyrillic–Latin hybrid (`«χρειается»`). Measured on our
production history (3,494 Greek answers, Qwen3.8-Flash-Next via Pennyroyal):
CJK characters in **39.2 %** of answers, Cyrillic 4.6 %, Arabic 1.2 %, Kana
0.8 %, Thai 0.4 % — while **0 of 7,394 user messages** contained those
scripts (users were not asking for them). The rate rises with prompt length
(32–128K: 35 % → 128–262K: 50 %) and answer length (>15K chars: 66 %).

The same symptom family is reported across the Qwen4 line and is the subject
of the [qwen4-langfix](https://github.com/yi-sudo/qwen4-langfix) project,
which we studied first and which we acknowledge as the inspiration for
attacking the problem — although the implementation here is different (see
"Relation to other work" in `UPSTREAM_INTEGRATION.md`).

## Proposal

Add an **optional, configurable, engine-level Unicode script filter** to
Pennyroyal:

- a tokenizer-derived exclusion list (built at startup, fingerprint-keyed,
  no hardcoded vocabulary IDs),
- applied as a single vectorized scatter into the existing per-row
  `SamplingBatchInfo.logit_bias` tensor,
- per-request opt-out, mixed-policy batches supported,
- native NEXTN compatibility (the verify path consumes the same tensor),
- disabled by default, fail-open at startup, loud diagnostics,
- clear precedence with client-provided `logit_bias`,
- regression tests that verify **both directions** (banned scripts
  unreachable, allowed coverage intact).

## What we have already proven in production

A reference implementation of exactly this mechanism has been running on our
Pennyroyal 3.2.0 deployment since 2026-12-06 (see `TECHNICAL_DESIGN.md` for
the mechanism and `BENCHMARKS.md` for the measurements). Headline results
under concurrent production load:

| Test | Result |
|---|---|
| Normal Greek responses without CJK/Cyrillic leakage | 328/328 |
| Controlled 67K-context responses | 0/64 leakage (pre-patch: 8/32) |
| Greek quality battery | 44/44 |
| Exact name reproduction | 100/100 |
| Gateway API contract | 23/23 |
| OCR functional regression | 28/28 |
| Greek median decode, before / after | 207.6 / 207.3 tok/s |
| MTP acceptance, OFF / ON | 24.90 % / 25.06 % |
| Shared KV pool | 1,153,600 tokens, unchanged |
| Mixed ON/OFF requests in one batch | PASS |
| Production errors / restarts during acceptance | 0 / 0 |

And one negative result we consider equally important: delivering the same
exclusion as a ~100K-key client-side `logit_bias` dict stalls the scheduler
~800 ms for all streams (max inter-token gap 816 ms vs 27 ms) — the reason
this belongs inside the engine.

## Non-goals and honest limits

- It does **not** fix foreign-language words in the Latin alphabet
  (`«έχειAlready»`).
- It is **not** complete at the byte level: 4,237 banned codepoints remain
  reachable via 281 allowed partial-byte tokens; an adversarial prompt
  reproduced one live (U+20EA0). Closing that hole at token level destroys
  legitimate coverage (rejected v2 — see `KNOWN_LIMITATIONS.md` §8); the
  correct layer is an optional output-side monitor.
- It is **not** a security boundary; a client `logit_bias` for a banned id
  wins.
- It applies to the reasoning stream too (intentionally) — no regression
  measured, but a theoretical effect cannot be excluded.
- Organic at-scale re-measurement and HiCache ON/OFF comparison are pending.

## What we ask of the maintainer

Feedback on the design direction (see `UPSTREAM_INTEGRATION.md` for the
open questions). If the direction is acceptable, we are happy to contribute
the code and tests as a pull request, adapted to upstream conventions —
naming, configuration keys and placement are entirely yours to decide.

Vasilis Fotopoulos
Greece
