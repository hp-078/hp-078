"""The committed character layers and font load, and bad files are refused, not embedded."""
import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fonts  # noqa: E402
from cards import CONTACT_TEXT, CONTACTS  # noqa: E402
from character import ASSET_DIR, LAYERS, RIG_FILE, SIT_H, headroom, load_character, load_rig, webp_size  # noqa: E402

RIG = json.loads((ASSET_DIR / RIG_FILE).read_text(encoding="utf-8"))


def copy_assets(folder: Path, rig: dict | None = None) -> None:
    for name in LAYERS:
        (folder / f"sit-{name}.webp").write_bytes((ASSET_DIR / f"sit-{name}.webp").read_bytes())
    (folder / RIG_FILE).write_text(json.dumps(RIG if rig is None else rig), encoding="utf-8")


def changed(**fields) -> dict:
    rig = copy.deepcopy(RIG)
    rig.update(fields)
    return rig


class CharacterAssetTests(unittest.TestCase):
    def test_committed_layers_load_as_webp(self):
        character = load_character()
        self.assertIsNotNone(character, f"a layer is missing or not WebP in {ASSET_DIR}")
        self.assertEqual(tuple(character.images), LAYERS)
        for uri in character.images.values():
            self.assertTrue(uri.startswith("data:image/webp;base64,"))

    def test_a_missing_or_foreign_layer_means_no_character_at_all(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            copy_assets(folder)
            self.assertIsNotNone(load_character(folder))
            (folder / "sit-arm.webp").write_bytes(b"\x89PNG\r\n\x1a\n not a webp")
            self.assertIsNone(load_character(folder))
            (folder / "sit-arm.webp").unlink()
            self.assertIsNone(load_character(folder))

    def test_no_geometry_means_no_character(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            copy_assets(folder)
            (folder / RIG_FILE).unlink()
            self.assertIsNone(load_character(folder))
            (folder / RIG_FILE).write_text("{not json", encoding="utf-8")
            self.assertIsNone(load_character(folder))


def vp8x(width: int, height: int) -> bytes:
    """Just the header of an extended WebP: enough for the size check."""
    chunk = b"\x10\x00\x00\x00" + (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
    body = b"WEBP" + b"VP8X" + len(chunk).to_bytes(4, "little") + chunk
    return b"RIFF" + len(body).to_bytes(4, "little") + body


class LayerSizeTests(unittest.TestCase):
    def test_committed_layers_have_the_size_the_geometry_says(self):
        rig = load_rig(ASSET_DIR / RIG_FILE)
        for name in LAYERS:
            raw = (ASSET_DIR / f"sit-{name}.webp").read_bytes()
            self.assertEqual(webp_size(raw), rig.boxes[name][2:], name)

    def test_a_layer_of_another_size_is_refused(self):
        # Re-cut without its geometry, every eye, seat and joint would be misplaced: draw no plush instead.
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            copy_assets(folder)
            width, height = RIG["layers"]["sleeve"][2:]
            (folder / "sit-sleeve.webp").write_bytes(vp8x(width * 2, height * 2))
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


class RigTests(unittest.TestCase):
    """layers.json is written into the SVG as coordinates and colours, so it is checked first."""

    def refused(self, rig) -> bool:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / RIG_FILE
            path.write_text(json.dumps(rig), encoding="utf-8")
            return load_rig(path) is None

    def test_committed_geometry_loads_and_fits_the_space_above_the_card(self):
        rig = load_rig(ASSET_DIR / RIG_FILE)
        self.assertEqual((rig.width, rig.height), tuple(RIG["size"]))
        self.assertEqual(tuple(rig.boxes), LAYERS)
        self.assertLessEqual(headroom(rig), SIT_H)
        self.assertFalse(self.refused(RIG))

    def test_anything_that_is_not_a_plain_number_is_refused(self):
        for bad in ("12", None, True, float("nan"), float("inf"), 10 ** 400, -1e300, [1], {"x": 1}):
            self.assertTrue(self.refused(changed(seat_y=bad)), repr(bad))
            self.assertTrue(self.refused(changed(neck=[bad, 100])), repr(bad))
        self.assertTrue(self.refused(changed(arm_pivot=[1, 2, 3])))
        self.assertTrue(self.refused(changed(mouth=RIG["mouth"][:3])))
        self.assertTrue(self.refused(changed(size=[224.9, 303])))  # sizes and boxes are whole px
        layers = copy.deepcopy(RIG["layers"])
        layers["head"][2] += 0.5
        self.assertTrue(self.refused(changed(layers=layers)))

    def test_a_file_nested_too_deep_to_parse_is_refused_not_fatal(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / RIG_FILE
            path.write_text("[" * 100_000, encoding="utf-8")
            self.assertIsNone(load_rig(path))

    def test_colours_must_be_plain_hex(self):
        for bad in ('#fff"/><script>', "red", "#12345", 7):
            self.assertTrue(self.refused(changed(eye_white=bad)), repr(bad))
            eyes = copy.deepcopy(RIG["eyes"])
            eyes[0]["felt"] = bad
            self.assertTrue(self.refused(changed(eyes=eyes)), repr(bad))

    def test_layers_must_all_be_there_and_inside_the_figure(self):
        missing = copy.deepcopy(RIG["layers"])
        del missing["pupils"]
        self.assertTrue(self.refused(changed(layers=missing)))
        for box in ([-1, 0, 10, 10], [0, 0, 0, 10], [220, 0, 10, 10], [0, 300, 10, 10]):
            layers = copy.deepcopy(RIG["layers"])
            layers["brows"] = box
            self.assertTrue(self.refused(changed(layers=layers)), box)

    def test_a_figure_too_tall_for_the_space_above_the_card_is_refused(self):
        self.assertTrue(self.refused(changed(size=[224, 400], seat_y=300)))
        self.assertTrue(self.refused(changed(seat_y=0)))
        self.assertTrue(self.refused(changed(seat_y=RIG["size"][1] + 1)))

    def test_wrong_shapes_are_refused(self):
        self.assertTrue(self.refused([]))
        self.assertTrue(self.refused({}))
        self.assertTrue(self.refused(changed(eyes=RIG["eyes"][:1])))
        self.assertTrue(self.refused(changed(eyes="two")))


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

