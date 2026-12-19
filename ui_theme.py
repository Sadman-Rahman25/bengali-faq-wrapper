"""ui_theme.py -- Direction B: the colours, the fonts and the page's <style>.

ONE PLACE TO CORRECT. Every colour the page uses is a ROLE here, per theme;
assets/theme.css names roles only (var(--ink)) and never a hex. The app's
own Light/Dark switch picks the theme, per session, by binding the roles in
a :root block -- Streamlit's server theme (.streamlit/config.toml) is shared
by every session and cannot follow one viewer's switch.

THE VALUES ARE THE DIRECTION B BRIEF'S (2026-11-24), not derived here. The
brand book's own codes among them: #EC008C (magenta), #4D4F53 (grey),
#80379B (purple, the Dabi mark) and #007161 (teal, the Progoti mark).
#B8006B is BRAND.md 3.3's approved text tint. The dark theme is the
brief's and, like the old one, needs brand-team approval.

CONTRAST. Every pair in TEXT_PAIRS must reach 4.5:1 in both themes;
tests/test_theme_tokens.py measures them, and tests/test_button_contrast.py
measures the rendered page in a real browser.

Importing this module reads no file and writes none (Convention 1).
"""
import base64
from pathlib import Path

CSS_PATH = Path("assets/theme.css")
# The nakshi lotus (currentColor line art), bound as --lotus: a mask
# theme.css fills with the accent role.
LOTUS_PATH = Path("assets/nakshi-lotus.svg")

# ------------------------------------------------------------------ colours
THEMES = {
    # THE LOCKED DESIGN (design/final-reference, 2026-11-25). Text roles are
    # measured by tests/test_theme_tokens.py: 4.5:1 or it fails.
    "light": {
        "bg": "#FFFFFF",          # the page
        "card": "#FFFFFF",        # question card, search card, open FAQ item
        "ink": "#231F20",
        "muted": "#4D4F53",
        "surface": "#F5F2F6",     # FAQ items, "In the manual"
        "surface-2": "#F3F0F4",   # grey tiles, "This round", quiz options
        "tint": "#FBEFF6",        # pink tiles, hover
        "line": "#ECE8ED",        # hairlines
        "brand": "#EC008C",       # focus ring, small accents -- never text
        "accent": "#B8006B",      # links and magenta text
        "band": "#B8006B",        # the header band and each page's hero
        "band-glass": "#C22480",  # the language pill and theme button
        "on-band": "#FFFFFF",
        "band-illus": "#FBDDEE",  # the illustration, on the band
        "stitch": "#FFFFFF", "stitch-op": ".9",
        "btn": "#B8006B", "btn-ink": "#FFFFFF",
        "nav": "#FBEFF6", "nav-ink": "#B8006B",   # the phone tab bar's pill
        "logo": "#FFFFFF",        # white, reversed out of the band
        "dabi": "#80379B", "progoti": "#007161",  # programme marks
        # amber: "From the product list", a product's status pill and box
        "pill": "#FFF1D6", "pill-ink": "#6B4100",
        "inverse": "#231F20", "inverse-ink": "#FFFFFF",  # dark tiles
        "inverse-muted": "#D9D4DA", "inverse-line": "#231F20",
        "chip-dark": "#3A323E",   # topic chips on the dark tile
        "chip-dabi": "#80379B", "chip-progoti": "#007161",  # their marks
        "inverse-btn": "#FFFFFF", "inverse-btn-ink": "#231F20",
        "right": "#B8006B", "right-ink": "#FFFFFF",  # quiz: the right tile
        "right-key": "#FFFFFF", "right-key-ink": "#B8006B",
        "wrong": "#231F20", "wrong-ink": "#FFFFFF",  # quiz: your wrong tile
        "dim": "#5E6065",         # quiz: the options not picked, after
        "key": "#FFFFFF", "key-ink": "#231F20",  # A-D keys, step numbers
        "todo": "#DCD6DD",        # quiz: a question still to do
        "fb-right": "#FBEFF6", "fb-wrong": "#F3F0F4",
        "fb-head-right": "#B8006B", "fb-head-wrong": "#231F20",
        "next": "#231F20", "next-ink": "#FFFFFF",  # the quiz's Next button
        "field": "#F5F2F6",       # text inputs inside cards
        "hl": "#FCD9EC", "hl-ink": "#231F20",      # the clause highlight
        "frame": "#FFFFFF", "frame-ink": "#4D4F53",  # framed photo, caption
        "photo-filter": "none",
        # The seam inside boxes (nakshi katha hem), by the box it sits in.
        "seam-grey": "#D6C6D9", "seam-pink": "#E9AED0",
        "seam-dark": "rgba(255, 255, 255, .32)",
        "seam-right": "rgba(255, 255, 255, .55)",
        "seam-wrong": "rgba(255, 255, 255, .3)",
        # Shadows: a faint magenta tint in light mode.
        "shadow": ("0 28px 60px -20px rgba(92, 0, 52, .38), "
                   "0 2px 6px rgba(35, 31, 32, .08)"),
        "shadow-tile": ("0 1px 2px rgba(35, 31, 32, .06), "
                        "0 18px 34px -22px rgba(92, 0, 52, .32)"),
        "shadow-dark": ("0 2px 4px rgba(0, 0, 0, .18), "
                        "0 22px 40px -22px rgba(0, 0, 0, .6)"),
        "shadow-hover": ("0 2px 4px rgba(35, 31, 32, .08), "
                         "0 26px 44px -22px rgba(92, 0, 52, .45)"),
        "shadow-item": ("0 1px 2px rgba(35, 31, 32, .05), "
                        "0 12px 24px -20px rgba(92, 0, 52, .35)"),
        "shadow-photo": ("0 2px 4px rgba(0, 0, 0, .16), "
                         "0 32px 54px -22px rgba(40, 0, 22, .65)"),
        # Status: active teal, suspended brick red (BRAND.md 3.2, 3.3).
        "ok": "#E4F2EE", "ok-ink": "#00594C",
        "risk": "#F8E6E6", "risk-ink": "#A41E22",
    },
    "dark": {
        "bg": "#1A151C",
        "card": "#241E27",
        "ink": "#F4EEF3",
        "muted": "#B8AEBB",
        "surface": "#241E27",
        "surface-2": "#241E27",
        "tint": "#2E1A28",
        "line": "#3A323E",
        "brand": "#FF8CCB",
        "accent": "#FF8CCB",
        "band": "#4A0A2E",
        "band-glass": "#6B1F4A",
        "on-band": "#FFFFFF",
        "band-illus": "#FBDDEE",
        "stitch": "#FFFFFF", "stitch-op": ".7",
        "btn": "#D1007E", "btn-ink": "#FFFFFF",
        "nav": "#3A1830", "nav-ink": "#FF8CCB",
        "logo": "#FFFFFF",
        "dabi": "#B275C9", "progoti": "#4FB8A4",
        "pill": "#3A2E14", "pill-ink": "#FFD58A",
        "inverse": "#2A232D", "inverse-ink": "#FFFFFF",
        "inverse-muted": "#D9D4DA", "inverse-line": "#2A232D",
        "chip-dark": "#3A323E",
        "chip-dabi": "#80379B", "chip-progoti": "#007161",
        "inverse-btn": "#D1007E", "inverse-btn-ink": "#FFFFFF",
        "right": "#D1007E", "right-ink": "#FFFFFF",
        "right-key": "#241E27", "right-key-ink": "#FF8CCB",
        "wrong": "#F4EEF3", "wrong-ink": "#1A151C",
        "dim": "#B8AEBB",
        "key": "#3A323E", "key-ink": "#F4EEF3",
        "todo": "#3A323E",
        "fb-right": "#3A1830", "fb-wrong": "#2A232D",
        "fb-head-right": "#FF8CCB", "fb-head-wrong": "#F4EEF3",
        # Next: magenta in dark mode, as every main action there.
        "next": "#D1007E", "next-ink": "#FFFFFF",
        "field": "#1A151C",
        "hl": "#6B1F4A", "hl-ink": "#FFFFFF",
        "frame": "#EDE6EC", "frame-ink": "#4D4F53",
        "photo-filter": "brightness(.92)",
        "seam-grey": "rgba(255, 255, 255, .14)",
        "seam-pink": "rgba(255, 140, 203, .35)",
        "seam-dark": "rgba(255, 255, 255, .32)",
        "seam-right": "rgba(255, 255, 255, .55)",
        "seam-wrong": "rgba(26, 21, 28, .25)",
        # Shadows: black only in dark mode, no tint.
        "shadow": ("0 28px 60px -20px rgba(0, 0, 0, .65), "
                   "0 2px 6px rgba(0, 0, 0, .24)"),
        "shadow-tile": ("0 2px 4px rgba(0, 0, 0, .4), "
                        "0 20px 40px -20px rgba(0, 0, 0, .7)"),
        "shadow-dark": ("0 2px 4px rgba(0, 0, 0, .4), "
                        "0 20px 40px -20px rgba(0, 0, 0, .7)"),
        "shadow-hover": ("0 2px 4px rgba(0, 0, 0, .45), "
                         "0 26px 44px -20px rgba(0, 0, 0, .8)"),
        "shadow-item": ("0 1px 2px rgba(0, 0, 0, .15), "
                        "0 12px 24px -20px rgba(0, 0, 0, .59)"),
        "shadow-photo": ("0 2px 4px rgba(0, 0, 0, .16), "
                         "0 32px 54px -22px rgba(0, 0, 0, .7)"),
        "ok": "#00594C", "ok-ink": "#E4F2EE",
        "risk": "#A41E22", "risk-ink": "#F8E6E6",
    },
}
DEFAULT_THEME = "light"

# THE HEADER: the magenta band on every page (the locked design) -- white
# logo, white nav with a 3px white underline under the open tab, the
# language pill and theme button in glass. One view; the name stays so the
# callers that pass it need not change.
VIEWS = {
    "band": {
        "top-bg": "var(--band)", "top-ink": "var(--on-band)",
        "top-logo": "var(--on-band)", "top-rule": "var(--band)",
        "tab-ink": "var(--on-band)", "tab-on-ink": "var(--on-band)",
        "tab-on-bg": "var(--band)", "tab-line": "var(--on-band)",
        "seg-bg": "var(--band-glass)", "seg-ink": "var(--on-band)",
        "seg-on-bg": "#FFFFFF", "seg-on-ink": "var(--band)",
    },
}

# Every role pair that carries text: (text role, background role). Measured
# by tests/test_theme_tokens.py in both themes, 4.5:1 or it fails.
TEXT_PAIRS = (
    ("ink", "bg"), ("ink", "card"), ("ink", "surface"), ("ink", "surface-2"),
    ("ink", "tint"), ("ink", "field"),
    ("muted", "bg"), ("muted", "card"), ("muted", "surface"),
    ("muted", "surface-2"), ("muted", "tint"), ("muted", "field"),
    ("accent", "bg"), ("accent", "card"), ("accent", "surface"),
    ("accent", "surface-2"), ("accent", "tint"), ("accent", "key"),
    ("on-band", "band"), ("on-band", "band-glass"), ("btn-ink", "btn"),
    ("nav-ink", "nav"), ("pill-ink", "pill"),
    ("inverse-ink", "inverse"), ("inverse-muted", "inverse"),
    ("inverse-ink", "chip-dark"), ("inverse-ink", "chip-dabi"),
    ("inverse-ink", "chip-progoti"), ("inverse-btn-ink", "inverse-btn"),
    ("right-ink", "right"), ("right-key-ink", "right-key"),
    ("wrong-ink", "wrong"), ("dim", "surface-2"), ("key-ink", "key"),
    ("fb-head-right", "fb-right"), ("fb-head-wrong", "fb-wrong"),
    ("ink", "fb-right"), ("ink", "fb-wrong"), ("muted", "fb-right"),
    ("muted", "fb-wrong"), ("next-ink", "next"), ("hl-ink", "hl"),
    ("frame-ink", "frame"), ("ok-ink", "ok"), ("risk-ink", "risk"),
)
# The same, for the header roles.
VIEW_PAIRS = (("top-ink", "top-bg"), ("tab-ink", "top-bg"),
              ("tab-on-ink", "tab-on-bg"), ("seg-ink", "seg-bg"),
              ("seg-on-ink", "seg-on-bg"))


def resolve(theme, view, role):
    """A role's colour in one theme and view, following var() references.
    -> '#RRGGBB'"""
    roles = dict(THEMES[theme], **VIEWS[view])
    v = roles[role]
    while v.startswith("var(--"):
        v = roles[v[6:-1]]
    return v

# -------------------------------------------------------------------- fonts
# PILOT FONTS, PENDING BRAC COMMUNICATIONS APPROVAL (docs/BRAND.md 4.2).
# The brand fonts are Helvetica Neue and Kohinoor Bangla; neither has a web
# licence on this machine. FONT_SET = "brand" puts the brand stacks back in
# one line, and loads nothing from Google.
#
# THE ORDER IS THE MECHANISM. Neither Latin face has Bengali glyphs, so the
# browser falls through to Hind Siliguri per character: one stack serves a
# mixed English/Bangla line.
FONT_SET = "pilot"
FONTS = {
    "pilot": {
        "head": ('"Bricolage Grotesque", "Hind Siliguri", Arial, '
                 'sans-serif'),
        "text": '"Anek Latin", "Hind Siliguri", Arial, sans-serif',
        "import": ("https://fonts.googleapis.com/css2"
                   "?family=Anek+Latin:wght@400;500;600;700"
                   "&family=Bricolage+Grotesque:wght@700;800"
                   "&family=Hind+Siliguri:wght@400;600;700"
                   "&display=swap"),
    },
    "brand": {
        "head": '"Helvetica Neue", Arial, "Kohinoor Bangla", sans-serif',
        "text": '"Helvetica Neue", Arial, "Kohinoor Bangla", sans-serif',
        "import": "",
    },
}

# Per interface language. Bengali sits larger than Latin at the same point
# size and needs more leading: its matras and descenders collide at a
# leading Latin handles comfortably (BRAND.md 4: 1.4 body, 1.0-1.25 heads).
#
# THE BIG HEADING, per page (the locked reference): Home 92px, the FAQ
# 84px, the quiz 80px in English, set solid and tracked tight. Bangla is
# never tracked and never set solid (line-height >= 1.2), so it sits
# smaller to take the same room. 44-52px on a phone. `brand-w` is the room
# the logo, the divider and the app's name take on the tab row's left end.
# `hw` is every other heading's weight; `track`/`track-2` their tracking.
TYPE = {
    "en": {"chrome": "15px", "small": "13px", "leading": "1.45",
           "head-leading": "0.95", "h2-leading": "1.05",
           "h1-home": "92px", "h1-faq": "84px", "h1-quiz": "80px",
           "h1-quiz-w": "min-content",   # "Test / yourself."
           "h1-md": "68px", "h1-sm": "48px",
           # from 1280px (theme.css's wide-screen block)
           "h1-wide": "clamp(84px, 6vw, 132px)",
           "h1-weight": "800", "h1-track": "-0.036em",
           "hw": "800", "track": "-0.033em", "track-2": "-0.025em",
           "brand-w": "270px"},
    "bn": {"chrome": "16px", "small": "14px", "leading": "1.65",
           "head-leading": "1.25", "h2-leading": "1.3",
           "h1-home": "68px", "h1-faq": "62px", "h1-quiz": "58px",
           "h1-quiz-w": "auto",
           "h1-md": "52px", "h1-sm": "40px",
           # English's, at the 68:92 the Bangla home heading keeps to it
           "h1-wide": "clamp(62px, 4.44vw, 98px)",
           "h1-weight": "700", "h1-track": "0",
           "hw": "700", "track": "0", "track-2": "0",
           "brand-w": "300px"},
}


def luminance(hex_colour):
    """WCAG 2.x relative luminance of '#RRGGBB'. -> float"""
    h = hex_colour.lstrip("#")
    out = []
    for i in (0, 2, 4):
        v = int(h[i:i + 2], 16) / 255
        out.append(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
    return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]


def contrast(a, b):
    """WCAG 2.x contrast ratio of two '#RRGGBB' colours. -> float"""
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def root_vars(theme, lang, view="band", lotus=True):
    """The :root block binding theme.css's roles to one theme, one
    interface language and one header view. -> str

    lotus=False leaves out --lotus, the one role that is the same in every
    theme and language (a 3 KB image): static_style() carries it instead."""
    fonts = FONTS[FONT_SET]
    roles = dict(THEMES[theme])
    roles.update(VIEWS[view])
    roles.update(TYPE[lang])
    roles["font-head"] = fonts["head"]
    roles["font-text"] = fonts["text"]
    if lotus:
        roles["lotus"] = _lotus_mask()
    body = " ".join(f"--{k}: {v};" for k, v in roles.items())
    # color-scheme: the scrollbars, autofill and caret follow the theme.
    scheme = "dark" if theme == "dark" else "light"
    return f":root {{ {body} color-scheme: {scheme}; }}"


def _lotus_mask():
    """assets/nakshi-lotus.svg as a CSS url(). -> str"""
    b64 = base64.b64encode(LOTUS_PATH.read_bytes()).decode("ascii")
    return f'url("data:image/svg+xml;base64,{b64}")'


def css():
    """assets/theme.css as it is on disk now. Read on every run (it is
    small), so a change shows on the next rerun without a restart."""
    return CSS_PATH.read_text(encoding="utf-8")


def theme_style(theme, lang, view):
    """THE PART OF THE STYLE THAT A SWITCH CHANGES: the roles bound to one
    theme and language, about 4 KB. -> str

    WHY THE STYLE IS TWO BLOCKS (2026-12-09). It was one <style> of ~96 KB:
    the font @import, these roles and all of theme.css. A theme or language
    switch changed a few hundred bytes of it, but Streamlit replaced the
    whole element, so the browser dropped and re-parsed 96 KB of CSS,
    re-ran the @import and restyled every element on every switch -- the
    lag officers saw on the light/dark and BN/EN switches. Now this block
    changes and static_style() never does: Streamlit sends an unchanged
    element as unchanged, and the browser keeps the parsed stylesheet and
    the loaded fonts. Drawn FIRST, as root_vars was inside page_style, so
    the cascade is the same (no name is defined in both; a test checks)."""
    return f"<style>{root_vars(theme, lang, view, lotus=False)}</style>"


def static_style():
    """THE PART THAT NEVER CHANGES within a deployment: the font @import,
    the lotus and theme.css. Byte-identical across themes and languages, so
    a switch leaves it alone. -> str"""
    imp = FONTS[FONT_SET]["import"]
    head = f"@import url('{imp}');\n" if imp else ""
    return (f"<style>{head}:root {{ --lotus: {_lotus_mask()}; }}\n"
            f"{css()}</style>")


def page_style(theme, lang, view):
    """The page's <style> block. -> str

    THE @import COMES FIRST. CSS ignores an @import that follows any other
    rule, so it cannot sit inside theme.css after the :root block.
    `view` is "band", the only header the locked design has (every page
    opens on the magenta band); kept as a key for VIEWS."""
    imp = FONTS[FONT_SET]["import"]
    # NOT html-escaped: a <style> element's text is never entity-decoded,
    # so "&amp;" would reach the URL and Google would drop every family
    # after the first. The URL is a constant of this file.
    head = f"@import url('{imp}');\n" if imp else ""
    return (f"<style>{head}{root_vars(theme, lang, view)}\n{css()}</style>")
