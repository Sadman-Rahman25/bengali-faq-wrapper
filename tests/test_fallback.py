"""When Groq refuses for its rate or its day's quota (2026-11-29).

The Gemini fallback is OFF unless BFA_GEMINI_FALLBACK=1: off, a Groq limit
shows the paused sentence at once. Switched on:

  - Groq 429 (or the token ledger saying today's budget is spent): the same
    question goes to Gemini (app.FALLBACK_MODELS, in order; a model the key
    cannot list is skipped) and its answer is shown, the switch recorded in
    the meta row;
  - Gemini refusing too, or no GEMINI_API_KEY: one plain sentence in both
    languages -- "Live answers are paused for now; checked FAQ answers still
    work" -- never the provider's words;
  - any other Groq failure (a 500): the error card, and no fallback.

THE WRAPPER VERSION: the router's choice is fixed (tests/wrapper_page.py)
and Gemini's reply is the extractor's JSON, so the extraction call, its
checks, the fallback and the page run as they do live.

SIMULATED, NO CALL: the backends themselves are replaced -- Groq's raises
its real 429 text, Gemini's answers or raises per case -- so answer_one,
complete(), the fallback and the page all run as they do live. Through
Streamlit's AppTest on the real page.

Runs standalone (python tests/test_fallback.py) or under pytest.
"""
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

GROQ_429 = ("every model failed; tried [{'model': 'openai/gpt-oss-120b', "
            "'status': 429, 'error': 'RateLimitError', 'detail': \"Error "
            "code: 429 - {'error': {'message': 'Rate limit reached for model "
            "on tokens per day (TPD)', 'code': 'rate_limit_exceeded'}}\"}]")
GEMINI_429 = ("every model failed; tried [{'model': 'm', 'status': 429, "
              "'error': 'ClientError', 'detail': '429 RESOURCE_EXHAUSTED'}]")
GEMINI_504 = ("every model failed; tried [{'model': 'gemini-3.5-flash', "
              "'status': 504, 'error': 'ServerError', 'detail': '504 "
              "DEADLINE_EXCEEDED.'}]")
GROQ_500 = ("every model failed; tried [{'model': 'openai/gpt-oss-120b', "
            "'status': 500, 'error': 'InternalServerError', 'detail': 'x'}]")
ANSWER = "The regular savings are kept with each instalment."

PAGE = """
import json, os, sys
sys.path.insert(0, {root!r}); os.chdir({root!r})
import app, generate
import streamlit as st
{stub}
CASE, LOG = os.environ["FB_CASE"], os.environ["FB_LOG"]
# the fallback is off unless switched on; every case but "off" turns it on
if CASE == "off":
    os.environ.pop("BFA_GEMINI_FALLBACK", None)
else:
    os.environ["BFA_GEMINI_FALLBACK"] = "1"
if CASE == "nokey":
    # no GEMINI key in the environment, and none read back from .env. The
    # other keys are read first: with them only in .env (a developer's
    # machine), switching .env off also lost the Groq key, and the page
    # showed the missing-key card instead of the fallback it is testing.
    import dotenv
    dotenv.load_dotenv()
    dotenv.load_dotenv = lambda *a, **k: False
    os.environ.setdefault("GROQ_API_KEY", "stub: the backend is replaced")
    os.environ.pop("GEMINI_API_KEY", None)
def log(**kw):
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(kw) + "\\n")
class Ix:
    cfg = {{"model": "none"}}
    model = None
    def query_vector(self, q):
        return None
    def search(self, q, k=10, qv=None, **kw):
        return [{{"chunk_id": "progoti_0016_p1", "manual_id": "progoti",
                  "clause": "1.1.2", "fused_score": 0.99,
                  "display_text": "x", "heading_path": []}}]
app.index = lambda: Ix()
app.OUT = app.Path(os.environ["FB_OUT"])
app.DEMO_META = app.OUT / "m.jsonl"
app.DEMO_ANSWERS = app.OUT / "a.jsonl"
app.DEMO_RETRIEVED = app.OUT / "r.jsonl"
import wrapper
wrapper.budget = lambda *a, **k: (CASE != "budget", "REFUSING TO START")
def groq(system, user, cache_system, key, state, **kw):
    log(provider="groq")
    raise generate.ProviderError({groq500!r} if CASE == "groq500"
                                 else {groq429!r})
def gemini(system, user, cache_system, key, state):
    pin = generate._STATE.get("pin")
    log(provider="gemini", model=pin)
    if CASE == "both429":
        raise generate.ProviderError({gemini429!r})
    if CASE == "timeout":
        raise generate.ProviderError({gemini504!r})
    if pin == app.FALLBACK_MODELS[0]:
        raise generate.ProviderError("pinned model %r is not in the listed "
                                     "generateContent models" % pin)
    return wrapped({answer!r}), {{"model": pin, "finish_reason": "stop"}}
generate._BACKENDS["groq"] = groq
generate._BACKENDS["gemini"] = gemini
import quiz_app
quiz_app.render_quiz = lambda lang: None
st.session_state.setdefault("lang", os.environ["FB_LANG"])
st.session_state.setdefault("asked", "Regular savings, how much?")
app.main()
"""


def _page(case, lang="en"):
    """-> (page markdown, [backend calls], [meta rows])"""
    from streamlit.testing.v1 import AppTest
    d = Path(tempfile.mkdtemp())
    try:
        from wrapper_page import STUB
        (d / "s.py").write_text(PAGE.format(
            stub=STUB, root=str(ROOT), groq429=GROQ_429, groq500=GROQ_500,
            gemini429=GEMINI_429, gemini504=GEMINI_504, answer=ANSWER),
            encoding="utf-8")
        log = d / "calls.jsonl"
        env = dict(os.environ)
        os.environ.update(FB_CASE=case, FB_LOG=str(log), FB_OUT=str(d),
                          FB_LANG=lang)
        # AppTest runs the page IN THIS PROCESS: what it replaces stays
        # replaced for every later test file unless it is put back
        import app
        import dotenv
        import generate
        saved = (dict(generate._BACKENDS), generate.tpd_preflight,
                 dotenv.load_dotenv,
                 {k: getattr(app, k) for k in ("index", "OUT", "DEMO_META",
                                               "DEMO_ANSWERS",
                                               "DEMO_RETRIEVED")})
        try:
            at = AppTest.from_file(str(d / "s.py"), default_timeout=120).run()
        finally:
            os.environ.clear()
            os.environ.update(env)
            generate._BACKENDS.clear()
            generate._BACKENDS.update(saved[0])
            generate.tpd_preflight, dotenv.load_dotenv = saved[1], saved[2]
            for k, v in saved[3].items():
                setattr(app, k, v)
        assert not at.exception, at.exception
        md = " ".join(m.value for m in at.markdown)
        md = re.sub(r"<svg\b.*?</svg>|data:[^\"']+", "", md, flags=re.S)
        calls = [json.loads(x) for x in log.read_text(encoding="utf-8")
                 .splitlines()] if log.exists() else []
        meta = d / "m.jsonl"
        rows = [json.loads(x) for x in meta.read_text(encoding="utf-8")
                .splitlines()] if meta.exists() else []
        return md, calls, rows
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_a_groq_limit_falls_back_to_gemini():
    import app
    md, calls, rows = _page("groq429")
    assert ANSWER in md, md[:400]
    assert [c["provider"] for c in calls] == ["groq", "gemini", "gemini"]
    # the first model the key cannot list is skipped, the next answers
    assert [c.get("model") for c in calls[1:]] == list(app.FALLBACK_MODELS)
    fb = rows[-1]["fallback"]
    assert fb["to"] == "gemini:" + app.FALLBACK_MODELS[1], fb
    assert fb["from"] == f"{app.PROVIDER}:{app.MODEL}" and "429" in fb["why"]
    assert rows[-1]["corpus_guard"].startswith("overridden: streamlit demo "
                                               "fallback"), rows[-1]
    assert app.t("limit_reached", "en") not in md


def test_a_spent_budget_falls_back_without_calling_groq():
    md, calls, rows = _page("budget")
    assert ANSWER in md
    assert [c["provider"] for c in calls] == ["gemini", "gemini"]


def test_both_refusing_says_live_answers_are_paused():
    import app
    for lang in ("en", "bn"):
        md, calls, _rows = _page("both429", lang)
        for both in ("en", "bn"):
            assert app.t("limit_reached", both) in md, (lang, both)
        for raw in ("429", "RESOURCE_EXHAUSTED", "RateLimitError", "TPD"):
            assert raw not in md, (lang, raw)
        assert ANSWER not in md
    assert app.t("limit_reached", "en") == ("Live answers are paused for "
                                            "now; checked FAQ answers still "
                                            "work.")


def test_a_fallback_timeout_ends_the_fallback():
    # the live check's 504 DEADLINE_EXCEEDED (2026-11-29): no second model
    # and no second wait -- the paused sentence at once
    import app
    md, calls, _rows = _page("timeout")
    assert [c["provider"] for c in calls] == ["groq", "gemini"], calls
    assert app.t("limit_reached", "en") in md and "504" not in md
    assert app.FALLBACK_TIMEOUT_S > app.EXTERNAL_TIMEOUT_S


def test_no_gemini_key_says_live_answers_are_paused():
    import app
    md, calls, _rows = _page("nokey")
    assert app.t("limit_reached", "en") in md
    assert [c["provider"] for c in calls] == ["groq"], calls


def test_off_by_default_a_groq_limit_says_live_answers_are_paused():
    # BFA_GEMINI_FALLBACK unset: no Gemini call at all, the paused sentence
    import app
    md, calls, _rows = _page("off")
    assert [c["provider"] for c in calls] == ["groq"], calls
    for both in ("en", "bn"):
        assert app.t("limit_reached", both) in md
    assert ANSWER not in md and "429" not in md


def test_another_groq_failure_does_not_fall_back():
    import app
    md, calls, _rows = _page("groq500")
    assert [c["provider"] for c in calls] == ["groq"], calls
    assert app.t("error_simple", "en") in md
    assert app.t("limit_reached", "en") not in md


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
