"""Shared files under out/: locked read-modify-write, atomic replace
(QA hunt 2026-11-24, BUG-11).

THE DEFECT. out/token_ledger.json is written by generate.ledger_add after
every Groq call and by embed.ledger_add_embed on every question -- from every
officer's session, which on Streamlit Cloud are threads of one process. Each
was an unlocked read-modify-write, written in place: concurrent adds lost
each other (640 embeddings recorded as 8), and a read that caught the file
mid-write saw "" -> {}, so the next write dropped every other key (151,000
Groq tokens became 1,000). tpd_preflight trusts this file to refuse before
the daily cap; under-counted, the app ran into Groq's 429 instead.

WHAT IS CHECKED
  - both writers, 8 threads at once, lose no increment;
  - a reader running throughout never sees a half-written ledger;
  - a second process adding at the same time loses nothing (the OS lock);
  - shared_files.atomic_write_bytes leaves no temp file behind.

CONVENTION 3. The canary runs the old read-modify-write -- unlocked, in
place -- with a barrier forcing two adds to interleave, and requires the
lost update to appear. Without it the concurrency tests could pass on a
machine where the race simply never happened to fire.

Every ledger here is in a temp dir; out/ is never touched.

Runs standalone (python tests/test_shared_files.py) or under pytest.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import embed  # noqa: E402
import generate  # noqa: E402
import shared_files  # noqa: E402


def _tmp_ledger():
    d = Path(tempfile.mkdtemp())
    return d, d / "token_ledger.json"


def test_both_writers_from_many_threads_lose_nothing():
    d, p = _tmp_ledger()
    n = 40

    def groq():
        for _ in range(n):
            generate.ledger_add("groq", "m", 5, path=p)

    def gemini():
        for _ in range(n):
            embed.ledger_add_embed("e", items=1, path=p)
    ts = [threading.Thread(target=f) for f in (groq, gemini) * 4]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    day = generate.ledger_read(p)[generate._today()]
    assert day["groq:m"] == 4 * n * 5, day
    assert day[embed.EMBED_LEDGER_KEY]["items"] == 4 * n, day


def test_a_reader_never_sees_a_half_written_ledger():
    d, p = _tmp_ledger()
    generate.ledger_add("groq", "m", 1, path=p)
    stop, bad, reads = threading.Event(), [], [0]

    def reader():
        while not stop.is_set():
            doc = generate.ledger_read(p)
            reads[0] += 1
            if not doc:
                bad.append("empty read")

    r = threading.Thread(target=reader)
    r.start()
    for _ in range(150):
        generate.ledger_add("groq", "m", 1, path=p)
    stop.set()
    r.join()
    assert reads[0] > 0 and not bad, (reads, bad[:3])
    assert not list(d.glob("*.tmp")), list(d.glob("*"))


def test_another_process_adding_at_the_same_time_loses_nothing():
    d, p = _tmp_ledger()
    n = 60
    code = ("import sys; sys.path.insert(0, %r); import generate\n"
            "for _ in range(%d): generate.ledger_add('groq', 'm', 5, path=%r)"
            % (str(ROOT), n, str(p)))
    proc = subprocess.Popen([sys.executable, "-c", code], cwd=str(ROOT))
    for _ in range(n):
        generate.ledger_add("groq", "m", 5, path=p)
    assert proc.wait(timeout=120) == 0
    assert generate.ledger_read(p)[generate._today()]["groq:m"] == 2 * n * 5


def test_an_unreadable_ledger_is_not_rewritten_from_nothing():
    d, p = _tmp_ledger()
    generate.ledger_add("groq", "m", 150_000, path=p)
    p.write_text("", encoding="utf-8")       # truncated by something else
    generate.ledger_add("groq", "m", 1_000, path=p)
    assert generate.ledger_used("groq", "m", p) == 151_000


def _old_add(p, tokens, barrier):
    """ledger_add before 2026-11-24: read, change, write in place, unlocked.
    The barrier makes both readers read before either writes."""
    doc = generate.ledger_read(p)
    barrier.wait()
    day = doc.setdefault(generate._today(), {})
    day["groq:m"] = int(day.get("groq:m", 0)) + tokens
    p.write_text(json.dumps(doc), encoding="utf-8")


def canary():
    d, p = _tmp_ledger()
    b = threading.Barrier(2)
    ts = [threading.Thread(target=_old_add, args=(p, 5000, b))
          for _ in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    got = generate.ledger_read(p)[generate._today()]["groq:m"]
    hit = got == 5000
    print("  canary unlocked_read_modify_write  two 5,000 adds -> %d  [%s]"
          % (got, "DETECTED" if hit else "MISSED"))
    return hit


def test_canary_fires():
    assert canary()


def main():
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
