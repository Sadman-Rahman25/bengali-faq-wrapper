"""A malformed quiz bank shows "quiz unavailable", not a traceback (QA hunt
2026-11-24, BUG-60).

bank_validated.yaml is hand-edited. A YAML slip raised out of render_quiz
and the tab showed a traceback; the footer, drawn after it, went too. The
broken bank is the real one with a bracket opened and never closed.
CONVENTION 3: the canary parses that text with yaml and sees it raise.
"""
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import quiz_app  # noqa: E402
import ui_strings  # noqa: E402


def _broken_text():
    """The real bank with one option list opened and never closed."""
    text = (ROOT / quiz_app.BANK).read_text(encoding="utf-8")
    return text.replace("\n  options:\n", "\n  options: [\n", 1)


def _broken_bank():
    path = Path(tempfile.mkdtemp(prefix="quiz_bad_")) / "bank_validated.yaml"
    path.write_text(_broken_text(), encoding="utf-8")
    return path


def _with(path, fn):
    real = quiz_app.BANK
    quiz_app.BANK = path
    try:
        return fn()
    finally:
        quiz_app.BANK = real


def test_a_broken_bank_is_unavailable_not_a_crash():
    path = _broken_bank()
    assert _with(path, quiz_app.bank) == ([], {})
    assert _with(path, quiz_app.bank_size) == 0
    assert _with(path, lambda: quiz_app.empty_state([])) == "quiz_bank_broken"


def test_the_good_bank_is_not_broken():
    assert not quiz_app.bank_broken()
    assert quiz_app.empty_state(quiz_app.bank()[0]) is None


def test_the_message_exists_in_both_languages():
    for key in ("quiz_bank_broken", "quiz_bank_broken_body",
                "quiz_bank_broken_body_dev"):
        assert set(ui_strings.STRINGS[key]) >= {"en", "bn"}, key


def canary():
    try:
        yaml.safe_load(_broken_text())
        hit = False
    except yaml.YAMLError:
        hit = True
    print("  canary bank_broken  the cut bank raises in yaml  [%s]"
          % ("DETECTED" if hit else "MISSED"))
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
