"""A product's status note (products.csv status_note_bn / status_note_en)
shows on every Ask answer that names the product, in the question's
language: in place of its status line (the note says the status once), and
on a "the manual does not say" reply.

Bengali fixtures are sliced from the registry CSVs, never typed.

Runs standalone (python tests/test_registry_status_note.py) or under pytest.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import registry  # noqa: E402


def setup_module(_module):
    os.chdir(ROOT)      # registry reads ./data/registry


def _noted():
    reg = registry.Registry(ROOT)
    noted = [p for p in reg.products if p.get("status_note_bn")]
    assert noted, "no product carries a status note"
    return reg, noted


def test_note_replaces_the_status_line_in_the_question_language():
    reg, noted = _noted()
    for p in noted:
        assert p["status_note_en"], p["product_id"]
        t, _c, _m = registry.apply_rules(p["name_bn"] + "?", "", reg=reg)
        assert t == p["status_note_bn"], t
        assert p["status_line_bn"] not in t and p["status_note_en"] not in t
        en_q = "Is the %s available?" % p["name_en"]
        for answer, abstained in (("", False), ("It is.", False),
                                  (p["status_line_bn"], True)):
            t, _c, _m = registry.apply_rules(en_q, answer, reg=reg,
                                             abstained=abstained)
            assert p["status_note_en"] in t and p["status_note_bn"] not in t, t


def test_banglish_question_answered_in_bengali_gets_the_bengali_note():
    """The model reads Banglish as Bengali: the note follows its answer."""
    reg, noted = _noted()
    bn_answer = next(r for r in reg.not_available)["bot_says_bn"]
    for p in noted:
        q = "%s ki ekhon deya jabe?" % p["name_banglish"]
        t, _c, _m = registry.apply_rules(q, bn_answer, reg=reg)
        assert p["status_note_bn"] in t and p["status_note_en"] not in t, t


def test_note_on_a_withheld_reply():
    reg, noted = _noted()
    # not_available row 8, "when did it stop?": its own words make the question
    when = next(r for r in reg.not_available if r["lists"] == "suspended")
    for p in noted:
        q = "%s %s?" % (p["name_bn"], when["bot_says_bn"].split(",")[0])
        t, _c, m = registry.apply_rules(q, "", reg=reg)
        assert "4:not_available" in m["rules_fired"], m
        assert p["status_note_bn"] in t, t


def test_no_note_without_one():
    reg, _noted_rows = _noted()
    plain = [p for p in reg.products
             if p["status_line_bn"] and not p.get("status_note_bn")]
    notes = [p["status_note_bn"] for p in reg.products if p.get("status_note_bn")]
    for p in plain:
        t, _c, _m = registry.apply_rules(p["name_bn"] + "?", "", reg=reg)
        assert not any(n in t for n in notes), (p["product_id"], t)


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    setup_module(None)
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
