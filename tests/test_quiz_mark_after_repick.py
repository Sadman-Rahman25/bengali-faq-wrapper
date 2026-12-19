"""--mark-reviewed never stamps a version nobody read (QA hunt 2026-11-24,
BUG-27).

THE DEFECT. quiz_recheck.main swapped step 2's re-picked distractors into
the questions BEFORE fingerprinting the --mark-reviewed ids, so a question
whose options the same run changed shipped as "reviewed" with a distractor
no person had seen.

WHAT IS CHECKED, on a temp copy of the bank: Q-020 gets an implausible
figure distractor (the version the reviewer reads) and loses its earlier
review; `--write --mark-reviewed Q-020,Q-022` re-picks Q-020, leaves it
unmarked and says so, and still marks Q-022. quiz_recheck runs in a child
process and blocks sockets and model imports itself.

CONVENTION 3. The canary stamps the re-picked Q-020 the old way and must
see it ship as reviewed.
"""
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

IMPLAUSIBLE = "৯৯৯ টাকা"     # 999 taka
_RUN = {}


def _run():
    """quiz_recheck.main in a CHILD process, as the CLI runs: its offline
    guard blocks model imports and sockets for the whole process, and
    refuses to start where generate is already imported -- as it is
    partway through this suite."""
    if _RUN:
        return _RUN
    tmp = Path(tempfile.mkdtemp(prefix="quiz_mark_"))
    try:
        doc = yaml.safe_load((ROOT / "quiz/bank_validated.yaml")
                             .read_text(encoding="utf-8"))
        q = next(x for x in doc["questions"] if x["id"] == "Q-020")
        doc["meta"]["review_state"]["reviewed"].pop("Q-020", None)
        slot = next(i for i, o in enumerate(q["options"]) if o != q["correct"])
        q["options"][slot] = IMPLAUSIBLE
        bank = tmp / "bank_validated.yaml"
        bank.write_text(yaml.safe_dump(doc, allow_unicode=True,
                                       sort_keys=False), encoding="utf-8")
        argv = ["--write", "--mark-reviewed", "Q-020,Q-022",
                "--by", "Pilot review", "--date", "2026-11-24"]
        code = ("import sys; from pathlib import Path; sys.path.insert(0, %r); "
                "import quiz_recheck as qr; "
                "qr.BANK, qr.UNREAD = Path(%r), Path(%r); "
                "sys.exit(qr.main(%r))"
                % (str(ROOT), str(bank), str(tmp / "quiz_unread.csv"), argv))
        p = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8",
                           env=dict(os.environ, PYTHONUTF8="1"), timeout=300)
        after = yaml.safe_load(bank.read_text(encoding="utf-8"))
        _RUN.update(rc=p.returncode, out=p.stdout + p.stderr, after=after,
                    shown=list(q["options"]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return _RUN


def _q(doc, qid):
    return next(x for x in doc["questions"] if x["id"] == qid)


def test_a_question_this_run_changed_is_not_marked():
    r = _run()
    assert r["rc"] == 0, r["out"][-800:]
    a = _q(r["after"], "Q-020")
    assert a["options"] != r["shown"]          # the run did re-pick it
    state = r["after"]["meta"]["review_state"]
    assert "Q-020" not in state["reviewed"]
    assert qr.review_status(a, state, qr.chunk_hashes()) != "reviewed"
    assert "NOT MARKED -- Q-020" in r["out"]


def test_the_other_ids_are_still_marked():
    state = _run()["after"]["meta"]["review_state"]
    assert state["reviewed"]["Q-022"]["date"] == "2026-11-24"


def canary():
    r = _run()
    a = _q(r["after"], "Q-020")
    hashes = qr.chunk_hashes()
    old = {"reviewed": {"Q-020": {"fingerprint": qr.fingerprint(a, hashes)}},
           "checked": {}}
    hit = qr.review_status(a, old, hashes) == "reviewed"
    print("  canary mark_after_repick  old stamp ships the re-pick as "
          "reviewed: %s  [%s]" % (hit, "DETECTED" if hit else "MISSED"))
    return hit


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
