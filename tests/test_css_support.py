"""The CSS works in the browsers officers use: Chrome/Edge 110+, Safari 16+
and Firefox 115+ (2026-11-27).

Banned from every CSS the app ships:
  - CSS anchor positioning (anchor-name, position-anchor, anchor()): Chrome
    125+ and Safari 26+ only. The clause tile drew its connector with it,
    and in an officer's browser the tile fell apart.
  - :has(): Firefox only from 121.
Container queries are not banned (Firefox 110+, Safari 16+), but the app
no longer uses any.

Scanned: every .css file under assets/; the <style> the app writes into the
page (ui_theme.page_style) in every theme and language; and every inline
style="..." in the app's Python. CSS comments are stripped first: a comment
may say what is banned.

CONVENTION 3. The canary scans a fixture holding each banned form, and one
holding them only in a comment: the first must be caught, the second not.

Runs standalone (python tests/test_css_support.py) or under pytest.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

BANNED = {
    "anchor positioning": re.compile(r"anchor-name|position-anchor|anchor\("),
    ":has()": re.compile(r":has\("),
}
_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_STYLE_ATTR = re.compile(r"""style=\\?["']([^"'\\]*)""")


def found(css):
    """The banned features in a piece of CSS, comments aside. -> [name]"""
    css = _COMMENT.sub(" ", css or "")
    return sorted(name for name, rx in BANNED.items() if rx.search(css))


def sources():
    """{where: css} for everything the app styles itself with."""
    import ui_theme
    out = {str(p.relative_to(ROOT)): p.read_text(encoding="utf-8")
           for p in sorted((ROOT / "assets").rglob("*.css"))}
    for theme in ui_theme.THEMES:
        for lang in ui_theme.TYPE:
            for view in ui_theme.VIEWS:
                out[f"page_style({theme}, {lang}, {view})"] = (
                    ui_theme.page_style(theme, lang, view))
    for p in sorted(ROOT.glob("*.py")):
        attrs = _STYLE_ATTR.findall(p.read_text(encoding="utf-8"))
        if attrs:
            out[f"{p.name} style=..."] = "\n".join(attrs)
    return out


def test_no_css_too_new_for_the_officers_browsers():
    src = sources()
    assert any(k.startswith("page_style(") for k in src)
    bad = {k: found(v) for k, v in src.items() if found(v)}
    assert not bad, bad


def canary():
    caught = all(found(x) for x in (
        ".a { anchor-name: --x; }",
        ".b { position: absolute; left: anchor(--x right); }",
        ".c { position-anchor: --x; }",
        ".d:has(> .e) { margin: 0; }"))
    quiet = not found("/* no anchor-name, no anchor(), no :has() */ .a { }")
    ok = caught and quiet
    print("  canary css_support  banned forms caught: %s, comments ignored: "
          "%s  [%s]" % (caught, quiet, "DETECTED" if ok else "MISSED"))
    return ok


def test_canary_fires():
    assert canary()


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
                print("  FAIL", name, "--", str(e)[:300])
    sys.exit(1 if fails else 0)
