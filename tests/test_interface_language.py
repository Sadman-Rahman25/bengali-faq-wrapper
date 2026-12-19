"""The interface speaks the interface language.

Runs standalone (python tests/test_interface_language.py) or under pytest.
No provider call: every tab is drawn with nothing asked, and the Ask tab
again with a reviewed answer from a stub.

  - ENGLISH MODE: no Bengali character in the app's own words -- labels,
    headings, buttons, options, placeholders, captions, alt text, the
    footer. Allowed: the "বাংলা" language option. Not checked, because it
    may rightly be Bangla: answers and FAQ answer text, FAQ questions,
    sample questions, manual excerpts and citations, and quiz questions,
    options, answers and explanations.
  - BANGLA MODE: the English-only interface text is LISTED, not failed --
    a decision for a person (brand names Dabi, Progoti and BRAC, and the
    "English" option, allowed).
"""
import html.parser
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

BENGALI = re.compile(r"[ঀ-৿]")
LATIN_WORD = re.compile(r"[A-Za-z][A-Za-z'’-]+")
# The language switch, and the FAQ pill that opens the Bangla answer:
# each names Bangla in its own words.
ALLOWED_IN_ENGLISH = {"বাংলা", "বাংলায় পড়ুন"}
ALLOWED_IN_BANGLA = {"Dabi", "Progoti", "BRAC", "English"}

# Content, by its class in the page's HTML: what is inside is not the
# interface's own words.
CONTENT_CLASSES = {
    "bfa-answer", "bfa-faq-body", "bfa-faq-en",     # answers
    "bfa-status-box",           # a product's status note: the answer's own
    "bfa-chunk",                                    # manual excerpts
    "bfa-excerpt", "bfa-clause-head",               # ... in the panel
    "bfa-quote",                                    # a quoted question
    "bfa-faq-q",                                    # FAQ questions
    "qz-q", "qz-exp", "qz-cite", "qz-opt", "bn",    # quiz content
    "bfa-fid",                  # an FAQ id, F-07: data, the same in both
    "bfa-tile-ans",             # Home's clause tile: a real reviewed answer
}
# Buttons whose label is content: a quiz option.
CONTENT_BUTTONS = ("qz_opt_",)
SKIP_TAGS = {"style", "script", "svg"}
TEXT_ATTRS = ("alt", "aria-label", "title", "placeholder")


class _Text(html.parser.HTMLParser):
    """Visible text and text attributes, outside content and drawings."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.stack = [], []

    def _skipping(self):
        return any(skip for _tag, skip in self.stack)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        skip = (tag in SKIP_TAGS
                or bool(CONTENT_CLASSES & set((a.get("class") or "").split())))
        if tag in ("img", "br", "input", "meta", "link", "hr", "path"):
            if not skip and not self._skipping():
                self.out += [a[k] for k in TEXT_ATTRS if a.get(k)]
            return
        self.stack.append((tag, skip))
        if not self._skipping():
            self.out += [a[k] for k in TEXT_ATTRS if a.get(k)]

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if data.strip() and not self._skipping():
            self.out.append(data.strip())


def _html_text(markup):
    p = _Text()
    p.feed(markup)
    return p.out


def interface_text(at, faq_questions):
    """[(where, text)] -- every piece of the interface's own words."""
    out = []
    for m in at.markdown:
        out += [("markdown", s) for s in _html_text(m.value)]
    for kind in ("caption", "info", "warning", "error", "success"):
        out += [(kind, e.value) for e in at.get(kind)]
    for tab in at.tabs:
        out.append(("tab", tab.label))
    from ui_parts import md_label
    labels = {md_label(q) for q in faq_questions if q}
    for e in at.expander:
        lab = e.label
        hit = next((q for q in labels if q in lab), None)
        if hit:     # an FAQ row: its question is content, its marks are not
            lab = re.sub(r"[*][*]F-[0-9]+[*][*]", "", lab.replace(hit, "")).strip()
            if not lab:
                continue
        out.append(("expander", lab))
    for b in at.button:
        if not (b.key or "").startswith(CONTENT_BUTTONS):
            out.append(("button", b.label))
    for b in at.get("download_button"):
        out.append(("download button", b.proto.label))
    for r in at.radio:
        out.append(("radio label", r.label))
        if not (r.key or "").startswith("pick_"):  # quiz options: content
            out += [("radio option", o) for o in r.options]
    for s in at.selectbox:
        out += [("select label", s.label), ("select placeholder",
                                            s.proto.placeholder)]
        if s.key != "gold_pick_w":                 # sample questions: content
            out += [("select option", o) for o in s.options]
    for ti in at.text_input:
        out += [("input label", ti.label),
                ("input placeholder", ti.proto.placeholder)]
    for g in at.get("button_group"):
        out += [("switch option", o.content) for o in g.proto.options]
    return [(w, s) for w, s in out if s and s.strip()]


SCRIPT = """
import os, sys
sys.path.insert(0, {root!r})
os.chdir({root!r})
import app, faq, importlib, quiz_app
# Other tests' scripts replace render_quiz with a no-op, and modules outlive
# a script in one pytest process: the real quiz, so its words are checked.
importlib.reload(quiz_app)
import streamlit as st
st.session_state.setdefault("lang", os.environ["LANG_TEST_LANG"])
if os.environ.get("LANG_TEST_ANSWERED"):
    row = next(r for r in faq.load() if r["id"] == "F-07")
    app.ask = lambda q: {{"id": "D-test", "chunks": [], "meta": {{}},
                         "faq": {{"id": "F-07", "score": 0.95, "lang": "en",
                                  "row": row, "view": faq.view(row, "en")}}}}
    st.session_state.setdefault("asked", "What is the Migration Loan?")
app.main()
"""


def _rendered(lang):
    """Every tab, twice: nothing asked, then a reviewed answer shown."""
    from streamlit.testing.v1 import AppTest
    import faq
    questions = {r[k] for r in faq.load()
                 for k in ("question_bn", "question_en")}
    found = []
    d = Path(tempfile.mkdtemp())
    try:
        (d / "s.py").write_text(SCRIPT.format(root=str(ROOT)), encoding="utf-8")
        for answered in ("", "1"):
            os.environ.update(LANG_TEST_LANG=lang, LANG_TEST_ANSWERED=answered)
            at = AppTest.from_file(str(d / "s.py"), default_timeout=180)
            at.run()
            assert not at.exception, at.exception
            found += interface_text(at, questions)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return found


def bengali_in_english_mode():
    return sorted({(w, s) for w, s in _rendered("en")
                   if BENGALI.search(s) and s.strip() not in ALLOWED_IN_ENGLISH})


def english_in_bangla_mode():
    """Interface text with a Latin word other than the allowed names."""
    out = set()
    for w, s in _rendered("bn"):
        words = [x for x in LATIN_WORD.findall(s) if x not in ALLOWED_IN_BANGLA]
        if words:
            out.add((w, s))
    return sorted(out)


def test_english_mode_has_no_bengali():
    bad = bengali_in_english_mode()
    assert not bad, "Bengali in English mode: " + "; ".join(
        f"{w}: {s[:60]}" for w, s in bad)


def test_bangla_mode_english_is_listed():
    """Reported, not failed: a person decides."""
    items = english_in_bangla_mode()
    print(f"    English-only interface text in Bangla mode: {len(items)}")
    for w, s in items:
        print(f"      {w}: {s[:90]}")


def canary():
    """Convention 3: with the footer bar back in Bangla in English mode --
    the defect this test was written for -- it must fail."""
    import ui_strings
    real = ui_strings.STRINGS["footer_bar"]["en"]
    ui_strings.STRINGS["footer_bar"]["en"] = ui_strings.STRINGS["footer_bar"]["bn"]
    try:
        test_english_mode_has_no_bengali()
    except AssertionError:
        return True
    finally:
        ui_strings.STRINGS["footer_bar"]["en"] = real
    return False


def test_canary_fires():
    assert canary(), "the English-mode test passes with a Bangla footer"


def setup_module(_module):
    # Done here and in main(), not at import (Convention 1).
    os.chdir(ROOT)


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
