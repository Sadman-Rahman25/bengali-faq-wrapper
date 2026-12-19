"""A citation is right only if it names the manual and the clause (QA hunt
2026-11-24, BUG-09).

THE DEFECT. gold_eval.cite_ok, app.cite_match (the page's CITED badges) and
generate.cited_chunks all tested "either string inside the other". Against
real must_cite values, "dabi_2025" with no clause, "dabi_2025 §", "§3.9.6"
with no manual, "progoti §2.1" (the parent), "§1.10" for §1.1 and even "p"
scored as the right citation; on the page a bare manual id badged every
chunk of that manual and was never shown as an orphan.

WHAT IS CHECKED, from a real must_cite value:
  - each of those wrong shapes is rejected;
  - the right citation is accepted however it is written -- Bengali digits,
    spacing, case, a sub-clause, a twin under mode "any" -- and an expected
    citation with no clause (the livestock manual has none) is covered by
    any citation of that manual;
  - the page and generate.cited_chunks agree with the metric: a bare manual
    id badges nothing and is an orphan.

CONVENTION 3. The canary runs the old substring test and requires it to
accept the bare manual id.

Runs standalone (python tests/test_citation_matching.py) or under pytest.
"""
import os
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import gold_eval as ge  # noqa: E402

_BN = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def setup_module(_module):
    os.chdir(ROOT)


def _a_real_cite():
    """The first must_cite in gold with a three-part clause."""
    g = yaml.safe_load((ROOT / "gold/bootstrap.yaml").read_text(
        encoding="utf-8"))
    for q in g["questions"]:
        for c in q.get("must_cite") or []:
            m, cl = ge.parse_cite(c)
            if m and cl.count(".") == 2:
                return c, m, cl
    raise AssertionError("no three-part must_cite in gold")


def test_wrong_shapes_are_rejected():
    e, m, cl = _a_real_cite()                    # e.g. "progoti §2.1.2"
    parent = cl.rsplit(".", 1)[0]
    wrong = [m, m + " §", "§" + cl, "%s §%s" % (m, parent),
             "%s §%s" % (m, cl.split(".")[0]), "%s §%s0" % (m, cl), m[0]]
    accepted = [w for w in wrong if ge.cite_ok([e], [w])]
    assert not accepted, accepted


def test_the_right_citation_is_accepted_however_written():
    e, m, cl = _a_real_cite()
    right = [e, "%s §%s" % (m.upper(), cl), "%s  §  %s" % (m, cl),
             "%s §%s" % (m, cl.translate(_BN)), "%s §%s(ক)" % (m, cl),
             "**%s §%s**" % (m, cl)]
    rejected = [r for r in right if not ge.cite_ok([e], [r])]
    assert not rejected, rejected
    other = "dabi_2025" if m != "dabi2025" else "progoti"
    assert ge.cite_ok([e, "%s §%s" % (other, cl)], [e], mode="any")
    assert not ge.cite_ok([e, "%s §%s" % (other, cl)], [e], mode="all")


def test_an_expected_manual_without_a_clause():
    assert ge.cite_ok(["livestock_grow_2026"], ["livestock_grow_2026"])
    assert ge.cite_ok(["livestock_grow_2026"], ["livestock_grow_2026 §3"])
    assert not ge.cite_ok(["livestock_grow_2026"], ["dabi_2025 §3"])


def test_the_page_and_generate_agree_with_the_metric():
    import app
    import generate
    e, m, cl = _a_real_cite()
    manual_id = e.split("§")[0].strip()
    chunks = [{"chunk_id": "a", "manual_id": manual_id, "clause": cl},
              {"chunk_id": "b", "manual_id": manual_id, "clause": "9.9.9"}]
    by_chunk, orphans = app.cite_match([manual_id], chunks)
    assert by_chunk == {} and orphans == [manual_id], (by_chunk, orphans)
    by_chunk, orphans = app.cite_match([e], chunks)
    assert list(by_chunk) == ["a"] and orphans == []
    assert [c["chunk_id"] for c in generate.cited_chunks([e], chunks)] == ["a"]
    assert generate.cited_chunks([manual_id], chunks) == []


def canary():
    e, _m, _cl = _a_real_cite()
    bare = e.split("§")[0].strip()              # the manual id alone
    old = ge.norm_cite(bare) in ge.norm_cite(e)       # the old two-way test
    print("  canary substring_citation  old test accepts the bare manual "
          "id: %s  [%s]"
          % (old, "DETECTED" if old else "MISSED"))
    return old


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
