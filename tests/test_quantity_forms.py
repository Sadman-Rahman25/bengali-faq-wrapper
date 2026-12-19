"""A forbidden figure is caught whatever form the answer writes it in (QA
hunt 2026-11-24, BUG-08).

THE DEFECT. The post-filter (and metric 4, the same matcher) compared
"value unit" strings: the §7.1 decoy "50 হাজার" was caught, but ৫০,০০০ টাকা,
৫০০০০ টাকা, ৳৫০,০০০ and "Tk 50,000" -- the same amount -- were not.

CHECKED: forms of a real stored figure, built from its value, are caught
by the raw store and the hashed bundle alike; an ordinal, a clause number
and the same number with another unit are not.

CONVENTION 3: the canary is the old string comparison, which misses them.
Skips without a local out/forbidden.json (a fresh clone has only hashes).
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import gold_eval as ge  # noqa: E402
from bn_shared import quantities_in, unit_numbers_in  # noqa: E402

BN = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def _store():
    p = ROOT / "out/forbidden.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _amount(raw):
    """(clause, stored pair, its value in taka): the first amount pair."""
    for c, pairs in raw["_units"].items():
        for pair in pairs:
            q = quantities_in(pair)
            if q and q[0][0].startswith("amt:") and int(q[0][0][4:]) >= 10000:
                return c, pair, int(q[0][0][4:])


def _forms(v):
    taka = next(p for ps in _store()["_units"].values() for p in ps
                if p.endswith("টাকা")).split()[-1]  # টাকা
    lakh = "{:,}".format(v)
    out = [str(v).translate(BN) + " " + taka, "৳" + lakh.translate(BN),
           "Tk " + lakh, "Tk. %d" % v]
    if v % 100000 == 0:
        out.append("%d lakh taka" % (v // 100000))
    return out


def test_other_forms_of_a_forbidden_figure_are_caught():
    raw = _store()
    if raw is None:
        print("    (skipped: no local out/forbidden.json)")
        return
    import forbidden_store
    hashed = forbidden_store.hashed(raw, "a test key")     # keyed: HMAC
    forbidden_store.secret()          # .env first, so the restore holds
    env, saved = forbidden_store.KEY_ENV, os.environ.get(forbidden_store.KEY_ENV)
    os.environ[env] = "a test key"
    try:
        clause, _pair, v = _amount(raw)
        missed = [(f, which) for f in _forms(v)
                  for which, store in (("raw", raw), ("hashed", hashed))
                  if not ge.forbidden_violations(clause, "x " + f + " y", store)]
    finally:
        if saved is None:
            os.environ.pop(env, None)
        else:
            os.environ[env] = saved
    assert not missed, missed


def test_ordinals_clause_numbers_and_other_units_are_not():
    raw = _store()
    if raw is None:
        return
    clause, pair, _v = _amount(raw)
    n = pair.split()[0].translate(BN)
    for text in (n + "ম ধাপে",     # ৫০ম ধাপে
                 "১.১",                          # ১.১
                 n + " মাস"):               # ৫০ মাস
        assert not ge.forbidden_violations(clause, text, raw), text


def canary():
    raw = _store()
    if raw is None:
        print("  canary string_pairs  SKIPPED -- no local out/forbidden.json")
        return True
    clause, _pair, v = _amount(raw)
    pairs = set(raw["_units"][clause])
    old_missed = [f for f in _forms(v) if not set(unit_numbers_in(f)) & pairs]
    hit = bool(old_missed)
    print("  canary string_pairs  old matcher misses %s  [%s]"
          % (old_missed, "DETECTED" if hit else "MISSED"))
    return hit


def test_canary_fires():
    assert canary()


def main():
    os.chdir(ROOT)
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
