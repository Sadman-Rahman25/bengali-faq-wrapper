"""A question of spaces or invisible characters asks nothing (QA hunt
2026-11-24, BUG-29).

"   ", or only U+200C/U+200B/U+FEFF, reached ask(): the embedder was asked
to embed "" (one quota item) and search returned 5 arbitrary chunks for the
model (the retrieval version; the wrapper keeps the FAQ embedder, faqindex); a content-free question ("What is it?") passed FAQ coverage against
every row. CONVENTION 3: the canary runs the old path, which hands the
embedder an empty string.
"""
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import embed  # noqa: E402
import faqmatch  # noqa: E402
import faqindex  # noqa: E402

BLANKS = ["   ", "‌", "​ ‍", "﻿\n\t"]


class _Counting:
    def __init__(self):
        self.calls = []

    def encode_task(self, texts, kind):
        self.calls.append(list(texts))
        import numpy as np
        return np.ones((len(texts), 4), dtype="float32")


def _index(model):
    ix = faqindex.FaqIndex()
    ix._model = model                          # no key, no network
    return ix


def test_the_faq_embedder_does_not_embed_a_blank():
    m = _Counting()
    ix = _index(m)
    for b in BLANKS:
        assert ix.query_vector(b) is None
    assert m.calls == [], m.calls


def test_the_faq_matcher_declines_a_question_without_content():
    hit, why = faqmatch.match("What is it?", None, None, [])
    assert hit is None and why == {"faq_rejected": "no content words"}


PAGE = """
import os, sys
sys.path.insert(0, {root!r}); os.chdir({root!r})
import app, streamlit as st
LOG = {log!r}
def ask(q):
    open(LOG, "a", encoding="utf-8").write("x")
    return {{"id": "D", "chunks": [], "error": "stub"}}
app.ask = ask
import quiz_app
quiz_app.render_quiz = lambda lang: None
st.session_state.setdefault("lang", "en")
st.session_state.setdefault("asked", {q!r})
app.main()
"""


def test_the_page_does_not_ask():
    from streamlit.testing.v1 import AppTest
    d = Path(tempfile.mkdtemp())
    try:
        for b in BLANKS:
            log = d / "calls.txt"
            (d / "s.py").write_text(PAGE.format(root=str(ROOT), log=str(log),
                                                q=b), encoding="utf-8")
            at = AppTest.from_file(str(d / "s.py"), default_timeout=120).run()
            assert not at.exception, at.exception
            assert not log.exists(), repr(b)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def canary():
    m = _Counting()
    embed._encode(m, [embed.query_text(embed.expand_banglish("   "))],
                  "query")                       # what query_vector did
    hit = m.calls == [[""]]
    print("  canary empty_embed  old path embeds %r  [%s]"
          % (m.calls, "DETECTED" if hit else "MISSED"))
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
