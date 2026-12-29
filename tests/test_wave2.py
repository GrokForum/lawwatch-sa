"""RFC-004: Wave 2 register, regulations page and on-demand watcher."""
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
WAVE2 = json.loads((DATA_DIR / "wave2.json").read_text(encoding="utf-8"))
SOURCES = {s["id"]: s for s in json.loads((DATA_DIR / "sources.json").read_text(encoding="utf-8"))["sources"]}


def text(page: Path) -> str:
    import html
    t = page.read_text(encoding="utf-8")
    return html.unescape(re.sub(r"<[^>]+>", " ", t))


def test_wave2_counts_and_links():
    regs = WAVE2["regulations"]
    assert len(regs) == 5
    assert sum(len(r["provisions"]) for r in regs) == 27
    assert len(WAVE2["court_records"]) == 1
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
    for r in WAVE2["regulations"]:
        if r["kind"] == "Draft regulation":
            assert r["status"] == "Draft"
            assert "intend" in r["status_quote"].lower() or "for public commentary" in r["status_quote"].lower()


def test_court_record_does_not_quote_unlocated_order():
    c = WAVE2["court_records"][0]
    assert c["case"] == "CCT 86/26" and c["date"] == "2026-05-22"
    assert c["source_id"] == "cc-orders-2027"
    assert "not located" in c["note"]


def test_regulations_page(built):
    page = built / "regulations" / "index.html"
    t = text(page)
    assert "5 regulations and draft regulations, 27 quoted provisions and 1 court record" in t
    for r in WAVE2["regulations"]:
        assert r["title"] in t
        assert f'id="{r["id"]}"' in page.read_text(encoding="utf-8")
        for p in r["provisions"]:
            assert p["quote"] in t
    assert "CCT 86/26" in t
    assert "not scheduled, so no overnight job runs" in t
    assert 'href="/regulations/"' in (built / "index.html").read_text(encoding="utf-8")
    assert "/regulations/" in (built / "sitemap.xml").read_text(encoding="utf-8")
    assert "/regulations/" in (built / "llms.txt").read_text(encoding="utf-8")
    assert (built / "data" / "wave2.json").read_bytes() == (DATA_DIR / "wave2.json").read_bytes()


def mutate(tmp_path, fn):
    d = tmp_path / "data"
    import shutil
    shutil.copytree(DATA_DIR, d)
    doc = json.loads((d / "wave2.json").read_text(encoding="utf-8"))
    fn(doc)
    (d / "wave2.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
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
def test_wave2_schema_fails_closed(tmp_path, fn):
    d = mutate(tmp_path, fn)
    assert popia_gate.check_tree(d)


def test_wave2_secondary_regulation_source_fails(tmp_path):
    def fn(d):
        d["regulations"][0]["source_id"] = "ee-labour"
    d = mutate(tmp_path, fn)
    fails = popia_gate.check_tree(d)
    assert any("regulation text is not from a primary source" in f for f in fails)


def test_missing_wave2_fails(data_copy):
    (data_copy / "wave2.json").unlink()
    assert any("wave2.json missing" in f for f in popia_gate.check_tree(data_copy))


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
