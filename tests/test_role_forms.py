"""A forbidden role is caught by its acronym too (QA hunt 2026-11-24, BUG-10).

G-212 forbids এলাকা ব্যবস্থাপক, G-213 শাখা ব্যবস্থাপক; an answer naming এএম or
বিএম passed metric 4 and the post-filter. Answers here are the acronym from
roles.ROLES. The field officer's two names (সিডিও / পিও) must stay unmerged.
CONVENTION 3: the canary is the old one-spelling check, which misses them.
"""
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import gold_eval as ge  # noqa: E402
import roles  # noqa: E402
from bn_shared import canon  # noqa: E402


def _armed():
    g = yaml.safe_load((ROOT / "gold/bootstrap.yaml").read_text(encoding="utf-8"))
    for q in g["questions"]:
        for lit in ((q.get("must_not_contain_literals") or [])
                    + (q.get("must_not_name_as_approver") or [])):
            row = next((r for r in roles.ROLES if canon(r[1]) == canon(lit)
                        and r[3] and "/" not in r[3]), None)
            if row:
                yield q, lit, row[3]


def test_a_forbidden_role_by_its_acronym_is_a_violation():
    cases = list(_armed())
    assert len(cases) >= 2, cases
    # G-212 forbids its role only as the approver (2026-12-17), so its
    # answer names the role approving: "<acronym> অনুমোদন করবেন".
    missed = [(q["id"], acr) for q, _lit, acr in cases
              if not ge.answer_violations(
                  q, "x " + acr + " বিল-ভাউচার অনুমোদন করবেন।", {})]
    assert not missed, missed


def test_the_field_officer_names_are_not_merged():
    fo = roles.ROLES[0]
    assert ge.role_forms(fo[1]) == [fo[1]] and ge.role_forms(fo[2]) == [fo[2]]


def canary():
    old_missed = [acr for q, lit, acr in _armed()
                  if not ge.canon_pattern(lit).search(canon(acr))]
    hit = bool(old_missed)
    print("  canary one_spelling  old check misses %s  [%s]"
          % (old_missed, "DETECTED" if hit else "MISSED"))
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
