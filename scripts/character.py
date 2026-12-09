"""The felt-plush character peeking over the overview card, with a breathing bob and a blink.

The cut-out (assets/character/peek.webp, made by tools/cut_character.py) is embedded as a
data URI: an SVG shown through <img> may not load anything external. Geometry below is in
the asset's own pixels; the asset is drawn at half size (it is 2x for retina screens).
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path

ASSET = Path(__file__).resolve().parent.parent / "assets" / "character" / "peek.webp"
ASSET_W, ASSET_H = 202, 196
DRAW_SCALE = 0.5
VISIBLE_H = 89  # on-card px of head and collar above the card edge at rest
BOB_PX = 3  # rise and fall of the breathing loop
PEEK_H = VISIBLE_H + BOB_PX  # transparent space the overview card needs above it
LASH = "#3A2417"  # the eyebrow brown


@dataclass(frozen=True)
class Eye:
    cx: float
    cy: float
    rx: float
    ry: float
    lid: str  # felt sampled around this eye (the left side of the face is lit)


# Larger than each eye (white included): the lid's soft edge starts at 80% of its radius,
# which is beyond the eye, so a closed lid hides the eye completely.
EYES = (Eye(61.5, 113.1, 17.0, 16.2, "#F7C083"), Eye(131.1, 112.2, 18.3, 15.8, "#F0B478"))

CSS = (
    ".peek{animation:bob 4.8s ease-in-out infinite}"
    "@keyframes bob{0%,100%{transform:translateY(0)}50%{transform:translateY(-3px)}}"
    ".lid{transform-box:fill-box;transform-origin:50% 0;transform:scaleY(0);animation:blink 5.6s infinite}"
    "@keyframes blink{0%,90%,100%{transform:scaleY(0)}92.5%{transform:scaleY(1)}95%{transform:scaleY(0)}}"
    "@media (prefers-reduced-motion:reduce){.peek,.lid{animation:none}}"
)


def load_data_uri(path: Path = ASSET) -> str | None:
    """The cut-out as a data URI, or None when it is missing or not a WebP file."""
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if raw[:4] != b"RIFF" or raw[8:12] != b"WEBP":
        return None
    return "data:image/webp;base64," + base64.b64encode(raw).decode("ascii")


def _lid(index: int, eye: Eye) -> str:
    lash_y = eye.cy + eye.ry * 0.3
    grad = f"lid{index}"
    return (f'<radialGradient id="{grad}"><stop offset="0.8" stop-color="{eye.lid}"/>'
            f'<stop offset="1" stop-color="{eye.lid}" stop-opacity="0"/></radialGradient>'
            f'<g class="lid"><ellipse cx="{eye.cx}" cy="{eye.cy}" rx="{eye.rx}" ry="{eye.ry}" fill="url(#{grad})"/>'
            f'<path d="M{eye.cx - eye.rx * 0.72:.1f} {lash_y:.1f}Q{eye.cx:.1f} {eye.cy + eye.ry * 0.8:.1f} '
            f'{eye.cx + eye.rx * 0.72:.1f} {lash_y:.1f}" fill="none" stroke="{LASH}" stroke-width="3.2" '
            f'stroke-linecap="round"/></g>')


def render_peek(centre_x: float, card_top: float, data_uri: str) -> str:
    """Character centred on `centre_x`, its collar hidden behind a card starting at `card_top`."""
    left = centre_x - ASSET_W * DRAW_SCALE / 2
    top = card_top - VISIBLE_H
    return (f'<g transform="translate({left:.1f} {top:.1f})"><g class="peek"><g transform="scale({DRAW_SCALE})">'
            f'<image href="{data_uri}" width="{ASSET_W}" height="{ASSET_H}"/>'
            + "".join(_lid(i, eye) for i, eye in enumerate(EYES))
            + "</g></g></g>")
