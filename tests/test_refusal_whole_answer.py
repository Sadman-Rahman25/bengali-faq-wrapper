"""Only an answer that declines AS A WHOLE is a refusal (2026-11-24).

THE DEFECT. gold_eval.is_abstention fired on a refusal phrase anywhere in
the text. D-20261026T173450247488Z gave nine cited facts in four sections,
and one bullet ended "(... উল্লেখ নেই)": the page put "the clauses were
read, and they do not give an answer" under a full answer, and metric 3
would have scored it a refusal.

WHAT IS CHECKED, in Bangla and English. Not refusals: a list of facts with
the phrase in a bracketed aside, or in a later bullet. Still refusals: a
refusal sentence; the registry's status line followed by one (two stored
cases); a refusal followed by the figure it cites as not applying (S-002);
a list that opens by declining; an answer that is only an aside. The page's
model_refused agrees; the note's copy names no figure.

Fixtures: sentences of a tracked Dabi chunk, a status line from
products.csv, and gold_eval's own markers -- no Bengali typed here.
CONVENTION 3: the canary is the old reading (a phrase anywhere), which
calls both list answers refusals.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import gold_eval as ge  # noqa: E402

DANDA = "\u0964"


def _facts():
    """Two sentences of a tracked Dabi chunk, and its heading."""
    p = ROOT / "deploy/data/processed/chunks_dabi_2025_final.jsonl"
    for line in p.read_text(encoding="utf-8").splitlines():
        c = json.loads(line)
        s = [x.strip() for x in c["display_text"].split(DANDA)
             if len(x.strip()) > 30 and not ge._marked(x)]
        if len(s) >= 2:
            return (c.get("heading_path") or ["x"])[-1], s[0], s[1]


def _status_line():
    import registry
    os.chdir(ROOT)
    return registry.load(".").products[0]["status_line_bn"]


def _bn():
    head, s1, s2 = _facts()
    no = ge.ABSTAIN_BN[0]                                   # উল্লেখ নেই
    refusal = s1.split(" ")[0] + " " + no + DANDA
    return {
        "aside": "**%s**\n- %s%s\n- %s (%s)%s" % (head, s1, DANDA, s2, no, DANDA),
        "later_bullet": "- %s%s\n- %s; %s%s" % (s1, DANDA, s2, no, DANDA),
        "refusal": refusal,
        "status_then_refusal": _status_line() + " " + refusal,
        "refusal_then_cited": refusal + " " + s1 + DANDA,
        "first_bullet": "- %s\n- %s%s" % (refusal, s1, DANDA),
        "only_aside": "(" + refusal + ")",
    }


EN = {
    "aside": ("**Dabi §6.3**\n- Selection follows three steps.\n"
              "- Two screening steps are used (the details are not stated "
              "here)."),
    "later_bullet": ("- Selection follows three steps.\n- Two screening "
                     "steps are used; the details are not stated here."),
    "refusal": "The manual does not state the ceiling for this loan.",
    "refusal_then_cited": ("The manual does not state the GM's approval "
                           "limit. Clause 9.2.1 gives a purchase limit, which "
                           "does not apply."),
    "first_bullet": ("- The fee is not stated in the manual.\n- The term is "
                     "twelve months."),
    "only_aside": "(Not in the manual.)",
}
ANSWERS = ("aside", "later_bullet")


def test_a_refusal_phrase_inside_a_list_of_facts_is_not_a_refusal():
    for lang, cases in (("bn", _bn()), ("en", EN)):
        for k in ANSWERS:
            assert not ge.is_abstention(cases[k]), (lang, k, cases[k])


def test_an_answer_that_declines_as_a_whole_still_is_one():
    for lang, cases in (("bn", _bn()), ("en", EN)):
        for k, text in cases.items():
            if k not in ANSWERS:
                assert ge.is_abstention(text), (lang, k, text)


def test_the_page_agrees_both_ways():
    import app
    meta = {"model": "stub", "answer_kept": True}
    for lang, cases in (("bn", _bn()), ("en", EN)):
        assert not app.model_refused(cases["aside"], meta), lang
        assert app.model_refused(cases["refusal"], meta), lang


def test_the_note_names_no_figure():
    import ui_strings
    body = ui_strings.STRINGS["abstain_body"]
    assert "figure" not in body["en"]
    assert "\u09b8\u0982\u0996\u09cd\u09af\u09be" not in body["bn"]   # সংখ্যা


def canary():
    old = [k for lang, cases in (("bn", _bn()), ("en", EN))
           for k in ANSWERS if ge._marked(cases[k])]
    hit = len(old) == 2 * len(ANSWERS)
    print("  canary refusal_anywhere  old reading calls %d of %d list "
          "answers refusals  [%s]" % (len(old), 2 * len(ANSWERS),
                                      "DETECTED" if hit else "MISSED"))
    return hit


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
