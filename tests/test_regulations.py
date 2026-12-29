"""RFC-004: regulations register, regulations page and on-demand watcher."""
import copy
import json
import re
from pathlib import Path

import pytest

import build_site
import data_schemas as ds
import popia_gate
import watch_sources as ws
from lw_common import DATA_DIR

ROOT = Path(__file__).resolve().parent.parent
REGS = json.loads((DATA_DIR / "regulations.json").read_text(encoding="utf-8"))
SOURCES = {s["id"]: s for s in json.loads((DATA_DIR / "sources.json").read_text(encoding="utf-8"))["sources"]}


def text(page: Path) -> str:
    import html
    t = page.read_text(encoding="utf-8")
    return html.unescape(re.sub(r"<[^>]+>", " ", t))


def test_regulations_counts_and_links():
    regs = REGS["regulations"]
    assert len(regs) == 5
    assert sum(len(r["provisions"]) for r in regs) == 27
    assert len(REGS["court_records"]) == 1
    assert [r["id"] for r in regs] == [
        "ee-regulations-2025", "sasa-admission-regulations-draft-2025", "sasa-capacity-regulations-draft-2025",
        "sasa-neis-regulations-draft-2026", "bbbee-regulations-draft-amended-2026"]
    assert sum(r["status"] == "In force" for r in regs) == 1
    assert sum(r["status"] == "Draft" for r in regs) == 4
    for r in regs:
        assert r["instrument_id"] in ds.INSTRUMENTS
        for sid in (r["source_id"], r["status_source_id"]):
            assert SOURCES[sid]["kind"] == "primary"
        for p in r["provisions"]:
            assert SOURCES[p["source_id"]]["kind"] == "primary"
            assert "gov.za" in SOURCES[p["source_id"]]["publisher"]


def test_drafts_are_not_recorded_as_in_force():
    for r in REGS["regulations"]:
        if r["kind"] == "Draft regulation":
            assert r["status"] == "Draft"
            assert "intend" in r["status_quote"].lower() or "for public commentary" in r["status_quote"].lower()


def test_court_record_does_not_quote_unlocated_order():
    c = REGS["court_records"][0]
    assert c["case"] == "CCT 86/26" and c["date"] == "2026-05-22"
    assert c["source_id"] == "cc-orders-2027"
    assert "not located" in c["note"]


def test_regulations_page(built):
    page = built / "regulations" / "index.html"
    t = text(page)
    assert "5 regulations and draft regulations, 27 quoted provisions and 1 court record" in t
    # RFC-005: reader wording on the regulations page.
    raw = page.read_text(encoding="utf-8")
    assert "<p>National regulations and draft regulations made under the Acts recorded on this site" in raw
    assert "<caption>Regulations recorded</caption>" in raw
    assert '<a href="/data/regulations.json">Register as JSON</a>' in raw
    assert "The Employment Equity instrument page quotes regulations 9(1), 9(13), 9(14) and 10(6)." in t
    assert "This matter is also recorded as court record c2 on the Employment Equity instrument page" in t
    assert not (built / "data" / ("wa" + "ve2.json")).exists()
    for r in REGS["regulations"]:
        assert r["title"] in t
        assert f'id="{r["id"]}"' in page.read_text(encoding="utf-8")
        for p in r["provisions"]:
            assert p["quote"] in t
    assert "CCT 86/26" in t
    assert "not scheduled, so no overnight job runs" in t
    assert 'href="/regulations/"' in (built / "index.html").read_text(encoding="utf-8")
    assert "/regulations/" in (built / "sitemap.xml").read_text(encoding="utf-8")
    assert "/regulations/" in (built / "llms.txt").read_text(encoding="utf-8")
    assert (built / "data" / "regulations.json").read_bytes() == (DATA_DIR / "regulations.json").read_bytes()


def mutate(tmp_path, fn):
    d = tmp_path / "data"
    import shutil
    shutil.copytree(DATA_DIR, d)
    doc = json.loads((d / "regulations.json").read_text(encoding="utf-8"))
    fn(doc)
    (d / "regulations.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return d


@pytest.mark.parametrize("fn", [
    lambda d: d["regulations"].pop(),
    lambda d: d["regulations"][0]["provisions"].pop(),
    lambda d: d["court_records"].clear(),
    lambda d: d["regulations"][1].__setitem__("status", "In force"),
    lambda d: d["regulations"][0].__setitem__("instrument_id", "unknown-act"),
    lambda d: d["regulations"][0].__setitem__("gazette", "5251"),
    lambda d: d["regulations"][0]["provisions"][0].__setitem__("role", "opinion"),
    lambda d: d["regulations"][0].__setitem__("extra", "x"),
    lambda d: d["court_records"][0].pop("reported_ref"),
    lambda d: d["regulations"][1].__setitem__("id", d["regulations"][0]["id"]),
])
def test_regulations_schema_fails_closed(tmp_path, fn):
    d = mutate(tmp_path, fn)
    assert popia_gate.check_tree(d)


def test_regulations_secondary_regulation_source_fails(tmp_path):
    def fn(d):
        d["regulations"][0]["source_id"] = "ee-labour"
    d = mutate(tmp_path, fn)
    fails = popia_gate.check_tree(d)
    assert any("regulation text is not from a primary source" in f for f in fails)


def test_missing_regulations_fails(data_copy):
    (data_copy / "regulations.json").unlink()
    assert any("regulations.json missing" in f for f in popia_gate.check_tree(data_copy))


GOVZA = '''<div><a href="/documents/notices/employment-equity-amendment-regulations" hreflang="en">Employment Equity: Amendment of Regulations</a>
<span><time datetime="2026-12-20T12:00:00Z">20 December 2026</time></span></div>
<div><a href="/documents/notices/pharmacy-rules" hreflang="en">Pharmacy: Rules &amp; fees</a>
<time datetime="2026-12-19T12:00:00Z">19 December 2026</time></div>
<div><a href="/documents/notices/bbbee-call" hreflang="en">Broad-Based Black Economic Empowerment (B-BBEE): Call for nominations</a></div>'''


def cc(names):
    return json.dumps({"_embedded": {"searchResult": {"page": {"totalPages": 1}, "_embedded": {"objects": [
        {"_embedded": {"indexableObject": {"name": n, "handle": f"20.500.12144/{i}",
                                           "metadata": {"dc.identifier.casenumber": [{"value": f"CCT {i}/26"}]}}}}
        for i, n in enumerate(names, 1)]}}}}).encode()


def fake_getter(govza=GOVZA, court=None):
    court = court if court is not None else cc(["A v Minister of Health (National Health Insurance Act)", "B v C"])

    def get(url):
        if url.startswith("https://www.gov.za/"):
            return govza.encode() if "page=0" in url else b"<html></html>"
        if url.startswith("https://collections.concourt.org.za/"):
            return court
        raise AssertionError(url)
    return get


def test_watcher_lists_candidates_only(tmp_path):
    before = {p: p.read_bytes() for p in DATA_DIR.rglob("*") if p.is_file()}
    rep = ws.watch(3, 100, getter=fake_getter())
    assert rep["errors"] == []
    assert [c["instruments"] for c in rep["gazette_candidates"]] == [["employment-equity-amendment-act-2022"], ["bbbee-act-2003"]]
    assert [c["instruments"] for c in rep["concourt_candidates"]] == [["nhi-act-2023"]]
    assert rep["concourt_candidates"][0]["url"].startswith("https://collections.concourt.org.za/handle/")
    assert before == {p: p.read_bytes() for p in DATA_DIR.rglob("*") if p.is_file()}
    assert "candidates for review only" in ws.render_text(rep)


def test_watcher_keyword_boundaries():
    assert ws.match("National Health Insurance Act") == ["nhi-act-2023"]
    assert ws.match("NHI") == ["nhi-act-2023"]
    assert ws.match("enhancements") == []
    assert ws.match("South African Schools Act: regulations") == ["bela-act-2024"]


def test_watcher_reports_fetch_failure():
    def bad(url):
        raise ws.WatchError("HTTP 503")
    rep = ws.watch(2, 10, getter=bad)
    assert rep["errors"] and "gov.za" in rep["errors"][0]
    assert "ERROR" in ws.render_text(rep)


def test_watcher_bad_repository_response_fails():
    rep = ws.watch(1, 10, getter=fake_getter(court=b"not json"))
    assert any("unexpected repository response" in e for e in rep["errors"])


def test_watcher_refuses_other_hosts():
    with pytest.raises(ws.WatchError):
        ws.fetch("https://example.com/")
    with pytest.raises(ws.WatchError):
        ws.fetch("http://www.gov.za/documents/notices")


def test_watcher_workflow_is_manual_only():
    wf = (ROOT / ".github" / "workflows" / "watch.yml").read_text(encoding="utf-8")
    assert "workflow_dispatch" in wf
    assert not re.search(r"^\s*(schedule|cron|push|pull_request)", wf, re.M)
    assert "permissions:\n  contents: read" in wf
    assert "persist-credentials: false" in wf
    for use in re.findall(r"uses: \S+", wf):
        assert re.fullmatch(r"uses: [^@]+@[0-9a-f]{40}", use)
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "schedule" not in ci and "watch_sources" not in ci


# SHA-256 of every regulations-register status quote and provision quote, checked against the Gazette text.
PINNED_QUOTES = {
    "ee-regulations-2025:status": "58190d7893f976ed838430cf47aba446e62b9d5c8f15cc05f3e8412e6e70095f",
    "ee-regs-repeal": "037f8c4daab85a3bec0c46e8ced0ff90320ec70e84d077b366fa1da54a916fae",
    "ee-regs-notice": "a15f79162a4abf93f1196214ffd4c21e2ca5f1fc68bc464c6e386bfa50507c28",
    "ee-regs-9-7": "1cfe4728952c39fbbeb8a1768d465b861039004d8a39b58aa27848900439bc99",
    "ee-regs-9-10": "2707ec555ee08ac86a575b997d664a45e16dc249710b4799894f3d3b330fee9f",
    "ee-regs-16-4": "1b2ad202c6329b909b6bd759601f88b141165788b32d705063cb211f2d6628ed",
    "ee-regs-16-5": "f30f4f92393cbfb3ded367df54df562f862a17e0e4861c4fefe6cb4aff8ed8ee",
    "ee-regs-16-7": "bccf4542ac1fbbe833af7d2ac372acc7cc3bab679b05457c98159c05c808a0d5",
    "ee-regs-17-2": "9c4efd0a96460a48777aa2c82f217cba7dbfd64e88ec67f3e735b7cce0d85751",
    "ee-regs-17-3": "28ab66baa92bd7e586905124962baa90275fa510907115ef3eca654ee82371e6",
    "sasa-admission-regulations-draft-2025:status": "31b31448f6dd908c2c09e48f29fbf20f429fbb01a46844aa652f2d7c55918d92",
    "adm-2": "05508566333b4d1c6511149d6f1c5b3a2bee11c4d54ef2b56b262cba155b368f",
    "adm-6-1": "5ce3e34cc18098f88262557e42397af0ce1ccedc555c7f99241b35167a307670",
    "adm-6-5": "009bd9f4369c93afb256cc791db054bc2590f00babb8d468f867bac43079ea30",
    "adm-9": "2f56c6e7f2986fe5f0abffb1717fef2b1ad1893f222f9a4715a59e5381b53a21",
    "adm-17-1": "047f02cb54cc3e62bb3f4754e3f35ca666a01650f2178c6bff836d68a15afc21",
    "adm-17-2": "5d372472b7c1d776c9534282aed65125436d2fd19e654ee99fe4942081a63b58",
    "adm-21-1": "40e33bd0ee1d2945b2df4e926799621a975e2f2a1407878cd4de48d176a08b24",
    "sasa-capacity-regulations-draft-2025:status": "a41b474ee1f4ea73ab4ac3f0aafbf9aac27315a8d6a82faec65d2295393669e1",
    "cap-2": "87e36041e17fc10287eb76be48ede915d9125380b067b3511198cf0d0b7a0941",
    "cap-6": "829ab0c1df582cdd0af6ac63ef8df61b43d752df9aa591e45a0e2a266fcd3b02",
    "cap-11": "e3ff65b1280676b3b0e00ffc39800474419d7b7e01623c960662f98b9e1fd197",
    "sasa-neis-regulations-draft-2026:status": "e7359cb5481f636d5fe37deafbfc73af7cce53a12fb6b37fe05182496c6b591d",
    "neis-4": "085e05917a50267a91381080ac0246c0e431000f43dfbc5c2522d6e48705c986",
    "neis-13-1": "be446a4037ecc85ceeec00aa6ee8a6934eef02da2762ada75b3662ba5c0feb44",
    "neis-14": "0a32bbe6ce3a828cab49758273329246a52cf6a0ffd42cfa86d8e781bf392f01",
    "neis-ext": "85ed99d75bdda44d14d4397c9b018eb59d16944e29a6e24a8e251a2b81dbd65d",
    "bbbee-regulations-draft-amended-2026:status": "59e711eac220329dd733fa4b7521c6b9d26f5ecbbdc12bfe4398b50e403b9fd2",
    "bbbee-draft-notice": "c63d1aba7a0c437d8faac0f333de845cfa2fce9af580a1234347630439371f4e",
    "bbbee-draft-1": "964ea8e909982134b5ecfb3e3ac1ca8a9c0868c6b09aa445f5e88bbae5ce2a54",
    "bbbee-draft-12-1-b": "f4e4d2fdc2d8dcd581f45c9b648c146b7ee632600d034117dc065af884d35958",
    "bbbee-draft-20-1": "5fc161ec954bc81451a22a663737af5d4ed35bad85124e1e397b7db51b0a2799",
}

ATTRIBUTION = {
    "ee-cct-86-26": (
        "The Minister of Employment and Labour's statement of 28 May 2026 describes the Constitutional Court as having dismissed Part A of the application.",
        "The same statement later says that on 22 May 2026 the Constitutional Court ruled that",
    ),
}


def current_regulations() -> dict:
    return json.loads((DATA_DIR / "regulations.json").read_text(encoding="utf-8"))


def check_pinned_quotes(doc: dict) -> None:
    import hashlib
    found = {}
    for r in doc["regulations"]:
        found[r["id"] + ":status"] = r["status_quote"]
        for p in r["provisions"]:
            found[p["id"]] = p["quote"]
    actual = {k: hashlib.sha256(q.encode("utf-8")).hexdigest() for k, q in found.items()}
    changed = sorted(k for k in set(actual) | set(PINNED_QUOTES) if actual.get(k) != PINNED_QUOTES.get(k))
    assert not changed, f"Regulations-register quotations differ from the pinned text: {changed}"


def check_minister_attribution(doc: dict) -> None:
    courts = {c["id"]: c for c in doc["court_records"]}
    for cid, phrases in ATTRIBUTION.items():
        c = courts[cid]
        outcome = c.get("reported_outcome", "")
        assert outcome.startswith(phrases[0]), f"{cid}: reported outcome must be attributed to the Minister of Employment and Labour"
        for phrase in phrases[1:]:
            assert phrase in outcome, f"{cid}: reported outcome lost the attribution to the Minister's statement"
        assert c.get("reported_source_id") == "ee-meth-cc"


def test_regulations_quotes_are_pinned():
    doc = current_regulations()
    check_pinned_quotes(doc)
    assert len(PINNED_QUOTES) == 32


@pytest.mark.parametrize("key", sorted(PINNED_QUOTES))
def test_altered_regulations_quote_fails(key):
    doc = current_regulations()
    for r in doc["regulations"]:
        if key == r["id"] + ":status":
            r["status_quote"] += " altered"
        for p in r["provisions"]:
            if p["id"] == key:
                p["quote"] += " altered"
    with pytest.raises(AssertionError, match="differ from the pinned text"):
        check_pinned_quotes(doc)


def test_court_outcome_attributed_to_minister(built):
    doc = current_regulations()
    check_minister_attribution(doc)
    c = doc["court_records"][0]
    assert c["reported_outcome"] in text(built / "regulations" / "index.html")


@pytest.mark.parametrize("mode", ["remove first", "remove second", "remove all"])
def test_removed_minister_attribution_fails(mode):
    doc = current_regulations()
    c = doc["court_records"][0]
    first, second = ATTRIBUTION[c["id"]]
    if mode == "remove first":
        c["reported_outcome"] = c["reported_outcome"].replace(first, "")
    elif mode == "remove second":
        c["reported_outcome"] = c["reported_outcome"].replace(second, "On 22 May 2026 the Constitutional Court ruled that")
    else:
        c.pop("reported_outcome")
    with pytest.raises(AssertionError):
        check_minister_attribution(doc)


def test_capacity_extension_source_is_linked(built):
    doc = current_regulations()
    section = (built / "regulations" / "index.html").read_text(encoding="utf-8")
    start = section.index('<section id="sasa-capacity-regulations-draft-2025">')
    section = section[start:section.index("</section>", start)]
    s = SOURCES["bela-cap-ext"]
    assert s["url"] == "https://www.gov.za/sites/default/files/gcis_document/202512/53810gon6912.pdf"
    assert s["kind"] == "primary" and s["status"] == "ok"
    assert f'href="{s["url"]}"' in section
    r = next(x for x in doc["regulations"] if x["id"] == "sasa-capacity-regulations-draft-2025")
    assert r["note_source_id"] == "bela-cap-ext"


@pytest.mark.parametrize("key", ["note_source_id", "note_ref"])
def test_incomplete_note_citation_fails(tmp_path, key):
    d = mutate(tmp_path, lambda d: d["regulations"][2].pop(key))
    assert any("note citation needs" in f for f in popia_gate.check_tree(d))
