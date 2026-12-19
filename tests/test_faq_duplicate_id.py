"""A draft that shares an approved row's id is never shown as reviewed (QA
hunt 2026-11-24, BUG-19).

The matcher chose among approved rows but the page re-found the row by id
across ALL rows: a draft placed above the live row, with the same id, was
shown as "the reviewed answer". Rows here are the real answers.csv with an
unapproved, edited copy of one row inserted above it. faq_check also
reports repeated ids. CONVENTION 3: the canary is the old any-row lookup.
"""
import contextlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import faq  # noqa: E402
import faq_check  # noqa: E402
import faqmatch  # noqa: E402


def _rows_with_draft():
    rows = faq.load(ROOT / "data/faq/answers.csv")
    live = faq.shown(rows)[0]
    draft = dict(live, answer_bn=live["answer_bn"] + " (draft)", status="")
    i = rows.index(live)
    return rows[:i] + [draft] + rows[i:], live, draft


@contextlib.contextmanager
def _set(obj, **kv):
    old = {k: getattr(obj, k) for k in kv}
    for k, v in kv.items():
        setattr(obj, k, v)
    try:
        yield
    finally:
        for k, v in old.items():
            setattr(obj, k, v)


def test_the_page_shows_the_approved_row():
    import app
    rows, live, draft = _rows_with_draft()

    class Ix:
        cfg = {"model": faqmatch.MODEL}
        model = None
    hit = {"id": live["id"], "score": 1.0, "lang": "bn"}
    with _set(app, faq_rows=lambda *a: rows), \
            _set(faqmatch, match=lambda *a, **k: (dict(hit), {})):
        got, _why = app.faq_match(live["question_bn"], None, Ix())
    assert got["row"]["answer_bn"] == live["answer_bn"], got["row"]["answer_bn"][-20:]


def test_faq_check_reports_a_repeated_id():
    rows, live, _d = _rows_with_draft()
    assert faq_check.duplicate_ids(rows) == [live["id"]]


def canary():
    rows, live, draft = _rows_with_draft()
    old = next(r for r in rows if r["id"] == live["id"])
    hit = old is draft
    print("  canary any_row_lookup  old lookup returns the draft: %s  [%s]"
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
