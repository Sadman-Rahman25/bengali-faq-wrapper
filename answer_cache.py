"""Live answers, kept for 7 days and given again (2026-11-29).

On Groq's free tier a day holds about 45 answers. The same question asked
again -- by another officer, or after a reload -- is answered from here,
with no call: keyed by the question, normalised (spacing, punctuation,
digit forms and zero-width marks do not make a new question), and the
interface language (a Banglish question is answered in it).

ONLY A MODEL'S ANSWER IS KEPT. Never a "paused" (limit) or error result,
never an infrastructure card, never a reviewed FAQ answer: those are
decided fresh each time, and an FAQ edit must show at once.

`version` voids an entry when what made the answer changes -- the prompt,
the model, the index, the registry (app._cache_version) -- so a stale rule
is not served for a week.

One JSON file per question under out/answer_cache/ (BFA_ANSWER_CACHE_DIR
moves it: the tests give each test its own), written whole and then
swapped in (os.replace), so two sessions never read half an entry. Local
disk is enough on Streamlit Cloud: the cache simply starts empty after a
restart, like the token count."""
import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path

from bn_shared import canon

DIR = Path("out/answer_cache")
TTL_S = 7 * 24 * 3600
_PUNCT = re.compile(r"[?？!।॥.,;:'\"“”‘’()\[\]{}\-–—/]+")


def _dir():
    """Read at each use, so a test (or a second app) can point it elsewhere."""
    return Path(os.environ.get("BFA_ANSWER_CACHE_DIR") or DIR)


def key(question, lang):
    """The question as the cache reads it, with its interface language."""
    q = _PUNCT.sub(" ", canon(question or "").lower())
    return f"{lang}|{' '.join(q.split())}"


def _path(question, lang):
    k = key(question, lang)
    return _dir() / (hashlib.sha256(k.encode("utf-8")).hexdigest()[:32]
                     + ".json")


def cacheable(result):
    """A model's own answer, and nothing else."""
    r = result or {}
    return bool(r.get("answer") and (r.get("meta") or {}).get("model")
                and not (r.get("error") or r.get("limit") or r.get("infra")
                         or r.get("unprotected") or r.get("faq")))


def get(question, lang, version, now=None):
    """-> the saved result, or None (none saved, expired, another version,
    or unreadable -- a bad entry is a miss, never an error)."""
    p = _path(question, lang)
    now = time.time() if now is None else now
    try:
        entry = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if (entry.get("key") != key(question, lang)
            or entry.get("version") != version
            or now - entry.get("saved", 0) > TTL_S):
        return None
    return dict(entry["result"], cached=entry["saved"])


def put(question, lang, version, result, now=None):
    """Save `result` if it is a model's answer. -> bool. Expired entries
    are swept on the way."""
    if not cacheable(result):
        return False
    now = time.time() if now is None else now
    _dir().mkdir(parents=True, exist_ok=True)
    entry = {"key": key(question, lang), "version": version, "saved": now,
             "result": result}
    fd, tmp = tempfile.mkstemp(dir=_dir(), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(entry, fh, ensure_ascii=False, default=str)
        os.replace(tmp, _path(question, lang))
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False
    sweep(now)
    return True


def sweep(now=None):
    """Delete entries older than TTL_S. -> how many"""
    now = time.time() if now is None else now
    gone = 0
    for p in _dir().glob("*.json") if _dir().exists() else ():
        try:
            if now - json.loads(p.read_text(encoding="utf-8")).get(
                    "saved", 0) > TTL_S:
                p.unlink()
                gone += 1
        except (OSError, ValueError):
            continue
    return gone
