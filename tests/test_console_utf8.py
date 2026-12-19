"""Every command-line script writes UTF-8, redirected or not (QA hunt
2026-11-24, BUG-62).

THE DEFECT. The scripts print Bengali, and on Windows Python writes a pipe
or a redirected file in the system code page (cp1252): `python show_chunk.py
dabi_2025_0001 > x.txt` died with UnicodeEncodeError. An interactive
console was fine, so it went unnoticed; PYTHONIOENCODING=utf-8 was the
workaround.

WHAT IS CHECKED
  - every script with a __main__ block calls console.utf8_stdio() in it
    (the Streamlit pages excepted: Streamlit runs them as __main__ and they
    print nothing to a console);
  - show_chunk.py, run with the Windows defaults (no PYTHONIOENCODING, no
    PYTHONUTF8) into a pipe, exits 0 and writes Bengali as UTF-8.

CONVENTION 3. The canary runs a script that prints Bengali WITHOUT the
helper, the same way, and requires it to fail -- on Windows, where the
default is not UTF-8; elsewhere there is nothing to catch and it says so.

Runs standalone (python tests/test_console_utf8.py) or under pytest.
"""
import ast
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES = {"app.py", "quiz_app.py"}


def _windows_defaults():
    return {k: v for k, v in os.environ.items()
            if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}


def _main_blocks(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if (isinstance(node, ast.If) and isinstance(node.test, ast.Compare)
                and getattr(node.test.left, "id", None) == "__name__"):
            yield node


def test_every_script_main_calls_utf8_stdio():
    missing = []
    for p in sorted(list(ROOT.glob("*.py")) + list((ROOT / "tests").glob("*.py"))):
        if p.name in PAGES or p.name == "console.py":
            continue
        for block in _main_blocks(p):
            calls = [n.func.id for n in ast.walk(block)
                     if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
            if "utf8_stdio" not in calls:
                missing.append(p.relative_to(ROOT).as_posix())
    assert not missing, missing


def test_a_redirected_script_writes_bengali():
    r = subprocess.run([sys.executable, str(ROOT / "show_chunk.py"),
                        "dabi_2025_0001"], cwd=str(ROOT),
                       env=_windows_defaults(), capture_output=True)
    err = r.stderr.decode("utf-8", "replace").strip().splitlines()[-1:]
    assert r.returncode == 0, err
    out = r.stdout.decode("utf-8")              # raises if it is not UTF-8
    assert any("ঀ" <= ch <= "৿" for ch in out)


def canary():
    if os.name != "nt":
        print("  canary cp1252_pipe  SKIPPED -- the default here is UTF-8")
        return True
    d = Path(tempfile.mkdtemp())
    try:
        s = d / "s.py"
        s.write_text("print(chr(0x0995))\n", encoding="utf-8")
        r = subprocess.run([sys.executable, str(s)], env=_windows_defaults(),
                           capture_output=True)
    finally:
        import shutil
        shutil.rmtree(d, ignore_errors=True)
    hit = r.returncode != 0 and b"UnicodeEncodeError" in r.stderr
    print("  canary cp1252_pipe  without the helper: exit %d  [%s]"
          % (r.returncode, "DETECTED" if hit else "MISSED"))
    return hit


def test_canary_fires():
    assert canary()


def main():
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
    sys.path.insert(0, str(ROOT))
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
