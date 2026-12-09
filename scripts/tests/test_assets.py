"""The committed character cut-out and font load, and bad files are refused, not embedded."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fonts  # noqa: E402
from character import ASSET, load_data_uri  # noqa: E402


class CharacterAssetTests(unittest.TestCase):
    def test_committed_cut_out_loads_as_webp(self):
        uri = load_data_uri()
        self.assertIsNotNone(uri, f"missing or not WebP: {ASSET}")
        self.assertTrue(uri.startswith("data:image/webp;base64,"))

    def test_missing_or_foreign_files_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "peek.webp"
            self.assertIsNone(load_data_uri(fake))
            fake.write_bytes(b"\x89PNG\r\n\x1a\n not a webp")
            self.assertIsNone(load_data_uri(fake))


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
