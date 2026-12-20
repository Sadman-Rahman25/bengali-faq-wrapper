"""THE LOGO GOES HOME (2026-12-13): the button laid over the BRAC logo and
the app's name opens the Ask page from FAQ or Test yourself, in either
language, and keeps the language and theme (it is not a page reload).
From an answer it goes back to the start: the hero, no question (2026-12-20)."""
import shutil
import tempfile
from pathlib import Path

import app
from tests.test_ui_state import _app, _switch


def test_the_logo_opens_the_ask_page_and_keeps_the_choices():
    d = Path(tempfile.mkdtemp())
    try:
        at = _app(d)
        at.button(key="theme_to_dark").click().run()
        for lang in ("bn", "en"):
            _switch(at, lang)
            for away in ("tab_faq", "tab_quiz"):
                at.session_state["tabs"] = app.t(away, lang)
                at.run()
                home = at.button(key="go_home")
                assert home.label == f'{app.t("logo_alt", lang)} {app.t("title", lang)}'
                home.click().run()
                assert not at.exception, at.exception
                assert at.session_state["tabs"] == app.t("tab_ask", lang), (lang, away)
                assert at.session_state["lang"] == lang
                assert at.session_state["theme"] == "dark"
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _hero_shown(at):
    return any('class="bfa-hero' in m.value for m in at.markdown)


def test_the_logo_from_an_answer_shows_the_hero_again():
    d = Path(tempfile.mkdtemp())
    try:
        at = _app(d)
        assert _hero_shown(at)
        for lang in ("en", "bn"):
            _switch(at, lang)
            # An answer on screen, stored so no model is called.
            at.session_state["asked"] = "What is goti loan"
            at.session_state["_answers"] = {
                "What is goti loan": (at.session_state["_submits"]
                                      if "_submits" in at.session_state
                                      else 0, {"answer": "x"})}
            at.run()
            assert not _hero_shown(at), lang
            at.button(key="go_home").click().run()
            assert not at.exception, at.exception
            assert _hero_shown(at), lang
            assert at.session_state["asked"] == ""
            assert at.session_state["tabs"] == app.t("tab_ask", lang)
            assert at.session_state["lang"] == lang
    finally:
        shutil.rmtree(d, ignore_errors=True)
