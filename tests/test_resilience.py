"""No traceback on the page, no crash from a shared file (QA hunt
2026-11-24, BUG-14).

THE DEFECTS
  - Anything ask() did not turn into a card itself -- a missing index, a
    broken file, a fault after the provider call -- reached the page as a
    raw traceback, and because the question was never recorded as asked,
    every later click (theme, tab) ran ask() again and could pay again.
  - The FAQ questions' vectors (out/faq_match/*.npz) were rewritten in place
    while every session np.load()ed them: a half-written, truncated or
    wrong-dimension file raised out of faq_match, which caught only
    EmbeddingUnavailable -- every question crashed until it was deleted.
  - deploy_data.install copied file by file, unlocked: a second session
    starting mid-copy returned while index files were still missing, and a
    partial group was never completed.

CONVENTION 3. Each part has a canary: the page harness must show a
traceback when one is raised outside render_ask; the truncated cache file
must really fail np.load; the old install rule must really leave a partial
group partial.

Nothing here writes outside temp dirs; no provider is called.

Runs standalone (python tests/test_resilience.py) or under pytest.
"""
import contextlib
import os
import shutil
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import deploy_data  # noqa: E402
import faqmatch  # noqa: E402
import shared_files  # noqa: E402


def setup_module(_module):
    os.chdir(ROOT)


@contextlib.contextmanager
def _set(obj, **values):
    saved = {k: getattr(obj, k) for k in values}
    for k, v in values.items():
        setattr(obj, k, v)
    try:
        yield
    finally:
        for k, v in saved.items():
            setattr(obj, k, v)


# ------------------------------------------------------------ the page

PAGE = """
import os, sys
sys.path.insert(0, {root!r})
os.chdir({root!r})
import app
import streamlit as st
LOG = {log!r}
def ask(q):
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write("x\\n")
    raise RuntimeError("simulated fault after the provider call")
app.ask = ask
app.OUT = app.Path({out!r})
app.DEMO_META = app.OUT / "m.jsonl"
import quiz_app
quiz_app.render_quiz = lambda lang: None
st.session_state.setdefault("lang", "en")
st.session_state.setdefault("asked", "a question")
app.main()
"""


def _page():
    from streamlit.testing.v1 import AppTest
    d = Path(tempfile.mkdtemp())
    log = d / "calls.txt"
    (d / "s.py").write_text(PAGE.format(root=str(ROOT), log=str(log),
                                        out=str(d)), encoding="utf-8")
    at = AppTest.from_file(str(d / "s.py"), default_timeout=120)
    at.run()
    return at, d, log


def test_an_exception_in_ask_is_a_card_not_a_traceback_and_is_not_rerun():
    import app
    at, d, log = _page()
    try:
        assert not at.exception, [e.message for e in at.exception]
        md = " ".join(m.value for m in at.markdown)
        assert app.t("error_simple", "en") in md
        at.button(key="theme_to_dark").click().run()
        at.button(key="theme_to_light").click().run()
        assert not at.exception
        calls = log.read_text(encoding="utf-8").count("x")
        assert calls == 1, "ask() ran %d times" % calls
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ------------------------------------------------------- the FAQ cache

def _cache_dir():
    d = Path(tempfile.mkdtemp())
    return d, d / ("t.%s.npz" % faqmatch.MODEL)


class _Emb:
    dim = 3

    def __init__(self):
        self.calls = 0


def _fake_encode(model, texts, kind):
    import numpy as np
    model.calls += 1
    return np.array([[1.0, 0.0, 0.0]] * len(texts), dtype="float32")


def _encode(d, model, texts):
    import embed
    with _set(faqmatch, CACHE=d), _set(embed, _encode=_fake_encode):
        return faqmatch.encode(model, texts, "t")


def test_a_broken_cache_is_a_cache_miss():
    import numpy as np
    d, p = _cache_dir()
    try:
        for bad in (b"", b"PK\x03\x04 not a zip", None):
            if bad is None:          # vectors of another dimension
                np.savez(p, keys=np.array(["k"]), vecs=np.ones((1, 5)))
            else:
                p.write_bytes(bad)
            m = _Emb()
            V = _encode(d, m, ["q1", "q2"])
            assert V.shape == (2, 3) and m.calls == 1, (bad, V.shape)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_a_reader_never_sees_half_a_cache():
    d, p = _cache_dir()
    stop, bad = threading.Event(), []

    def reader():
        while not stop.is_set():
            if p.exists() and not faqmatch._load_cache(p) and p.stat().st_size:
                bad.append("unreadable")
    try:
        r = threading.Thread(target=reader)
        r.start()
        for i in range(30):
            _encode(d, _Emb(), ["q%d" % j for j in range(i + 1)])
        stop.set()
        r.join()
        assert not bad and not list(d.glob("*.tmp")), (bad[:2], list(d.glob("*")))
        assert len(faqmatch._load_cache(p)) == 30
    finally:
        stop.set()
        shutil.rmtree(d, ignore_errors=True)


def test_vectors_of_another_embedder_mean_no_match_not_a_crash():
    import numpy as np
    import faq
    rows = faq.load()
    n = len(faqmatch.questions(rows))
    assert n, "no approved FAQ question to test with"
    with _set(faqmatch, encode=lambda *a, **k: np.ones((n, 5))):
        assert faqmatch.best(np.ones(3), None, rows) is None
        hit, why = faqmatch.match("q", np.ones(3), None, rows)
        assert hit is None, why


# --------------------------------------------------- the deploy install

def test_a_second_install_waits_for_the_first_and_never_sees_half():
    tmp = Path(tempfile.mkdtemp())
    shutil.copytree(ROOT / deploy_data.BUNDLE, tmp / "deploy")
    started, seen = threading.Event(), {}
    real = shared_files.atomic_write_bytes

    def slow(path, data):
        started.set()
        threading.Event().wait(0.05)
        real(path, data)

    def second():
        started.wait(10)
        seen["done"] = deploy_data.install(tmp)
        seen["missing"] = [p for p in deploy_data.files()
                           if not (tmp / p).exists()]
    try:
        with _set(shared_files, atomic_write_bytes=slow):
            b = threading.Thread(target=second)
            b.start()
            first = deploy_data.install(tmp)
            b.join(60)
        assert sorted(first) == sorted(deploy_data.files())
        assert seen == {"done": [], "missing": []}, seen
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------- canaries

def _old_install(root):
    """deploy_data.install before 2026-11-24."""
    for group in deploy_data.GROUPS.values():
        if any((root / p).exists() for p in group):
            continue
        for p in group:
            (root / p).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / deploy_data.BUNDLE / p, root / p)


def canary():
    import numpy as np
    from streamlit.testing.v1 import AppTest
    d = Path(tempfile.mkdtemp())
    try:
        (d / "s.py").write_text("raise RuntimeError('boom')\n", encoding="utf-8")
        at = AppTest.from_file(str(d / "s.py")).run()
        page = bool(at.exception)
        p = d / "t.npz"
        np.savez(p, keys=np.array(["k"]), vecs=np.ones((1, 3)))
        p.write_bytes(p.read_bytes()[:40])
        try:
            np.load(p)["vecs"]
            cache = False
        except Exception:                                # noqa: BLE001
            cache = True
        # the old rule, run on an interrupted install: any file of a group
        # present -> the group is skipped, so the missing file stays missing
        shutil.copytree(ROOT / deploy_data.BUNDLE, d / "deploy")
        deploy_data.install(d)
        lost = d / deploy_data.CHUNKS[2]
        lost.unlink()
        _old_install(d)
        old_skips = not lost.exists()
    finally:
        shutil.rmtree(d, ignore_errors=True)
    hit = page and cache and old_skips
    print("  canary traceback_visible=%s truncated_npz_fails=%s "
          "old_install_skips_partial=%s  [%s]"
          % (page, cache, old_skips, "DETECTED" if hit else "MISSED"))
    return hit


def test_canary_fires():
    assert canary()


def main():
    setup_module(None)
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("  PASS", name)
            except AssertionError as e:
                fails += 1
                print("  FAIL", name, "--", str(e)[:300])
    print("\nPASS" if not fails else "\nFAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
