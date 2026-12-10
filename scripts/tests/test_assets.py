"""The committed character layers and font load, and bad files are refused, not embedded."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fonts  # noqa: E402
from cards import CONTACT_TEXT, CONTACTS  # noqa: E402
from character import ASSET_DIR, ASSET_H, ASSET_W, LAYERS, load_character, webp_size  # noqa: E402


class CharacterAssetTests(unittest.TestCase):
    def test_committed_layers_load_as_webp(self):
        character = load_character()
        self.assertIsNotNone(character, f"a layer is missing or not WebP in {ASSET_DIR}")
        for uri in (character.body, character.arm, character.sleeve):
            self.assertTrue(uri.startswith("data:image/webp;base64,"))

    def test_a_missing_or_foreign_layer_means_no_character_at_all(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in LAYERS:
                (folder / f"sit-{name}.webp").write_bytes((ASSET_DIR / f"sit-{name}.webp").read_bytes())
            self.assertIsNotNone(load_character(folder))
            (folder / "sit-arm.webp").write_bytes(b"\x89PNG\r\n\x1a\n not a webp")
            self.assertIsNone(load_character(folder))
            (folder / "sit-arm.webp").unlink()
            self.assertIsNone(load_character(folder))


def vp8x(width: int, height: int) -> bytes:
    """Just the header of an extended WebP: enough for the size check."""
    chunk = b"\x10\x00\x00\x00" + (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
    body = b"WEBP" + b"VP8X" + len(chunk).to_bytes(4, "little") + chunk
    return b"RIFF" + len(body).to_bytes(4, "little") + body


class LayerSizeTests(unittest.TestCase):
    def test_committed_layers_have_the_size_the_geometry_was_measured_on(self):
        for name in LAYERS:
            raw = (ASSET_DIR / f"sit-{name}.webp").read_bytes()
            self.assertEqual(webp_size(raw), (ASSET_W, ASSET_H), name)

    def test_a_layer_of_another_size_is_refused(self):
        # Regenerated at another size, every eye/seat/pivot constant would be wrong: draw no plush instead.
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in LAYERS:
                (folder / f"sit-{name}.webp").write_bytes((ASSET_DIR / f"sit-{name}.webp").read_bytes())
            (folder / "sit-sleeve.webp").write_bytes(vp8x(ASSET_W * 2, ASSET_H * 2))
            self.assertIsNone(load_character(folder))

    def test_header_sizes_are_read_for_each_webp_flavour(self):
        self.assertEqual(webp_size(vp8x(224, 303)), (224, 303))
        lossless = b"RIFF\x00\x00\x00\x00WEBPVP8L\x05\x00\x00\x00\x2f" + (
            (223 | (302 << 14)).to_bytes(4, "little"))
        self.assertEqual(webp_size(lossless), (224, 303))
        lossy = (b"RIFF\x00\x00\x00\x00WEBPVP8 \x0a\x00\x00\x00" + b"\x00\x00\x00"
                 + b"\x9d\x01\x2a" + (224).to_bytes(2, "little") + (303).to_bytes(2, "little"))
        self.assertEqual(webp_size(lossy), (224, 303))
        self.assertIsNone(webp_size(b"RIFF\x00\x00\x00\x00WEBPXXXX"))
        self.assertIsNone(webp_size(b"short"))


class FontTests(unittest.TestCase):
    def test_committed_font_embeds_both_weights(self):
        css = fonts.font_css()
        self.assertIn("font-weight:400", css)
        self.assertIn("font-weight:600", css)
        self.assertIn("data:font/woff2;base64,", css)

    def test_no_or_foreign_font_files_mean_no_font_face(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(fonts.font_css(Path(tmp)), "")
            (Path(tmp) / "card-regular.woff2").write_bytes(b"OTTO not woff2")
            self.assertEqual(fonts.font_css(Path(tmp)), "")


if __name__ == "__main__":
    unittest.main()


ROOT = Path(__file__).resolve().parents[2]


class ReadmeTests(unittest.TestCase):
    def setUp(self):
        self.readme = (ROOT / "README.md").read_text(encoding="utf-8")

    def test_no_blank_line_inside_the_centred_block(self):
        # GitHub drops <picture> tags that follow a blank line inside the HTML block.
        block = self.readme[self.readme.index("<div"):self.readme.index("</div>")]
        self.assertNotIn("\n\n", block)

    def test_every_image_the_readme_shows_exists(self):
        import re
        paths = re.findall(r'(?:src|srcset)="\./([^"]+)"', self.readme)
        self.assertGreater(len(paths), 0)
        for path in paths:
            self.assertTrue((ROOT / path).is_file(), path)


def _font_tools():
    try:
        import brotli  # noqa: F401  (woff2 decoding)
        from fontTools.ttLib import TTFont
        return TTFont
    except ImportError:
        return None


@unittest.skipIf(_font_tools() is None, "fontTools + brotli not installed (dev-only check)")
class LabelWidthTests(unittest.TestCase):
    def test_button_label_widths_match_the_embedded_font(self):
        import io
        font = _font_tools()(io.BytesIO((fonts.FONT_DIR / "card-semibold.woff2").read_bytes()))
        cmap, hmtx, units = font.getBestCmap(), font["hmtx"], font["head"].unitsPerEm
        for contact in CONTACTS:
            measured = sum(hmtx[cmap[ord(c)]][0] for c in contact.label) * CONTACT_TEXT / units
            self.assertAlmostEqual(contact.label_w, measured, delta=0.1, msg=contact.label)

