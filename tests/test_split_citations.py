"""The CITATIONS line is parsed off however markdown wraps it (QA hunt
2026-11-24, BUG-34).

"**CITATIONS:**", a backticked line, a "- CITATIONS:" bullet left a stray
"**", "`" or "-" in the answer and glued it to the first citation;
"CITATIONS :" was not recognised at all.
CONVENTION 3: the canary is the old marker test, which misses the bold form.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import generate as G  # noqa: E402

CITE = "dabi_2025 §1.1"
FORMS = ["**CITATIONS:** %s", "`CITATIONS: %s`", "- CITATIONS: %s",
         "CITATIONS : %s", "> **CITATIONS**: %s", "CITATIONS: %s"]


def test_every_wrapped_form_parses_clean():
    for f in FORMS:
        ans, cites = G.split_citations("The answer.\n" + f % CITE)
        assert ans == "The answer." and cites == [CITE], (f, ans, cites)


def test_prose_before_the_marker_and_none_items():
    assert G.split_citations("Ask which one? CITATIONS: none") == \
        ("Ask which one?", [])
    assert G.split_citations("x\nCITATIONS: %s; none" % CITE)[1] == [CITE]


def canary():
    line = FORMS[0] % CITE
    hit = not line.strip().upper().startswith("CITATIONS:")   # the old test
    print("  canary bold_marker  old test misses %r: %s  [%s]"
          % (line, hit, "DETECTED" if hit else "MISSED"))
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
