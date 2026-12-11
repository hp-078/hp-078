"""One-off dev tool: cut the sitting felt-plush avatar into the layers the card animates.

Not run by the Action (needs Pillow, numpy and OpenCV). Re-run only if the avatar changes:
    python scripts/tools/cut_character.py avatar.png assets/character
It writes one WebP per layer plus layers.json, the geometry scripts/character.py draws from
(layer boxes, joints, eyes, mouth), all in px of the 224-wide figure.

Method: flood-fill the white studio background from the image border, together with the
studio's soft floor shadow (light, nearly colourless grey; the felt is strongly coloured, so
a colour-spread limit separates the two). Enclosed whites such as the eye highlights survive.
A thin band at the edge is "colour to alpha" un-mixed so there is no halo on a dark page.

The figure is then a paper puppet. Each moving part is lifted onto its own layer and the
place it left is repainted with what would be behind it, so that a few px of movement show
felt, never a hole:
  body    torso and legs; the head, the waving arm and the soles are lifted off
  foot-l, foot-r   the soles, over legs repainted brown
  arm, sleeve      the waving arm turns about a point inside the sleeve; the sleeve's end
                   is drawn over it so the arm's root always disappears into it
  head    cut along the jaw; a shaded strip of chest is painted under the chin
  pupils  drawn *under* the head, seen through holes cut in it where the eyes are, so the
          head itself masks them as they look around
  brows   over skin repainted where they were
At rest the layers recompose the photo.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

WHITE = 254.0  # the studio background
NEAR_WHITE = 236  # every channel at or above this counts as background
SHADOW_MIN, SHADOW_SPREAD = 140, 50  # floor shadow: every channel >= MIN, max-min <= SPREAD
EDGE_BAND = 3  # px of soft edge to un-mix
OUT_W = 224  # figure width: 2x the 112 px it is drawn at, for retina screens

# Everything below is in px of the cropped figure at the avatar's own resolution
# (317 px wide for the 460 px avatar), traced on zoomed grids.
ARM = [(266, 343), (305, 317), (310, 316), (318, 318), (318, 373), (289, 373), (285, 366),
       (278, 362), (272, 357), (268, 351)]
SLEEVE = [(248, 320), (262, 347), (270, 346), (308, 320), (309, 313), (292, 298), (268, 309)]
POCKET = [(262, 341), (287, 336), (289, 352), (285, 367), (277, 363), (270, 357), (265, 349)]
ARM_PIVOT = (283.0, 331.0)
SHADE_TOP, SHADE_BOTTOM = (98, 62, 42), (62, 39, 28)  # torso side in the arm's shadow

# The head is everything above this line: along the jaw's shadow over the chest, then out
# through the background on both sides (the shirt's shoulders start lower).
JAW = [(0, 255), (79, 255), (82, 256), (92, 260), (105, 264), (125, 267), (150, 268), (175, 267),
       (192, 264), (205, 260), (222, 256), (232, 252), (317, 252)]
NECK = (150.0, 262.0)  # the head tilts about this point
CHIN = (84, 230)  # the jaw rests on the chest between these columns
CHIN_STRIP = 9  # px of chest repainted under the jaw at its middle, tapering to nothing at the ends
CHIN_SHADE = 0.78

EYE_BOXES = ((59, 160, 127, 215), (173, 160, 243, 215))  # left, right (as seen)
BROW_BOXES = ((48, 133, 130, 160), (170, 133, 255, 160))
SOLE_BOXES = ((21, 359, 110, 430), (207, 362, 292, 430))
SEAT_Y = 383.5  # the shirt hem: this line sits on the card's top edge
MOUTH = ((118, 213), (122, 232), (178, 232), (183, 212))  # the smile, as a cubic Bezier
MOUTH_DROP = 15  # how far the lower lip's control points drop when the mouth opens
LIDS = ((92.6, 182.6, 28.3, 27.0, "#F7C083"), (208.5, 181.0, 30.6, 26.3, "#F0B478"))  # cx cy rx ry felt
EYE_WHITE = "#F1E7DE"


def dilate(mask: np.ndarray, times: int = 1) -> np.ndarray:
    out = mask.copy()
    for _ in range(times):
        grown = out.copy()
        grown[1:] |= out[:-1]
        grown[:-1] |= out[1:]
        grown[:, 1:] |= out[:, :-1]
        grown[:, :-1] |= out[:, 1:]
        out = grown
    return out


def erode(mask: np.ndarray, times: int = 1) -> np.ndarray:
    return ~dilate(~mask, times)


def background_mask(candidate: np.ndarray) -> np.ndarray:
    """Candidate pixels connected to the image border (geodesic flood fill)."""
    bg = np.zeros_like(candidate)
    bg[0, :], bg[-1, :] = candidate[0, :], candidate[-1, :]
    bg[:, 0], bg[:, -1] = candidate[:, 0], candidate[:, -1]
    while True:
        grown = dilate(bg) & candidate
        if (grown == bg).all():
            return bg
        bg = grown


def cut(rgb: np.ndarray) -> np.ndarray:
    near_white = (rgb >= NEAR_WHITE).all(axis=2)
    shadow = (rgb.min(axis=2) >= SHADOW_MIN) & (rgb.max(axis=2) - rgb.min(axis=2) <= SHADOW_SPREAD)
    bg = background_mask(near_white | shadow)
    band = dilate(bg, EDGE_BAND) & ~bg

    alpha = np.ones(rgb.shape[:2])
    alpha[bg] = 0.0
    alpha[band] = ((WHITE - rgb) / WHITE).max(axis=2).clip(0.0, 1.0)[band]
    safe = np.where(alpha > 0.01, alpha, 1.0)[..., None]
    colour = ((rgb - WHITE * (1.0 - alpha[..., None])) / safe).clip(0, 255)
    return np.dstack([colour, alpha * 255.0]).round().astype(np.uint8)


def polygon(shape: tuple[int, int], points: list[tuple[int, int]], blur: float = 0.0) -> np.ndarray:
    """A polygon as an 8-bit mask the shape (rows, columns) of the figure."""
    mask = Image.new("L", (shape[1], shape[0]), 0)
    ImageDraw.Draw(mask).polygon(points, fill=255)
    return np.asarray(mask.filter(ImageFilter.GaussianBlur(blur)) if blur else mask)


def boxed(shape: tuple[int, int], box: tuple[int, int, int, int]) -> np.ndarray:
    mask = np.zeros(shape, bool)
    mask[box[1]:box[3], box[0]:box[2]] = True
    return mask


def largest(mask: np.ndarray) -> np.ndarray:
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=4)
    if count < 2:
        raise SystemExit("a part of the figure was not found; the avatar has changed too much")
    return labels == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))


def fill_holes(mask: np.ndarray) -> np.ndarray:
    return ~background_mask(~mask)


def felt_noise(shape: tuple[int, int], sigma: float, seed: int) -> np.ndarray:
    return np.random.default_rng(seed).normal(0.0, sigma, (*shape, 1))


def repaint(rgb: np.ndarray, unknown: np.ndarray, seed: int, sigma: float = 5.0) -> np.ndarray:
    """`rgb` with the unknown pixels grown in from the known ones, plus felt-like speckle."""
    filled = cv2.inpaint(rgb.astype(np.uint8), unknown.astype(np.uint8), 4, cv2.INPAINT_TELEA).astype(float)
    return np.clip(filled + felt_noise(unknown.shape, sigma, seed), 0, 255)


def shade(shape: tuple[int, int], seed: int = 7) -> np.ndarray:
    """The torso side behind the arm: a top-to-bottom darkening with felt-like speckle."""
    t = np.linspace(0.0, 1.0, shape[0])[:, None, None]
    base = np.array(SHADE_TOP) * (1 - t) + np.array(SHADE_BOTTOM) * t
    return np.clip(base + np.random.default_rng(seed).normal(0.0, 6.0, (*shape, 3)), 0, 255)


def part(figure: np.ndarray, mask: np.ndarray) -> np.ndarray:
    out = figure.copy()
    out[..., 3] = np.where(mask, figure[..., 3], 0)
    return out


def segment(figure: np.ndarray) -> dict[str, np.ndarray]:
    """The parts found by colour: eye sockets, pupils, brows and soles."""
    rgb = figure[..., :3].astype(int)
    shape = rgb.shape[:2]
    dark = rgb.max(axis=2) < 125
    white = (rgb.min(axis=2) > 185) & (rgb.max(axis=2) - rgb.min(axis=2) < 50)
    tan = (rgb[..., 0] > 200) & (rgb[..., 1] > 140) & (rgb[..., 2] < 175)
    sockets = np.zeros(shape, bool)
    discs = np.zeros(shape, bool)
    for box in EYE_BOXES:
        socket = fill_holes(largest((dark | white) & boxed(shape, box)))
        disc = dilate(erode(fill_holes(largest(dark & socket)), 4), 6)  # opening drops the thin outline
        sockets |= socket
        discs |= disc & socket
    brows = np.zeros(shape, bool)
    for box in BROW_BOXES:
        brows |= dark & boxed(shape, box) & ~dilate(sockets, 2)
    soles = [dilate(fill_holes(largest(tan & boxed(shape, box))), 2) for box in SOLE_BOXES]
    return {"sockets": sockets, "discs": discs, "brows": brows, "sole_l": soles[0], "sole_r": soles[1]}


def layers(figure: np.ndarray) -> dict[str, np.ndarray]:
    shape = figure.shape[:2]
    rgb, solid = figure[..., :3].astype(float), figure[..., 3] > 0
    found = segment(figure)
    arm, sleeve = polygon(shape, ARM) > 0, polygon(shape, SLEEVE) > 0
    head = (polygon(shape, JAW + [(shape[1], 0), (0, 0)]) > 0) & ~arm & ~sleeve
    soles = (found["sole_l"] | found["sole_r"]) & solid

    # body: no head, no arm, no soles; what they covered is repainted
    body = figure.copy()
    below = solid & ~head
    strip = head & solid & (polygon(shape, chin_strip()) > 0)
    chest = repaint(rgb, ~below, seed=11, sigma=4.0) * CHIN_SHADE
    body[..., :3] = np.where(strip[..., None], chest, body[..., :3])
    body[..., 3] = np.where(head & ~strip, 0, body[..., 3])
    legs = repaint(body[..., :3].astype(float), dilate(soles, 2) | ~(body[..., 3] > 0), seed=13, sigma=4.0)
    body[..., :3] = np.where(soles[..., None], legs, body[..., :3])
    pocket = np.minimum(polygon(shape, POCKET, blur=0.8), polygon(shape, ARM)) / 255.0
    body[..., 3] = np.where(arm, 0, body[..., 3])
    body[..., :3] = np.where(arm[..., None], shade(shape), body[..., :3])
    body[..., 3] = np.maximum(body[..., 3], (pocket * 255).astype(np.uint8) * arm)

    # head: brows lifted off (skin repainted), eye sockets opened onto the pupils layer below
    top = part(figure, head)
    brow_area = dilate(found["brows"], 3) & head & solid
    skin = repaint(rgb, dilate(brow_area, 1) | ~solid, seed=17)
    top[..., :3] = np.where(brow_area[..., None], skin, top[..., :3])
    holes = found["sockets"] & ~eye_outline(figure, found)
    top[..., 3] = np.where(holes, 0, top[..., 3])

    return {
        "body": body,
        "foot-l": part(figure, found["sole_l"] & solid),
        "foot-r": part(figure, found["sole_r"] & solid),
        "arm": part(figure, arm),
        "sleeve": part(figure, sleeve),
        "pupils": part(figure, found["discs"]),
        "head": top,
        "brows": part(figure, dilate(found["brows"], 2) & head),
    }


def chin_strip() -> list[tuple[float, float]]:
    """A lens along the jaw line: the chest that shows when the head tilts off it."""
    jaw = [(x, y) for x, y in JAW if CHIN[0] <= x <= CHIN[1]]
    span = CHIN[1] - CHIN[0]
    upper = [(x, y - CHIN_STRIP * np.sin(np.pi * (x - CHIN[0]) / span) ** 0.5) for x, y in jaw]
    return jaw + upper[::-1]


def eye_outline(figure: np.ndarray, found: dict[str, np.ndarray]) -> np.ndarray:
    """The dark pixels of the eye sockets that are not pupil: the thin outline, kept on the head."""
    dark = figure[..., :3].astype(int).max(axis=2) < 125
    return dark & found["sockets"] & ~found["discs"]


def geometry(scale: float, height: int, boxes: dict[str, list[int]], figure: np.ndarray) -> dict:
    def px(value: float) -> float:
        return round(value * scale, 1)

    found = segment(figure)
    eyes = []
    for box, (cx, cy, rx, ry, felt) in zip(EYE_BOXES, LIDS):
        ys, xs = np.nonzero(found["sockets"] & boxed(figure.shape[:2], box))
        eyes.append({"lid": [px(cx), px(cy), px(rx), px(ry)], "felt": felt,
                     "white": [px((xs.min() + xs.max()) / 2), px((ys.min() + ys.max()) / 2),
                               px((xs.max() - xs.min()) / 2 + 1), px((ys.max() - ys.min()) / 2 + 1)]})
    return {
        "size": [OUT_W, height],
        "seat_y": px(SEAT_Y),
        "arm_pivot": [px(ARM_PIVOT[0]), px(ARM_PIVOT[1])],
        "neck": [px(NECK[0]), px(NECK[1])],
        "eyes": eyes,
        "eye_white": EYE_WHITE,
        "mouth": [[px(x), px(y)] for x, y in MOUTH],
        "mouth_drop": px(MOUTH_DROP),
        "layers": boxes,
    }


def main(src: str, dest_dir: str) -> None:
    rgb = np.asarray(Image.open(src).convert("RGB")).astype(float)
    whole = Image.fromarray(cut(rgb), "RGBA")
    box = whole.getchannel("A").point(lambda a: 255 if a > 40 else 0).getbbox()
    if box is None:
        raise SystemExit(f"{src}: nothing left after removing the background")
    figure = np.asarray(whole.crop(box))
    scale = OUT_W / figure.shape[1]
    size = (OUT_W, round(figure.shape[0] * scale))
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    boxes = {}
    for name, layer in layers(figure).items():
        out = Image.fromarray(layer, "RGBA").resize(size, Image.LANCZOS)
        x0, y0, x1, y1 = out.getchannel("A").point(lambda a: 255 if a > 2 else 0).getbbox()
        out.crop((x0, y0, x1, y1)).save(dest / f"sit-{name}.webp", "WEBP", quality=90, method=6, alpha_quality=100)
        boxes[name] = [x0, y0, x1 - x0, y1 - y0]
    (dest / "layers.json").write_text(json.dumps(geometry(scale, size[1], boxes, figure), indent=1) + "\n",
                                      encoding="utf-8")
    print(f"figure {size[0]}x{size[1]}; source box {box}; scale {scale:.4f}; layers {list(boxes)}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
