"""The deployed app: its data, its keys, and what it says at a rate limit.

Runs standalone (python tests/test_deploy.py) or under pytest. No provider
call: every rate limit here is raised by a stub, in the words the real
providers use.

  - requirements.txt pins every line and carries no local-model stack
  - the bundle is clean (no withheld chunk or number, in it or in any
    tracked file), and its index is the one the app starts on
  - install() fills an empty checkout, and never overwrites
  - keys come from st.secrets first, the environment second
  - a Groq or Gemini rate limit, or the day's budget, shows one plain
    sentence in both languages -- never the provider's text, not even with
    the developer switch on
"""
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import deploy_data  # noqa: E402

# Shaped like the real refusals. Groq's arrives through generate's
# "every model failed" summary; Gemini's through EmbeddingUnavailable.
GROQ_429 = ("every model failed; tried [{'model': 'openai/gpt-oss-120b', "
            "'status': 429, 'error': 'RateLimitError', 'detail': \"Error "
            "code: 429 - {'error': {'message': 'Rate limit reached for model "
            "on tokens per day (TPD)', 'code': 'rate_limit_exceeded'}}\"}]")
GEMINI_429 = ("gemini-embedding-001: ClientError: 429 RESOURCE_EXHAUSTED. "
              "{'error': {'code': 429, 'message': 'You exceeded your current "
              "quota', 'status': 'RESOURCE_EXHAUSTED'}}")
NOT_A_LIMIT = ["every model failed; tried [{'model': 'm', 'status': 503, "
               "'error': 'InternalServerError', 'detail': 'used 1,429 "
               "tokens'}]",
               "gemini-embedding-001: ConnectError: [Errno 11001] getaddrinfo"]


def setup_module(_module):
    # Done here and in main(), not at import (Convention 1).
    os.chdir(ROOT)


def test_requirements_are_pinned_and_light():
    lines = [l.strip() for l in (ROOT / "requirements.txt").read_text(
        encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    assert lines and all("==" in l for l in lines), lines
    names = {l.split("==")[0].lower() for l in lines}
    assert not names & {"torch", "sentence-transformers", "transformers"}


def test_the_bundle_is_clean_and_is_the_apps_index():
    """THE WRAPPER'S "INDEX" IS deploy/sections.json, built from the bundle's
    chunk files. No withheld chunk is in it, and every bundled chunk is."""
    import json
    import app
    import redact
    import wrapper
    assert Path(app.INDEX_DIR) == wrapper.SECTIONS and wrapper.SECTIONS.exists()
    ids = {sp["chunk_id"] for s in wrapper.load().sections for sp in s["chunks"]}
    assert not [i for i in ids if redact.is_excluded(i)]
    bundled = {json.loads(l)["chunk_id"] for p in deploy_data.CHUNKS
               for l in (ROOT / deploy_data.BUNDLE / p).read_text(
                   encoding="utf-8").splitlines() if l.strip()}
    assert ids == bundled
    assert not (ROOT / deploy_data.BUNDLE / "out" / "index_gemini_v2").exists()


def test_install_fills_an_empty_checkout_and_never_overwrites():
    tmp = Path(tempfile.mkdtemp())
    try:
        shutil.copytree(ROOT / deploy_data.BUNDLE, tmp / "deploy")
        done = deploy_data.install(tmp)
        assert sorted(done) == sorted(deploy_data.files())
        for p in deploy_data.files():
            assert (tmp / p).read_bytes() == (tmp / "deploy" / p).read_bytes()
        mine = tmp / deploy_data.CHUNKS[0]
        mine.write_text("local\n", encoding="utf-8")
        assert deploy_data.install(tmp) == []
        assert mine.read_text(encoding="utf-8") == "local\n"
        # a group holding a local file is left whole: another chunk file
        # removed is NOT copied back next to "local"
        (tmp / deploy_data.CHUNKS[1]).unlink()
        assert deploy_data.install(tmp) == []
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    tmp = Path(tempfile.mkdtemp())
    try:
        # a group an interrupted install left partial -- what is there is
        # the bundle's -- is completed (BUG-14), not left half-copied
        shutil.copytree(ROOT / deploy_data.BUNDLE, tmp / "deploy")
        deploy_data.install(tmp)
        (tmp / deploy_data.CHUNKS[2]).unlink()
        assert deploy_data.install(tmp) == [deploy_data.CHUNKS[2]]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_rate_limits_are_recognised():
    import app
    assert app.rate_limited(GROQ_429) and app.rate_limited(GEMINI_429)
    assert not any(app.rate_limited(x) for x in NOT_A_LIMIT)


SCRIPT = """
import os, sys
sys.path.insert(0, {root!r})
os.chdir({root!r})
import app, generate, embed
import streamlit as st
{stub}
app.DEV = os.environ.get("DEPLOY_TEST_DEV") == "1"
class Ix:
    cfg = {{"model": "none"}}
    model = None
    def query_vector(self, q):
        if os.environ["DEPLOY_TEST_CASE"] == "gemini":
            raise embed.EmbeddingUnavailable({gemini!r})
        return None
    def search(self, q, k=10, qv=None, **kw):
        return [{{"chunk_id": "dabi_2025_0011", "manual_id": "dabi_2025",
                  "clause": "", "fused_score": 0.99, "display_text": "x",
                  "heading_path": []}}]
app.index = lambda: Ix()
app.OUT = app.Path(os.environ["DEPLOY_TEST_OUT"])
app.DEMO_META = app.OUT / "m.jsonl"
app.DEMO_RETRIEVED = app.OUT / "r.jsonl"
generate.check_corpus_guard = lambda *a, **k: "stub"
import wrapper
wrapper.budget = lambda *a, **k: (
    os.environ["DEPLOY_TEST_CASE"] != "budget", "REFUSING TO START")
def plan(*a, **k):
    raise generate.ProviderError({groq!r})
wrapper.plan = plan
import quiz_app
quiz_app.render_quiz = lambda lang: None
st.session_state.setdefault("lang", os.environ["DEPLOY_TEST_LANG"])
st.session_state.setdefault("asked", "test question")
app.main()
"""


def _page(case, lang, dev=False):
    from streamlit.testing.v1 import AppTest
    d = Path(tempfile.mkdtemp())
    try:
        from wrapper_page import STUB
        (d / "s.py").write_text(SCRIPT.format(
            root=str(ROOT), gemini=GEMINI_429, groq=GROQ_429, stub=STUB),
            encoding="utf-8")
        os.environ.update(DEPLOY_TEST_CASE=case, DEPLOY_TEST_LANG=lang,
                          DEPLOY_TEST_OUT=str(d),
                          DEPLOY_TEST_DEV="1" if dev else "")
        at = AppTest.from_file(str(d / "s.py"), default_timeout=120)
        at.run()
        assert not at.exception, at.exception
        md = " ".join(m.value for m in at.markdown)
        # Image data is not text: an inlined photo's base64 or an SVG's
        # coordinates can hold "429" by chance (the FAQ photo's does).
        return re.sub(r"<svg\b.*?</svg>|data:[^\"']+", "", md, flags=re.S)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_a_rate_limit_is_one_plain_sentence_in_both_languages():
    import app
    # THE WRAPPER: the embedder serves only the FAQ match, so its limit no
    # longer stops an answer -- the question goes on to the router, which
    # here is refused by Groq, and the page says live answers are paused.
    # (The retrieval version showed limit_embedder: no embedder, no search.)
    key = {"groq": "limit_reached", "budget": "limit_reached",
           "gemini": "limit_reached"}
    for case in ("groq", "gemini", "budget"):
        for lang in ("en", "bn"):
            for dev in (False, True):
                md = _page(case, lang, dev)
                for both in ("en", "bn"):
                    assert app.t(key[case], both) in md, (case, lang)
                for raw in ("429", "RESOURCE_EXHAUSTED", "RateLimitError",
                            "REFUSING"):
                    assert raw not in md, (case, lang, dev, raw)


def test_keys_come_from_secrets_first():
    from streamlit.testing.v1 import AppTest
    import app
    saved = {k: os.environ.get(k) for k in app.SECRET_KEYS}
    groq, gemini, figures = app.SECRET_KEYS
    os.environ[groq] = "from-the-environment"
    os.environ[gemini] = "from-the-environment"
    os.environ.pop(figures, None)
    d = Path(tempfile.mkdtemp())
    try:
        (d / "s.py").write_text(
            f"import sys; sys.path.insert(0, {str(ROOT)!r})\n"
            "import app\napp.load_secrets()\n", encoding="utf-8")
        at = AppTest.from_file(str(d / "s.py"), default_timeout=60)
        at.secrets[groq] = "from-secrets"
        at.secrets[figures] = "from-secrets"
        at.run()
        assert not at.exception, at.exception
        assert os.environ[groq] == "from-secrets"
        assert os.environ[gemini] == "from-the-environment"
        assert os.environ[figures] == "from-secrets"     # the HMAC key too
    finally:
        shutil.rmtree(d, ignore_errors=True)
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def canary():
    """Convention 3: with the detector disarmed, the rate-limit test must
    fail -- the page would show the raw provider error instead."""
    import app
    real = app.rate_limited
    app.rate_limited = lambda exc: False
    try:
        test_rate_limits_are_recognised()
    except AssertionError:
        return True
    finally:
        app.rate_limited = real
    return False


def test_canary_fires():
    assert canary(), "the rate-limit test passes with detection disarmed"


def main():
    setup_module(None)
    sys.stdout.reconfigure(encoding="utf-8")
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    bad = 0
    for t in tests:
        try:
            t()
            print(f"  ok    {t.__name__}")
        except AssertionError as e:
            bad += 1
            print(f"  FAIL  {t.__name__}: {e}")
    print(f"{len(tests) - bad}/{len(tests)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
