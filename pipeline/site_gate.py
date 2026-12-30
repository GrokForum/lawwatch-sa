"""Hygiene gate for the generated LawWatch SA draft site.

Usage: python pipeline/site_gate.py [site_dir]   (default: build/site)

Fails closed (exit 1) if a required file is missing; a page lacks an effective
noindex, nofollow robots meta in <head> or a visible DRAFT banner; robots.txt
does not disallow all crawling; the privacy rules are not word for word;
a page lacks the standard footer notice, the Watch-network backlink or the licence
line, or still uses the old "corrected" wording; a page lacks a meta description or
a canonical link to its own address; the custom 404 page is missing or does not link
back to the home page; manifest.json lacks cadence_days, site_id "lawwatch" or
commercial_terms; llms.txt lacks the data_as_of line;
changes/ or STATUS.md is in the site; JSON or XML is invalid; an internal link
or anchor is broken or an external link is unsafe; the site differs from a fresh build; or the built site or the repository holds internal build or process wording; or any text holds personal contact
details, company-disclosure wording, a local path or an internal name.
"""
import html
import json
from functools import lru_cache
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

import build_site
import public_wording
import data_schemas as ds
from lw_common import (
    DATA_DIR,
    CHANGES_DIR,
    DIRECTOR_RE,
    PRIVACY_EMAIL,
    PRIVACY_RULES,
    REG_NUMBER_RE,
    ROOT,
    SIBLINGS,
    SITE_URL,
    banned_hits,
    decode_text,
    load_banned_hashes,
    normalise,
    personal_info_findings,
)

DEFAULT_SITE = ROOT / "build" / "site"
PAGES = build_site.PAGE_PATHS
HTML_PAGES = tuple(p.lstrip("/") + "index.html" for p in PAGES)
NOT_FOUND_PAGE = "404.html"
REQUIRED_FILES = HTML_PAGES + (NOT_FOUND_PAGE, "robots.txt", "sitemap.xml", "llms.txt", "manifest.json", "assets/site.css") + tuple(
    f"data/{f}" for f in build_site.DATA_FILES)
OLD_FOOTER_WORDING = "confirmed errors will be corrected"
TAG_RE = re.compile(r"<[^>]*>")
CANONICAL_PATHS = {rel: "/" + rel[: -len("index.html")] for rel in HTML_PAGES}
CANONICAL_PATHS[NOT_FOUND_PAGE] = "/" + NOT_FOUND_PAGE
DESCRIPTION_RE = re.compile(r'<meta name="description" content="([^"]+)">')
CANONICAL_RE = re.compile(r'<link rel="canonical" href="([^"]+)">')
BACK_HOME = '<a href="/">Back to the home page</a>'
TEXT_SUFFIXES = {".html", ".css", ".txt", ".json", ".xml"}
SCRIPT_TAG_RE = re.compile(r"<\s*/?\s*script\b", re.I)
HANDLER_RE = re.compile(r"<[^>]*\son[a-z]+\s*=", re.I)
HIDDEN_TAGS = {"template", "noscript", "script", "style", "textarea", "iframe", "noembed", "noframes"}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
HEAD_TAGS = {"head", "meta", "link", "title", "base", "style", "script", "noscript", "template"}
NEVER_IN_SITE = ("changes", "STATUS.md", ".git")
SHA256_RE = re.compile(r'"[0-9a-f]{64}"')
SIBLING_URLS = {u for _, u in SIBLINGS}
# Canonical links point at this site's own pages.
OWN_URLS = {SITE_URL + p for p in CANONICAL_PATHS.values()}


def robots_value_ok(value: str) -> bool:
    parts = [p.strip().lower() for p in value.split(",")]
    return parts == ["noindex", "nofollow"]


class PageParser(HTMLParser):
    """Collect effective robots metas, the DRAFT banner, ordered lists, links and text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []  # open non-void tags
        self.seen_body = False
        self.in_head = False
        self.head_closed = False
        self.robots = []  # (content, effective)
        self.draft_depth = None
        self.draft_texts = []
        self._draft_buf = []
        self.ol_stack = []
        self.ordered_lists = []  # list of list of item texts
        self._li_buf = None
        self.text_parts = []
        self.attrs_values = []
        self.hrefs = []
        self.mismatched = False
        self.anchors = []  # (href, link text) for http(s) links
        self._a_href = None
        self._a_buf = []
        self.ids = []
        self.hidden_ancestor = []

    # -- helpers
    def _hidden(self) -> bool:
        return any(t in HIDDEN_TAGS for t in self.stack)

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        for v in a.values():
            self.attrs_values.append(v)
        if "href" in a:
            self.hrefs.append(a["href"])
        if "id" in a:
            self.ids.append(a["id"])
        style = a.get("style", "").replace(" ", "").lower()
        hides = ("hidden" in a or a.get("aria-hidden", "").lower() == "true"
                 or "display:none" in style or "visibility:hidden" in style)
        if tag == "a":
            self._a_href = a.get("href", "")
            self._a_buf = []
        if tag == "head":
            self.in_head = True
        if tag == "body":
            self.seen_body = True
            self.in_head = False
        if self.in_head and tag not in HEAD_TAGS:
            self.in_head = False
            self.head_closed = True
        if tag == "meta" and a.get("name", "").strip().lower() == "robots":
            effective = (
                self.in_head and not self.seen_body and not self.head_closed
                and not self._hidden() and "head" in self.stack
            )
            self.robots.append((a.get("content", ""), effective))
        if tag in VOID_TAGS:
            return
        classes = a.get("class", "").split()
        if (tag == "div" and "draft" in classes and self.draft_depth is None and not self._hidden()
                and self.seen_body and not hides and not any(self.hidden_ancestor)):
            self.draft_depth = len(self.stack)
            self._draft_buf = []
        if tag == "ol":
            self.ol_stack.append([])
        if tag == "li" and self.ol_stack:
            self._li_buf = []
        self.stack.append(tag)
        self.hidden_ancestor.append(hides)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS and self.stack and self.stack[-1] == tag:
            self.stack.pop()
            self.hidden_ancestor.pop()

    def handle_endtag(self, tag):
        if tag in VOID_TAGS:
            return
        if not self.stack or self.stack[-1] != tag:
            self.mismatched = True
        if tag in self.stack:
            while self.stack:
                t = self.stack.pop()
                self.hidden_ancestor.pop()
                if t == "head" or (t == tag and tag == "head"):
                    self.head_closed = True
                if self.draft_depth is not None and t == "div" and len(self.stack) == self.draft_depth:
                    self.draft_texts.append(normalise("".join(self._draft_buf)))
                    self.draft_depth = None
                if t == "li" and self._li_buf is not None and self.ol_stack:
                    self.ol_stack[-1].append(normalise("".join(self._li_buf)))
                    self._li_buf = None
                if t == "ol" and self.ol_stack:
                    self.ordered_lists.append(self.ol_stack.pop())
                if t == tag:
                    break
            if tag == "head":
                self.head_closed = True
                self.in_head = False
        if tag == "a" and self._a_href is not None:
            self.anchors.append((self._a_href, normalise("".join(self._a_buf))))
            self._a_href = None
            self._a_buf = []

    def handle_data(self, data):
        if self._hidden():
            return
        self.text_parts.append(data)
        if self.draft_depth is not None:
            self._draft_buf.append(data)
        if self._li_buf is not None:
            self._li_buf.append(data)
        if self._a_href is not None:
            self._a_buf.append(data)

    def handle_comment(self, data):
        # Comments are never rendered: nothing inside them counts.
        return


def parse_page(text: str) -> PageParser:
    p = PageParser()
    p.feed(text)
    p.close()
    return p


def check_html(rel: str, text: str) -> tuple:
    p = parse_page(text)
    failures = []
    effective = [c for c, ok in p.robots if ok]
    if not effective:
        failures.append(f"{rel}: no effective robots noindex meta in <head>")
    for c in effective:
        if not robots_value_ok(c):
            failures.append(f"{rel}: effective robots meta is not 'noindex, nofollow'")
    for c, ok in p.robots:
        if not ok and re.search(r"\bindex\b", c.lower()) and not re.search(r"\bnoindex\b", c.lower()):
            failures.append(f"{rel}: an indexable robots meta is present")
    if len(p.ids) != len(set(p.ids)):
        failures.append(f"{rel}: duplicate id")
    if not any(t.upper().startswith("DRAFT") for t in p.draft_texts):
        failures.append(f"{rel}: visible DRAFT banner missing")
    failures.extend(check_notice(rel, text, p))
    if re.search(r"http-equiv\s*=\s*[\"']?refresh", text, re.I):
        failures.append(f"{rel}: meta refresh present")
    # The site is static and script-free: any <script> tag fails closed.
    if SCRIPT_TAG_RE.search(text):
        failures.append(f"{rel}: <script> tag present (site must stay script-free)")
    return failures, p


def visible_text(p: PageParser) -> str:
    return " ".join(" ".join(p.text_parts).split())


def check_notice(rel: str, text: str, p: PageParser) -> list:
    """Standard footer notice, Watch-network backlink, licence line, meta description and canonical link."""
    failures = []
    shown = visible_text(p)
    # Tags are removed without adding spaces, so <abbr>E&OE</abbr>. reads "E&OE.".
    untagged = " ".join(html.unescape(TAG_RE.sub("", text)).split())
    if " ".join(build_site.FOOTER_NOTICE.split()) not in untagged:
        failures.append(f"{rel}: standard footer notice missing")
    if OLD_FOOTER_WORDING in " ".join(text.split()).lower():
        failures.append(f"{rel}: footer uses the old wording '{OLD_FOOTER_WORDING}'")
    if build_site.WATCH_NETWORK_TEXT not in shown or not any(
            h == build_site.WATCH_NETWORK_URL and t == build_site.WATCH_NETWORK_TEXT for h, t in p.anchors):
        failures.append(f"{rel}: Watch-network backlink missing")
    if build_site.LICENCE_LINE not in shown:
        failures.append(f"{rel}: licence line missing")
    head = text.split("</head>", 1)[0]
    desc = DESCRIPTION_RE.findall(head)
    if len(desc) != 1 or not desc[0].strip():
        failures.append(f"{rel}: meta description missing")
    canon = CANONICAL_RE.findall(head)
    want = SITE_URL + CANONICAL_PATHS.get(rel, "")
    if rel not in CANONICAL_PATHS or canon != [want]:
        failures.append(f"{rel}: canonical link missing or not the page's own address")
    if rel == NOT_FOUND_PAGE and BACK_HOME not in text:
        failures.append(f"{rel}: no link back to the home page")
    return failures



def check_shared_privacy(site: Path) -> list:
    import hashlib
    shared_path = ROOT / "shared" / "watch-privacy-shared-section.html"
    if not shared_path.is_file():
        return ["shared/watch-privacy-shared-section.html: missing"]
    raw = shared_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != "53ed3da8555d18ea0f6153fb1f8546fcf74399561517f2995045c2c502a0896b":
        return ["shared/watch-privacy-shared-section.html: sha256 mismatch"]
    text = (site / "privacy" / "index.html").read_text(encoding="utf-8")
    shared_text = raw.decode("utf-8")
    if text.count(shared_text) != 1 or '<section id="about-this-site">' not in text:
        return ["privacy/index.html: shared privacy section missing or duplicated"]
    if text.index(shared_text) > text.index('<section id="about-this-site">'):
        return ["privacy/index.html: shared privacy section must precede about-this-site"]
    return []

def check_privacy_rules(rel: str, p: PageParser) -> list:
    want = [normalise(r) for r in PRIVACY_RULES]
    for ol in p.ordered_lists:
        if [normalise(x) for x in ol] == want:
            return []
    found = set()
    for ol in p.ordered_lists:
        found.update(normalise(x) for x in ol)
    missing = [i + 1 for i, r in enumerate(want) if r not in found]
    if missing:
        return [f"{rel}: privacy rules missing or not word for word: rules {missing}"]
    return [f"{rel}: privacy rules not listed in order as one ordered list of ten"]


def check_robots_txt(site: Path) -> list:
    path = site / "robots.txt"
    if not path.is_file():
        return ["robots.txt missing"]
    lines = [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#")]
    if lines != ["User-agent: *", "Disallow: /"]:
        return ["robots.txt does not disallow all crawling"]
    return []


def check_changes(changes_dir: Path = CHANGES_DIR) -> list:
    changes_dir = Path(changes_dir)
    if not changes_dir.is_dir():
        return ["changes/ folder missing from the repository"]
    if not any(p.is_file() for p in changes_dir.iterdir()):
        return ["changes/ folder is empty"]
    return []


def check_links(site: Path, rel: str, p: PageParser, ids: dict) -> list:
    failures = []
    for href in p.hrefs:
        h = href.strip()
        if h == f"mailto:{PRIVACY_EMAIL}":
            continue
        if h.startswith("#"):
            if h[1:] not in ids.get(rel, ()):
                failures.append(f"{rel}: broken anchor {h}")
            continue
        if h.startswith("/") and not h.startswith("//"):
            parts = urlsplit(h)
            path = parts.path.lstrip("/")
            target = path + "index.html" if path == "" or path.endswith("/") else path
            if ".." in path.split("/") or parts.query or not (site / target).is_file():
                failures.append(f"{rel}: broken internal link {h}")
            elif parts.fragment and parts.fragment not in ids.get(target, ()):
                failures.append(f"{rel}: broken anchor {h}")
            continue
        if h in OWN_URLS:
            continue
        if h not in SIBLING_URLS and h not in {"https://inforegulator.org.za/", "https://www.goatcounter.com/", "https://www.goatcounter.com/help/privacy", "https://www.goatcounter.com/help/pixel"} and not ds.safe_url(h):
            failures.append(f"{rel}: link to an unexpected address")
    return failures


def check_deterministic(site: Path, data_dir: Path = DATA_DIR) -> list:
    try:
        first = build_site.render(data_dir)
        second = build_site.render(data_dir)
    except SystemExit:
        return ["data gate failed while rebuilding (fails closed)"]
    if first != second:
        return ["build is not deterministic"]
    present = {p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()}
    if present != set(first):
        return ["site files differ from a fresh build"]
    return [f"{rel}: differs from a fresh build" for rel, body in sorted(first.items()) if (site / rel).read_bytes() != body]


def check_groundwork(site: Path) -> list:
    failures = []
    try:
        root = ET.fromstring((site / "sitemap.xml").read_text(encoding="utf-8"))
        locs = [el.text for el in root.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
        if locs != [SITE_URL + p for p in PAGES]:
            failures.append("sitemap.xml: does not list exactly the site pages")
    except (OSError, ET.ParseError):
        failures.append("sitemap.xml: missing or invalid XML")
    try:
        doc = json.loads((site / "manifest.json").read_text(encoding="utf-8"))
        if doc.get("status") != "DRAFT" or doc.get("indexable") is not False:
            failures.append("manifest.json: must be a non-indexable DRAFT")
        if doc.get("pages") != list(PAGES) or not doc.get("datasets"):
            failures.append("manifest.json: pages or datasets missing")
        if doc.get("site_id") != "lawwatch":
            failures.append("manifest.json: site_id must be 'lawwatch'")
        if doc.get("commercial_terms") != "COMMERCIAL.md":
            failures.append("manifest.json: commercial_terms must be 'COMMERCIAL.md'")
        cadence = doc.get("cadence_days", "missing")
        if cadence == "missing":
            failures.append("manifest.json: cadence_days missing")
        elif cadence is not None and not (isinstance(cadence, int) and not isinstance(cadence, bool) and cadence > 0):
            failures.append("manifest.json: cadence_days must be null or a positive whole number of days")
    except (OSError, ValueError, AttributeError):
        failures.append("manifest.json: missing or invalid JSON")
    try:
        text = (site / "llms.txt").read_text(encoding="utf-8")
        if "DRAFT" not in text or any(f"({SITE_URL}{p})" not in text for p in PAGES):
            failures.append("llms.txt: DRAFT status or a page link missing")
        as_of = json.loads((DATA_DIR / "sources.json").read_text(encoding="utf-8"))["as_of"]
        if f"\nData as of: {as_of}\n" not in text:
            failures.append("llms.txt: data_as_of line missing")
    except OSError:
        failures.append("llms.txt: missing")
    return failures


@lru_cache(maxsize=256)
def hygiene(scan: str, banned: frozenset) -> tuple:
    """Personal-information, company-disclosure, path and internal-name findings for one text."""
    out = [f.split(": ", 1)[1] for f in personal_info_findings(scan, "x")]
    decoded = decode_text(scan)
    if REG_NUMBER_RE.search(decoded):
        out.append("registration-number pattern")
    if DIRECTOR_RE.search(decoded):
        out.append("company-disclosure wording")
    if banned_hits(scan, banned):
        out.append("internal name")
    return tuple(out)


def check_site(site: Path = DEFAULT_SITE, changes_dir: Path = CHANGES_DIR, data_dir: Path = DATA_DIR,
               deterministic: bool = True, repo_root: Path = ROOT) -> list:
    site = Path(site)
    failures = check_changes(changes_dir)
    # RFC-005: no internal build or process wording on the built site or in the repository.
    failures.extend(public_wording.scan_tree(site))
    failures.extend(public_wording.scan_tree(repo_root, "repository:"))
    if not site.is_dir():
        return failures + ["site directory missing (fails closed)"]
    files = sorted(p for p in site.rglob("*") if p.is_file())
    if not files:
        return failures + ["site directory empty (fails closed)"]
    for req in REQUIRED_FILES:
        if not (site / req).is_file():
            failures.append(f"{req}: required file missing")
    for path in site.rglob("*"):
        if path.name in NEVER_IN_SITE or path.name.lower().startswith("rfc-"):
            failures.append(f"{path.name} must not be copied into the site")
    try:
        banned = load_banned_hashes()
    except (OSError, ValueError) as exc:
        return failures + [f"banned-terms list unusable: {exc} (fails closed)"]
    failures.extend(check_robots_txt(site))
    failures.extend(check_groundwork(site))
    parsed = {}
    for path in files:
        if path.suffix.lower() == ".html":
            rel = path.relative_to(site).as_posix()
            parsed[rel] = check_html(rel, path.read_text(encoding="utf-8", errors="replace"))
    ids = {rel: set(p.ids) for rel, (_, p) in parsed.items()}
    for path in files:
        rel = path.relative_to(site).as_posix()
        suffix = path.suffix.lower()
        if suffix not in TEXT_SUFFIXES:
            failures.append(f"{rel}: unexpected file type in site")
            continue
        if rel not in REQUIRED_FILES:
            failures.append(f"{rel}: unexpected file in site")
        text = path.read_text(encoding="utf-8", errors="replace")
        scan = SHA256_RE.sub('""', text) if suffix == ".json" else text
        if suffix == ".html":
            page_failures, p = parsed[rel]
            failures.extend(page_failures)
            if not text.lower().startswith("<!doctype html>") or p.stack or p.mismatched or not p.seen_body:
                failures.append(f"{rel}: HTML is not well formed")
            if HANDLER_RE.search(text):
                failures.append(f"{rel}: inline event handler present")
            if rel == "privacy/index.html":
                failures.extend(check_privacy_rules(rel, p))
                failures.extend(check_shared_privacy(site))
            failures.extend(check_links(site, rel, p, ids))
            scan = text + "\n" + "\n".join(p.text_parts) + "\n" + "\n".join(p.attrs_values)
        failures.extend(f"{rel}: {m}" for m in hygiene(scan, frozenset(banned)))
    if deterministic:
        failures.extend(check_deterministic(site, data_dir))
    return failures


def main(argv) -> int:
    site = Path(argv[1]) if len(argv) > 1 else DEFAULT_SITE
    failures = check_site(site)
    if failures:
        for item in failures:
            print("FAIL", item)
        return 1
    print("PASS site gate")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
