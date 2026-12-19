"""The question box empties on every send (2026-11-29).

  - Ask (or Enter) sends the box's question and empties the box -- Home's
    and the one under an answer -- and "You asked: ..." keeps the question
    above its answer;
  - "Edit question" puts the asked question back in the box;
  - an empty box (or spaces, or zero-width characters) sends nothing;
  - the same question pressed again before its answer is on the page -- a
    double click while the spinner turns -- is one question, one call.

On the real page through Streamlit's AppTest, ask() stubbed and counting.
The questions are the FAQ's own, in Bangla (not typed here).

Runs standalone (python tests/test_question_box.py) or under pytest.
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
sys.path.insert(0, {root!r}); os.chdir({root!r})
import app, quiz_app
import streamlit as st
LOG, MODE = {log!r}, {mode!r}
def ask(q):
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(q + "\\n")
    if MODE == "double" and open(LOG, encoding="utf-8").read().count("\\n") == 1:
        st.session_state["q"] = q          # Ask pressed again, mid-spinner
        app.submitted()
    return {{"id": "D", "chunks": [], "faq": None,
             "answer": {{"id": "D", "answer": "ok", "citations": []}},
             "meta": {{"floor_fired": False}}, "guard": "stub",
             "budget": "", "gold_id": None}}
app.ask = ask
quiz_app.render_quiz = lambda lang: None
st.session_state.setdefault("lang", "bn")
app.main()
"""


def setup_module(_module):
    os.chdir(ROOT)


def _questions():
    import faq
    rows = {r["id"]: r for r in faq.load()}
    return rows["F-02"]["question_bn"], rows["F-11"]["question_bn"]


class _Page:
    def __init__(self, mode=""):
        from streamlit.testing.v1 import AppTest
        self.dir = Path(tempfile.mkdtemp())
        self.log = self.dir / "calls.txt"
        (self.dir / "s.py").write_text(
            PAGE.format(root=str(ROOT), log=str(self.log), mode=mode),
            encoding="utf-8")
        self.at = AppTest.from_file(str(self.dir / "s.py"),
                                    default_timeout=180).run()
        assert not self.at.exception, self.at.exception

    def send(self, text):
        self.at.text_input(key="q").input(text)
        self.at.button(key="ask_submit").click().run()
        assert not self.at.exception, self.at.exception

    def calls(self):
        return (self.log.read_text(encoding="utf-8").splitlines()
                if self.log.exists() else [])

    def box(self):
        return self.at.text_input(key="q").value

    def shown(self):
        return " ".join(m.value for m in self.at.markdown)

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)


def test_sending_empties_the_box_and_keeps_the_question():
    import ui_parts
    import ui_strings
    q1, q2 = _questions()
    pg = _Page()
    try:
        pg.send(q1)                                   # Home's box
        assert pg.box() == "", pg.box()
        md = pg.shown()
        assert ui_parts.esc(ui_strings.STRINGS["you_asked"]["bn"]) in md
        assert f'<span class="bfa-quote">{ui_parts.esc(q1)}</span>' in md
        assert pg.calls() == [q1]
        pg.send(q2)                                   # the box under it
        assert pg.box() == ""
        assert f'<span class="bfa-quote">{ui_parts.esc(q2)}</span>' in pg.shown()
        assert pg.calls() == [q1, q2]
    finally:
        pg.close()


def test_edit_question_puts_it_back():
    q1, _q2 = _questions()
    pg = _Page()
    try:
        pg.send(q1)
        pg.at.button(key="edit_q").click().run()
        assert pg.box() == q1
        assert pg.calls() == [q1]                     # editing asks nothing
    finally:
        pg.close()


def test_an_empty_box_sends_nothing():
    pg = _Page()
    try:
        for blank in ("", "   ", "‌​"):
            pg.send(blank)
        assert pg.calls() == []
        assert 'class="bfa-asked"' not in pg.shown()
        try:
            submits = pg.at.session_state["_submits"]
        except KeyError:                   # never set: nothing was sent
            submits = 0
        assert submits == 0, submits
    finally:
        pg.close()


def test_a_double_press_is_one_question():
    q1, _q2 = _questions()
    pg = _Page("double")
    try:
        pg.send(q1)
        assert pg.calls() == [q1], pg.calls()
        assert pg.at.session_state["_submits"] == 1
        pg.send(q1)          # again once its answer is shown: no new call
        assert pg.calls() == [q1]
    finally:
        pg.close()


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
                print("  FAIL", name, "--", str(e)[:300])
    sys.exit(1 if fails else 0)
