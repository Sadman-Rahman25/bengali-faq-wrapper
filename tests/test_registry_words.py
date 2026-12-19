""""When did <suspended product> stop?" gets row 8, punctuation or not (QA
hunt 2026-11-24, BUG-17).

registry._words split on spaces and the danda only, so "বন্ধ," (row 8's
reply) and "হয়েছে?" (the question) never equalled the bare words: row 8 --
"the date it stopped is not in the manual" -- fired for no suspended
product, and the model was free to invent a date. Questions here are built
from products.csv and row 8's own words. An active product must not get it.
CONVENTION 3: the canary is the old split, which keeps the comma.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import registry  # noqa: E402
from bnnorm import canon  # noqa: E402


def _setup():
    os.chdir(ROOT)
    reg = registry.Registry(ROOT)
    row8 = next(r for r in reg.not_available if r["item"] == "8")
    w = row8["bot_says_bn"].split()                 # কবে থেকে বন্ধ, ...
    return reg, (lambda name: "%s %s %s?" % (name, w[0], w[2]))


def _fires(reg, q):
    _t, _c, m = registry.apply_rules(q, "(x)", [], [], reg)
    return "4:not_available" in m["rules_fired"]


def test_every_suspended_product_gets_row_8():
    reg, ask = _setup()
    sus = [p for p in reg.products if p["status"] == "suspended"]
    missed = [p["product_id"] for p in sus if not _fires(reg, ask(p["name_bn"]))]
    assert sus and not missed, missed


def test_an_active_product_does_not():
    reg, ask = _setup()
    p = next(p for p in reg.products if p["status"] == "active")
    assert not _fires(reg, ask(p["name_bn"]))


def canary():
    reg, _ask = _setup()
    row8 = next(r for r in reg.not_available if r["item"] == "8")
    old = {w for w in canon(row8["bot_says_bn"]).replace("।", " ").split()}
    word = row8["bot_says_bn"].split()[2]           # বন্ধ,
    hit = word in old and word.rstrip(",") not in old
    print("  canary glued_comma  old split keeps %r  [%s]"
          % (word, "DETECTED" if hit else "MISSED"))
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
