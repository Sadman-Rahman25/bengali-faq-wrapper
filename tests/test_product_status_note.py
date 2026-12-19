"""A suspended product with a status note: the note on its FAQ answer and
on every Ask answer, an amber pill beside its FAQ question and on a Home
card, and no model text that says it can be given now (2026-11-26).

The product is the one whose FAQ answer is F-02. Its names and its note are
read from data/registry/products.csv and ui_strings, never typed here
(Convention 2).

WHAT IS CHECKED:
  - F-02's answer starts with the note, in Bangla and in English, and says
    the status nowhere else; the FAQ tab shows the note in its amber box,
    in both interface languages;
  - the pill is on F-02's FAQ row only, in both languages, and on a Home
    card only when that card is F-02's;
  - an Ask answer leads with the note once (the box), whether it is the
    reviewed answer or a generated one;
  - a model answer saying the product can be given now is dropped, one that
    does not is kept; the prompt carries the registry's status;
  - an Ask answer says the status once: no status line, no model sentence
    restating it or saying the manual has nothing, no status panel row;
  - a Banglish "is it available now?" about the product reaches F-02.

CONVENTION 3. The canary turns the availability check off, then the
said-once filter: the contradicting answer, then the restated status, must
survive, so the test cannot pass on a guard that never runs.

Runs standalone (python tests/test_product_status_note.py) or under pytest.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FAQ_ID = "F-02"

SCRIPT = """
import os, sys
sys.path.insert(0, {root!r}); os.chdir({root!r})
import app, quiz_app, ui_parts
import streamlit as st
quiz_app.render_quiz = lambda lang: None
ui_parts.CHECKED_IDS = {ids!r}
st.session_state.setdefault("lang", {lang!r})
st.session_state.setdefault("faq_open", {fid!r})
app.main()
"""


def setup_module(_module):
    os.chdir(ROOT)


def _row():
    import faq
    return next(r for r in faq.load() if r["id"] == FAQ_ID)


def _product():
    import registry
    named = [p for p in registry.load().products_named(_row()["question_bn"])
             if (p.get("status_note_bn") or "").strip()]
    assert len(named) == 1, named
    return named[0]


def _pill(lang):
    import ui_strings
    return ui_strings.STRINGS[f"status_pill_{_product()['product_id']}"][lang]


def _render(lang, ids=("F-08", "F-32", "F-48")):
    from streamlit.testing.v1 import AppTest
    d = Path(tempfile.mkdtemp())
    try:
        (d / "s.py").write_text(SCRIPT.format(root=str(ROOT), ids=tuple(ids),
                                              lang=lang, fid=FAQ_ID),
                                encoding="utf-8")
        at = AppTest.from_file(str(d / "s.py"), default_timeout=180)
        at.run()
        assert not at.exception, at.exception
        return at
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_the_answer_starts_with_the_note_in_both_languages():
    import faq
    import registry
    import ui_parts
    r, p = _row(), _product()
    assert p["status"] == "suspended"
    assert faq.approved(r, "bn") and faq.approved(r, "en")
    for col, ans in (("status_note_bn", "answer_bn"),
                     ("status_note_en", "answer_en")):
        assert r[ans].startswith(p[col]), ans
        # the note says the status; nothing after it says it again
        body = ui_parts.without_note(r[ans], p[col])
        assert p[col] not in body and registry.said_once(body) == body, ans
    assert p["status_line_bn"] not in r["answer_bn"]
    for lang, col in (("bn", "status_note_bn"), ("en", "status_note_en")):
        md = " ".join(m.value for m in _render(lang).markdown)
        box = ui_parts.status_box_html(p[col])
        assert md.count(box) == 1, lang
        assert md.count(ui_parts.esc(p[col])) == 1, lang


def test_the_pill_is_on_this_answer_only():
    import ui_parts
    for lang in ("en", "bn"):
        pill = _pill(lang)
        at = _render(lang, ids=(FAQ_ID, "F-08", "F-32"))
        rows = [e.label for e in at.expander if e.label.startswith("**F-")]
        assert len(rows) == 48, len(rows)
        with_pill = [lab.split("**")[1] for lab in rows if pill in lab]
        assert with_pill == [FAQ_ID], (lang, with_pill)
        cards = [m.value for m in at.markdown if 'class="bfa-chk"' in m.value]
        tagged = [c for c in cards if 'class="bfa-status-tag"' in c]
        assert len(cards) == 3 and len(tagged) == 1, (lang, len(cards), len(tagged))
        assert f'<span class="bfa-fid">{FAQ_ID}</span>' in tagged[0]
        assert ui_parts.esc(pill) in tagged[0]
        # never the full note in a pill
        p = _product()
        assert p["status_note_en"] not in " ".join(rows + tagged)


def test_every_suspended_product_has_its_pill():
    """The other suspended products get the short pill, "Suspended" /
    "স্থগিত", beside their FAQ question, in the same badge (2026-11-27);
    this product keeps its own. Which rows: every FAQ question naming a
    product the registry lists as suspended."""
    import faq
    import registry
    import ui_parts
    import ui_strings
    reg, rows = registry.load(), faq.shown(faq.load())
    want = {r["id"] for r in rows
            if any(p["status"] == "suspended"
                   for p in reg.products_named(r["question_bn"]))}
    assert FAQ_ID in want and len(want) > 1, want
    for lang in ("en", "bn"):
        short = ui_strings.STRINGS["status_pill_suspended"][lang]
        got = {r["id"]: ui_parts.status_pill(r, lang) for r in rows}
        assert {k for k, v in got.items() if v} == want, lang
        assert got[FAQ_ID] == _pill(lang)
        for r in rows:
            if r["id"] in want - {FAQ_ID}:
                assert got[r["id"]] == short, (lang, r["id"])
                label = ui_parts.faq_item_label(faq.view(r, lang), r, lang)
                assert f":orange-badge[{ui_parts.md_label(short)}]" in label


def test_an_ask_answer_leads_with_the_note_once():
    import faq
    import registry
    import ui_parts
    r, p = _row(), _product()
    for lang in ("bn", "en"):
        v = faq.view(r, lang)
        note = ui_parts.status_note(r["question_bn"], v["answer"], r,
                                    v["lang_used"])
        assert note == p["status_note_%s" % v["lang_used"]]
        body = ui_parts.without_note(v["answer"], note)
        assert note not in body and body
    for q, col in ((p["name_bn"] + "?", "status_note_bn"),
                   ("Is the %s available?" % p["name_en"], "status_note_en")):
        text, _c, _m = registry.apply_rules(q, "", reg=registry.load())
        note = ui_parts.status_note(q, text)
        assert note == p[col], q
        assert note not in ui_parts.without_note(text, note)
        assert '<div class="bfa-status-box" role="note">' in \
            ui_parts.status_box_html(note)
    # no note: the answer is left exactly as it is
    plain = "The manual does not state this."
    assert ui_parts.status_note(plain, plain) == ""
    assert ui_parts.without_note(plain, "") == plain


def _contradicting(p):
    """A model answer that says the product can be given now, per language."""
    return (("%s?" % p["name_bn"], "এটি এখন দেওয়া যাবে।"),
            ("Is the %s available?" % p["name_en"], "Yes, it can be given now."))


def test_a_contradicting_model_answer_is_dropped():
    import registry
    reg, p = registry.load(), _product()
    for q, said in _contradicting(p):
        text, _c, meta = registry.apply_rules(q, said, reg=reg)
        assert said not in text, text
        assert p["status_note_bn"] in text or p["status_note_en"] in text
        assert meta["status_contradicted"] == [p["product_id"]]
    kept = "The term is 4/6/9 months."
    text, _c, meta = registry.apply_rules("Is the %s available?" % p["name_en"],
                                          kept, reg=reg)
    assert kept in text and "status_contradicted" not in meta


def _restating(p):
    """A model answer that says the status again, says the manual has
    nothing, and gives one fact -- per language. The Bengali is the
    registry's status line, the refusal generate's own, the fact F-02's."""
    import generate
    fact_bn = _row()["answer_bn"].split("\n")[2].lstrip("- ") + "।"
    return ((p["name_bn"] + "?", "bn",
             " ".join((p["status_line_bn"], generate.ABSTAIN_TEXT, fact_bn)),
             fact_bn),
            ("Is the %s available?" % p["name_en"], "en",
             "It is currently suspended. The manual does not state when it "
             "returns. The term is 4/6/9 months.", "The term is 4/6/9 months."))


def test_an_ask_answer_says_the_status_once():
    import app
    import registry
    reg, p = registry.load(), _product()
    for q, lang, said, fact in _restating(p):
        text, _c, meta = registry.apply_rules(q, said, reg=reg)
        assert text == p["status_note_" + lang] + " " + fact, text
        assert "1:status_said_once" in meta["rules_fired"]
        assert p["status_line_bn"] not in text
    # abstained: the floor's refusal goes too, the note stands alone
    text, _c, _m = registry.apply_rules(p["name_bn"] + "?",
                                        _restating(p)[0][2], reg=reg,
                                        abstained=True)
    assert text == p["status_note_bn"], text
    # no status panel row: the box says it
    assert app.product_rows(p["name_bn"] + "?")[0] == []


def test_a_thinned_answer_is_still_the_models():
    """The page's label: the model's answer while any of its text is left,
    the product list's when none is."""
    import registry
    import ui_parts
    reg, p = registry.load(), _product()
    q, _l, said, _f = _restating(p)[0]
    text, _c, meta = registry.apply_rules(q, said, reg=reg)
    assert ui_parts.answer_status({"answer": {"answer": text},
                                   "meta": meta}) == "manual"
    q, said = _contradicting(p)[0]          # nothing of it is left
    text, _c, meta = registry.apply_rules(q, said, reg=reg)
    assert ui_parts.answer_status({"answer": {"answer": text},
                                   "meta": meta}) == "products"


def test_banglish_availability_reaches_the_answer():
    import faqmatch
    p = _product()
    real = faqmatch.best
    faqmatch.best = lambda qv, model, rows=None: (
        FAQ_ID, faqmatch.THRESHOLD + 0.01, "bn")
    try:
        for name in (p["name_en"], p["name_banglish"]):
            for ask in ("%s ki ekhon deya jabe?", "%s ache?"):
                q = ask % name.lower()
                hit, why = faqmatch.match(q, None, None)
                assert hit and hit["id"] == FAQ_ID, (q, why)
    finally:
        faqmatch.best = real


def test_the_prompt_carries_the_status():
    import generate
    import registry
    reg, p = registry.load(), _product()
    block = generate.status_block(p["name_bn"] + "?", reg)
    assert p["status_note_bn"] in block and p["status_note_en"] in block
    assert block in generate.build_user_prompt(p["name_bn"] + "?", [], False,
                                               block)
    other = next(x for x in reg.products if x["status"] == "suspended"
                 and not (x.get("status_note_bn") or "").strip())
    assert generate.status_block(other["name_bn"] + "?", reg) == ""


def canary():
    import registry
    p = _product()
    real = registry.claims_available, registry.said_once
    registry.claims_available = lambda text: False
    registry.said_once = lambda text: text
    try:
        q, said = _contradicting(p)[0]
        text, _c, _m = registry.apply_rules(q, said, reg=registry.load())
        survived = said in text
        q, _l, said, _f = _restating(p)[0]
        text, _c, _m = registry.apply_rules(q, said, reg=registry.load())
        restated = p["status_line_bn"] in text
    finally:
        registry.claims_available, registry.said_once = real
    print("  canary product_status_note  guards off, a contradicting answer "
          "survives: %s, the status said twice: %s  [%s]"
          % (survived, restated,
             "DETECTED" if survived and restated else "MISSED"))
    return survived and restated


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
