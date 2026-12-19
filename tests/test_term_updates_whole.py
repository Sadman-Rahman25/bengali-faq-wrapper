"""A term_updates old term is matched whole, never by its slash fragments.

REGRESSION of the BUG-18 fix (2026-11-24): compile_names split every name on
"/", so the single old term "শাখা/এলাকা ব্যবস্থাপক-প্রগতি/এডিসি" matched plain
শাখা ব্যবস্থাপক and এডিসি -- quiz_recheck dropped 16 good questions, and the
registry's term replacement would have rewritten those words in answers.
Only " / " (spaced) separates two names. Also guards the quiz: the recheck
report must drop nothing from the shipped bank.
CONVENTION 3: the canary splits on any slash, as the regression did.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import productmatch  # noqa: E402
import registry  # noqa: E402
from bnnorm import canon  # noqa: E402


def _slashed_terms():
    os.chdir(ROOT)
    return [t for t in registry.Registry(ROOT).term_updates
            if "/" in t["old_term"] and " / " not in t["old_term"]]


def test_an_old_term_matches_whole_and_not_by_fragment():
    terms = _slashed_terms()
    assert terms, "no slashed old term to test"
    for t in terms:
        assert t["_rx"].search(canon(t["old_term"]))
        for frag in t["old_term"].split("/"):
            assert not t["_rx"].search(canon(frag.strip())), (t["old_term"], frag)


def test_the_recheck_drops_nothing_from_the_shipped_bank():
    r = subprocess.run([sys.executable, "quiz_recheck.py"], cwd=str(ROOT),
                       capture_output=True, text=True, encoding="utf-8")
    m = re.search(r"questions after: \d+\s+\((\d+) dropped\)", r.stdout)
    assert m and m.group(1) == "0", r.stdout[-600:]


def canary():
    t = _slashed_terms()[0]
    frag = t["old_term"].split("/")[0].strip()
    old = productmatch.compile_names(t["old_term"].split("/"))
    hit = bool(old.search(canon(frag)))
    print("  canary any_slash_split  matches the fragment %r: %s  [%s]"
          % (frag, hit, "DETECTED" if hit else "MISSED"))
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
                print("  FAIL", name, "--", str(e)[:300])
    sys.exit(1 if fails else 0)
