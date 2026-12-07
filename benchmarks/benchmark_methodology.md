# Benchmark methodology — Unicode script filtering on Pennyroyal 3.2.0

All numbers in this package were measured on **2026-12-06 EET** against a live
production deployment. This document records the conditions, the measurement
method, and — explicitly — what the measurements do **not** prove.

## 1. Environment

| Item | Value |
|---|---|
| GPU | NVIDIA RTX PRO 6000 Blackwell, 96 GB, SM120, single card (TP1) |
| Model | Qwen3.8-Flash-Next, NVFP4 (public checkpoint) |
| Runtime | Pennyroyal 3.2.0 (`ghcr.io/jpezzulli/sglang-rtxpro6000:v3.2.0`) |
| Speculative decoding | native NEXTN (EAGLE) MTP, enabled throughout |
| Context limit | 524,288 tokens |
| KV pool | 1,153,600 tokens (auto-sized, `mem_fraction_static=0.981`), identical before and after the patch |
| Access path | OpenAI-compatible endpoint behind the operator's gateway (door); direct native `/generate` for the MTP acceptance arms |
| Deployment time | patch live from 10:08:32 EET (engine recreate 10:03:47 → READY 10:08:32) |

## 2. Test conditions

- **Concurrency:** acceptance suite ran as **5 concurrent streams**.
- **Production load:** a long-running document-processing batch was
  running on the same deployment throughout the suite (10:43–16:00+ EET); the
  engine reported **0 errors and 0 restarts** during the window.
- **Gate suite** (post-deploy, 10:08–10:16 EET): post-cutover checks 7/7,
  Open WebUI extras 5/5, Greek battery n=44, tool suite, strict-thinking suite,
  door contract 23/23, end-to-end leak A/B.
- **Acceptance suite** (11:02–11:16 EET): 5-stream run of the existing prompt
  sets (see `sanitized_results.json`).

## 3. What each number means

| Measurement | Method | Interpretation |
|---|---|---|
| Greek median decode 207.6 → 207.3 tok/s | same 44-prompt Greek battery, single stream, decode-only tok/s per answer, median across answers; before (≈09:02) vs after (≈10:09) the patch | −0.1 %; indistinguishable from run-to-run noise |
| MTP acceptance 24.90 / 25.06 / 23.95 / 24.23 % | native `/generate`, per-request `meta_info` counters, two measurement passes with the filter ON and OFF | pass-2 drift affects both arms equally; no draft-rejection penalty from the ban |
| 8/32 → 0/32 CJK | 16 private long-context (≈67K-token) prompts ×2, presence penalty 1.5; pre-patch vs patched engine, same prompts, no client logit_bias | the controlled, like-for-like evidence for the leak reduction |
| 328/328 | union of all normal-Greek answer sets on the patched engine (see `sanitized_results.json`) | zero CJK/Cyrillic in ordinary Greek use |
| OCR 28/28 | curated fixture classes + real corpus PDFs through the OCR pipeline | **functional regression** — pipeline health and Greek fidelity; NOT a character-level accuracy benchmark |
| KV pool 1,153,600 | `max_total_num_tokens` at boot, identical configuration before/after | the patch adds no KV cost |
| ~800 ms stall (816 vs 27 ms max gap) | pre-deployment canary that delivered the same ban as a ~100K-key client-side `logit_bias` dict | motivation for the engine-level design; not a measurement of the shipped patch (the patch adds no such stall) |

## 4. Explicit caveats (please read before quoting)

1. **These tests are not a universal proof of zero quality degradation.** They
   are a targeted, time-bounded acceptance suite. They cover the operator's
   workload classes; other workloads (code, poetry, other languages) were not
   tested.
2. **Organic and synthetic measurements are not directly equivalent.** The
   organic leak rate (39.2 % CJK pre-patch on production UI history) was
   reproduced only partially by synthetic long-context prompts (8/32). A
   large-scale organic re-measurement on the patched engine was **pending** at
   publication time.
3. **The OCR results are functional regression tests**, not character-level
   accuracy benchmarks. Character-level accuracy would require 100–200 random
   PDFs per source.
4. **HiCache ON/OFF comparison was not performed** (excluded by the operator).
   All measurements were taken with the deployment's standard cache settings.
5. **The ban is not a security boundary.** It measurably changes token
   probabilities; it does not guarantee that no banned character can ever be
   emitted (see `KNOWN_LIMITATIONS.md`: byte-level residual paths, encoding
   bypasses, client `logit_bias` precedence).
6. **Throughput numbers depend on concurrency and batch width.** The 5-stream
   acceptance run (median 108 tok/s per stream, including prefill) is not
   comparable to the single-stream decode-only battery (207 tok/s). Both are
   reported; neither is "the" speed of the engine.
7. **Raw data retention.** Raw runs contain private office material and are
   retained internally only. `sanitized_results.json` is the public aggregate.

## 5. Reproduction

- Rebuild the ban list: `python3 ../implementation/build_script_ban_ids.py <tokenizer.json> out.json`
  and compare with the shipped `implementation/script_ban_ids.json` (must be identical).
- Offline (no GPU, no engine): `test_unicode_coverage.py` and `test_byte_sequences.py`
  reproduce every static number in `sanitized_results.json`.
- With a running engine: `test_mixed_requests.py` exercises the ON/OFF arms and
  mixed-batch isolation; `test_hook_in_container.py` validates the patch itself
  in a GPU-less container of the image.
- The long-context leak A/B and the quality battery require a private prompt
  set; the synthetic equivalent is provided in `tests/synthetic_greek_tests.json`
  (not length-matched to the 67K-context condition).
