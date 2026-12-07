# Optional engine-level Unicode script filtering — contribution package

This package proposes an **optional, configurable, engine-level Unicode script
filter** for [Pennyroyal](https://github.com/jpezzulli/sglang-rtxpro6000)
(SGLang-derived runtime for the NVIDIA RTX PRO 6000). It documents and ships a
mechanism that has been **running in production since 2026-12-06** on
Pennyroyal 3.2.0 serving Qwen3.8-Flash-Next NVFP4.

**Purpose:** stop a model that answers in one language from spontaneously
inserting characters of unrelated writing systems (e.g. Chinese/Cyrillic words
inside Greek answers). It is **not** a security boundary, a translation
limiter, or a fix for foreign-language *words* written in the Latin alphabet.

**Related work / inspiration:** the excellent
[yi-sudo/qwen4-langfix](https://github.com/yi-sudo/qwen4-langfix) addresses the
same symptom family for Qwen4 with a language-conditional logit correction
derived from the model's hidden state. This package takes a **different,
complementary approach** (tokenizer-derived hard exclusion list, no neural
probe, no per-model fit) and is not a port or copy of it. Both projects are
Apache-2.0.

## What is in this package

| Path | Content |
|---|---|
| `README.md` | this file |
| `GITHUB_DISCUSSION.md` | the complete text prepared for the upstream discussion |
| `FEATURE_PROPOSAL.md` | the feature proposal (scope, guarantees, non-goals) |
| `TECHNICAL_DESIGN.md` | how the current patch works, measured in production |
| `BENCHMARKS.md` | the publishable results table and how to read it |
| `KNOWN_LIMITATIONS.md` | everything the mechanism does NOT do, including the rejected v2 and the two-sided verification finding |
| `PRIVACY_REVIEW.md` | what was removed/sanitized before publication |
| `UPSTREAM_INTEGRATION.md` | how this could become a native, optional Pennyroyal feature |
| `LICENSE_REVIEW.md` | licensing analysis of every shipped artifact |
| `implementation/` | the working mechanism (hook, loader, id-list builder, id list) |
| `tests/` | regression tests (execution status is stated per file) |
| `benchmarks/` | sanitized aggregate results + measurement methodology |
| `OWNER_REVIEW.md` | operator-internal review notes (not part of the public material) |

## The mechanism in one paragraph

A `.pth` site-packages entry installs an import hook in every engine Python
process. When `sglang.srt.sampling.sampling_batch_info` is imported, the hook
patches the module **in memory only** (the image and the files on disk are
never modified): three lines inside `SamplingBatchInfo.from_schedule_batch`
are replaced so that the existing per-row `logit_bias` tensor is created by a
single vectorized scatter of −10000 onto a tokenizer-derived exclusion list
(103,330 of 248,044 ids for Qwen3.8-Flash-Next). Everything downstream —
batch filtering/merging, the sampling kernels, and the NEXTN speculative
verify path — consumes that tensor unchanged, which is why the filter is
invisible to speculative decoding. Per request, `custom_params={"script_ban":
false}` opts out. If the patch ever fails to apply (upstream code moved), the
engine **starts anyway** (fail-open) and logs a loud warning.

Delivering the same exclusion as a client-side `logit_bias` dict (~100K keys)
is the obvious alternative and is **strongly discouraged**: the upstream code
materializes that dict with one GPU write per key, which we measured as a
~800 ms scheduler stall for every concurrent stream (max inter-token gap
816 ms vs 27 ms). The engine-level patch has no such cost.

## Execution status of the shipped tests

| Test | Status | Evidence |
|---|---|---|
| `tests/test_hook_in_container.py` | VERIFIED (executed 2026-12-06) | 4 modes (on/off/noanchor/noids) PASS in a GPU-less container of the production image, incl. a spawned scheduler child |
| `tests/test_unicode_coverage.py` | VERIFIED (executed 2026-12-06) | two-sided check: ban list == tokenizer-derived rebuild (103,330); all allowed coverage classes representable (0 missing) |
| `tests/test_byte_sequences.py` | VERIFIED (executed 2026-12-06) | reproduces 281 allowed partial-byte tokens, 4,237 reachable banned codepoints, the four documented byte paths |
| `tests/test_mixed_requests.py` | VERIFIED (executed 2026-12-06, live engine) | 3/3 filtered, 3/3 opt-out exact, mixed batch |
| `tests/synthetic_greek_tests.json` | fixture only — not executed as a battery | synthetic equivalents of the private battery prompts |

## Reproduce

```bash
# offline (CPU, no engine): needs tokenizer.json of the public checkpoint
python3 tests/test_unicode_coverage.py tokenizer.json implementation/script_ban_ids.json
python3 tests/test_byte_sequences.py   tokenizer.json implementation/script_ban_ids.json

# rebuild the id list from the tokenizer (must reproduce the shipped file exactly)
python3 implementation/build_script_ban_ids.py tokenizer.json /tmp/ids.json

# with a running engine (OpenAI-compatible endpoint)
python3 tests/test_mixed_requests.py http://127.0.0.1:8002/v1 qwen3.8-27b
```

## Authors / availability

Operated and authored by Vasilis Fotopoulos, Greece.
We are available to contribute code and tests upstream — the design discussion
for a native, model-agnostic integration is in `UPSTREAM_INTEGRATION.md`.
