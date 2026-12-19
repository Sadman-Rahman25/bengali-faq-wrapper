"""A held question stays in the bank and out of every round (2026-11-24).

Q-017 asks for a figure the manual misprints (progoti_0035). It keeps its
review and its place in the bank, flagged with `hold`, and no draw may
deal it until someone removes the flag. CONVENTION 3: the canary is
shippable() without the hold rule, which would deal it.
"""
import os
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import quiz_app  # noqa: E402
import quiz_recheck as qr  # noqa: E402


def _bank():
    os.chdir(ROOT)
    doc = yaml.safe_load((ROOT / quiz_app.BANK).read_text(encoding="utf-8"))
    return doc, qr.chunk_hashes()


def test_q017_is_held_kept_and_reviewed_but_never_dealt():
    doc, hashes = _bank()
    q = next(x for x in doc["questions"] if x["id"] == "Q-017")
    assert q.get("hold")
    assert qr.review_status(q, doc["meta"]["review_state"], hashes) == "reviewed"
    assert "Q-017" not in {x["id"] for x in quiz_app.bank()[0]}


def test_releasing_the_hold_needs_no_new_review():
    doc, hashes = _bank()
    q = next(x for x in doc["questions"] if x["id"] == "Q-017")
    free = {k: v for k, v in q.items() if k != "hold"}
    assert quiz_app.shippable([free], doc["meta"], hashes) == [free]
    assert quiz_app.shippable([q], doc["meta"], hashes) == []


def canary():
    doc, hashes = _bank()
    state = doc["meta"]["review_state"]
    old = [x["id"] for x in doc["questions"]
           if qr.review_status(x, state, hashes) == "reviewed"]
    hit = "Q-017" in old
    print("  canary quiz_hold  shippable without the hold deals Q-017: %s  [%s]"
          % (hit, "DETECTED" if hit else "MISSED"))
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
