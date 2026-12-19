"""Files more than one session writes: a lock, and an atomic replace.

WHY. On Streamlit Cloud every officer's session is a thread in ONE process,
and the sessions share out/: the token ledger (generate.ledger_add,
embed.ledger_add_embed), the FAQ questions' vectors (faqmatch.encode) and the
first copy of the deploy bundle (deploy_data.install). Each was a
read-modify-write or a write in place, with no lock. Increments were lost; a
reader that caught the ledger half-written saw "" -> {}, and the next write
dropped every other key, the Groq daily tally among them; a half-written FAQ
cache crashed every question until someone deleted it (QA hunt 2026-11-24,
BUG-11, BUG-14).

locked(path) -- one lock per file, held across the read and the write: a
threading lock for the sessions of one process, and an OS lock on
`path + ".lock"` so a batch run in a terminal and the app on the same
machine do not interleave either.

atomic_write_bytes / atomic_write_text(path, data) -- a temp file in the
same folder, flushed and fsynced, then os.replace: a reader sees the old file
or the new one, never half of one. Text is written as UTF-8 with LF.

Convention 1: nothing here runs on import.
"""
import contextlib
import os
import tempfile
import threading
import time
from pathlib import Path

_LOCKS = {}
_LOCKS_GUARD = threading.Lock()


def _thread_lock(path):
    key = os.path.normcase(os.path.abspath(str(path)))
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(key, threading.RLock())


@contextlib.contextmanager
def _os_lock(path):
    lp = Path(str(path) + ".lock")
    lp.parent.mkdir(parents=True, exist_ok=True)
    fh = open(lp, "a+b")
    try:
        if os.name == "nt":
            import msvcrt
            while True:
                fh.seek(0)
                try:
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(0.01)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == "nt":
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    finally:
        fh.close()


@contextlib.contextmanager
def locked(path):
    """Hold `path`'s lock: other threads and processes using locked() on the
    same path wait. Re-entrant within a thread."""
    with _thread_lock(path):
        with _os_lock(path):
            yield


def atomic_write_bytes(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp",
                               dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        # Windows refuses the replace while another handle has the target
        # open (a reader mid-read); that lasts milliseconds.
        for _ in range(100):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                time.sleep(0.01)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def atomic_write_text(path, text):
    atomic_write_bytes(path, text.encode("utf-8"))
