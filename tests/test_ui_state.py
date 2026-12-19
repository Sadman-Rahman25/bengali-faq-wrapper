"""Choices survive a language switch; the FAQ search ignores how a letter
was typed.

Runs standalone (python tests/test_ui_state.py) or under pytest. No
provider call: the page is rendered with nothing asked.

  - STREAMLIT STORES A CHOICE BY ITS LABEL (1.64), so a language switch
    used to leave the ask-mode radio with no selection and put "Ask your
    own" back to the samples. That radio went with Direction B
    (2026-11-24); the choices with translated labels now are the FAQ's
    filter pills and the display switch. Each is chosen, the language
    switched to Bangla and back, and the same option must still be chosen
    -- and shown, in the new language
  - the FAQ search matches whether য় was typed as one character (U+09DF)
    or as য + ় (U+09AF U+09BC), either way round; ignores zero-width
    characters; and treats ২০ and 20 as the same
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Written as escapes: the two forms look identical on screen.
YA_PRE = "য়"            # য়, one character
YA_DEC = "য়"      # য + ়
ZWNJ = "‌"


def setup_module(_module):
    # Done here and in main(), not at import (Convention 1).
    os.chdir(ROOT)


SCRIPT = """
import os, sys
sys.path.insert(0, {root!r})
os.chdir({root!r})
import app
import streamlit as st
# The app module is shared between runs: keep the real function, and put
# it back on every run that is not the canary's.
real = getattr(app, "_real_keep_choice", app.keep_choice)
app._real_keep_choice = real
def disarmed(key, default, options):
    # THE CHOICE IS LOST: the widget is handed its default on every run.
    # (The original defect -- a radio stored by its translated label --
    # went with the radio; pills and segmented controls are stored by
    # option in 1.64. What this test still guards is that a choice is
    # kept, so the canary is a keep_choice that does not keep it.)
    st.session_state[key] = default
    st.session_state[key + "_w"] = default
    return key + "_w"
app.keep_choice = disarmed if os.environ.get("UI_TEST_CANARY") else real
import quiz_app
quiz_app.render_quiz = lambda lang: None
app.main()
"""


def _app(d):
    from streamlit.testing.v1 import AppTest
    (d / "s.py").write_text(SCRIPT.format(root=str(ROOT)), encoding="utf-8")
    at = AppTest.from_file(str(d / "s.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    return at


def _switch(at, lang):
    at.button_group(key="lang_w").set_value(lang).run()
    assert not at.exception, at.exception


def _choices_survive():
    import app
    import ui_parts
    d = Path(tempfile.mkdtemp())
    try:
        # THE FAQ FILTER PILLS (Direction B), whose labels are translated:
        # the ask-mode radio this test was written for is gone, and the
        # pills are kept the same way it was.
        for pick in ("progoti", "savings"):
            at = _app(d)
            at.button_group(key="faq_filter_w").set_value(pick).run()
            for lang in ("bn", "en", "bn"):
                _switch(at, lang)
                pills = at.button_group(key="faq_filter_w")
                assert pills.value == pick, (pick, lang, pills.value)
                assert at.session_state["faq_filter"] == pick
                # and the page shows it in this language's words, with
                # its count after two spaces ("Dabi  26")
                shown = [o.content for o in pills.proto.options]
                word = ui_parts.faq_filter_label(pick, lang) + "  "
                assert any(o.startswith(word) for o in shown), \
                    (pick, lang, shown)
        # THE THEME BUTTON: the choice is stored as its key, and after each
        # language switch the button offers the other theme, in that
        # language.
        import app
        at = _app(d)
        for theme, other in (("dark", "light"), ("light", "dark")):
            at.button(key=f"theme_to_{theme}").click().run()
            for lang in ("bn", "en"):
                _switch(at, lang)
                assert at.session_state["theme"] == theme, (theme, lang)
                button = at.button(key=f"theme_to_{other}")
                assert button.label == app.t(f"theme_to_{other}", lang), \
                    (theme, lang, button.label)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_choices_survive_a_language_switch():
    os.environ.pop("UI_TEST_CANARY", None)
    _choices_survive()


def _row(text):
    return ({"question_bn": text, "answer_bn": ""},
            {"question": text, "answer": ""})


def test_search_ignores_how_ya_was_typed():
    import app
    word_pre = "সম" + YA_PRE           # সময়, য় as one character
    word_dec = "সম" + YA_DEC           # সময়, য + ়
    assert word_pre != word_dec                  # different code points
    assert app.faq_matches(*_row(word_pre), word_dec)    # decomposed query
    assert app.faq_matches(*_row(word_dec), word_pre)    # and the reverse
    assert not app.faq_matches(*_row(word_pre), "অন্য")


def test_search_ignores_zero_width_and_digit_script():
    import app
    word = "সম" + YA_DEC
    assert app.faq_matches(*_row(word), word[:2] + ZWNJ + word[2:])
    assert app.faq_matches(*_row("২০ হাজার"),
                           "20")                 # ২০ হাজার, found by 20
    assert app.faq_matches(*_row("20,000"), "২০০০০")


def test_a_real_answer_is_found_either_way():
    """The FAQ is stored with য + ় throughout; a one-character য় finds it."""
    import app
    import faq
    rows = faq.shown(faq.load())
    stored = next(r for r in rows if YA_DEC in r["question_bn"])
    word = next(w for w in stored["question_bn"].split() if YA_DEC in w)
    typed = word.replace(YA_DEC, YA_PRE)
    v = faq.view(stored, "bn")
    assert app.faq_matches(stored, v, typed), word


def canary():
    """Convention 3: with keep_choice losing the choice the language test
    must fail, and with search_form reduced to lower() the য় test must
    fail."""
    import app
    os.environ["UI_TEST_CANARY"] = "1"
    try:
        _choices_survive()
        choices = False
    except AssertionError:
        choices = True
    finally:
        os.environ.pop("UI_TEST_CANARY", None)
    real = app.search_form
    app.search_form = lambda s: (s or "").lower()
    try:
        test_search_ignores_how_ya_was_typed()
        search = False
    except AssertionError:
        search = True
    finally:
        app.search_form = real
    return choices and search


def test_canary_fires():
    assert canary(), "a test passes with its fix disarmed"


def main():
    setup_module(None)
    sys.stdout.reconfigure(encoding="utf-8")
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
