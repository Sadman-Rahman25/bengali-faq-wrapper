"""quiz_build's writers keep the person-reviews of the shipped bank (QA hunt
2026-11-24, BUG-28).

THE DEFECT. --revalidate rebuilt quiz/bank_validated.yaml from quiz/bank.yaml
(older questions under the same ids) with bank.yaml's meta; --build-v3
appended and renumbered every question Q-001.. in bank order. Reviews are
keyed by id, so both left almost nothing shippable and the quiz went dark.

WHAT IS CHECKED, on temp copies of both banks: --revalidate refuses and
leaves the reviewed bank as it was; a v3 append keeps every id and review;
new ids start above every id the bank has named, retired ones included.
`generate` is a stub module: no provider can be reached.

CONVENTION 3. The canary renumbers the real bank the old way and must see
reviews lost.
"""
import contextlib
import io
import os
import random
import shutil
import sys
import tempfile
import types
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import quiz_build as qb  # noqa: E402
from quiz_recheck import chunk_hashes, review_status  # noqa: E402

BANK = ROOT / "quiz/bank_validated.yaml"


def _reviewed(doc, hashes):
    state = (doc.get("meta") or {}).get("review_state") or {}
    return sum(review_status(q, state, hashes) == "reviewed"
               for q in doc.get("questions") or [])


def _load(p):
    return yaml.safe_load(Path(p).read_text(encoding="utf-8"))


def _tmp():
    tmp = Path(tempfile.mkdtemp(prefix="quiz_build_"))
    shutil.copy(ROOT / "quiz/bank.yaml", tmp / "bank.yaml")
    shutil.copy(BANK, tmp / "bank_validated.yaml")
    return tmp


def test_revalidate_refuses_over_a_reviewed_bank():
    tmp, real = _tmp(), qb.OUT
    before = (tmp / "bank_validated.yaml").read_bytes()
    try:
        qb.OUT = tmp / "bank.yaml"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = qb.revalidate([])
        assert rc == 3, out.getvalue()
        assert "REFUSED" in out.getvalue()
        assert (tmp / "bank_validated.yaml").read_bytes() == before
    finally:
        qb.OUT = real
        shutil.rmtree(tmp, ignore_errors=True)


def test_v3_append_keeps_every_id_and_review():
    tmp, cwd = _tmp(), os.getcwd()
    (tmp / "quiz").mkdir()
    stub = types.ModuleType("generate")
    stub.check_corpus_guard = lambda *a, **k: "stub"
    stub.configure = lambda *a, **k: None
    stub.ledger_used = lambda *a, **k: 0
    stub.ProviderError = RuntimeError
    saved, real_sent = sys.modules.get("generate"), qb.SENT
    sys.modules["generate"] = stub
    try:
        hashes = chunk_hashes()
        dst = tmp / "bank_validated.yaml"
        doc = _load(dst)
        ids, n = [q["id"] for q in doc["questions"]], _reviewed(doc, hashes)
        qb.SENT = tmp / "sent.jsonl"
        args = types.SimpleNamespace(provider="stub", model="stub",
                                     max_spend=1, batch=3, seed=11)
        os.chdir(tmp)
        with contextlib.redirect_stdout(io.StringIO()):
            qb._generate_v3([], doc, dst, args, [], [], random.Random(0))
        after = _load(dst)
        assert [q["id"] for q in after["questions"]] == ids
        assert _reviewed(after, hashes) == n
    finally:
        os.chdir(cwd)
        qb.SENT = real_sent
        if saved is None:
            sys.modules.pop("generate", None)
        else:
            sys.modules["generate"] = saved
        shutil.rmtree(tmp, ignore_errors=True)


def test_new_ids_start_above_every_id_named():
    doc = {"meta": {"hand_edits": [{"id": "Q-090", "note": "retired"}]},
           "questions": [{"id": "Q-001"}, {"id": "Q-075"}]}
    assert qb.next_free_ids(doc, 2) == ["Q-091", "Q-092"]
    assert qb.next_free_ids({"questions": []}, 1) == ["Q-001"]


def canary():
    hashes = chunk_hashes()
    doc = _load(BANK)
    n = _reviewed(doc, hashes)
    for i, q in enumerate(doc["questions"], 1):     # the old renumbering
        q["id"] = "Q-%03d" % i
    lost = n - _reviewed(doc, hashes)
    print("  canary renumber  old renumbering loses %d review(s)  [%s]"
          % (lost, "DETECTED" if lost else "MISSED"))
    return lost > 0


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
