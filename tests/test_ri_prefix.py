"""A two-letter prefix does not name a product (QA hunt 2026-11-24, BUG-43).

রি of রি-ফাইন্যান্স লোন and রি-সিডিউলড লোন was a word of both names, so
"রি-এন্ট্রি ভিসা লোন" (a Progoti migration loan, quiz/bank.yaml) named both
and the answer opened with two unrelated status lines. Fixtures are sliced
from quiz/bank.yaml and productmatch.NAMED. CONVENTION 3: the canary splits
the names the old way and finds the shared prefix.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import registry  # noqa: E402
from bnnorm import canon  # noqa: E402
from productmatch import NAMED  # noqa: E402

TWO = ("refinance_loan", "rescheduled_loan")


def _re_entry():
    """'রি-এন্ট্রি ভিসা লোন', sliced from the quiz bank."""
    text = (ROOT / "quiz/bank.yaml").read_text(encoding="utf-8")
    i = text.index("রি-এন্ট্রি")
    return text[i:text.index("লোন", i) + 3]


def _name(key):
    return next(name for k, name, _a, _p in NAMED if k == key)


def test_re_entry_visa_loan_names_neither():
    os.chdir(ROOT)
    reg = registry.load(".")
    q = _re_entry() + "?"
    got = [p["product_id"] for p in reg.products_named(q)]
    assert not set(TWO) & set(got), got
    assert registry.unknown_product_name(q, reg) is None


def test_each_name_still_names_its_own_loan():
    os.chdir(ROOT)
    reg = registry.load(".")
    for key in TWO:
        got = [p["product_id"] for p in reg.products_named(_name(key) + "?")]
        assert got == [key], (key, got)


def canary():
    old = [set(registry._NAME_SPLIT.split(canon(_name(k)))) for k in TWO]
    shared = [w for w in old[0] & old[1]
              if len(w) < registry._MIN_QUALIFIER
              and w not in registry._product_words()[2]]
    hit = bool(shared)
    print("  canary ri_prefix  old split shares %s  [%s]"
          % (shared, "DETECTED" if hit else "MISSED"))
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
