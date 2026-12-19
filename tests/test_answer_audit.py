"""The answer checks (answer_audit) on saved live answers: the gate never
calls the model (2026-11-29).

tests/fixtures/answer_sweep_sample.jsonl holds model answers as the model
gave them, from the answer sweep (answer_sweep.py fixture), each with what
the checks need from its clauses -- the figures, the Latin words, the
লক্ষ/লাখ word (answer_sweep.clause_stub), never the clause text: the
manuals stay out of git.

For each answer the clean-up runs again, then every check:
  - what the clean-up guarantees never survives it: a currency slip, an
    arrow or symbol or stray markdown, a decimal lakh, a figure the clauses
    do not state;
  - nothing new appears: every other problem is one that answer already
    had when it was saved ("known"), so a change that makes answers worse
    fails here. A change that makes them better leaves "known" stale --
    rerun `python answer_sweep.py fixture`.
CONVENTION 3: answer_audit.canary_selftest -- each check fires on a text
made to fail it.

Runs standalone (python tests/test_answer_audit.py) or under pytest.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FIXTURE = ROOT / "tests/fixtures/answer_sweep_sample.jsonl"
GUARANTEED = {"currency", "symbols", "decimal_lakh"}


def setup_module(_m):
    os.chdir(ROOT)


def _answers():
    return [json.loads(ln) for ln in FIXTURE.open(encoding="utf-8")
            if ln.strip()]


def _problems(a):
    import answer_audit
    import answer_clean as ac
    out = ac.clean(a["raw"], a["lang"], a["clauses"], a["cite"])[0]
    got = answer_audit.problems(out, a["lang"], ui_lang=a["ui_lang"],
                                clauses=a["clauses"], shown=a["shown"],
                                meta=a["meta"], relevant=a["relevant"])
    return out, got


def test_the_saved_answers_are_enough():
    answers = _answers()
    assert len(answers) >= 20, len(answers)
    assert {a["lang"] for a in answers} == {"bn", "en"}


def test_what_the_clean_up_guarantees_never_survives_it():
    import answer_clean as ac
    bad = []
    for a in _answers():
        out, got = _problems(a)
        bad += [(a["id"], c, d) for c, d in got if c in GUARANTEED]
        # figures: every one left is in the context the model was given
        known = ac.values(a["clauses"])
        bad += [(a["id"], "figure", f) for ln in out.splitlines()
                for f, v in ac.figures(ln) if not v & known]
    assert not bad, bad


def test_no_answer_has_a_new_problem():
    new = []
    for a in _answers():
        _out, got = _problems(a)
        extra = {c for c, _d in got} - set(a["known"])
        if extra:
            new.append((a["id"], sorted(extra)))
    assert not new, new


def test_every_check_can_fire():
    import answer_audit
    assert answer_audit.canary_selftest(verbose=False)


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
                print("  FAIL", name, "--", str(e)[:400])
    sys.exit(1 if fails else 0)
