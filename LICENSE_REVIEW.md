# License review

**Review date:** 2026-12-06 · **Scope:** every artifact in this package and
both upstream projects referenced.

## 1. Upstream licenses

| Project | License | Evidence |
|---|---|---|
| [jpezzulli/sglang-rtxpro6000](https://github.com/jpezzulli/sglang-rtxpro6000) (Pennyroyal) | **Apache-2.0** | `LICENSE` in repo root (11,346 bytes = full Apache-2.0 text); GitHub API metadata: `license.spdx_id = Apache-2.0` |
| [sgl-project/sglang](https://github.com/sgl-project/sglang) (base of Pennyroyal) | **Apache-2.0** | SGLang is Apache-2.0; Pennyroyal is an SGLang-derived fork (17.9K commits) and keeps the license |
| [yi-sudo/qwen4-langfix](https://github.com/yi-sudo/qwen4-langfix) | **Apache-2.0** | repo metadata + README: "Apache-2.0, the same as Qwen4-35B-A3B and SGLang" |
| Qwen3.8-Flash-Next checkpoint (RadixArk) | see the model card on Hugging Face | **not distributed here** — only a derived integer id list (see §3) |

No conflicting (copyleft/GPL) obligations were found in any upstream project
touched by this work.

## 2. Provenance of every shipped code artifact

| File | Origin | Basis |
|---|---|---|
| `implementation/office_script_ban_hook.py` | **ours** (authored for this work) | original code; contains two 3-line excerpt strings from SGLang's `sampling_batch_info.py` used as the patch anchors — a minimal factual quotation of Apache-2.0 code for interoperability, acceptable under Apache-2.0 with attribution (given here and in the file header) |
| `implementation/build_script_ban_ids.py` | **ours** | original; reads the public `tokenizer.json` format |
| `implementation/zz_office_script_ban.pth` | **ours** | one import line |
| `implementation/script_ban_ids.json` | **derived data**, not code | computed from the tokenizer of the public Qwen3.8-Flash-Next checkpoint by our builder; it is a sorted list of integers (an index set), not a copy of the vocabulary mapping or any model asset |
| `tests/test_hook_in_container.py` | **ours** (production-identical copy) | original; imports `sglang` module names factually |
| `tests/test_unicode_coverage.py`, `tests/test_byte_sequences.py`, `tests/test_mixed_requests.py`, `tests/synthetic_greek_tests.json` | **ours** | written for this package; logic mirrors the measured production analyses; synthetic data invented for publication |
| all `.md` docs | **ours** | written for this package |

Nothing in this package was copied from qwen4-langfix — it is acknowledged
as the inspiration and as prior art; the mechanisms are different (hidden
state probe + language-conditional correction there; tokenizer-derived hard
exclusion here) and no code was taken.

## 3. Model and tokenizer assets — explicitly NOT shared

- **No model weights, no tokenizer.json, no checkpoint file** is included.
- `script_ban_ids.json` is an integer index list derived from the public
  tokenizer. Rebuilding it requires the tokenizer (available in the public
  checkpoint), and the builder regenerates it byte-identically — the data
  itself carries no copyrightable expression of the tokenizer.
- If a future version of this package ships a *policy table of script
  ranges*, that too is factual data (Unicode ranges are public standard
  material).

## 4. Proposed license for this contribution

**Proposed: Apache-2.0**, for the following reasons — not an arbitrary pick:

1. Both upstream projects (Pennyroyal/SGLang and qwen4-langfix) are
   Apache-2.0; an Apache-2.0 contribution can be merged upstream with the
   least friction and the cleanest attribution chain.
2. The patch anchors quote Apache-2.0 code; licensing our work under the
   same license makes the combined derivative unambiguous.
3. Apache-2.0 provides the patent grant the maintainer's users already
   rely on.

**Preconditions the operator must confirm before this takes effect:**
- the operator is the copyright holder of these files (work-for-hire /
  ownership of the agent-assisted output is the operator's),
- the operator approves publishing under Apache-2.0 — **confirmed by the
  operator on 2026-12-06; the `LICENSE` file (Apache-2.0, verbatim) is
  included in this repository**,
- no third-party code with different terms was absorbed into the shipped
  files (nothing found in review — see §2).

**Not verified here:** the license of the Qwen3.8-Flash-Next checkpoint
itself (RadixArk on Hugging Face). We do not ship it, but if the upstream
integration later ships a bundled policy file derived from a specific
tokenizer, the maintainer should confirm that checkpoint's license allows
it. (Our integer id list is factual data; the risk is minimal, but it is
recorded.)
