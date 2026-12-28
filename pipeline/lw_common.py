"""Shared constants and text helpers for the LawWatch SA pipeline."""
import hashlib
from functools import lru_cache
import html as html_lib
import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
SOURCES_PATH = DATA_DIR / "sources.json"
CHANGES_DIR = ROOT / "changes"
BANNED_HASHES_FILE = Path(__file__).resolve().parent / "banned_terms.sha256"

SITE_NAME = "LawWatch SA"
SITE_URL = "https://lawwatch.grokforum.site"
PRIVACY_EMAIL = "privacy@grokforum.site"
ALLOWED_EMAILS = {PRIVACY_EMAIL}

SIBLINGS = (
    ("PoliticianWatch SA", "https://politicianwatch.grokforum.site/"),
    ("PublicFunds", "https://publicfunds.grokforum.site/"),
    ("TenderWatch SA", "https://tenderwatch.grokforum.site/"),
    ("Watch directory", "https://watch.grokforum.site/"),
)
CROSS_LINK_SITES = {
    "politicianwatch": SIBLINGS[0],
    "publicfunds": SIBLINGS[1],
    "tenderwatch": SIBLINGS[2],
}

# The five fact labels shared by the watch sites.
LABELS = {
    "Proven": "Direct primary evidence checked (official text, unedited primary clip, API-verified post, court record, etc.)",
    "Established": "Strong secondary corroboration; reasonable people would treat as settled for practical purposes",
    "Alleged": "Asserted by a source; not independently confirmed",
    "Disputed": "Credible conflicting accounts or interpretations remain",
    "Not established": "Insufficient evidence; includes pure opinion when scored as if it were fact",
}

# The ten shared watch-site privacy rules (owner GO 15 Dec 2026), word for word.
PRIVACY_RULES = (
    "Politicians, officials and very public figures are named in their public role, with sources, even when they're accused or caught up in a scandal over public funds. The same rule applies on every site.",
    "People convicted by a court may be named.",
    "Private people who are accused, arrested or out on bail get initials or a description, like \"a man, 34\". Junior police officers count as private people here.",
    "Children are never named and their school is never given, whether they're a victim, a witness or accused, living or dead. We only link the article.",
    "Dead adults may be named the way the source names them.",
    "Places stay at town or police-station level, with no suburb, village, street, farm name or mall.",
    "Private people are never doxxed. That means no home address, phone, email, ID number, account details or family members.",
    "Source links are always kept and never dropped. If a link's address or headline breaks these rules, only our link text changes, to the outlet and date.",
    "Claims stay marked Alleged until they're proven or a court rules, and every fact has a source.",
    "Anything naming a private person gets a privacy review before it's published. Corrections and removal requests go to privacy@grokforum.site.",
)

# Personal-information patterns.
ID_RE = re.compile(r"(?<!\d)\d{13}(?!\d)")
PHONE_RE = re.compile(
    r"(?:\+27[\s.\-]?(?:\(0\))?[\s.\-]?\d{2}[\s.\-]?\d{3}[\s.\-]?\d{4}(?!\d)"
    r"|(?<![\w\-/])0\d{2}[\s.\-]?\d{3}[\s.\-]?\d{4}(?![\w\-]))"
)
EMAIL_RE = re.compile(r"(?<![A-Za-z0-9._%+\-])[A-Za-z0-9._%+\-]+\s*(?:@|\(at\)|\[at\])\s*[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", re.I)
# International phone numbers (for example + 61 89 321 0355).
INTL_PHONE_RE = re.compile(r"\+\s?\d{1,4}[\s().\-]*\d[\d\s().\-]{6,}\d")
CONTACT_LABEL_RE = re.compile(r"\b(?:tel|te1|telephone|fax|e-?mail|mobile|cell)\s*:", re.I)
# Local file-system paths and file URLs must never appear in data or on pages.
INTERNAL_PATH_RE = re.compile(
    r"(file:(?://|\\\\)|(?<![\w/])/(?:home|workspace|root|tmp|Users)/|[A-Za-z]:\\\\|/cursor/)",
    re.I,
)
# Company registration numbers (for example 1998/123456/07) and company-disclosure wording.
# Government titles such as Director-General are allowed.
REG_NUMBER_RE = re.compile(r"(?<!\d)(?:19|20)\d{2}\s?/\s?\d{6}\s?/\s?\d{2}(?!\d)|\b[KBkb]\d{4}\s?/\s?\d{4,6}\b")
DIRECTOR_RE = re.compile(
    r"\bcompany\s+directors?\b|\bdirector\s+of\s+(?:the\s+)?company\b|\bregistration\s+(?:number|no\.?)\b"
    r"|\breg\.?\s*no\.?\b|\bphysical\s+address\b|\bregistered\s+(?:office|address)\b|\bCIPC\b",
    re.I,
)


def decode_text(text: str) -> str:
    """Undo HTML entities, percent-encoding and compatibility forms, repeatedly."""
    prev = None
    cur = text
    for _ in range(4):
        if cur == prev:
            break
        prev = cur
        cur = unquote(html_lib.unescape(cur))
        cur = unicodedata.normalize("NFKC", cur)
    return cur


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def load_banned_hashes(path: Path = BANNED_HASHES_FILE) -> set:
    """Load sha256 hashes of internal names. Missing or empty file fails closed."""
    if not path.is_file():
        raise FileNotFoundError("banned-terms list missing")
    hashes = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if not re.fullmatch(r"[0-9a-f]{64}", line):
            raise ValueError("banned-terms list malformed")
        hashes.add(line)
    if not hashes:
        raise ValueError("banned-terms list empty")
    return hashes


@lru_cache(maxsize=200000)
def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def banned_hits(text: str, hashes: set) -> int:
    """Count internal names, as single words or as two adjacent words joined by a space."""
    tokens = re.findall(r"[a-z0-9]+", decode_text(text).lower())
    grams = set(tokens) | {f"{a} {b}" for a, b in zip(tokens, tokens[1:])}
    return sum(1 for t in grams if _digest(t) in hashes)


def personal_info_findings(text: str, where: str, allow_contact: bool = True) -> list:
    """Identity-number, phone, email, contact-label and internal-path findings in text."""
    out = []
    t = decode_text(text)
    if ID_RE.search(t):
        out.append(f"{where}: identity-number pattern")
    if PHONE_RE.search(t):
        out.append(f"{where}: phone-number pattern")
    low = t.lower()
    matches = EMAIL_RE.finditer(t) if ("@" in t or "(at)" in low or "[at]" in low) else ()
    for m in matches:
        addr = re.sub(r"\s+", "", m.group(0)).lower()
        if allow_contact and addr == PRIVACY_EMAIL:
            continue
        out.append(f"{where}: email address")
        break
    if INTL_PHONE_RE.search(t):
        out.append(f"{where}: international phone-number pattern")
    if CONTACT_LABEL_RE.search(t):
        out.append(f"{where}: contact-detail label")
    if INTERNAL_PATH_RE.search(t):
        out.append(f"{where}: local file-system path")
    return out

def privacy_rules_digest(rules=PRIVACY_RULES) -> str:
    return hashlib.sha256("\n".join(rules).encode("utf-8")).hexdigest()
