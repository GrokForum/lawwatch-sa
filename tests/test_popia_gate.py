import json

import pytest

import popia_gate
from lw_common import PRIVACY_RULES, banned_hits, load_banned_hashes, personal_info_findings

F = "instruments/nhi-act-2023.json"


def change(d, name, fn):
    p = d / name
    doc = json.loads(p.read_text(encoding="utf-8"))
    fn(doc)
    p.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def test_committed_data_passes():
    assert popia_gate.check_tree() == []
    assert popia_gate.main(["x"]) == 0


def test_missing_and_empty_fail(tmp_path):
    assert popia_gate.check_tree(tmp_path / "none")
    assert popia_gate.check_tree(tmp_path)


def test_missing_file_fails(data_copy):
    (data_copy / F).unlink()
    assert any("missing" in f for f in popia_gate.check_tree(data_copy))


def test_unexpected_file_fails(data_copy):
    (data_copy / "notes.json").write_text("{}", encoding="utf-8")
    assert any("no validation rule" in f for f in popia_gate.check_tree(data_copy))


def test_invalid_json_fails(data_copy):
    (data_copy / F).write_text("{", encoding="utf-8")
    assert popia_gate.check_tree(data_copy)
    assert popia_gate.main(["x", str(data_copy)]) == 1


def test_wrong_shape_fails(data_copy):
    change(data_copy, F, lambda d: d.update(clauses={"a": 1}))
    assert popia_gate.check_tree(data_copy)


@pytest.mark.parametrize("sid", ["unknown-source", "saflii", "racelaw", "gpw"])
def test_uncitable_source_fails(data_copy, sid):
    change(data_copy, F, lambda d: d["clauses"][0].update(source_id=sid))
    assert any("not a reachable citable source" in f for f in popia_gate.check_tree(data_copy))


def test_as_of_mismatch_fails(data_copy):
    change(data_copy, F, lambda d: d.update(as_of="2026-12-01"))
    assert any("as_of" in f for f in popia_gate.check_tree(data_copy))


@pytest.mark.parametrize("text,expect", [
    ("Call 082 555 1234", "phone-number"),
    ("ID " + "8" * 13, "identity-number"),
    ("someone" + "@" + "example.org", "email"),
    ("see /" + "home/box/x", "local file-system path"),
    ("see /" + "workspace/x", "local file-system path"),
    ("Company 2010/123456/07", "registration-number"),
    ("Registered office", "company-disclosure"),
    ("Tel: none", "contact-detail"),
])
def test_personal_info_fails(data_copy, text, expect):
    change(data_copy, F, lambda d: d.update(summary=text))
    assert any(expect in f for f in popia_gate.check_tree(data_copy))


def test_document_identifiers_are_not_phones():
    assert personal_info_findings("https://example.org/case-2026-015857-2026-x", "t") == []


def test_encoded_email_is_caught():
    assert personal_info_findings("a&#" + "64;example" + ".org", "t")


def test_privacy_contact_allowed():
    assert personal_info_findings("privacy@grokforum.site", "t") == []


def test_privacy_rules_pinned():
    assert popia_gate.check_privacy_rules() == []
    assert popia_gate.check_privacy_rules(PRIVACY_RULES[:-1])
    assert popia_gate.check_privacy_rules(("Changed.",) + PRIVACY_RULES[1:])


def test_banned_names():
    import hashlib
    h = {hashlib.sha256(b"alpha beta").hexdigest(), hashlib.sha256(b"gamma").hexdigest()}
    assert banned_hits("Alpha Beta", h) == 1
    assert banned_hits("GAMMA", h) == 1
    assert banned_hits("delta", h) == 0
    assert load_banned_hashes()


def test_banned_list_fails_closed(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_banned_hashes(tmp_path / "none")
    p = tmp_path / "x"
    p.write_text("# nothing\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_banned_hashes(p)
    p.write_text("zz\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_banned_hashes(p)


def test_gate_fails_without_banned_list(monkeypatch):
    def boom():
        raise FileNotFoundError("missing")
    monkeypatch.setattr(popia_gate, "load_banned_hashes", boom)
    assert any("fails closed" in f for f in popia_gate.check_tree())
