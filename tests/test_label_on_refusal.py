"""A refusal gets no programme label (QA hunt 2026-11-24, BUG-35).

gpt-oss refuses and still cites a clause; answer_one then appended "this
information is for the Progoti programme" to "not in the manual". A normal
answer still gets its label (control). The chunk is a real Progoti chunk
whose heading names the programme. CONVENTION 3: the canary labels the
refusal directly, as answer_one used to.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import generate as G  # noqa: E402
import productmatch as pm  # noqa: E402


def _row():
    name = pm.PROGRAMME_NAMES["progoti"][0]
    p = ROOT / "deploy/data/processed/chunks_progoti_final.jsonl"
    man = {r["chunk_id"]: r for r in json.loads(
        (ROOT / "data/processed/chunk_manifest.json").read_text(
            encoding="utf-8"))["chunks"]}
    for line in p.read_text(encoding="utf-8").splitlines():
        c = json.loads(line)
        m = man.get(c["chunk_id"]) or {}
        if m.get("clause") and name in " ".join(c.get("heading_path") or []):
            c = dict(c, manual_id="progoti", clause=m["clause"], fused_score=0.9)
            return {"question_id": "T", "question_bn": "x", "chunks": [c]}, c


def _answer(reply):
    row, c = _row()
    saved = G.complete_guarded
    G.complete_guarded = lambda s, u: (
        "%s\nCITATIONS: progoti §%s" % (reply, c["clause"]),
        {"model": "stub", "finish_reason": "stop"})
    try:
        return G.answer_one(row, 0.0)[0]["answer"]
    finally:
        G.complete_guarded = saved


def test_a_refusal_gets_no_label_and_an_answer_does():
    assert _answer(G.ABSTAIN_TEXT) == G.ABSTAIN_TEXT
    assert _answer("The answer.") != "The answer."


def canary():
    row, c = _row()
    old = G.programme_label(G.ABSTAIN_TEXT, ["progoti §" + c["clause"]],
                            row["chunks"], "x")
    hit = old != G.ABSTAIN_TEXT
    print("  canary refusal_labelled  old path labels it: %s  [%s]"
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
