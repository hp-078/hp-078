"""Render tests: every card is well-formed SVG in both themes, including edge cases."""
import os
import re
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from xml.dom import minidom

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from build_stats import write_if_changed  # noqa: E402
from cards import overview_tiles, render_languages, render_overview, render_solving, solving_rows  # noqa: E402
from character import PEEK_H  # noqa: E402
from codolio_data import Platform, SolvingStats  # noqa: E402
from gh_data import GitHubProfile, Repo, Week  # noqa: E402
from theme import THEMES  # noqa: E402

TODAY = date(2026, 12, 9)
CHARACTER = "data:image/webp;base64,UklGRg=="  # stand-in; the real cut-out is tested in test_assets


def profile(name="Harsh Pipaliya", weeks=None, days=None, stars=10):
    weeks = weeks if weeks is not None else tuple(Week(f"2026-{m:02d}-01", m * 3) for m in range(1, 13))
    days = days if days is not None else tuple({"date": f"2026-12-0{d}", "count": d % 3} for d in range(1, 10))
    return GitHubProfile(
        login="hp-078", name=name, created_at="2024-09-17T16:12:47Z", public_repos=18, stars=stars,
        all_time_contributions=804, past_year_contributions=607, past_year_weeks=weeks,
        past_year_days=days, all_days=days, repos=(Repo("x", 1, {"JavaScript": 10}),),
    )


SOLVING = SolvingStats("hp-078", (Platform("leetcode", "LeetCode", 238), Platform("hackerrank", "HackerRank", 88),
                                  Platform("codechef", "CodeChef", 26), Platform("geeksforgeeks", "GeeksforGeeks", 18),
                                  Platform("codeforces", "Codeforces", 2)))


def parse(svg):
    return minidom.parseString(svg.encode("utf-8"))


def size(svg):
    root = parse(svg).documentElement
    return int(root.getAttribute("width")), int(root.getAttribute("height"))


class CardRenderTests(unittest.TestCase):
    def test_every_card_is_well_formed_in_both_themes(self):
        for theme in THEMES:
            with self.subTest(theme=theme.name):
                parse(render_overview(profile(), theme, TODAY))
                parse(render_overview(profile(), theme, TODAY, CHARACTER))
                parse(render_languages([("JavaScript", 0.7), ("TypeScript", 0.25), ("Other", 0.05)], theme))
                parse(render_solving(SOLVING, theme))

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
        without_embeds = re.sub(r"data:[^)\"]+", "", svg)  # base64 fonts/images contain any letters
        self.assertNotIn("nan", without_embeds.lower())
        parse(svg)

    def test_no_languages_and_no_platforms_still_render(self):
        parse(render_languages([], THEMES[0]))
        parse(render_solving(SolvingStats("x", ()), THEMES[0]))

    def test_two_small_cards_span_exactly_the_overview_width(self):
        overview_w, _ = size(render_overview(profile(), THEMES[0], TODAY))
        small_w = size(render_languages([("JavaScript", 1.0)], THEMES[0]))[0] + size(render_solving(SOLVING, THEMES[0]))[0]
        self.assertEqual(small_w, overview_w)

    def test_alt_description_carries_the_numbers(self):
        svg = render_solving(SOLVING, THEMES[0])
        self.assertIn("372 questions solved across 5 platforms", svg)
        self.assertIn("LeetCode 238", svg)

    def test_tiles_use_singular_units(self):
        one_day = ({"date": "2026-12-09", "count": 1},)
        tiles = {t.label: t for t in overview_tiles(profile(days=one_day, stars=1), 2026)}
        self.assertEqual(tiles["Longest streak"].unit, " day")
        self.assertEqual(tiles["Public repos"].sub, "1 star")


class CharacterTests(unittest.TestCase):
    def test_character_adds_room_above_the_card_and_animates_gently(self):
        plain = render_overview(profile(), THEMES[0], TODAY)
        peek = render_overview(profile(), THEMES[0], TODAY, CHARACTER)
        self.assertEqual(size(peek)[1], size(plain)[1] + PEEK_H)
        self.assertEqual(size(peek)[0], size(plain)[0])
        self.assertEqual(peek.count('class="lid"'), 2)
        self.assertIn("prefers-reduced-motion:reduce", peek)

    def test_character_sits_behind_the_card(self):
        peek = render_overview(profile(), THEMES[0], TODAY, CHARACTER)
        self.assertLess(peek.index(CHARACTER), peek.index(f'fill="{THEMES[0].bg}"'))


class SolvingRowTests(unittest.TestCase):
    def test_up_to_five_platforms_are_listed(self):
        self.assertEqual([r[1] for r in solving_rows(SOLVING)],
                         ["LeetCode", "HackerRank", "CodeChef", "GeeksforGeeks", "Codeforces"])

    def test_more_than_five_fold_the_tail_into_other(self):
        many = SolvingStats("x", SOLVING.platforms + (Platform("atcoder", "AtCoder", 1),))
        rows = solving_rows(many)
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[-1], ("_other", "Other", 2 + 1))  # Codeforces + AtCoder

    def test_a_platform_really_called_other_does_not_collide_with_the_fold(self):
        many = SolvingStats("x", SOLVING.platforms + (Platform("other", "Other", 1),))
        self.assertEqual(solving_rows(many)[-1][0], "_other")

    def test_one_platform_reads_singular(self):
        svg = render_solving(SolvingStats("x", (Platform("leetcode", "LeetCode", 5),)), THEMES[0])
        self.assertIn("across 1 platform", svg)
        self.assertNotIn("across 1 platforms", svg)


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
