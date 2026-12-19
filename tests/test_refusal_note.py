"""The "clauses were read" note sits only under the model's own refusal
(BUG-06 follow-up, 2026-11-24).

THE DEFECT. render_ask showed "The clauses were read, and they do not give
an answer" whenever the shown text matched the refusal detector, gated only
on the floor and the post-filter. The registry's fixed sentences match it
too -- NO_SUCH_NAME_BN for an unknown product (rule 6), every withheld
answer (rule 4, which never calls the model), current-rule sentences
(rule 2) -- so the page claimed clauses were read when none were, or when
the model's reading had been thrown away.

WHAT IS CHECKED. Each case is built by generate.answer_one itself, the
model stubbed to a refusal, so the meta is the pipeline's own:
  shows:  the model refuses in Bangla; the model refuses in English
  hidden: unknown product; suspended product; withheld (no model call);
          stale rule (the model's text replaced)
first through app.model_refused, then on the real page through AppTest in
both interface languages. Fixtures: generate's synthetic rows, a suspended
product from products.csv, test_registry_pipeline's withheld row, rule 12
of rule_updates.csv, and gold_eval's own refusal markers.

CONVENTION 3. The canary is the old gate (floor and filter only): it must
put the note under the unknown-product sentence, or this file tests nothing.

No provider is called. Runs standalone or under pytest.
"""
import csv
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import gold_eval  # noqa: E402
import generate  # noqa: E402
import registry  # noqa: E402
from test_registry_pipeline import QUESTION as WITHHELD_Q, chunk_at  # noqa: E402

SHOWS = ("refusal_bn", "refusal_en")
HIDDEN = ("unknown", "suspended", "withheld", "stale")

PAGE = """
import json, os, sys
sys.path.insert(0, {root!r})
os.chdir({root!r})
import app
import streamlit as st
RESULT = json.load(open({case!r}, encoding="utf-8"))
app.ask = lambda q: RESULT
import quiz_app
quiz_app.render_quiz = lambda lang: None
st.session_state.setdefault("lang", {lang!r})
st.session_state.setdefault("asked", RESULT["meta"].get("question_bn") or "q")
app.main()
"""


def _synth(qid):
    by_id = {c["chunk_id"]: c for c in generate.SYNTH_CHUNKS}
    q = next(x for x in generate.SYNTH_QUESTIONS if x[0] == qid)
    return q[1], [dict(by_id[c], fused_score=0.72 - 0.11 * i)
                  for i, c in enumerate(q[3])]


def _answer(question, chunks, reply):
    real, cwd = generate.complete, os.getcwd()
    generate.complete = lambda s, u, **k: (reply, {"model": "stub"})
    os.chdir(ROOT)
    try:
        rec, meta = generate.answer_one(
            {"question_id": "N", "question_bn": question, "chunks": chunks},
            floor=0.0)
    finally:
        generate.complete = real
        os.chdir(cwd)
    meta["question_bn"] = question
    return {"id": "N", "answer": rec, "meta": meta, "chunks": chunks,
            "faq": None, "guard": "stub", "budget": "", "gold_id": None}


_CASES = {}


def cases():
    if _CASES:
        return _CASES
    os.chdir(ROOT)
    reg = registry.load(".")
    bn_refusal = gold_eval.ABSTAIN_BN[0] + "।"
    en_refusal = "The manual does not state this."
    q2, c2 = _synth("S-002")                 # no product named
    q1, c1 = _synth("S-001")                 # নীলকমল: a name nothing knows
    q4, c4 = _synth("S-004")
    # one without a status note: a noted product's refusal is dropped
    # (registry.said_once), so there would be no refusal to label
    sus = next(p for p in reg.products if p["status"] == "suspended"
               and not (p.get("status_note_bn") or "").strip())
    rule = next(r for r in csv.DictReader(
        (ROOT / "data/registry/rule_updates.csv").open(encoding="utf-8"))
        if r["rule_id"] == "12")
    how_much = q1[q1.rindex(" ") + 1:]       # "কত?"
    _CASES.update({
        "refusal_bn": _answer(q2, c2, bn_refusal),
        "refusal_en": _answer(q2, c2, en_refusal),
        "unknown": _answer(q1, c1, bn_refusal),
        "suspended": _answer(sus["name_bn"] + " " + q4.split(" ", 1)[1],
                             c4, bn_refusal),
        "withheld": _answer(WITHHELD_Q, [chunk_at("progoti", "3.11.2")],
                            bn_refusal),
        "stale": _answer(rule["topic_terms"].split(";")[0] + " " + how_much,
                         [chunk_at("dabi_2025", rule["clause"])], bn_refusal),
    })
    return _CASES


def test_the_cases_are_what_they_say():
    c = cases()
    rules = {k: c[k]["meta"].get("rules_fired") for k in c}
    assert "6:unknown_product" in rules["unknown"], rules
    assert c["suspended"]["meta"].get("suspended"), rules
    assert "4:not_available" in rules["withheld"], rules
    assert c["withheld"]["meta"].get("model") is None
    assert "2:rule_updates" in rules["stale"], rules
    for k in c:                    # every one of them reads as a refusal
        assert gold_eval.is_abstention(c[k]["answer"]["answer"]), k


def test_only_the_model_refusal_gets_the_note():
    import app
    got = {k: app.model_refused(r["answer"]["answer"], r["meta"])
           for k, r in cases().items()}
    assert got == {k: k in SHOWS for k in got}, got


def _page_has_note(case, lang):
    from streamlit.testing.v1 import AppTest
    import ui_strings
    tmp = Path(tempfile.mkdtemp(prefix="note_"))
    path = tmp / "case.json"
    path.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    at = AppTest.from_string(
        PAGE.format(root=str(ROOT), case=str(path), lang=lang),
        default_timeout=90)
    at.run()
    assert not at.exception, [str(e)[:200] for e in at.exception]
    html = "\n".join(m.value for m in at.markdown)
    assert case["answer"]["answer"][:12] in html      # the answer is shown
    return ui_strings.STRINGS["abstain_head"][lang] in html


def test_the_page_in_both_languages():
    wrong = []
    for k, case in cases().items():
        for lang in ("en", "bn"):
            if _page_has_note(case, lang) != (k in SHOWS):
                wrong.append((k, lang))
    assert not wrong, wrong


def canary():
    import app
    c = cases()["unknown"]
    m = c["meta"]
    old = (not m.get("floor_fired") and not m.get("filter_fired")
           and app._is_abstention(c["answer"]["answer"]))
    print("  canary refusal_note  old gate notes the unknown-product "
          "sentence: %s  [%s]" % (old, "DETECTED" if old else "MISSED"))
    return old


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
