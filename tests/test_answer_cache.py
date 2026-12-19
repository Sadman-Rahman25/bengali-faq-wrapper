"""The answer cache (answer_cache.py, 2026-11-29).

  - the same question -- spaced, punctuated or written with other digit
    forms -- in the same interface language is answered from the cache;
    another language is another entry;
  - an entry lasts 7 days, and a change to the prompt, model, index or
    registry (the version) voids it;
  - only a model's answer is kept: never a "paused" (limit) or error result,
    an infrastructure card or a reviewed FAQ answer;
  - on the real page (AppTest, two sessions): the second asking of a
    question makes no model call; a limit is not kept, so the next session
    asks again.

No call leaves the machine: Groq's backend is replaced. Each test has its
own cache directory (tests/conftest.py; set here when run standalone).

Runs standalone (python tests/test_answer_cache.py) or under pytest.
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

import answer_cache as ac  # noqa: E402

ANSWER = {"id": "D-1", "answer": {"id": "D-1", "answer": "ok",
                                  "citations": []},
          "meta": {"model": "openai/gpt-oss-120b"}, "chunks": []}
Q = "নিয়মিত সঞ্চয় কত টাকা রাখতে হয়?"


def test_the_same_question_is_found_in_its_language():
    assert ac.put(Q, "bn", "v1", ANSWER, now=1000)
    for same in (Q, "  নিয়মিত   সঞ্চয় কত টাকা রাখতে হয় ", Q + "।",
                 Q.replace("?", " ?")):
        got = ac.get(same, "bn", "v1", now=2000)
        assert got and got["answer"]["answer"] == "ok", same
        assert got["cached"] == 1000
    assert ac.get(Q, "en", "v1", now=2000) is None          # other language
    assert ac.get("নিয়মিত সঞ্চয় কত?", "bn", "v1", now=2000) is None
    # digit forms are one question
    assert ac.put("৫০০ টাকা কি লাগবে?", "bn", "v1", ANSWER, now=1000)
    assert ac.get("500 টাকা কি লাগবে?", "bn", "v1", now=2000)


def test_seven_days_and_the_version():
    assert ac.put(Q, "bn", "v1", ANSWER, now=0)
    assert ac.get(Q, "bn", "v1", now=ac.TTL_S - 1)
    assert ac.get(Q, "bn", "v1", now=ac.TTL_S + 1) is None
    assert ac.get(Q, "bn", "v2", now=10) is None             # prompt changed
    assert ac.sweep(now=ac.TTL_S + 1) == 1
    assert ac.get(Q, "bn", "v1", now=10) is None             # swept away


def test_only_a_models_answer_is_kept():
    never = [dict(ANSWER, limit=True), dict(ANSWER, error="x"),
             dict(ANSWER, infra="embedder"), dict(ANSWER, unprotected=True),
             dict(ANSWER, faq={"id": "F-01"}), dict(ANSWER, meta={}),
             {"id": "D-2", "limit": True, "error": "429"}]
    for r in never:
        assert not ac.put(Q, "bn", "v1", r), r
    assert ac.get(Q, "bn", "v1") is None


def test_a_broken_entry_is_a_miss():
    assert ac.put(Q, "bn", "v1", ANSWER)
    ac._path(Q, "bn").write_text("{half", encoding="utf-8")
    assert ac.get(Q, "bn", "v1") is None


PAGE = """
import json, os, sys
sys.path.insert(0, {root!r}); os.chdir({root!r})
import app, generate
import streamlit as st
{stub}
CASE, LOG = os.environ["AC_CASE"], os.environ["AC_LOG"]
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
app.OUT = app.Path(os.environ["AC_OUT"])
app.DEMO_META = app.OUT / "m.jsonl"
app.DEMO_ANSWERS = app.OUT / "a.jsonl"
app.DEMO_RETRIEVED = app.OUT / "r.jsonl"
import wrapper
wrapper.budget = lambda *a, **k: (True, "ok")
def groq(system, user, cache_system, key, state, **kw):
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write("call\\n")
    if CASE == "limit":
        raise generate.ProviderError({limit!r})
    return (wrapped("The regular savings are kept with each instalment."),
            {{"model": "openai/gpt-oss-120b", "finish_reason": "stop"}})
generate._BACKENDS["groq"] = groq
import quiz_app
quiz_app.render_quiz = lambda lang: None
st.session_state.setdefault("lang", "en")
st.session_state.setdefault("asked", "Regular savings, how much?")
app.main()
"""
LIMIT = ("every model failed; tried [{'model': 'openai/gpt-oss-120b', "
         "'status': 429, 'error': 'RateLimitError', 'detail': 'Rate limit "
         "reached for model on tokens per day (TPD)'}]")


def _session(case, d):
    """One page session in directory `d`. -> (page markdown, calls so far)"""
    from streamlit.testing.v1 import AppTest
    import generate
    from wrapper_page import STUB
    (d / "s.py").write_text(PAGE.format(root=str(ROOT), limit=LIMIT,
                                        stub=STUB),
                            encoding="utf-8")
    log = d / "calls.txt"
    env = dict(os.environ)
    os.environ.update(AC_CASE=case, AC_LOG=str(log), AC_OUT=str(d))
    saved = dict(generate._BACKENDS)
    try:
        at = AppTest.from_file(str(d / "s.py"), default_timeout=120).run()
    finally:
        os.environ.clear()
        os.environ.update(env)
        generate._BACKENDS.clear()
        generate._BACKENDS.update(saved)
    assert not at.exception, at.exception
    md = re.sub(r"<svg\b.*?</svg>|data:[^\"']+", "",
                " ".join(m.value for m in at.markdown), flags=re.S)
    calls = log.read_text(encoding="utf-8").count("call") if log.exists() else 0
    return md, calls


def test_the_page_answers_a_repeat_from_the_cache():
    d = Path(tempfile.mkdtemp())
    try:
        md1, n1 = _session("answer", d)
        md2, n2 = _session("answer", d)
        assert "kept with each instalment" in md1 and n1 == 1
        assert "kept with each instalment" in md2, md2[:300]
        assert n2 == 1, "the second session called the model again"
        # reuse is marked in the developer log only, never on the page
        rows = [json.loads(x) for x in
                (d / "m.jsonl").read_text(encoding="utf-8").splitlines()]
        reused = [r for r in rows if r.get("answer_source") == "answer cache"]
        assert len(reused) == 1, rows
        first = next(r for r in rows if r.get("model"))
        assert reused[0]["reused_from"] == first["id"] != reused[0]["id"]
        assert reused[0]["prompt_tokens"] is None
        assert "cache" not in md2.lower() and "cache" not in md1.lower()
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_a_limit_is_never_kept():
    import app
    d = Path(tempfile.mkdtemp())
    try:
        md1, n1 = _session("limit", d)
        md2, n2 = _session("limit", d)
        assert app.t("limit_reached", "en") in md1
        assert n1 == 1 and n2 == 2, (n1, n2)   # asked again, not served
        assert not (ac._dir().exists() and list(ac._dir().glob("*.json")))
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    os.chdir(ROOT)
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            os.environ["BFA_ANSWER_CACHE_DIR"] = tempfile.mkdtemp()
            try:
                fn()
                print("  PASS", name)
            except AssertionError as e:
                fails += 1
                print("  FAIL", name, "--", str(e)[:400])
    sys.exit(1 if fails else 0)
