"""Render tests: every card is well-formed SVG in both themes, including edge cases."""
import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from xml.dom import minidom

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from build_stats import write_if_changed  # noqa: E402
from cards import overview_tiles, render_languages, render_leetcode, render_overview  # noqa: E402
from gh_data import GitHubProfile, Repo, Week  # noqa: E402
from lc_data import Difficulty, LeetCodeStats  # noqa: E402
from theme import THEMES  # noqa: E402

TODAY = date(2026, 12, 9)


def profile(name="Harsh Pipaliya", weeks=None, days=None, stars=10):
    weeks = weeks if weeks is not None else tuple(Week(f"2026-{m:02d}-01", m * 3) for m in range(1, 13))
    days = days if days is not None else tuple({"date": f"2026-12-0{d}", "count": d % 3} for d in range(1, 10))
    return GitHubProfile(
        login="hp-078", name=name, created_at="2024-09-17T16:12:47Z", public_repos=18, stars=stars,
        all_time_contributions=804, past_year_contributions=607, past_year_weeks=weeks,
        past_year_days=days, all_days=days, repos=(Repo("x", 1, {"JavaScript": 10}),),
    )


LEETCODE = LeetCodeStats("hp078", 238, 4138, (Difficulty("Easy", 155, 979), Difficulty("Medium", 80, 2160),
                                               Difficulty("Hard", 3, 999)))


def parse(svg):
    return minidom.parseString(svg.encode("utf-8"))


class CardRenderTests(unittest.TestCase):
    def test_every_card_is_well_formed_in_both_themes(self):
        for theme in THEMES:
            with self.subTest(theme=theme.name):
                parse(render_overview(profile(), theme, TODAY))
                parse(render_languages([("JavaScript", 0.7), ("TypeScript", 0.25), ("Other", 0.05)], theme))
                parse(render_leetcode(LEETCODE, theme))

    def test_text_from_the_api_is_escaped(self):
        svg = render_overview(profile(name='<script>alert("x")</script>'), THEMES[0], TODAY)
        self.assertNotIn("<script>", svg)
        parse(svg)

    def test_control_characters_are_dropped_and_long_names_clipped(self):
        svg = render_overview(profile(name="Harsh\x0c Pipaliya " + "x" * 80), THEMES[0], TODAY)
        parse(svg)
        self.assertNotIn("\x0c", svg)
        self.assertIn("…", svg)

    def test_no_weeks_at_all_still_renders(self):
        parse(render_overview(profile(weeks=()), THEMES[0], TODAY))

    def test_a_year_without_contributions_still_renders(self):
        quiet = profile(weeks=tuple(Week(f"2026-{m:02d}-01", 0) for m in range(1, 13)),
                        days=({"date": "2026-12-09", "count": 0},))
        svg = render_overview(quiet, THEMES[1], TODAY)
        self.assertNotIn("nan", svg.lower())
        parse(svg)

    def test_no_languages_and_no_solved_problems_still_render(self):
        parse(render_languages([], THEMES[0]))
        empty = LeetCodeStats("x", 0, 10, (Difficulty("Easy", 0, 5), Difficulty("Medium", 0, 3),
                                           Difficulty("Hard", 0, 2)))
        parse(render_leetcode(empty, THEMES[0]))

    def test_two_small_cards_span_exactly_the_overview_width(self):
        def width(svg):
            return int(parse(svg).documentElement.getAttribute("width"))
        overview = width(render_overview(profile(), THEMES[0], TODAY))
        small = width(render_languages([("JavaScript", 1.0)], THEMES[0])) + width(render_leetcode(LEETCODE, THEMES[0]))
        self.assertEqual(small, overview)

    def test_alt_description_carries_the_numbers(self):
        svg = render_leetcode(LEETCODE, THEMES[0])
        self.assertIn("238 solved", svg)
        self.assertIn("Hard 3 of 999", svg)

    def test_tiles_use_singular_units(self):
        one_day = ({"date": "2026-12-09", "count": 1},)
        tiles = {t.label: t for t in overview_tiles(profile(days=one_day, stars=1), 2026)}
        self.assertEqual(tiles["Longest streak"].unit, " day")
        self.assertEqual(tiles["Public repos"].sub, "1 star")


class WriteTests(unittest.TestCase):
    def test_write_only_when_content_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "nested" / "card.svg"
            self.assertTrue(write_if_changed(target, "<svg/>"))
            self.assertFalse(write_if_changed(target, "<svg/>"))
            self.assertTrue(write_if_changed(target, "<svg></svg>"))
            self.assertEqual(target.read_text(encoding="utf-8"), "<svg></svg>")
            self.assertFalse(target.with_suffix(".svg.tmp").exists())


if __name__ == "__main__":
    unittest.main()
