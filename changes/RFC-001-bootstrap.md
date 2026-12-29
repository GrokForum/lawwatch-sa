# RFC-001: LawWatch SA repository bootstrap

- **Date:** 28 Dec 2026
- **Environment:** DEV (repository seed on `main`)
- **Status:** SUCCEEDED (repository seeded)
- **Pre-change state:** new repository, no earlier commit.
- **Approval:** owner approval recorded on 28 Dec 2026, covering creation of the repositories and the initial scope and mandate.

## Goal

Create the LawWatch SA repository and record its scope before any data or site code is added.

## Decisions recorded

- **Name and domain:** LawWatch SA at lawwatch.grokforum.site.
- **Repositories:** `GrokForum/lawwatch-sa` for code, data and change records; `GrokForum/lawwatch-site` for the static draft site.
- **Scope:** statutes and the state powers they grant: clause text, commencement, regulations, official explanations, court orders and enforcement observed. Not legal advice.
- **Lane split:** profiles of politicians, procurement spend, foreign-ministry conduct and international filings stay with sister watch sites and are linked rather than rebuilt.
- **Zero bias:** no editorialising; primary records first; the clause beside the official explanation; the power granted beside commencement, enforcement observed and court orders.
- **Label set:** Proven, Established, Alleged, Disputed, Not established.
- **Privacy:** the ten shared watch-site privacy rules are published word for word on the privacy page. Contact is privacy@grokforum.site.
- **Directorship disclosure:** no director name, registration number or physical address is published.
- **Draft rules:** DRAFT banner, `noindex, nofollow`, `robots.txt` `Disallow: /`. `changes/` stays in this repository and is never published.
- **Licences:** AGPL-3.0 for software, CC BY-SA 4.0 for editorial text and arrangement, `COMMERCIAL.md` for closed use.

## What changes (files)

- `README.md`, `LICENSE`, `DATA-LICENSE`, `COMMERCIAL.md`, `.gitignore`
- `changes/RFC-001-bootstrap.md`

## What stays

No data, pipeline or site content is added in this change. The site repository holds only a placeholder and hosting is not enabled.

## Success

The repository exists with the files above, committed under the neutral project identity.

## Rollback

Git history. There is no earlier commit.

## Roadmap

| Stage | Output |
|---|---|
| Baseline | Six instruments: Expropriation Act 13 of 2024; National Health Insurance Act 20 of 2023; Basic Education Laws Amendment Act 32 of 2024; Employment Equity Amendment Act 4 of 2022 and the 2025 sectoral numerical targets; Broad-Based Black Economic Empowerment Act 53 of 2003 and sector codes; Public Procurement Act 28 of 2024 and the procurement rules still in force. Draft site builder, gates and tests |
| Extension | Wider register of regulations, directives, provincial laws, municipal by-laws and superior-court rulings; monitoring of new Gazette notices and Constitutional Court judgments |
