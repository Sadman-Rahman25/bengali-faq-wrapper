"""What a page test puts in its script so the page answers through the
wrapper without calling a model for the route.

STUB is Python source for a test's PAGE template, passed in as a
.format() argument (so its braces are not doubled). It turns the
whole-manual engine OFF (app.ENGINE = "groq"): these pages test the Groq
path; tests/test_engine.py tests the engine. It replaces wrapper.plan with a fixed choice of one
real section, and defines wrapped(answer): the extractor's JSON for an
answer resting on one exact quote from that section, so wrapper.check
passes it. The extraction call itself still goes through generate's
backends, which each test replaces with its own.

THE FORBIDDEN-FIGURE KEY. With FORBIDDEN_FIGURES_KEY set (a developer's
.env) the page's own check runs. Without it -- a fresh clone, CI -- the page
would refuse every question before the code under test ran, so the check is
treated as passed. The post-filter itself is tested in
tests/test_forbidden_filter.py.
"""
STUB = '''
import json as _json, os as _os
import wrapper as _w, forbidden_store as _fs, app as _app
# these pages test the Groq path: the whole-manual engine is off
_app.ENGINE = _os.environ.get("BFA_TEST_ENGINE", "groq")
if not _os.environ.get(_fs.KEY_ENV):
    _fs.problem = lambda fb: None
    _fs.armed_but_missing = lambda gold, fb: []
_SID = "progoti:1.2"
_SEC = _w.load().by_id[_SID]
_QUOTE = [ln for ln in _w.span_text(_SEC, _SEC["chunks"][-1]).splitlines()
          if len(ln.strip()) > 20][-1].strip()[:120]
def _plan(question, lang=None, hints=None, corpus=None, complete=None):
    return _w.Plan([_SID], [_SEC], _w.chunk_records(_SEC),
                   {"route_ids": [_SID]})
_w.plan = _plan
def wrapped(answer):
    return _json.dumps({"found": True, "answer": answer,
                        "quotes": [{"section": _SID, "text": _QUOTE}]},
                       ensure_ascii=False)
'''
