#!/usr/bin/env python3
"""Gazette and Constitutional Court watcher for LawWatch SA (RFC-004).

On demand only. Run it by hand:

    python pipeline/watch_sources.py [--pages 3] [--items 100] [--json]

or start the "watch" GitHub Actions workflow by hand (workflow_dispatch).
Nothing schedules it.

It reads the gov.za notices listing and the Constitutional Court repository
collections "Latest Judgments", "2026", "2027" and "Orders Without Hearing",
and lists items whose titles match the instruments recorded on this site.
It only lists candidates for a person to review. It never writes to data/,
never changes the site, and never publishes. SAFLII is not checked while it
refuses automated reads.

Exit status: 0 when every listing was read, 1 when any listing could not be
read (the failure is reported, so an empty list is never mistaken for
"nothing new").
"""
import argparse
import html
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
USER_AGENT = "LawWatch-SA-watcher/1 (on-demand check; +https://lawwatch.grokforum.site/)"
TIMEOUT = 40
MAX_BYTES = 8 * 1024 * 1024
ALLOWED_HOSTS = frozenset({"www.gov.za", "collections.concourt.org.za"})

GOVZA_NOTICES = "https://www.gov.za/documents/notices?page={page}"
CC_API = "https://collections.concourt.org.za/server/api/discover/search/objects?scope={scope}&dsoType=item&size={size}&page={page}"
CC_ITEM = "https://collections.concourt.org.za/handle/{handle}"
CC_COLLECTIONS = {
    "Latest Judgments": "4863ab62-58eb-45c0-b173-ba9adc4a29fe",
    "2026": "82d8d08a-ca75-41d3-8a62-da7c872b6734",
    "2027": "3c30d3a6-1c28-42db-a053-76cdf66a70f9",
    "Orders Without Hearing": "e6a7cb54-cc23-492b-b4ca-0503fc8be890",
}

# Title keywords for each recorded instrument, matched case-insensitively on word boundaries.
KEYWORDS = {
    "expropriation-act-2024": (r"expropriation",),
    "nhi-act-2023": (r"national health insurance", r"NHI"),
    "bela-act-2024": (r"basic education laws amendment", r"BELA", r"south african schools act"),
    "employment-equity-amendment-act-2022": (r"employment equity",),
    "bbbee-act-2003": (r"broad-based black economic empowerment", r"B-BBEE", r"BBBEE"),
    "public-procurement-act-2024": (r"public procurement", r"preferential procurement"),
}

NOTICE_RE = re.compile(r'<a href="(/documents/notices/[^"#?]+)"[^>]*>(.*?)</a>', re.S)
TAG_RE = re.compile(r"<[^>]+>")
DATE_RE = re.compile(r'datetime="(\d{4}-\d{2}-\d{2})')


class WatchError(Exception):
    pass


def fetch(url: str) -> bytes:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
        raise WatchError(f"refusing to fetch {parts.hostname or url!r}: not an allowed https host")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            final = urlsplit(resp.geturl())
            if final.scheme != "https" or final.hostname not in ALLOWED_HOSTS:
                raise WatchError("redirected away from the allowed hosts")
            body = resp.read(MAX_BYTES + 1)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise WatchError(f"{parts.hostname}: {exc.__class__.__name__}") from exc
    if len(body) > MAX_BYTES:
        raise WatchError(f"{parts.hostname}: response too large")
    return body


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(TAG_RE.sub("", text))).strip()


def parse_govza(page_html: str) -> list:
    rows = []
    for m in NOTICE_RE.finditer(page_html):
        title = clean(m.group(2))
        if not title:
            continue
        d = DATE_RE.search(page_html, m.end(), m.end() + 1500)
        rows.append({"title": title, "url": "https://www.gov.za" + html.unescape(m.group(1)),
                     "listed_date": d.group(1) if d else ""})
    return rows


def parse_concourt(payload: bytes) -> tuple:
    try:
        doc = json.loads(payload.decode("utf-8"))
        sr = doc["_embedded"]["searchResult"]
        objects = sr["_embedded"]["objects"]
        pages = int(sr["page"]["totalPages"])
    except (ValueError, KeyError, TypeError, UnicodeDecodeError) as exc:
        raise WatchError(f"unexpected repository response ({exc.__class__.__name__})") from exc
    rows = []
    for o in objects:
        it = o.get("_embedded", {}).get("indexableObject", {})
        md = it.get("metadata", {}) or {}
        name = it.get("name") or ""
        handle = it.get("handle") or ""
        if not name or not re.fullmatch(r"[0-9.]+/\d+", handle):
            continue
        case = "; ".join(x.get("value", "") for x in md.get("dc.identifier.casenumber", []))
        issued = "; ".join(x.get("value", "") for x in md.get("dc.date.issued", []))
        rows.append({"title": clean(name), "url": CC_ITEM.format(handle=handle), "case": case, "issued": issued})
    return rows, pages


def match(title: str) -> list:
    hits = []
    for inst, pats in KEYWORDS.items():
        if any(re.search(r"(?<![\w-])" + p + r"(?![\w-])", title, re.I) for p in pats):
            hits.append(inst)
    return hits


def known_urls(data_dir: Path = DATA_DIR) -> set:
    doc = json.loads((data_dir / "sources.json").read_text(encoding="utf-8"))
    return {s["url"] for s in doc["sources"]}


def watch(pages: int, items: int, getter=fetch, data_dir: Path = DATA_DIR) -> dict:
    known = known_urls(data_dir)
    report = {"gazette_candidates": [], "concourt_candidates": [], "errors": [], "checked": {}}
    seen = set()
    notices = 0
    for p in range(pages):
        try:
            rows = parse_govza(getter(GOVZA_NOTICES.format(page=p)).decode("utf-8", "replace"))
        except WatchError as exc:
            report["errors"].append(f"gov.za notices page {p}: {exc}")
            break
        if not rows:
            break
        for r in rows:
            if r["url"] in seen:
                continue
            seen.add(r["url"])
            notices += 1
            hits = match(r["title"])
            if hits:
                report["gazette_candidates"].append(dict(r, instruments=hits, already_recorded=r["url"] in known))
    report["checked"]["govza_notices"] = notices
    court = 0
    for cname, scope in CC_COLLECTIONS.items():
        page = 0
        while court < items or page == 0:
            try:
                rows, total = parse_concourt(getter(CC_API.format(scope=scope, size=min(100, items), page=page)))
            except WatchError as exc:
                report["errors"].append(f"Constitutional Court repository, {cname}: {exc}")
                break
            for r in rows:
                if r["url"] in seen:
                    continue
                seen.add(r["url"])
                court += 1
                hits = match(r["title"])
                if hits:
                    report["concourt_candidates"].append(dict(r, collection=cname, instruments=hits,
                                                              already_recorded=r["url"] in known))
            page += 1
            if page >= total or not rows:
                break
    report["checked"]["concourt_items"] = court
    return report


def render_text(report: dict) -> str:
    out = ["LawWatch SA watcher (on demand; candidates for review only; nothing is changed)"]
    for key, label in (("gazette_candidates", "gov.za notices"), ("concourt_candidates", "Constitutional Court repository")):
        rows = report[key]
        out.append(f"\n{label}: {len(rows)} candidate(s)")
        for r in rows:
            extra = f" [{r['case']}]" if r.get("case") else ""
            date = r.get("listed_date") or r.get("issued") or ""
            flag = " (already a recorded source)" if r["already_recorded"] else ""
            out.append(f"- {date} {r['title']}{extra} -> {', '.join(r['instruments'])}{flag}\n  {r['url']}")
    out.append(f"\nChecked: {report['checked'].get('govza_notices', 0)} notices, "
               f"{report['checked'].get('concourt_items', 0)} repository items.")
    for e in report["errors"]:
        out.append(f"ERROR: {e}")
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="List new Gazette notices and Constitutional Court items for review.")
    ap.add_argument("--pages", type=int, default=3, help="gov.za notices listing pages to read (default 3)")
    ap.add_argument("--items", type=int, default=100, help="repository items to read per collection (default 100)")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    a = ap.parse_args(argv)
    if not 1 <= a.pages <= 50 or not 1 <= a.items <= 1000:
        ap.error("--pages must be 1-50 and --items 1-1000")
    report = watch(a.pages, a.items)
    print(json.dumps(report, indent=2, ensure_ascii=False) if a.json else render_text(report), end="")
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
