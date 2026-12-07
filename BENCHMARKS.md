# Publishable benchmarks — verified results

Every number below was re-verified on 2026-12-06 against primary production
artifacts (engine logs, gate logs, acceptance reports, static analyses) —
not from memory or summaries. The full methodology, conditions and caveats
are in `benchmarks/benchmark_methodology.md`; the aggregate machine-readable
form is `benchmarks/sanitized_results.json`.

## Environment (all measurements)

- **GPU:** NVIDIA RTX PRO 6000 Blackwell, 96 GB, SM120, TP1
- **Model:** Qwen3.8-Flash-Next, NVFP4 (public checkpoint)
- **Runtime:** Pennyroyal **v3.2.0** (2026-12-04 release),
  `ghcr.io/jpezzulli/sglang-rtxpro6000:v3.2.0`
- **Speculative decoding:** native NEXTN, enabled in all runs
- **Test concurrency:** 5 concurrent streams
- **Concurrent production workload:** document-processing batch on the same
  deployment
- **Deployment:** filter live 2026-12-06 10:08:32 EET; recreate
  10:03:47 → READY 10:08:32 (4′45″)

## Results

| Test | Verified result |
|---|---|
| Normal Greek responses without CJK/Cyrillic leakage | **328/328** |
| Controlled 67K context | **0/64 leakage** |
| Pre-patch controlled leakage (same set) | **8/32 (25 %)** |
| Greek quality battery | **44/44** |
| Exact name reproduction | **100/100** |
| Gateway API contract | **23/23** |
| OCR functional regression | **28/28** |
| Greek median decode before | **207.6 tok/s** |
| Greek median decode after | **207.3 tok/s** (−0.1 %) |
| MTP acceptance OFF | **24.90 %** |
| MTP acceptance ON | **25.06 %** |
| MTP second-pass OFF | **23.95 %** |
| MTP second-pass ON | **24.23 %** |
| Shared KV pool | **1,153,600 tokens, unchanged** |
| Mixed ON/OFF requests in one batch | **PASS** |
| Production errors / restarts during acceptance | **0 / 0** |

### Composition of the headline numbers (so they can be audited)

- **328** = Greek battery 44 + 67K leak set ×1 16 + ×3 48 + OWUI single-turn
  sample 109 + leak-repro set 46 + MTP arms 32 + mixed-batch ON arm 3 +
  hard reasoning 10 + polytonic 10 + names 10. 0 empty answers; every
  `finish_reason=length` case was a deliberate token cap.
- **64** = the 16 private 67K-context prompts ×1 and ×3. Same set pre-patch:
  8/32 CJK at presence penalty 1.5 (×2 runs).
- **MTP arms** measured on the native `/generate` endpoint via per-request
  `meta_info` (accept rate, accept length, correct/proposed counts), two
  passes; pass-2 drift (≈0.9 pt) affects ON and OFF equally.
- **KV pool** from the boot log (`max_total_num_tokens=1153600`), identical
  configuration before and after the patch.
- **Client-side reference point (pre-deployment canary):** the same ban
  delivered as a ~100K-key `logit_bias` dict produced a **~800 ms scheduler
  stall for all streams** (max inter-token gap 816 ms vs 27 ms). The shipped
  engine-level patch shows no such stall (see decode rows above).

## Static (offline, engine-free) measurements — reproduced by shipped tests

| Quantity | Value | Test |
|---|---|---|
| Vocabulary size | 248,044 | `test_unicode_coverage.py` |
| Banned ids (shipped list == tokenizer-derived rebuild) | 103,330 | `test_unicode_coverage.py` |
| Allowed ids | 144,714 | `test_byte_sequences.py` |
| Allowed partial-byte tokens | 281 | `test_byte_sequences.py` |
| Banned codepoints reachable via allowed tokens | 4,237 (DD 48 · E1 256 · EF 1696 · F0 2237) | `test_byte_sequences.py` |
| Allowed coverage classes unrepresentable | **0** (12 classes + ZWJ 10/10 + phrases) | `test_unicode_coverage.py` |

## What these tests are NOT (required reading)

1. **Not a universal proof of zero quality degradation** — a targeted,
   time-bounded acceptance suite over our workload classes.
2. **Organic ≠ synthetic** — the organic 39.2 % CJK rate (production UI
   history, n=3,494) vs the synthetic 8/32 (67K-context prompts) are not
   directly comparable; the organic post-patch re-measurement was pending.
3. **OCR 28/28 is a functional regression test**, not a character-level
   accuracy benchmark (that needs 100–200 random PDFs per source).
4. **HiCache ON/OFF was not compared** (excluded by the operator).
5. **Throughput rows are context-bound** — single-stream decode-only battery
   (207 tok/s) vs 5-stream acceptance (median 108 tok/s incl. prefill) are
   different quantities; both reported, neither is "the" speed.
