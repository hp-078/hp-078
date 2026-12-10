"""Entry-point tests: what lands on disk when each data source succeeds or fails."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import build_stats  # noqa: E402
import npm_data  # noqa: E402
from lc_data import Difficulty, LeetCodeStats  # noqa: E402
from net import FetchError  # noqa: E402
from test_cards import NPM, SOLVING, profile  # noqa: E402

CONTACT_FILES = {f"contact-{key}-{mode}.svg" for key in ("linkedin", "email") for mode in ("light", "dark")}
CARDS = {f"{card}-{mode}.svg" for card in ("overview", "languages", "solving", "npm")
         for mode in ("light", "dark")} | CONTACT_FILES
LIVE = LeetCodeStats("hp078", 250, 4138, (Difficulty("Easy", 160, 979),))


class MainTests(unittest.TestCase):
    def run_main(self, out_dir, github=None, codolio=None, leetcode=None, npm=None, token="t"):
        env = {"GITHUB_TOKEN": token, "OUT_DIR": str(out_dir)}
        with mock.patch.dict(os.environ, env, clear=False), \
             mock.patch.object(build_stats, "fetch_github", **(github or {"return_value": profile()})), \
             mock.patch.object(build_stats, "fetch_codolio", **(codolio or {"return_value": SOLVING})), \
             mock.patch.object(build_stats, "fetch_leetcode", **(leetcode or {"return_value": LIVE})), \
             mock.patch.object(build_stats, "fetch_npm_total", **(npm or {"return_value": NPM})):
            return build_stats.main()

    def test_success_writes_every_card_and_button(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.run_main(Path(tmp)), 0)
            self.assertEqual({p.name for p in Path(tmp).iterdir()}, CARDS)

    def test_live_leetcode_count_tops_up_codolio(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_main(Path(tmp))
            svg = (Path(tmp) / "solving-light.svg").read_text(encoding="utf-8")
            self.assertIn("LeetCode 250", svg)  # live 250 beats Codolio's 238
            self.assertIn("384 questions solved", svg)

    def test_leetcode_outage_still_renders_from_codolio(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.run_main(Path(tmp), leetcode={"side_effect": FetchError("down")}), 0)
            self.assertIn("LeetCode 238", (Path(tmp) / "solving-light.svg").read_text(encoding="utf-8"))

    def test_npm_outage_keeps_the_previous_npm_card_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / "npm-dark.svg"
            old.write_text("previous", encoding="utf-8")
            self.assertEqual(self.run_main(Path(tmp), npm={"side_effect": FetchError("down")}), 0)
            self.assertEqual(old.read_text(encoding="utf-8"), "previous")
            self.assertTrue((Path(tmp) / "solving-dark.svg").exists())

    def test_a_bad_package_name_keeps_the_previous_npm_card_without_asking_npm(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(npm_data, "get_json", side_effect=AssertionError("npm was asked")):
            self.assertEqual(build_stats.build_npm(Path(tmp), "", "tagline"), 0)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_codolio_outage_keeps_previous_cards(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / "solving-light.svg"
            old.write_text("previous", encoding="utf-8")
            code = self.run_main(Path(tmp), codolio={"side_effect": FetchError("down")})
            self.assertEqual(code, 0)
            self.assertEqual(old.read_text(encoding="utf-8"), "previous")
            self.assertTrue((Path(tmp) / "overview-dark.svg").exists())

    def test_github_outage_fails_but_still_refreshes_the_other_sources_cards(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = self.run_main(Path(tmp), github={"side_effect": FetchError("down")})
            self.assertEqual(code, 1)
            self.assertEqual({p.name for p in Path(tmp).iterdir()},
                             {f"{card}-{mode}.svg" for card in ("solving", "npm") for mode in ("light", "dark")}
                             | CONTACT_FILES)

    def test_missing_token_is_refused_but_solving_cards_still_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.run_main(Path(tmp), token=" "), 2)
            self.assertTrue((Path(tmp) / "solving-light.svg").exists())
            self.assertTrue((Path(tmp) / "contact-email-dark.svg").exists())
            self.assertFalse((Path(tmp) / "overview-light.svg").exists())

    def test_empty_headline_and_tagline_drop_their_lines(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"HEADLINE": " ", "NPM_TAGLINE": ""}):
            self.run_main(Path(tmp))
            overview = (Path(tmp) / "overview-dark.svg").read_text(encoding="utf-8")
            self.assertNotIn(build_stats.DEFAULT_HEADLINE.split(" ·")[0], overview)
            self.assertNotIn(build_stats.DEFAULT_TAGLINE, (Path(tmp) / "npm-light.svg").read_text(encoding="utf-8"))

    def test_contact_buttons_are_drawn_even_when_the_github_build_breaks(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                self.run_main(Path(tmp), github={"side_effect": ValueError("unexpected")})
            self.assertTrue(CONTACT_FILES <= {p.name for p in Path(tmp).iterdir()})

    def test_headline_and_tagline_can_be_overridden(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.dict(os.environ, {"HEADLINE": "Builder of things", "NPM_TAGLINE": "Does one job well"}):
            self.run_main(Path(tmp))
            self.assertIn(">Builder of things<", (Path(tmp) / "overview-dark.svg").read_text(encoding="utf-8"))
            self.assertIn(">Does one job well<", (Path(tmp) / "npm-light.svg").read_text(encoding="utf-8"))

    def test_missing_character_draws_the_card_without_it(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(build_stats, "load_character", return_value=None):
            self.assertEqual(self.run_main(Path(tmp)), 0)
            self.assertNotIn("<image", (Path(tmp) / "overview-light.svg").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
