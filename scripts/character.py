"""The felt-plush character sitting on the overview card's top edge, feet over its front.

He is a paper puppet cut from one photo (tools/cut_character.py): body, soles, waving arm
(and the sleeve end over it), head, pupils and brows are separate layers, each moved by its own CSS animation. As the card
loads (that is, when someone opens the profile) he perks up, waves and says hello; after that
he idles through a loop of small things a seated toy might do: a curious tilt of the head,
swinging feet, a look down at the numbers he sits on, a glance aside, a short wave. Breathing
and blinking run on their own clocks, so the whole never visibly repeats.

Everything rests exactly as photographed, so with no animation (reduced motion, or a viewer
that does not animate SVG) he simply sits. The layers are embedded as data URIs, because an
SVG shown through <img> may not load anything external. Geometry is in the layers' own px:
they are drawn at half size, being 2x for retina screens.
"""
from __future__ import annotations

import base64
import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from svg import esc
from theme import Theme

ASSET_DIR = Path(__file__).resolve().parent.parent / "assets" / "character"
RIG_FILE = "layers.json"
LAYERS = ("body", "foot-l", "foot-r", "arm", "sleeve", "pupils", "head", "brows")
DRAW_SCALE = 0.5
BREATHE = 1.018  # vertical stretch at the top of a breath, anchored at the seat
HOP = 7.0  # layer px he leaves the seat by in his little jump
HEAD_RISE = 3.0  # layer px the head lifts off the neck at most
SIT_H = 144  # transparent space above the card, in card px; a taller figure is refused
LIMIT = 10_000  # no coordinate of a 224 px figure is anywhere near this
LASH = "#3A2417"  # the eyebrow brown
MOUTH = "#4A2317"  # inside of the open mouth
HEX = re.compile(r"#[0-9A-Fa-f]{6}")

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
    lid: tuple[float, float, float, float]  # cx cy rx ry; larger than the eye, so a closed lid hides it
    felt: str  # felt sampled around this eye (the left side of the face is lit)
    white: tuple[float, float, float, float]  # the white behind the pupil, seen through the head


@dataclass(frozen=True)
class Rig:
    """Where the layers go and what they turn about, as measured by the cutting tool."""
    width: int
    height: int
    seat_y: float  # the shirt hem: this line sits on the card's top edge, legs and feet in front
    arm_pivot: tuple[float, float]  # inside the sleeve, so the arm's root stays hidden as it turns
    neck: tuple[float, float]
    eyes: tuple[Eye, ...]
    eye_white: str
    mouth: tuple[tuple[float, float], ...]  # the smile, a cubic Bezier
    mouth_drop: float
    boxes: dict[str, tuple[int, int, int, int]]  # layer -> x, y, width, height


@dataclass(frozen=True)
class Character:
    rig: Rig
    images: dict[str, str]  # layer -> data URI


# ------------------------------------------------------------- choreography --

ARRIVAL = 6.0  # seconds: the hello, once
LOOP = 36.0  # seconds: the idle loop that follows, forever
Step = tuple[float, ...]  # (seconds, value, ...)

# layer px and degrees; every track starts and ends at rest (zeros)
_HEAD_IN = ((0.5, 0, 0), (0.85, 0, -HEAD_RISE), (1.3, 3, -1), (3.5, 3, -1), (4.2, 0, 0))  # turn, drop
_HEAD = ((2.0, 0, 0), (2.6, -4, 0), (4.6, -4, 0), (5.2, 0, 0),  # curious tilt
         (13.0, 0, 0), (13.5, 0, 4), (15.8, 0, 4), (16.15, 0, -2), (17.4, 0, -2), (17.9, 0, 0),  # reads, looks up
         (21.1, 0, 0), (21.6, 3, 0), (22.8, 3, 0), (23.4, 0, 0),  # glance aside
         (26.0, 0, 0), (26.4, 3, -1), (27.8, 3, -1), (28.3, 0, 0))  # short wave
_LOOK = ((2.3, 0, 0), (2.55, -3.5, -0.5), (4.4, -3.5, -0.5), (4.7, 0, 0),
         (13.0, 0, 0), (13.3, 0, 2.5), (13.9, -2, 2.5), (14.7, 2, 2.5), (15.5, -1, 2.5), (15.9, 0, 2.5), (16.1, 0, 0),
         (21.0, 0, 0), (21.25, 3.5, 0), (22.6, 3.5, 0), (22.9, 0, 0))
_BROW_IN = ((0.5, 0), (0.8, -4), (3.4, -4), (3.9, 0))
_BROW = ((2.4, 0), (2.7, -2.5), (4.5, -2.5), (4.9, 0), (16.0, 0), (16.2, -4), (17.5, -4), (17.9, 0),
         (26.1, 0), (26.35, -3), (27.8, -3), (28.2, 0))
_HOP_IN = ((0.5, 0), (0.7, -HOP + 1), (0.9, 0))
_HOP = ((16.15, 0), (16.4, -HOP), (16.65, 0), (16.85, -3), (17.05, 0))
_SWAY = ((7.5, 0), (7.8, 1.2), (8.4, -1.2), (9.0, 1.2), (9.6, -1.2), (10.1, 0))
_KICK_L = ((7.5, 0), (7.8, -4), (8.1, 0), (8.7, 0), (9.0, -4), (9.3, 0), (31.0, 0), (31.4, -4), (31.9, 0))
_KICK_R = ((8.1, 0), (8.4, -4), (8.7, 0), (9.3, 0), (9.6, -4), (9.9, 0), (32.0, 0), (32.4, -4), (32.9, 0))
_ARM_IN = ((0.96, 0), (1.44, -26), (1.86, -8), (2.28, -26), (2.7, -8), (3.12, -26), (3.6, 0))
_ARM = ((26.0, 0), (26.4, -24), (26.8, -8), (27.2, -24), (27.7, 0))
_TALK_IN = ((1.15, 1), (1.4, 0), (1.55, 1), (1.8, 0), (1.95, 1), (2.3, 0), (2.5, 1), (2.8, 0))  # open, shut
_TALK = ((16.25, 1), (17.4, 0))


def _turn_drop(turn: float, drop: float) -> str:
    return f"transform:translate(0,{drop:g}px) rotate({turn:g}deg)"


def _shift(dx: float, dy: float) -> str:
    return f"transform:translate({dx:g}px,{dy:g}px)"


def _lift(dy: float) -> str:
    return f"transform:translate(0,{dy:g}px)"


def _turn(turn: float) -> str:
    return f"transform:rotate({turn:g}deg)"


def _show(opacity: float) -> str:
    return f"opacity:{opacity:g}"


@dataclass(frozen=True)
class Track:
    """One moving part: what it does on arrival and what it does in the idle loop."""
    cls: str
    style: Callable[..., str]  # values of a step -> CSS declaration
    arrival: tuple[Step, ...] = ()
    idle: tuple[Step, ...] = ()
    timing: str = "ease-in-out"


TRACKS = (
    Track("hop", _lift, _HOP_IN, _HOP),
    Track("sway", _turn, (), _SWAY),
    Track("kick-l", _lift, (), _KICK_L),
    Track("kick-r", _lift, (), _KICK_R),
    Track("arm", _turn, _ARM_IN, _ARM),
    Track("head", _turn_drop, _HEAD_IN, _HEAD),
    Track("look", _shift, (), _LOOK),
    Track("brow", _lift, _BROW_IN, _BROW),
    Track("talk", _show, _TALK_IN, _TALK, timing="step-end"),
)


def _percent(seconds: float, total: float) -> str:
    return f"{seconds / total * 100:.2f}".rstrip("0").rstrip(".") + "%"


def keyframes(name: str, total: float, steps: tuple[Step, ...], style: Callable[..., str]) -> str:
    """@keyframes from (seconds, values...) steps; a rest frame is added at 0% and at 100%
    unless a step is already there."""
    rest = (0,) * (len(steps[0]) - 1)
    timeline = [(0.0, *rest)] if steps[0][0] > 0 else []
    timeline += list(steps)
    if steps[-1][0] < total:
        timeline.append((total, *rest))
    return f"@keyframes {name}{{" + "".join(f"{_percent(t, total)}{{{style(*values)}}}" for t, *values in timeline) + "}"


def _track_css(track: Track) -> str:
    runs, frames = [], []
    if track.arrival:
        runs.append(f"{track.cls}-in {ARRIVAL:g}s {track.timing} 1")
        frames.append(keyframes(f"{track.cls}-in", ARRIVAL, track.arrival, track.style))
    if track.idle:
        runs.append(f"{track.cls} {LOOP:g}s {track.timing} {ARRIVAL:g}s infinite")
        frames.append(keyframes(track.cls, LOOP, track.idle, track.style))
    return f".{track.cls}{{animation:{','.join(runs)}}}" + "".join(frames)


ANIMATED = ("breathe", "lid", "hello", *(track.cls for track in TRACKS))
CSS = (
    f".breathe{{animation:breathe 4.8s ease-in-out infinite}}"
    f"@keyframes breathe{{0%,100%{{transform:scaleY(1)}}50%{{transform:scaleY({BREATHE})}}}}"
    # one blink, then a double one; lids rest open, so no animation means open eyes
    ".lid{transform-box:fill-box;transform-origin:50% 0;transform:scaleY(0);animation:blink 9.2s infinite}"
    "@keyframes blink{0%,27%,30%,70%,73%,75%,78%,100%{transform:scaleY(0)}28.5%,71.5%,76.5%{transform:scaleY(1)}}"
    + "".join(_track_css(track) for track in TRACKS) +
    f".hello{{animation:hello {ARRIVAL:g}s ease-out 1 both}}"
    "@keyframes hello{0%,16%{opacity:0;transform:scale(.8)}21%,84%{opacity:1;transform:scale(1)}"
    "92%,100%{opacity:0;transform:scale(1)}}"
    "@media (prefers-reduced-motion:reduce){" + ",".join(f".{cls}" for cls in ANIMATED) + "{animation:none}}"
)


# ------------------------------------------------------------------ loading --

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


def _number(value: object, whole: bool = False) -> float:
    """A plain number of sensible size (NaN and infinities fail the comparison), or ValueError:
    these go into the SVG as coordinates."""
    kinds = (int,) if whole else (int, float)
    if isinstance(value, bool) or not isinstance(value, kinds) or not -LIMIT < value < LIMIT:
        raise ValueError("not a usable number")
    return value


def _numbers(value: object, count: int, whole: bool = False) -> tuple[float, ...]:
    if not isinstance(value, list) or len(value) != count:
        raise ValueError("wrong shape")
    return tuple(_number(item, whole) for item in value)


def _colour(value: object) -> str:
    if not isinstance(value, str) or not HEX.fullmatch(value):
        raise ValueError("not a colour")
    return value


def parse_rig(data: object) -> Rig:
    """The cutting tool's geometry, checked; ValueError, KeyError or TypeError if it is not that."""
    width, height = _numbers(data["size"], 2, whole=True)
    eyes = tuple(Eye(_numbers(eye["lid"], 4), _colour(eye["felt"]), _numbers(eye["white"], 4))
                 for eye in data["eyes"])
    boxes = {}
    for name in LAYERS:
        x, y, w, h = _numbers(data["layers"][name], 4, whole=True)
        if min(x, y) < 0 or min(w, h) < 1 or x + w > width or y + h > height:
            raise ValueError("layer outside the figure")
        boxes[name] = (x, y, w, h)
    rig = Rig(width, height, _number(data["seat_y"]), _numbers(data["arm_pivot"], 2),
              _numbers(data["neck"], 2), eyes, _colour(data["eye_white"]),
              tuple(_numbers(point, 2) for point in data["mouth"]), _number(data["mouth_drop"]), boxes)
    if len(rig.eyes) != 2 or len(rig.mouth) != 4:
        raise ValueError("two eyes and a four-point smile expected")
    if not 0 < rig.seat_y <= height or headroom(rig) > SIT_H:
        raise ValueError("figure does not fit the space above the card")
    return rig


def headroom(rig: Rig) -> int:
    """Card px needed above the seat: the figure at the top of a breath, mid-hop, head lifted."""
    return math.ceil((rig.seat_y * BREATHE + HOP + HEAD_RISE) * DRAW_SCALE) + 1


def load_rig(path: Path) -> Rig | None:
    try:
        return parse_rig(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None


def _layer_uri(path: Path, size: tuple[int, int]) -> str | None:
    """A layer as a data URI, only if it is a WebP of the size the geometry was measured on."""
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if webp_size(raw) != size:
        return None
    return "data:image/webp;base64," + base64.b64encode(raw).decode("ascii")


def load_character(folder: Path = ASSET_DIR) -> Character | None:
    """Geometry and every layer, or None when anything is missing, not WebP, or of another
    size than the geometry says (no half a plush, and no plush with his eyes in the wrong place)."""
    rig = load_rig(folder / RIG_FILE)
    if rig is None:
        return None
    images = {name: _layer_uri(folder / f"sit-{name}.webp", rig.boxes[name][2:]) for name in LAYERS}
    return None if None in images.values() else Character(rig, images)


# ------------------------------------------------------------------ drawing --

def _image(character: Character, name: str, dx: float = 0.0, dy: float = 0.0, ident: str = "") -> str:
    x, y, width, height = character.rig.boxes[name]
    ident = f' id="{ident}"' if ident else ""
    return f'<image{ident} href="{character.images[name]}" x="{x - dx:g}" y="{y - dy:g}" width="{width}" height="{height}"/>'


def _lid(index: int, eye: Eye) -> str:
    cx, cy, rx, ry = eye.lid
    lash_y = cy + ry * 0.3
    grad = f"lid{index}"
    return (f'<radialGradient id="{grad}"><stop offset="0.8" stop-color="{eye.felt}"/>'
            f'<stop offset="1" stop-color="{eye.felt}" stop-opacity="0"/></radialGradient>'
            f'<g class="lid"><ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="url(#{grad})"/>'
            f'<path d="M{cx - rx * 0.72:.1f} {lash_y:.1f}Q{cx:.1f} {cy + ry * 0.8:.1f} '
            f'{cx + rx * 0.72:.1f} {lash_y:.1f}" fill="none" stroke="{LASH}" stroke-width="3.2" '
            f'stroke-linecap="round"/></g>')


def _mouth(rig: Rig) -> str:
    """The open mouth: from the photographed smile down to a dropped lower lip. Hidden at rest."""
    (ax, ay), (bx, by), (cx, cy), (dx, dy) = rig.mouth
    drop = rig.mouth_drop
    return (f'<path class="talk" opacity="0" d="M{ax} {ay}C{bx} {by} {cx} {cy} {dx} {dy}'
            f'C{cx} {cy + drop:.1f} {bx} {by + drop:.1f} {ax} {ay}Z" fill="{MOUTH}"/>')


def _head(character: Character) -> str:
    """Whites, then the pupils, then the head over them (its eye holes mask the pupils as they
    move), then brows, mouth and lids; all of it tilts about the neck."""
    rig = character.rig
    nx, ny = rig.neck
    whites = "".join(f'<ellipse cx="{e.white[0]}" cy="{e.white[1]}" rx="{e.white[2]}" ry="{e.white[3]}" '
                     f'fill="{rig.eye_white}"/>' for e in rig.eyes)
    return (f'<g transform="translate({nx} {ny})"><g class="head"><g transform="translate({-nx} {-ny})">'
            f'{whites}<g class="look">{_image(character, "pupils")}</g>{_image(character, "head")}'
            f'<g class="brow">{_image(character, "brows")}</g>{_mouth(rig)}'
            + "".join(_lid(i, eye) for i, eye in enumerate(rig.eyes)) + "</g></g></g>")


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
    """The body's own silhouette, softened and dropped a little: where it falls on the card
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
    rig = character.rig
    card_top = card[1]
    left = centre_x - rig.width * DRAW_SCALE / 2
    to_layer = f"translate({-rig.width / 2} {-rig.seat_y})"  # the seat point becomes the origin
    pivot_x, pivot_y = rig.arm_pivot
    cx, cy, cw, ch = card
    figure = (f'<g transform="translate({centre_x:.1f} {card_top:.1f}) scale({DRAW_SCALE})">'
              f'<g class="hop"><g class="sway"><g class="breathe"><g transform="{to_layer}">'
              '<use href="#plush-body"/>'
              f'<g class="kick-l">{_image(character, "foot-l")}</g><g class="kick-r">{_image(character, "foot-r")}</g>'
              f'<g transform="translate({pivot_x} {pivot_y})"><g class="arm">'
              f'{_image(character, "arm", pivot_x, pivot_y)}</g></g>'
              f'{_image(character, "sleeve")}{_head(character)}'
              "</g></g></g></g></g>")
    shadow = (f'<g clip-path="url(#on-card)"><g transform="translate({left:.1f} '
              f'{card_top - rig.seat_y * DRAW_SCALE:.1f}) scale({DRAW_SCALE})">'
              '<use href="#plush-body" filter="url(#seat)"/></g></g>')
    defs = (f'<defs>{_image(character, "body", ident="plush-body")}'
            f'<clipPath id="on-card"><rect x="{cx}" y="{cy}" width="{cw}" height="{ch}"/></clipPath>'
            f"{_seat_shadow(theme)}</defs>")
    eye_level = card_top - (rig.seat_y - (rig.eyes[0].lid[1] + rig.eyes[1].lid[1]) / 2) * DRAW_SCALE
    return defs + shadow + figure + _bubble(left - 4, eye_level, theme)
