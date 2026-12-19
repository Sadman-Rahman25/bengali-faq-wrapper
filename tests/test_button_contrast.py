"""Every button's label can be read, in both themes.

Runs standalone (python tests/test_button_contrast.py) or under pytest.
No provider call: the answer is a reviewed one from a stub (F-48, which has
a form to download), served by a real Streamlit on a free port and measured
in a real browser. Needs Playwright and Edge or Chromium (the dev .venv has
both; requirements.txt, which is what the cloud installs, does not) -- and
without them it is SKIPPED and says so, never passed.

WHY A BROWSER, NOT AppTest. The defect this was written for (2026-11-02: in
the dark theme the "Open it in the FAQ" button under a reviewed answer was
white, with near-white text) was in no rule the app wrote. The button had
no rule at all, so it kept Streamlit's light-base fill and took the dark
page's ink. Only the cascade knows that, and only a browser runs it.

WHAT IS MEASURED. Every visible button -- form, ordinary and download
buttons, link buttons, the two switches, the tabs -- and every expander
header, on the Ask tab (the answer), the FAQ tab (F-48 open, with its
download) and the quiz tab; light and dark; 1280px and 390px; in three
states:
  - ordinary: the mouse away
  - hover: the mouse on it
  - disabled: the `disabled` attribute set in the page. No button in the
    app is disabled today, so this is what one would look like. Not for
    tabs or expander headers, which Streamlit cannot disable.
For each run of label text: its colour and the colour behind it, each
composited through every ancestor's background and opacity, WCAG 2.x
contrast. Under 4.5:1 fails. Icon glyphs (Material Symbols) are not text
and are not measured. Hover and disabled are measured on one control of
each kind, not all 48 FAQ headers.
"""
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

MIN_RATIO = 4.5
FAQ_ID = "F-48"                  # a reviewed answer with a form to download
SIZES = {"1280": (1280, 900), "390": (390, 844)}
THEMES = ("light", "dark")


class Skip(Exception):
    """No browser to measure with."""


SCRIPT = """
import os, re, sys
sys.path.insert(0, {root!r})
os.chdir({root!r})
import app, faq
import streamlit as st
row = next(r for r in faq.load() if r["id"] == {faq_id!r})
app.ask = lambda q: {{"id": "D-test", "chunks": [], "meta": {{}},
                     "faq": {{"id": row["id"], "score": 0.95, "lang": "en",
                              "row": row, "view": faq.view(row, "en")}}}}
qp = st.query_params
st.session_state.setdefault("theme", qp.get("theme", "light"))
st.session_state.setdefault("asked", row["question_en"])
st.session_state.setdefault("faq_open", row["id"])
# THE CANARY'S PAGE (?canary=1): the stylesheet without its secondary-button
# rules -- the page as it was when the defect was reported. The stylesheet
# is assets/theme.css, read through ui_theme.css() (Direction B).
import ui_theme
if not hasattr(ui_theme, "_real_css"):
    ui_theme._real_css = ui_theme.css
ui_theme.css = ((lambda: re.sub({strip!r}, "", ui_theme._real_css(),
                                flags=re.S))
                if qp.get("canary") else ui_theme._real_css)
app.main()
"""
# The secondary-button rules: their comment, up to the next comment.
STRIP = r"/\* SECONDARY BUTTONS.*?(?=/\*)"

# Buttons, link buttons and expander headers that are on screen; each gets
# a data-bc number. -> [{i, what, sig, can_disable}]
TAG_JS = r"""() => {
  // A tab that is not showing keeps its elements, and their old numbers.
  document.querySelectorAll('[data-bc]').forEach(e => e.removeAttribute('data-bc'));
  // Tabs are not <button>s in 1.64 but div role="tab".
  const els = Array.from(document.querySelectorAll(
      'button, a[data-testid^="stBaseLinkButton"], [role="tab"], '
      + '[data-testid="stExpander"] summary'))
    .filter(e => e.checkVisibility() && e.getBoundingClientRect().width > 0)
    // The logo's home button (app.py go_home) is laid invisibly over the
    // logo and the app's name: its label is for screen readers only, and
    // what a person sees there is the logo and the name, not this text.
    .filter(e => !e.closest('.st-key-go_home'));
  return els.map((e, i) => {
    e.setAttribute('data-bc', i);
    const id = e.getAttribute('data-testid') || e.getAttribute('role')
             || e.tagName.toLowerCase();
    const key = (e.closest('[class*="st-key-"]')?.className.match(/st-key-\S+/) || [''])[0];
    return { i, what: id + ' "' + e.textContent.trim().slice(0, 40) + '"',
             sig: [e.tagName, id, e.getAttribute('aria-checked'),
                   e.getAttribute('aria-selected'), key].join('|'),
             can_disable: e.tagName === 'BUTTON' && e.getAttribute('role') !== 'tab' };
  });
}"""

# The contrast of each run of text in one control. -> [{text, ink, fg, bg,
# ratio, problems}]
MEASURE_JS = r"""(i) => {
  const t = document.querySelector('[data-bc="' + i + '"]');
  const parse = s => {
    const m = /^rgba?\(([^)]*)\)$/.exec((s || '').trim());
    if (!m) return null;
    const p = m[1].split(/[\s,\/]+/).filter(Boolean).map(parseFloat);
    return p.length >= 3 ? [p[0], p[1], p[2], p.length > 3 ? p[3] : 1] : null;
  };
  const over = (top, below) => [0, 1, 2].map(k => top[k] * top[3] + below[k] * (1 - top[3]));
  const lin = v => { v /= 255; return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
  const lum = c => 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2]);
  const ratio = (a, b) => { const x = lum(a), y = lum(b);
                            return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const out = [], seen = new Set();
  const walk = document.createTreeWalker(t, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    const el = n.parentElement;
    if (!n.data.trim() || seen.has(el)) continue;
    seen.add(el);
    const cs0 = getComputedStyle(el);
    if (el.closest('[data-testid="stIconMaterial"], svg') || /Material/i.test(cs0.fontFamily)
        || !el.checkVisibility()) continue;
    const chain = [];
    for (let e = el; e; e = e.parentElement) chain.unshift(e);
    const problems = new Set();
    // Layer by layer from the root: each background over what is below it,
    // and each element's opacity blending its whole subtree with what is
    // below -- the way the browser composites a group.
    const comp = (k, below, leaf) => {
      if (k === chain.length) return leaf ? over(leaf, below) : below;
      const cs = getComputedStyle(chain[k]);
      if (cs.backgroundImage !== 'none') problems.add('background image');
      if (cs.filter !== 'none' || cs.mixBlendMode !== 'normal') problems.add('filter or blend');
      const bg = parse(cs.backgroundColor);
      if (!bg) problems.add('colour ' + cs.backgroundColor);
      const res = comp(k + 1, bg ? over(bg, below) : below, leaf);
      const o = parseFloat(cs.opacity);
      return [0, 1, 2].map(j => o * res[j] + (1 - o) * below[j]);
    };
    const inkStr = cs0.webkitTextFillColor || cs0.color, ink = parse(inkStr);
    if (!ink) problems.add('colour ' + inkStr);
    const bg = comp(0, [255, 255, 255], null);
    const fg = comp(0, [255, 255, 255], ink || [0, 0, 0, 0]);
    out.push({ text: n.data.trim().slice(0, 50), ink: inkStr,
               fg: fg.map(Math.round), bg: bg.map(Math.round),
               ratio: ratio(fg, bg), problems: [...problems] });
  }
  return out;
}"""


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _Server:
    """The stub page, served by `streamlit run` on a free port."""

    def __init__(self):
        self.dir = Path(tempfile.mkdtemp())
        self.port = _free_port()
        script = self.dir / "s.py"
        script.write_text(SCRIPT.format(root=str(ROOT), faq_id=FAQ_ID,
                                        strip=STRIP), encoding="utf-8")
        self.log = open(self.dir / "server.log", "wb")
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", str(script),
             "--server.port", str(self.port), "--server.headless", "true",
             "--server.fileWatcherType", "none",
             "--browser.gatherUsageStats", "false"],
            cwd=ROOT, stdout=self.log, stderr=subprocess.STDOUT)
        self.url = f"http://127.0.0.1:{self.port}"
        deadline = time.time() + 120
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"{self.url}/_stcore/health",
                                            timeout=2) as r:
                    if r.read().strip() == b"ok":
                        return
            except OSError:
                time.sleep(0.5)
        self.close()
        raise AssertionError("the test's Streamlit server did not start")

    def close(self):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.log.close()
        shutil.rmtree(self.dir, ignore_errors=True)


def _browser(p):
    for kw in ({"channel": "msedge"}, {}):
        try:
            return p.chromium.launch(headless=True, **kw)
        except Exception:          # noqa: BLE001 -- try the next browser
            pass
    raise Skip("no Edge or Chromium for Playwright")


SETTLED_JS = """() => !document.querySelector('[data-stale="true"]')
    && !document.querySelector('[data-testid="stStatusWidget"]')"""


def _settle(page):
    """Wait out the rerun a tab click starts. Every tab is drawn on every
    run, so the new tab's content is on the page before the rerun ends; and
    while the script runs Streamlit dims each element (data-stale) to a
    third of its contrast. Measured then, a readable control fails."""
    page.wait_for_timeout(300)
    page.wait_for_function(SETTLED_JS, timeout=60000)
    page.wait_for_timeout(400)


def _measure_tab(page, where):
    """[(where, state, control, text, ratio, problems)] for one tab."""
    page.mouse.move(0, 0)
    page.wait_for_timeout(400)
    controls = page.evaluate(TAG_JS)
    rows = []
    for c in controls:
        for m in page.evaluate(MEASURE_JS, c["i"]):
            rows.append((where, "ordinary", c["what"], m))
    done = set()
    for c in controls:
        if c["sig"] in done:
            continue
        done.add(c["sig"])
        loc = page.locator(f'[data-bc="{c["i"]}"]')
        loc.hover()
        page.wait_for_timeout(400)
        for m in page.evaluate(MEASURE_JS, c["i"]):
            rows.append((where, "hover", c["what"], m))
        page.mouse.move(0, 0)
        if c["can_disable"]:
            loc.evaluate("e => { e.disabled = true; }")
            page.wait_for_timeout(400)
            for m in page.evaluate(MEASURE_JS, c["i"]):
                rows.append((where, "disabled", c["what"], m))
            loc.evaluate("e => { e.disabled = false; }")
    return rows


def measure(canary=False, themes=THEMES, sizes=tuple(SIZES)):
    """Every control, every state. -> [(where, state, control, m)]"""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise Skip("Playwright is not installed")
    server = _Server()
    rows = []
    try:
        with sync_playwright() as p:
            browser = _browser(p)
            for size in sizes:
                for theme in themes:
                    w, h = SIZES[size]
                    page = browser.new_page(viewport={"width": w, "height": h})
                    page.goto(f"{server.url}/?theme={theme}"
                              + ("&canary=1" if canary else ""))
                    page.wait_for_selector(".bfa-footer", timeout=120000)
                    page.wait_for_selector(".st-key-reviewed_open button",
                                           timeout=60000)
                    page.evaluate("() => document.fonts.ready")
                    rows += _measure_tab(page, f"{theme} {size}px ask")
                    if not canary:
                        page.get_by_role("tab", name="FAQ").click()
                        page.wait_for_selector(".bfa-faq-photo",
                                               state="visible")
                        _settle(page)
                        rows += _measure_tab(page, f"{theme} {size}px faq")
                        page.get_by_role("tab", name="Test yourself").click()
                        page.wait_for_selector(".qz-card", state="visible")
                        _settle(page)
                        rows += _measure_tab(page, f"{theme} {size}px quiz")
                    page.close()
            browser.close()
    finally:
        server.close()
    return rows


def failures(rows):
    return [r for r in rows if r[3]["ratio"] < MIN_RATIO or r[3]["problems"]]


def _say(r):
    where, state, what, m = r
    return (f"{where} {state} {what}: {m['ratio']:.2f}:1, text {m['fg']} on "
            f"{m['bg']}" + (f" ({', '.join(m['problems'])})"
                            if m["problems"] else ""))


def test_every_button_is_readable_in_both_themes():
    try:
        rows = measure()
    except Skip as e:
        _skip(str(e))
        return
    assert rows, "nothing was measured"
    kinds = {what.split(' "')[0] for _w, _s, what, _m in rows}
    # The controls this test exists for must have been found, or a passing
    # run could mean a selector that matched nothing.
    for needed in ("stBaseButton-secondary", "stBaseButton-primaryFormSubmit",
                   "summary", "stTab", "radio"):
        assert needed in kinds, f"no {needed} measured; found {sorted(kinds)}"
    bad = failures(rows)
    assert not bad, (f"{len(bad)} under {MIN_RATIO}:1 -- "
                     + "; ".join(_say(r) for r in bad[:12]))


def _skip(why):
    try:
        import pytest
        pytest.skip(why)
    except ImportError:
        raise Skip(why)


def canary():
    """Convention 3: with the secondary-button rules taken out -- the page
    as it was when the defect was reported -- the dark theme must fail, on
    the button under the reviewed answer."""
    import ui_theme
    if not re.search(STRIP, ui_theme.css(), flags=re.S):
        return False                     # nothing to take out: no canary
    bad = failures(measure(canary=True, themes=("dark",), sizes=("1280",)))
    return any("Open it in the FAQ" in r[2] for r in bad)


def test_canary_fires():
    try:
        fired = canary()
    except Skip as e:
        _skip(str(e))
        return
    assert fired, "the contrast test passes with the defect put back"


def setup_module(_module):
    # Done here and in main(), not at import (Convention 1).
    os.chdir(ROOT)


def main():
    setup_module(None)
    sys.stdout.reconfigure(encoding="utf-8")
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    bad = skipped = 0
    for t in tests:
        try:
            t()
            print(f"  ok    {t.__name__}")
        except Skip as e:
            skipped += 1
            print(f"  SKIP  {t.__name__}: {e}")
        except AssertionError as e:
            bad += 1
            print(f"  FAIL  {t.__name__}: {e}")
    print(f"{len(tests) - bad - skipped}/{len(tests)} passed"
          + (f", {skipped} SKIPPED -- not measured" if skipped else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    from console import utf8_stdio
    utf8_stdio()
    sys.exit(main())
