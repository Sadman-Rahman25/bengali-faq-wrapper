"""Fact recall credits the fact, not just its numbers (QA hunt 2026-11-24,
BUG-05).

THE DEFECT. gold_eval.fact_present fell back to "all the fact's numbers
appear somewhere in the answer", for every fact. A wrong approver with the
right band (G-206, G-208), six step names from "১ম … ৬টি" (G-223), 12% for
"12 months" (G-104) all scored as hits; and with no digit boundary, 2500
matched inside 25000 (G-109). 33 of the 71 literal facts carry a number.

WHAT IS CHECKED, with answers built from gold slices, never typed:
  - those wrong answers are misses;
  - correct paraphrases of figure-only facts still hit: "২৪ %" for "২৪%",
    "১২ মাস ও ১৮ মাস" for "১২ ও ১৮ মাস", "৮০০০০" for "৮০,০০০".

CONVENTION 3. The canary runs the old numbers-only fallback and requires it
to credit G-206's row with the wrong role.

Runs standalone (python tests/test_fact_recall.py) or under pytest.
"""
import os
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import gold_eval as ge  # noqa: E402
from bn_shared import canon  # noqa: E402

_Q = {}


def setup_module(_module):
    os.chdir(ROOT)


def _facts(qid):
    if not _Q:
        for name in ("bootstrap.yaml", "bootstrap_livestock_grow.yaml"):
            g = yaml.safe_load((ROOT / "gold" / name).read_text(
                encoding="utf-8"))
            _Q.update({q["id"]: q for q in g["questions"]})
    return [ge.fact_text(f) for f in _Q[qid]["gold_facts"]
            if ge.fact_kind_of(f) == "literal"]


def _role(fact):
    """'আরএম' from 'নতুন ঋণ: ১০০০০১-১৫০০০০ — আরএম'."""
    return fact.split("—")[-1].strip()


def test_the_right_band_with_the_wrong_role_is_a_miss():
    f206, f207 = _facts("G-206")[0], _facts("G-207")[0]
    wrong = f206.replace(_role(f206), _role(f207))
    assert wrong != f206
    assert not ge.fact_present(f206, wrong)


def test_step_numbers_without_step_names_are_misses():
    steps = _facts("G-223")
    ordinals = " ".join(s.split("-")[0] for s in steps)     # "১ম ২য় ৩য় …"
    assert not [s for s in steps if ge.fact_present(s, ordinals)]


def test_a_figure_inside_a_longer_number_is_a_miss():
    f = _facts("G-109")[0]                     # ২৫০০
    assert not ge.fact_present(f, f + f[-1])   # ২৫০০০


def test_the_right_number_with_the_wrong_unit_is_a_miss():
    f = next(x for x in _facts("G-104") if ge.unit_numbers_in(x))  # ১২ মাস
    number = ge.NUM_RX.findall(f)[0]
    assert not ge.fact_present(f, number + "%")


def test_correct_paraphrases_of_figures_still_hit():
    f202 = _facts("G-202")[0]                  # ২৪%
    assert ge.fact_present(f202, f202.replace("%", " %"))
    f204 = next(x for x in _facts("G-204") if " " in x and "," not in x)
    nums = ge.NUM_RX.findall(f204)              # ১২ ও ১৮ মাস
    unit = f204.split()[-1]
    assert ge.fact_present(f204, "%s %s ও %s %s" % (nums[0], unit,
                                                    nums[1], unit))
    f103 = next(x for x in _facts("G-103") if "," in x)   # ৮০,০০০
    assert ge.fact_present(f103, f103.replace(",", ""))
    for qid in ("G-202", "G-206", "G-223", "G-109"):
        for f in _facts(qid):
            assert ge.fact_present(f, "উত্তর: " + f + "।"), (qid, f)


def _old_fact_present(fact, answer):
    """fact_present before 2026-11-24."""
    a, f = canon(answer), canon(fact)
    if ge.canon_pattern(f).search(a):
        return True
    fn = {ge.fold_digits(x).replace(",", "") for x in ge.NUM_RX.findall(f)}
    an = {ge.fold_digits(x).replace(",", "") for x in ge.NUM_RX.findall(a)}
    return bool(fn) and fn <= an


def canary():
    f206, f207 = _facts("G-206")[0], _facts("G-207")[0]
    wrong = f206.replace(_role(f206), _role(f207))
    hit = _old_fact_present(f206, wrong)
    print("  canary numbers_only_fallback  old rule credits the wrong role: "
          "%s  [%s]" % (hit, "DETECTED" if hit else "MISSED"))
    return hit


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
