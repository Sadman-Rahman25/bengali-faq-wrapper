"""Q-057 is split by programme, and neither half ships unreviewed (QA hunt
2026-11-24, BUG-25).

Q-057 named no programme and keyed এএম (Dabi §3.9.2), while Progoti §3.9.2
(progoti_0142) gives the same step to আরএম -- which Q-057 offered as a wrong
option: a Progoti officer was marked wrong for their own manual's answer.
Now Q-057 is the Dabi question and Q-075 the Progoti one, each naming its
programme and the staff case, keyed from its own chunk, not offering the
other programme's answer. Both await review.
CONVENTION 3: the canary is the committed Q-057 before the split.
"""
import json
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import productmatch  # noqa: E402
import quiz_app  # noqa: E402

PROG = {"dabi_2025": "dabi", "progoti": "progoti"}


def _bank(text=None):
    text = text or (ROOT / "quiz/bank_validated.yaml").read_text(encoding="utf-8")
    d = yaml.safe_load(text)
    return d, {q["id"]: q for q in d["questions"]}


def _chunk(cid, manual):
    p = ROOT / "data/processed" / ("chunks_%s_final.jsonl" % manual)
    for line in p.read_text(encoding="utf-8").splitlines():
        c = json.loads(line)
        if c["chunk_id"] == cid:
            return c["display_text"]


def test_each_half_names_its_programme_and_keys_its_own_manual():
    _d, qs = _bank()
    pair = [qs["Q-057"], qs["Q-075"]]
    assert {q["manual_id"] for q in pair} == {"dabi_2025", "progoti"}
    for q in pair:
        assert productmatch.programmes_in(q["question_bn"]) == [PROG[q["manual_id"]]], q["id"]
        text = _chunk(q["chunk_id"], q["manual_id"])
        assert q["correct"] in text and q["correct"] in q["explanation"], q["id"]
        assert q["correct"] in q["options"] and len(set(q["options"])) == 4
    # neither offers the other's answer
    assert pair[1]["correct"] not in pair[0]["options"]
    assert pair[0]["correct"] not in pair[1]["options"]


def test_they_ship_only_as_reviewed_and_the_count_holds():
    """Each ships exactly when a person has reviewed it as it now stands --
    unreviewed when split, reviewed since db6937f (Pilot review)."""
    import os
    import quiz_recheck as qr
    os.chdir(ROOT)
    d, qs = _bank()
    shipped = {q["id"] for q in quiz_app.bank()[0]}
    state, hashes = d["meta"]["review_state"], qr.chunk_hashes()
    for qid in ("Q-057", "Q-075"):
        reviewed = qr.review_status(qs[qid], state, hashes) == "reviewed"
        assert (qid in shipped) == reviewed, qid
    assert d["meta"]["n_questions"] == len(d["questions"])


def canary():
    old = subprocess.run(["git", "show", "c45f294:quiz/bank_validated.yaml"],
                         cwd=str(ROOT), capture_output=True).stdout.decode("utf-8")
    _d, qs = _bank(old)
    q = qs["Q-057"]
    prog_answer = "আরএম"                      # আরএম
    hit = (not productmatch.programmes_in(q["question_bn"])
           and prog_answer in q["options"]
           and prog_answer in _chunk("progoti_0142", "progoti"))
    print("  canary unnamed_programme  old Q-057 offers Progoti's answer: %s  [%s]"
          % (hit, "DETECTED" if hit else "MISSED"))
    return hit


def _have(commit):
    return subprocess.run(["git", "cat-file", "-e", commit + "^{commit}"],
                          cwd=str(ROOT), capture_output=True).returncode == 0


def test_canary_fires():
    """Needs c45f294 in the history: a shallow clone, or a copy without
    .git, does not have it. Skipped there -- it cannot fire, and that is not
    a defect in the check (2026-12-10)."""
    if not _have("c45f294"):
        import pytest
        pytest.skip("c45f294 is not in this checkout's history")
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
