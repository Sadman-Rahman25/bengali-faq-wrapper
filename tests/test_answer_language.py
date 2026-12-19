"""The answer's language, and the language of every line added to it
(2026-11-26).

  - Banglish -- Bengali in Latin letters -- is answered in the interface's
    language: a matched FAQ answer in its Bangla version in the Bangla
    interface, its English in the English one; the model is told which.
    Bengali script still gets Bengali, and English still gets English.
  - The programme label ("This information is for the Progoti programme.")
    and a product's status line and status note are in the ANSWER's
    language, not the question's script: a Banglish question answered in
    Bengali gets them in Bengali.

The questions come from data/faq/match_tests.csv and the product names
from the registry, never typed here (Convention 2).

CONVENTION 3. The canary puts back the old reading -- the question's
script decides the label -- and the label test must fail.

Runs standalone (python tests/test_answer_language.py) or under pytest.
"""
import csv
import io
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def setup_module(_module):
    os.chdir(ROOT)


def _tests():
    import faqmatch
    return list(csv.DictReader(io.open(faqmatch.TESTS, encoding="utf-8")))


def _one(kind):
    return next(r for r in _tests() if r["kind"] == kind)


def test_banglish_is_told_from_english_and_bengali():
    import faqmatch
    wrong = [(r["kind"], r["query"]) for r in _tests()
             if faqmatch.is_banglish(r["query"]) != (r["kind"] == "banglish")]
    assert not wrong, wrong


def test_the_answer_language():
    import faqmatch
    bengali, english, banglish = (_one("real")["query"],
                                  _one("english")["query"],
                                  _one("banglish")["query"])
    for ui in ("bn", "en"):
        assert faqmatch.answer_lang(bengali, ui) == "bn"
        assert faqmatch.answer_lang(english, ui) == "en"
        assert faqmatch.answer_lang(banglish, ui) == ui


def test_a_matched_answer_is_shown_in_the_interface_language():
    """The F-02 case from the live app: a Banglish question that matched the
    ENGLISH question is shown in Bangla in the Bangla interface."""
    import app
    import faq
    import faqmatch
    r = next(x for x in _tests() if x["kind"] == "banglish"
             and faq.approved(next(f for f in faq.load()
                                   if f["id"] == x["expect"]), "en"))

    class Ix:
        cfg = {"model": faqmatch.MODEL}
        model = None

    real = faqmatch.match, app.current_lang
    faqmatch.match = lambda *a, **k: ({"id": r["expect"], "score": 0.95,
                                       "lang": "en"}, {})
    try:
        for ui in ("bn", "en"):
            app.current_lang = lambda ui=ui: ui
            hit, _why = app.faq_match(r["query"], "VEC", Ix())
            assert hit["view"]["lang_used"] == ui, (ui, hit["view"])
    finally:
        faqmatch.match, app.current_lang = real


def _chunks():
    """One retrieved chunk whose heading names the Progoti programme."""
    import productmatch as pm
    progoti = pm.PROGRAMME_NAMES["progoti"][0]
    return [{"chunk_id": "x", "manual_id": "progoti", "clause": "2.1.2",
             "fused_score": 0.9, "display_text": "…",
             "heading_path": ["২.১ ঋণ সেবা",
                              f"২.১.২ ইন্ডিভিজুয়াল সেবা ({progoti} কর্মসূচি)"]}]


def test_the_model_is_told_for_banglish():
    import generate
    banglish, english = _one("banglish")["query"], _one("english")["query"]
    seen = []
    real = generate.complete_guarded
    generate.complete_guarded = lambda s, u: (
        seen.append(u) or "x\nCITATIONS: none",
        {"model": "stub", "finish_reason": "stop"})
    try:
        # 2026-11-29: said for every question whose language the app knows
        # (an English question was answered in Bengali, sweep L-03); the
        # Latin-letters sentence only for Banglish; nothing when unknown
        for q, lang, want, latin in (
                (banglish, "en", "Answer in English.", True),
                (banglish, "bn", "Answer in Bengali script.", True),
                (english, "en", "Answer in English.", False),
                (english, None, None, False)):
            generate.answer_one({"question_id": "T", "question_bn": q,
                                 "chunks": _chunks(), "answer_lang": lang},
                                0.0, registry_rules=False)
            block = "--- ANSWER LANGUAGE" in seen[-1]
            assert block == bool(want) and (not want or want in seen[-1]), \
                (q, lang)
            assert ("Latin letters" in seen[-1]) == latin, (q, lang)
    finally:
        generate.complete_guarded = real


def test_a_terse_banglish_question_follows_the_interface():
    """"Progoti genarel loan?" has no Banglish asking word and was read as
    English: the Bangla interface answered it in English (answer sweep
    X-01, 2026-11-29). A product's Banglish name with no English word of
    its own makes it Banglish; an English sentence naming it stays English.
    The name is read from productmatch, not typed (Convention 2)."""
    import csv
    import faqmatch
    import productmatch as pm
    prog = [a.strip() for a in pm.PROGRAMME_NAMES["progoti"][1].split(";")
            if a.strip().isascii()][0]
    terse = f"{prog} genarel loan?"
    assert faqmatch.is_banglish(terse)
    assert (faqmatch.answer_lang(terse, "bn"),
            faqmatch.answer_lang(terse, "en")) == ("bn", "en")
    english = f"What is the {prog} loan?"
    assert not faqmatch.is_banglish(english)
    assert faqmatch.answer_lang(english, "bn") == "en"
    assert not faqmatch.is_banglish("Regular savings minimum?")
    # no English test question turns Banglish, no Banglish one stops being
    with open(ROOT / "data/faq/match_tests.csv", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert not [r["query"] for r in rows if r["kind"] == "english"
                and faqmatch.is_banglish(r["query"])]
    assert not [r["query"] for r in rows if r["kind"] == "banglish"
                and not faqmatch.is_banglish(r["query"])]


def _plain_product():
    """An active product with no status note: its status line shows."""
    import registry
    reg = registry.load()
    return reg, next(p for p in reg.products if p["status"] == "active"
                     and not (p.get("status_note_bn") or "").strip())


def test_the_programme_label_follows_the_answer():
    import generate
    _reg, p = _plain_product()
    banglish = _one("banglish")["query"]
    bengali_q = _one("real")["query"]
    cites = ["progoti §2.1.2"]
    bn = generate.programme_label(p["status_line_bn"], cites, _chunks(),
                                  banglish)
    en = generate.programme_label(p["status_line_en"], cites, _chunks(),
                                  bengali_q)
    assert bn.splitlines()[-1].startswith("এই তথ্য"), bn
    assert en.splitlines()[-1].startswith("This information is for"), en
    # no answer text: the officer's language, then the question's script
    assert generate.programme_label("", cites, _chunks(), banglish,
                                    "bn").strip().startswith("এই তথ্য")


def test_a_status_line_follows_the_answer():
    import registry
    reg, p = _plain_product()
    assert all(x["status_line_en"] for x in reg.products
               if x["status_line_bn"]), "a status line without its English"
    en_q = "What is the %s?" % p["name_en"]
    t, _c, _m = registry.apply_rules(en_q, "It is for members.", reg=reg)
    assert t.startswith(p["status_line_en"]), t
    assert p["status_line_bn"] not in t
    t, _c, _m = registry.apply_rules(p["name_bn"] + "?", p["status_line_bn"],
                                     reg=reg)
    assert t.startswith(p["status_line_bn"]) and p["status_line_en"] not in t
    # a Banglish question the floor refused: the interface decides
    q = "%s ki?" % p["name_banglish"].lower()
    for lang, col in (("bn", "status_line_bn"), ("en", "status_line_en")):
        t, _c, _m = registry.apply_rules(q, "", reg=reg, abstained=True,
                                         lang=lang)
        assert t.startswith(p[col]), (lang, t)


def test_an_english_status_line_only_once_reviewed():
    """Every English status line carries its review (Pilot review,
    2026-11-27); one without it shows the Bengali, as an unreviewed FAQ
    translation never shows."""
    import registry
    reg, p = _plain_product()
    assert all(x["status_line_en_reviewed_by"] for x in reg.products)
    assert registry.status_line(p, "en") == p["status_line_en"]
    assert registry.status_line(p, "bn") == p["status_line_bn"]
    unreviewed = dict(p, status_line_en_reviewed_by="")
    assert registry.status_line(unreviewed, "en") == p["status_line_bn"]


def test_a_status_note_follows_the_interface_without_an_answer():
    import registry
    reg = registry.load()
    p = next(x for x in reg.products if (x.get("status_note_bn") or "").strip())
    q = "%s ki?" % p["name_banglish"].lower()
    for lang in ("bn", "en"):
        t, _c, _m = registry.apply_rules(q, "", reg=reg, abstained=True,
                                         lang=lang)
        assert t == p["status_note_" + lang], (lang, t)


def canary():
    import re
    import registry
    real = registry.reply_lang
    registry.reply_lang = lambda q, a="", l=None: (
        "bn" if re.search("[ঀ-৿]", q or "") else "en")
    try:
        test_the_programme_label_follows_the_answer()
        caught = False
    except AssertionError:
        caught = True
    finally:
        registry.reply_lang = real
    print("  canary answer_language  the question's script decides the "
          "label: %s  [%s]" % (caught, "DETECTED" if caught else "MISSED"))
    return caught


def test_canary_fires():
    assert canary()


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
