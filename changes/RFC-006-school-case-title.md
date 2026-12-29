# RFC-006: LawWatch SA school case title and incident closure

- **Date:** 29 Dec 2026
- **Environment:** DEV (branch `rfc/006-school-case-title`). The matching site-repository branch is `rfc/006-site-school-case-title` in `GrokForum/lawwatch-site`.
- **Status:** PENDING REVIEW. Merging and publishing need two independent reviews and owner confirmation.
- **Pre-change commit:** `61bf7fc8cca6c03b5e68d7687709040dcb41dedd` (`main`, RFC-005 squash merge).
- **Request:** owner decision of 29 Dec 2026, 12:17 SAST: "School case: show the official case title verbatim, school named (institutional litigant, no child identified)".

## Goal

Show the official title of High Court case 2026-015857 (North West Division), name the school as an institutional party, record the owner's interpretation of privacy rule 4, and close INC-001 now that its fix is live and verified.

## Privacy rule 4

Owner interpretation of privacy rule 4 (29 Dec 2026): an institutional litigant named in a published judgment may be named when no child is identified.

The first applicant, Swartruggens Gekombineerde Skool, is a public school and a party to the published judgment. No child is named, and the learner count of 78 remains an aggregate. The ten shared privacy rules on `/privacy/` remain word for word.

## Title and source

Title used: "Swartruggens Gekombineerde Skool and Another v Head of Department for Education in North West Province and Others"

- Copied on 29 Dec 2026 from the source register entry `swart-sheria`, SheriaHub's copy of the judgment of the High Court of South Africa, North West Division, Mahikeng, case 2026-015857, delivered 8 April 2026: https://sheriahub.com/cases/za/caselaw/swartruggens-gekombineerde-skool-and-another-v-head-of-department-for-education-in-north-west-province-and-others-2026-015857-2026-zanwhc-305-lawlibrary-8-april-2026-12917b7d5b8c03e0
- The page is unpaginated. The title is the answer to "Who were the Parties or Disputants in this Case?", below the judgment text, and is identical in the same page's structured data. The judgment's opening caption names "Swartruggens Gekombineerde Skool" as first applicant and "THE HEAD OF DEPARTMENT FOR EDUCATION IN THE NORTH WEST PROVINCE" as first respondent.
- The same page's top PARTIES field prints the same words with different capitalisation: "Head Of Department For Education In North West Province". Its downloadable PDF requires a subscription and was not read.
- SAFLII, https://www.saflii.org/za/cases/ZANWHC/2026/107.html, could not be opened directly (HTTP 403 and 404). Its search-indexed heading reads: "Swartruggens Gekombineerde Skool and Another v Head of Department for Education in the North West Province and Others (2026/015857) [2026] ZANWHC 107; 2026 (5) SA 190 (NWM) (8 April 2026)". That heading includes "the" before "North West Province", as the judgment caption does. The title used here is the one verified on the linked source and is the title this site used before RFC-003.

## Changes

1. **Source data.** `data/instruments/bela-act-2024.json`, court record `c2` `parties`: "A school in Swartruggens and Another v Head of Department for Education in North West Province and Others" becomes "Swartruggens Gekombineerde Skool and Another v Head of Department for Education in North West Province and Others". `data/sources.json`, source `swart-sheria` `name`: the same replacement, keeping the suffix ", case 2026-015857".
2. **Notes.** The sentences saying that the applicant school is described rather than named are removed from `c2` `note` and `swart-sheria` `notes`. The rest of both notes is unchanged.
3. **Tests.** `tests/test_site.py` checks the title in both data records and on the courts, BELA instrument and sources pages, the learner count, the source link, the absence of the earlier description from the generated site, and the recorded interpretation.
4. **Incident.** `changes/INCIDENTS.md`: INC-001 is CLOSED after RFC-005 went live and was verified. The record now says correctly that the public-wording check fails the site gate.
5. **Records.** `STATUS.md` records RFC-005 as merged and RFC-006 as PENDING REVIEW. The RFC-005 change records receive their close-out.

## Historical records

`changes/RFC-003-pre-directory-tidy-up.md` still quotes the descriptive title it introduced on 28 Dec 2026, as a record of that change. This record supersedes that part of RFC-003.

## Site repository

`GrokForum/lawwatch-site` receives the rebuilt output, copied with the publishing sync script, which keeps `.git`, `CNAME`, `LICENSE`, `DATA-LICENSE`, `LICENSE-DATA`, `COMMERCIAL.md`, `README.md`, `_config.yml` and `changes/`, and adds its own RFC-006 record.

## What stays

The learner count, all quotations, evidence labels, dates, every source link, other court records, the ten privacy rules, the data and site gates (neither has a separate school or child check, so no allowance is needed), `noindex, nofollow`, `robots.txt` `Disallow: /`, the DRAFT banner, the footer and the licences. Nothing is merged or published by this change.

## Success

`python pipeline/popia_gate.py data`, `python pipeline/build_site.py build/site`, `python pipeline/site_gate.py build/site` and `python -m pytest -q -p no:cacheprovider` pass; the public-wording check reports no hits; the site repository output is byte-identical to a fresh build.

## Rollback

Revert the commit on each repository. The pre-change commits are `61bf7fc8cca6c03b5e68d7687709040dcb41dedd` (`GrokForum/lawwatch-sa`) and `9fbde40d23bb4713a866cc79820c90f9e66f96ba` (`GrokForum/lawwatch-site`). Git history is the rollback.

## Seen, not touched

- The citation differs between the two copies: SheriaHub gives [2026] ZANWHC 305, while the SAFLII search heading gives [2026] ZANWHC 107. The existing notes and source link are unchanged pending a direct check of SAFLII.
