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
from cards import (OVERVIEW_W, PAD, SMALL_PAD, overview_tiles, render_languages, render_npm, render_overview,  # noqa: E402
                   render_solving, solving_rows)
from character import BUBBLE_H, BUBBLE_W, GREETING, SIT_H, TAIL_W, Character  # noqa: E402
from codolio_data import Platform, SolvingStats  # noqa: E402
from gh_data import GitHubProfile, Repo, Week  # noqa: E402
from npm_data import NpmTotal  # noqa: E402
from theme import THEMES  # noqa: E402

TODAY = date(2026, 12, 9)
# Stand-ins (distinct so each layer can be traced); the real layers are tested in test_assets.
CHARACTER = Character("data:image/webp;base64,Ym9keQ==", "data:image/webp;base64,YXJt",
                      "data:image/webp;base64,c2xlZXZl")
SEAT_CENTRE_X = PAD + 4.5 * (OVERVIEW_W - 2 * PAD) / 5  # over the fifth of five tiles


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

NPM = NpmTotal("easegit-cli", 1660)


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
                parse(render_npm(NPM, theme))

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


class NpmCardTests(unittest.TestCase):
    def test_spans_the_overview_width_and_states_only_the_total(self):
        svg = render_npm(NPM, THEMES[0])
        self.assertEqual(size(svg)[0], size(render_overview(profile(), THEMES[0], TODAY))[0])
        self.assertIn(">1,660<", svg)
        self.assertIn("easegit-cli: 1,660 total downloads on npm", svg)
        self.assertNotIn("week", svg.lower())

    def test_text_lines_up_with_the_small_cards_above(self):
        svg = render_npm(NPM, THEMES[0])
        self.assertIn(f'<text x="{SMALL_PAD:.1f}" y="62.0"', svg)  # under "Languages"
        self.assertIn(f'<text x="{OVERVIEW_W - SMALL_PAD:.1f}" y="62.0"', svg)  # under the Codolio counts

    def test_large_totals_keep_their_digits_grouped(self):
        self.assertIn(">1,234,567<", render_npm(NpmTotal("easegit-cli", 1234567), THEMES[1]))


class CharacterTests(unittest.TestCase):
    def setUp(self):
        self.plain = render_overview(profile(), THEMES[0], TODAY)
        self.seated = render_overview(profile(), THEMES[0], TODAY, CHARACTER)

    def test_character_adds_room_above_the_card_and_animates_gently(self):
        self.assertEqual(size(self.seated)[1], size(self.plain)[1] + SIT_H)
        self.assertEqual(size(self.seated)[0], size(self.plain)[0])
        self.assertEqual(self.seated.count('class="lid"'), 2)
        reduced = re.search(r"prefers-reduced-motion:reduce\)\{([^{]*)\{", self.seated).group(1)
        for cls in (".breathe", ".lid", ".arm", ".hello"):
            self.assertIn(cls, reduced)

    def test_wave_and_greeting_play_once_per_visit(self):
        for cls in ("arm", "hello"):
            rule = re.search(r"\." + cls + r"\{[^}]*\}", self.seated).group(0)
            self.assertIn(" 1 both", rule)
            self.assertNotIn("infinite", rule)

    def test_greeting_is_hidden_without_animation_and_the_arm_rests_as_photographed(self):
        self.assertIn(GREETING, self.seated)
        self.assertEqual(self.seated.count('<g class="hello" opacity="0">'), 1)  # no CSS: no bubble
        self.assertRegex(self.seated, r"@keyframes wave\{0%\{transform:rotate\(0deg\)\}")
        self.assertRegex(self.seated, r"100%\{transform:rotate\(0deg\)\}\}")

    def test_greeting_bubble_fits_the_empty_space_above_the_card(self):
        tip_x, tip_y = map(float, re.search(
            r'<g transform="translate\(([\d.]+) ([\d.]+)\)"><g class="hello"', self.seated).groups())
        self.assertGreater(tip_x - BUBBLE_W - TAIL_W, PAD)  # clear of the card's left padding
        self.assertLess(tip_y + BUBBLE_H / 2, SIT_H)  # wholly above the card edge

    def test_character_sits_in_front_of_the_card_on_its_top_edge(self):
        card_surface = self.seated.index(f'fill="{THEMES[0].bg}"')
        self.assertGreater(self.seated.index('<use href="#plush-body"/>'), card_surface)
        self.assertIn(f'translate({SEAT_CENTRE_X:.1f} {SIT_H:.1f}) scale', self.seated)  # seat on the edge

    def test_seat_shadow_falls_only_on_the_card(self):
        self.assertIn(f'<clipPath id="on-card"><rect x="0" y="{SIT_H}"', self.seated)
        self.assertIn('<g clip-path="url(#on-card)">', self.seated)

    def test_shadow_is_cast_from_exactly_where_the_figure_stands(self):
        figure_x, figure_y = map(float, re.search(r'translate\(([\d.]+) ([\d.]+)\) scale\(0.5\)"><g class="breathe"',
                                                  self.seated).groups())
        offset_x, offset_y = map(float, re.search(r'translate\(-([\d.]+) -([\d.]+)\)">\s*<use href="#plush-body"/>',
                                                  self.seated).groups())
        shadow_x, shadow_y = map(float, re.search(r'clip-path="url\(#on-card\)"><g transform="translate\(([\d.]+) ([\d.]+)\)',
                                                  self.seated).groups())
        self.assertAlmostEqual(shadow_x, figure_x - offset_x * 0.5, delta=0.06)
        self.assertAlmostEqual(shadow_y, figure_y - offset_y * 0.5, delta=0.06)

    def test_ids_are_unique_within_each_card(self):
        for svg in (self.seated, render_solving(SOLVING, THEMES[1]), render_languages([("Python", 1.0)], THEMES[1]),
                    render_npm(NPM, THEMES[1])):
            ids = re.findall(r' id="([^"]+)"', svg)
            self.assertEqual(len(ids), len(set(ids)), ids)

    def test_every_layer_is_embedded_once_per_role(self):
        for uri in (CHARACTER.body, CHARACTER.arm, CHARACTER.sleeve):
            self.assertEqual(self.seated.count(uri), 1)

    def test_no_character_means_no_greeting_or_extra_space(self):
        self.assertNotIn("plush-body", self.plain)
        self.assertNotIn(GREETING, self.plain)
        self.assertNotIn("@keyframes", self.plain)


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
