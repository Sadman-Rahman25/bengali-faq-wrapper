"""A blank model reply is never shown, and never scored as an answer (QA hunt
2026-11-24, BUG-24).

THE DEFECT. complete_guarded caught a degenerate loop and a cut-off reply,
but a reply that was null, "", whitespace, or nothing but the CITATIONS
line -- stopped normally below the cap -- passed both: the officer saw an
empty answer card with no flag, logged as an answer. gold_eval then scored
that blank as answered correctly, language ok and violation-free.

WHAT IS CHECKED, with generate.complete stubbed (no provider):
  - each blank form is retried once, and the real answer is shown;
  - blank twice is the plain "try again" text (NO_ANSWER_TEXT);
  - a reply cut off during reasoning still gets the higher-limit retry
    first -- the blank guard runs after the length guard;
  - gold_eval scores a blank answer as a non-answer whose language fails.

CONVENTION 3. The canary shows a CITATIONS-only reply passing both old
guards -- the defect, run.

Runs standalone (python tests/test_blank_reply.py) or under pytest.
"""
import contextlib
import os
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import generate as G  # noqa: E402
import gold_eval as ge  # noqa: E402

BLANKS = [None, "", "  \n ", "CITATIONS: none"]
REAL = "The answer.\nCITATIONS: progoti §2.1.2"


def setup_module(_module):
    os.chdir(ROOT)


@contextlib.contextmanager
def replies(*texts):
    """complete() stubbed to return `texts` in turn. -> list of opts seen"""
    seen, queue = [], list(texts)

    def fake(system, user, **opts):
        seen.append(opts)
        t, finish = queue.pop(0)
        return t, {"model": "stub", "finish_reason": finish,
                   "prompt_tokens": 1, "output_tokens": 1}
    saved = (G.complete, dict(G._STATE))
    G.complete = fake
    G.configure("groq", "stub")
    try:
        yield seen
    finally:
        G.complete = saved[0]
        G._STATE.clear()
        G._STATE.update(saved[1])


def test_each_blank_form_is_retried_and_the_answer_shown():
    for b in BLANKS:
        with replies((b, "stop"), (REAL, "stop")) as seen:
            text, meta = G.complete_guarded("s", "u")
        assert text == REAL and meta["guard"] == ["blank"], (b, text, meta)
        assert len(seen) == 2


def test_blank_twice_is_the_plain_try_again():
    with replies(("", "stop"), ("CITATIONS: none", "stop")):
        text, meta = G.complete_guarded("s", "u")
    assert text == G.NO_ANSWER_TEXT and meta["guard_outcome"] == "no_answer"


def test_a_reply_cut_off_gets_the_higher_limit_first():
    with replies(("", "length"), (REAL, "stop")) as seen:
        text, meta = G.complete_guarded("s", "u")
    assert text == REAL and meta["guard"] == ["length"], meta
    assert seen[1] == {"max_tokens": G.LENGTH_RETRY_TOKENS}, seen


def test_gold_eval_scores_a_blank_as_a_non_answer():
    g = yaml.safe_load((ROOT / "gold/bootstrap.yaml").read_text(
        encoding="utf-8"))
    q = next(q for q in g["questions"]
             if ge.norm_answerable(q.get("answerable", "yes")) == "yes")
    for b in ("", "   ", "\n"):
        row = ge.score_one(q, {"id": q["id"], "answer": b, "citations": []},
                           {})
        assert row["answered_correctly"] is False, row
        assert ge.language_match(q, b)["script_ok"] is False


def canary():
    t = "CITATIONS: none"
    old_passes = (not G.degenerate(t)
                  and not G._cut_off({"finish_reason": "stop",
                                      "output_tokens": 1, "max_tokens": 1024})
                  and G.split_citations(t)[0].strip() == "")
    print("  canary citations_only_reply  passes the old guards and shows "
          "nothing: %s  [%s]" % (old_passes, "DETECTED" if old_passes
                                 else "MISSED"))
    return old_passes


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
