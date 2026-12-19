"""A cited chunk that changed after its gold fact was quoted is reported,
even when the manifest has been rebuilt (QA hunt 2026-11-24, BUG-22).

THE DEFECT. validate_gold compared the corpus with the committed manifest,
and dedupe.py rewrites the manifest from the corpus on every rebuild, so the
two always agreed: commit f8d2e78 changed progoti_0056 and progoti_0062 and
the manifest together, gold untouched, and the check said drift=[] while 7
of the 28 chunks bootstrap.yaml cites had changed since the facts were
quoted.

WHAT IS CHECKED
  - with corpus == manifest, a chunk whose text differs from its baseline
    (gold/source_shas.json) is reported as drift, and one with no baseline
    as not baselined;
  - validate() reports exactly the cited chunks whose current text differs
    from their baseline -- no more, no fewer;
  - --accept-drift records the reviewer, makes the chunk "ok", and refuses
    without --by;
  - dedupe.py, which rebuilds the manifest, never writes the baseline.

CONVENTION 3. validate_gold's own canary (rebaselined_manifest) must fire;
it is run here, and the unit test above is the same shape on a real chunk.

Writes only to temp files.

Runs standalone (python tests/test_gold_drift.py) or under pytest.
"""
import contextlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import validate_gold as V  # noqa: E402


def setup_module(_module):
    os.chdir(ROOT)


def _env():
    corpus, heads, _missing = V.load_corpus()
    manifest, err = V.load_manifest()
    assert not err, err
    gold = yaml.safe_load((ROOT / "gold/bootstrap.yaml").read_text(
        encoding="utf-8"))
    cited = sorted({c for q in gold["questions"] for c, _r in V.source_refs(q)
                    if c and c in manifest and c in corpus})
    return corpus, heads, manifest, gold, cited


def test_a_rebuilt_manifest_no_longer_hides_drift():
    corpus, _h, manifest, _g, cited = _env()
    cid = cited[0]
    now = V.chunk_sha(corpus[cid])
    assert manifest[cid]["sha256"] == now          # the rebuilt case
    older = {cid: {"sha256": "1" * 64, "since": "test"}}
    assert V.check_manifest_drift({cid}, corpus, manifest, older)[0][1] == "drift"
    assert V.check_manifest_drift({cid}, corpus, manifest, {})[0][1] == \
        "unbaselined"
    same = {cid: {"sha256": now}}
    assert V.check_manifest_drift({cid}, corpus, manifest, same)[0][1] == "ok"


def test_validate_reports_exactly_the_changed_cited_chunks():
    corpus, heads, manifest, gold, _cited = _env()
    base = V.load_source_shas()
    rep = V.validate(gold, corpus, heads, ROOT)
    reported = {cid for cid, _d in rep["manifest_drift"]}
    cited = set()
    for q in gold["questions"]:
        cited |= {c for c, _r in V.source_refs(q) if c and not V.is_todo(c)}
        cited |= {str(f["ref"]) for f in q.get("gold_facts") or []
                  if isinstance(f, dict) and f.get("ref")
                  and not V.is_todo(str(f["ref"]))}
    expected = {c for c in cited if c in manifest and c in corpus
                and (c not in base or base[c]["sha256"]
                     != V.chunk_sha(corpus[c]))}
    assert reported == expected, (sorted(reported ^ expected))


def test_accept_drift_records_the_reviewer_and_clears_it():
    corpus, _h, manifest, _g, cited = _env()
    d = Path(tempfile.mkdtemp())
    try:
        p = d / "source_shas.json"
        p.write_text(json.dumps({"about": "t", "chunks": {
            cited[0]: {"sha256": "1" * 64, "since": "test"}}}),
            encoding="utf-8")
        V.accept_drift([cited[0]], "Pilot review", corpus, p)
        rec = json.loads(p.read_text(encoding="utf-8"))["chunks"][cited[0]]
        assert rec["accepted_by"] == "Pilot review" and rec["accepted_on"]
        base = V.load_source_shas(p)
        assert V.check_manifest_drift({cited[0]}, corpus, manifest,
                                      base)[0][1] == "ok"
        argv = ["validate_gold.py", "--accept-drift", cited[0],
                "--root", str(d)]
        old = sys.argv
        sys.argv = argv
        try:
            with contextlib.redirect_stdout(open(os.devnull, "w",
                                                 encoding="utf-8")):
                assert V.main() == 2          # no --by: refused
        finally:
            sys.argv = old
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_dedupe_never_writes_the_baseline():
    src = (ROOT / "dedupe.py").read_text(encoding="utf-8")
    assert "source_shas" not in src and "SOURCE_SHAS" not in src


def test_validate_golds_own_canary_fires():
    corpus, _h, _m, gold, _c = _env()
    with contextlib.redirect_stdout(open(os.devnull, "w", encoding="utf-8")):
        assert V.canary_selftest(gold, corpus)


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
