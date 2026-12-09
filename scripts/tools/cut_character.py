"""One-off dev tool: cut the sitting felt-plush avatar into the three layers the card animates.

Not run by the Action (needs Pillow + numpy). Re-run only if the avatar changes:
    python scripts/tools/cut_character.py avatar.png assets/character
then re-check the geometry constants in scripts/character.py (they are in these layers' px).

Method: flood-fill the white studio background from the image border, together with the
studio's soft floor shadow (light, nearly colourless grey; the felt is strongly coloured, so
a colour-spread limit separates the two). Enclosed whites such as the eye highlights survive.
A thin band at the edge is "colour to alpha" un-mixed so there is no halo on a dark page.

The waving arm is a puppet joint: `body` (arm removed, the shaded torso side painted where it
was), `arm` (the felt nub, rotated about a point inside the sleeve) and `sleeve` (the sleeve's
end, drawn over the arm so its root always disappears into it). At rest the three layers
recompose the photo exactly. Every layer is the full figure's size, so they share one origin.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

WHITE = 254.0  # the studio background
NEAR_WHITE = 236  # every channel at or above this counts as background
SHADOW_MIN, SHADOW_SPREAD = 140, 50  # floor shadow: every channel >= MIN, max-min <= SPREAD
EDGE_BAND = 3  # px of soft edge to un-mix
OUT_W = 224  # layer width: 2x the 112 px the figure is drawn at, for retina screens

# Boundaries in source (avatar) px; traced on a zoomed grid of the plush's left arm
# (the one on the viewer's right).
ARM = [(336, 357), (375, 331), (380, 330), (388, 332), (388, 387), (359, 387), (355, 380),
       (348, 376), (342, 371), (338, 365)]
SLEEVE = [(318, 334), (332, 361), (340, 360), (378, 334), (379, 327), (362, 312), (338, 323)]
POCKET = [(332, 355), (357, 350), (359, 366), (355, 381), (347, 377), (340, 371), (335, 363)]
SHADE_TOP, SHADE_BOTTOM = (98, 62, 42), (62, 39, 28)  # torso side in the arm's shadow


def dilate(mask: np.ndarray) -> np.ndarray:
    out = mask.copy()
    out[1:] |= mask[:-1]
    out[:-1] |= mask[1:]
    out[:, 1:] |= mask[:, :-1]
    out[:, :-1] |= mask[:, 1:]
    return out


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
    band = bg.copy()
    for _ in range(EDGE_BAND):
        band = dilate(band)
    band &= ~bg

    alpha = np.ones(rgb.shape[:2])
    alpha[bg] = 0.0
    alpha[band] = ((WHITE - rgb) / WHITE).max(axis=2).clip(0.0, 1.0)[band]
    safe = np.where(alpha > 0.01, alpha, 1.0)[..., None]
    colour = ((rgb - WHITE * (1.0 - alpha[..., None])) / safe).clip(0, 255)
    return np.dstack([colour, alpha * 255.0]).round().astype(np.uint8)


def polygon(size: tuple[int, int], points: list[tuple[int, int]], blur: float = 0.0) -> Image.Image:
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).polygon(points, fill=255)
    return mask.filter(ImageFilter.GaussianBlur(blur)) if blur else mask


def shade(size: tuple[int, int], seed: int = 7) -> Image.Image:
    """The torso side behind the arm: a top-to-bottom darkening with felt-like speckle."""
    width, height = size
    t = np.linspace(0.0, 1.0, height)[:, None, None]
    base = np.array(SHADE_TOP) * (1 - t) + np.array(SHADE_BOTTOM) * t
    speckle = np.random.default_rng(seed).normal(0.0, 6.0, (height, width, 3))
    rgb = np.clip(base + speckle, 0, 255).astype(np.uint8)
    return Image.fromarray(np.dstack([rgb, np.full((height, width), 255, np.uint8)]), "RGBA")


def layers(figure: Image.Image) -> dict[str, Image.Image]:
    size = figure.size
    arm_mask, sleeve_mask = polygon(size, ARM), polygon(size, SLEEVE)
    arm = Image.new("RGBA", size)
    arm.paste(figure, (0, 0), arm_mask)
    sleeve = Image.new("RGBA", size)
    sleeve.paste(figure, (0, 0), sleeve_mask)
    body = figure.copy()
    body.paste(Image.new("RGBA", size), (0, 0), arm_mask)
    pocket = shade(size)
    pocket.putalpha(Image.fromarray(np.minimum(np.asarray(polygon(size, POCKET, blur=0.8)),
                                               np.asarray(arm_mask))))
    body.alpha_composite(pocket)
    return {"body": body, "arm": arm, "sleeve": sleeve}


def main(src: str, dest_dir: str) -> None:
    rgb = np.asarray(Image.open(src).convert("RGB")).astype(float)
    figure = Image.fromarray(cut(rgb), "RGBA")
    box = figure.getchannel("A").point(lambda a: 255 if a > 40 else 0).getbbox()
    if box is None:
        raise SystemExit(f"{src}: nothing left after removing the background")
    scale = OUT_W / (box[2] - box[0])
    size = (OUT_W, round((box[3] - box[1]) * scale))
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    for name, layer in layers(figure).items():
        out = layer.crop(box).resize(size, Image.LANCZOS)
        out.save(dest / f"sit-{name}.webp", "WEBP", quality=90, method=6, alpha_quality=100)
    print(f"layers {size[0]}x{size[1]}; source box {box}; scale {scale:.4f}")
    print("source px -> layer px: ((x - %d) * %.4f, (y - %d) * %.4f)" % (box[0], scale, box[1], scale))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
