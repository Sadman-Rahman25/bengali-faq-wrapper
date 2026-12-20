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
    return {r["id"] for r, _v in app.faq_search(views, query, rows)}


def _section(key):
    import ui_parts
    return {r["id"] for r in faq.shown(faq.load())
            if ui_parts.faq_keep(r, key)}


def test_part_of_a_section_name_shows_that_section_in_any_case():
    """The owner typed "Fo" and got 43 of 48: every answer with "for"."""
    for lang in ("en", "bn"):
        for q in ("Fo", "fo", "FORMS", "forms"):
            assert _search(q, lang) == _section("forms"), (q, lang)
        assert _search("sav", lang) == _section("savings")
        assert _search("Dabi", lang) == _section("dabi")
        assert _search("PROG", lang) == _section("progoti")


def test_a_name_finds_the_questions_that_hold_it():
    for lang in ("en", "bn"):
        assert _search("sadhin", lang) == _search("SADHIN", lang) != set()
        assert _search("F-48", lang) == {"F-48"}


def test_the_answers_are_searched_only_when_no_question_holds_it():
    for lang in ("en", "bn"):
        assert _search("jamindar", lang)          # only in the answers
        assert not _search("zzzqqq", lang)
