"""ui_deco.py -- the locked design's decoration, as HTML strings.

Drifting stars, the needle stitch, the nakshi lotus, kantha rows and the
framed photo (design/final-reference). Every piece is decorative and
aria-hidden; every colour comes from assets/theme.css through currentColor
or a class, never from here. Positions come from seeded randomness, the
same generator the reference uses, so every rerun draws the same picture.

Convention 1: importing this module reads no file and writes none.
"""
import base64
import html
import math
from functools import lru_cache
from pathlib import Path

# THE OFFICIAL STITCH CURVE, in viewBox 0 0 900 310 (the brief, 2.3).
STITCH_D = ("M0 310 C60 220 140 175 260 155 C380 135 470 150 585 152 "
            "C720 160 850 90 900 0")
# Per page, the reference's values: the SVG is scaled to its width, so the
# stroke and the dash are scaled back to read the same on screen; the
# needle is scaled with them.
SEW = {"home": ("2.05", "7 4.2 1.4 4.2", "0.682"),
       "faq": ("3.18", "10 6 2 6", "1.059"),
       "quiz": ("3.25", "10 6 2 6", "1.084")}
# Stars per page and the reference's seeds; the phone shows the first 20.
STARS = {"home": (22, 7, 8), "faq": (42, 11, 10), "quiz": (42, 31, 10)}


def stars(page):
    """The hero's drifting dots: the reference's generator (an LCG with
    the page's seed), so they sit where the mockup has them. -> html"""
    n, seed, top = STARS[page]
    state = [seed]

    def rnd():
        state[0] = (state[0] * 9301 + 49297) % 233280
        return state[0] / 233280

    dots = []
    for i in range(n):
        size = 2 + int(rnd() * 3 + 0.5)
        x, y = rnd() * 100, top + rnd() * 80
        dur, delay = 6 + rnd() * 8, -rnd() * 8
        extra = " far" if i >= 20 else ""        # hidden on a phone
        dots.append(f'<span class="bfa-star{extra}" style="left:{x:.1f}%;'
                    f'top:{y:.1f}%;width:{size}px;height:{size}px;'
                    f'animation-duration:{dur:.1f}s;'
                    f'animation-delay:{delay:.1f}s"></span>')
    return '<div class="bfa-stars" aria-hidden="true">' + "".join(dots) + "</div>"


def needle_stitch(page, sewn):
    """The stitch line, anchored to the band's bottom (theme.css places it
    per page). Not yet `sewn`: a mask reveals it over 2.6s while a needle
    travels the curve and fades -- once. Sewn: the line, drawn, still; so a
    rerun never sews it again. -> html"""
    sw, dash, scale = SEW[page]
    line = (f'<g fill="none" stroke="currentColor" stroke-width="{sw}" '
            f'stroke-linecap="round" stroke-dasharray="{dash}"%s>'
            f'<path d="{STITCH_D}"/></g>')
    if sewn:
        body = line % ""
    else:
        mid = f"bfa-sew-{page}"
        body = (f'<defs><mask id="{mid}" maskUnits="userSpaceOnUse" x="-40" '
                f'y="-40" width="980" height="390"><path class="bfa-sew-mask" '
                f'pathLength="1" d="{STITCH_D}" fill="none" stroke="white" '
                f'stroke-width="16"/></mask></defs>'
                + line % f' mask="url(#{mid})"'
                + f'<g class="bfa-needle" opacity="0"><g transform="scale({scale})">'
                '<path d="M-14 0 L10 0" stroke="currentColor" stroke-width="2.6" '
                'stroke-linecap="round"/><ellipse cx="-11" cy="0" rx="3" '
                'ry="1.6" fill="none" stroke="currentColor" stroke-width="1.2"/>'
                '</g><animateMotion dur="2.6s" begin="0.7s" fill="freeze" '
                'rotate="auto" keyPoints="0;1" keyTimes="0;1" calcMode="spline" '
                f'keySplines=".45 0 .3 1" path="{STITCH_D}"/>'
                '<animate attributeName="opacity" values="0;1;1;0" '
                'keyTimes="0;.05;.95;1" dur="2.6s" begin="0.7s" fill="freeze"/>'
                '</g>')
    return (f'<svg class="bfa-sew {page}" viewBox="0 0 900 310" '
            f'aria-hidden="true" focusable="false">{body}</svg>')


@lru_cache(maxsize=None)
def lotus(cls):
    """The eight-petal stitched flower: an empty span that theme.css draws
    with the --lotus mask (ui_theme.root_vars, once per page), so the FAQ's
    48 rows do not each carry the drawing. -> html"""
    return f'<span class="bfa-lotus {cls}" aria-hidden="true"></span>'


def kantha(rows, width=680, height=112, cls=""):
    """Wavy running-stitch rows: a sine of wavelength 240. `rows` is
    [(y, amplitude, phase, class)]; theme.css colours each class. -> html"""
    lines = []
    for y, amp, phase, rc in rows:
        pts = " ".join(f"{x},{y + amp * math.sin(2 * math.pi * x / 240 + phase):.1f}"
                       for x in range(0, width + 1, 8))
        lines.append(f'<polyline class="{rc}" points="{pts}"/>')
    return (f'<svg class="bfa-kantha {cls}" viewBox="0 0 {width} {height}" '
            f'preserveAspectRatio="none" aria-hidden="true" '
            f'focusable="false">{"".join(lines)}</svg>')


@lru_cache(maxsize=None)
def _uri(path, mtime):
    mime = {".webp": "image/webp", ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg", ".png": "image/png"}[Path(path).suffix.lower()]
    return f"data:{mime};base64," + base64.b64encode(
        Path(path).read_bytes()).decode("ascii")


def framed_photo(path, alt, credit, cls, img_cls=""):
    """A BRAC photo in a white frame with its credit, tilted by `cls`
    (theme.css). Its real colours: no overlay. '' when the file is absent,
    never a broken-image icon. `alt` and `credit` are escaped. -> html"""
    p = Path(path)
    if not p.exists():
        return ""
    img = (f'<img class="{img_cls}" src="{_uri(str(p), p.stat().st_mtime)}" '
           f'alt="{html.escape(alt, quote=True)}">')
    return (f'<figure class="bfa-frame {cls}">{img}'
            f'<figcaption>{html.escape(credit)}</figcaption></figure>')
