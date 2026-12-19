"""No product name may match inside a longer word (QA hunt 2026-11-24, BUG-01).

THE DEFECT. products.csv's goti_loan names went through
productmatch.compile_names with no exclusion, so গতি লোন matched inside
প্রগতি লোন (and "Goti Loan" inside "Progoti loan"). A Progoti-loan question
-- gold G-202 and G-204 among them -- was answered with "গতি লোন is
suspended" in front, the product panel listed গতি লোন as suspended, and a
Progoti date question was withheld outright by not_available row 8 ("the
date it stopped is not in the manual") without the model ever being asked.
CONVENTIONS.md §2 defect #3, back through the registry's own name lists.

WHAT IS CHECKED
  - the Progoti-loan questions, in Bangla, English and Banglish, name no
    goti_loan, get no suspended notice and are not withheld by row 8;
  - গতি লোন and মেয়াদী সঞ্চয় themselves are still named (the exclusion must be
    narrow, not a boundary rule);
  - the census: no registry name (products, insurers, term updates) and no
    productmatch NAMED or ENTITIES pattern matches inside another word,
    anywhere in the deployed corpus or any stored question.

CONVENTION 3. The canary rebuilds the registry with the exclusions removed:
the census must then find গতি লোন inside প্রগতি লোন, and G-202 must name
goti_loan again -- otherwise these tests would pass on a matcher that
finds nothing at all.

Bengali fixtures are sliced from stored artefacts (gold, match_tests.csv,
the registry CSVs), never typed. Latin fixtures are typed: they have no
nukta or script ambiguity.

Runs standalone (python tests/test_registry_name_collisions.py) or under pytest.
"""
import csv
import json
import os
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import generate  # noqa: E402
import productmatch  # noqa: E402
import registry  # noqa: E402
from bnnorm import canon  # noqa: E402

# a Bengali letter or sign (not a digit), or a Latin letter
_IN_WORD = re.compile("[ঀ-৥ৰ-৿A-Za-z]")

ENGLISH = "What is the service charge on a Progoti loan?"
BANGLISH = "progoti loan er service charge koto?"


def setup_module(_module):
    os.chdir(ROOT)      # registry reads ./data/registry


def _reg():
    return registry.Registry(ROOT)


def _gold_questions(path):
    d = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return d.get("questions") or []


def _gold(gid):
    for q in _gold_questions(ROOT / "gold/bootstrap.yaml"):
        if q.get("id") == gid:
            return q["question_bn"]
    raise AssertionError("no gold " + gid)


def _row(rows, key, value):
    return next(r for r in rows if r[key] == value)


def _progoti_loan(reg):
    """'প্রগতি লোন', built from productmatch's programme name and the loan
    word of products.csv's goti_loan name -- and checked against gold."""
    loan = _row(reg.products, "product_id", "goti_loan")["name_bn"].split()[-1]
    phrase = productmatch.PROGRAMME_NAMES["progoti"][0] + " " + loan
    assert phrase in _gold("G-202") and phrase in _gold("G-204"), phrase
    return phrase


def _progoti_questions(reg):
    """Every stored Bangla question naming a Progoti loan, plus the typed
    English and Banglish ones, plus a date question for row 8."""
    phrase = _progoti_loan(reg)
    qs = [_gold("G-202"), _gold("G-204")]
    with open(ROOT / "data/faq/match_tests.csv", encoding="utf-8") as fh:
        qs += [r["query"] for r in csv.DictReader(fh) if phrase in r["query"]]
    row8 = _row(reg.not_available, "item", "8")
    when = " ".join(row8["bot_says_bn"].split()[:2])     # "কবে থেকে"
    # no trailing "?": BUG-17 (punctuation glued to words) would stop row 8
    # from firing at all, which would make this check pass vacuously
    qs.append(phrase + " " + when)
    return qs + [ENGLISH, BANGLISH]


def _named(reg, q):
    return [p["product_id"] for p in reg.products_named(q)]


def a_progoti_chunk():
    man = json.loads((ROOT / "data/processed/chunk_manifest.json")
                     .read_text(encoding="utf-8"))
    want = {r["chunk_id"]: r["clause"] for r in man["chunks"]
            if r["manual_id"] == "progoti" and r.get("clause")}
    p = ROOT / "deploy/data/processed/chunks_progoti_final.jsonl"
    for line in p.read_text(encoding="utf-8").splitlines():
        c = json.loads(line)
        if c["chunk_id"] in want:
            return dict(c, manual_id="progoti", clause=want[c["chunk_id"]],
                        fused_score=1.0)
    raise AssertionError("no progoti chunk with a clause")


# ------------------------------------------------------------------- tests

def test_progoti_loan_names_no_goti_in_three_languages():
    reg = _reg()
    bad = {q: _named(reg, q) for q in _progoti_questions(reg)
           if "goti_loan" in _named(reg, q)}
    assert not bad, "Progoti questions name goti_loan: %s" % bad


def test_progoti_answer_has_no_goti_notice_and_is_not_withheld():
    reg = _reg()
    goti_line = _row(reg.products, "product_id", "goti_loan")["status_line_bn"]
    row8 = _row(reg.not_available, "item", "8")["bot_says_bn"]
    model_says = "(মডেলের উত্তর)"
    real = generate.complete
    generate.complete = lambda system, user, **kw: (model_says, {})
    try:
        bad = {}
        for q in _progoti_questions(reg):
            rec, _m = generate.answer_one(
                {"question_id": "T", "question_bn": q,
                 "chunks": [a_progoti_chunk()]}, floor=0.0)
            a = rec["answer"]
            if goti_line in a or row8 in a or model_says not in a:
                bad[q] = a
    finally:
        generate.complete = real
    assert not bad, "Progoti answers carry a গতি লোন notice or row 8: %s" % bad


def test_product_panel_lists_no_goti_for_progoti():
    import app
    reg = _reg()
    goti = _row(reg.products, "product_id", "goti_loan")["name_bn"]
    bad = {q: app.product_rows(q)[0] for q in _progoti_questions(reg)
           if any(name == goti for name, _s in app.product_rows(q)[0])}
    assert not bad, "panel lists গতি লোন: %s" % bad


def test_the_excluded_names_still_match_on_their_own():
    reg = _reg()
    for pid in ("goti_loan", "term_savings"):
        row = _row(reg.products, "product_id", pid)
        for col in ("name_bn", "name_en", "name_banglish"):
            if row[col]:
                assert pid in _named(reg, row[col] + "?"), (pid, row[col])
    with open(ROOT / "data/faq/match_tests.csv", encoding="utf-8") as fh:
        latin = [r["query"] for r in csv.DictReader(fh)
                 if r["query"].lower().startswith("goti loan")]
    assert latin and all("goti_loan" in _named(reg, q) for q in latin), latin
    # and row 8 still fires for the product it is about
    row8 = _row(reg.not_available, "item", "8")["bot_says_bn"]
    q = (_row(reg.products, "product_id", "goti_loan")["name_bn"] + " "
         + " ".join(row8.split()[:2]))
    assert reg.withheld_for(q, [{"clause": "1.1.2", "manual_id": "progoti"}])


def _texts():
    out = []
    for f in sorted((ROOT / "deploy/data/processed").glob("chunks_*_final.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            c = json.loads(line)
            out.append((c["chunk_id"], c.get("display_text") or c["text"]))
    for f in sorted((ROOT / "gold").glob("*.yaml")):
        for q in _gold_questions(f):
            if q.get("question_bn"):
                out.append(("%s:%s" % (f.name, q.get("id")), q["question_bn"]))
            for v in q.get("question_variants") or []:
                out.append(("%s:%s:variant" % (f.name, q.get("id")), str(v)))
    for f, cols in (("data/faq/answers.csv", ("question_bn", "question_en")),
                    ("data/faq/match_tests.csv", ("query",)),
                    ("data/faq/faq_tests.csv", ("question_bn",))):
        with open(ROOT / f, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                out += [(f, r[c]) for c in cols if r.get(c)]
    bank = yaml.safe_load((ROOT / "quiz/bank_validated.yaml")
                          .read_text(encoding="utf-8"))
    for q in bank["questions"]:
        out += [("quiz:" + q["id"], q[k]) for k in ("question", "question_en")
                if q.get(k)]
    return out


def _patterns(reg):
    rxs = [("products.csv:" + p["product_id"], p["_rx"]) for p in reg.products]
    rxs += [("insurers.csv:" + i["insurer_id"], i["_rx"]) for i in reg.insurers]
    rxs += [("term_updates.csv:" + t["old_term"], t["_rx"])
            for t in reg.term_updates]
    rxs += [("NAMED:" + k, rx) for k, _n, _a, rx in productmatch._NAMED_RX]
    rxs += [("ENTITIES:" + e[0], productmatch.compile_pat(e[4]))
            for e in productmatch.ENTITIES]
    return [(n, rx) for n, rx in rxs if rx is not None]


def census(reg, texts):
    """{pattern: [(source, context)]} for every match that starts inside a
    word -- the character before it is a letter of either script."""
    hits = {}
    pats = _patterns(reg)
    for src, text in texts:
        t = canon(text)
        for name, rx in pats:
            for m in rx.finditer(t):
                if m.start() and _IN_WORD.match(t[m.start() - 1]):
                    hits.setdefault(name, []).append(
                        (src, t[max(0, m.start() - 8):m.end() + 4]))
    return hits


def test_no_product_name_matches_inside_another_word():
    hits = census(_reg(), _texts())
    assert not hits, "\n".join("%s: %d, e.g. %s" % (k, len(v), v[:2])
                               for k, v in hits.items())


def canary():
    """The exclusions removed: the defect must come back, and be seen."""
    saved = productmatch._EXCLUSIONS
    productmatch._EXCLUSIONS = {}
    try:
        reg = _reg()
        phrase = _progoti_loan(reg)
        named = "goti_loan" in _named(reg, _gold("G-202"))
        seen = any(phrase in ctx for _src, ctx in
                   census(reg, _texts()).get("products.csv:goti_loan", []))
    finally:
        productmatch._EXCLUSIONS = saved
    hit = named and seen
    print("  canary goti_inside_progoti  G-202 names goti=%s census saw it=%s"
          "  [%s]" % (named, seen, "DETECTED" if hit else "MISSED"))
    return hit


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
