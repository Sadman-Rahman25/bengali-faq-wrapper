"""The examples typed into the question box reach reviewed FAQ answers
(2026-11-29).

data/faq/typing_examples.csv lists each example with the FAQ it must
reach. Checked OFFLINE with the matcher's own steps (faqmatch.best, the
threshold, faqmatch.uncovered), the question vectors read from the
matcher's cache (out/faq_match/) -- no embedding call. An example the
cache has no vector for FAILS: a new wording is checked before it ships.
Skipped only where the cache is absent (a fresh checkout), and says so.

Also: the page types exactly these, in this order, with their tags.

Runs standalone (python tests/test_typing_examples.py) or under pytest.
"""
import csv
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

CSV = ROOT / "data/faq/typing_examples.csv"


def setup_module(_m):
    os.chdir(ROOT)


def _rows():
    with CSV.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _offline(question, vecs, qs, M, by):
    """faqmatch.match with a cached vector. -> (fid, score, uncovered)"""
    import faqmatch as fm
    v = vecs.get(fm._sha(fm.query_text(question)))
    if v is None:
        return None
    sims = M @ v
    j = int(sims.argmax())
    fid = qs[j][0]
    return fid, float(sims[j]), fm.uncovered(question, by[fid])


def test_each_example_reaches_its_reviewed_answer():
    import numpy as np
    import faq
    import faqmatch as fm
    caches = list((ROOT / fm.CACHE).glob("*.npz"))
    if not caches:
        try:
            import pytest
            pytest.skip("no matcher cache (out/faq_match) on this checkout")
        except ImportError:
            print("  SKIPPED -- no matcher cache (out/faq_match)")
            return
    vecs = {}
    for c in caches:
        vecs.update(fm._load_cache(c))
    rows = faq.load()
    qs = fm.questions(rows)
    M = np.array([vecs[fm._sha(fm.query_text(t))] for _i, _l, t in qs])
    by = {r["id"]: r for r in rows}
    bad = []
    for r in _rows():
        got = _offline(r["text"], vecs, qs, M, by)
        if got is None:
            bad.append((r["text"], "no cached vector: check it first"))
            continue
        fid, score, unc = got
        if fid != r["expect"] or score < fm.THRESHOLD or unc:
            bad.append((r["text"], fid, round(score, 4), unc))
    assert not bad, bad
    # the expected answers are shown ones, in both languages' Bengali at least
    assert all(faq.approved(by[r["expect"]], "bn") for r in _rows())


def test_the_page_types_exactly_these():
    import ui_parts
    rows = _rows()
    assert len(rows) == 5
    tags = {"bangla": "example_tag_bangla", "english":
            "example_tag_english", "banglish": "example_tag"}
    for lang in ("bn", "en"):
        ex = ui_parts.typing_examples(lang)
        # every example, the interface's own language first, else in order
        own = [r for r in rows if (r["kind"] == "english") == (lang == "en")]
        rest = [r for r in rows if r not in own]
        assert [e["text"] for e in ex] == [r["text"] for r in own + rest]
        assert [e["tag"] for e in ex] == [
            ui_parts.t(tags[r["kind"]], lang) for r in own + rest]
        assert (ex[0]["lang"] == "en") == (lang == "en")


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    setup_module(None)
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("  PASS", name)
            except AssertionError as e:
                fails += 1
                print("  FAIL", name, "--", str(e)[:400])
    sys.exit(1 if fails else 0)
