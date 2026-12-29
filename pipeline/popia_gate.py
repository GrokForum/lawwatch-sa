"""POPIA and hygiene gate for committed data files.

Usage: python pipeline/popia_gate.py [data_dir]

Fails closed (exit 1) if the data directory is missing or empty, an expected
file is missing, an unexpected file is present, a file is not valid JSON or
fails its schema, a source_id is not in the register, any string holds an
identity number, phone number, email address, contact label, local path or
internal name, or the ten shared privacy rules have been altered.
"""
import json
import sys
from pathlib import Path

import data_schemas as ds
from lw_common import (
    DIRECTOR_RE,
    REG_NUMBER_RE,
    decode_text,
    DATA_DIR,
    PRIVACY_RULES,
    banned_hits,
    load_banned_hashes,
    personal_info_findings,
    privacy_rules_digest,
)

PRIVACY_RULES_SHA256 = "0c19ada087cacbe9e613459ee59a2747350b0bb63e856a206e8eb9825f80037b"


def check_privacy_rules(rules=PRIVACY_RULES) -> list:
    if len(rules) != 10 or privacy_rules_digest(rules) != PRIVACY_RULES_SHA256:
        return ["privacy rules are not the ten shared rules word for word"]
    return []


def walk_strings(value, where):
    if isinstance(value, str):
        yield where, value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield f"{where}.{k}", str(k)
            yield from walk_strings(v, f"{where}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from walk_strings(v, f"{where}[{i}]")


def scan_strings(pairs, banned: set) -> list:
    failures = []
    for where, text in pairs:
        failures.extend(personal_info_findings(text, where))
        decoded = decode_text(text)
        if REG_NUMBER_RE.search(decoded):
            failures.append(f"{where}: registration-number pattern")
        if DIRECTOR_RE.search(decoded):
            failures.append(f"{where}: company-disclosure wording")
        if banned_hits(text, banned):
            failures.append(f"{where}: internal name")
    return failures


def check_tree(data_dir: Path = DATA_DIR) -> list:
    data_dir = Path(data_dir)
    failures = check_privacy_rules()
    if not data_dir.is_dir():
        return failures + ["data directory missing (fails closed)"]
    files = sorted(p for p in data_dir.rglob("*") if p.is_file())
    if not files:
        return failures + ["no data files (fails closed)"]
    try:
        banned = load_banned_hashes()
    except (OSError, ValueError) as exc:
        return failures + [f"banned-terms list unusable: {exc} (fails closed)"]
    present = {p.relative_to(data_dir).as_posix() for p in files}
    failures += [f"{name} missing (fails closed)" for name in ds.VALIDATORS if name not in present]
    docs = {}
    for path in files:
        rel = path.relative_to(data_dir).as_posix()
        if rel not in ds.VALIDATORS:
            failures.append(f"{rel}: file has no validation rule (fails closed)")
            continue
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            failures.append(f"{rel}: not valid JSON (fails closed)")
            continue
        try:
            errors = ds.VALIDATORS[rel](doc)
        except (TypeError, KeyError, AttributeError) as exc:
            errors = [f"{rel}: malformed ({exc.__class__.__name__}) (fails closed)"]
        failures.extend(errors)
        failures.extend(scan_strings(walk_strings(doc, rel), banned))
        if not errors:
            docs[rel] = doc
    register = docs.get("sources.json")
    if register:
        known = {s["id"]: s for s in register["sources"]}
        for name, doc in docs.items():
            if name == "sources.json":
                continue
            if doc["as_of"] != register["as_of"]:
                failures.append(f"{name}: as_of differs from the source register")
            allowed = ds.CITABLE_KINDS | ({"cross-check"} if name == "cross_check.json" else set())
            for sid in ds.source_ids_used(doc):
                s = known.get(sid)
                if not s or s["status"] != "ok" or s["kind"] not in allowed:
                    failures.append(f"{name}: source_id {sid} is not a reachable citable source")
            if name == "cross_check.json":
                for row in doc["rows"]:
                    s = known.get(row["primary_source_id"])
                    if not s or s["kind"] != "primary":
                        failures.append(f"{name}: primary status is not from a primary source")
            elif name == "regulations.json":
                quoted = [(r["source_id"], "regulation text") for r in doc["regulations"]]
                quoted += [(r["status_source_id"], "regulation status") for r in doc["regulations"]]
                quoted += [(r["note_source_id"], "regulation note citation") for r in doc["regulations"]
                           if "note_source_id" in r]
                quoted += [(x["source_id"], "regulation provision") for r in doc["regulations"]
                           for x in r["provisions"]]
                quoted += [(x["source_id"], "court record") for x in doc["court_records"]]
                for sid, what in quoted:
                    s = known.get(sid)
                    if not s or s["kind"] != "primary":
                        failures.append(f"{name}: {what} is not from a primary source")
            else:
                act = known.get(doc["act_source_id"])
                if not act or act["kind"] != "primary":
                    failures.append(f"{name}: Act text is not from a primary source")
    return failures


def main(argv) -> int:
    target = Path(argv[1]) if len(argv) > 1 else DATA_DIR
    failures = check_tree(target)
    if failures:
        for item in failures:
            print("FAIL", item)
        return 1
    print("PASS POPIA gate")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
