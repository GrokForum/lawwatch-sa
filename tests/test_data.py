import copy
import json
import re

import pytest

import data_schemas as ds
from lw_common import DATA_DIR, LABELS


def load(name):
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def inst(i):
    return load(f"instruments/{i}.json")


ALL = [inst(i) for i in ds.INSTRUMENTS]
REGS = json.loads((DATA_DIR / "regulations.json").read_text(encoding="utf-8"))
SOURCES = load("sources.json")["sources"]
BY_ID = {s["id"]: s for s in SOURCES}


def clause(i, section):
    return next(c for c in inst(i)["clauses"] if c["section"] == section)


def test_six_instruments():
    assert len(ds.INSTRUMENTS) == 6
    assert sorted(p.stem for p in (DATA_DIR / "instruments").glob("*.json")) == sorted(ds.INSTRUMENTS)


@pytest.mark.parametrize("key,total", [("clauses", 473), ("assurances", 94), ("pairs", 34), ("court_rulings", 21),
                                       ("related_instruments", 26), ("discrepancies", 10)])
def test_pinned_totals(key, total):
    assert sum(len(d[key]) for d in ALL) == total


def test_pinned_source_counts():
    assert len(SOURCES) == 155
    assert sum(s["status"] == "ok" for s in SOURCES) == 145
    assert sum(s["status"] == "unavailable" for s in SOURCES) == 10


@pytest.mark.parametrize("name", list(ds.VALIDATORS))
def test_schema_passes(name):
    assert ds.VALIDATORS[name](load(name)) == []


@pytest.mark.parametrize("i", ds.INSTRUMENTS)
@pytest.mark.parametrize("key", ["clauses", "assurances", "pairs", "court_rulings"])
def test_dropped_record_fails(i, key):
    d = inst(i)
    d[key].pop()
    assert ds.validate_instrument(d, i)


@pytest.mark.parametrize("mutate", [
    lambda d: d.update(extra=1),
    lambda d: d.pop("summary"),
    lambda d: d["clauses"][0].update(label="Likely"),
    lambda d: d["clauses"][0].update(role="other"),
    lambda d: d["clauses"][0].update(quote=""),
    lambda d: d["clauses"][0].update(id="Bad Id"),
    lambda d: d["clauses"][1].update(id=d["clauses"][0]["id"]),
    lambda d: d["assurances"][0].update(date="2025-13-01"),
    lambda d: d["pairs"][0]["clause_ids"].append("nope"),
    lambda d: d["pairs"][0]["assurance_ids"].append("nope"),
    lambda d: d["pairs"][0]["power_granted"]["limits"].append("words not in the clause"),
    lambda d: d["pairs"][0].update(enforcement=[]),
    lambda d: d["pairs"][0]["enforcement"].append({"fact": "x", "label": "Proven"}),
    lambda d: d["commencement"].update(state="Maybe"),
    lambda d: d["cross_links"].append({"site": "elsewhere", "reason": "x"}),
    lambda d: d.update(gazette="12"),
    lambda d: d["clauses"][0].update(quote="bad\ufffdtext"),
])
def test_instrument_schema_rejects(mutate):
    d = inst("expropriation-act-2024")
    mutate(d)
    assert ds.validate_instrument(d, "expropriation-act-2024")


def test_targets_must_add_up():
    d = inst("employment-equity-amendment-act-2022")
    assert len(d["targets"]["rows"]) == 18
    d["targets"]["rows"][0]["levels"][0]["total"] += 5
    assert ds.validate_instrument(d)


@pytest.mark.parametrize("url", ["http://www.gov.za/", "javascript:alert(1)", "https://example.org/",
                                 "https://www.gov.za.example.org/", "https://www.gov.za:8443/",
                                 'https://www.gov.za/"x', "https://www.gov.za/ x", "//www.gov.za/"])
def test_unsafe_urls(url):
    assert not ds.safe_url(url)


def test_sources_schema_rejects():
    base = load("sources.json")
    d = copy.deepcopy(base); d["sources"].pop()
    assert ds.validate_sources(d)
    d = copy.deepcopy(base); d["sources"][0]["http_status"] = 404
    assert ds.validate_sources(d)
    d = copy.deepcopy(base); d["sources"][-1].pop("unavailable_reason")
    assert ds.validate_sources(d)
    d = copy.deepcopy(base)
    next(s for s in d["sources"] if s["id"] == "racelaw")["kind"] = "primary"
    assert ds.validate_sources(d)


def test_unavailable_sources_registered_and_uncited():
    bad = {s["id"] for s in SOURCES if s["status"] == "unavailable"}
    assert "saflii" in bad and BY_ID["saflii"]["http_status"] == 403
    assert BY_ID["gpw"]["kind"] == "reference"
    for d in ALL:
        used = set(ds.source_ids_used(d))
        assert not used & bad
        assert all(BY_ID[u]["kind"] in ds.CITABLE_KINDS for u in used)
    assert not set(ds.source_ids_used(REGS)) & bad


def test_every_citable_source_is_used():
    used = set().union(*(set(ds.source_ids_used(d)) for d in ALL), set(ds.source_ids_used(REGS)))
    assert used == {s["id"] for s in SOURCES if s["kind"] in ds.CITABLE_KINDS}


def test_racelaw_only_cross_check():
    rl = [s for s in SOURCES if "racelaw.co.za" in s["url"]]
    assert len(rl) == 3 and all(s["kind"] == "cross-check" for s in rl)
    cc = load("cross_check.json")
    assert [c["value"] for c in cc["counts"]] == [324, 122, 145]
    assert cc["latest_update"] == "2025-06-11"


def test_labels_are_the_five():
    assert list(LABELS) == ["Proven", "Established", "Alleged", "Disputed", "Not established"]


def test_instrument_identity():
    want = {"expropriation-act-2024": ("13 of 2024", "51964"), "nhi-act-2023": ("20 of 2023", "50664"),
            "bela-act-2024": ("32 of 2024", "51258"), "employment-equity-amendment-act-2022": ("4 of 2022", "48418"),
            "bbbee-act-2003": ("53 of 2003", "25899"), "public-procurement-act-2024": ("28 of 2024", "50967")}
    for i, (n, g) in want.items():
        d = inst(i)
        assert (d["number"], d["gazette"]) == (n, g)
        assert d["assent"] <= d["gazette_date"]


def test_expropriation_s12_3():
    q = clause("expropriation-act-2024", "12(3)")["quote"]
    assert q.startswith("It may be just and equitable for nil compensation to be paid where land is expropriated in the "
                        "public interest, having regard to all relevant circumstances, including but not limited to—")
    assert "including, but not limited to" not in q
    assert all(f"({x})" in q for x in "abcd")


def test_expropriation_covers_all_sections():
    d = inst("expropriation-act-2024")
    secs = {int(re.match(r"\d+", c["section"]).group()) for c in d["clauses"]}
    assert secs == set(range(1, 32))
    assert d["commencement"]["status_as_published"] == "To be proclaimed."
    quotes = " ".join(a["quote"] for a in d["assurances"])
    assert "not a confiscation instrument" in quotes
    assert "allows arbitrary seizure of land without compensation or judicial oversight is false" in quotes
    assert any(p.get("comparison", {}).get("label") == "Disputed" for p in d["pairs"])


def test_nhi():
    d = inst("nhi-act-2023")
    secs = {int(re.match(r"\d+", c["section"]).group()) for c in d["clauses"]}
    assert secs == set(range(1, 60))
    assert clause("nhi-act-2023", "33")["quote"].startswith("Once National Health Insurance has been fully implemented")
    assert d["commencement"]["rule_section"] == "59(1)"
    assert d["commencement"]["state"] == "Not in operation"
    r = next(r for r in d["court_rulings"] if "[2026] ZACC 44" in r["case"])
    assert BY_ID[r["source_id"]]["url"].startswith("https://collections.concourt.org.za/")
    assert r["label"] == "Proven" and r.get("quote")


def test_bela():
    d = inst("bela-act-2024")
    m = d["commencement"]
    assert m["status_as_published"].startswith("29 December 2024")
    assert m["proclamation"]["gazette"] == "51836" and m["proclamation"]["date"] == "2024-12-24"
    assert "date of publication of this Proclamation" in m["proclamation"]["quote"]
    assert any(x["topic"] == "Commencement date" for x in d["discrepancies"])
    targets = {c.get("amends") or c["section"] for c in d["clauses"]}
    assert any("5(1)" in t for t in targets) and any("6(2)" in t for t in targets)
    assert "SASA 5(2)" in targets and "SASA 6(1)" in targets


def test_employment_equity():
    d = inst("employment-equity-amendment-act-2022")
    assert "reasonable grounds for not complying with the EE targets" in clause(d["id"], "GN 6124 para 3.3")["quote"]
    assert any(r["title"].startswith("GN 6124") and r["date"] == "2025-04-15" for r in d["related_instruments"])
    assert "1 January 2025" in d["commencement"]["proclamation"]["quote"]


def test_bbbee():
    d = inst("bbbee-act-2003")
    assert sum("Code" in r["title"] or "Charter" in r["title"] for r in d["related_instruments"]) >= 11
    assert "not exceeding 10 years" in clause(d["id"], "13O(3)")["quote"]


def test_procurement():
    d = inst("public-procurement-act-2024")
    assert d["commencement"]["state"] == "Declared invalid"
    r = d["court_rulings"][0]
    assert r["date"] == "2026-09-17" and "[2026] ZACC 37" in r["case"]
    assert r["quote"] == "It is declared that the Act was adopted in a manner inconsistent with the Constitution and is consequently invalid."
    assert "without suspending the declaration" in d["enforcement"][0]["quote"]
    secs = {c["section"] for c in d["clauses"]}
    assert {"PPPFA s 2(1)", "PPR 2022 reg 4(2)", "PPR 2022 reg 5(2)", "PFMA s 38(1)(a)(iii)", "MFMA s 111",
            "Constitution s 217(2)"} <= secs
    assert "a maximum of 20 points may be allocated for specific goals" in clause(d["id"], "PPPFA s 2(1)")["quote"]


def test_every_instrument_has_safeguards_or_limits():
    for d in ALL:
        roles = {c["role"] for c in d["clauses"]}
        assert "power" in roles and roles & {"safeguard", "limit"}


def test_quotes_have_no_page_furniture():
    for d in ALL:
        for c in d["clauses"]:
            assert not re.search(r"GOVERNMENT GAZETTE|STAATSKOERANT|Page \d+ of|This gazette is also", c["quote"])
