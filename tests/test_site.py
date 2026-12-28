import hashlib
import json

import pytest

import build_site
import data_schemas as ds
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
    assert len(site_gate.HTML_PAGES) == 15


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
    assert len(doc["datasets"]) == 8
    for d in doc["datasets"]:
        assert hashlib.sha256((built / d["file"]).read_bytes()).hexdigest() == d["sha256"]
