"""The secret scan finds key-shaped strings and never prints them
(secret_scan.py, 2026-11-29).

Every fake key here is built at run time from parts, so no key-shaped
literal sits in this file for the scan of tracked files to trip on.
CONVENTION 3: secret_scan.canary() must fire.
"""
import contextlib
import io
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import secret_scan as ss  # noqa: E402

BODY = "Xy7" * 12


def _fakes():
    return ["gsk" + "_" + BODY, "AI" + "za" + BODY, "csk" + "-" + BODY]


def test_each_key_shape_is_found():
    for k in _fakes():
        assert ss.scan_text("x = '" + k + "'"), k
    assert ss.scan_text("GROQ_API" + "_KEY=" + BODY)
    assert ss.scan_text("FORBIDDEN_FIGURES" + '_KEY = "' + BODY + '"')


def test_placeholders_and_names_pass():
    for line in ('GROQ_API_KEY = "paste-your-groq-key-here"',
                 "GROQ_API_KEY=qa-dummy-not-a-key",
                 'KEY_ENV = "FORBIDDEN_FIGURES_KEY"',
                 'os.environ[groq] = "from-the-environment"'):
        assert not ss.scan_text(line), line


def test_a_finding_names_the_place_never_the_value():
    d = Path(tempfile.mkdtemp(prefix="scan_"))
    try:
        f = d / "leak.py"
        f.write_text("ok = 1\nkey = '" + _fakes()[0] + "'\n", encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = ss.main([str(f)])
        assert rc == 1
        assert "leak.py:2: Groq key" in out.getvalue()
        assert BODY not in out.getvalue() and "gsk" + "_" not in out.getvalue()
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_a_staged_key_and_a_staged_env_file_fail():
    d = Path(tempfile.mkdtemp(prefix="scan_git_"))
    try:
        git = ["git", "-C", str(d)]
        subprocess.run(git + ["init", "-q"], check=True)
        (d / "a.py").write_text("k = '" + _fakes()[1] + "'\n", encoding="utf-8")
        (d / ".env").write_text("NAME=value\n", encoding="utf-8")
        subprocess.run(git + ["add", "a.py", ".env"], check=True)
        out = io.StringIO()
        import os
        cwd = os.getcwd()
        os.chdir(d)
        try:
            with contextlib.redirect_stdout(out):
                rc = ss.main(["--staged"])
        finally:
            os.chdir(cwd)
        text = out.getvalue()
        assert rc == 1, text
        assert "a.py:1: Google key" in text and ".env file is staged" in text
        assert BODY not in text and "value" not in text.split("CLEAN")[0]
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_env_files_are_recognised():
    assert ss.is_env_file(".env") and ss.is_env_file("x/.env.local")
    assert not ss.is_env_file(".env.example")
    assert not ss.is_env_file("secrets.toml.example")


def test_canary_fires():
    ok, _fired, _quiet = ss.canary()
    assert ok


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
