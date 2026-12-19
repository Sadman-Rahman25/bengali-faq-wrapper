"""No API key in a tracked file or a staged diff (2026-11-29).

Fails on anything shaped like a key: a Groq key (gsk_...), a Google key
(AIza...), a Cerebras key (csk-...), or a long random token -- letters AND
digits, 24 or more characters -- assigned to a name ending in _KEY
(GROQ_API_KEY, FORBIDDEN_FIGURES_KEY, ...). Fails too if a .env file is
tracked or staged at all; such a file is never opened.

NEVER PRINTS WHAT IT FOUND: only the file, the line and the rule. A key in
a log is a leaked key.

    python secret_scan.py             tracked files and the staged diff (gate)
    python secret_scan.py --staged    the staged diff only (pre-commit hook)
    python secret_scan.py PATH ...    these files (work not yet added)

Exit 0 clean, 1 something found, 2 the self-check failed. Convention 1:
nothing runs on import. Convention 3: canary() proves each rule fires.
"""
import re
import subprocess
import sys
from pathlib import Path

RULES = [
    ("Groq key", re.compile(r"gsk_[A-Za-z0-9]{20,}")),
    ("Google key", re.compile(r"AIza[0-9A-Za-z_\-]{30,}")),
    ("Cerebras key", re.compile(r"csk-[A-Za-z0-9]{20,}")),
    ("long random token assigned to a *_KEY name", re.compile(
        r"\b[A-Z][A-Z0-9_]*_KEY\b[\"']?\s*[:=]\s*[\"']?"
        r"(?=[A-Za-z0-9_\-.]{24,})(?=[^\"'\s]*[0-9])(?=[^\"'\s]*[A-Za-z])")),
]
MAX_BYTES = 5_000_000


def is_env_file(path):
    """.env or .env.<anything> except a .example template."""
    name = Path(path).name
    return name == ".env" or (name.startswith(".env.")
                              and not name.endswith(".example"))


def scan_text(text):
    """-> [(line number, rule)] for every rule that fires on a line."""
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        out += [(i, name) for name, rx in RULES if rx.search(line)]
    return out


def scan_file(path):
    """-> [(line, rule)]; binary and very large files are skipped."""
    p = Path(path)
    try:
        if p.stat().st_size > MAX_BYTES:
            return []
        data = p.read_bytes()
    except OSError:
        return []
    if b"\0" in data[:8192]:
        return []
    return scan_text(data.decode("utf-8", errors="ignore"))


def _git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True,
                          encoding="utf-8", errors="ignore").stdout


def tracked():
    """-> findings in every tracked file, as [(path, line, rule)]."""
    out = []
    for path in filter(None, _git("ls-files", "-z").split("\0")):
        if is_env_file(path):
            out.append((path, 0, ".env file is tracked"))
            continue
        out += [(path, i, r) for i, r in scan_file(path)]
    return out


def staged():
    """-> findings in the lines the staged diff adds."""
    out = []
    for path in filter(None, _git("diff", "--cached", "--name-only",
                                  "-z").split("\0")):
        if is_env_file(path):
            out.append((path, 0, ".env file is staged"))
    path, new = None, 0
    for line in _git("diff", "--cached", "-U0", "--no-color").splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@"):
            m = re.search(r"\+(\d+)", line)
            new = int(m.group(1)) if m else 0
        elif line.startswith("+") and path and not is_env_file(path):
            out += [(path, new, r) for _i, r in scan_text(line[1:])]
            new += 1
    return out


def canary():
    """Each rule fires on a key-shaped string built here at run time (no
    key-shaped literal sits in this file), and placeholders pass."""
    body = "Ab3" * 12
    keys = ["gsk" + "_" + body, "AI" + "za" + body, "csk" + "-" + body,
            "GROQ_API" + "_KEY = \"" + body + "\""]
    fake_ok = [bool(scan_text(k)) for k in keys]
    placeholders = ['GROQ_API_KEY = "paste-your-groq-key-here"',
                    "GEMINI_API_KEY=qa-dummy-not-a-key",
                    'KEY_ENV = "FORBIDDEN_FIGURES_KEY"']
    quiet = [not scan_text(p) for p in placeholders]
    return all(fake_ok) and all(quiet), fake_ok, quiet


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    ok, fired, quiet = canary()
    if not ok:
        print(f"SELF-CHECK FAILED -- rules fired {fired}, placeholders "
              f"passed {quiet}")
        return 2
    if argv and argv[0] != "--staged":
        found = []
        for p in argv:
            if is_env_file(p):
                found.append((p, 0, ".env file given; not opened"))
            else:
                found += [(p, i, r) for i, r in scan_file(p)]
        what = f"{len(argv)} file(s)"
    elif argv:
        found, what = staged(), "the staged diff"
    else:
        found, what = tracked() + staged(), "tracked files and the staged diff"
    for path, line, rule in found:
        print(f"  {path}:{line}: {rule}")
    print(f"secret scan: {what}: "
          + ("CLEAN" if not found else f"{len(found)} finding(s)"))
    return 1 if found else 0


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
