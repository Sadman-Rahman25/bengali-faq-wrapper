"""The FAQ search box (app.faq_matches), 2026-12-20.

The owner: a search that is not the full Bengali name shows almost nothing.
The search compared each word literally, so on the Bangla page "dabi" found
nothing, "sadhin", "kisti" and "jamindar" found nothing on either page, and
a half-typed name found only answers that happened to hold those letters.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app  # noqa: E402
import faq  # noqa: E402
import productmatch as pm  # noqa: E402

DABI = pm.PROGRAMME_NAMES["dabi"][0]
PROGOTI = pm.PROGRAMME_NAMES["progoti"][0]


def _hits(query, lang):
    rows = faq.shown(faq.load())
    manuals = app.manifest()[1]
    return {r["id"] for r in rows
            if app.faq_matches(r, faq.view(r, lang, manuals), query)}


def test_a_latin_programme_name_finds_what_its_bengali_name_finds():
    for lang in ("bn", "en"):
        assert _hits("dabi", lang) == _hits(DABI, lang) != set(), lang
        assert _hits("progoti", lang) == _hits(PROGOTI, lang) != set(), lang


def test_a_half_typed_name_finds_the_whole_name():
    for lang in ("bn", "en"):
        assert _hits(DABI, lang) <= _hits("dab", lang), lang
        assert _hits(PROGOTI, lang) <= _hits("prog", lang), lang


def test_banglish_words_find_answers_on_both_pages():
    for q in ("kisti", "sonchoy", "jamindar", "sadhin", "wash loan"):
        for lang in ("bn", "en"):
            assert _hits(q, lang), (q, lang)


def test_the_programme_is_not_found_inside_an_insurance_claim():
    """দাবি is also the "claim" in বিমাদাবি (productmatch, BUG-37)."""
    claim = "\u09ac\u09bf\u09ae\u09be" + DABI + " \u09a8\u09bf\u09b7\u09cd\u09aa\u09a4\u09cd\u09a4\u09bf"   # বিমা + দাবি নিষ্পত্তি
    row = {"question_bn": claim, "answer_bn": claim}
    view = {"question": claim, "answer": claim}
    assert not app.faq_matches(row, view, "dabi")
    assert not app.faq_matches(row, view, DABI)


def test_every_word_still_has_to_match():
    assert _hits("dabi loan koto", "bn") <= _hits("dabi", "bn")
    assert not _hits("dabi zzzqqq", "en")


# ------------------------------------- like Ctrl+F over the list (2026-12-20)
def _search(query, lang):
    rows = faq.shown(faq.load())
    manuals = app.manifest()[1]
    views = [(r, faq.view(r, lang, manuals)) for r in rows]
    got, heading = app.faq_search(views, query, rows, lang)
    return {r["id"] for r, _v in got}, heading


def _section(key):
    import ui_parts
    return {r["id"] for r in faq.shown(faq.load())
            if ui_parts.faq_keep(r, key)}


def test_part_of_a_section_name_shows_that_section_in_any_case():
    """The owner typed "Fo" and got 43 of 48: every answer with "for"."""
    for lang in ("en", "bn"):
        for q in ("Fo", "fo", "FORMS", "forms"):
            assert _search(q, lang)[0] == _section("forms"), (q, lang)
        assert _search("sav", lang)[0] == _section("savings")
        assert _search("Dabi", lang)[0] == _section("dabi")
        assert _search("PROG", lang)[0] == _section("progoti")


def test_the_heading_names_the_section_or_the_search():
    assert _search("fo", "en")[1] == "Forms"
    assert _search("pro", "en")[1] == "Progoti · Procedures"
    assert _search("sadhin", "en")[1] == "Questions with “sadhin”"
    assert _search("fo", "bn")[1] == app.t("filter_forms", "bn")


def test_otherwise_the_question_titles_in_either_language():
    for lang in ("en", "bn"):
        ids, _h = _search("sadhin", lang)
        assert ids and ids == _search("SADHIN", lang)[0]
        assert _search("F-48", lang)[0] == {"F-48"}
        assert not _search("zzzqqq", lang)[0]


def test_the_page_shows_the_search_heading():
    """On the page itself: typing "fo" leaves only Forms, headed "Forms"."""
    import tempfile
    from streamlit.testing.v1 import AppTest
    d = Path(tempfile.mkdtemp())
    (d / "s.py").write_text(
        "import os, sys\n"
        f"sys.path.insert(0, {str(ROOT)!r})\n"
        f"os.chdir({str(ROOT)!r})\n"
        "import app, quiz_app, streamlit as st\n"
        "quiz_app.render_quiz = lambda lang: None\n"
        "st.session_state.setdefault('lang', 'en')\n"
        "app.main()\n", encoding="utf-8")
    at = AppTest.from_file(str(d / "s.py"), default_timeout=120).run()
    at.text_input(key="faq_q").set_value("fo").run()
    assert not at.exception, at.exception
    md = "\n".join(m.value for m in at.markdown)
    assert ">Forms</h2>" in md
    assert "1 of the 48 checked answers" in md
