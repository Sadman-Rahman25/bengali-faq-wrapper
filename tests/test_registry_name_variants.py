"""Hyphen, space and spelling variants of a product name must match
(QA hunt 2026-11-24, BUG-02).

THE DEFECT. productmatch.compile_names matched a registry name's hyphen
literally, and the registry knew each product by three names only. So
"রিফাইন্যান্স লোন কাদের দেওয়া হয়?" and "রিশিডিউল লোন কারা পায়?" -- both
verbatim in data/faq/match_tests.csv -- named no product, the short-name path
could not resolve the solid word either, and rule 6 replied "এই নামে কোনো
প্রোডাক্ট ম্যানুয়ালে নেই" about products the manual describes. The same for
মানিপ্লান্ট সঞ্চয় and ছায়াসঞ্চয় বিমা.

WHAT IS CHECKED
  - every registry name and alias, written solid, spaced or hyphenated
    between its parts, names its product;
  - every alias is a spelling the deployed manuals or a stored question
    actually uses -- an alias nobody writes is a guess;
  - a hyphenated name's first part written solid, with its head noun
    (মানিপ্লান্ট সঞ্চয়, ছায়াসঞ্চয় বিমা, রিফাইন্যান্স লোন), is named and not
    refused;
  - no stored question (gold, FAQ, match and FAQ tests) in which
    productmatch finds a registry product is missed by the registry or
    refused as an unknown product.

CONVENTION 3. The canary rebuilds the old compile_names -- hyphen literal,
spaces only -- and requires it to miss the stored "রিফাইন্যান্স লোন…"
question that the current one names.

Bengali fixtures come from the registry CSV, the corpus and stored
questions, never typed.

Runs standalone (python tests/test_registry_name_variants.py) or under pytest.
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
import productmatch  # noqa: E402
import registry  # noqa: E402
from bnnorm import canon  # noqa: E402

_PARTS = re.compile(r"[\s\-+]+")


def setup_module(_module):
    os.chdir(ROOT)


def _reg():
    return registry.Registry(ROOT)


def _names(p):
    return [n for n in (p["name_bn"], p["name_en"], p["name_banglish"]) if n] \
        + registry.aliases(p)


def _named(reg, q):
    return [p["product_id"] for p in reg.products_named(q)]


def _stored_questions():
    qs = []
    for f in sorted((ROOT / "gold").glob("*.yaml")):
        d = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        for q in d.get("questions") or []:
            qs.append(q["question_bn"])
            qs += [str(v) for v in q.get("question_variants") or []]
    for f, cols in (("data/faq/answers.csv", ("question_bn", "question_en")),
                    ("data/faq/match_tests.csv", ("query",)),
                    ("data/faq/faq_tests.csv", ("question_bn",)),
                    # the sweep's English and Banglish rewordings are stored
                    # questions too (the 18-month loan's Latin aliases,
                    # 2026-12-17, come from M-005 and M-006)
                    ("data/eval/sweep_questions.csv",
                     ("bn", "banglish", "en"))):
        with open(ROOT / f, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                qs += [r[c] for c in cols if r.get(c)]
    return sorted(set(qs))


def _corpus():
    out = []
    for f in sorted((ROOT / "deploy/data/processed").glob("chunks_*_final.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            c = json.loads(line)
            out.append(canon(c.get("display_text") or c["text"]))
    return out


def test_every_name_matches_solid_spaced_or_hyphenated():
    reg = _reg()
    bad = []
    for p in reg.products:
        for n in _names(p):
            parts = [x for x in _PARTS.split(n) if x]
            if len(parts) < 2:
                continue
            for v in {"".join(parts), " ".join(parts), "-".join(parts)}:
                if p["product_id"] not in _named(reg, v + "?"):
                    bad.append((p["product_id"], v))
    assert not bad, "variants not named: %s" % bad


def test_every_alias_is_a_spelling_someone_uses():
    reg = _reg()
    texts = _corpus() + [canon(q) for q in _stored_questions()]
    unused = []
    for p in reg.products:
        for a in registry.aliases(p):
            rx = productmatch.compile_names([a])
            if not any(rx.search(t) for t in texts):
                unused.append((p["product_id"], a))
    assert reg.products and any(registry.aliases(p) for p in reg.products)
    assert not unused, "aliases no manual or stored question uses: %s" % unused


def _solid_short(p):
    """'মানিপ্লান্ট সঞ্চয়' from 'মানি-প্লান্ট সঞ্চয় প্রকল্প': the hyphenated
    first part written solid, then the name's first head noun."""
    words = p["name_bn"].split()
    heads = [w for w in words[1:] if canon(w) in {canon(h) for h in registry._HEAD}]
    if "-" not in words[0].strip("-") or not heads:
        return None
    return words[0].replace("-", "") + " " + heads[0]


def test_solid_short_names_are_named_and_not_refused():
    reg = _reg()
    cases = [(p["product_id"], _solid_short(p)) for p in reg.products
             if _solid_short(p)]
    assert len(cases) >= 3, cases
    bad = []
    for pid, q in cases:
        q += "?"
        _t, _c, meta = registry.apply_rules(q, "(মডেলের উত্তর)", [], [], reg)
        if (pid not in _named(reg, q)
                or registry.unknown_product_name(q, reg)
                or any(r.startswith("6:") for r in meta["rules_fired"])):
            bad.append((pid, q, meta["rules_fired"]))
    assert not bad, "solid short names missed or refused: %s" % bad


def test_no_stored_question_naming_a_product_is_missed_or_refused():
    reg = _reg()
    ids = {p["product_id"] for p in reg.products}
    missed, refused = [], []
    for q in _stored_questions():
        pm = [k for k in productmatch.products_in(q) if k in ids]
        if not pm:
            continue
        lost = [k for k in pm if k not in _named(reg, q)]
        if lost:
            missed.append((q, lost))
        if registry.unknown_product_name(q, reg):
            refused.append(q)
    assert not missed, "registry misses products productmatch finds: %s" % missed
    assert not refused, "real products refused as unknown: %s" % refused


def _latin_variants(p):
    """Each '/'-half of the Latin names, and each with its loan/rin swapped."""
    out = set()
    for col in ("name_en", "name_banglish"):
        for half in (p[col] or "").split("/"):
            half = half.strip()
            if not half:
                continue
            out.add(half)
            words = half.split()
            if words[-1].lower() in ("loan", "rin"):
                swap = "Rin" if words[-1].lower() == "loan" else "Loan"
                out.add(" ".join(words[:-1] + [swap]))
    return out


def test_latin_names_and_halves_name_the_product():
    """BUG-18: 'Health Loan / Medical Treatment Loan' was one literal, and
    'goti rin' did not name Goti Loan -- suspended products asked about in
    English or Banglish got no notice."""
    reg = _reg()
    bad = [(p["product_id"], v) for p in reg.products
           for v in _latin_variants(p)
           if p["product_id"] not in _named(reg, v.lower() + " ki?")]
    assert not bad, bad


def test_the_health_loan_by_the_spellings_officers_type():
    """2026-11-27: aroggo loan, aroggo rin, arogya and arogga all name the
    Health Loan (so its suspension shows), and its FAQ answer covers them."""
    import faq
    import faqmatch
    reg = _reg()
    row = next(r for r in faq.shown(faq.load())
               if "arogya_loan" in _named(reg, r["question_bn"]))
    for name in ("aroggo loan", "aroggo rin", "arogya", "arogga"):
        for q in (name + " ki ekhon pawa jay?", name + " ache?"):
            assert "arogya_loan" in _named(reg, q), q
            assert not faqmatch.uncovered(q, row), (q, faqmatch.uncovered(q, row))


def test_canary_latin_fires():
    reg = _reg()
    p = next(p for p in reg.products if "/" in (p["name_en"] or ""))
    half = p["name_en"].split("/")[1].strip()
    old = _old_compile_names([p["name_en"]])
    missed = not old.search(canon(half))
    print("  canary slashed_name  old compile misses %r: %s  [%s]"
          % (half, missed, "DETECTED" if missed else "MISSED"))
    assert missed


def _old_compile_names(names):
    """compile_names before 2026-11-24: hyphen literal, spaces only."""
    parts = ["\\s+".join(re.escape(w) for w in canon(n).split())
             for n in sorted({n.strip() for n in names if n and n.strip()},
                             key=len, reverse=True)]
    return re.compile("|".join(parts), re.IGNORECASE) if parts else None


def canary():
    reg = _reg()
    p = next(p for p in reg.products if p["product_id"] == "refinance_loan")
    solid = canon(p["name_bn"].split()[0].replace("-", ""))
    stored = [q for q in _stored_questions() if solid in canon(q)]
    old = _old_compile_names(_names(p))
    old_missed = bool(stored) and not any(old.search(canon(q)) for q in stored)
    now_named = bool(stored) and all("refinance_loan" in _named(reg, q)
                                     for q in stored)
    hit = old_missed and now_named
    print("  canary hyphen_literal  stored=%d old_missed=%s now_named=%s  [%s]"
          % (len(stored), old_missed, now_named,
             "DETECTED" if hit else "MISSED"))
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
                print("  FAIL", name, "--", str(e)[:400])
    print("\nPASS" if not fails else "\nFAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
