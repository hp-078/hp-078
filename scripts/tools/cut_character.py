"""One-off dev tool: cut the felt-plush avatar off its white studio background.

Not run by the Action (needs Pillow + numpy). Re-run only if the avatar changes:
    python scripts/tools/cut_character.py avatar.png assets/character/peek.webp

Method: flood-fill the white background from the image border (so the white eye
highlights, which are enclosed, survive), then "colour to alpha" in a thin band
around the edge, which un-mixes the white out of the anti-aliased felt fuzz so
there is no white halo on a dark page.
"""
from __future__ import annotations

import sys

import numpy as np
from PIL import Image

WHITE = 254.0  # the studio background
NEAR_WHITE = 236  # every channel at or above this counts as background
EDGE_BAND = 3  # px of soft edge to un-mix
# Head and collar only: the rest sits behind the card. (left, top, right, bottom) in source px.
CROP = (60, 8, 396, 335)
SCALE = 0.6  # 2x the on-card size, for sharp retina rendering


def dilate(mask: np.ndarray) -> np.ndarray:
    out = mask.copy()
    out[1:] |= mask[:-1]
    out[:-1] |= mask[1:]
    out[:, 1:] |= mask[:, :-1]
    out[:, :-1] |= mask[:, 1:]
    return out


def background_mask(near: np.ndarray) -> np.ndarray:
    """Near-white pixels connected to the image border (geodesic flood fill)."""
    bg = np.zeros_like(near)
    bg[0, :], bg[-1, :], bg[:, 0], bg[:, -1] = near[0, :], near[-1, :], near[:, 0], near[:, -1]
    while True:
        grown = dilate(bg) & near
        if (grown == bg).all():
            return bg
        bg = grown


def cut(rgb: np.ndarray) -> np.ndarray:
    near = (rgb >= NEAR_WHITE).all(axis=2)
    bg = background_mask(near)
    band = bg.copy()
    for _ in range(EDGE_BAND):
        band = dilate(band)
    band &= ~bg

    alpha = np.ones(rgb.shape[:2])
    alpha[bg] = 0.0
    soft = ((WHITE - rgb) / WHITE).max(axis=2).clip(0.0, 1.0)
    alpha[band] = soft[band]

    colour = rgb.copy()
    safe = np.where(alpha > 0.01, alpha, 1.0)[..., None]
    colour = ((rgb - WHITE * (1.0 - alpha[..., None])) / safe).clip(0, 255)
    return np.dstack([colour, alpha * 255.0]).round().astype(np.uint8)


def main(src: str, dest: str) -> None:
    rgb = np.asarray(Image.open(src).convert("RGB")).astype(float)
    rgba = Image.fromarray(cut(rgb), "RGBA").crop(CROP)
    size = (round(rgba.width * SCALE), round(rgba.height * SCALE))
    rgba.resize(size, Image.LANCZOS).save(dest, "WEBP", quality=90, method=6, alpha_quality=100)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
