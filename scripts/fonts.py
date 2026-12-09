"""Embedded card font. An SVG shown through <img> cannot load web fonts, so the two weights
the cards use are carried inside every SVG as data URIs. The files in assets/fonts are
subset to basic Latin plus a few typographic marks (made with pyftsubset); any other
character falls back to the system font stack in theme.FONT.
"""
from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
FAMILY = "CardSans"
FACES = ((400, "card-regular.woff2"), (600, "card-semibold.woff2"))


@lru_cache(maxsize=4)
def font_css(font_dir: Path = FONT_DIR) -> str:
    """@font-face rules for every weight present; empty when no font is committed."""
    rules = []
    for weight, filename in FACES:
        path = font_dir / filename
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        if raw[:4] != b"wOF2":
            continue
        data = base64.b64encode(raw).decode("ascii")
        rules.append(f"@font-face{{font-family:'{FAMILY}';font-weight:{weight};font-style:normal;"
                     f"src:url(data:font/woff2;base64,{data}) format('woff2')}}")
    return "".join(rules)
