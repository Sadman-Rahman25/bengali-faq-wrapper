"""One paid call per question, whatever the officer clicks meanwhile
(QA hunt 2026-11-24, BUG-04; and BUG-30).

THE DEFECT. render_ask stored ask()'s result in st.session_state and marked
the question asked in a second step. Streamlit's fast reruns (on by default)
stop a run at its next checkpoint when a click arrives, and that write was
one: a click while the spinner showed -- Search again, Enter, a tab, the
theme -- dropped the paid result and the rerun paid again: the embedding,
the Groq call against the shared daily budget, a second pair of log rows.

AND THE OPPOSITE (BUG-30). The error card says "try again", but pressing
Search again with the same text did nothing: the question was already
marked asked.

WHAT IS CHECKED, on the real page through Streamlit's AppTest, with ask()
stubbed and counting:
  - a click arriving mid-answer (Streamlit's own request_rerun, what the
    server does on a click) costs one call, not two;
  - Search pressed during the spinner after a SUCCESSFUL answer costs one;
  - Search pressed again after an error card asks again;
  - Search pressed again after an answer shows it again, unpaid.
  - The question card (the locked design) draws with no call, and a
    TOPIC CHIP on Home opens the FAQ: no call either. (The sample-question
    chips that asked are gone with Direction B.)

CONVENTION 3. The canary runs the old two-step store under the same
harness and requires the second call -- so these tests cannot pass on a
harness that never interrupts a run.

No provider is called; every file is in a temp dir.

Runs standalone (python tests/test_rerun_ask.py) or under pytest.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PAGE = """
import os, sys
sys.path.insert(0, {root!r})
os.chdir({root!r})
import app, ui_parts
import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx
from streamlit.runtime.scriptrunner_utils.script_requests import RerunData
LOG, MODE = {log!r}, {mode!r}
def ask(q):
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write("x\\n")
    n = open(LOG, encoding="utf-8").read().count("x")
    if MODE in ("midflight", "search_midflight") and n == 1:
        if MODE == "search_midflight":
            # Ask pressed again while the spinner turns: the same text
            st.session_state["q"] = "a question"
            app.submitted()
        get_script_run_ctx().script_requests.request_rerun(RerunData())
    if MODE == "error":
        return {{"id": "D-%d" % n, "chunks": [], "error": "groq: 503"}}
    return {{"id": "D-%d" % n, "chunks": [], "faq": None,
             "answer": {{"id": "D", "answer": "ok", "citations": []}},
             "meta": {{"floor_fired": False}}, "guard": "stub",
             "budget": "", "gold_id": None}}
app.ask = ask
import quiz_app
quiz_app.render_quiz = lambda lang: None
st.session_state.setdefault("lang", "en")
if MODE != "card":
    st.session_state.setdefault("asked", "a question")
app.main()
"""

OLD = """
import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx
from streamlit.runtime.scriptrunner_utils.script_requests import RerunData
LOG = {log!r}
def ask(q):
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write("x\\n")
    if open(LOG, encoding="utf-8").read().count("x") == 1:
        get_script_run_ctx().script_requests.request_rerun(RerunData())
    return "answer"
q = "a question"
if st.session_state.get("_asked") != q:
    with st.spinner("..."):
        st.session_state["_result"] = ask(q)
    st.session_state["_asked"] = q
st.write(st.session_state.get("_result"))
"""


def _run(mode, template=PAGE, then=None):
    from streamlit.testing.v1 import AppTest
    d = Path(tempfile.mkdtemp())
    log = d / "calls.txt"
    try:
        (d / "s.py").write_text(template.format(root=str(ROOT), log=str(log),
                                                mode=mode), encoding="utf-8")
        at = AppTest.from_file(str(d / "s.py"), default_timeout=120)
        at.run()
        assert not at.exception, [e.message for e in at.exception]
        if then:
            then(at)
            assert not at.exception, [e.message for e in at.exception]
        return log.read_text(encoding="utf-8").count("x") if log.exists() else 0
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _search_again(at):
    """Ask again with the same question: the box empties on every send
    (2026-11-29), so "Edit question" puts it back first."""
    at.button(key="edit_q").click().run()
    assert at.text_input(key="q").value == "a question"
    at.button(key="ask_submit").click().run()


def _theme(at):
    at.button(key="theme_to_dark").click().run()


def _topic(at):
    """Tap Home's first topic chip: it opens the FAQ, filtered."""
    at.button(key="topic_dabi").click().run()
    assert at.session_state["faq_filter"] == "dabi"


def setup_module(_module):
    os.chdir(ROOT)


def test_a_click_mid_answer_costs_one_call():
    assert _run("midflight", then=_theme) == 1


def test_search_during_the_spinner_after_an_answer_costs_one_call():
    assert _run("search_midflight", then=_theme) == 1


def test_search_again_after_an_error_card_tries_again():
    assert _run("error", then=_search_again) == 2


def test_an_error_is_not_retried_by_a_theme_click():
    assert _run("error", then=_theme) == 1


def test_search_again_after_an_answer_shows_it_unpaid():
    assert _run("ok", then=_search_again) == 1


def test_the_question_card_costs_nothing_until_a_tap():
    assert _run("card") == 0


def test_a_topic_chip_costs_nothing():
    assert _run("card", then=_topic) == 0


def canary():
    n = _run("", template=OLD)
    hit = n == 2
    print("  canary two_step_store_loses_result  old pattern: %d calls  [%s]"
          % (n, "DETECTED" if hit else "MISSED"))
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
