"""A suspended product named in a live ANSWER leads with its status
(2026-11-29).

Asked about Progoti's regular savings, the model listed গতি লোন's beside
the others, as if it could be given (answer sweep X-02): the registry's
rule 1 only stated the status of products the QUESTION named. Now any
answer naming a suspended product -- Goti, Aroggo Rin, Ekkalin Sthayi
Shonchoi, Sadhin (with its own note) -- starts with that product's status
line, or its note, and no sentence in it still says the product can be
given, taken or had now.

On saved live answers (tests/fixtures/answer_sweep_sample.jsonl): each is
cleaned as the page cleans it, then run through registry.apply_rules with
its own question. No call is made.

Runs standalone (python tests/test_suspended_in_answer.py) or under pytest.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import registry  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/answer_sweep_sample.jsonl"


def setup_module(_m):
    os.chdir(ROOT)


def _lead(p, question, answer, lang):
    """What rule 1 puts first for `p`: its note, else its status line, in
    the reply's language."""
    rlang = registry.reply_lang(question, answer, lang)
    note = (p.get("status_note_" + rlang) or "").strip()
    return note or registry.status_line(p, rlang)


def _cases():
    import answer_clean as ac
    reg = registry.load(str(ROOT))
    out = []
    for ln in FIXTURE.open(encoding="utf-8"):
        a = json.loads(ln)
        text = ac.clean(a["raw"], a["lang"], a["clauses"], a["cite"])[0]
        sus = [p for p in reg.products_named(text)
               if p["status"] == "suspended"]
        if sus:
            out.append((a, text, sus))
    return reg, out


def test_the_saved_answers_hold_such_cases():
    reg, cases = _cases()
    only = [a["id"] for a, _t, sus in cases
            if not set(p["product_id"] for p in sus)
            & {p["product_id"] for p in reg.products_named(a["question"])}]
    assert len(only) >= 5, only        # named only in the answer: the bug


def test_every_such_answer_starts_with_the_status():
    reg, cases = _cases()
    bad = []
    for a, text, sus in cases:
        out, _c, meta = registry.apply_rules(a["question"], text, [], [],
                                             reg, lang=a["lang"])
        if not meta["answer_kept"]:
            continue       # the registry's own sentence: no terms listed
        leads = [_lead(p, a["question"], text, a["lang"]) for p in sus]
        if not any(out.startswith(lead) for lead in leads) \
                or not all(lead in out for lead in leads):
            bad.append((a["id"], "status does not lead", out[:120]))
        # never its terms as if it can be had now
        if registry._without_claims(out, sus, reg) != out:
            bad.append((a["id"], "says it can be had now", out[:120]))
    assert not bad, bad


def test_the_lead_is_said_once():
    reg = registry.load(str(ROOT))
    goti = next(p for p in reg.products if p["product_id"] == "goti_loan")
    line = registry.status_line(goti, "bn")
    answer = line + " " + goti["name_bn"] + "ের মেয়াদ ৪ মাস।"
    out, _c, _m = registry.apply_rules("লোনের মেয়াদ কত?", answer, [], [],
                                       reg, lang="bn")
    assert out.count(line) == 1, out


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
                print("  FAIL", name, "--", str(e)[:600])
    sys.exit(1 if fails else 0)
