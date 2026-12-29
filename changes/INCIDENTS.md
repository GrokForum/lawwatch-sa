# LawWatch SA incident register

Incidents are problems found in the published site or its records. Each incident records what happened, when it was reported, its status and the change that fixes it. An incident closes once its fix is live and verified.

| Incident | Category | Date reported (SAST) | Summary | Status | Fix |
|---|---|---|---|---|---|
| INC-001 | Bad copy | 29 Dec 2026, 11:38 | Internal build-stage wording was published on the `/regulations/` page. | CLOSED | RFC-005 |

## INC-001: Internal build-stage wording on the regulations page

- **Category:** Bad copy
- **Reported by:** the site owner
- **Reported:** 29 Dec 2026, 11:38 SAST
- **Where:** https://lawwatch.grokforum.site/regulations/, and the regulations register it links to
- **What happened:** The `/regulations/` page opened with an internal build-stage label, and the table caption and the link to the register used the same build-stage label. Two notes on the page referred to an earlier build stage instead of naming the page concerned. The same wording appeared in the published register file, in `llms.txt`, in `manifest.json` and in repository records.
- **Impact:** Readers saw internal build wording instead of a plain description of the page. No factual record, quotation, source link or personal information was affected.
- **Status:** CLOSED
- **Fix:** RFC-005 (`changes/RFC-005-public-wording.md`) rewrites the wording in reader terms, renames the register to `data/regulations.json`, and adds a check that fails the site gate if internal build or process wording appears on the site or in the repository.
- **Closure:** CLOSED. Fixed by RFC-005, published and verified on 29 Dec 2026.
  - `GrokForum/lawwatch-sa`: squash merge `61bf7fc8cca6c03b5e68d7687709040dcb41dedd`, 29 Dec 2026, 12:23 SAST.
  - `GrokForum/lawwatch-site`: squash merge `9fbde40d23bb4713a866cc79820c90f9e66f96ba`, 29 Dec 2026, 12:25 SAST.
  - GitHub Pages run 52500593357 succeeded; build 1517146138.
  - Live check passed on 29 Dec 2026, 12:26–12:27 SAST: `/regulations/` shows the new wording; `/data/regulations.json` returns HTTP 200 and its hash matches; the public-wording scan found 0 issues.
