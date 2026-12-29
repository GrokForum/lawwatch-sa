"""Schemas for the LawWatch SA datasets.

Each validator returns a list of problems. Unknown or missing fields, empty
text, unknown labels, unsafe addresses and changed record counts are problems.
"""
import re
from datetime import date
from urllib.parse import urlsplit

from lw_common import CROSS_LINK_SITES, LABELS

INSTRUMENTS = (
    "expropriation-act-2024",
    "nhi-act-2023",
    "bela-act-2024",
    "employment-equity-amendment-act-2022",
    "bbbee-act-2003",
    "public-procurement-act-2024",
)
# Pinned record counts: clauses, assurances, pairs, court rulings, related instruments, discrepancies.
COUNTS = {
    "expropriation-act-2024": (63, 8, 4, 3, 0, 0),
    "nhi-act-2023": (105, 23, 8, 3, 0, 1),
    "bela-act-2024": (82, 19, 5, 3, 2, 1),
    "employment-equity-amendment-act-2022": (34, 11, 5, 6, 3, 2),
    "bbbee-act-2003": (70, 18, 6, 3, 17, 3),
    "public-procurement-act-2024": (119, 15, 6, 3, 4, 3),
}
COUNT_KEYS = ("clauses", "assurances", "pairs", "court_rulings", "related_instruments", "discrepancies")
SOURCE_COUNTS = {"ok": 145, "unavailable": 10}
CROSS_CHECK_ROWS = 5
TARGET_ROWS = 18

ALLOWED_HOSTS = frozenset({
    "bhekisisa.org", "bowmanslaw.com", "collections.concourt.org.za", "iol.co.za", "lawlibrary.org.za",
    "pestalozzi.org", "pmg.org.za", "racelaw.co.za", "sheriahub.com", "www.artikels.afriforum.co.za",
    "www.bbbeecommission.co.za", "www.businessday.co.za", "www.concourt.org.za", "www.conviction.co.za",
    "www.education.gov.za", "www.fedsas.org.za", "www.gov.za", "www.gpwonline.co.za", "www.health.gov.za",
    "www.labour.gov.za", "www.moneyweb.co.za", "www.moonstone.co.za", "www.neasa.co.za", "www.news24.com",
    "www.parliament.gov.za", "www.polity.org.za", "www.presidency.gov.za", "www.saflii.org",
    "www.sanews.gov.za", "www.thedtic.gov.za", "www3.saflii.org",
})
CITABLE_KINDS = frozenset({"primary", "secondary", "party"})
SOURCE_KINDS = CITABLE_KINDS | {"cross-check", "reference", "unavailable"}
ROLES = frozenset({"power", "condition", "safeguard", "limit", "definition", "commencement", "purpose"})
STATES = frozenset({"In operation", "Not in operation", "Declared invalid"})
ID_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\ufffd\ue000-\uf8ff]")


def safe_url(url) -> bool:
    if not isinstance(url, str) or any(ch.isspace() or ch in '<>"\'\\' for ch in url):
        return False
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    return (parts.scheme == "https" and parts.hostname in ALLOWED_HOSTS and port is None
            and parts.username is None and parts.password is None)


class Check:
    def __init__(self, name):
        self.name = name
        self.errors = []

    def err(self, where, msg):
        self.errors.append(f"{self.name}: {where}: {msg}")

    def obj(self, v, where, required, optional=()):
        if not isinstance(v, dict):
            self.err(where, "not an object")
            return False
        missing = [k for k in required if k not in v]
        extra = [k for k in v if k not in required and k not in optional]
        if missing:
            self.err(where, f"missing {missing}")
        if extra:
            self.err(where, f"unknown {extra}")
        return not missing

    def text(self, v, where, allow_empty=False):
        if not isinstance(v, str) or (not allow_empty and not v.strip()):
            self.err(where, "not text")
            return False
        if CONTROL_RE.search(v) or v != v.strip():
            self.err(where, "control character or stray whitespace")
        return True

    def texts(self, d, where, keys):
        for k in keys:
            if k in d:
                self.text(d[k], f"{where}.{k}")

    def label(self, d, where):
        if d.get("label") not in LABELS:
            self.err(where, "unknown label")

    def day(self, v, where, year_range=False):
        if year_range and isinstance(v, str) and re.fullmatch(r"20\d\d/\d\d", v):
            return
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
                raise ValueError
            date.fromisoformat(v)
        except (TypeError, ValueError):
            self.err(where, "not a date")

    def ident(self, v, where):
        if not isinstance(v, str) or not ID_RE.fullmatch(v):
            self.err(where, "bad id")

    def items(self, v, where, minimum=0):
        if not isinstance(v, list):
            self.err(where, "not a list")
            return []
        if len(v) < minimum:
            self.err(where, "too few items")
        return [(f"{where}[{i}]", x) for i, x in enumerate(v)]

    def unique(self, rows, where):
        ids = [r.get("id") for r in rows if isinstance(r, dict)]
        if len(ids) != len(set(ids)):
            self.err(where, "duplicate id")

    def cite(self, v, where):
        if self.obj(v, where, ("source_id", "ref")):
            self.texts(v, where, ("source_id", "ref"))

    def head(self, doc, schema):
        if doc.get("schema") != schema:
            self.err("schema", "wrong schema")
        self.day(doc.get("as_of"), "as_of")


def validate_sources(doc):
    c = Check("sources.json")
    if not c.obj(doc, "root", ("schema", "as_of", "sources")):
        return c.errors
    c.head(doc, "lawwatch.sources/v1")
    base = ("id", "name", "publisher", "url", "kind", "status", "http_status", "last_checked", "notes")
    tally = {"ok": 0, "unavailable": 0}
    urls = []
    for w, s in c.items(doc["sources"], "sources", 1):
        if not c.obj(s, w, base, ("unavailable_reason",)):
            continue
        c.ident(s["id"], w)
        c.texts(s, w, ("name", "publisher"))
        c.text(s["notes"], f"{w}.notes", allow_empty=True)
        c.day(s["last_checked"], w)
        if not safe_url(s["url"]):
            c.err(w, "unsafe or unexpected address")
        urls.append(s["url"])
        if s["kind"] not in SOURCE_KINDS:
            c.err(w, "unknown kind")
        status = s["status"]
        if status not in tally:
            c.err(w, "unknown status")
            continue
        tally[status] += 1
        if status == "ok":
            if s["http_status"] != 200 or s["kind"] == "unavailable" or "unavailable_reason" in s:
                c.err(w, "reachable source must have HTTP 200")
        else:
            if s["kind"] != "unavailable" or s["http_status"] == 200 or not isinstance(s["http_status"], int):
                c.err(w, "unavailable source mislabelled")
            c.text(s.get("unavailable_reason"), f"{w}.unavailable_reason")
        if isinstance(s["url"], str) and urlsplit(s["url"]).hostname == "racelaw.co.za" and s["kind"] != "cross-check":
            c.err(w, "racelaw.co.za may only be a cross-check")
    c.unique(doc["sources"] if isinstance(doc["sources"], list) else [], "sources")
    if len(urls) != len(set(map(str, urls))):
        c.err("sources", "duplicate address")
    if tally != SOURCE_COUNTS:
        c.err("sources", f"counts {tally} differ from pinned counts")
    return c.errors


def _fact(c, f, w):
    if not c.obj(f, w, ("fact", "label"), ("source_id", "ref", "quote", "note")):
        return
    c.texts(f, w, ("fact", "source_id", "ref", "quote", "note"))
    c.label(f, w)
    if ("source_id" in f) != ("ref" in f):
        c.err(w, "source and reference must go together")
    if "source_id" not in f and (f["label"] != "Not established" or "note" not in f or "quote" in f):
        c.err(w, "fact without a source")


def validate_instrument(doc, expected=None):
    c = Check(f"instruments/{expected or 'unknown'}.json")
    keys = ("schema", "as_of", "id", "title", "number", "gazette", "gazette_date", "assent", "act_source_id",
            "page_source_id", "topic", "summary", "checked", "commencement", "clauses", "assurances", "pairs",
            "related_instruments", "enforcement", "court_rulings", "discrepancies", "cross_links")
    if not c.obj(doc, "root", keys, ("targets",)):
        return c.errors
    c.head(doc, "lawwatch.instrument/v1")
    if doc["id"] not in INSTRUMENTS or (expected and doc["id"] != expected):
        c.err("id", "unexpected instrument")
        return c.errors
    c.texts(doc, "root", ("title", "number", "gazette", "act_source_id", "page_source_id", "topic", "summary"))
    for k in ("gazette_date", "assent", "checked"):
        c.day(doc[k], k)
    if not re.fullmatch(r"\d+ of (19|20)\d\d", str(doc["number"])) or not re.fullmatch(r"\d{5}", str(doc["gazette"])):
        c.err("number", "bad Act or Gazette number")
    for k, n in zip(COUNT_KEYS, COUNTS[doc["id"]]):
        if not isinstance(doc[k], list) or len(doc[k]) != n:
            c.err(k, f"count differs from pinned count {n}")

    m = doc["commencement"]
    mk = ("state", "status_as_published", "source_id", "ref", "rule_section", "rule_quote", "rule_source_id", "label")
    if c.obj(m, "commencement", mk, ("proclamation", "note")):
        c.texts(m, "commencement", mk[:-1] + ("note",))
        c.label(m, "commencement")
        if m["state"] not in STATES:
            c.err("commencement", "unknown state")
        if "proclamation" in m:
            p = m["proclamation"]
            pk = ("title", "gazette", "date", "quote", "source_id", "ref", "label")
            if c.obj(p, "proclamation", pk):
                c.texts(p, "proclamation", pk[:-1])
                c.day(p["date"], "proclamation")
                c.label(p, "proclamation")

    clauses = {}
    for w, x in c.items(doc["clauses"], "clauses", 1):
        ck = ("id", "section", "heading", "role", "quote", "source_id", "ref", "label")
        if not c.obj(x, w, ck, ("note", "amends")):
            continue
        c.ident(x["id"], w)
        c.texts(x, w, ck[1:-1] + ("note", "amends"))
        c.label(x, w)
        if x["role"] not in ROLES:
            c.err(w, "unknown role")
        clauses[x["id"]] = x
    assurances = {}
    for w, x in c.items(doc["assurances"], "assurances", 1):
        ak = ("id", "speaker", "date", "quote", "source_id", "ref", "label")
        if not c.obj(x, w, ak, ("note",)):
            continue
        c.ident(x["id"], w)
        c.texts(x, w, ak[1:-1] + ("note",))
        c.day(x["date"], w)
        c.label(x, w)
        assurances[x["id"]] = x
    paired = set()
    for w, x in c.items(doc["pairs"], "pairs", 1):
        pk = ("id", "title", "clause_ids", "assurance_ids", "power_granted", "enforcement")
        if not c.obj(x, w, pk, ("comparison",)):
            continue
        c.ident(x["id"], w)
        c.text(x["title"], w)
        quoted = []
        for ww, i in c.items(x["clause_ids"], f"{w}.clause_ids", 1):
            if i not in clauses:
                c.err(ww, "unknown clause")
            else:
                quoted.append(str(clauses[i]["quote"]))
        for ww, i in c.items(x["assurance_ids"], f"{w}.assurance_ids", 1):
            if i not in assurances:
                c.err(ww, "unknown assurance")
            paired.add(i)
        g = x["power_granted"]
        if c.obj(g, f"{w}.power_granted", ("summary", "limits", "label")):
            c.text(g["summary"], f"{w}.summary")
            c.label(g, f"{w}.power_granted")
            for ww, lim in c.items(g["limits"], f"{w}.limits", 1):
                if c.text(lim, ww) and not any(lim in q for q in quoted):
                    c.err(ww, "limit is not quoted from a paired clause")
        for ww, f in c.items(x["enforcement"], f"{w}.enforcement", 1):
            _fact(c, f, ww)
        if "comparison" in x:
            k = x["comparison"]
            kk = ("clause_states", "assurance_states", "difference_recorded", "label")
            if c.obj(k, f"{w}.comparison", kk, ("claim",)):
                c.texts(k, f"{w}.comparison", kk[:-1] + ("claim",))
                c.label(k, f"{w}.comparison")
    if set(assurances) - paired:
        c.err("assurances", "assurance not shown in any pair")
    for w, x in c.items(doc["related_instruments"], "related_instruments"):
        rk = ("title", "gazette", "date", "status", "source_id", "ref", "label")
        if c.obj(x, w, rk, ("note",)):
            c.texts(x, w, rk[:-1] + ("note",))
            c.day(x["date"], w)
            c.label(x, w)
    for w, f in c.items(doc["enforcement"], "enforcement"):
        _fact(c, f, w)
    for w, x in c.items(doc["court_rulings"], "court_rulings", 1):
        ck = ("id", "court", "parties", "case", "date", "status", "outcome", "source_id", "ref", "label")
        if not c.obj(x, w, ck, ("quote", "note", "also")):
            continue
        c.ident(x["id"], w)
        c.texts(x, w, ck[1:-1] + ("quote", "note"))
        c.day(x["date"], w, year_range=True)
        c.label(x, w)
        for ww, a in c.items(x.get("also", []), f"{w}.also"):
            c.cite(a, ww)
    for w, x in c.items(doc["discrepancies"], "discrepancies"):
        if c.obj(x, w, ("topic", "text", "sources", "label")):
            c.texts(x, w, ("topic", "text"))
            c.label(x, w)
            for ww, a in c.items(x["sources"], f"{w}.sources", 1):
                c.cite(a, ww)
    for w, x in c.items(doc["cross_links"], "cross_links"):
        if c.obj(x, w, ("site", "reason")):
            c.text(x["reason"], w)
            if x["site"] not in CROSS_LINK_SITES:
                c.err(w, "unknown sister site")
    for k in ("clauses", "assurances", "pairs", "court_rulings"):
        if isinstance(doc[k], list):
            c.unique(doc[k], k)
    if ("targets" in doc) != (doc["id"] == "employment-equity-amendment-act-2022"):
        c.err("targets", "targets table misplaced")
    if "targets" in doc:
        t = doc["targets"]
        tk = ("title", "unit", "source_id", "ref", "label", "rows")
        if c.obj(t, "targets", tk):
            c.texts(t, "targets", tk[:4])
            c.label(t, "targets")
            rows = c.items(t["rows"], "targets.rows", 1)
            if len(rows) != TARGET_ROWS:
                c.err("targets", "row count differs")
            for w, r in rows:
                if not c.obj(r, w, ("sector", "levels", "disability")):
                    continue
                c.text(r["sector"], w)
                if not isinstance(r["disability"], (int, float)) or not 0 <= r["disability"] <= 100:
                    c.err(w, "bad disability target")
                levels = c.items(r["levels"], w, 1)
                if len(levels) != 4:
                    c.err(w, "expected four levels")
                for ww, lv in levels:
                    if not c.obj(lv, ww, ("level", "male", "female", "total")):
                        continue
                    c.text(lv["level"], ww)
                    nums = [lv[k] for k in ("male", "female", "total")]
                    if not all(isinstance(n, (int, float)) and 0 <= n <= 100 for n in nums) or abs(nums[0] + nums[1] - nums[2]) > 0.11:
                        c.err(ww, "targets do not add up")
    return c.errors


def validate_cross_check(doc):
    c = Check("cross_check.json")
    keys = ("schema", "as_of", "index", "publisher", "latest_update", "latest_update_source", "counts", "coverage", "rows")
    if not c.obj(doc, "root", keys):
        return c.errors
    c.head(doc, "lawwatch.cross_check/v1")
    c.texts(doc, "root", ("index", "publisher"))
    c.day(doc["latest_update"], "latest_update")
    c.cite(doc["latest_update_source"], "latest_update_source")
    for w, x in c.items(doc["counts"], "counts", 1):
        if c.obj(x, w, ("value", "description", "source_id", "ref")):
            c.texts(x, w, ("description", "source_id", "ref"))
            if not isinstance(x["value"], int) or x["value"] < 0:
                c.err(w, "bad count")
    cv = doc["coverage"]
    if c.obj(cv, "coverage", ("quote", "source_id", "ref", "label")):
        c.texts(cv, "coverage", ("quote", "source_id", "ref"))
        c.label(cv, "coverage")
    rows = c.items(doc["rows"], "rows", 1)
    if len(rows) != CROSS_CHECK_ROWS:
        c.err("rows", "count differs from pinned count")
    rk = ("instrument_id", "entry", "index_status", "primary_status", "source_id", "ref", "primary_source_id", "primary_ref", "label")
    for w, x in rows:
        if c.obj(x, w, rk):
            c.texts(x, w, rk[:-1])
            c.label(x, w)
            if x["instrument_id"] not in INSTRUMENTS:
                c.err(w, "unknown instrument")
    return c.errors


REGS_REGULATIONS = 5
REGS_PROVISIONS = 27
REGS_COURT_RECORDS = 1
REG_STATUSES = frozenset({"In force", "Draft"})
REG_KINDS = frozenset({"Regulation", "Draft regulation"})


def validate_regulations(doc):
    """Regulations register: regulations linked to the recorded Acts, and court records."""
    c = Check("regulations.json")
    if not c.obj(doc, "root", ("schema", "as_of", "checked", "scope", "regulations", "court_records")):
        return c.errors
    c.head(doc, "lawwatch.regulations/v1")
    c.day(doc["checked"], "checked")
    c.text(doc["scope"], "scope")
    regs = c.items(doc["regulations"], "regulations", 1)
    if len(regs) != REGS_REGULATIONS:
        c.err("regulations", "count differs from pinned count")
    provisions = 0
    rk = ("id", "instrument_id", "title", "notice", "gazette", "date", "kind", "status", "status_quote",
          "status_source_id", "status_ref", "made_under", "source_id", "label", "provisions")
    for w, r in regs:
        if not c.obj(r, w, rk, ("note", "note_source_id", "note_ref")):
            continue
        c.ident(r["id"], w)
        c.texts(r, w, tuple(k for k in rk[1:] if k not in ("provisions", "label")) + ("note", "note_source_id", "note_ref"))
        nc = [k for k in ("note_source_id", "note_ref") if k in r]
        if nc and (len(nc) != 2 or "note" not in r):
            c.err(w, "note citation needs a note, a source and a reference")
        c.day(r["date"], w)
        c.label(r, w)
        if r["instrument_id"] not in INSTRUMENTS:
            c.err(w, "unknown instrument")
        if r["status"] not in REG_STATUSES or r["kind"] not in REG_KINDS:
            c.err(w, "unknown status or kind")
        elif (r["status"] == "Draft") != (r["kind"] == "Draft regulation"):
            c.err(w, "draft status and kind must agree")
        if not re.fullmatch(r"[0-9]{5}", str(r["gazette"])):
            c.err(w, "bad Gazette number")
        rows = c.items(r["provisions"], f"{w}.provisions", 1)
        provisions += len(rows)
        for ww, x in rows:
            pk = ("id", "section", "heading", "role", "quote", "source_id", "ref", "label")
            if not c.obj(x, ww, pk, ("note",)):
                continue
            c.ident(x["id"], ww)
            c.texts(x, ww, pk[1:-1] + ("note",))
            c.label(x, ww)
            if x["role"] not in ROLES:
                c.err(ww, "unknown role")
        c.unique([x for _, x in rows if isinstance(x, dict)], f"{w}.provisions")
    if provisions != REGS_PROVISIONS:
        c.err("regulations", "provision count differs from pinned count")
    c.unique([r for _, r in regs if isinstance(r, dict)], "regulations")
    courts = c.items(doc["court_records"], "court_records", 1)
    if len(courts) != REGS_COURT_RECORDS:
        c.err("court_records", "count differs from pinned count")
    ck = ("id", "instrument_id", "court", "parties", "case", "date", "status", "record", "source_id", "ref", "label")
    for w, x in courts:
        if not c.obj(x, w, ck, ("reported_outcome", "reported_source_id", "reported_ref", "note")):
            continue
        c.ident(x["id"], w)
        c.texts(x, w, ck[1:-1] + ("reported_outcome", "reported_source_id", "reported_ref", "note"))
        c.day(x["date"], w)
        c.label(x, w)
        if x["instrument_id"] not in INSTRUMENTS:
            c.err(w, "unknown instrument")
        rep = [k for k in ("reported_outcome", "reported_source_id", "reported_ref") if k in x]
        if rep and len(rep) != 3:
            c.err(w, "reported outcome, source and reference must go together")
    c.unique([x for _, x in courts if isinstance(x, dict)], "court_records")
    ids = [x.get("id") for _, r in regs if isinstance(r, dict) for x in r.get("provisions", []) if isinstance(x, dict)]
    ids += [r.get("id") for _, r in regs if isinstance(r, dict)] + [x.get("id") for _, x in courts if isinstance(x, dict)]
    if len(ids) != len(set(ids)):
        c.err("root", "duplicate id across the register")
    return c.errors


VALIDATORS = {"sources.json": validate_sources, "cross_check.json": validate_cross_check, "regulations.json": validate_regulations}
for _i in INSTRUMENTS:
    VALIDATORS[f"instruments/{_i}.json"] = (lambda d, i=_i: validate_instrument(d, i))


def source_ids_used(value):
    if isinstance(value, dict):
        for k, v in value.items():
            if k.endswith("source_id"):
                yield v
            else:
                yield from source_ids_used(v)
    elif isinstance(value, list):
        for v in value:
            yield from source_ids_used(v)
