# LawWatch SA

A fact-first, zero-bias public record of South African statutes and the state powers they grant.

## Scope

LawWatch SA records the text of Acts, proclamations, regulations and codes, their commencement, official explanations of them, and court orders on them. It is not legal advice.

## Stance

- No editorialising. Each fact carries its source link and one of five labels: Proven, Established, Alleged, Disputed, Not established.
- The gazetted clause is shown beside the official explanation.
- The power granted is shown beside commencement, enforcement observed and court orders.

## Status

The baseline records six instruments: the Expropriation Act 13 of 2024, the National Health Insurance Act 20 of 2023, the Basic Education Laws Amendment Act 32 of 2024, the Employment Equity Amendment Act 4 of 2022 with the 2025 sectoral numerical targets, the Broad-Based Black Economic Empowerment Act 53 of 2003 with its codes, and the Public Procurement Act 28 of 2024 with the procurement statutes still in force. The generated site is a DRAFT and is not indexed.

## Layout

- `data/`: source register, one dataset per instrument and a secondary cross-check
- `pipeline/`: schemas, data gate, site builder and site gate
- `tests/`: pytest suite
- `changes/`: change records

## Build and check

```
python -m pip install -r requirements.txt
python pipeline/popia_gate.py data
python pipeline/build_site.py build/site
python pipeline/site_gate.py build/site
python -m pytest -q
```

## Change control

Change records live in `changes/` in this repository and are not copied to the published site.

## Licences

- Software: AGPL-3.0 (`LICENSE`)
- Editorial text and arrangement: CC BY-SA 4.0 (`DATA-LICENSE`)
- Closed or proprietary use: `COMMERCIAL.md`

Official and third-party source material stays under the source's terms.

## Contact

privacy@grokforum.site
