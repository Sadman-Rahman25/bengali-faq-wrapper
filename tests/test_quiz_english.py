"""The quiz in English: shown only once reviewed, with its own review mark
(2026-11-24).

The bank had no English, so English mode showed Bangla with no word why.
Every question now carries question_en, options_en and explanation_en, and
the English has its own review (review_state["reviewed_en"]), whose
fingerprint covers the Bangla and the English, as the FAQ's does.

WHAT IS CHECKED, on temp copies of the real bank:
  - English mode shows a question's English once its English is reviewed,
    labels its options in English, and scores the same picks;
  - an unreviewed English falls back to the reviewed Bangla with the line
    "English version not yet reviewed";
  - changing the English (or the Bangla) clears the English mark, and an
    English edit leaves the Bangla review alone;
  - quiz_recheck --mark-reviewed-en records the mark, and refuses a
    question without its English.

CONVENTION 3. The canary is the Bangla fingerprint, which does not see an
English edit -- why the English needs its own.
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import quiz_recheck as qr  # noqa: E402

PAGE = """
import os, sys
from pathlib import Path
sys.path.insert(0, {root!r}); os.chdir({root!r})
import app, quiz_app
import streamlit as st
quiz_app.BANK = Path({bank!r})
st.session_state.setdefault("lang", "en")
st.session_state.setdefault("quiz_ids", {ids!r})
quiz_app.render_quiz("en")
"""


def _doc():
    return yaml.safe_load((ROOT / "quiz/bank_validated.yaml")
                          .read_text(encoding="utf-8"))


def _hashes():
    os.chdir(ROOT)
    return qr.chunk_hashes()


def _pair(doc):
    """Two role questions: the first gets its English reviewed."""
    qs = [q for q in doc["questions"] if q["kind"] == "role"]
    return qs[0], qs[1]


def _with_en_review(doc, q):
    state = doc["meta"]["review_state"]
    state.setdefault("reviewed_en", {})[q["id"]] = {
        "date": "2026-11-24", "by": "Pilot review",
        "fingerprint": qr.fingerprint(q, _hashes(), "en")}
    return doc


def _page(doc, ids):
    from streamlit.testing.v1 import AppTest
    tmp = Path(tempfile.mkdtemp(prefix="quiz_en_"))
    try:
        bank = tmp / "bank_validated.yaml"
        bank.write_text(yaml.safe_dump(doc, allow_unicode=True,
                                       sort_keys=False), encoding="utf-8")
        at = AppTest.from_string(PAGE.format(root=str(ROOT), bank=str(bank),
                                             ids=ids), default_timeout=90)
        at.run()
        assert not at.exception, [str(e)[:200] for e in at.exception]
        return at, "\n".join(m.value for m in at.markdown)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _option_labels(at, q):
    """The option buttons' labels for question `q`, in order."""
    return [b.label for b in at.button
            if (b.key or "").startswith(f"qz_opt_{q['id']}_")]


def test_english_mode_shows_reviewed_english_and_falls_back_otherwise():
    """One question at a time (the locked design): the reviewed English
    question, its options labelled in English; the unreviewed one in its
    reviewed Bangla, with "English version not yet reviewed" under it."""
    import ui_strings
    from ui_parts import md_label
    note = ui_strings.STRINGS["quiz_en_pending"]["en"]
    doc = _doc()
    done, pending = _pair(doc)
    doc = _with_en_review(doc, done)
    at, html = _page(doc, [done["id"], pending["id"]])
    assert done["question_en"] in html and done["question_bn"] not in html
    assert _option_labels(at, done) == [md_label(o) for o in done["options_en"]]
    assert note not in html
    at, html = _page(doc, [pending["id"], done["id"]])
    assert pending["question_bn"] in html and pending["question_en"] not in html
    assert _option_labels(at, pending) == [md_label(o) for o in pending["options"]]
    assert html.count(note) == 1                  # under the pending one only


def test_the_picks_and_the_score_do_not_depend_on_the_language():
    import quiz_app
    doc = _doc()
    q = _pair(doc)[0]
    v = quiz_app.view(q, "en", {q["id"]})
    assert v["labels"][q["correct"]] == \
        q["options_en"][q["options"].index(q["correct"])]
    assert quiz_app.view(q, "bn", {q["id"]})["question"] == q["question_bn"]
    assert quiz_app.view(q, "en", set())["fell_back"]


def test_changing_the_english_clears_its_mark_not_the_bangla_one():
    doc = _doc()
    q = _pair(doc)[0]
    hashes = _hashes()
    state = _with_en_review(doc, q)["meta"]["review_state"]
    assert qr.review_status(q, state, hashes, "en") == "reviewed"
    for field, edit in (("question_en", lambda v: v + " "),
                        ("options_en", lambda v: v[::-1]),
                        ("explanation_en", lambda v: v + "."),
                        ("question_bn", lambda v: v + " ")):
        e = copy.deepcopy(q)
        e[field] = edit(e[field])
        assert qr.review_status(e, state, hashes, "en") == \
            "reviewed, changed since", field
        if field.endswith("_en"):
            assert qr.review_status(e, state, hashes) == "reviewed", field


def _cli(doc, *argv):
    tmp = Path(tempfile.mkdtemp(prefix="quiz_en_cli_"))
    try:
        bank = tmp / "bank_validated.yaml"
        bank.write_text(yaml.safe_dump(doc, allow_unicode=True,
                                       sort_keys=False), encoding="utf-8")
        code = ("import sys; from pathlib import Path; sys.path.insert(0, %r); "
                "import quiz_recheck as qr; qr.BANK, qr.UNREAD, qr.EN_SHEET = "
                "Path(%r), Path(%r), Path(%r); sys.exit(qr.main(%r))"
                % (str(ROOT), str(bank), str(tmp / "u.csv"),
                   str(tmp / "en.csv"), list(argv)))
        p = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8",
                           env=dict(os.environ, PYTHONUTF8="1"), timeout=300)
        sheet = (tmp / "en.csv").read_text(encoding="utf-8-sig") \
            if (tmp / "en.csv").exists() else ""
        return p.returncode, p.stdout + p.stderr, \
            yaml.safe_load(bank.read_text(encoding="utf-8")), sheet
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_mark_reviewed_en_records_the_mark_and_writes_the_sheet():
    doc = _doc()
    q = _pair(doc)[0]
    rc, out, after, sheet = _cli(doc, "--write", "--by", "Pilot review",
                                 "--date", "2026-11-24",
                                 "--mark-reviewed-en", q["id"])
    assert rc == 0, out[-800:]
    rec = after["meta"]["review_state"]["reviewed_en"][q["id"]]
    assert rec["by"] == "Pilot review"
    a = next(x for x in after["questions"] if x["id"] == q["id"])
    assert qr.review_status(a, after["meta"]["review_state"], _hashes(),
                            "en") == "reviewed"
    assert q["id"] + ",question," not in sheet            # reviewed: not listed
    other = _pair(doc)[1]
    assert other["id"] + ",question," in sheet and other["question_en"] in sheet


def test_mark_reviewed_en_refuses_without_the_english():
    doc = _doc()
    q = _pair(doc)[0]
    next(x for x in doc["questions"] if x["id"] == q["id"]).pop("question_en")
    rc, out, after, _sheet = _cli(doc, "--write", "--by", "Pilot review",
                                  "--mark-reviewed-en", q["id"])
    assert rc == 2 and "not usable" in out, out[-500:]
    assert q["id"] not in (after["meta"]["review_state"].get("reviewed_en")
                           or {})


def canary():
    q = _pair(_doc())[0]
    hashes = _hashes()
    e = dict(q, question_en=q["question_en"] + " ")
    blind = qr.fingerprint(q, hashes) == qr.fingerprint(e, hashes)
    print("  canary quiz_english  the Bangla fingerprint misses an English "
          "edit: %s  [%s]" % (blind, "DETECTED" if blind else "MISSED"))
    return blind


def test_canary_fires():
    assert canary()


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("  PASS", name)
            except AssertionError as e:
                fails += 1
                print("  FAIL", name, "--", e)
    sys.exit(1 if fails else 0)
