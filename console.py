"""UTF-8 output for every command-line script.

Called first in each script's `if __name__ == "__main__":` block. On Windows
Python writes to a pipe or a redirected file in the system code page
(cp1252 here), and these scripts print Bengali: `python show_chunk.py
dabi_2025_0001 > x.txt` died with UnicodeEncodeError, as did anything piped
through `more` (QA hunt 2026-11-24, BUG-62). An interactive console was
fine, which is why it went unnoticed; PYTHONIOENCODING=utf-8 was the
workaround. tests/test_console_utf8.py checks every script calls this.

Convention 1: nothing here runs on import.
"""
import sys


def utf8_stdio():
    """Make stdout and stderr write UTF-8, whatever the platform default."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass            # not a reconfigurable text stream (a test capture)
