"""THE STYLE IS TWO BLOCKS (ui_theme.static_style, ui_theme.theme_style).

The theme's roles are now drawn after the static block, where they used to
come first, so a custom property defined in both would change which one
wins. None may be. And together the two blocks must carry every role the
one old block did, so the split cannot lose a colour (2026-12-10)."""
import re

import ui_theme

PROP = re.compile(r"(--[\w-]+)\s*:")


def _props(css):
    return set(PROP.findall(css))


def _combos():
    for theme in ui_theme.THEMES:
        for lang in ui_theme.TYPE:
            for view in ui_theme.VIEWS:
                yield theme, lang, view


def test_no_custom_property_is_defined_in_both_blocks():
    static = _props(ui_theme.static_style())
    for theme, lang, view in _combos():
        both = static & _props(ui_theme.theme_style(theme, lang, view))
        assert not both, (theme, lang, view, sorted(both))


def test_the_two_blocks_carry_every_role_the_old_block_did():
    static = _props(ui_theme.static_style())
    for theme, lang, view in _combos():
        old = _props(ui_theme.page_style(theme, lang, view))
        new = static | _props(ui_theme.theme_style(theme, lang, view))
        assert old == new, (theme, lang, view, sorted(old ^ new))

