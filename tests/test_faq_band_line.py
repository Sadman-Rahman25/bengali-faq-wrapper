"""The FAQ band's line follows the pill that is on (2026-12-09 for the
programmes, 2026-12-10 for the topics): it names the programme or topic
and counts exactly the answers the list then shows."""
import re

import pytest

import app
import faq
import ui_parts

ROWS = faq.shown(faq.load())


def _line(html):
    return re.sub(r"<[^>]+>", " ", html)


@pytest.mark.parametrize("lang", ["en", "bn"])
def test_every_pill_names_itself_and_its_count(lang):
    for key in ui_parts.faq_filters(ROWS):
        n = sum(ui_parts.faq_keep(r, key) for r in ROWS)
        text = _line(ui_parts.faq_band_html(n, lang, key))
        if key == "all":
            assert app.n(len(ROWS), lang) in text
            continue
        word = ui_parts.faq_filter_label(key, lang)
        if lang == "en" and key not in ui_parts.PROGRAMMES:
            word = word.lower()
        assert word in text, (key, lang, text)
        if n != 1 or lang == "bn":
            assert app.n(n, lang) in text, (key, lang, text)
        else:
            assert "one question" in text, text


def test_no_topic_pill_says_1_questions():
    # Forms has one answer today; All and the programmes never come near 1
    topics = [k for k in ui_parts.faq_filters(ROWS)
              if k != "all" and k not in ui_parts.PROGRAMMES]
    for key in topics:
        text = _line(ui_parts.faq_band_html(1, "en", key))
        assert "1 questions" not in text, (key, text)


@pytest.mark.parametrize("lang", ["en", "bn"])
def test_the_list_heading_is_the_pill_that_is_on(lang):
    # It used to be the first topic in the list: Forms showed "Procedures",
    # and All, Dabi and Progoti showed "Loans" (reported 2026-12-10).
    for key in ui_parts.faq_filters(ROWS):
        head = ui_parts.faq_list_heading(key, lang)
        if key == "all":
            assert head == ui_parts.t("faq_list_all", lang)
        else:
            assert head == ui_parts.faq_filter_label(key, lang), (key, head)
