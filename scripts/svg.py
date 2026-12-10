"""SVG building blocks shared by every card: the felt card frame, text, icons, marks."""
from __future__ import annotations

import re
from collections.abc import Sequence
from html import escape

from fonts import font_css
from theme import FONT, ICONS, Theme

CARD_RADIUS = 14
STITCH_INSET = 7
BAR_GAP = 2  # surface gap between touching marks

# Characters XML 1.0 forbids; one of them in an API string would break the whole image.
_NOT_XML = re.compile("[^\u0009\u000a\u000d -퟿-�\U00010000-\U0010ffff]")


def esc(value: object) -> str:
    return escape(_NOT_XML.sub("", str(value)), quote=True)


def clip(value: str, limit: int) -> str:
    """Shorten free text from an API so it cannot run off the card."""
    return value if len(value) <= limit else value[: limit - 1].rstrip() + "…"


def text(x: float, y: float, content: str, *, size: float, fill: str, weight: int = 400,
         anchor: str = "start", cls: str = "") -> str:
    klass = f' class="{cls}"' if cls else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}"{klass}>{content}</text>')


def tspan(content: str, *, size: float | None = None, fill: str | None = None, weight: int | None = None,
          dx: float | None = None) -> str:
    pairs = (("dx", dx), ("font-size", size), ("fill", fill), ("font-weight", weight))
    attrs = "".join(f' {name}="{value}"' for name, value in pairs if value is not None)
    return f"<tspan{attrs}>{esc(content)}</tspan>"


def icon(name: str, x: float, y: float, size: float, fill: str) -> str:
    return (f'<svg x="{x:.1f}" y="{y:.1f}" width="{size}" height="{size}" viewBox="0 0 16 16">'
            f'<path fill="{fill}" d="{ICONS[name]}"/></svg>')


def column(x: float, base: float, width: float, height: float, fill: str) -> str:
    """A column rounded at its data end and square on the baseline."""
    r = min(4.0, width / 2, height)
    top = base - height
    return (f'<path fill="{fill}" d="M{x:.2f} {base:.2f}V{top + r:.2f}Q{x:.2f} {top:.2f} {x + r:.2f} {top:.2f}'
            f'H{x + width - r:.2f}Q{x + width:.2f} {top:.2f} {x + width:.2f} {top + r:.2f}V{base:.2f}Z"/>')


def segmented_bar(x: float, y: float, width: float, height: float,
                  parts: Sequence[tuple[float, str]], clip_id: str) -> str:
    """Thin part-to-whole bar: fully rounded ends, 2px surface gaps, zero parts draw nothing."""
    visible = [(share, colour) for share, colour in parts if share > 0]
    usable = width - BAR_GAP * (len(visible) - 1)
    out = [f'<clipPath id="{clip_id}"><rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{height / 2}"/></clipPath>',
           f'<g clip-path="url(#{clip_id})">']
    cursor = x
    for share, colour in visible:
        w = max(share * usable, 1.0)
        out.append(f'<rect x="{cursor:.2f}" y="{y}" width="{w:.2f}" height="{height}" fill="{colour}"/>')
        cursor += w + BAR_GAP
    out.append("</g>")
    return "".join(out)


def card(width: int, height: int, theme: Theme, title: str, desc: str, body: Sequence[str],
         margin_left: int = 0, margin_right: int = 0, margin_top: int = 0,
         front: Sequence[str] = (), extra_css: str = "", radius: float = CARD_RADIUS) -> str:
    """A felt card: solid surface, faint felt grain, and a stitched seam inside the edge.

    The margins are transparent space around the card, so two half-width cards placed
    at 50% + 50% line up exactly with, and sit one gap below, a full-width card.
    `front` is drawn last, in canvas coordinates, over the card (the character seated
    on its top edge, feet over the front).
    """
    inner_w, inner_h = width - 2 * STITCH_INSET, height - 2 * STITCH_INSET
    # SVG clamps rx and ry separately, so an oversized radius would leave a pill's ends oval.
    outer_r, stitch_r = min(radius, (height - 1) / 2), min(radius - STITCH_INSET + 2, inner_h / 2)
    canvas_w, canvas_h = width + margin_left + margin_right, height + margin_top
    return "".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{canvas_w}" height="{canvas_h}" '
        f'viewBox="0 0 {canvas_w} {canvas_h}" role="img" aria-labelledby="title desc">',
        f'<title id="title">{esc(title)}</title><desc id="desc">{esc(desc)}</desc>',
        "<defs>",
        '<filter id="felt" x="0" y="0" width="100%" height="100%">',
        '<feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="3" seed="7" stitchTiles="stitch"/>',
        f'<feColorMatrix type="matrix" values="0 0 0 0 0.5  0 0 0 0 0.35  0 0 0 0 0.2  {theme.grain} 0 0 0 0"/>',
        '<feComposite in2="SourceAlpha" operator="in"/>',
        "</filter>",
        "</defs>",
        f"<style>{font_css()}text{{font-family:{FONT};}} .num{{font-variant-numeric:tabular-nums;}}{extra_css}</style>",
        f'<g transform="translate({margin_left} {margin_top})">',
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="{outer_r}" '
        f'fill="{theme.bg}" stroke="{theme.border}"/>',
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="{outer_r}" filter="url(#felt)"/>',
        f'<rect x="{STITCH_INSET}" y="{STITCH_INSET}" width="{inner_w}" height="{inner_h}" '
        f'rx="{stitch_r}" fill="none" stroke="{theme.stitch}" stroke-width="1.25" '
        f'stroke-dasharray="5 4" stroke-linecap="round"/>',
        *body,
        "</g>",
        *front,
        "</svg>",
    ])
