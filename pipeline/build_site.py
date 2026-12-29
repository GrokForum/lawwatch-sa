"""Build the LawWatch SA static draft site.

Usage: python pipeline/build_site.py [out_dir]   (default: build/site)

Every page carries a visible DRAFT banner and a noindex, nofollow robots meta;
robots.txt disallows all crawling. The build writes nothing if the data gate fails.
"""
import hashlib
import html
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

import data_schemas as ds
import popia_gate
from lw_common import (CROSS_LINK_SITES, DATA_DIR, LABELS, PRIVACY_EMAIL, PRIVACY_RULES, ROOT, SIBLINGS,
                       SITE_NAME, SITE_URL)

DEFAULT_OUT = ROOT / "build" / "site"
NAV = (
    ("/", "Home"),
    ("/instruments/", "Instruments"),
    ("/clauses/", "Clauses"),
    ("/assurances/", "Clause and assurance"),
    ("/commencement/", "Commencement"),
    ("/courts/", "Court rulings"),
    ("/regulations/", "Regulations"),
    ("/sources/", "Sources"),
    ("/method/", "Method"),
    ("/privacy/", "Privacy"),
)
PAGE_PATHS = tuple(p for p, _ in NAV) + tuple(f"/instruments/{i}/" for i in ds.INSTRUMENTS)
DATA_FILES = tuple(ds.VALIDATORS)
DESCRIPTION = ("A fact-first, zero-bias public record of South African statutes and the state powers they grant: "
               "the gazetted clause beside the official explanation, and the power granted beside commencement, "
               "enforcement observed and court orders.")
ROBOTS_TXT = "User-agent: *\nDisallow: /\n"
CSP = "default-src 'none'; style-src 'self'; img-src 'self' https://grokforum.goatcounter.com; base-uri 'none'; form-action 'none'"
KIND_TEXT = {"primary": "Primary", "secondary": "Secondary", "party": "Party to proceedings",
             "cross-check": "Secondary cross-check", "reference": "Reference index", "unavailable": "Unavailable"}
SELECTION_RULE = (
    "For each instrument in the approved scope, include every section that grants, limits or conditions a power "
    "of the state over property, employment, procurement, schooling, health cover or classification; every "
    "commencement proclamation or the published \"to be proclaimed\" status; every official assurance or "
    "explanation located from the responsible department, the Presidency or Parliament; and every superior-court "
    "order on that instrument. Do not select only the contested sections. Safeguards and limits in the same "
    "instrument are included with the power."
)
SIBLING_URLS = frozenset(u for _, u in SIBLINGS)
NOT_FOUND_PATH = "/404.html"
WATCH_NETWORK_URL = "https://watch.grokforum.site/"
WATCH_NETWORK_TEXT = "Part of the Watch network — watch.grokforum.site"
LICENCE_LINE = "Software: AGPL-3.0. Data and text: CC BY-SA 4.0."
# Standard footer notice shared by the watch sites (RFC-003).
FOOTER_NOTICE = ("E&OE. Findings are subject to the source data. Our methodology is published on the Method page. "
                 f"Report errors to {PRIVACY_EMAIL}; confirmed errors will be retracted.")

CSS = """body{font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;line-height:1.5;margin:0;color:#1b1b1b;background:#fff}
.skip{position:absolute;left:-9999px}
.skip:focus{left:1rem;top:1rem;background:#fff;padding:.5rem}
.draft{background:#fff4d6;border-bottom:2px solid #c98a00;padding:.5rem 1rem}
header,main,footer{max-width:68rem;margin:0 auto;padding:0 1rem}
.brand{font-weight:700;font-size:1.2rem}
nav ul{list-style:none;padding:0;display:flex;gap:1rem;flex-wrap:wrap}
nav a[aria-current]{font-weight:700}
table{border-collapse:collapse;width:100%;margin:1rem 0}
th,td{border:1px solid #ccc;padding:.35rem .5rem;text-align:left;vertical-align:top}
th{background:#f3f3f3}
.num{text-align:right;white-space:nowrap}
.label{display:inline-block;border:1px solid #888;border-radius:3px;padding:0 .35rem;font-size:.85rem}
.pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(20rem,1fr));gap:1rem}
.pair>div{border:1px solid #ddd;padding:0 1rem .5rem}
article{border-top:2px solid #ccc;margin-top:2rem}
blockquote{margin:.5rem 0;padding-left:.75rem;border-left:3px solid #bbb}
.meta{color:#444;font-size:.92rem}
footer{border-top:1px solid #ccc;margin-top:2rem;padding-top:1rem;font-size:.9rem}
"""


def e(text) -> str:
    return html.escape(str(text), quote=True)


def safe_href(url: str) -> str:
    """Return an escaped address, refusing anything but a registered https host or a sister site."""
    if url in SIBLING_URLS or ds.safe_url(url):
        return e(url)
    raise ValueError("refusing to link an unsafe address")


def link(url: str, text: str) -> str:
    return f'<a href="{safe_href(url)}" rel="noopener noreferrer">{e(text)}</a>'


def internal(path: str, text: str, anchor: str = "") -> str:
    if path not in PAGE_PATHS and path.lstrip("/") not in {f"data/{f}" for f in DATA_FILES}:
        raise ValueError("unknown internal page")
    if anchor and not ds.ID_RE.fullmatch(anchor):
        raise ValueError("bad anchor")
    frag = f"#{anchor}" if anchor else ""
    return f'<a href="{e(path + frag)}">{e(text)}</a>'


def label(value: str) -> str:
    return f'<span class="label">{e(value)}</span>'


def table(headers, rows, caption="") -> str:
    cap = f"<caption>{e(caption)}</caption>" if caption else ""
    head = "".join(f'<th scope="col">{e(h)}</th>' for h in headers)
    body = "\n".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table>{cap}<thead><tr>{head}</tr></thead><tbody>\n{body}\n</tbody></table>"


def quote(text: str) -> str:
    return f"<blockquote><p>{e(text)}</p></blockquote>"


def note(d: dict) -> str:
    return f'<p class="meta">{e(d["note"])}</p>' if d.get("note") else ""


def ipath(i: dict) -> str:
    return f"/instruments/{i['id']}/"


def iname(i: dict) -> str:
    return f"{i['title']} {i['number']}"


class Site:
    def __init__(self, data: dict):
        self.data = data
        self.sources = {s["id"]: s for s in data["sources.json"]["sources"]}
        self.instruments = [data[f"instruments/{i}.json"] for i in ds.INSTRUMENTS]
        self.cross = data["cross_check.json"]
        self.reg_register = data["regulations.json"]
        self.as_of = data["sources.json"]["as_of"]

    def cite(self, sid: str, ref: str) -> str:
        s = self.sources[sid]
        return link(s["url"], f"{s['publisher']}, {ref}")

    def c(self, d: dict) -> str:
        return self.cite(d["source_id"], d["ref"])

    def src_name(self, sid: str) -> str:
        s = self.sources[sid]
        return link(s["url"], s["name"])

    def fact(self, f: dict) -> str:
        out = f"<li><p>{e(f['fact'])} {label(f['label'])}</p>"
        if f.get("quote"):
            out += quote(f["quote"])
        if f.get("source_id"):
            out += f'<p class="meta">Source: {self.c(f)}</p>'
        return out + note(f) + "</li>"

    def facts(self, items) -> str:
        return "<ul>" + "\n".join(self.fact(f) for f in items) + "</ul>"

    def clause(self, i: dict, x: dict, anchor=True) -> str:
        ident = f' id="clause-{e(x["id"])}"' if anchor else ""
        h = "h3" if anchor else "h5"
        amends = f" Amends {e(x['amends'])}." if x.get("amends") else ""
        return (f"<section{ident}><{h}>{e(x['section'])}: {e(x['heading'])}</{h}>"
                f'<p class="meta">Role: {e(x["role"])}.{amends} {label(x["label"])}</p>'
                f"{quote(x['quote'])}<p class=\"meta\">Source: {self.c(x)}</p>{note(x)}</section>")

    def assurance(self, a: dict) -> str:
        return (f"<section><p><strong>{e(a['speaker'])}</strong>, {e(a['date'])} {label(a['label'])}</p>"
                f"{quote(a['quote'])}<p class=\"meta\">Source: {self.c(a)}</p>{note(a)}</section>")

    def pair(self, i: dict, p: dict, prefix: str) -> str:
        cl = {x["id"]: x for x in i["clauses"]}
        aa = {x["id"]: x for x in i["assurances"]}
        left = "\n".join(self.clause(i, cl[k], anchor=False) for k in p["clause_ids"])
        right = "\n".join(self.assurance(aa[k]) for k in p["assurance_ids"])
        g = p["power_granted"]
        limits = "".join(f"<li>“{e(l)}”</li>" for l in g["limits"])
        out = (f'<article id="{e(prefix)}-{e(p["id"])}"><h3>{e(p["title"])}</h3>'
               f'<div class="pair"><div><h4>Clause</h4>{left}</div><div><h4>Official assurance or explanation</h4>{right}</div></div>')
        k = p.get("comparison")
        if k:
            claim = f"<p>Claim recorded: {e(k['claim'])} {label(k['label'])}</p>" if k.get("claim") else f"<p>{label(k['label'])}</p>"
            out += (f"<h4>Comparison</h4>{claim}<dl><dt>The clause states</dt><dd>{e(k['clause_states'])}</dd>"
                    f"<dt>The assurance states</dt><dd>{e(k['assurance_states'])}</dd>"
                    f"<dt>Difference recorded</dt><dd>{e(k['difference_recorded'])}</dd></dl>")
        out += (f'<div class="pair"><div><h4>Power granted</h4><p>{e(g["summary"])} {label(g["label"])}</p>'
                f"<p>Limits and qualifiers in the same text:</p><ul>{limits}</ul></div>"
                f"<div><h4>Enforcement observed</h4>{self.facts(p['enforcement'])}</div></div></article>")
        return out

    def commencement(self, i: dict) -> str:
        m = i["commencement"]
        out = (f"<p><strong>{e(m['state'])}.</strong> Status as published: “{e(m['status_as_published'])}” "
               f"{label(m['label'])}</p><p class=\"meta\">Source: {self.c(m)}, checked {e(i['checked'])}</p>"
               f"<p>Commencement rule, section {e(m['rule_section'])}:</p>{quote(m['rule_quote'])}"
               f"<p class=\"meta\">Source: {self.cite(m['rule_source_id'], 'section ' + m['rule_section'])}</p>")
        p = m.get("proclamation")
        if p:
            out += (f"<p>{e(p['title'])}, Government Gazette No. {e(p['gazette'])}, {e(p['date'])} {label(p['label'])}</p>"
                    f"{quote(p['quote'])}<p class=\"meta\">Source: {self.c(p)}</p>")
        return out + note(m)

    def court(self, i: dict, r: dict, prefix: str) -> str:
        also = "".join(f"; {self.c(a)}" for a in r.get("also", []))
        q = quote(r["quote"]) if r.get("quote") else ""
        return (f'<section id="{e(prefix)}-{e(r["id"])}"><h3>{e(r["parties"])}</h3>'
                f"<p>{e(r['court'])}. {e(r['case'])}. {e(r['date'])}. Status: {e(r['status'])} {label(r['label'])}</p>"
                f"<p>{e(r['outcome'])}</p>{q}<p class=\"meta\">Source: {self.c(r)}{also}</p>{note(r)}</section>")

    def related(self, i: dict) -> str:
        rows = [(e(r["title"]), e(r["gazette"]), e(r["date"]), e(r["status"]) + note(r), self.c(r), label(r["label"]))
                for r in i["related_instruments"]]
        return table(("Instrument", "Gazette", "Date", "Status", "Source", "Label"), rows)

    def discrepancies(self, i: dict) -> str:
        return "<ul>" + "".join(
            f"<li><strong>{e(d['topic'])}.</strong> {e(d['text'])} {label(d['label'])} "
            f"<span class=\"meta\">Sources: {'; '.join(self.c(s) for s in d['sources'])}</span></li>"
            for d in i["discrepancies"]) + "</ul>"

    def targets(self, t: dict) -> str:
        levels = [lv["level"] for lv in t["rows"][0]["levels"]]
        rows = []
        for r in t["rows"]:
            cells = [e(r["sector"])] + [e(f"{lv['male']} / {lv['female']} / {lv['total']}") for lv in r["levels"]]
            rows.append(cells + [e(r["disability"])])
        return (f"<h2 id=\"targets\">{e(t['title'])}</h2><p>Each cell gives male / female / total in percent. "
                f"{label(t['label'])}</p><p class=\"meta\">Source: {self.c(t)}</p>"
                + table(["Sector"] + levels + ["Disability"], rows))

    # Pages
    def home(self) -> str:
        I = self.instruments
        tot = lambda k: sum(len(i[k]) for i in I)
        ok = sum(s["status"] == "ok" for s in self.sources.values())
        rows = [(internal(ipath(i), iname(i)), e(i["topic"]), e(i["commencement"]["state"]),
                 e(len(i["clauses"])), e(len(i["pairs"])), e(len(i["court_rulings"]))) for i in I]
        return (f"<h1>{e(SITE_NAME)}</h1><p>{e(DESCRIPTION)}</p>"
                f"<p>Records checked on {e(self.as_of)}. This site is not legal advice.</p>"
                f"<p>{len(I)} instruments, {tot('clauses')} clauses, {tot('assurances')} official assurances or explanations, "
                f"{tot('pairs')} clause and assurance pairs and {tot('court_rulings')} court records, from {ok} reachable sources.</p>"
                + table(("Instrument", "Topic", "State", "Clauses", "Pairs", "Court records"), rows, "Instruments recorded")
                + f"<p>{internal('/assurances/', 'Clause and assurance register')} · {internal('/commencement/', 'Commencement tracker')} · "
                f"{internal('/courts/', 'Court rulings')} · {internal('/regulations/', 'Regulations and draft regulations')} · "
                f"{internal('/method/', 'Method and selection rule')}</p>")

    def index(self) -> str:
        out = ["<h1>Instruments</h1>"]
        for i in self.instruments:
            out.append(f"<section><h2>{internal(ipath(i), iname(i))}</h2><p>{e(i['summary'])}</p>"
                       f"<p class=\"meta\">Government Gazette No. {e(i['gazette'])}, {e(i['gazette_date'])}. "
                       f"{e(i['commencement']['state'])}. {internal('/data/instruments/' + i['id'] + '.json', 'JSON dataset')}</p></section>")
        return "\n".join(out)

    def instrument(self, i: dict) -> str:
        toc = [("commencement", "Commencement"), ("pairs", "Clause and assurance"), ("clauses", "All clauses"),
               ("courts", "Court rulings")]
        if i["related_instruments"]:
            toc.insert(3, ("related", "Related instruments"))
        if i["discrepancies"]:
            toc.append(("discrepancies", "Discrepancies"))
        out = [f"<h1>{e(iname(i))}</h1><p>{e(i['summary'])}</p>",
               f"<dl><dt>Government Gazette</dt><dd>No. {e(i['gazette'])}, {e(i['gazette_date'])}</dd>"
               f"<dt>Assented to</dt><dd>{e(i['assent'])}</dd><dt>Act text</dt><dd>{self.src_name(i['act_source_id'])}</dd>"
               f"<dt>Act page</dt><dd>{self.src_name(i['page_source_id'])}</dd>"
               f"<dt>Dataset</dt><dd>{internal('/data/instruments/' + i['id'] + '.json', 'JSON')}</dd></dl>",
               "<nav aria-label=\"On this page\"><ul>" + "".join(f'<li><a href="#{a}">{e(t)}</a></li>' for a, t in toc) + "</ul></nav>",
               f"<h2 id=\"commencement\">Commencement</h2>{self.commencement(i)}"]
        if i["enforcement"]:
            out.append(f"<h3>Enforcement observed</h3>{self.facts(i['enforcement'])}")
        out.append("<h2 id=\"pairs\">Clause and assurance</h2>")
        out += [self.pair(i, p, "pair") for p in i["pairs"]]
        out.append(f"<h2 id=\"clauses\">All clauses ({len(i['clauses'])})</h2>")
        out += [self.clause(i, x) for x in i["clauses"]]
        if "targets" in i:
            out.append(self.targets(i["targets"]))
        if i["related_instruments"]:
            out.append(f"<h2 id=\"related\">Related instruments</h2>{self.related(i)}")
        out.append("<h2 id=\"courts\">Court rulings</h2>")
        out += [self.court(i, r, "court") for r in i["court_rulings"]]
        if i["discrepancies"]:
            out.append(f"<h2 id=\"discrepancies\">Discrepancies recorded</h2>{self.discrepancies(i)}")
        if i["cross_links"]:
            out.append("<h2>Related records on sister sites</h2><ul>" + "".join(
                f"<li>{link(CROSS_LINK_SITES[l['site']][1], CROSS_LINK_SITES[l['site']][0])}: {e(l['reason'])}</li>"
                for l in i["cross_links"]) + "</ul>")
        return "\n".join(out)

    def clauses(self) -> str:
        out = ["<h1>Clause index</h1><p>Every clause recorded, by instrument. Each opens the full quotation.</p>"]
        for i in self.instruments:
            roles = Counter(x["role"] for x in i["clauses"])
            rows = [(internal(ipath(i), x["section"], "clause-" + x["id"]), e(x["heading"]), e(x["role"]), self.c(x))
                    for x in i["clauses"]]
            out.append(f"<h2>{internal(ipath(i), iname(i))}</h2><p>"
                       + e(", ".join(f"{k}: {v}" for k, v in sorted(roles.items()))) + "</p>"
                       + table(("Section", "Heading", "Role", "Source"), rows))
        return "\n".join(out)

    def assurances(self) -> str:
        out = ["<h1>Clause and assurance register</h1><p>Each entry shows the gazetted text beside the official "
               "assurance or explanation, and the power granted beside the enforcement observed.</p>"]
        for i in self.instruments:
            out.append(f"<h2 id=\"{e(i['id'])}\">{internal(ipath(i), iname(i))}</h2>")
            out += [self.pair(i, p, i["id"]) for p in i["pairs"]]
        return "\n".join(out)

    def commencement_page(self) -> str:
        rows = [(internal(ipath(i), iname(i)), e(i["commencement"]["state"]), e(i["commencement"]["status_as_published"]),
                 self.c(i["commencement"]), label(i["commencement"]["label"])) for i in self.instruments]
        out = ["<h1>Commencement tracker</h1>",
               table(("Instrument", "State", "Status as published", "Source", "Label"), rows),
               f"<p>See also {internal('/courts/', 'court rulings')}.</p>"]
        for i in self.instruments:
            out.append(f"<h2 id=\"{e(i['id'])}\">{e(iname(i))}</h2>{self.commencement(i)}")
            if i["related_instruments"]:
                out.append(f"<h3>Related instruments</h3>{self.related(i)}")
            if i["discrepancies"]:
                out.append(f"<h3>Discrepancies recorded</h3>{self.discrepancies(i)}")
        return "\n".join(out)

    def courts(self) -> str:
        rows = [(e(r["date"]), internal(ipath(i), iname(i)), e(r["court"]), e(r["case"]), e(r["status"]), label(r["label"]))
                for i in self.instruments for r in i["court_rulings"]]
        out = ["<h1>Court rulings</h1>", table(("Date", "Instrument", "Court", "Case", "Status", "Label"), rows),
               f"<p>See also the {internal('/commencement/', 'commencement tracker')}.</p>"]
        for i in self.instruments:
            out.append(f"<h2 id=\"{e(i['id'])}\">{e(iname(i))}</h2>")
            out += [self.court(i, r, i["id"]) for r in i["court_rulings"]]
        return "\n".join(out)

    def regulations(self) -> str:
        w = self.reg_register
        names = {i["id"]: i for i in self.instruments}
        regs = w["regulations"]
        provisions = sum(len(r["provisions"]) for r in regs)
        rows = [(e(r["date"]), e(r["title"]), e(f"{r['notice']}, Government Gazette No. {r['gazette']}"),
                 internal(ipath(names[r["instrument_id"]]), iname(names[r["instrument_id"]])), e(r["status"]),
                 e(len(r["provisions"])), label(r["label"])) for r in regs]
        out = ["<h1>Regulations and draft regulations</h1>",
               f"<p>{e(w['scope'])}</p>",
               f"<p>{len(regs)} regulations and draft regulations, {provisions} quoted provisions and "
               f"{len(w['court_records'])} court record, checked on {e(w['checked'])}. "
               f"{internal('/data/regulations.json', 'Register as JSON')}.</p>",
               "<p>A draft regulation is quoted as published for comment. It is not recorded as law in force.</p>",
               table(("Date", "Regulation", "Notice", "Linked instrument", "Status", "Provisions", "Label"), rows,
                     "Regulations recorded")]
        for r in regs:
            i = names[r["instrument_id"]]
            out.append(f'<section id="{e(r["id"])}"><h2>{e(r["title"])}</h2>')
            out.append(f'<p class="meta">{e(r["kind"])}. {e(r["notice"])}, Government Gazette No. {e(r["gazette"])}, '
                       f'{e(r["date"])}. Made under: {e(r["made_under"])}. Linked instrument: '
                       f'{internal(ipath(i), iname(i))}. Source: {self.src_name(r["source_id"])}.</p>')
            out.append(f'<p>Status: {e(r["status"])}. {label(r["label"])}</p>{quote(r["status_quote"])}'
                       f'<p class="meta">Source: {self.cite(r["status_source_id"], r["status_ref"])}</p>')
            out.append(note(r))
            if "note_source_id" in r:
                out.append(f'<p class="meta">Source for this note: {self.cite(r["note_source_id"], r["note_ref"])}</p>')
            for x in r["provisions"]:
                out.append(f'<article class="clause" id="{e(x["id"])}"><h3>{e(x["section"])}: {e(x["heading"])}</h3>'
                           f'<p class="meta">Role: {e(x["role"])}. {label(x["label"])}</p>{quote(x["quote"])}'
                           f'<p class="meta">Source: {self.c(x)}</p>{note(x)}</article>')
            out.append("</section>")
        out.append('<h2 id="court-records">Constitutional Court records</h2>')
        for x in w["court_records"]:
            i = names[x["instrument_id"]]
            out.append(f'<article class="court" id="{e(x["id"])}"><h3>{e(x["parties"])}</h3>'
                       f'<p class="meta">{e(x["court"])}. {e(x["case"])}. {e(x["date"])}. Status: {e(x["status"])}. '
                       f'Linked instrument: {internal(ipath(i), iname(i))}.</p>'
                       f'<p>{e(x["record"])} {label(x["label"])}</p><p class="meta">Source: {self.c(x)}</p>')
            if "reported_outcome" in x:
                out.append(f'<p>{e(x["reported_outcome"])}</p><p class="meta">Source: '
                           f'{self.cite(x["reported_source_id"], x["reported_ref"])}</p>')
            out.append(note(x) + "</article>")
        out.append('<h2 id="watcher">Gazette and Constitutional Court watcher</h2>'
                   "<p>New Gazette notices on gov.za and new items in the Constitutional Court repository can be checked "
                   "on demand by running the watcher script in the code repository, or by starting its GitHub Actions "
                   "workflow by hand. The watcher only lists candidate items for checking. It does not change the published "
                   "records, and it is not scheduled, so no overnight job runs. SAFLII is not checked while it refuses "
                   "automated reads.</p>")
        return "\n".join(out)

    def sources_page(self) -> str:
        ok = [s for s in self.sources.values() if s["status"] == "ok"]
        bad = [s for s in self.sources.values() if s["status"] != "ok"]
        rows = [(link(s["url"], s["name"]), e(s["publisher"]), e(KIND_TEXT[s["kind"]]), e(s["last_checked"]), e(s["notes"]))
                for s in ok]
        brows = [(e(s["name"]), e(s["publisher"]), e(s["unavailable_reason"]), e(s["last_checked"])) for s in bad]
        x = self.cross
        counts = "".join(f"<li>{e(c['value'])} {e(c['description'])} ({self.c(c)})</li>" for c in x["counts"])
        byid = {i["id"]: i for i in self.instruments}
        crows = [(e(r["entry"]), e(r["index_status"]) + " " + self.c(r),
                  e(r["primary_status"]) + " " + self.cite(r["primary_source_id"], r["primary_ref"]),
                  internal(ipath(byid[r["instrument_id"]]), iname(byid[r["instrument_id"]])), label(r["label"]))
                 for r in x["rows"]]
        return (f"<h1>Sources</h1><p>{len(ok)} sources were reachable and {len(bad)} were unavailable when checked on {e(self.as_of)}. "
                f"{internal('/data/sources.json', 'Source register as JSON')}.</p>"
                "<h2>Reachable sources</h2>" + table(("Source", "Publisher", "Kind", "Checked", "Notes"), rows)
                + "<h2>Unavailable sources</h2><p>These sources could not be read and are not cited.</p>"
                + table(("Source", "Publisher", "Reason", "Checked"), brows)
                + f"<h2 id=\"cross-check\">Secondary cross-check</h2><p>{e(x['index'])}, published by {e(x['publisher'])}, is used only as a "
                f"secondary cross-check. Its latest update is dated {e(x['latest_update'])} ({self.c(x['latest_update_source'])}).</p>"
                f"<p>That site's own counts:</p><ul>{counts}</ul>"
                f"<p>Its methodology says the index at present includes:</p>{quote(x['coverage']['quote'])}"
                f"<p class=\"meta\">Source: {self.c(x['coverage'])}</p>"
                + table(("Index entry", "Status in that index", "Status in the primary record", "Instrument", "Label"), crows))

    def method(self) -> str:
        labels = "".join(f"<dt>{label(k)}</dt><dd>{e(v)}</dd>" for k, v in LABELS.items())
        return (f"<h1>Method and selection rule</h1>"
                "<h2>Scope</h2><p>This site records statutes and the state powers they grant. It is not legal advice.</p>"
                f"<h2 id=\"selection\">Selection rule</h2><p>{e(SELECTION_RULE)}</p>"
                "<p>Coverage is limited to the records located in the sources listed on the "
                f"{internal('/sources/', 'sources page')} on the date checked. Official assurances and explanations are those "
                "located from the responsible department, the Presidency or Parliament. Where a court record could not be "
                "retrieved, the record is taken from another published source and says so.</p>"
                "<h2>Stance</h2><ul>"
                "<li>No editorialising. The site does not describe a power with words of approval or blame.</li>"
                "<li>Primary records first: the Gazette or Parliament text of an Act, the proclamation, the regulation and the court order. "
                "Media and advocacy pages are leads and are labelled as secondary or as a party to proceedings.</li>"
                "<li>Clauses and assurances are quoted with their qualifiers.</li>"
                "<li>Readings by critics and defenders are attributed to them and are not adopted.</li>"
                "<li>Where sources disagree, both are recorded as a discrepancy.</li></ul>"
                "<h2>How an entry reads</h2><p>The clause is shown beside the official assurance or explanation. "
                "The power granted is shown beside the enforcement observed. The limits listed under the power granted are "
                "words taken from the paired clauses. A Proven label on an assurance means the words were published; it does not "
                "assess whether the statement is correct.</p>"
                "<h2>Quotations</h2><p>Quotations keep the wording and spelling of the source. Line breaks are joined and page "
                "headers and margin line numbers are left out. Quotations from scanned documents were transcribed from the page images.</p>"
                f"<h2>Fact labels</h2><dl>{labels}</dl>"
                "<h2>Secondary cross-check</h2><p>racelaw.co.za is cited only as a secondary index. Counts taken from it are "
                "labelled as that site's counts.</p>"
                "<h2>Sister sites</h2><p>Profiles of office-bearers, tender records and public spending records are kept by "
                "sister watch sites and are linked rather than rebuilt here.</p>"
                "<h2>Data</h2><p>Each instrument has a JSON dataset linked from the "
                f"{internal('/instruments/', 'instruments page')}. Data and text: CC BY-SA 4.0. Software: AGPL-3.0. "
                "Official and third-party source material remains under its own terms.</p>")


def privacy_page() -> str:
    shared_html = SHARED_PRIVACY_PATH.read_text(encoding="utf-8")
    per_site_html = """<section id="about-this-site">
<h2>About this site</h2>

<h3>What this site is</h3>
<p>LawWatch SA is a draft site about South African statutes and state powers. It uses only publicly available sources. It records statutes and the state powers they grant. It is not legal advice. Our methodology is published on the <a href="/method/">Method</a> page.</p>

<h3>Sources</h3>
<ul>
<li>Primary records first: the Gazette or Parliament text of an Act, the proclamation, the regulation and the court order.</li>
<li>Official assurances and explanations from the responsible department, the Presidency or Parliament.</li>
<li>Media and advocacy pages, used as leads and labelled as secondary or as a party to proceedings.</li>
<li>racelaw.co.za, cited only as a secondary index.</li>
</ul>
<p>The sources are listed on the <a href="/sources/">sources page</a>.</p>

<h3>What this site publishes and holds</h3>
<p>Instruments, clauses, official assurances, commencement, court rulings and regulations. Quotations keep the wording and spelling of the source. Each instrument has a JSON dataset linked from the instruments page.</p>

<h3>Names and masking on this site</h3>
<p>The shared privacy rules above apply. The site's pages state no further masking rule specific to this site.</p>

<h3>Scores, ratings and replies</h3>
<p>This site does not publish scores or ratings.</p>

<h3>Visitor counter on this site</h3>
<p>This site uses the GoatCounter visitor counter on every page. No view count is shown on the pages.</p>

<h3>How long information stays</h3>
<p>Each build replaces the published pages. Earlier versions stay in the site's public repository history. E-mail sent to <a href="mailto:privacy@grokforum.site">privacy@grokforum.site</a> is kept in that mailbox while the request is handled.</p>

<h3>Corrections on this site</h3>
<p>Requests to correct or remove content, and privacy questions, go to <a href="mailto:privacy@grokforum.site">privacy@grokforum.site</a>.</p>
</section>
"""
    return f"""<h1>Privacy notice</h1>
{shared_html}
{per_site_html}"""


def canonical_url(path: str) -> str:
    return SITE_URL + path


def page_description(title: str) -> str:
    if title == "Home":
        return DESCRIPTION
    return f"{title}. {DESCRIPTION}"



SHARED_PRIVACY_PATH = ROOT / "shared" / "watch-privacy-shared-section.html"

def gc_pixel(path: str) -> str:
    norm = "/404/" if path == "/404.html" else path
    if not norm.startswith("/"):
        norm = "/" + norm
    if not norm.endswith("/"):
        norm = norm + "/"
    return f'<img src="https://grokforum.goatcounter.com/count?p=/lawwatch{norm}" alt="" width="1" height="1">'

def page(path: str, title: str, body: str) -> str:
    nav = "".join(
        f'<li><a href="{href}"{" aria-current=\"page\"" if href == path else ""}>{e(name)}</a></li>'
        for href, name in NAV
    )
    siblings = " · ".join(link(url, name) for name, url in SIBLINGS)
    return f"""<!doctype html>
<html lang="en-ZA">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="referrer" content="no-referrer">
<meta name="description" content="{e(page_description(title))}">
<link rel="canonical" href="{e(canonical_url(path))}">
<link rel="stylesheet" href="/assets/site.css">
<title>DRAFT · {e(title)} · {e(SITE_NAME)}</title>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<div class="draft" role="note"><p><strong>DRAFT.</strong> This site is an unfinished draft and is not published. It is not indexed. Every fact carries a source and a label.</p></div>
<header><p class="brand"><a href="/">{e(SITE_NAME)}</a></p>
<nav aria-label="Site"><ul>{nav}</ul></nav></header>
<main id="main">
{body}
</main>
<footer><p>Fact labels: Proven, Established, Alleged, Disputed, Not established (<a href="/method/">Method</a>). <a href="/privacy/">Privacy notice</a>. Not legal advice.</p>
<p>Privacy contact: <a href="mailto:{PRIVACY_EMAIL}">{PRIVACY_EMAIL}</a>.</p>
<p>Sister sites: {siblings}</p>
<p><a href="{e(WATCH_NETWORK_URL)}" rel="noopener noreferrer">{e(WATCH_NETWORK_TEXT)}</a></p>
<p>{e(LICENCE_LINE)}</p>
<p><abbr title="Errors and omissions excepted">E&amp;OE</abbr>. Findings are subject to the source data. Our methodology is published on the <a href="/method/">Method</a> page. Report errors to <a href="mailto:{PRIVACY_EMAIL}">{PRIVACY_EMAIL}</a>; confirmed errors will be retracted.</p>
{gc_pixel(path)}</footer>
</body>
</html>
"""


def not_found_page() -> str:
    """Custom 404 page: same head, DRAFT banner, navigation and footer notice as every other page."""
    body = ('<h1>Page not found</h1>\n<p>The page you asked for does not exist on this site. '
            '<a href="/">Back to the home page</a>.</p>')
    return page(NOT_FOUND_PATH, "Page not found", body)


def sitemap(as_of: str) -> str:
    urls = "".join(f"  <url>\n    <loc>{SITE_URL}{p}</loc>\n    <lastmod>{as_of}</lastmod>\n  </url>\n" for p in PAGE_PATHS)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n'


def llms(titles: dict, as_of: str) -> str:
    pages = "\n".join(f"- [{titles[p]}]({SITE_URL}{p})" for p in PAGE_PATHS)
    data = "\n".join(f"- [{f}]({SITE_URL}/data/{f})" for f in DATA_FILES)
    return (f"# {SITE_NAME}\n\n> {DESCRIPTION}\n\n"
            "Status: DRAFT (not indexed; robots.txt Disallow: /; noindex, nofollow)\n"
            f"Data as of: {as_of}\n"
            "Software: AGPL-3.0. Data and text: CC BY-SA 4.0. Closed or proprietary use requires a written agreement (see COMMERCIAL.md). "
            "Official and third-party source material remains under its own terms.\n"
            f"Static HTML with no JavaScript. Not legal advice.\nContact: {PRIVACY_EMAIL}\n\n## Pages\n\n{pages}\n\n"
            f"## Machine-readable\n\n- [Sitemap]({SITE_URL}/sitemap.xml)\n- [Site manifest]({SITE_URL}/manifest.json)\n{data}\n")


def manifest(data_dir: Path, as_of: str) -> dict:
    return {
        "schema": "lawwatch.manifest/v1",
        "site_id": "lawwatch",
        "name": SITE_NAME,
        "status": "DRAFT",
        "data_as_of": as_of,
        "cadence_days": None,
        "indexable": False,
        "methodology_url": f"{SITE_URL}/method/",
        "privacy_url": f"{SITE_URL}/privacy/",
        "sitemap_url": f"{SITE_URL}/sitemap.xml",
        "llms_url": f"{SITE_URL}/llms.txt",
        "licence_code": "AGPL-3.0",
        "licence_data": "CC BY-SA 4.0",
        "commercial_terms": "COMMERCIAL.md",
        "contact": PRIVACY_EMAIL,
        "pages": list(PAGE_PATHS),
        "datasets": [
            {"id": f[:-5], "file": f"data/{f}",
             "sha256": hashlib.sha256((data_dir / f).read_bytes()).hexdigest(),
             "published_in_site": True}
            for f in DATA_FILES
        ],
    }


def render(data_dir: Path = DATA_DIR) -> dict:
    """Return every output file as {relative path: bytes}."""
    data_dir = Path(data_dir)
    failures = popia_gate.check_tree(data_dir)
    if failures:
        raise SystemExit("data gate failed:\n" + "\n".join(failures))
    data = {name: json.loads((data_dir / name).read_text(encoding="utf-8")) for name in DATA_FILES}
    s = Site(data)
    bodies = {
        "/": s.home(),
        "/instruments/": s.index(),
        "/clauses/": s.clauses(),
        "/assurances/": s.assurances(),
        "/commencement/": s.commencement_page(),
        "/courts/": s.courts(),
        "/regulations/": s.regulations(),
        "/sources/": s.sources_page(),
        "/method/": s.method(),
        "/privacy/": privacy_page(),
    }
    titles = dict(NAV)
    for i in s.instruments:
        bodies[ipath(i)] = s.instrument(i)
        titles[ipath(i)] = iname(i)
    files = {f"{p.lstrip('/')}index.html": page(p, titles[p], bodies[p]) for p in PAGE_PATHS}
    files.update({
        "assets/site.css": CSS,
        "robots.txt": ROBOTS_TXT,
        "sitemap.xml": sitemap(s.as_of),
        "llms.txt": llms(titles, s.as_of),
        "manifest.json": json.dumps(manifest(data_dir, s.as_of), indent=2) + "\n",
        "404.html": not_found_page(),
    })
    out = {k: v.encode("utf-8") for k, v in files.items()}
    for f in DATA_FILES:
        out[f"data/{f}"] = (data_dir / f).read_bytes()
    return out


def build(out: Path = DEFAULT_OUT, data_dir: Path = DATA_DIR) -> Path:
    out = Path(out)
    files = render(data_dir)
    if out.exists():
        if not (out / "robots.txt").is_file() and any(out.iterdir()):
            raise SystemExit("output directory exists and does not look like a previous build")
        shutil.rmtree(out)
    for rel in sorted(files):
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(files[rel])
    return out


def main(argv) -> int:
    out = build(Path(argv[1]) if len(argv) > 1 else DEFAULT_OUT)
    print(f"built {len(PAGE_PATHS)} pages and 404.html in {out.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
