"""The whole-manual engine (engine.py), with Gemini replaced by a stub.

Nothing here calls a model. What is tested is what the engine sends (every
passage once, labelled), what it does with the reply (citations, clean-up,
the registry), and that the page falls back to the Groq path when Gemini
refuses.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import engine      # noqa: E402
import generate    # noqa: E402
import wrapper     # noqa: E402

import productmatch  # noqa: E402

# a programme name comes from productmatch's table (Convention 2)
Q = productmatch.PROGRAMME_NAMES["progoti"][0] + " লোনের সার্ভিস চার্জ কত?"


@pytest.fixture(autouse=True)
def _whole_manual_fits(monkeypatch):
    """Unless a test says otherwise: Gemini counts the whole manual as
    90,000 tokens (no network), under TOKEN_BUDGET, so it is sent whole."""
    engine._RATIO.clear()
    real = engine.chars_per_token
    monkeypatch.setattr(engine, "chars_per_token",
                        lambda corpus=None, count=None: real(
                            corpus, count or (lambda t: 90_000)))
    yield
    engine._RATIO.clear()


def stub(reply):
    calls = []

    def complete(system, user):
        calls.append((system, user))
        return reply, {"model": "stub", "prompt_tokens": 170000,
                       "output_tokens": 80}
    complete.calls = calls
    return complete


def test_the_manual_holds_every_passage_once():
    c = wrapper.load()
    text, chunks = engine.manual_text(c)
    ids = [x["chunk_id"] for x in chunks]
    assert len(ids) == len(set(ids))
    # every Progoti and Livestock Grow chunk, and every Dabi chunk whose
    # section Progoti does not repeat
    want = {sp["chunk_id"] for s in c.sections
            if not (s["manual"] == "dabi" and s.get("twin"))
            for sp in s["chunks"]}
    assert set(ids) == want
    assert text.count("\n[") + 1 == len(chunks)


def test_a_shared_passage_names_both_manuals():
    text, _ = engine.manual_text()
    assert "[progoti §1.1.1 = dabi_2025 §1.1.1]" in text


def test_the_prompt_is_short_and_says_brac_only():
    assert "ONLY the BRAC microfinance manuals" in engine.SYSTEM
    assert len(engine.SYSTEM) < 2500
    assert engine.system_prompt().startswith(engine.SYSTEM)


def test_the_whole_manual_fits_gemini_and_not_groq():
    n = engine.estimate_tokens()
    assert 120_000 < n < 250_000, n     # Groq free: 8,000 a minute


def test_an_answer_shows_the_passages_it_cites():
    f = stub("প্রগতি লোনের সার্ভিস চার্জ ম্যানুয়ালে দেওয়া আছে।\n"
             "CITATIONS: progoti §1.1.2")
    a, meta = engine.answer(Q, "bn", complete=f)
    assert f.calls and "--- QUESTION" in f.calls[0][1] and Q in f.calls[0][1]
    assert "THE MANUALS" in f.calls[0][0]
    assert a["citations"] == ["progoti §1.1.2"]
    assert meta["verify"] == "answered"
    assert meta["quote_chunks"] and all(
        c["clause"] == "1.1.2" and c["manual_id"] == "progoti"
        for c in meta["quote_chunks"])


def test_not_in_the_manual_is_not_found():
    f = stub(generate.ABSTAIN_TEXT + "\nCITATIONS: none")
    a, meta = engine.answer("অফিসের পোশাকবিধি কী?", "bn", complete=f)
    assert meta["verify"] == "not_found" and not a["citations"]
    assert generate.ABSTAIN_TEXT in a["answer"]


def test_an_empty_reply_is_not_found():
    a, meta = engine.answer(Q, "bn", complete=stub(""))
    assert meta["verify"] == "not_found"
    assert generate.ABSTAIN_TEXT in a["answer"]


def test_a_withdrawn_answer_never_reaches_the_model(monkeypatch):
    import registry
    reg = registry.load()
    monkeypatch.setattr(type(reg), "withheld_for",
                        lambda self, q, chunks: [{"item": "x"}])
    monkeypatch.setattr(registry, "apply_rules",
                        lambda q, ans, cites, chunks, reg, **k: (
                            "WITHDRAWN NOTE", [], {"rules_fired": ["4"]}))
    f = stub("must not be called")
    a, meta = engine.answer(Q, "bn", complete=f)
    assert f.calls == [] and meta["verify"] == "registry"
    assert a["answer"] == "WITHDRAWN NOTE"


def test_the_next_model_is_tried(monkeypatch):
    tried = []

    def fake(question, lang=None, question_id="E-0", **kw):
        tried.append(generate._STATE.get("pin"))
        if len(tried) == 1:
            raise generate.ProviderError("429 per minute")
        return {"id": question_id, "answer": "ok", "citations": []}, {}
    monkeypatch.setattr(engine, "answer", fake)
    monkeypatch.setattr(generate, "configure",
                        lambda p, m, **k: generate._STATE.update(pin=m))
    a, _ = engine.answer_with_models(Q, "bn", models=("one", "two"))
    assert tried == ["one", "two"] and a["answer"] == "ok"


# -------------------------------------------------------------- the page
PAGE = """
import os, sys, json
sys.path.insert(0, {root!r})
os.chdir({root!r})
import app, generate, engine, wrapper, forbidden_store
import streamlit as st
if not os.environ.get(forbidden_store.KEY_ENV):
    forbidden_store.problem = lambda fb: None
    forbidden_store.armed_but_missing = lambda g, fb: []
app.ENGINE = "gemini"
app.OUT = __import__("pathlib").Path(os.environ["EN_OUT"])
app.DEMO_ANSWERS = app.OUT / "a.jsonl"
app.DEMO_META = app.OUT / "m.jsonl"
app.DEMO_RETRIEVED = app.OUT / "r.jsonl"
import answer_cache
answer_cache.DIR = app.OUT / "cache"
app.faq_match = lambda q, v, ix: (None, {{}})
class _Ix:
    def query_vector(self, q): return None
app.index = lambda: _Ix()
CASE = os.environ["EN_CASE"]
def fake_engine(question, lang, qid, **kw):
    if CASE == "gemini_refuses":
        raise generate.ProviderError("every model failed; 429 per minute")
    return engine.answer(question, lang, qid, complete=lambda s, u: (
        "ENGINE ANSWER from the manual.\\nCITATIONS: progoti §1.1.2",
        {{"model": "gemini-stub", "prompt_tokens": 1, "output_tokens": 1}}))
engine.answer_with_models = fake_engine
def plan(*a, **k):
    with open(os.environ["EN_LOG"], "a") as f: f.write("groq\\n")
    raise generate.ProviderError("every model failed; 'status': 429 'daily': True per day")
wrapper.plan = plan
wrapper.budget = lambda *a, **k: (True, "ok")
st.session_state.setdefault("lang", "en")
if "asked" not in st.session_state:
    st.session_state["asked"] = {question!r}
app.main()
"""


def _page(case):
    from streamlit.testing.v1 import AppTest
    d = Path(tempfile.mkdtemp())
    (d / "s.py").write_text(PAGE.format(root=str(ROOT), question=Q),
                            encoding="utf-8")
    os.environ.update(EN_CASE=case, EN_OUT=str(d), EN_LOG=str(d / "log"))
    at = AppTest.from_file(str(d / "s.py"), default_timeout=120).run()
    md = "\n".join(m.value for m in at.markdown)
    log = (d / "log").read_text() if (d / "log").exists() else ""
    return at, md, log


def test_the_page_answers_from_the_engine():
    at, md, log = _page("ok")
    assert not at.exception, at.exception
    assert "ENGINE ANSWER" in md and log == ""


def test_the_page_falls_back_to_groq_when_gemini_refuses():
    import app
    at, md, log = _page("gemini_refuses")
    assert not at.exception, at.exception
    assert log == "groq\n"                      # the Groq path was tried
    assert "ENGINE ANSWER" not in md
    assert app.t("limit_reached", "en") in md   # and refused too: paused


def test_full_flash_models_newest_first_and_lite_only_when_allowed(monkeypatch):
    """The free tier, AI Studio 2026-12-10: full Flash models 20 requests a
    day each, Flash Lite 500. Lite is off by default (generate.LITE_MARKERS:
    a Lite model denied having context)."""
    listed = ["gemini-flash-latest", "gemini-3-flash", "gemini-3.8-flash",
              "gemini-3.6-flash", "gemini-3.1-pro"]

    def fake(key):
        generate._STATE["gemini_lite"] = ["gemini-3.5-flash-lite",
                                          "gemini-3.1-flash-lite"]
        return None, listed
    monkeypatch.setattr(generate, "_gemini_models", fake)
    monkeypatch.setattr(generate, "load_key", lambda p: "k")
    monkeypatch.setattr(engine, "MODELS", ())
    monkeypatch.setattr(engine, "ALLOW_LITE", False)
    assert engine.models() == ("gemini-3.8-flash", "gemini-3.6-flash",
                               "gemini-3-flash", "gemini-flash-latest")
    monkeypatch.setattr(engine, "ALLOW_LITE", True)
    assert engine.models()[-2:] == ("gemini-3.5-flash-lite",
                                    "gemini-3.1-flash-lite")
    monkeypatch.setattr(engine, "MODELS", ("only-this",))
    assert engine.models() == ("only-this",)


def test_the_real_count_decides_whole_or_part(monkeypatch):
    """2026-12-10: the first live call was refused on every model -- the
    whole manual was over the 250,000-a-minute ceiling in Gemini's own
    tokens. Measured by count_tokens; over TOKEN_BUDGET, only the best
    word-matched sections go, and they fit."""
    engine._RATIO.clear()
    _t, _c, part = engine.manual_for(Q)
    assert part["manual_part"] == "whole"
    engine._RATIO.clear()
    # the measured size, 124,096, is over the 100,000 budget
    text, chunks, part = engine.manual_for(Q, count=lambda t: 124_096)
    assert part["manual_part"] != "whole"
    assert part["manual_tokens"] <= engine.TOKEN_BUDGET
    assert part["whole_manual_tokens"] == 124_096
    # the section a Progoti service-charge question needs is in it
    assert any(c["manual_id"] == "progoti" and c["clause"] == "1.1.2"
               for c in chunks)


def test_no_count_means_the_cautious_ratio():
    engine._RATIO.clear()

    def boom(t):
        raise RuntimeError("no network")
    ratio, n = engine.chars_per_token(count=boom)
    assert ratio == engine.FALLBACK_RATIO and n is None


def test_every_models_reason_is_kept(monkeypatch):
    def fake(question, lang=None, question_id="E-0", **kw):
        raise generate.ProviderError(
            "every model failed; 429 RESOURCE_EXHAUSTED {'quotaMetric': "
            "'generativelanguage.googleapis.com/generate_content_free_tier_"
            "input_token_count', 'quotaId': 'GenerateContentInputTokensPer"
            "ModelPerMinute-FreeTier'} " + generate._STATE.get("pin", ""))
    monkeypatch.setattr(engine, "answer", fake)
    monkeypatch.setattr(generate, "configure",
                        lambda p, m, **k: generate._STATE.update(pin=m))
    with pytest.raises(generate.ProviderError) as e:
        engine.answer_with_models(Q, "bn", models=("one", "two"))
    msg = str(e.value)
    assert "one:" in msg and "two:" in msg and "input_token_count" in msg


def test_the_leaking_model_is_never_tried(monkeypatch):
    listed = ["gemini-2.5-flash", "gemini-3.8-flash"]
    monkeypatch.setattr(generate, "_gemini_models", lambda k: (None, listed))
    monkeypatch.setattr(generate, "load_key", lambda p: "k")
    monkeypatch.setattr(engine, "MODELS", ())
    monkeypatch.setattr(engine, "ALLOW_LITE", False)
    assert engine.models() == ("gemini-3.8-flash",)


def test_quota_names_are_read_in_googles_own_case():
    """Google writes quotaId / quotaMetric; a lower-case-only pattern never
    matched (2026-12-10)."""
    why = engine._why(Exception(
        "429 {'quotaMetric': 'x/generate_content_free_tier_input_token_count',"
        " 'quotaId': 'GenerateContentInputTokensPerModelPerMinute-FreeTier',"
        " 'quotaValue': '250000'}"))
    assert "GenerateContentInputTokensPerModelPerMinute-FreeTier" in why
    assert "input_token_count" in why


def test_the_probe_stops_at_the_first_refusal(capsys):
    sizes_seen = []

    def complete(system, user):
        n = len(user)
        sizes_seen.append(n)
        if len(sizes_seen) == 3:
            raise generate.ProviderError("429 quotaId: PerMinute-FreeTier")
        return "OK", {"prompt_tokens": n}
    rc = engine.probe("m", sizes=(1000, 2000, 3000, 4000), pause_s=0,
                      complete=complete, sleep=lambda s: None)
    out = capsys.readouterr().out
    assert rc == 0 and len(sizes_seen) == 3
    assert "largest accepted was ~2,000" in out


def test_the_count_command_runs(capsys):
    """2026-12-10: `python engine.py --count` crashed -- the main block sat
    above a function it calls. Run as a script, it must reach the end."""
    import subprocess
    src = (ROOT / "engine.py").read_text(encoding="utf-8")
    assert src.rstrip().endswith("sys.exit(main())")
    r = subprocess.run([sys.executable, "engine.py", "--help"], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode == 0 and "--probe" in r.stdout


def test_a_busy_server_is_retried_not_called_a_quota(capsys):
    """2026-12-10: gemini-3.8-flash answered 503 "high demand" and the probe
    said "no usable free quota". A 503 is retried once; if still busy, the
    probe says so."""
    calls = []

    def complete(system, user):
        calls.append(1)
        raise generate.ProviderError(
            "every model failed; tried [{'status': 503, 'detail': 'high demand'}]")
    rc = engine.probe("m", sizes=(1000, 2000), pause_s=0, complete=complete,
                      sleep=lambda s: None)
    out = capsys.readouterr().out
    assert rc == 1 and len(calls) == 2
    assert "busy (503)" in out and "not a quota" in out
    assert "no usable free quota" not in out


def test_the_default_budget_fits_two_questions_a_window():
    assert engine.TOKEN_BUDGET * 2 <= 250_000
