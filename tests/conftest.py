"""Test isolation under pytest: no test's stubs outlive the test.

WHY THIS EXISTS. The page tests run a script through Streamlit's AppTest,
which executes it IN THIS PROCESS. Those scripts stub the app's collaborators
on the shared modules -- `generate.answer_one`, `generate.check_corpus_guard`,
`app.index`, `quiz_app.render_quiz` -- and nothing put them back. Run alone
(`python tests/test_x.py`) each file gets its own process and nothing leaks.
Run together under pytest, tests/test_deploy.py's stubbed 429 reached
test_registry_pipeline and test_registry_synthetic, and its stubbed corpus
guard (`lambda *a, **k: "stub"`) silently switched the real guard off for
every test after it: 9 false failures, and a false pass waiting to happen.
Found by the QA hunt of 2026-11-24 (BUG-61).

WHAT IT DOES. Around every test: snapshot the namespace of each project
module already imported, restore it afterwards (values put back, names the
test added removed), and drop any project module first imported during the
test, so the next test imports it clean. Only the project's own top-level
modules are touched -- never streamlit, numpy or the standard library.

Convention 3: tests/test_isolation.py proves this can fail -- its canary
shows the same mutation leaking when the context manager is not used.
"""
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parent.parent


def project_modules():
    """{name: module} for the project's own top-level modules now loaded."""
    out = {}
    for name, mod in list(sys.modules.items()):
        f = getattr(mod, "__file__", None)
        if not f:
            continue
        try:
            p = Path(f).resolve()
        except OSError:
            continue
        if p.suffix == ".py" and p.parent == PROJECT:
            out[name] = mod
    return out


@contextmanager
def isolated_modules():
    """Restore every project module's namespace on exit."""
    snap = {name: (mod, dict(mod.__dict__))
            for name, mod in project_modules().items()}
    try:
        yield
    finally:
        for name, (mod, saved) in snap.items():
            ns = mod.__dict__
            for k in [k for k in ns if k not in saved]:
                del ns[k]
            ns.update(saved)
        for name in set(project_modules()) - set(snap):
            sys.modules.pop(name, None)


@pytest.fixture(autouse=True)
def _isolate_project_modules():
    with isolated_modules():
        yield


@pytest.fixture(autouse=True)
def _own_answer_cache(tmp_path, monkeypatch):
    """Each test its own, empty answer cache (answer_cache.py): a stubbed
    answer saved by one test must never answer the next test's question --
    nor reach the real app's out/answer_cache/."""
    monkeypatch.setenv("BFA_ANSWER_CACHE_DIR", str(tmp_path / "answer_cache"))
    yield
