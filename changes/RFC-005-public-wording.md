# RFC-005: LawWatch SA public wording

- **Date:** 29 Dec 2026
- **Environment:** DEV (pull request). The matching site-repository change is a pull request in `GrokForum/lawwatch-site`.
- **Status:** SUCCEEDED (merged and published; see close-out below).
- **Pre-change commit:** `f23d95cea6a65c356ded3975fbae074cd33cf649` (`main`, RFC-004 squash merge).
- **Incident:** INC-001 (`changes/INCIDENTS.md`), bad copy: internal build-stage wording published on `/regulations/`, reported by the site owner on 29 Dec 2026 at 11:38 SAST.
- **Request:** owner direction of 29 Dec 2026 that published material must not carry internal dialogue, drafting notes, review chatter, or the names of agents or of people who review.

## Goal

Remove internal build and process wording from every public surface of LawWatch SA, in both repositories, and stop it from coming back.

## Changes

1. **Regulations page and register.** `data/regulations.json` (renamed from the earlier register file) and `pipeline/build_site.py`:
   - Page introduction and register `scope`: the opening build-stage label before "national regulations ..." is removed, so the text becomes "National regulations and draft regulations made under the Acts recorded on this site, ...".
   - Link to the register: "... register as JSON" with the build-stage label becomes "Register as JSON".
   - Table caption: "Regulations recorded in ..." with the build-stage label becomes "Regulations recorded".
   - Employment Equity Regulations note: "... quoted regulations 9(1), 9(13), 9(14) and 10(6) on the Employment Equity instrument page." with the build-stage label becomes "The Employment Equity instrument page quotes regulations 9(1), 9(13), 9(14) and 10(6)."
   - CCT 86/26 note: "... records this matter as court record c2 on the Employment Equity instrument page" with the build-stage label becomes "This matter is also recorded as court record c2 on the Employment Equity instrument page".
   - Watcher note: "candidate items for review" becomes "candidate items for checking".
   - Register schema id becomes `lawwatch.regulations/v1`.
2. **Rename.** The register file is renamed to `data/regulations.json` and served as `/data/regulations.json`. `llms.txt`, `manifest.json` (dataset id `regulations`, with its SHA-256 computed by the builder), the page link, the schema, the data gate, and the tests use the new name. The earlier register address, which carried a build-stage label, is not kept; GitHub Pages serves a 404 for it.
3. **Code and tests.** Build-stage names in identifiers, file names and comments are replaced with regulations-register names (`tests/test_regulations.py`). Comments that cited internal message ids are reworded. Gate messages say "pinned" instead of "reviewed".
4. **Records.** `README.md`, `STATUS.md` and the change records are rewritten in neutral terms: build-stage labels, labels for people who review, approval codes and message ids are removed. Approvals are recorded as "two independent reviews passed on that head" and "owner approval recorded". Change-record files whose names carried a build-stage label are renamed: `changes/RFC-002-baseline.md` and `changes/RFC-004-regulations.md`.
5. **RFC-002 close-out.** Already recorded by RFC-003; restated neutrally with the facts: pull request #1 head `da6ef84d7ac102d2022f64c10bcc7f264ef3961c`, base `25c94bd4aad775cc819842ecea31a8dbed3698c5`, two independent reviews passed on that head, owner approval 28 Dec 2026 15:37 SAST, squash merge `8b52f0bf` at 15:38 SAST, site publish `d010f15a` at 15:39 SAST.
6. **RFC-003 and RFC-004 records.** Their status lines still said "pending review" although both were merged. They now record the merge: RFC-003 squash merge `ef1e9fe0` (28 Dec 2026, 23:27 SAST) and site merge `e7ab700b`; RFC-004 squash merge `f23d95ce` (29 Dec 2026, 03:55 SAST) and site merge `550df7d7`.
7. **Incident register.** New `changes/INCIDENTS.md` records INC-001 as OPEN.
8. **Public-wording gate.** New `pipeline/public_wording.py`, called by `pipeline/site_gate.py`, scans every text file of the built site and of the repository (README, STATUS.md, change records, pipeline, tests, workflows, data), plus file and folder names. It fails on internal build-stage labels, review wording, drafting notes, approval codes, message ids and internal paths. Agent names and names of people who review stay covered by the existing hashed internal-name list. Matching is word-boundary aware: the adjective, plural and hyphenated forms of the standalone build-stage word for a step are not matched; build-stage labels followed by a number, such as in a file name, are matched. That standalone word is allowed only inside verbatim quoted source text: inside `<blockquote>` on an HTML page, or in a `quote` or `status_quote` value in JSON. Every standalone occurrence in the current records is quoted statute or official text (the NHI Act implementation steps and the BELA assessment steps). `tests/test_public_wording.py` adds mutation tests for pages, JSON, manifest, `llms.txt`, file names and repository files, and checks that legal wording passes.

## Site repository

`GrokForum/lawwatch-site` receives the rebuilt output. Its `README.md` and change records are rewritten in the same neutral terms, and its RFC-004 record file is renamed to `changes/RFC-004-site-regulations.md`.

## What stays

All quotations, sources, labels, counts and links to sources; the ten privacy rules; `noindex, nofollow`; `robots.txt` `Disallow: /`; the DRAFT banner; the footer; the licences; `changes/` kept in the repositories and off the published site. Nothing is merged or published by this change.

## Success

`python pipeline/popia_gate.py data`, `python pipeline/build_site.py build/site`, `python pipeline/site_gate.py build/site` and `python -m pytest -q` pass; the public-wording gate reports no hits in either repository; the site repository output is byte-identical to a fresh build.

## Close-out

- `GrokForum/lawwatch-sa`: squash-merged to `main` as `61bf7fc8cca6c03b5e68d7687709040dcb41dedd`, 29 Dec 2026, 12:23 SAST.
- `GrokForum/lawwatch-site`: squash-merged to `main` as `9fbde40d23bb4713a866cc79820c90f9e66f96ba`, 29 Dec 2026, 12:25 SAST.
- Published and verified live on 29 Dec 2026, 12:26–12:27 SAST; INC-001 is closed.

## Rollback

Close the pull requests, or revert the merge commits. Git history is the rollback.

## Not changed by this record

Earlier commit messages, branch names and pull request titles and bodies on GitHub still carry build-stage labels and process wording. Changing them would rewrite history or edit closed pull requests, so they are left for an owner decision.
