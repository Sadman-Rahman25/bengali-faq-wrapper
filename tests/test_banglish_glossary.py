"""The Health Loan in Banglish reaches retrieval (2026-11-27).

Officers type aroggo, arogya or arogga for আরোগ্য. embed.BANGLISH glosses
each, so the query BM25 sees carries the corpus's own word, and a clause
naming the loan is among the 5 the app retrieves -- where the Latin alone
reached none of them.

The Bengali word comes from the registry's name, not typed (Convention 2).

CONVENTION 3. The canary takes the three entries out of the table: the
clauses must then go unreached, so the test cannot pass on a gloss that
does nothing.

Runs standalone (python tests/test_banglish_glossary.py) or under pytest.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SPELLINGS = ("aroggo", "arogya", "arogga")
_BM = {}


def setup_module(_module):
    os.chdir(ROOT)


def _word():
    """আরোগ্য, the first word of the registry's name for the Health Loan."""
    import registry
    p = next(p for p in registry.load().products
             if p["product_id"] == "arogya_loan")
    return p["name_bn"].split()[0]


def _bm25():
    """BM25 over the corpus, built once. -> (index, ids of naming chunks)"""
    if not _BM:
        import embed
        texts = [embed.index_text(c) for c in embed.load_corpus()]
        _BM["bm"] = embed.BM25(texts)
        _BM["naming"] = {i for i, t in enumerate(texts) if _word() in t}
    return _BM["bm"], _BM["naming"]


K = 5      # the chunks the app retrieves for a question (meta "k")


def _reached(q, expand=True):
    """Does a chunk naming the Health Loan score, within BM25's top K?"""
    import embed
    bm, naming = _bm25()
    s = bm.scores(embed.expand_banglish(q) if expand else q)
    top = sorted(range(len(s)), key=lambda i: -s[i])[:K]
    return any(s[i] > 0 and i in naming for i in top)


def test_each_spelling_is_glossed():
    import embed
    for spelling in SPELLINGS:
        for q in (f"{spelling} loan ki ekhon pawa jay?", f"{spelling} rin ache?"):
            assert _word() in embed.expand_banglish(q), q


def test_retrieval_reaches_the_clauses_that_name_it():
    bm, naming = _bm25()
    assert naming, "no chunk names the Health Loan"
    for spelling in SPELLINGS:
        q = f"{spelling} rin ki ekhon pawa jay?"
        assert _reached(q), q
        assert not _reached(q, expand=False), q     # the Latin alone did not


def canary():
    import embed
    saved = {k: embed.BANGLISH.pop(k) for k in SPELLINGS}
    try:
        missed = not any(_reached(f"{s} rin ki ekhon pawa jay?")
                         for s in SPELLINGS)
    finally:
        embed.BANGLISH.update(saved)
    print("  canary banglish_glossary  without the entries the clauses go "
          "unreached: %s  [%s]" % (missed, "DETECTED" if missed else "MISSED"))
    return missed


def test_canary_fires():
    assert canary()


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
                print("  FAIL", name, "--", str(e)[:300])
    sys.exit(1 if fails else 0)
