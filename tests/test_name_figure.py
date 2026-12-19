"""A figure inside a product's name is not a figure asked for (QA hunt
2026-11-24, BUG-46).

"১৮ মাস মেয়াদি লোন কি পাওয়া যায়?" asks only whether the loan is offered,
but its ১৮ made asks_beyond_status() true, so the abstention followed the
status line. The name comes from products.csv; the rest is \\u escapes.
CONVENTION 3: the canary is the old check, which reads any digit.
"""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import registry  # noqa: E402
from bnnorm import canon  # noqa: E402

AVAILABLE = " কি পাওয়া যায়?"
GENITIVE = "ের"          # -er
THOUSAND = " হাজার টাকা"


def _reg():
    os.chdir(ROOT)
    return registry.load(".")


def _digit_named(reg):
    return [p for p in reg.products if re.search("[0-9০-৯]", p["name_bn"])]


def _short(p):
    """'১৮ মাস মেয়াদি লোন' -> '১৮ মাসের লোন'."""
    t = p["name_bn"].split()
    return "%s %s%s %s" % (t[0], t[1], GENITIVE, t[-1])


def test_availability_by_full_name_does_not_ask_a_figure():
    reg = _reg()
    ps = _digit_named(reg)
    assert ps
    asked = [p["product_id"] for p in ps
             if registry.asks_beyond_status(p["name_bn"] + AVAILABLE, reg)]
    assert not asked, asked


def test_availability_by_short_name_does_not_ask_a_figure():
    reg = _reg()
    for p in _digit_named(reg):
        q = _short(p) + AVAILABLE
        assert p in reg.products_named(q), q
        assert not registry.asks_beyond_status(q, reg), q


def test_a_second_figure_still_asks():
    reg = _reg()
    for p in _digit_named(reg):
        fig = p["name_bn"].split()[0]
        q = _short(p) + " " + fig + THOUSAND + AVAILABLE
        assert registry.asks_beyond_status(q, reg), q


def canary():
    reg = _reg()
    p = _digit_named(reg)[0]
    q = canon(p["name_bn"] + AVAILABLE)
    old = bool(registry._ASK_BEYOND.search(q)) or bool(registry.NUM_RX.search(q))
    print("  canary name_figure  old check asks a figure: %s  [%s]"
          % (old, "DETECTED" if old else "MISSED"))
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
