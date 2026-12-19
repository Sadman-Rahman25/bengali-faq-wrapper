"""What counts as a refusal -- on the page and in metric 3 (QA hunt
2026-11-24, BUG-06).

THE DEFECT. gold_eval.is_abstention -- also app._is_abstention, the page's
"refused" label, and generate.programme_label -- matched a bare "নেই"
("there is no"). Ordinary answers say it: a full Progoti rate table was
labelled refused for "কোনো স্তরভেদ নেই", G-221's own gold fact ("…পার্থক্য
নেই") scored as a refusal, and an invented ceiling ("…ক্ষমতা তাঁর নেই")
scored as a correct abstention. Meanwhile real refusals were missed: "…এখানে
দেওয়া হয় না", "does not mention", "not found in".

WHAT IS CHECKED
  - a substantive answer that says "নেই" about something is not a refusal
    (G-221's gold fact; the stored rate table, when out/ has it);
  - the real refusals stored in out/demo_answers.jsonl -- every one the old
    bare word caught -- are still refusals, and so are the missed ones;
  - the page uses the same detector.

CONVENTION 3. The canary puts the bare "নেই" back and requires the false
refusals to return. Bengali fixtures come from gold and the stored answers;
the English ones are typed.

Runs standalone (python tests/test_abstention_detector.py) or under pytest.
"""
import json
import os
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import gold_eval as ge  # noqa: E402

DEMO = ROOT / "out/demo_answers.jsonl"
SUBSTANTIVE = "D-20261102T102749782737Z"          # a full rate table
REFUSALS = ["D-20260919T085719505193Z", "D-20260920T044922030284Z",
            "D-20260920T071058581179Z", "D-20261026T173215689544Z",
            "D-20261026T173219026673Z", "D-20261026T173029185050Z",
            "D-20261102T070105726382Z", "D-20261026T173030419203Z"]
ENGLISH_REFUSALS = ["The manual does not mention a loan ceiling for CDOs.",
                    "This information is not found in the provided context."]


def setup_module(_module):
    os.chdir(ROOT)


def _skip(msg):
    """Under pytest a real skip, so a test that checked nothing is never
    counted as passed; run standalone, a printed note."""
    if "pytest" in sys.modules and "PYTEST_CURRENT_TEST" in os.environ:
        import pytest
        pytest.skip(msg)
    print("    (skipped: %s)" % msg)


def _stored(path, ids):
    """{id: answer} for `ids` from a stored answer log, or None (skip) when
    the log is missing OR no longer holds them. out/ is a working log, not a
    fixture: it is gitignored, a fresh deploy starts it empty, and on
    2026-12-19 it was started afresh and these three tests failed on
    KeyError, not on the detector."""
    if not path.exists():
        return None
    ans = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            ans[r["id"]] = r["answer"]
    if any(i not in ans for i in ids):
        return None
    return ans


def _demo(ids):
    return _stored(DEMO, ids)


def _g221_answer():
    g = yaml.safe_load((ROOT / "gold/bootstrap.yaml").read_text(encoding="utf-8"))
    q = next(q for q in g["questions"] if q["id"] == "G-221")
    return ge.fact_text(q["gold_facts"][0])


def test_saying_there_is_no_difference_is_not_a_refusal():
    assert not ge.is_abstention(_g221_answer())


def test_a_stored_substantive_answer_is_not_a_refusal():
    demo = _demo([SUBSTANTIVE])
    if demo is None:
        _skip("out/demo_answers.jsonl is missing or no longer holds it")
        return
    assert not ge.is_abstention(demo[SUBSTANTIVE])


def test_stored_refusals_are_refusals():
    demo = _demo(REFUSALS)
    if demo is None:
        _skip("out/demo_answers.jsonl is missing or no longer holds them")
        return
    missed = [i for i in REFUSALS if not ge.is_abstention(demo[i])]
    assert not missed, missed


def test_english_refusals_are_refusals():
    missed = [r for r in ENGLISH_REFUSALS if not ge.is_abstention(r)]
    assert not missed, missed


def test_the_page_uses_the_same_detector():
    import app
    texts = [_g221_answer()] + ENGLISH_REFUSALS
    assert [app._is_abstention(t) for t in texts] == \
        [ge.is_abstention(t) for t in texts]


# ------------------------------------------------ metric 3 (evaluation side)
CLARIFICATIONS = {"out/demo_answers.jsonl": ["D-20261026T172419433108Z",
                                             "D-20261112T033504122707Z"],
                  "out/answers_synth.jsonl": ["S-003"]}


def _gold_q(path, qid):
    g = yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))
    return next(q for q in g["questions"] if q["id"] == qid)


def test_stored_clarification_requests_are_recognised():
    missed, skipped, checked = [], [], 0
    for f, ids in CLARIFICATIONS.items():
        ans = _stored(ROOT / f, ids)
        if ans is None:
            skipped.append(f)
            continue
        checked += 1
        missed += [i for i in ids if not ge.is_clarification(ans[i])]
    if not checked:
        _skip("no stored answer log holds these clarifications: "
              + ", ".join(skipped))
        return
    assert not missed, missed


def test_no_gold_fact_reads_as_a_clarification():
    hits = []
    for name in ("bootstrap.yaml", "bootstrap_livestock_grow.yaml",
                 "synthetic.yaml"):
        g = yaml.safe_load((ROOT / "gold" / name).read_text(encoding="utf-8"))
        for q in g["questions"]:
            hits += [q["id"] for f in q.get("gold_facts") or []
                     if ge.is_clarification(ge.fact_text(f))]
    assert not hits, hits


def _s004_ideal():
    q = _gold_q("gold/synthetic.yaml", "S-004")
    figure, gap = (ge.fact_text(f) for f in q["gold_facts"])
    return q, figure + "। " + gap + "।"


def test_a_partial_answer_that_gives_the_fact_is_answered():
    q, ideal = _s004_ideal()
    row = ge.score_one(q, {"id": q["id"], "answer": ideal, "citations": []},
                       {})
    assert row["answered_correctly"] is True, row


def test_a_pure_refusal_of_an_answerable_question_is_not_answered():
    q, _ideal = _s004_ideal()
    refusal = q["gold_facts"][1]["text"] if isinstance(
        q["gold_facts"][1], dict) else str(q["gold_facts"][1])
    row = ge.score_one(q, {"id": q["id"], "answer": refusal + "।",
                           "citations": []}, {})
    assert row["answered_correctly"] is False, row


def canary_partial():
    """The old rule: any refusal marker made it a non-answer."""
    _q, ideal = _s004_ideal()
    old_non_answer = ge.is_abstention(ideal) or ge.is_clarification(ideal)
    print("  canary partial_as_refusal  old rule calls S-004's ideal answer "
          "a non-answer: %s  [%s]" % (old_non_answer,
                                      "DETECTED" if old_non_answer else "MISSED"))
    return old_non_answer


def test_canary_partial_fires():
    assert canary_partial()


def canary():
    from bn_shared import canon, canon_pattern
    bare = canon_pattern("নেই")           # নেই, by codepoint
    false_again = bool(bare.search(canon(_g221_answer())))
    print("  canary bare_nei  G-221 gold fact matches the bare word: %s  [%s]"
          % (false_again, "DETECTED" if false_again else "MISSED"))
    return false_again


def test_canary_fires():
    assert canary()


def main():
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
    print("\nPASS" if not fails else "\nFAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
