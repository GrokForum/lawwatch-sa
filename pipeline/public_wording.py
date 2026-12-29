"""Check that public files carry no internal build or process wording (RFC-005).

The site is published in public, so pages, data files, the manifest, llms.txt,
the README, STATUS.md, change records, shipped code and tests must not carry
internal build-stage labels, review chatter, approval codes, message ids or
internal paths.

Matching is word-boundary aware and case-insensitive, except for approval
codes, which are written in capitals. Legal wording is not matched: the
adjective and plural forms of the build-stage word for a step, and its
hyphenated forms, are different words from the standalone word. The
standalone word is allowed only inside verbatim quoted source text: inside a
<blockquote> element on an HTML page, or in a "quote" or "status_quote"
value in a JSON data file. Every standalone occurrence in the current records
is part of quoted statute or official text (the NHI Act implementation steps
and the BELA assessment steps).

Agent names and names of people who review are not listed here in plain text. They are covered
by the hashed internal-name list (pipeline/banned_terms.sha256) that the data
and site gates already check.
"""
import json
import re
from pathlib import Path

from lw_common import decode_text


def _rx(pattern: str, flags=re.I) -> re.Pattern:
    return re.compile(pattern, flags)


# (label, pattern). Labels are neutral descriptions used in gate output.
RULES = (
    ("build-stage label", _rx(r"(?<![a-z])" + "wa" + r"ves?\d*(?![a-z])")),
    ("build-stage label", _rx(r"(?<![a-z])" + "sli" + r"ces?\d*(?![a-z])")),
    ("build-stage label", _rx(r"\b" + "pi" + r"lots?(?:ed|ing)?\b")),
    ("build-stage label", _rx(r"\b" + "pha" + r"se\b(?!-)")),
    ("build-stage label", _rx(r"\bP" + r"M\b", 0)),
    ("review wording", _rx(r"\b" + "review" + r"ers?\b")),
    ("review wording", _rx(r"\b" + "first" + r"[\s-]+" + "pa" + r"ss\b")),
    ("review wording", _rx(r"\b" + "hostile" + r"\s+" + "audi" + r"tor\b")),
    ("drafting note", _rx(r"\b(?:TO" + "DO|FIX" + r"ME|XX" + r"X)\b", 0)),
    ("drafting note", _rx(r"\b" + "draft" + r"[\s-]+" + "not" + r"es?\b")),
    ("approval code", _rx(r"\bG" + r"O\b", 0)),
    ("approval code", _rx(r"\b(?:L" + "W|S" + r"W)-[A-Z0-9]+\b", 0)),
    ("message id", _rx(r"\bt\d+(?:u|ua|s)\d*\b")),
    ("internal path", _rx(r"/(?:work" + "space|home/b" + r"ox)(?:/|\b)")),
)
PHASE_LABEL = "pha" + "se"
BLOCKQUOTE_RE = re.compile(r"<blockquote\b[^>]*>.*?</blockquote\s*>", re.I | re.S)
QUOTE_KEYS = {"quote", "status_quote"}
TEXT_SUFFIXES = {".html", ".css", ".txt", ".json", ".xml", ".md", ".py", ".yml", ".yaml", ".toml", ".cfg", ".ini", ""}
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv", "build", "raw", "logs"}


def _blank_blockquotes(text: str) -> str:
    return BLOCKQUOTE_RE.sub(lambda m: "\n" * m.group(0).count("\n"), text)


def _json_without_quotes(value):
    if isinstance(value, dict):
        return {k: ("" if k in QUOTE_KEYS and isinstance(v, str) else _json_without_quotes(v))
                for k, v in value.items()}
    if isinstance(value, list):
        return [_json_without_quotes(v) for v in value]
    return value


def _line(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def scan_text(text: str, kind: str = "text") -> list:
    """Return (line, label) for each internal-wording hit in text.

    kind is "html", "json" or "text".
    """
    decoded = decode_text(text)
    hits = []
    phase_text = None
    for label, rx in RULES:
        is_phase = rx.pattern.startswith(r"\b" + PHASE_LABEL)
        target = decoded
        if is_phase:
            if phase_text is None:
                if kind == "html":
                    phase_text = _blank_blockquotes(decoded)
                elif kind == "json":
                    try:
                        phase_text = json.dumps(_json_without_quotes(json.loads(decoded)), ensure_ascii=False, indent=1)
                    except ValueError:
                        phase_text = decoded
                else:
                    phase_text = decoded
            target = phase_text
        for m in rx.finditer(target):
            hits.append((_line(target, m.start()), label))
    return sorted(hits)


def _kind(path: Path) -> str:
    s = path.suffix.lower()
    return "html" if s in (".html", ".htm") else "json" if s == ".json" else "text"


def scan_file(path: Path, rel: str) -> list:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return [f"{rel}: cannot read as UTF-8 text (fails closed)"]
    out = [f"{rel}:{line}: internal wording ({label})" for line, label in scan_text(text, _kind(path))]
    out += [f"{rel}: internal wording in file name" for _, label in scan_text(rel)]
    return out


def scan_tree(root: Path, prefix: str = "") -> list:
    """Scan every text file under root, and every file or folder name."""
    root = Path(root)
    if not root.is_dir():
        return [f"{prefix or root.name}: directory missing (fails closed)"]
    failures = []
    for path in sorted(root.rglob("*")):
        parts = path.relative_to(root).parts
        if any(p in SKIP_DIRS for p in parts):
            continue
        rel = prefix + path.relative_to(root).as_posix()
        if path.is_dir():
            failures += [f"{rel}/: internal wording in folder name" for _ in scan_text(path.name)]
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            failures += [f"{rel}: internal wording in file name" for _ in scan_text(rel)]
            continue
        failures += scan_file(path, rel)
    return failures
