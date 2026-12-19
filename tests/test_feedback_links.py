"""Yes / Report a problem: where a click goes.

Runs standalone (python tests/test_feedback_links.py) or under pytest. No
provider call: the page is drawn with a reviewed FAQ answer from a stub.

  - NOT LOCALHOST (Streamlit Cloud), NO FORM SET: no buttons at all. A
    click would be written to a file that does not outlive a restart.
  - LOCALHOST, NO FORM SET: the two buttons, which write the local file.
  - FEEDBACK_FORM_URL SET: two links to the form instead, each pre-filled
    with the answer's id, the choice, the language and the kind of answer.
  - NEVER THE QUESTION: a {question} placeholder in the link (as typed, or
    as Google encodes it) is blanked, and no part of what was asked is
    anywhere in the link. The link reaches Google when the form opens, and
    a question can name a client.
  - A link that is not an https Google Form counts as not set.
  - is_local: localhost, 127.0.0.1 and ::1 only; a host that merely
    starts with "localhost" is not.

The test sets a secret in every run: AppTest only swaps st.secrets when it
is given one, so a real .streamlit/secrets.toml cannot leak in.

CONVENTION 3. The canary breaks the two things the tests guard: the host
check (every host counts as localhost, so the Cloud page has buttons) and
the question (filled into its placeholder, as the first version of this
feature did). The tests must fail.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FORM = ("https://docs.google.com/forms/d/e/TESTFORM/viewform?usp=pp_url"
        "&entry.1=%7Bid%7D&entry.3=%7Bfeedback%7D"
        "&entry.4=%7Blang%7D&entry.5=%7Bkind%7D")
# A question as Google's pre-fill link writes it, and as typed by hand.
ASKS = ("&entry.2=%7Bquestion%7D", "&entry.2={question}")
QUESTION = 'ঋণ & "সঞ্চয়" কত? #2 a=b'

SCRIPT = """
import os, sys
sys.path.insert(0, {root!r})
os.chdir({root!r})
import app, faq, quiz_app, ui_parts
import streamlit as st
row = next(r for r in faq.load() if r["id"] == "F-07")
saved = (app.ask, quiz_app.render_quiz, ui_parts.on_localhost,
         ui_parts.prefilled)
app.ask = lambda q: {{"id": "D-fb", "chunks": [], "meta": {{}},
                     "faq": {{"id": "F-07", "score": 0.95, "lang": "bn",
                              "row": row, "view": faq.view(row, "bn")}}}}
quiz_app.render_quiz = lambda lang: None
if os.environ["FB_TEST_LOCAL"] == "1" or os.environ.get("FB_TEST_CANARY"):
    ui_parts.on_localhost = lambda: True
if os.environ.get("FB_TEST_CANARY"):
    real = saved[3]
    ui_parts.prefilled = lambda url, v: real(
        url.replace("{{question}}", st.session_state["asked"]), v)
st.session_state.setdefault("lang", "en")
st.session_state.setdefault("asked", os.environ["FB_TEST_Q"])
try:
    app.main()
finally:
    (app.ask, quiz_app.render_quiz, ui_parts.on_localhost,
     ui_parts.prefilled) = saved
"""


def setup_module(_module):
    # Done here and in main(), not at import (Convention 1).
    os.chdir(ROOT)


def _page(local, form=None):
    """The answer page. -> (button keys, [(label, url)] of link buttons,
    the page's markdown)."""
    from streamlit.testing.v1 import AppTest
    d = Path(tempfile.mkdtemp())
    try:
        (d / "s.py").write_text(SCRIPT.format(root=str(ROOT)),
                                encoding="utf-8")
        os.environ.update(FB_TEST_LOCAL="1" if local else "0",
                          FB_TEST_Q=QUESTION)
        at = AppTest.from_file(str(d / "s.py"), default_timeout=120)
        at.secrets["FB_TEST_ISOLATE"] = "1"
        if form:
            at.secrets["FEEDBACK_FORM_URL"] = form
        at.run()
        assert not at.exception, at.exception
        md = " ".join(m.value for m in at.markdown)
        assert "bfa-answer-card" in md, "no answer drawn: the test is empty"
        links = [(e.proto.label, e.proto.url) for e in at.get("link_button")]
        return {b.key for b in at.button}, links, md
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_no_buttons_on_cloud_without_a_form():
    keys, links, md = _page(local=False)
    assert not {"fb_yes", "fb_report"} & keys, keys
    assert not links, links
    assert "Did this help?" not in md


def test_the_local_file_on_localhost_without_a_form():
    keys, links, md = _page(local=True)
    assert {"fb_yes", "fb_report"} <= keys, keys
    assert not links, links
    assert "Did this help?" in md


def test_with_a_form_the_buttons_open_it_prefilled():
    for local in (False, True):
        keys, links, md = _page(local=local, form=FORM)
        assert not {"fb_yes", "fb_report"} & keys, (local, keys)
        assert [label for label, _u in links] == ["Yes", "Report a problem"]
        for (_label, url), choice in zip(links, ("yes", "problem")):
            parts = urlsplit(url)
            assert (parts.scheme, parts.hostname) == ("https",
                                                      "docs.google.com")
            got = parse_qs(parts.query)
            assert got == {"usp": ["pp_url"], "entry.1": ["D-fb"],
                           "entry.3": [choice], "entry.4": ["en"],
                           "entry.5": ["checked"]}, got


def test_a_question_placeholder_is_ignored():
    for ask in ASKS:
        _keys, links, _md = _page(local=False, form=FORM + ask)
        assert len(links) == 2, (ask, links)
        for _label, url in links:
            parts = urlsplit(url)
            got = parse_qs(parts.query, keep_blank_values=True)
            assert got.get("entry.2") == [""], (ask, got)
            assert got["entry.1"] == ["D-fb"], (ask, got)
            assert parts.fragment == "", (ask, url)
            # no piece of the question in any decoded value, nor the token
            sent = " ".join(v for vs in got.values() for v in vs)
            for word in ("ঋণ", "সঞ্চয়", "#2", "a=b"):
                assert word not in sent and word not in url, (ask, url)
            assert "question" not in url, (ask, url)


def test_a_link_that_is_not_a_google_form_counts_as_unset():
    for bad in (FORM.replace("https://", "http://"),
                FORM.replace("docs.google.com", "docs.google.com.example.org"),
                FORM.replace("/forms/", "/document/"),
                "javascript:alert(1)//https://docs.google.com/forms/"):
        keys, links, _md = _page(local=False, form=bad)
        assert not links and not {"fb_yes", "fb_report"} & keys, bad


def test_is_local():
    import ui_parts
    for url in ("http://localhost:8501/", "http://127.0.0.1:8502",
                "http://[::1]:8501/"):
        assert ui_parts.is_local(url), url
    for url in ("https://bracfaq.streamlit.app/", "http://localhost.evil.org/",
                "http://192.168.0.4:8501/", "", None, "http://[::1"):
        assert not ui_parts.is_local(url), url


def canary():
    """Convention 3: with every host taken for localhost, and the question
    filled into its placeholder, the Cloud test and the question test must
    fail."""
    os.environ["FB_TEST_CANARY"] = "1"
    fired = []
    try:
        for test in (test_no_buttons_on_cloud_without_a_form,
                     test_a_question_placeholder_is_ignored):
            try:
                test()
                fired.append(False)
            except AssertionError:
                fired.append(True)
    finally:
        del os.environ["FB_TEST_CANARY"]
    return all(fired)


def test_canary_fires():
    assert canary(), "a test passes with what it guards against broken"


def main():
    setup_module(None)
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    bad = 0
    for t in tests:
        try:
            t()
            print(f"  ok    {t.__name__}")
        except AssertionError as e:
            bad += 1
            print(f"  FAIL  {t.__name__}: {e}")
    print(f"{len(tests) - bad}/{len(tests)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
