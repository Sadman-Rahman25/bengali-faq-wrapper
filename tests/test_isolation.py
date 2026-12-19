"""conftest.isolated_modules must undo a test's stubs.

The defect (QA hunt 2026-11-24, BUG-61): tests/test_deploy.py's page script
replaced generate.answer_one / check_corpus_guard / tpd_preflight on the
shared module and never restored them, so under pytest every later file saw
a stubbed 429 and a disabled corpus guard.

CONVENTION 3. The canary runs the same mutation WITHOUT the context manager
and requires it to leak -- otherwise these tests would pass whether or not
the isolation works.

Runs standalone (python tests/test_isolation.py) or under pytest.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import generate  # noqa: E402
from conftest import isolated_modules  # noqa: E402


def _stub(*a, **k):
    raise generate.ProviderError("stubbed 429 from another test")


def test_a_replaced_function_is_put_back():
    real = generate.answer_one
    with isolated_modules():
        generate.answer_one = _stub
        generate._added_by_a_test = True
    assert generate.answer_one is real
    assert not hasattr(generate, "_added_by_a_test")


def test_a_module_first_imported_inside_is_dropped():
    sys.modules.pop("show_chunk", None)
    with isolated_modules():
        import show_chunk  # noqa: F401
        assert "show_chunk" in sys.modules
    assert "show_chunk" not in sys.modules


def canary():
    """Without the context manager the stub must leak."""
    real = generate.answer_one
    generate.answer_one = _stub
    leaked = generate.answer_one is _stub
    generate.answer_one = real
    print("  canary stub_leaks_without_isolation  [%s]"
          % ("DETECTED" if leaked else "MISSED"))
    return leaked


def test_canary_fires():
    assert canary()


def main():
    fails = 0
    for fn in (test_a_replaced_function_is_put_back,
               test_a_module_first_imported_inside_is_dropped,
               test_canary_fires):
        try:
            fn()
            print("  PASS", fn.__name__)
        except AssertionError as e:
            fails += 1
            print("  FAIL", fn.__name__, e)
    print("\nPASS" if not fails else "\nFAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
