"""The answer clean-up (answer_clean.clean), on answers made to need it.

  - currency: ₹, Rs, INR, $, taka -> "টাকা" in Bangla, "Tk" in English
  - arrows, ~, comparison signs, stray ** and ## -> sentences, label: value
  - decimal lakh -> as people say it: ২৫ হাজার, 1 lakh 50,000; লাখ when
    the clause says লাখ; ০.২৫ টাকা (a real decimal) untouched
  - one language: English labels in a Bangla answer, Bangla glosses in an
    English one, Western/Bangla digits; product names keep their form
  - NUMBERS NEVER CHANGE: every figure out is a figure in; a figure the
    clause does not state takes its line with it (the clause pointer)

The answer you saw on 2026-11-29 (D-20261129T032320593400Z) is case 1.
Runs standalone (python tests/test_answer_clean.py) or under pytest.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import answer_clean as ac  # noqa: E402

# a made-up clause line in the manual's shape, not the manual's text
CLAUSE = ("নিয়মিত সঞ্চয়ঃ ২৫ হাজার থেকে ৩ লক্ষ টাকা পর্যন্ত লোনে - ন্যূনতম ৫০০ টাকা। "
          "৩ লক্ষের উপর থেকে ১০ লক্ষ টাকা পর্যন্ত লোনে - ন্যূনতম ১,০০০ টাকা। "
          "১০ লক্ষ টাকার উপর লোনে - ন্যূনতম ২,০০০ টাকা; সার্ভিস চার্জ "
          "< ৫,০০,০০০: ২৪%; বয়স ১৮-৭০ বছর; প্রিমিয়াম ১ মাস: ০.২৫ টাকা")
SEEN = ("- **Regular savings (নিয়মিত সঞ্চয়):**  \n"
        "  * Loan ₹0.25 – ৩ লক্ষ → minimum ₹৫০০ per month  \n"
        "  * Loan > ১০ লক্ষ → minimum ₹২,০০০ per month")


def setup_module(_m):
    os.chdir(ROOT)


def clean(text, lang, clauses=CLAUSE, cite="progoti §1.1.2"):
    return ac.clean(text, lang, clauses, cite)[0]


def test_the_answer_seen_on_the_page():
    for lang in ("bn", "en"):
        out = clean(SEEN, lang)
        for bad in ("₹", "→", "০.২৫ লক্ষ", "0.25", "(নিয়মিত"):
            assert bad not in out, (lang, bad, out)
    assert "২৫ হাজার থেকে ৩ লক্ষ টাকা" in clean(SEEN, "bn")
    assert "লোন ২৫ হাজার থেকে ৩ লক্ষ টাকা: সর্বনিম্ন ৫০০ টাকা প্রতি মাসে"         in clean(SEEN, "bn"), clean(SEEN, "bn")
    en = clean(SEEN, "en")
    assert "Tk 25,000–3 lakh" in en and "minimum Tk 500" in en, en


def test_currency():
    assert clean("সর্বনিম্ন ₹৫০০", "bn") == "সর্বনিম্ন ৫০০ টাকা"
    assert clean("সর্বনিম্ন Rs. ৫০০", "bn") == "সর্বনিম্ন ৫০০ টাকা"
    assert clean("সর্বনিম্ন Tk ৫০০", "bn") == "সর্বনিম্ন ৫০০ টাকা"
    assert clean("সর্বনিম্ন ৫০০ টাকা", "bn") == "সর্বনিম্ন ৫০০ টাকা"
    assert clean("The minimum is Rs. 500.", "en") == "The minimum is Tk 500."
    assert clean("The minimum is INR 1,000.", "en") == "The minimum is Tk 1,000."
    assert clean("The minimum is $500.", "en") == "The minimum is Tk 500."
    assert clean("The minimum is 500 taka.", "en") == "The minimum is Tk 500."
    assert clean("The minimum is Tk 500.", "en") == "The minimum is Tk 500."


def test_arrows_and_symbols():
    assert clean("৩ লক্ষ টাকার লোন → ৫০০ টাকা", "bn") == "৩ লক্ষ টাকার লোন: ৫০০ টাকা"
    assert clean("Loan Tk 3 lakh => Tk 500", "en") == "Loan Tk 3 lakh: Tk 500"
    assert clean("< ৫,০০,০০০: ২৪%", "bn") == "৫,০০,০০০-এর কম: ২৪%"
    assert clean("< ৫ লক্ষ টাকা – ২৪%", "bn") == "৫ লক্ষ টাকার কম – ২৪%"
    assert clean("> ১০ লক্ষ: ২,০০০ টাকা", "bn") == "১০ লক্ষের বেশি: ২,০০০ টাকা"
    assert clean("≥ 10 lakh: 20%", "en", CLAUSE + " ≥ ১০,০০,০০০ — ২০%") \
        == "10 lakh or more: 20%"
    assert clean("বয়স ১৮~৭০ বছর", "bn") == "বয়স ১৮–৭০ বছর"
    # the sign after its amount (the live app's log, 2026-09-20)
    assert clean("পরিমাণ ৫,০০,০০০ টাকা ≤  এবং < ১০,০০,০০০: ২২%", "bn",
                 CLAUSE + " ১০,০০,০০০ ২২%") \
        == "পরিমাণ ৫,০০,০০০ টাকা বা তার বেশি এবং ১০,০০,০০০-এর কম: ২২%"


def test_markdown():
    assert clean("## নিয়মিত সঞ্চয়", "bn") == "**নিয়মিত সঞ্চয়**"
    assert clean("**নিয়মিত সঞ্চয়: ৫০০ টাকা", "bn") == "নিয়মিত সঞ্চয়: ৫০০ টাকা"
    assert clean("**নিয়মিত সঞ্চয়:** ৫০০ টাকা", "bn") == "**নিয়মিত সঞ্চয়:** ৫০০ টাকা"
    assert clean("ক\n---\nখ", "bn") == "ক\n\nখ"
    table = "| ঋণের পরিমাণ | সঞ্চয় |\n|---|---|\n| ৩ লক্ষ টাকা | ৫০০ টাকা |"
    assert clean(table, "bn") == table


def test_decimal_lakh():
    assert clean("০.২৫–৩ লক্ষ টাকা", "bn") == "২৫ হাজার থেকে ৩ লক্ষ টাকা"
    assert clean("from 0.25 lakh to 3 lakh", "en") == "from 25,000 to 3 lakh"
    assert clean("Tk 25 thousand – 3 lakh", "en") == "Tk 25,000–3 lakh"
    # the clause says ১.৫ লক্ষ only: "১ লক্ষ ৫০ হাজার" is one figure, its
    # value, not ১ লক্ষ and ৫০ হাজার (each absent) taking the line with it
    big = CLAUSE + " লোন ১.৫ লক্ষ হলে"
    assert clean("১.৫ লক্ষ টাকা", "bn", big) == "১ লক্ষ ৫০ হাজার টাকা"
    assert clean("Tk 1.5 lakh", "en", big) == "Tk 1 lakh 50,000"
    lakh = CLAUSE.replace("লক্ষ", "লাখ")
    assert clean("০.২৫–৩ লক্ষ টাকা", "bn", lakh) == "২৫ হাজার থেকে ৩ লাখ টাকা"
    assert clean("১ মাস: ০.২৫ টাকা", "bn") == "১ মাস: ০.২৫ টাকা"   # a real decimal


def test_one_language():
    assert clean("**Loan amount (নতুন লোনের ক্ষেত্রে):** ৩ লক্ষ টাকা", "bn") \
        == "**নতুন লোনের ক্ষেত্রে:** ৩ লক্ষ টাকা"
    assert clean("সর্বনিম্ন 500 টাকা", "bn") == "সর্বনিম্ন ৫০০ টাকা"
    assert clean("minimum ৫০০ টাকা প্রতি মাসে লোনে", "bn") \
        == "সর্বনিম্ন ৫০০ টাকা প্রতি মাসে লোনে"
    assert clean("Regular savings (নিয়মিত সঞ্চয়): Tk ৫০০", "en") \
        == "Regular savings: Tk 500"
    # a product's name keeps the existing form: English, Bengali in brackets
    import registry
    p = next(p for p in registry.load().products
             if p["name_en"].isascii() and p["name_en"])
    line = f'{p["name_en"]} ({p["name_bn"]}) is given.'
    assert clean(line, "en", "") == line
    # a citation tag is the page's to render, in either language; a clause
    # number after a Bengali name is text (sweep L-08)
    assert "dabi_2025 §1.1.2" in clean("দেখুন dabi_2025 §1.1.2", "bn")
    import productmatch as pm
    prog = pm.PROGRAMME_NAMES["progoti"][0]          # read, not typed (C2)
    assert clean(f"দেখুন {prog} §1.1.3", "bn") == f"দেখুন {prog} §১.১.৩"


def test_known_misspellings():
    # the words from the table itself, not typed (CONVENTIONS rule 2)
    for wrong, right in ac.SPELLING:
        w = wrong.split("(")[0]
        assert clean(f"ম্যানুয়ালে {w} লেখা", "bn") == f"ম্যানুয়ালে {right} লেখা"
    assert clean("ফরমালিটি নয়", "bn") == "ফরমালিটি নয়"
    # product names as the model misspelt them (answer sweep, 2026-11-29),
    # each to the name productmatch and the registry hold
    import productmatch as pm
    import registry
    prog = pm.PROGRAMME_NAMES["progoti"][0]
    sadhin = next(p["name_bn"] for p in registry.load().products
                  if p["product_id"] == "shadhin_loan").split()[0]
    assert clean("প্রোগতি লোনের কিস্তি", "bn") == f"{prog} লোনের কিস্তি"
    assert clean("সদহিন ঋণের কিস্তি", "bn") == f"{sadhin} ঋণের কিস্তি"


def test_a_wrong_language_line_stays_whole():
    # an English answer that came back in Bengali (X-02, 2026-11-29): its
    # lines keep টাকা and Bengali digits, never "3 lakhের উপর"
    row = "| ৩ লক্ষের উপর থেকে ১০ লক্ষ টাকা | ১,০০০ টাকা |"
    assert clean(row, "en") == row


def test_numbers_never_change():
    for lang in ("bn", "en"):
        out = clean(SEEN, lang)
        assert ac.values(out) <= ac.values(SEEN) | ac.values(CLAUSE), \
            (lang, ac.values(out) - ac.values(SEEN) - ac.values(CLAUSE))


def test_a_figure_the_clause_lacks_takes_its_line():
    text = "- সর্বনিম্ন ৫০০ টাকা\n- সর্বোচ্চ ৯,৯৯৯ টাকা\n- বয়স ১৮-৭০ বছর"
    out = clean(text, "bn").splitlines()
    assert out[0] == "- সর্বনিম্ন ৫০০ টাকা" and out[2] == "- বয়স ১৮-৭০ বছর"
    assert "৯,৯৯৯" not in out[1] and "progoti §1.1.2" in out[1], out[1]
    assert out[1] == "- " + ac.pointer("bn", "progoti §1.1.2")
    # no clause text: nothing to check against, nothing replaced
    assert "৯,৯৯৯" in clean(text, "bn", "")


def test_canary_the_figure_check_can_fire():
    # CONVENTION 3: with the check's own values emptied, the line survives
    real = ac.values
    ac.values = lambda _t: {9999.0}
    ac._VALUES.clear()
    try:
        assert "৫০০" not in clean("- সর্বনিম্ন ৫০০ টাকা", "bn")
    finally:
        ac.values = real
        ac._VALUES.clear()


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    setup_module(None)
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("  PASS", name)
            except AssertionError as e:
                fails += 1
                print("  FAIL", name, "--", str(e)[:400])
    sys.exit(1 if fails else 0)
