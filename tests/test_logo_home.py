"""THE LOGO GOES HOME (2026-12-13): the button laid over the BRAC logo and
the app's name opens the Ask page from FAQ or Test yourself, in either
language, and keeps the language and theme (it is not a page reload)."""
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
