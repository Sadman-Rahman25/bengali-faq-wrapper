"""The app's own daily token counter (generate.py's ledger, 2026-11-29).

  - a day is the UTC date: tokens spent at 23:59 UTC are yesterday's at
    00:00 UTC, and a Dhaka evening (UTC+6, after midnight there) still
    counts to the UTC day;
  - the cap stays 200,000 tokens a day for Groq.

No call leaves the machine: the clock is fixed and the ledger is a temp file.

Runs standalone (python tests/test_token_day.py) or under pytest.
"""
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import generate  # noqa: E402


def _at(instant):
    """generate.datetime with now() fixed at `instant` (an aware datetime)."""
    class Fixed(datetime):
        @classmethod
        def now(cls, tz=None):
            return instant.astimezone(tz) if tz else instant
    return Fixed


def test_the_day_turns_at_utc_midnight():
    ledger = Path(tempfile.mkdtemp()) / "ledger.json"
    real = generate.datetime
    utc = timezone.utc
    try:
        generate.datetime = _at(datetime(2026, 11, 29, 23, 59, 59, tzinfo=utc))
        generate.ledger_add("groq", "m", 150_000, path=ledger)
        assert generate.ledger_used("groq", "m", path=ledger) == 150_000
        # 05:59 in Dhaka on the 30th is still the 29th in UTC
        dhaka = timezone(timedelta(hours=6))
        generate.datetime = _at(datetime(2026, 11, 30, 5, 59, tzinfo=dhaka))
        assert generate.ledger_used("groq", "m", path=ledger) == 150_000
        generate.datetime = _at(datetime(2026, 11, 30, 0, 0, 1, tzinfo=utc))
        assert generate.ledger_used("groq", "m", path=ledger) == 0
    finally:
        generate.datetime = real


def test_the_cap_is_200k():
    assert generate.TPD_LIMIT["groq"] == 200_000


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
                print("  FAIL", name, "--", str(e)[:400])
    sys.exit(1 if fails else 0)
