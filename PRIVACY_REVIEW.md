# Privacy review — what was checked and what was sanitized

**Review date:** 2026-12-06 · **Reviewer:** the authors' internal AI agent ·
**Method:** full-text scan of every file in this package (credentials,
tokens, keys, personal data, client names/identifiers, internal IPs,
hostnames, absolute production paths, log content), plus a content review of
the already-public GitHub discussion #216 on jpezzulli/sglang-rtxpro6000.

## 1. Scan results per file

| File | Secrets | Client/personal data | Internal paths / hosts | Verdict |
|---|---|---|---|---|
| `implementation/office_script_ban_hook.py` | none | none (aggregate stats only: "39 % CJK" etc.) | 2 comment lines referenced the operator's internal repo path — **replaced with generic wording**; code identical otherwise | SHIP (sanitized) |
| `implementation/build_script_ban_ids.py` | none | none | none | SHIP as-is |
| `implementation/zz_office_script_ban.pth` | none | none | none | SHIP as-is |
| `implementation/script_ban_ids.json` | none | none | none (pure integer list) | SHIP as-is |
| `tests/test_hook_in_container.py` | none | none | container-internal paths only (`/opt/pennyroyal/...` = standard paths of the public Pennyroyal image) | SHIP as-is |
| `tests/test_unicode_coverage.py` | none | **synthetic names only** — the production coverage analysis used real client company names; those are NOT reproduced here (see §2) | none | SHIP (written synthetic) |
| `tests/test_byte_sequences.py` | none | none | none | SHIP (written synthetic) |
| `tests/test_mixed_requests.py` | none | none | endpoint passed as CLI arg (example uses 127.0.0.1) | SHIP (written synthetic) |
| `tests/synthetic_greek_tests.json` | none | invented names/entities only; no real AFM/VAT numbers, no real companies | none | SHIP (written synthetic) |
| `benchmarks/sanitized_results.json` | none | **aggregates only** — counts, rates, medians; zero prompt/response text | none | SHIP |
| `benchmarks/benchmark_methodology.md` | none | none | none | SHIP |
| all `.md` docs | none | none | none | SHIP |
| `OWNER_REVIEW.md` | none | internal notes for the operator; **not part of the public material** | operator-only | DO NOT PUBLISH |

## 2. Deliberate substitutions and exclusions

1. **Real client names** (used in the production 100/100 name-reproduction
   test) are replaced by invented ones (`Ελένη Νικολάου του Γεωργίου`,
   `ΔΗΜΗΤΡΙΟΣ ΠΑΠΑΔΟΠΟΥΛΟΣ ΜΟΝΟΠΡΟΣΩΠΗ Ι.Κ.Ε.`, `Athena Consulting
   Ε.Π.Ε.`, `OLIVE GROVE PROPERTIES Α.Ε.`, `MARIA CHRISTOFIDOU & ΣΙΑ Ο.Ε.`).
2. **Real prompts** (production battery and the 16-prompt 67K leak set) are
   not shipped. `tests/synthetic_greek_tests.json` is the invented
   equivalent; the leak A/B numbers reference the private set without
   reproducing its content.
3. **Raw benchmark runs** (A/B JSON, answer corpora) stay private — they
   contain client-flavored document text. The public aggregate is
   `benchmarks/sanitized_results.json`.
4. **Internal infrastructure identifiers** — server hostnames, IPs,
   absolute paths under the operator's home directory, deployment-internal
   endpoints, container IDs, image digests — appear nowhere in this package.
   Container-internal paths (`/opt/pennyroyal/...`) are retained because
   they are standard paths of the **public** Pennyroyal image, not operator
   identifiers.
5. **A production verification script** that embeds a real tax-registration
   number and an internal file path was deliberately **not included**; only
   its check categories are described in the docs.
6. **The engine patch ledger** (internal) is not shipped; its content is
   summarized in `TECHNICAL_DESIGN.md`.

## 3. Check of the already-public material

GitHub discussion [#216](https://github.com/jpezzulli/sglang-rtxpro6000/discussions/216)
was reviewed as fetched on 2026-12-06:

- No credentials, keys, tokens, internal IPs, hostnames, or client data.
- Only aggregate measurements and the same environment description as this
  package.
- **Finding:** the published body ends mid-sentence (`## Important
  implementation finding / Sending`), i.e. the post appears to be
  **incomplete/truncated** and has 0 comments. Recommendation in
  `OWNER_REVIEW.md` (operator-internal): complete or supersede it with the
  full text in `GITHUB_DISCUSSION.md` and attach this package.

## 4. What a reviewer should still check before publication

- Signature: **personal only** — the operator's sign-off explicitly excludes
  the company name; all publishable files already use
  "Vasilis Fotopoulos, Greece".
- Where the package will be hosted (gist/repo/file attachment). If a public
  repo is created, ensure the git history does not contain earlier drafts
  with private material (publish the sanitized tree as the initial commit).
- The operator's choice of license (see `LICENSE_REVIEW.md`; Apache-2.0 is
  proposed but is the operator's call).
