"""Invisible characters do not defeat a match (QA hunt 2026-11-24, BUG-16).

canon() kept ZWSP/ZWNJ/ZWJ/WJ/BOM/soft hyphen: a product name or a gold
question carrying one matched nothing -- the suspended-product guard and the
gold lookup (which arms the post-filter) missed it silently. Fixtures come
from products.csv and gold, with the invisible character inserted.
CONVENTION 3: the canary is the old canon, which keeps the character.
"""
import os
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import bnnorm  # noqa: E402
import registry  # noqa: E402

ZW = ["​", "‌", "‍", "⁠", "﻿", "­"]


def _with(text, ch):
    i = text.index(" ")
    return text[:i] + ch + text[i:]


def test_a_product_name_with_an_invisible_character_is_named():
    os.chdir(ROOT)
    reg = registry.Registry(ROOT)
    p = next(p for p in reg.products if p["status"] == "suspended"
             and " " in p["name_bn"])
    missed = [hex(ord(c)) for c in ZW
              if p["product_id"] not in [x["product_id"] for x in
                                         reg.products_named(_with(p["name_bn"], c))]]
    assert not missed, missed


def test_a_gold_question_with_an_invisible_character_is_found():
    os.chdir(ROOT)
    import app
    gold = app.gold_by_text()
    q = next(iter(gold.values()))["question_bn"]
    missed = [hex(ord(c)) for c in ZW
              if app.gold_by_text().get(app.canon(_with(q, c)).strip()) is None]
    assert not missed, missed


def _khanda_word():
    """A real word with ৎ, sliced from the corpus."""
    import json
    for line in (ROOT / "deploy/data/processed/chunks_dabi_2025_final.jsonl"
                 ).read_text(encoding="utf-8").splitlines():
        for w in json.loads(line)["display_text"].split():
            if bnnorm.KHANDA_TA in w:
                return w


def test_legacy_khanda_ta_equals_the_letter():
    """BUG-38: ত + hasant + ZWJ never equalled ৎ."""
    import bn_shared
    w = _khanda_word()
    legacy = w.replace(bnnorm.KHANDA_TA, bnnorm.KHANDA_TA_LEGACY)
    assert legacy != w
    assert bnnorm.canon(legacy) == bnnorm.canon(w)
    assert bn_shared.display_norm(legacy) == bn_shared.display_norm(w)


def test_canary_khanda_ta_fires():
    w = _khanda_word()
    legacy = w.replace(bnnorm.KHANDA_TA, bnnorm.KHANDA_TA_LEGACY)
    stripped_only = bnnorm._ZERO_WIDTH.sub("", unicodedata.normalize("NFC", legacy))
    assert stripped_only != unicodedata.normalize("NFC", w)   # the old canon


def canary():
    old = lambda s: bnnorm.strip_groups(bnnorm.fold_digits(
        unicodedata.normalize("NFC", s)))
    kept = all(c in old("a" + c + "b") for c in ZW)
    print("  canary zero_width_kept  old canon keeps all six: %s  [%s]"
          % (kept, "DETECTED" if kept else "MISSED"))
    return kept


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
