"""The quiz score and earlier answers survive any click (QA hunt 2026-11-24,
BUG-26), in Direction B's one-question-at-a-time quiz.

THE DEFECT. The old quiz drew the score and the explanations only on the
run the submit click started (st.form_submit_button is True on that run
alone). The tabs rerun on change, and so do the language and theme
switches: any click after submitting wiped the results. The explanations
are the point of the quiz.

WHAT IS CHECKED, through Streamlit's AppTest on the WHOLE PAGE (app.main(),
the real bank, no model): one question answered right, the next wrong.
Then, in turn, the tab switched away and back, the language switched to
Bangla, the theme switched to dark -- and after each: the score ("1/2 right
so far", in the page's language), one mark right and one wrong, every other
question still to do, the wrong pick still shown as "Your answer" on the
second question, and the answers in session state unchanged.

CONVENTION 3. The canary runs the same test on the same page with BUG-26's
shape put back: the quiz's state kept only for the run a quiz click
started, and dropped on any other. The test must fail.

No model, no index, no network.

Runs standalone (python tests/test_quiz_results_persist.py) or under pytest.
"""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SCRIPT = """
import os, sys
sys.path.insert(0, {root!r}); os.chdir({root!r})
import streamlit as st
import app
if os.environ.get("QZ_CANARY") and not any(
        k.startswith("qz_") and st.session_state.get(k) is True
        for k in list(st.session_state.keys())):
    for k in ("quiz_answers", "quiz_pos"):     # BUG-26: gone on other runs
        st.session_state.pop(k, None)
st.session_state.setdefault("lang", "en")
st.session_state.setdefault("tabs", app.t("tab_quiz", "en"))
app.main()
"""


def setup_module(_module):
    os.chdir(ROOT)


def _md(at):
    return " ".join(m.value for m in at.markdown)


def _tile(at, q, right):
    opts = list(q["options"])
    i = (opts.index(q["correct"]) if right
         else next(j for j, o in enumerate(opts) if o != q["correct"]))
    at.button(key=f"qz_opt_{q['id']}_{i}").click().run()
    assert not at.exception, at.exception
    return opts[i]


def _play():
    """Q1 right, Next, Q2 wrong. -> (at, q2, {id: pick})"""
    from streamlit.testing.v1 import AppTest
    import quiz_app
    at = AppTest.from_string(SCRIPT.format(root=str(ROOT)),
                             default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    bank = {q["id"]: q for q in quiz_app.bank()[0]}
    q1, q2 = (bank[i] for i in at.session_state["quiz_ids"][:2])
    picks = {q1["id"]: _tile(at, q1, right=True)}
    at.button(key="qz_next").click().run()
    picks[q2["id"]] = _tile(at, q2, right=False)
    return at, q2, picks


def _check(at, lang, q2, picks, after):
    import ui_parts
    assert not at.exception, (after, at.exception)
    md = _md(at)
    score = re.search(r'<p class="qz-score">(.*?)</p>', md)
    # The big score, "/2" after it, and the words (the locked design).
    n = ui_parts._app().n
    want = (f'<span class="big">{n(1, lang)}<span class="of">/{n(2, lang)}'
            f'</span></span> <span class="sofar">'
            f'{ui_parts.esc(ui_parts.t("quiz_right_so_far", lang))}</span>')
    assert score and score.group(1) == want, (after, "score",
                                              score and score.group(1), want)
    marks = re.findall(r'<li class="qz-mark (\w+)"', md)
    assert marks[:2] == ["right", "wrong"], (after, "marks", marks)
    assert set(marks[2:]) == {"todo"}, (after, "marks", marks)
    assert ui_parts.esc(q2["question_bn"]) in md, (after, "not on question 2")
    assert ui_parts.esc(ui_parts.t("quiz_your_answer", lang)) in md, (
        after, "the wrong pick is no longer marked as yours")
    assert dict(at.session_state["quiz_answers"]) == picks, (after, "picks")


def test_score_and_answers_survive_tab_language_and_theme():
    import app
    at, q2, picks = _play()
    _check(at, "en", q2, picks, "right after the second answer")

    at.session_state["tabs"] = app.t("tab_ask", "en")
    at.run()
    assert at.session_state["tabs"] == app.t("tab_ask", "en"), "no tab switch"
    at.session_state["tabs"] = app.t("tab_quiz", "en")
    at.run()
    _check(at, "en", q2, picks, "after the Ask tab and back")

    at.button_group(key="lang_w").set_value("bn").run()
    _check(at, "bn", q2, picks, "after the switch to Bangla")

    at.button(key="theme_to_dark").click().run()
    assert at.session_state["theme"] == "dark", "no theme switch"
    _check(at, "bn", q2, picks, "after the switch to dark")


def canary():
    os.environ["QZ_CANARY"] = "1"
    try:
        test_score_and_answers_survive_tab_language_and_theme()
        hit, why = False, "passed"
    except AssertionError as e:
        hit, why = True, str(e)[:120]
    finally:
        del os.environ["QZ_CANARY"]
    print("  canary state_only_on_the_click_run  %s  [%s]"
          % (why, "DETECTED" if hit else "MISSED"))
    return hit


def test_canary_fires():
    assert canary()


def main():
    setup_module(None)
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("  PASS", name)
            except AssertionError as e:
                fails += 1
                print("  FAIL", name, "--", str(e)[:300])
    print("\nPASS" if not fails else "\nFAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
