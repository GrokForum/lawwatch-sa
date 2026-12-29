"""RFC-005: public wording. No internal build or process wording on public surfaces."""
import json
import shutil
from pathlib import Path

import pytest

import public_wording as pw
import site_gate
from lw_common import ROOT

# Terms are assembled from pieces so this file itself carries no internal wording.
W = "Wa" + "ve"
S = "sli" + "ce"
P = "pi" + "lot"
PH = "pha" + "se"
RV = "review" + "er"


def labels(text, kind="text"):
    return [label for _, label in pw.scan_text(text, kind)]


BUILT_CASES = [
    ("regulations/index.html", "<h1>Regulations and draft regulations</h1>", f"<h1>{W} 2, first {S}</h1>"),
    ("regulations/index.html", "<caption>Regulations recorded</caption>", f"<caption>Regulations recorded in {W} 2</caption>"),
    ("regulations/index.html", ">Register as JSON<", f">{W} 2 register as JSON<"),
    ("data/regulations.json", "The Employment Equity instrument page quotes", f"{W} 1 quoted"),
    ("manifest.json", '"id": "regulations"', f'"id": "{W.lower()}2"'),
    ("llms.txt", "regulations.json](", f"{W.lower()}2.json]("),
    ("method/index.html", "</main>", f"<p>{RV} notes</p></main>"),
    ("index.html", "</main>", f"<p>{P} run</p></main>"),
    ("index.html", "</main>", f"<p>next {PH}</p></main>"),
    ("index.html", "</main>", f"<p>{"P" + "M"} notes</p></main>"),
    ("index.html", "</main>", f"<p>{W.upper()}S</p></main>"),
    ("index.html", "</main>", f"<p>&#{ord(W[0])};{W[1:]} 2</p></main>"),
    ("sitemap.xml", "</urlset>", f"<!-- {S} -->\n</urlset>"),
]


def test_repository_and_build_have_no_internal_wording(built):
    assert pw.scan_tree(ROOT) == []
    assert pw.scan_tree(built) == []


def test_gate_passes_on_clean_site(site):
    assert site_gate.check_site(site, deterministic=False) == []


@pytest.mark.parametrize("rel,old,new", BUILT_CASES)
def test_internal_wording_on_built_site_fails(site, rel, old, new):
    p = site / rel
    text = p.read_text(encoding="utf-8")
    assert old in text, (rel, old)
    p.write_text(text.replace(old, new, 1), encoding="utf-8")
    failures = site_gate.check_site(site, deterministic=False)
    assert any("internal wording" in f and rel in f for f in failures), failures


def test_internal_wording_in_built_file_name_fails(site):
    shutil.copy(site / "data" / "regulations.json", site / "data" / f"{W.lower()}2.json")
    failures = site_gate.check_site(site, deterministic=False)
    assert any("internal wording in file name" in f for f in failures), failures


@pytest.mark.parametrize("rel", ["STATUS.md", "README.md", "changes/RFC-002-baseline.md",
                                 "pipeline/build_site.py", "tests/test_regulations.py"])
def test_internal_wording_in_repository_fails(site, tmp_path, rel):
    repo = tmp_path / "repo"
    shutil.copytree(ROOT, repo, ignore=shutil.ignore_patterns(".git", "build", "__pycache__", ".pytest_cache"))
    assert site_gate.check_site(site, deterministic=False, repo_root=repo) == []
    p = repo / rel
    p.write_text(p.read_text(encoding="utf-8") + f"\n{W} 2 first {S}\n", encoding="utf-8")
    failures = site_gate.check_site(site, deterministic=False, repo_root=repo)
    assert any(f.startswith(f"repository:{rel}:") and "internal wording" in f for f in failures), failures


def test_internal_wording_in_repository_file_name_fails(site, tmp_path):
    repo = tmp_path / "repo"
    shutil.copytree(ROOT, repo, ignore=shutil.ignore_patterns(".git", "build", "__pycache__", ".pytest_cache"))
    (repo / "changes" / f"RFC-009-{W.lower()}3.md").write_text("record\n", encoding="utf-8")
    failures = site_gate.check_site(site, deterministic=False, repo_root=repo)
    assert any("internal wording in file name" in f for f in failures), failures


def test_missing_repository_fails_closed(site, tmp_path):
    failures = site_gate.check_site(site, deterministic=False, repo_root=tmp_path / "missing")
    assert any("directory missing" in f for f in failures), failures


def test_legal_phase_wording_is_not_blocked():
    quoted = f"this Act must be implemented over two phases. {PH.title()} 1 runs first; it is phased in, phase-in by phase-in."
    assert labels(f"<p>Phases: phased, phase-in.</p><blockquote><p>{quoted}</p></blockquote>", "html") == []
    doc = {"clauses": [{"quote": quoted, "note": "phased approach"}], "status_quote": f"{PH.title()} 2"}
    assert labels(json.dumps(doc), "json") == []


def test_standalone_phase_outside_quotations_is_blocked():
    assert labels(f"<p>Build {PH} 2</p><blockquote><p>{PH.title()} 1</p></blockquote>", "html") == ["build-stage label"]
    assert labels(json.dumps({"note": f"{PH} 2"}), "json") == ["build-stage label"]
    assert labels(f"{PH} 2", "text") == ["build-stage label"]


def test_quoted_source_text_does_not_hide_other_terms():
    assert labels(f"<blockquote><p>{W} 2</p></blockquote>", "html") == ["build-stage label"]


def test_ordinary_words_are_not_blocked():
    text = ("The owner's land; ownership; User-agent: *; HTTP 403 with a bot-check page; management agents; "
            "judicial review; policy reviews; requests go to the contact address; 3 pm; PMG; wavelets.")
    assert labels(text) == []


def test_approval_codes_and_message_ids_are_blocked():
    assert labels("G" + "O") == ["approval code"]
    assert labels("t" + "70" + "u") == ["message id"]
    assert labels("/" + "work" + "space/x") == ["internal path"]
