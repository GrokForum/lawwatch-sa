# RFC-004: LawWatch SA regulations, one Constitutional Court record and on-demand watcher

- **Date:** 29 Dec 2026
- **Environment:** DEV (pull request #3). The matching site-repository change is pull request #2 in `GrokForum/lawwatch-site`.
- **Status:** SUCCEEDED (merged; see close-out below).
- **Pre-change commit:** `ef1e9fe0` (`main`, RFC-003 squash merge).
- **Request:** owner approval recorded on 29 Dec 2026 (02:12 SAST) to extend LawWatch SA with regulations and monitoring.

## Goal

Add national regulations and draft regulations linked to the Acts already recorded on the site, plus a Constitutional Court record on those Acts where it is well sourced, and an on-demand watcher for new Gazette notices and Constitutional Court repository items.

## Changes

1. **Regulations register.** New regulations register `data/regulations.json` (`lawwatch.regulations/v1`, checked 29 Dec 2026; file and schema renamed by RFC-005) records 5 regulations and draft regulations with 27 quoted provisions, and 1 Constitutional Court record.

   | Record | Notice and Gazette | Date | Linked instrument | Status | Provisions |
   |---|---|---|---|---|---|
   | Employment Equity Regulations, 2025 | GN 6125, Government Gazette No. 52515 | 15 Apr 2025 | Employment Equity Amendment Act 4 of 2022 | In force | 9 |
   | Draft Admission of Learners to Public Schools Regulations | Notice 3415 of 2025, Government Gazette No. 53119 | 6 Aug 2025 | BELA Act 32 of 2024 (amends the South African Schools Act) | Draft | 7 |
   | Draft Regulations on Minimum Uniform Norms and Standards for Capacity of Ordinary Public Schools, 2025 | Notice 3416 of 2025, Government Gazette No. 53120 | 6 Aug 2025 | BELA Act 32 of 2024 | Draft | 3 |
   | Draft Regulations on the National Education Information System, 2026 | GN 7801, Government Gazette No. 55171 | 11 Aug 2026 | BELA Act 32 of 2024 | Draft | 4 |
   | Draft Amended B-BBEE Regulations | Notice 4259 of 2026, Government Gazette No. 55718 | 13 Nov 2026 | B-BBEE Act 53 of 2003 | Draft | 4 |

   - Every regulation is quoted from its Government Gazette PDF on gov.za. Each record gives the enabling provision, a status quote from the notice, and the provisions with their role and label.
   - Draft regulations are quoted as published for comment and are marked "Draft". They are not recorded as law in force.
   - The capacity draft's note records that GN 6912 (Government Gazette No. 53810 of 8 Dec 2025) extended comments to 5 Jan 2026. The NEIS draft's note records Notice 4250 of 2026 (Government Gazette No. 55707 of 9 Nov 2026), which invited comments for a further 30 days; that notice is quoted as a provision of the record.
   - The Constitutional Court record is CCT 86/26, National Employers' Association of South Africa v Minister of Employment and Labour and Others, linked to the Employment Equity Amendment Act. The Court's list of orders issued from April 2026 to March 2027 (week ending 21 Aug 2026) lists it with the date 22.05.26, item 36. The outcome is given only as reported by the Minister of Employment and Labour's statement of 28 May 2026 on gov.za. The order itself was not located in the Constitutional Court repository on 29 Dec 2026, so the terms of the order are not quoted, and the note says so.
2. **Sources.** `data/sources.json` gains 6 reachable primary sources, all HTTP 200 on 29 Dec 2026: `bela-adm-draft`, `bela-cap-draft`, `bela-neis-draft`, `bela-neis-ext`, `bbbee-draft-regs-gg` (the gov.za Gazette copy of the notice already registered from PMG as `bbbee-draftnotice`) and `cc-orders-2027`. Source counts go from 148 (138 reachable, 10 unavailable) to 154 (144 reachable, 10 unavailable). SAFLII stays unavailable (HTTP 403).
3. **Regulations page.** `pipeline/build_site.py` adds `/regulations/` and a "Regulations" navigation item. The page lists the records in a table, then each regulation with its status quote, provisions, sources and notes, then the court record, then a short note on the watcher. The home page links to it. The page is added to `sitemap.xml`, `llms.txt` and the manifest through the existing page list. HTML pages go from 15 to 16, plus `404.html`; manifest datasets go from 8 to 9.
4. **Schema.** `pipeline/data_schemas.py` validates `regulations.json`: required fields, ids, dates, labels, known instruments, status and kind agreement (a draft must be marked Draft), five-digit Gazette numbers, roles, pinned counts (5 regulations, 27 provisions, 1 court record), unique ids across the register, and reported outcome, source and reference going together.
5. **Data gate.** `pipeline/popia_gate.py` fails if a regulations-register regulation text, status quote, provision or court record is not cited to a primary source.
6. **On-demand watcher.** New `pipeline/watch_sources.py` reads the gov.za notices listing and the Constitutional Court repository collections "Latest Judgments", "2026", "2027" and "Orders Without Hearing", and lists items whose titles match the six recorded instruments. It only lists candidates for checking. It never writes to `data/` or the site. It fetches only `https://www.gov.za` and `https://collections.concourt.org.za`, limits response size and time, and exits 1 and reports the error if a listing cannot be read. New `.github/workflows/watch.yml` runs it only on `workflow_dispatch` (started by hand), with `permissions: contents: read`, pinned actions and `persist-credentials: false`. There is no schedule, so no overnight job runs. SAFLII is not checked.
7. **Tests.** `tests/test_data.py` and `tests/test_site.py` update the pinned source, page and dataset counts and include `regulations.json` in the source-use checks. New `tests/test_regulations.py` checks the counts, links, draft status, the court record note, the regulations page content, schema and gate failures on mutated data, the watcher's matching, failure reporting, host restriction and read-only behaviour, and that the watcher workflow is manual only.

## Corrections (29 Dec 2026)

This round is a forward-only commit on top of `720ca9954c3c41a1abc593236fd6f095aa1d35b9`.

1. **CCT 86/26 wording.** `reported_outcome` now says that the Minister of Employment and Labour's statement of 28 May 2026 describes the Constitutional Court as having dismissed Part A, records the statement's later account of the ruling of 22 May 2026, and records that the High Court had dismissed Part A on 28 August 2025. The statement was fetched again on 29 Dec 2026.
2. **Pinned quotations.** `tests/test_regulations.py` stores the SHA-256 of all 32 regulations-register quotations: 5 status quotes and 27 provision quotes. An altered quotation fails the test.
3. **Attribution test.** A test fails if the Minister attribution is removed from the court record's `reported_outcome`.
4. **GN 6912 registered.** `data/sources.json` gains `bela-cap-ext`, GN 6912 in Government Gazette No. 53810 of 8 December 2025, the extension of the comment period cited in the capacity draft's note. The gov.za PDF returned HTTP 200 on 29 Dec 2026. The capacity record cites it through new optional fields `note_source_id` and `note_ref`, and `/regulations/` links it. The data gate requires this citation to be a primary source. Source counts become 155 (145 reachable, 10 unavailable).

## Later additions (not in this change)

- Other national regulations and draft regulations under the recorded Acts, located in the gov.za notices listing but not yet checked provision by provision: the draft NHI regulations on governance of the Fund; the draft SASA regulations on teacher development centres, on prohibited payments and benefits to certain employees, and on management of learner pregnancy; the Employment Equity sectoral numerical targets notice (GN 6124, partly quoted in the baseline records); the Preferential Procurement Policy Framework Act regulations; and the B-BBEE Codes of Good Practice and sector codes.
- Directives, provincial laws and municipal by-laws.
- Other superior-court rulings, and the CCT 86/26 order itself if it is deposited in the Constitutional Court repository.
- Regulations under the Expropriation Act 13 of 2024: none were located in the notices listing checked.

## What stays

The six baseline instruments and their records, the ten privacy rules on the privacy page (the Rule 4 display text for one case title is unchanged), `noindex, nofollow` on every page, `robots.txt` `Disallow: /`, the DRAFT banner, the "retracted" footer, the CSP, the licences (AGPL-3.0 and CC BY-SA 4.0), `changes/` in the repository, the read-only CI workflow, and every source link. `watch-directory` is not touched. Nothing is merged or published by this change.

## Success

`python pipeline/popia_gate.py data`, `python pipeline/build_site.py build/site`, `python pipeline/site_gate.py build/site` and `python -m pytest -q` pass; every regulations-register quotation matches its source text; review_kit and gitleaks are clean.

## Close-out

- Pull request #3, bound head `e779e8f7b727c482ed7e66372a06c526ccc2d62b`.
- Squash-merged to `main` as `f23d95cea6a65c356ded3975fbae074cd33cf649`, 29 Dec 2026, 03:55 SAST.
- Site repository `GrokForum/lawwatch-site` pull request #2, merged as `550df7d73d94ee63def7cead97b0d79e0d922d21`, 29 Dec 2026, 03:55 SAST.

## Rollback

Close the draft pull requests, or revert the merge commits. Git history is the rollback. No `.bkp` files.

## Seen, not touched

- The NEIS draft notice prints its enabling provision as "section 61(1)(aF)". It is recorded as printed.
- The capacity draft prints "leaners" in draft regulation 2. The quotation keeps the spelling, and a note says so.
- The Constitutional Court orders list prints "Minister of Employment & Laboure". The note records this.
