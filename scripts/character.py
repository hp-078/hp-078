"""The felt-plush character sitting on the overview card's top edge, feet over its front.

He breathes and blinks; once, as the card loads (that is, when someone opens the profile),
he waves his arm while a speech bubble says hello. The layers (made once by
tools/cut_character.py) are embedded as data URIs, because an SVG shown through <img> may
not load anything external. Geometry is in the layers' own px: they are drawn at half size,
being 2x for retina screens.
"""
from __future__ import annotations

import base64
import math
from dataclasses import dataclass
from pathlib import Path

from svg import esc
from theme import Theme

ASSET_DIR = Path(__file__).resolve().parent.parent / "assets" / "character"
LAYERS = ("body", "arm", "sleeve")
ASSET_W, ASSET_H = 224, 303
DRAW_SCALE = 0.5
SEAT_Y = 271  # the shirt hem: this line sits on the card's top edge, legs and feet in front
ARM_PIVOT = (200.0, 233.9)  # inside the sleeve, so the arm's root stays hidden as it turns
BREATHE = 1.018  # vertical stretch at the top of a breath, anchored at the seat
SIT_H = math.ceil(SEAT_Y * DRAW_SCALE * BREATHE) + 1  # transparent space needed above the card
LASH = "#3A2417"  # the eyebrow brown

GREETING = "Hi, thanks for stopping by!"
GREETING_PX = 14
GREETING_W = 177  # measured in the embedded semibold face at 14px; re-measure if GREETING changes
BUBBLE_PAD = 14
BUBBLE_W = GREETING_W + 2 * BUBBLE_PAD
BUBBLE_H = 34
BUBBLE_R = 10
TAIL_W = 9


@dataclass(frozen=True)
class Eye:
    cx: float
    cy: float
    rx: float
    ry: float
    lid: str  # felt sampled around this eye (the left side of the face is lit)


# Larger than each eye (white included): the lid's soft edge starts at 80% of its radius,
# which is beyond the eye, so a closed lid hides the eye completely.
EYES = (Eye(65.4, 129.0, 20.0, 19.1, "#F7C083"), Eye(147.3, 127.9, 21.6, 18.6, "#F0B478"))


@dataclass(frozen=True)
class Character:
    """The three layers as data URIs: body (arm removed), arm, and the sleeve end over it."""
    body: str
    arm: str
    sleeve: str


# One six-second arrival: three flaps of the arm, and the bubble shown meanwhile. The arm
# rests where the photo has it, so with no animation he simply sits; the bubble stays hidden.
_ARM_FRAMES = ((0, 0), (16, 0), (24, -26), (31, -8), (38, -26), (45, -8), (52, -26), (60, 0), (100, 0))
CSS = (
    f".breathe{{animation:breathe 4.8s ease-in-out infinite}}"
    f"@keyframes breathe{{0%,100%{{transform:scaleY(1)}}50%{{transform:scaleY({BREATHE})}}}}"
    ".lid{transform-box:fill-box;transform-origin:50% 0;transform:scaleY(0);animation:blink 5.6s infinite}"
    "@keyframes blink{0%,90%,100%{transform:scaleY(0)}92.5%{transform:scaleY(1)}95%{transform:scaleY(0)}}"
    ".arm{animation:wave 6s ease-in-out 1 both}"
    "@keyframes wave{" + "".join(f"{pct}%{{transform:rotate({turn}deg)}}" for pct, turn in _ARM_FRAMES) + "}"
    ".hello{animation:hello 6s ease-out 1 both}"
    "@keyframes hello{0%,16%{opacity:0;transform:scale(.8)}21%,84%{opacity:1;transform:scale(1)}"
    "92%,100%{opacity:0;transform:scale(1)}}"
    "@media (prefers-reduced-motion:reduce){.breathe,.lid,.arm,.hello{animation:none}}"
)


def webp_size(raw: bytes) -> tuple[int, int] | None:
    """Canvas size from a WebP header (extended, lossless or lossy), or None if it is not one."""
    if len(raw) < 20 or raw[:4] != b"RIFF" or raw[8:12] != b"WEBP":
        return None
    chunk, data = raw[12:16], raw[20:]
    if chunk == b"VP8X" and len(data) >= 10:
        return int.from_bytes(data[4:7], "little") + 1, int.from_bytes(data[7:10], "little") + 1
    if chunk == b"VP8L" and len(data) >= 5 and data[0] == 0x2F:
        bits = int.from_bytes(data[1:5], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if chunk == b"VP8 " and len(data) >= 10 and data[3:6] == b"\x9d\x01\x2a":
        return int.from_bytes(data[6:8], "little") & 0x3FFF, int.from_bytes(data[8:10], "little") & 0x3FFF
    return None


def _layer_uri(path: Path) -> str | None:
    """A layer as a data URI, only if it is a WebP of the size the geometry above was measured on."""
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if webp_size(raw) != (ASSET_W, ASSET_H):
        return None
    return "data:image/webp;base64," + base64.b64encode(raw).decode("ascii")


def load_character(folder: Path = ASSET_DIR) -> Character | None:
    """All three layers, or None when any is missing, not WebP, or resized (no half a plush,
    and no plush whose eyelids, seat and arm joint would land in the wrong places)."""
    uris = [_layer_uri(folder / f"sit-{name}.webp") for name in LAYERS]
    return None if None in uris else Character(*uris)


def _lid(index: int, eye: Eye) -> str:
    lash_y = eye.cy + eye.ry * 0.3
    grad = f"lid{index}"
    return (f'<radialGradient id="{grad}"><stop offset="0.8" stop-color="{eye.lid}"/>'
            f'<stop offset="1" stop-color="{eye.lid}" stop-opacity="0"/></radialGradient>'
            f'<g class="lid"><ellipse cx="{eye.cx}" cy="{eye.cy}" rx="{eye.rx}" ry="{eye.ry}" fill="url(#{grad})"/>'
            f'<path d="M{eye.cx - eye.rx * 0.72:.1f} {lash_y:.1f}Q{eye.cx:.1f} {eye.cy + eye.ry * 0.8:.1f} '
            f'{eye.cx + eye.rx * 0.72:.1f} {lash_y:.1f}" fill="none" stroke="{LASH}" stroke-width="3.2" '
            f'stroke-linecap="round"/></g>')


def _bubble_path(left: float, top: float, right: float, bottom: float) -> str:
    r, mid = BUBBLE_R, (top + bottom) / 2
    return (f"M{left + r} {top}H{right - r}Q{right} {top} {right} {top + r}V{mid - 5}L{right + TAIL_W} {mid + 1}"
            f"L{right} {mid + 4}V{bottom - r}Q{right} {bottom} {right - r} {bottom}H{left + r}"
            f"Q{left} {bottom} {left} {bottom - r}V{top + r}Q{left} {top} {left + r} {top}Z")


def _bubble(tip_x: float, tip_y: float, theme: Theme) -> str:
    """Speech bubble whose tail tip is at (tip_x, tip_y); it scales in from that tip."""
    right, top = -TAIL_W, -BUBBLE_H / 2 - 1
    left, bottom = right - BUBBLE_W, top + BUBBLE_H
    path = _bubble_path(left, top, right, bottom)
    inset = 3.5
    return (f'<g transform="translate({tip_x:.1f} {tip_y:.1f})"><g class="hello" opacity="0">'
            f'<path d="{path}" fill="{theme.bg}" stroke="{theme.border}" stroke-linejoin="round"/>'
            f'<path d="{path}" filter="url(#felt)"/>'
            f'<rect x="{left + inset}" y="{top + inset}" width="{BUBBLE_W - 2 * inset}" '
            f'height="{BUBBLE_H - 2 * inset}" rx="{BUBBLE_R - inset}" fill="none" stroke="{theme.stitch}" '
            f'stroke-width="1" stroke-dasharray="4 3" stroke-linecap="round"/>'
            f'<text x="{left + BUBBLE_W / 2:.1f}" y="{(top + bottom) / 2 + 5:.1f}" font-size="{GREETING_PX}" '
            f'font-weight="600" fill="{theme.text}" text-anchor="middle">{esc(GREETING)}</text>'
            "</g></g>")


def _seat_shadow(theme: Theme) -> str:
    """The figure's own silhouette, softened and dropped a little: where it falls on the card
    (legs, feet, the seat along the edge) it grounds him. Clipped to the card by the caller."""
    blur = 3.0 / DRAW_SCALE  # 3 card px, in layer px
    return (f'<filter id="seat" x="-10%" y="-10%" width="120%" height="125%">'
            f'<feGaussianBlur in="SourceAlpha" stdDeviation="{blur}"/><feOffset dy="{2.5 / DRAW_SCALE}" result="b"/>'
            f'<feFlood flood-color="{theme.shadow}" flood-opacity="{theme.shadow_alpha}"/>'
            f'<feComposite in2="b" operator="in"/></filter>')


def render_sitting(centre_x: float, card: tuple[float, float, float, float],
                   character: Character, theme: Theme) -> str:
    """The plush seated at `centre_x` on the top edge of `card` (x, y, width, height, in canvas
    px), drawn in front of it; the seat shadow is confined to the card."""
    card_top = card[1]
    left = centre_x - ASSET_W * DRAW_SCALE / 2
    to_layer = f"translate({-ASSET_W / 2} {-SEAT_Y})"  # the seat point becomes the origin
    pivot_x, pivot_y = ARM_PIVOT
    cx, cy, cw, ch = card
    figure = (f'<g transform="translate({centre_x:.1f} {card_top:.1f}) scale({DRAW_SCALE})">'
              f'<g class="breathe"><g transform="{to_layer}">'
              '<use href="#plush-body"/>' + "".join(_lid(i, eye) for i, eye in enumerate(EYES)) +
              f'<g transform="translate({pivot_x} {pivot_y})"><g class="arm">'
              f'<image href="{character.arm}" x="{-pivot_x}" y="{-pivot_y}" width="{ASSET_W}" height="{ASSET_H}"/>'
              "</g></g>"
              f'<image href="{character.sleeve}" width="{ASSET_W}" height="{ASSET_H}"/>'
              "</g></g></g>")
    shadow = (f'<g clip-path="url(#on-card)"><g transform="translate({left:.1f} {card_top - SEAT_Y * DRAW_SCALE:.1f}) '
              f'scale({DRAW_SCALE})"><use href="#plush-body" filter="url(#seat)"/></g></g>')
    defs = (f'<defs><image id="plush-body" href="{character.body}" width="{ASSET_W}" height="{ASSET_H}"/>'
            f'<clipPath id="on-card"><rect x="{cx}" y="{cy}" width="{cw}" height="{ch}"/></clipPath>'
            f"{_seat_shadow(theme)}</defs>")
    eye_level = card_top - (SEAT_Y - (EYES[0].cy + EYES[1].cy) / 2) * DRAW_SCALE
    return defs + shadow + figure + _bubble(left - 4, eye_level, theme)
