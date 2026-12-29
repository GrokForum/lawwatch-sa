# RFC-002: LawWatch SA baseline

- **Date:** 28 Dec 2026
- **Environment:** DEV (pull request #1)
- **Status:** SUCCEEDED (merged and published; see close-out below)
- **Pre-change commit:** `25c94bd4aad775cc819842ecea31a8dbed3698c5`
- **Approval:** owner approval recorded on 28 Dec 2026, covering the baseline scope and mandate and the split of topics between sister sites. Merging and publishing needed a separate approval.

## Goal

Build the baseline for LawWatch SA from verified primary sources, with a draft site builder and fail-closed gates.

## Scope

1. **Source register** (`data/sources.json`): 148 sources checked on 28 Dec 2026. 138 are reachable and 10 are unavailable, each with the technical reason. Unavailable sources are not cited.
2. **Instruments** (`data/instruments/`): six datasets holding 473 clauses, 94 official assurances or explanations, 34 clause and assurance pairs, 21 court records, 26 related instruments and 10 recorded discrepancies.

| Instrument | Clauses | Assurances | Pairs | Court records |
|---|---|---|---|---|
| Expropriation Act 13 of 2024 | 63 | 8 | 4 | 3 |
| National Health Insurance Act 20 of 2023 | 105 | 23 | 8 | 3 |
| Basic Education Laws Amendment Act 32 of 2024 | 82 | 19 | 5 | 3 |
| Employment Equity Amendment Act 4 of 2022 | 34 | 11 | 5 | 6 |
| Broad-Based Black Economic Empowerment Act 53 of 2003 | 70 | 18 | 6 | 3 |
| Public Procurement Act 28 of 2024 | 119 | 15 | 6 | 3 |

3. **Secondary cross-check** (`data/cross_check.json`): racelaw.co.za is used only as a secondary index. Its counts are labelled as that site's counts, and five of its status entries are set beside the primary record.
4. **Draft site**: home, `/instruments/`, one page per instrument, `/clauses/`, `/assurances/`, `/commencement/`, `/courts/`, `/sources/`, `/method/` and `/privacy/`, plus `robots.txt`, `sitemap.xml`, `llms.txt`, `manifest.json`, `assets/site.css` and the JSON datasets under `data/`.

## Zero-bias selection rule

For each instrument in the approved scope, include every section that grants, limits or conditions a power of the state over property, employment, procurement, schooling, health cover or classification; every commencement proclamation or the published "to be proclaimed" status; every official assurance or explanation located from the responsible department, the Presidency or Parliament; and every superior-court order on that instrument. Safeguards and limits in the same instrument are included with the power. The rule is printed on the method page.

## Files

- `data/sources.json`, `data/cross_check.json`, `data/instruments/*.json`
- `pipeline/lw_common.py`, `pipeline/data_schemas.py`, `pipeline/popia_gate.py`, `pipeline/build_site.py`, `pipeline/site_gate.py`, `pipeline/banned_terms.sha256`
- `tests/`, `pytest.ini`, `requirements.txt`
- `README.md`, `STATUS.md`, `DATA-LICENSE` (path list only), this record

## Gates

- `pipeline/popia_gate.py`: schema checks, pinned record counts, source references limited to reachable citable sources, limits quoted from the paired clauses, and scans for identity numbers, phone numbers, email addresses, contact labels, company-disclosure details, local paths and internal names. Checks that the ten privacy rules are unchanged.
- `pipeline/build_site.py`: refuses to build if the data gate fails. All text is escaped and only registered https addresses are linked.
- `pipeline/site_gate.py`: effective `noindex, nofollow` in the page head, visible DRAFT banner, `robots.txt` `Disallow: /`, no `changes/` in the output, well-formed HTML, valid JSON and XML, working internal links and anchors, expected external addresses, verbatim privacy rules, and output identical to a fresh build.

## What stays

`LICENSE`, `COMMERCIAL.md`, `.gitignore` and `changes/RFC-001-bootstrap.md` are unchanged. Nothing is merged or published. The site repository keeps its placeholder.

## Success

`python pipeline/popia_gate.py data`, `python pipeline/build_site.py build/site`, `python pipeline/site_gate.py build/site` and `python -m pytest -q` all pass, and negative tests show each gate fails when its rule is broken.

## Rollback

Revert the merge commit. Git history is the rollback.

## Notes on the sources

- SAFLII and LawLibrary judgment pages returned HTTP 403. Constitutional Court judgments are cited from the Court's repository. Where a High Court record could not be retrieved, the record comes from another published source and says so.
- Government Printing Works pages are indexes only, so Gazette texts come from gov.za and Parliament.
- Quotations from scanned documents, including the 2003 B-BBEE Act, the PPPFA, the PFMA, the MFMA and the BELA and employment equity commencement proclamations, were transcribed from the page images. The PFMA and MFMA quotations are from the Acts as originally published.
- Expropriation Act: gov.za lists commencement as "To be proclaimed." No merits judgment on the consolidated High Court challenges was located.
- BELA: gov.za publishes commencement as 29 December 2024. Proclamation Notice 237 of 2024 in Government Gazette No. 51836 of 24 December 2024 fixes the date of its publication. Both are recorded.
- Employment equity: the commencement proclamation cites section 65(2) of the 1998 Act and lists principal-Act section numbers. Court records for this instrument are dated by the 2025/26 reporting year of the annual report that lists them.
- B-BBEE: gov.za cites Gazette 26285 of 21 April 2003 for a commencement of 21 April 2004. The Legal Sector Code is still listed by the Department although an applicant and press reports state that the decision to issue it was set aside on 7 October 2026.
- Public Procurement Act: declared invalid on 17 September 2026 without suspension and never brought into operation. The PPPFA, the Preferential Procurement Regulations, 2022, the PFMA and the MFMA are recorded as the statutes that govern.
- Sister-site links are limited to sites that were reachable on the date checked.

## Close-out (recorded by RFC-003)

- Pull request #1, bound head `da6ef84d7ac102d2022f64c10bcc7f264ef3961c`.
- Base commit: `25c94bd4aad775cc819842ecea31a8dbed3698c5`.
- Two independent reviews passed on that head.
- Owner approval recorded: 28 Dec 2026, 15:37 SAST.
- Squash-merged to `main` as `8b52f0bffb25d991af69375053116b9ec143e381` at 15:38 SAST.
- Site published to `GrokForum/lawwatch-site` as `d010f15a732d7c7bb397cd6d932bcf26d51e2e7a` at 15:39 SAST (Pages build `52306884702`). HTTPS is enforced and the certificate is valid through 2027-03-28.
- The two non-blocking findings from those reviews (PPPFA s 2(1)(a) capitalisation and the intermittent Labour statement address) are handled in RFC-003.
