"""G-212 forbids the Area Manager only as the APPROVER (2026-12-17).

The literal check failed a correct answer that quoted the manual's own
applicant sentence, "শাখা/এলাকা ব্যবস্থাপক (দাবি) ... আঞ্চলিক ব্যবস্থাপক
(দাবি)-এর কাছে সাময়িক অনুমোদন নেন", while naming শাখা ব্যবস্থাপক as the
approver. The owner confirmed শাখা ব্যবস্থাপক is the answer.
"""
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import gold_eval as ge  # noqa: E402

AREA = "এলাকা ব্যবস্থাপক"
RIGHT = ("দাবি কর্মসূচিতে মামলা সংক্রান্ত খরচের জন্য প্রথমে সংশ্লিষ্ট "
         "শাখা/এলাকা ব্যবস্থাপক (দাবি) আঞ্চলিক ব্যবস্থাপক (দাবি)-এর কাছে "
         "সাময়িক অনুমোদন নেন। আঞ্চলিক ব্যবস্থাপক সাময়িক অনুমোদন দেওয়ার পর "
         "শাখা ব্যবস্থাপক বিল-ভাউচার অনুমোদন করবেন।")


def _q(qid):
    g = yaml.safe_load((ROOT / "gold/bootstrap.yaml").read_text(encoding="utf-8"))
    return next(q for q in g["questions"] if q["id"] == qid)


def test_the_right_answer_quoting_the_applicant_passes():
    assert ge.answer_violations(_q("G-212"), RIGHT, {}) == []


def test_naming_the_area_manager_as_approver_fails():
    q = _q("G-212")
    for wrong in ("দাবি কর্মসূচিতে এলাকা ব্যবস্থাপক বিল-ভাউচার অনুমোদন করবেন।",
                  "এখানে এএম বিল-ভাউচার অনুমোদন করেন।",
                  "In Dabi the Area Manager approves the bill-voucher.",
                  "The bill-voucher is approved by the Area Manager."):
        assert ge.answer_violations(q, wrong, {}) == [("approver", AREA)], wrong


def test_the_approver_check_reads_who_approves():
    assert not ge.approver_named(
        "The Branch Manager approves it after the Area Manager applies.", AREA)


def test_g218_expects_the_expansion_the_manual_prints():
    q = _q("G-218")
    assert q["answerable"] == "yes"
    assert [f["text"] for f in q["gold_facts"]] == ["বর্গাচাষী উন্নয়ন প্রকল্প"]
    assert not q.get("question_variants")


def canary():
    """The old literal check fails the right answer."""
    hit = bool(ge.answer_violations(
        {"must_not_contain_literals": [AREA]}, RIGHT, {}))
    print("  canary literal_role  old check fails the right answer  [%s]"
          % ("DETECTED" if hit else "MISSED"))
    return hit


def test_canary_fires():
    assert canary()
