"""The Gemini embedder never waits for ever (QA hunt 2026-11-24, BUG-12).

THE DEFECT. embed.GeminiEmbedder built google.genai.Client(api_key=...) with
no http_options, and google-genai then gives its HTTP client no timeout. A
connection the service accepted and never answered held the officer's page
for ever -- no card, no log row. Every question passes through it.

WHAT IS CHECKED
  - the client and every request carry a timeout: 15 s for a question,
    120 s once a build has switched the embedder to batch mode;
  - against a local server that accepts the connection and never replies,
    a question's embedding gives up -- as EmbeddingUnavailable, the error
    the page shows as "cannot be used just now" -- instead of blocking
    (the timeout is shortened for the test; the behaviour is the same);
  - a DAILY quota 429 is not retried: it cannot recover inside any wait.

No request leaves the machine: the silent server is on 127.0.0.1, and the
other tests replace client.models.embed_content.

CONVENTION 3. The canary proves the server really is silent -- a plain
socket read from it times out -- so the give-up test cannot pass against a
server that simply answered.

Runs standalone (python tests/test_embedder_timeout.py) or under pytest.
"""
import contextlib
import socket
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import embed  # noqa: E402
from google import genai  # noqa: E402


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


def _silent_server():
    """Accepts connections on 127.0.0.1 and never sends a byte."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(8)
    held = []

    def loop():
        while True:
            try:
                held.append(srv.accept()[0])
            except OSError:
                return
    threading.Thread(target=loop, daemon=True).start()
    return srv, srv.getsockname()[1], held


def _embedder(**kw):
    return embed.GeminiEmbedder(key="test-not-a-key", **kw)


def test_the_client_has_a_timeout():
    t = _embedder().client._api_client._httpx_client.timeout
    assert t.read is not None and t.read <= 20, t


def test_each_request_carries_its_timeout():
    seen = []

    class _R:
        embeddings = [type("E", (), {"values": [1.0, 0.0]})()]

    def fake(model, contents, config):
        seen.append(config.http_options.timeout)
        return _R()
    emb = _embedder()
    with _set(emb.client.models, embed_content=fake), \
            _set(embed, ledger_add_embed=lambda *a, **k: None):
        emb.encode_task(["q"], "query")
        emb.max_attempts = emb.ATTEMPTS_BATCH
        emb.encode_task(["d"], "passage")
    assert seen == [emb.TIMEOUT_INTERACTIVE_S * 1000,
                    emb.TIMEOUT_BATCH_S * 1000], seen


def test_a_silent_server_gives_up_as_embedding_unavailable():
    srv, port, held = _silent_server()
    real = genai.Client

    def redirected(*a, **kw):
        # the redirect replaces the client's http_options entirely: the
        # per-request timeout must still apply
        kw["http_options"] = {"base_url": "http://127.0.0.1:%d/" % port}
        return real(*a, **kw)
    out = {}
    try:
        with _set(genai, Client=redirected), \
                _set(embed.GeminiEmbedder, TIMEOUT_INTERACTIVE_S=1):
            emb = _embedder()

            def call():
                t0 = time.monotonic()
                try:
                    emb.encode_task(["q"], "query")
                    out["r"] = "returned"
                except embed.EmbeddingUnavailable:
                    out["r"] = "EmbeddingUnavailable"
                except Exception as e:                   # noqa: BLE001
                    out["r"] = type(e).__name__
                out["s"] = time.monotonic() - t0
            th = threading.Thread(target=call, daemon=True)
            th.start()
            th.join(15)
    finally:
        srv.close()
        for c in held:
            c.close()
    assert not th.is_alive(), "still blocked after 15 s with a 1 s timeout"
    assert out.get("r") == "EmbeddingUnavailable", out


def test_a_daily_quota_is_not_retried():
    calls, sleeps = [], []

    def fake(model, contents, config):
        calls.append(1)
        raise RuntimeError("429 RESOURCE_EXHAUSTED. Quota exceeded for metric "
                           "EmbedContentRequestsPerDayPerProjectPerModel")
    emb = _embedder()
    with _set(emb.client.models, embed_content=fake), \
            _set(time, sleep=sleeps.append):
        try:
            emb.encode_task(["q"], "query")
            raised = False
        except embed.EmbeddingUnavailable:
            raised = True
    assert raised and calls == [1] and sleeps == [], (raised, calls, sleeps)


def canary():
    srv, port, held = _silent_server()
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout=2)
        s.settimeout(0.5)
        try:
            s.recv(1)
            silent = False
        except socket.timeout:
            silent = True
        s.close()
    finally:
        srv.close()
        for c in held:
            c.close()
    print("  canary silent_server  a read times out=%s  [%s]"
          % (silent, "DETECTED" if silent else "MISSED"))
    return silent


def test_canary_fires():
    assert canary()


def main():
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
