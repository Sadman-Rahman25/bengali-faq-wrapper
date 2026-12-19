"""The official vectors, the FAQ photo and the welcome card.

Runs standalone (python tests/test_design.py) or under pytest. No provider
call: the page is rendered with nothing asked, and once with a question
already answered from a stub.

  - each official SVG reaches the page with its drawing byte for byte as
    in assets/ -- only the root tag gains a class and an accessible name
  - every photo the FAQ may show (app.FAQ_PHOTOS) is 3:2, the ratio the
    page shows it at, so nothing is cropped; and the FAQ TAB IS RENDERED
    with each one as FAQ_PHOTO, in both languages, through the real t():
    the alt text on the page is that photo's, and nothing raises

WHY THE OLD PHOTO TEST MISSED THE CRASH REPORTED ON 2026-11-02 (KeyError
'faq-textile_photo_alt' in faq_photo_html). It built the key the way the
app did -- f"{stem}_photo_alt" -- and looked it up in STRINGS itself, so it
re-ran the app's logic instead of the page: it could only ever agree with
the app. The one test that drew the page drew it once, with the default
photo, in English. Now the key is named in FAQ_PHOTOS, the page is drawn
for every photo in both languages, and the canary is that exact crash.
  - DIRECTION B (2026-11-24): the magenta band -- heading, illustration,
    stitch -- until a question is in the input; then the white top bar
    and the answer with its status pill. The logo stays.
  - the question, the answer and the manual's text are ESCAPED wherever
    they reach custom HTML (canary: ui_parts.esc switched off)
  - an answer's list becomes numbered steps, in the answer's numerals
  - the quiz deals one question at a time; an answered tile says "Your
    answer" / "Right answer" in words; the score counts; a new round
    draws again
  - the FAQ tab has its band and the "Not in the list?" panel

The screens themselves -- every state, both languages, both themes, two
widths -- are photographed and checked by design_screens.py, which needs a
browser; this file needs none.
"""
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def setup_module(_module):
    # Done here and in main(), not at import (Convention 1).
    os.chdir(ROOT)


def _drawing(markup):
    """Everything after the root <svg ...> tag: the drawing itself."""
    return markup.split(">", 1)[1]


def test_the_vectors_are_inlined_unchanged():
    import app
    for path, cls, label in ((app.LOGO_SVG, "bfa-mast-logo", "BRAC"),
                             (app.STITCH_SVG, "bfa-stitch", None),
                             (app.ILLUSTRATION_SVG, "bfa-illus", None)):
        on_disk = Path(path).read_text(encoding="utf-8")
        shown = app.svg_html(path, cls, label=label)
        assert _drawing(shown) == _drawing(on_disk), path
        root = shown.split(">", 1)[0]
        assert f'class="{cls}"' in root
        assert ('aria-label="BRAC"' in root) if label \
            else ('aria-hidden="true"' in root)
        assert root.count("aria-label=") <= 1


def test_every_faq_photo_is_whole_and_named():
    import app
    import ui_strings
    from PIL import Image
    assert app.FAQ_PHOTO in app.FAQ_PHOTOS
    for f, key in app.FAQ_PHOTOS.items():
        w, h = Image.open(f).size
        assert w * 2 == h * 3, (f, w, h)
        for lang in ui_strings.LANGS:
            assert len(ui_strings.STRINGS[key][lang]) > 40, (key, lang)


FAQ_SCRIPT = """
import os, sys
sys.path.insert(0, {root!r})
os.chdir({root!r})
import app
app.FAQ_PHOTO = os.environ["DESIGN_TEST_PHOTO"]
app.render_faq(os.environ["DESIGN_TEST_LANG"])
"""


def _faq_tab(photo, lang):
    """The FAQ tab, drawn by the app with `photo` as FAQ_PHOTO. -> its
    markdown, or raises AssertionError if the page raised."""
    from streamlit.testing.v1 import AppTest
    d = Path(tempfile.mkdtemp())
    try:
        (d / "s.py").write_text(FAQ_SCRIPT.format(root=str(ROOT)),
                                encoding="utf-8")
        os.environ.update(DESIGN_TEST_PHOTO=photo, DESIGN_TEST_LANG=lang)
        at = AppTest.from_file(str(d / "s.py"), default_timeout=120)
        at.run()
        assert not at.exception, (photo, lang, at.exception)
        return " ".join(m.value for m in at.markdown)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_the_faq_tab_draws_each_photo_in_both_languages():
    import base64
    import app
    import ui_strings
    real_photo = app.FAQ_PHOTO
    try:
        for photo, key in app.FAQ_PHOTOS.items():
            data = base64.b64encode(Path(photo).read_bytes()).decode("ascii")
            for lang in ui_strings.LANGS:
                md = _faq_tab(photo, lang)
                assert f'src="data:image/webp;base64,{data}"' in md, (
                    photo, lang, "not this photo")
                assert f'alt="{app.esc(app.t(key, lang))}"' in md, (
                    photo, lang, "not its alt text")
                assert app.esc(app.t("photo_credit", lang)) in md
    finally:
        app.FAQ_PHOTO = real_photo


SCRIPT = """
import os, sys
sys.path.insert(0, {root!r})
os.chdir({root!r})
import app, faq
import streamlit as st
row = next(r for r in faq.load() if r["id"] == "F-07")
app.ask = lambda q: {{"id": "D-test", "chunks": [], "meta": {{}},
                     "faq": {{"id": "F-07", "score": 0.95, "lang": "bn",
                              "row": row, "view": faq.view(row, "bn")}}}}
import quiz_app
quiz_app.render_quiz = lambda lang: None
if os.environ.get("DESIGN_TEST_Q"):
    st.session_state.setdefault("asked", os.environ["DESIGN_TEST_Q"])
app.main()
"""


def _page(question):
    from streamlit.testing.v1 import AppTest
    d = Path(tempfile.mkdtemp())
    try:
        (d / "s.py").write_text(SCRIPT.format(root=str(ROOT)), encoding="utf-8")
        os.environ["DESIGN_TEST_Q"] = question
        at = AppTest.from_file(str(d / "s.py"), default_timeout=120)
        at.run()
        assert not at.exception, at.exception
        return " ".join(m.value for m in at.markdown)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_the_hero_goes_after_the_first_question():
    """THE LOCKED DESIGN. Before a question: Home's hero on the magenta
    band, with the heading, the illustration and the needle stitch, and the
    question card. After it: the answer with its status pill -- and no
    illustration or stitch (the welcome goes, as it always did). The header
    is the band on every page now; the logo stays."""
    before = _page("")
    assert 'class="bfa-hero home' in before and 'class="bfa-illus"' in before
    assert 'class="bfa-sew home"' in before and 'class="bfa-logo"' in before
    assert "--top-bg: var(--band);" in before          # the band header
    after = _page("a question")
    assert 'class="bfa-illus"' not in after
    assert 'class="bfa-sew home"' not in after   # every tab draws: FAQ's is there
    assert 'class="bfa-logo"' in after
    assert "--top-bg: var(--band);" in after
    assert 'class="bfa-status-pill checked"' in after


ESC_SCRIPT = """
import os, sys
sys.path.insert(0, {root!r})
os.chdir({root!r})
import app, ui_parts
import streamlit as st
EVIL = os.environ["DESIGN_TEST_EVIL"]
rows, _m = app.manifest()
cid = next(c for c, r in rows.items()
           if r["manual_id"] == "progoti" and r.get("clause") == "1.1.2")
chunk = {{"chunk_id": cid, "manual_id": "progoti", "clause": "1.1.2",
          "fused_score": 0.8, "heading_path": [EVIL], "display_text": EVIL}}
app.ask = lambda q: {{
    "id": "D-test", "chunks": [chunk],
    "answer": {{"id": "D-test", "citations": ["progoti §1.1.2"],
                "answer": "1. " + EVIL + "\\n2. **bold** " + EVIL}},
    "meta": {{"model": "stub", "floor_fired": False,
              "filter_fired": False}}}}
real = getattr(ui_parts, "_real_texts", ui_parts.chunk_texts)
ui_parts._real_texts = real
ui_parts.chunk_texts = lambda: {{cid: ([EVIL], EVIL + " " * 500 + EVIL)}}
import quiz_app
quiz_app.render_quiz = lambda lang: None
st.session_state.setdefault("asked", EVIL)
app.main()
ui_parts.chunk_texts = real
"""
EVIL = '<img src=x onerror=alert(1)><script>alert(2)</script>'


def _escaped_page():
    from streamlit.testing.v1 import AppTest
    d = Path(tempfile.mkdtemp())
    try:
        (d / "s.py").write_text(ESC_SCRIPT.format(root=str(ROOT)),
                                encoding="utf-8")
        os.environ["DESIGN_TEST_EVIL"] = EVIL
        at = AppTest.from_file(str(d / "s.py"), default_timeout=120)
        at.run()
        assert not at.exception, at.exception
        return " ".join(m.value for m in at.markdown)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_user_answer_and_manual_text_are_escaped():
    """The question as typed, the model's answer, the clause heading and
    the manual excerpt all carry markup; none of it may reach the page as
    markup. The model's **bold** may: it is matched after escaping."""
    md = _escaped_page()
    assert "<img src=x" not in md and "<script>" not in md, \
        "raw markup reached the page"
    assert "&lt;img src=x onerror=alert(1)&gt;" in md
    assert "&lt;script&gt;alert(2)&lt;/script&gt;" in md
    assert "<strong>bold</strong>" in md
    assert 'class="bfa-steps"' in md                  # two numbered lines


def test_steps_take_the_answer_s_numerals():
    import ui_parts
    bn = ui_parts.answer_html("ভূমিকা\n১. প্রথম ধাপ\n২. দ্বিতীয় ধাপ")
    assert '<ol class="bfa-steps bn">' in bn and bn.count("<li>") == 2
    en = ui_parts.answer_html("Steps:\n1. First (ই-অনুমোদন)\n2. Second")
    assert '<ol class="bfa-steps">' in en
    one = ui_parts.answer_html("1. Only one numbered line")
    assert "<ol" not in one                           # one line is no list
    # A BULLETED list of facts is not a procedure: no numbered circles. A
    # "label: value" bullet is a row; the words are kept as written.
    facts = ui_parts.answer_html("ঋণ:\n- **ঋণসীমা:** ৫০,০০০ টাকা\n- মেয়াদ: ১২ মাস\n"
                                 "- সাপ্তাহিক কিস্তি")
    assert "<ol" not in facts and '<ul class="bfa-facts">' in facts
    assert ('<li class="kv"><span class="k">ঋণসীমা:</span> '
            '<span class="v">৫০,০০০ টাকা</span></li>') in facts
    assert "<li>সাপ্তাহিক কিস্তি</li>" in facts
    # lettered lines are not renumbered: they stay as written
    assert "a. first<br>b. second" in ui_parts.answer_html("a. first\nb. second")
    assert ui_parts.answer_html("a <b>\n\nb") == \
        '<div class="bfa-answer"><p>a &lt;b&gt;</p><p>b</p></div>'


QUIZ_SCRIPT = """
import os, sys, random, importlib
sys.path.insert(0, {root!r})
os.chdir({root!r})
import app, quiz_app
# Other tests' scripts replace render_quiz with a no-op, and modules outlive
# a script in one pytest process: the real one, fresh.
quiz_app = importlib.reload(quiz_app)
import streamlit as st
st.session_state.setdefault("lang", "en")
if "quiz_ids" not in st.session_state:
    qs, _m = quiz_app.bank()
    st.session_state["quiz_ids"] = [
        q["id"] for q in quiz_app.draw(qs, rng=random.Random(3))]
quiz_app.render_quiz("en")
"""


def _quiz():
    from streamlit.testing.v1 import AppTest
    d = Path(tempfile.mkdtemp())
    (d / "s.py").write_text(QUIZ_SCRIPT.format(root=str(ROOT)),
                            encoding="utf-8")
    at = AppTest.from_file(str(d / "s.py"), default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    return at, d


def _md(at):
    return " ".join(m.value for m in at.markdown)


def _text(md):
    """The markdown's words, tags dropped: the score is spans now."""
    return re.sub(r"<[^>]+>", "", md)


def test_a_cut_explanation_ends_on_a_whole_sentence():
    """quiz_build cuts a long explanation at 400 characters mid-word and
    adds "..."; the page shows it back to its last ।, or its last whole
    word when it has none. A whole explanation is left alone."""
    import yaml
    import ui_parts
    ws = ui_parts.whole_sentences
    assert ws("প্রথম বাক্য। দ্বিতীয় বাক্য অর্ধেক জম...") == "প্রথম বাক্য।"
    assert ws("কোনো দাঁড়ি নেই এখানে জম...") == "কোনো দাঁড়ি নেই এখানে …"
    assert ws("পুরো বাক্য।") == "পুরো বাক্য।"
    assert ws("তালিকা শেষ-") == "তালিকা শেষ-"
    assert ws("One rule. Paid by 5:30...") == "One rule."
    assert ws("Tk 2.5 lakh is the most and then") == "Tk 2.5 lakh is the most and then"
    bank = yaml.safe_load((ROOT / "quiz" / "bank_validated.yaml")
                          .read_text(encoding="utf-8"))["questions"]
    cut = [e for q in bank for e in (q["explanation"], q.get("explanation_en") or "")
           if e.rstrip().endswith(("...", "…"))]
    assert cut, "no cut explanation left to check"
    for e in cut:
        shown = ws(e)
        assert shown.endswith(("।", ".", "…")) and not shown.endswith("..."), shown[-30:]
        assert e.startswith(shown.rstrip(" …"))


def test_the_quiz_is_one_question_at_a_time():
    """Four tiles; a wrong pick turns that tile dark and struck through
    with "Your answer" and the right one magenta with "Right answer" --
    in WORDS, not colour alone; the score counts it; Next moves on; a new
    round draws again through quiz_app.draw."""
    import quiz_app
    at, d = _quiz()
    try:
        ids = list(at.session_state["quiz_ids"])
        qs = {q["id"]: q for q in quiz_app.bank()[0]}
        first = qs[ids[0]]
        assert f"Question 1 of {len(ids)}" in _md(at)
        tiles = [b for b in at.button if (b.key or "").startswith("qz_opt_")]
        assert len(tiles) == len(first["options"]) == 4
        wrong = next(i for i, o in enumerate(first["options"])
                     if o != first["correct"])
        at.button(key=f"qz_opt_{first['id']}_{wrong}").click().run()
        md = _md(at)
        # a tile with its tag in words is "tagged" (theme.css, no :has())
        assert 'class="qz-tile wrong tagged"' in md and "Your answer" in md
        assert 'class="qz-tile right tagged"' in md and "Right answer" in md
        assert "Not this time." in md and "0/1 right so far" in _text(md)
        assert not [b for b in at.button if (b.key or "").startswith("qz_opt_")]
        at.button(key="qz_next").click().run()
        second = qs[ids[1]]
        assert "Question 2 of" in _md(at)
        right = second["options"].index(second["correct"])
        at.button(key=f"qz_opt_{second['id']}_{right}").click().run()
        md = _md(at)
        assert 'class="qz-tile both tagged"' in md and "1/2 right so far" in _text(md)
        at.button(key="qz_restart").click().run()
        assert at.session_state["quiz_answers"] == {}
        assert len(at.session_state["quiz_ids"]) == len(ids)
        assert "Question 1 of" in _md(at)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_the_faq_has_its_band_and_its_way_back():
    import app
    import ui_strings
    for lang in ui_strings.LANGS:
        md = _faq_tab(app.FAQ_PHOTO, lang)
        assert 'class="bfa-hero faq"' in md
        assert app.esc(app.t("faq_heading", lang)) in md
        assert app.esc(app.t("faq_more_head", lang)) in md


def canary():
    """Convention 3, twice. If svg_html altered the drawing, the identity
    test must fail. And with the alt-text keys built from the file names
    again -- the crash of 2026-11-02 -- the FAQ-tab test must fail."""
    import app
    real = app.svg_markup
    app.svg_markup = lambda path: real(path).replace("currentColor", "#000",
                                                     1)
    try:
        test_the_vectors_are_inlined_unchanged()
        vectors = False
    except AssertionError:
        vectors = True
    finally:
        app.svg_markup = real
    named = dict(app.FAQ_PHOTOS)
    app.FAQ_PHOTOS.update({f: f"{Path(f).stem}_photo_alt" for f in named})
    try:
        test_the_faq_tab_draws_each_photo_in_both_languages()
        photos = False
    except AssertionError:
        photos = True
    finally:
        app.FAQ_PHOTOS.clear()
        app.FAQ_PHOTOS.update(named)
    # And with ui_parts' escaping switched off, the escape test must fail.
    import ui_parts
    real_esc = ui_parts.esc
    ui_parts.esc = lambda s: s or ""
    try:
        test_user_answer_and_manual_text_are_escaped()
        escaping = False
    except AssertionError:
        escaping = True
    finally:
        ui_parts.esc = real_esc
    return vectors and photos and escaping


def test_canary_fires():
    assert canary(), "a test passes with what it guards against broken"


APP_TAB_ROW = '.st-key-tabs > div > [role="tablist"]'


def _pinned_tablists(css):
    """Every selector that pins a tab row (position: fixed)."""
    out = []
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        if re.search(r"position:\s*fixed", m.group(2)):
            out += [s.strip() for s in m.group(1).split(",")
                    if "tablist" in s]
    return out


def test_only_the_app_tab_row_is_pinned():
    """At phone width the app's own tab row is the bottom nav. An answer's
    clause tabs, nested inside it, were caught by ".st-key-tabs
    [role=tablist]" and pinned over the nav as pills (found 2026-11-29 on
    a three-clause answer at 390px). Only the app's row may be fixed."""
    css = (ROOT / "assets/theme.css").read_text(encoding="utf-8")
    pinned = _pinned_tablists(css)
    assert pinned and all(s == APP_TAB_ROW for s in pinned), pinned
    # CONVENTION 3: the broad selector it replaced fails this test
    old = ("@media (max-width: 640px) { .st-key-tabs > div > [role=\"tablist\"]"
           ", .st-key-tabs [role=\"tablist\"] { position: fixed !important; } }")
    assert any(s != APP_TAB_ROW for s in _pinned_tablists(old))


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
