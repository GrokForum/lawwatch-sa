import hashlib
import html
import json

from pathlib import Path
import pytest

import build_site
import data_schemas as ds
import popia_gate
import site_gate
from lw_common import PRIVACY_RULES

META = '<meta name="robots" content="noindex, nofollow">'


def edit(site, rel, old, new):
    p = site / rel
    text = p.read_text(encoding="utf-8")
    assert old in text
    p.write_text(text.replace(old, new, 1), encoding="utf-8")


def gate(site):
    return site_gate.check_site(site, deterministic=False)


def test_built_site_passes(built):
    assert site_gate.check_site(built) == []
    assert site_gate.main(["x", str(built)]) == 0


def test_page_count():
    assert len(site_gate.HTML_PAGES) == 16


@pytest.mark.parametrize("rel", site_gate.HTML_PAGES)
def test_every_page_is_draft(built, rel):
    text = (built / rel).read_text(encoding="utf-8")
    assert META in text.split("</head>")[0]
    assert '<div class="draft"' in text


def test_robots(built):
    assert (built / "robots.txt").read_text(encoding="utf-8") == "User-agent: *\nDisallow: /\n"


def test_changes_not_published(built):
    assert not (built / "changes").exists() and not (built / "STATUS.md").exists()


def test_build_is_deterministic(built, tmp_path):
    again = build_site.build(tmp_path / "again")
    files = sorted(p.relative_to(built) for p in built.rglob("*") if p.is_file())
    assert files == sorted(p.relative_to(again) for p in again.rglob("*") if p.is_file())
    for f in files:
        assert (built / f).read_bytes() == (again / f).read_bytes()


def test_altered_output_fails_determinism(site):
    edit(site, "index.html", "Instruments recorded", "Instruments listed")
    assert gate(site) == []
    assert any("differs from a fresh build" in f for f in site_gate.check_site(site))


def test_build_refuses_bad_data(data_copy, tmp_path):
    (data_copy / "sources.json").write_text("{}", encoding="utf-8")
    out = tmp_path / "out"
    with pytest.raises(SystemExit):
        build_site.build(out, data_copy)
    assert not out.exists()


def test_build_refuses_foreign_directory(tmp_path):
    (tmp_path / "keep.txt").write_text("x", encoding="utf-8")
    with pytest.raises(SystemExit):
        build_site.build(tmp_path)
    assert (tmp_path / "keep.txt").exists()


def test_method_page(built):
    text = (built / "method/index.html").read_text(encoding="utf-8")
    assert build_site.e(build_site.SELECTION_RULE) in text
    assert "not legal advice" in text
    for k in ("Proven", "Established", "Alleged", "Disputed", "Not established"):
        assert f">{k}<" in text


def test_privacy_rules_rendered(built):
    p = site_gate.parse_page((built / "privacy/index.html").read_text(encoding="utf-8"))
    assert list(PRIVACY_RULES) in p.ordered_lists


@pytest.mark.parametrize("i", ds.INSTRUMENTS)
def test_every_quote_is_rendered(built, i):
    d = json.loads((build_site.DATA_DIR / f"instruments/{i}.json").read_text(encoding="utf-8"))
    text = (built / f"instruments/{i}/index.html").read_text(encoding="utf-8")
    for x in d["clauses"] + d["assurances"]:
        assert build_site.e(x["quote"]) in text
    reg = (built / "assurances/index.html").read_text(encoding="utf-8")
    for p in d["pairs"]:
        assert f'id="{i}-{p["id"]}"' in reg


def test_unavailable_sources_not_linked(built):
    src = json.loads((build_site.DATA_DIR / "sources.json").read_text(encoding="utf-8"))["sources"]
    pages = "".join((built / r).read_text(encoding="utf-8") for r in site_gate.HTML_PAGES)
    for s in src:
        if s["status"] == "unavailable":
            assert build_site.e(s["url"]) not in pages


def test_escaping():
    assert build_site.e('<img src=x onerror="a">') == "&lt;img src=x onerror=&quot;a&quot;&gt;"
    assert build_site.link("https://www.gov.za/", "<b>").endswith("&lt;b&gt;</a>")
    assert "<script" not in build_site.quote("<script>alert(1)</script>")


@pytest.mark.parametrize("url", ["javascript:alert(1)", "data:text/html,x", "https://example.org/",
                                 'https://www.gov.za/"><script>', "//www.gov.za/"])
def test_link_refuses_unsafe(url):
    with pytest.raises(ValueError):
        build_site.link(url, "x")


def test_internal_link_checks():
    with pytest.raises(ValueError):
        build_site.internal("/nowhere/", "x")
    with pytest.raises(ValueError):
        build_site.internal("/", "x", 'a"b')


def test_injected_markup_is_inert(data_copy, tmp_path):
    p = data_copy / "instruments/nhi-act-2023.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    d["summary"] = '<script>alert(1)</script><a href="javascript:x" onclick="y">z</a>'
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    out = build_site.build(tmp_path / "o", data_copy)
    text = (out / "instruments/nhi-act-2023/index.html").read_text(encoding="utf-8")
    assert "<script" not in text and "&lt;script&gt;" in text
    assert site_gate.check_site(out, data_dir=data_copy, deterministic=False) == []


@pytest.mark.parametrize("old,new", [
    (META, ""),
    (META, f"<!-- {META} -->"),
    (META, f"<noscript>{META}</noscript>"),
    (META, f"<template>{META}</template>"),
    (META, f"<div></div>{META}"),
    (META, '<meta name="robots" content="index, follow">'),
    (META, '<meta name="robots" content="noindex">'),
    (META, META + '<meta name="robots" content="index, follow">'),
])
def test_effective_noindex(site, old, new):
    edit(site, "index.html", old, new)
    assert any("robots" in f for f in gate(site))


def test_noindex_in_body_is_not_effective(site):
    edit(site, "index.html", META, "")
    edit(site, "index.html", "<body>", "<body>" + META)
    assert any("no effective robots" in f for f in gate(site))


def test_noindex_after_head_is_not_effective(site):
    edit(site, "index.html", META, "")
    edit(site, "index.html", "</head>", "</head>" + META)
    assert any("no effective robots" in f for f in gate(site))


@pytest.mark.parametrize("rel,old,new,expect", [
    ("index.html", '<div class="draft"', '<div class="note"', "DRAFT banner"),
    ("index.html", '<div class="draft"', '<div hidden class="draft"', "DRAFT banner"),
    ("index.html", '<div class="draft"', '<div style="display: none" class="draft"', "DRAFT banner"),
    ("index.html", "<strong>DRAFT.</strong>", "<strong>Live.</strong>", "DRAFT banner"),
    ("index.html", "</body>", "<script></script></body>", "<script>"),
    ("index.html", "<main", '<main onclick="x()"', "event handler"),
    ("index.html", "</main>", "", "not well formed"),
    ("index.html", 'href="/clauses/"', 'href="/missing/"', "broken internal link"),
    ("index.html", 'href="#main"', 'href="#absent"', "broken anchor"),
    ("index.html", 'href="/clauses/"', 'href="/clauses/#absent"', "broken anchor"),
    ("index.html", "</main>", '<p id="main">x</p></main>', "duplicate id"),
    ("index.html", 'href="/clauses/"', 'href="javascript:alert(1)"', "unexpected address"),
    ("index.html", 'href="/clauses/"', 'href="https://example.org/"', "unexpected address"),
    ("index.html", "</main>", "<p>" + "a" + "@" + "example.org</p></main>", "email"),
    ("index.html", "</main>", "<p>2010/123456/07</p></main>", "registration-number"),
    ("index.html", "</main>", "<p>Physical address</p></main>", "company-disclosure"),
    ("index.html", "</main>", "<p>/" + "workspace/x</p></main>", "local file-system path"),
    ("index.html", "</main>", "<p>/" + "home/box/x</p></main>", "local file-system path"),
    ("privacy/index.html", "People convicted by a court may be named.", "Changed.", "privacy rules"),
    ("robots.txt", "Disallow: /", "Allow: /", "robots.txt"),
    ("sitemap.xml", "</urlset>", "", "sitemap.xml"),
    ("manifest.json", '"indexable": false', '"indexable": true', "manifest.json"),
    ("manifest.json", "{", "", "manifest.json"),
    ("llms.txt", "DRAFT", "LIVE", "llms.txt"),
])
def test_site_gate_catches(site, rel, old, new, expect):
    edit(site, rel, old, new)
    assert any(expect in f for f in gate(site))


def test_changes_in_site_fails(site):
    (site / "changes").mkdir()
    (site / "changes" / "RFC-001.md").write_text("x", encoding="utf-8")
    assert any("changes must not" in f for f in gate(site))


def test_missing_page_fails(site):
    (site / "courts/index.html").unlink()
    assert any("required file missing" in f for f in gate(site))


def test_missing_changes_dir_fails(built, tmp_path):
    assert site_gate.check_site(built, tmp_path / "none", deterministic=False)


def test_missing_site_fails(tmp_path):
    assert site_gate.check_site(tmp_path / "none")
    assert site_gate.main(["x", str(tmp_path / "none")]) == 1


def test_manifest_hashes(built):
    doc = json.loads((built / "manifest.json").read_text(encoding="utf-8"))
    assert len(doc["datasets"]) == 9
    for d in doc["datasets"]:
        assert hashlib.sha256((built / d["file"]).read_bytes()).hexdigest() == d["sha256"]


# RFC-003 pre-directory tidy-up

NOTICE = "confirmed errors will be retracted."
ALL_HTML = site_gate.HTML_PAGES + (site_gate.NOT_FOUND_PAGE,)
ROOT_DIR = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("rel", ALL_HTML)
def test_footer_notice_and_network_line(built, rel):
    text = (built / rel).read_text(encoding="utf-8")
    assert NOTICE in text
    assert "Findings are subject to the source data." in text
    assert "Records are subject to the source data" not in text
    assert "will be corrected" not in text
    assert "Part of the Watch network — watch.grokforum.site" in text
    assert "Software: AGPL-3.0. Data and text: CC BY-SA 4.0." in text
    assert '<meta name="robots" content="noindex, nofollow">' in text
    assert '<div class="draft"' in text


@pytest.mark.parametrize("rel", ALL_HTML)
def test_meta_description_and_canonical(built, rel):
    head = (built / rel).read_text(encoding="utf-8").split("</head>")[0]
    assert head.count('<meta name="description" content="') == 1
    path = "/404.html" if rel == "404.html" else "/" + rel[: -len("index.html")]
    assert f'<link rel="canonical" href="https://lawwatch.grokforum.site{path}">' in head


def test_custom_404_page(built):
    text = (built / "404.html").read_text(encoding="utf-8")
    assert '<meta name="robots" content="noindex, nofollow">' in text
    assert '<div class="draft"' in text
    assert NOTICE in text
    assert '<a href="/">Back to the home page</a>' in text
    assert "<h1>Page not found</h1>" in text


def test_404_not_in_sitemap_or_manifest(built):
    assert "404" not in (built / "sitemap.xml").read_text(encoding="utf-8")
    assert "404" not in json.dumps(json.loads((built / "manifest.json").read_text(encoding="utf-8"))["pages"])


def test_manifest_directory_fields(built):
    doc = json.loads((built / "manifest.json").read_text(encoding="utf-8"))
    assert doc["site_id"] == "lawwatch"
    assert doc["commercial_terms"] == "COMMERCIAL.md"
    assert "cadence_days" in doc and doc["cadence_days"] is None
    assert doc["indexable"] is False


def test_llms_data_as_of(built):
    doc = json.loads((built / "manifest.json").read_text(encoding="utf-8"))
    assert f"\nData as of: {doc['data_as_of']}\n" in (built / "llms.txt").read_text(encoding="utf-8")


TIDY_CASES = [
    ("404.html", META, ""),
    ("404.html", '<div class="draft"', '<div class="note"'),
    ("404.html", NOTICE, "confirmed errors will be corrected."),
    ("404.html", '<a href="/">Back to the home page</a>', "Back to the home page"),
    ("404.html", "</main>", "<script></script></main>"),
    ("index.html", NOTICE, "confirmed errors will be corrected."),
    ("courts/index.html", "Findings are subject to the source data.", "Records are subject to the source data."),
    ("index.html", "Part of the Watch network — watch.grokforum.site", "Watch network"),
    ("index.html", "<p>Software: AGPL-3.0. Data and text: CC BY-SA 4.0.</p>", ""),
    ("index.html", '<meta name="description"', '<meta name="desc"'),
    ("index.html", '<link rel="canonical" href="https://lawwatch.grokforum.site/">',
     '<link rel="canonical" href="https://lawwatch.grokforum.site/courts/">'),
    ("courts/index.html", '<link rel="canonical"', '<link rel="alternate"'),
    ("manifest.json", '"cadence_days": null', '"cadence_days": 0'),
    ("manifest.json", '"cadence_days": null', '"cadence_days": "7"'),
    ("manifest.json", '"cadence_days": null', '"cadence_days": true'),
    ("manifest.json", '  "cadence_days": null,\n', ""),
    ("manifest.json", '"site_id": "lawwatch"', '"site_id": "lawwatch-sa"'),
    ("manifest.json", '  "commercial_terms": "COMMERCIAL.md",\n', ""),
    ("llms.txt", "Data as of: ", "Dated: "),
]


@pytest.mark.parametrize("rel,old,new", TIDY_CASES)
def test_site_gate_catches_tidy_up_rules(site, rel, old, new):
    edit(site, rel, old, new)
    assert site_gate.check_site(site)


def test_missing_404_fails(site):
    (site / "404.html").unlink()
    assert any("404.html: required file missing" in f for f in site_gate.check_site(site))


def test_positive_cadence_allowed(site):
    edit(site, "manifest.json", '"cadence_days": null', '"cadence_days": 7')
    assert gate(site) == []


def test_pppfa_2_1_a_capital_p():
    d = json.loads((ROOT_DIR / "data/instruments/public-procurement-act-2024.json").read_text(encoding="utf-8"))
    q = next(c for c in d["clauses"] if c["id"] == "pppfa-2-1")["quote"]
    assert "(a) A Preference point system must be followed;" in q
    assert "(a) A preference point system" not in q


def test_official_school_case_title_in_display_text(built):
    title = "Swartruggens Gekombineerde Skool and Another v Head of Department for Education in the North West Province and Others"
    bela = json.loads((ROOT_DIR / "data/instruments/bela-act-2024.json").read_text(encoding="utf-8"))
    c2 = next(r for r in bela["court_rulings"] if r["id"] == "c2")
    assert c2["parties"] == title
    assert c2["case"] == "2026-015857"
    assert "78 learners" in c2["outcome"] and "78 learners" in c2["quote"]
    assert c2["source_id"] == "swart-sheria"
    src = json.loads((ROOT_DIR / "data/sources.json").read_text(encoding="utf-8"))
    s = next(x for x in src["sources"] if x["id"] == "swart-sheria")
    assert s["name"] == title + ", case 2026-015857"
    # The verbatim source link is kept.
    assert s["url"] == (
        "https://sheriahub.com/cases/za/caselaw/swartruggens-gekombineerde-skool-and-another-v-head-of-"
        "department-for-education-in-north-west-province-and-others-2026-015857-2026-zanwhc-305-"
        "lawlibrary-8-april-2026-12917b7d5b8c03e0")
    for page in ("courts/index.html", "instruments/bela-act-2024/index.html"):
        text = html.unescape((built / page).read_text(encoding="utf-8"))
        assert f"<h3>{title}</h3>" in text
        assert s["url"] in text
    sources = html.unescape((built / "sources/index.html").read_text(encoding="utf-8"))
    assert f'>{title}, case 2026-015857</a>' in sources
    for p in built.rglob("*"):
        if p.is_file():
            text = html.unescape(p.read_text(encoding="utf-8"))
            assert "A school in Swartruggens and Another" not in text, p
            assert "described rather than named" not in text, p
    record = (ROOT_DIR / "changes/RFC-006-school-case-title.md").read_text(encoding="utf-8")
    assert ("Owner interpretation of privacy rule 4 (29 Dec 2026): an institutional litigant named in a published "
            "judgment may be named when no child is identified.") in record
    assert popia_gate.check_tree(ROOT_DIR / "data") == []

def test_labour_statement_replacement():
    src = json.loads((ROOT_DIR / "data/sources.json").read_text(encoding="utf-8"))
    s = next(x for x in src["sources"] if x["id"] == "ee-labour")
    assert s["url"] == ("https://www.polity.org.za/article/publication-of-the-two-sets-of-employment-equity-regulations-"
                        "following-the-commencement-of-the-ee-amendment-act-no-4-of-2022-2025-04-16")
    assert s["status"] == "ok" and s["http_status"] == 200
    assert "labour.gov.za/publication-of-the-two-sets-of-employment-equity-regulations" in s["notes"]


def test_sync_site_preserves_repository_files(built, tmp_path):
    import sync_site
    dst = tmp_path / "site-repo"
    dst.mkdir()
    kept = {".git": None, "CNAME": "lawwatch.grokforum.site\n", "LICENSE": "agpl", "DATA-LICENSE": "cc", "COMMERCIAL.md": "c",
            "README.md": "r", "_config.yml": "exclude:\n  - changes/\n"}
    for name, text in kept.items():
        if name == ".git":
            (dst / name).mkdir()
        else:
            (dst / name).write_text(text, encoding="utf-8")
    (dst / "changes").mkdir()
    (dst / "changes" / "RFC-003-pre-directory-tidy-up.md").write_text("record", encoding="utf-8")
    (dst / "stale.html").write_text("old", encoding="utf-8")
    (dst / "index.html").write_text("old", encoding="utf-8")
    sync_site.sync(str(built), str(dst))
    for name, text in kept.items():
        if text is not None:
            assert (dst / name).read_text(encoding="utf-8") == text
    assert (dst / ".git").is_dir()
    assert (dst / "changes" / "RFC-003-pre-directory-tidy-up.md").read_text(encoding="utf-8") == "record"
    assert not (dst / "stale.html").exists()
    assert (dst / "index.html").read_bytes() == (built / "index.html").read_bytes()
    assert (dst / "404.html").is_file()
    assert (dst / "robots.txt").read_text(encoding="utf-8") == "User-agent: *\nDisallow: /\n"


def test_sync_site_refuses_non_build(tmp_path):
    import sync_site
    src = tmp_path / "src"
    src.mkdir()
    dst = tmp_path / "dst"
    (dst / ".git").mkdir(parents=True)
    (dst / "LICENSE").write_text("x", encoding="utf-8")
    with pytest.raises(SystemExit):
        sync_site.sync(str(src), str(dst))
    assert (dst / "LICENSE").exists()
