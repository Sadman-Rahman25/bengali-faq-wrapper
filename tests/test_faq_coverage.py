"""FAQ coverage checks figures as whole numbers and plurals gently (QA hunt
2026-11-24, BUG-20).

Coverage stops "same product, but a fact the answer lacks". It dropped
single-digit figures ("৬ মাস" passed for the 18-month loan), covered "২০" by
200, and stripped every trailing s ("loss" -> "lo" matched "loan"). Measured
after the fix: faqmatch --measure unchanged, 74 of 123 should-match
questions still get their answer, 0 a wrong one.
CONVENTION 3: the canary is the old rule covering 20 with 200.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import faqmatch as fm  # noqa: E402


def test_figures_are_whole_numbers():
    assert "6" in fm.content_words("loan of 6 months")
    assert not fm._covered("6", "loan of 18 months")
    assert not fm._covered("20", "a fee of 200 taka")
    assert fm._covered("200", "a fee of 200 taka")


def test_a_plural_loses_one_s():
    assert not fm._covered("loss", "loan rules")
    assert fm._covered("loans", "loan rules")
    assert fm._covered("class", "class rules")


def test_either_i_reaches_the_answer():
    """প্রাণি (as the manuals print it, and the FAQ since 2026-11-27) and
    প্রাণী (as an officer may type it): either spelling covers the other,
    and the fold covers nothing else. No product names here (Convention
    2)."""
    def row(q):
        return {"question_bn": q, "answer_bn": "", "question_en": "",
                "answer_en": ""}
    assert fm.uncovered("প্রাণি চিকিৎসার খরচ", row("প্রাণী চিকিৎসার খরচ")) == []
    assert fm.uncovered("প্রাণী চিকিৎসার খরচ", row("প্রাণি চিকিৎসার খরচ")) == []
    assert fm.uncovered("ছাগল চিকিৎসার খরচ",
                        row("প্রাণী চিকিৎসার খরচ")) == ["ছাগল"]


def test_pashu_reaches_the_prani_answer():
    """Matching only: an officer's পশু is read as the FAQ's প্রাণি, so
    গবাদিপশু reaches what গবাদিপ্রাণি reaches, case endings and either i
    included; a different word is still not covered."""
    def row(q):
        return {"question_bn": q, "answer_bn": "", "question_en": "",
                "answer_en": ""}
    faq_text = row("গবাদিপ্রাণীর চিকিৎসার খরচ")
    assert fm.uncovered("গবাদিপশুর চিকিৎসার খরচ", faq_text) == []
    assert fm.uncovered("গবাদিপশু চিকিৎসার খরচ", faq_text) == []
    assert fm.uncovered("পশুর চিকিৎসার খরচ", row("প্রাণির চিকিৎসার খরচ")) == []
    assert fm.uncovered("ছাগলের চিকিৎসার খরচ", faq_text) == ["ছাগলের"]


def test_the_faq_spells_it_as_the_manuals_do():
    """The FAQ's own text says প্রাণি, never প্রাণী (2026-11-27), and an
    officer's গবাদিপশু or the other i still reaches those answers. The
    questions are the FAQ's own, respelled -- not typed here."""
    import os
    import faq
    os.chdir(ROOT)             # faq and the registry read repo paths
    rows = faq.load()
    left = [(r["id"], f) for r in rows
            for f in ("question_bn", "answer_bn", "question_en", "answer_en")
            if "প্রাণী" in r[f]]
    assert not left, left
    asked = [r for r in faq.shown(rows) if "প্রাণি" in r["question_bn"]]
    assert asked
    for r in asked:
        for typed in (r["question_bn"].replace("প্রাণি", "পশু"),
                      r["question_bn"].replace("প্রাণি", "প্রাণী")):
            assert fm.uncovered(typed, r) == [], (r["id"], typed)


def canary():
    old = re.search(r"(?<![a-z])" + re.escape("20".rstrip("s")), "a fee of 200 taka")
    print("  canary number_prefix  old rule covers 20 with 200: %s  [%s]"
          % (bool(old), "DETECTED" if old else "MISSED"))
    return bool(old)


def test_canary_fires():
    assert canary()


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("  PASS", name)
            except AssertionError as e:
                fails += 1
                print("  FAIL", name, "--", e)
    sys.exit(1 if fails else 0)
