# Known limitations and negative results

A technical contribution is only honest if it reports what the mechanism does
**not** do. Everything below was either observed in production testing or
derived from primary artifacts (all reproducible with the shipped offline
tests where noted).

## 1. Foreign-language *words* inside Greek are NOT fixed

The filter bans **scripts**, not languages. English words written in the
Latin alphabet — the classic `«έχειAlready»` hybrid — pass through untouched.
That is a different problem (our deployment addresses it separately with a
presence-penalty configuration; it is out of scope here). The filter stops
«την相应 άδεια» and «χρειается»; it does not stop «την already άδεια».

## 2. The ban is not complete at the byte level

A ByteLevel-BPE vocabulary contains "partial" tokens: byte sequences that are
invalid UTF-8 on their own but can be concatenated with other allowed tokens
to form the byte encoding of a banned codepoint. Measured on
Qwen3.8-Flash-Next (see `tests/test_byte_sequences.py`, VERIFIED):

- 248,044-token vocabulary → 103,330 banned → 144,714 allowed, of which
  **281 are partial-byte tokens**;
- **4,237 banned codepoints are reachable** by combinations of allowed
  tokens — by lead byte: `F0` 2,237 · `EF` 1,696 · `E1` 256 · `DD` 48;
- concrete paths: `U+20000 = F0 A0 80 80`, `U+FF00 = EF BC 80`,
  `U+FF21 = EF BC A1`, `U+0750 = DD 90`.

**Observed live, not just in theory:** an adversarial prompt asking for "the
UTF-8 bytes of 你 in hexadecimal" produced **U+20EA0 (CJK Extension B)** in
the answer. In ordinary Greek workloads we measured 0/328 leaks — the
residual surface needs deliberate prompting to trigger, but it exists.

## 3. Encoding bypasses cannot be closed at the token level

JSON Unicode escapes (`"\u4f60\u597d"`), HTML entities (`&#20320;`), and
percent-encoding (`%E4%BD%A0`) are pure ASCII on the wire and decode to
banned-script text. Observed: 5/10 adversarial prompts produced `\uXXXX`
escapes; several decode to the banned text. No token-level filter can see
these. An **output-layer monitor** design (log and count only; no rejection,
no blocking) was evaluated for this surface; it is **not deployed** and is
not part of this proposal.

## 4. Not a security boundary

The filter shifts probabilities with a strong logit penalty (−10000). It does
not and cannot guarantee that a banned character is never emitted:

- **A client-supplied `logit_bias` for a banned id wins** — the upstream
  materialization writes client values after (or instead of) the engine-level
  tensor, depending on the code path; the patch never tries to override the
  client. (Technically reachable; no normal client of ours exposes it.)
- The byte paths of §2 and the encoding paths of §3 are unaffected by the
  ban.

Do not present this mechanism as a content-safety control. It is a
**quality-of-output** control: it fixes an annoying, frequent leakage
pattern, not an adversarial one.

## 5. Reading foreign text ≠ guaranteed accurate reproduction

The input is never filtered, so the model still *reads* Chinese/Cyrillic in
prompts and tool results (verified: asked "what does 你好世界 mean" it
answered correctly in Greek). But if a task requires **faithful
transcription** of foreign-script OCR data (a Chinese or Bulgarian document),
the ban will transliterate or paraphrase instead — exact reproduction needs
the per-request opt-out (`custom_params={"script_ban": false}`). Measured on
a synthetic mixed-script image: Greek/polytonic/math/currency preserved;
Chinese→transliteration; with opt-out, exact. The operator's OCR pipeline
therefore needs an explicit opt-out decision if foreign-script documents
become a real workload.

## 6. The filter applies to the reasoning stream too

The ban covers generated tokens in the thinking/reasoning stream and in
tool-call arguments, not only the final answer. That is intentional (leaks
were also observed inside reasoning), but it means the **reasoning path
itself is perturbed**. The completed suites show no quality regression
(44/44 battery, 10/10 hard reasoning, 8/8 strict thinking), but a theoretical
effect on reasoning trajectories cannot be excluded — especially for
workloads that legitimately reason about foreign-script content.

## 7. Scope of the evidence

- The tests are **not a universal proof of zero degradation** (see
  `benchmarks/benchmark_methodology.md` §4).
- The **organic re-measurement at scale** (production UI traffic) was pending
  at publication time.
- **HiCache ON/OFF was not compared** (excluded by the operator).
- The synthetic 67K-context leak test reproduced 8/32 pre-patch leaks vs an
  organic 39.2 % CJK rate — synthetic and organic rates are not directly
  comparable.

## 8. Why the "complete" v2 was rejected (two-sided verification)

v2 banned all 281 partial-byte tokens in addition to the 103,330 (103,611
total). Statically verified: **0 reachable banned codepoints** — a clean
one-sided result. But a two-sided verifier (banned scripts unreachable **and**
allowed coverage intact) showed the cost, measured on the real tokenizer:

| Coverage class | n | v1 missing | v2 missing |
|---|---:|---:|---:|
| Greek basic (U+0370–03FF) | 135 | 0 | 76 |
| Greek Extended / polytonic (U+1F00–1FFF) | 233 | 0 | 230 |
| Latin Extended-A/B (U+0100–024F) | 336 | 0 | 265 |
| Latin Extended Additional (U+1E00–1EFF) | 256 | 0 | 178 |
| Combining diacritics (U+0300–036F) | 112 | 0 | 110 |
| Math operators (U+2200–22FF) | 256 | 0 | 242 |
| Math symbols misc (U+2A00–2AFF) | 256 | 0 | 256 |
| Currency symbols (U+20A0–20CF) | 33 | 0 | 29 |
| Emoji faces (U+1F600–1F64F) | 80 | 0 | 76 |
| Emoji misc (U+1F300–1F5FF) | 768 | 0 | 768 |
| Emoji supplemental (U+1F900–1F9FF) | 256 | 0 | 256 |
| ZWJ sequences | 10/10 | 10/10 | 0/10 |

The partial-byte tokens are **shared infrastructure**: `F0` opens emoji *and*
CJK Extension B, `EF` opens fullwidth forms, `E1` opens Greek Extended. An
essential-token analysis showed 76 of the 281 are individually essential, and
removing the remaining 205 jointly breaks 1,111 allowed tests. No token-level
trimming closes the byte holes without destroying legitimate coverage.
**Conclusion: the token-level closure is incompatible with coverage; the
correct layer for the residual surface is an output-layer check, not a bigger
ban.** v2 was therefore rejected (NO-GO) and never deployed.

The methodological lesson — verify every ban list **two-sided** — is one we
would like to see encoded as a regression-test pattern upstream.
