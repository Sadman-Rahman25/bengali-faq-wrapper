""""Insurance claim" is not the Dabi programme (QA hunt 2026-11-24, BUG-37).

The dabi pattern guarded বিমাদাবি and "বিমা দাবি" but not "দাবি নিষ্পত্তি"
(claim settlement, dabi_2025_0248), the genitive "বিমার দাবি" or
"বিমা-দাবি", so programmes_in tagged them Dabi. The settlement and joined
forms are sliced from the corpus. CONVENTION 3: the canary is the old
pattern, which tags the corpus's claim settlement.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import productmatch as pm  # noqa: E402
from bnnorm import canon  # noqa: E402

DABI = pm.PROGRAMME_NAMES["dabi"][0]
SETTLEMENT = DABI + " " + canon("নিষ্পত্তি")  # দাবি নিষ্পত্তি
JOINED = canon("বিমা") + DABI                    # বিমাদাবি
GENITIVE = canon("বিমার ") + DABI          # বিমার দাবি


def _slice(needle):
    for f in sorted((ROOT / "deploy/data/processed").glob("chunks_*_final.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            t = canon(json.loads(line).get("display_text") or "")
            i = t.find(needle)
            if i >= 0:
                return t[i:i + len(needle)]
    raise AssertionError("not in the corpus: %r" % needle)


def test_claim_forms_are_not_the_programme():
    settlement = _slice(SETTLEMENT)               # the real case, dabi_2025_0248
    hyphen = _slice(JOINED).replace(DABI, "-" + DABI)
    for t in (settlement, GENITIVE, hyphen):
        assert "dabi" not in pm.programmes_in(t), t
    assert "dabi" in pm.programmes_in(DABI + " " + canon("কর্মসূচি"))


def canary():
    old = pm.compile_pat(r"(?<!বিমা)(?<!বীমা)(?<!বিম)(?<!মৃত্যু)"  # noqa: C2 the canary IS productmatch's old dabi pattern, run to prove the test can fail
                         r"(?<!বিমা )(?<!বীমা )(?<!মৃত্যু )দাবি")
    hit = bool(old.search(_slice(SETTLEMENT)))
    print("  canary claim_settlement  old pattern tags it: %s  [%s]"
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
