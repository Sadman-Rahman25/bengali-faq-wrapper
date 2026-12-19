"""The forbidden-figure data, raw or hashed, and the one way to read it.

WHAT IT IS. out/forbidden.json (forbidden_build.py) lists, per clause, the
figures an answer about that clause must not quote: bare values, and under
`_units` the clause's own "value unit" pairs. gold_eval.forbidden_violations
reads it for metric 4, and generate.post_filter reads it to discard a live
answer that quotes one.

WHY A HASHED COPY. The raw file holds figures from the manuals, and manual
text stays out of git (.gitignore: out/, data/processed/). So the deployed
app had no copy at all: on Streamlit Cloud the post-filter ran with an empty
list and reported "filter_fired: false", the same as a filter that checked
and found nothing (QA hunt 2026-11-24, BUG-03). The deploy bundle now carries
deploy/out/forbidden.hashed.json: the same shape, every value and pair
replaced by HMAC-SHA256(key, text). An answer's figures go through the same
HMAC before the lookup, so matching is unchanged and no figure is committed.

A KEYED HASH, NOT A SALTED ONE. These are short numbers: with a plain
sha256 and the salt beside it, anyone holding the file recovered them by
trying every number. The key (FORBIDDEN_FIGURES_KEY) lives in st.secrets on
Streamlit Cloud and in .env locally -- never in git -- so the file alone
gives nothing. The store carries an HMAC of a fixed phrase ("check"): a
missing or wrong key would otherwise match nothing and pass every answer
while looking armed.

MISSING DATA IS AN ERROR, never an empty list, and so is a hashed store the
key cannot open. problem() says why a store cannot protect an answer --
no file, no key, the wrong key, the old plain-sha256 form -- and every
caller refuses on it: the app answers nothing, gold_eval and generate
--score exit non-zero. armed_but_missing() catches the quieter case -- a
gold question armed with a clause the data does not hold. Raw figures (a
developer's machine) need no key.

Convention 1: nothing here runs on import.
"""
import hashlib
import hmac
import json
import os
from pathlib import Path

RAW = Path("out/forbidden.json")
HASHED = Path("out/forbidden.hashed.json")
ALGO = "hmac-sha256"
KEY_ENV = "FORBIDDEN_FIGURES_KEY"
_CHECK = "forbidden_store key check"
_DOTENV = []


def secret():
    """The HMAC key: the environment (the app copies st.secrets into it),
    after .env is loaded once -- which never overrides a variable already
    set. -> str or None"""
    if not _DOTENV:
        _DOTENV.append(True)
        try:
            from dotenv import load_dotenv
            load_dotenv()
        except ImportError:
            pass
    return os.environ.get(KEY_ENV) or None


def _h(k, text):
    return hmac.new(k.encode("utf-8"), str(text).encode("utf-8"),
                    hashlib.sha256).hexdigest()


def key(store, text):
    """The form `text` takes in `store`: itself, or its HMAC. Both the
    clause's lists and an answer's figures go through this. Raises without
    the key -- callers check problem() first, and must never compare on a
    guess."""
    if not (store or {}).get("_hashed"):
        return str(text)
    k = secret()
    if not k:
        raise ValueError("%s is not set" % KEY_ENV)
    return _h(k, text)


def is_hashed(store):
    return bool((store or {}).get("_hashed"))


def problem(store):
    """Why `store` cannot protect an answer, or None. -> str | None"""
    if store is None:
        return ("no forbidden-figure data (out/forbidden.json or "
                "out/forbidden.hashed.json)")
    meta = store.get("_hashed")
    if not meta:
        return None
    rebuild = ("set %s and run python deploy_data.py --forbidden" % KEY_ENV)
    if meta.get("algo") != ALGO:
        return "the forbidden-figure hashes are the old plain sha256; " + rebuild
    k = secret()
    if not k:
        return "%s is not set (st.secrets or .env)" % KEY_ENV
    if not hmac.compare_digest(_h(k, _CHECK), str(meta.get("check") or "")):
        return ("%s does not match the forbidden-figure hashes; fix the key "
                "or %s" % (KEY_ENV, rebuild.split(" and ", 1)[1]))
    return None


def hashed(raw, k):
    """The keyed copy of a raw store, under HMAC key `k`. Clause lists and
    `_units` are hashed; provenance and notes are dropped. Raises on `_roles`
    with content: the role check matches role names as patterns and cannot
    run on hashes."""
    if not k:
        raise ValueError("%s is not set" % KEY_ENV)
    if any((raw.get("_roles") or {}).values()):
        raise ValueError("forbidden.json carries _roles; the role check "
                         "cannot run on hashes -- extend forbidden_store")
    out = {"_hashed": {"algo": ALGO, "check": _h(k, _CHECK),
                       "note": "HMAC-SHA256(%s, figure); _units hold quantity "
                               "tokens; see forbidden_store.py" % KEY_ENV}}
    for c, v in raw.items():
        if not c.startswith("_"):
            out[c] = sorted(_h(k, x) for x in v)
    out["_units"] = {c: sorted(_h(k, t) for t in quantity_tokens(pairs))
                     for c, pairs in (raw.get("_units") or {}).items()}
    out["_roles"] = {}
    return out


def quantity_tokens(pairs):
    """The clause's "value unit" pairs as quantities (bn_shared.quantities_in):
    what both the raw and the hashed lookup compare (BUG-08). -> set"""
    from bn_shared import quantities_in
    return {t for p in pairs for t, _span in quantities_in(p)}


def load(root=".", raw=None, hashed_path=None):
    """The store the app and the evaluation use. -> dict, or None if missing.

    The raw file wins where it exists (a developer's machine, where
    forbidden_build.py writes it); the hashed copy otherwise (Streamlit
    Cloud, where deploy_data.install puts it)."""
    root = Path(root)
    for p in (raw or root / RAW, hashed_path or root / HASHED):
        p = Path(p)
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    return None


def armed_but_missing(question, store):
    """Clauses a gold question is armed with that `store` does not hold. A
    non-empty answer means the filter would silently pass the question."""
    return [c for c in (question or {}).get("forbidden_numbers_from_clause")
            or [] if c not in (store or {})]
