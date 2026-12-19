"""Direction B's colours: every text pair readable, and only roles in the CSS.

Runs standalone (python tests/test_theme_tokens.py) or under pytest. No
browser, no Streamlit run -- the arithmetic on ui_theme's tables. The
rendered page is measured in a real browser by test_button_contrast.py and
design_screens.py; this is the fast check that a palette edit cannot get
past.

  - every pair in ui_theme.TEXT_PAIRS, in both themes, and every header
    pair in ui_theme.VIEW_PAIRS, in both themes and every view (the band
    only, since the locked design), is at least 4.5:1 (WCAG 2.x, normal text)
  - assets/theme.css names roles only: no hex colour, no rgb()/hsl()
    colour, no gradient (the brief: "No gradients")
  - every var(--role) the stylesheet uses is a role ui_theme binds, so a
    typo cannot silently fall back to the browser's default colour

CONVENTION 3. The canary puts a failing pair into the light theme -- the
brand magenta #EC008C as button fill under white text, 4.25:1, the very
pair the button rules exist to avoid -- and the pair test must fail.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

MIN_RATIO = 4.5


def _pairs():
    """[(theme, view, text role, background role, ratio)]"""
    import ui_theme
    out = []
    for theme in ui_theme.THEMES:
        for fg, bg in ui_theme.TEXT_PAIRS:
            a, b = (ui_theme.resolve(theme, "band", r) for r in (fg, bg))
            out.append((theme, "-", fg, bg, ui_theme.contrast(a, b)))
        for view in ui_theme.VIEWS:
            for fg, bg in ui_theme.VIEW_PAIRS:
                a, b = (ui_theme.resolve(theme, view, r) for r in (fg, bg))
                out.append((theme, view, fg, bg, ui_theme.contrast(a, b)))
    return out


def test_every_text_pair_reaches_4_5():
    bad = [p for p in _pairs() if p[4] < MIN_RATIO]
    assert not bad, "; ".join(f"{t}/{v} {fg} on {bg}: {r:.2f}:1"
                              for t, v, fg, bg, r in bad)


def _css_without_comments():
    import ui_theme
    return re.sub(r"/\*.*?\*/", "", (ROOT / ui_theme.CSS_PATH).read_text(
        encoding="utf-8"), flags=re.S)


def test_the_stylesheet_names_roles_only():
    css = _css_without_comments()
    hexes = re.findall(r"#[0-9a-fA-F]{3,8}\b", css)
    assert not hexes, f"hex colours in theme.css: {sorted(set(hexes))}"
    fns = re.findall(r"\b(?:rgba?|hsla?)\(", css)
    assert not fns, "colour functions in theme.css"
    assert "gradient" not in css, "a gradient in theme.css"


def test_every_role_used_is_bound():
    import ui_theme
    css = _css_without_comments()
    used = set(re.findall(r"var\(--([a-z0-9-]+)", css))
    # Roles theme.css defines for itself (layout), and those ui_theme binds.
    own = set(re.findall(r"--([a-z0-9-]+)\s*:", css))
    bound = (set(ui_theme.THEMES["light"]) | set(ui_theme.VIEWS["band"])
             | set(ui_theme.TYPE["en"]) | {"font-head", "font-text", "lotus"})
    assert set(ui_theme.THEMES["light"]) == set(ui_theme.THEMES["dark"])
    assert set(ui_theme.TYPE["en"]) == set(ui_theme.TYPE["bn"])
    assert all(set(v) == set(ui_theme.VIEWS["band"])
               for v in ui_theme.VIEWS.values())
    missing = used - own - bound
    assert not missing, f"var() of roles nothing binds: {sorted(missing)}"


def canary():
    """Convention 3: white on the brand magenta (4.25:1) as the light
    theme's button must fail the pair test."""
    import ui_theme
    real = ui_theme.THEMES["light"]["btn"]
    ui_theme.THEMES["light"]["btn"] = "#EC008C"
    try:
        test_every_text_pair_reaches_4_5()
    except AssertionError:
        return True
    finally:
        ui_theme.THEMES["light"]["btn"] = real
    return False


def test_canary_fires():
    assert canary(), "the pair test passes with white on #EC008C"


def main():
    for t, v, fg, bg, r in sorted(_pairs(), key=lambda p: p[4])[:6]:
        print(f"    lowest: {t}/{v} {fg} on {bg} {r:.2f}:1")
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
