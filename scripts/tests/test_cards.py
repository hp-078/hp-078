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
from cards import (CONTACT_H, CONTACT_MARGIN, CONTACT_W, CONTACTS, OVERVIEW_W, PAD, SMALL_PAD,  # noqa: E402
                   overview_tiles, render_contact, render_languages, render_npm, render_overview, render_solving,
                   solving_rows)
from character import (ANIMATED, ARRIVAL, ASSET_DIR, BUBBLE_H, BUBBLE_W, GREETING, HEAD_RISE, HOP, LAYERS,  # noqa: E402
                       LOOP, RIG_FILE, SIT_H, TAIL_W, TRACKS, Character, _percent, headroom, keyframes, load_rig)
from codolio_data import Platform, SolvingStats  # noqa: E402
from svg import tspan  # noqa: E402
from gh_data import GitHubProfile, Repo, Week  # noqa: E402
from npm_data import NpmTotal  # noqa: E402
from theme import THEMES  # noqa: E402

TODAY = date(2026, 12, 9)
# Stand-ins (distinct so each layer can be traced); the real layers are tested in test_assets.
CHARACTER = Character(load_rig(ASSET_DIR / RIG_FILE), {name: f"data:image/webp;base64,layer-{name}=" for name in LAYERS})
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
TAGLINE = "Automatic checkpoints before Git can hurt you"
HEADLINE = "Full-stack developer · TypeScript, Python & AI automation"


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
                parse(render_npm(NPM, theme, tagline=TAGLINE))
                parse(render_overview(profile(), theme, TODAY, CHARACTER, headline=HEADLINE))
                for contact in CONTACTS:
                    parse(render_contact(contact, theme))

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

    def test_contributions_count_from_the_month_the_account_was_made(self):
        tiles = {t.label: t for t in overview_tiles(profile(), 2026)}
        self.assertEqual(tiles["Contributions"].sub, "since Sep 2024")


class HeadlineTests(unittest.TestCase):
    def test_headline_sits_under_the_name_with_the_handle_beside_the_name(self):
        svg = render_overview(profile(), THEMES[0], TODAY, CHARACTER, headline=HEADLINE)
        self.assertIn(">Full-stack developer · TypeScript, Python &amp; AI automation<", svg)
        self.assertRegex(svg, r">Harsh Pipaliya<tspan [^>]*>@hp-078</tspan></text>")
        self.assertNotIn("on GitHub since", svg)

    def test_screen_readers_hear_the_headline_first(self):
        svg = render_overview(profile(), THEMES[1], TODAY, headline=HEADLINE)
        self.assertIn('<desc id="desc">Full-stack developer · TypeScript, Python &amp; AI automation. Contributions', svg)

    def test_the_card_keeps_its_size_with_or_without_a_headline(self):
        self.assertEqual(size(render_overview(profile(), THEMES[0], TODAY, CHARACTER, headline=HEADLINE)),
                         size(render_overview(profile(), THEMES[0], TODAY, CHARACTER)))

    def test_no_headline_leaves_no_empty_line(self):
        svg = render_overview(profile(), THEMES[0], TODAY)
        self.assertNotIn(f'<text x="{PAD:.1f}" y="82.0"', svg)
        self.assertIn('<desc id="desc">Contributions', svg)

    def test_a_headline_ending_in_a_full_stop_is_not_doubled(self):
        svg = render_overview(profile(), THEMES[0], TODAY, headline="I build tools.")
        self.assertIn('<desc id="desc">I build tools. Contributions', svg)

    def test_a_zero_offset_is_still_written(self):
        self.assertEqual(tspan("x", dx=0), '<tspan dx="0">x</tspan>')

    def test_a_long_headline_is_clipped(self):
        svg = render_overview(profile(), THEMES[0], TODAY, headline="x" * 200)
        self.assertIn("…", svg)
        self.assertNotIn("x" * 100, svg)


class FeaturedProjectTests(unittest.TestCase):
    def test_spans_the_overview_width_and_states_only_the_total(self):
        svg = render_npm(NPM, THEMES[0], tagline=TAGLINE)
        self.assertEqual(size(svg)[0], size(render_overview(profile(), THEMES[0], TODAY))[0])
        for visible in (">Featured project<", ">easegit-cli<", f">{TAGLINE}<", ">total downloads<", ">1,660<", ">on npm<"):
            self.assertIn(visible, svg)
        self.assertIn(f'<desc id="desc">easegit-cli: {TAGLINE}. 1,660 total downloads on npm</desc>', svg)
        self.assertNotIn("week", svg.lower())

    def test_no_tagline_leaves_no_empty_row(self):
        svg = render_npm(NPM, THEMES[0], tagline="")
        self.assertNotRegex(svg, r"<text [^>]*></text>")
        self.assertIn('<desc id="desc">easegit-cli: 1,660 total downloads on npm</desc>', svg)
        self.assertLess(size(svg)[1], size(render_npm(NPM, THEMES[0], tagline=TAGLINE))[1])

    def test_a_long_tagline_is_clipped(self):
        svg = render_npm(NPM, THEMES[0], tagline="y" * 200)
        self.assertIn("…", svg)
        self.assertNotIn("y" * 100, svg)

    def test_text_lines_up_with_the_small_cards_above(self):
        svg = render_npm(NPM, THEMES[0], tagline=TAGLINE)
        self.assertIn(f'<text x="{SMALL_PAD:.1f}" y="62.0"', svg)  # under "Languages"
        self.assertIn(f'<text x="{OVERVIEW_W - SMALL_PAD:.1f}" y="62.0"', svg)  # under the Codolio counts

    def test_large_totals_keep_their_digits_grouped(self):
        self.assertIn(">1,234,567<", render_npm(NpmTotal("easegit-cli", 1234567), THEMES[1], tagline=TAGLINE))


class ContactButtonTests(unittest.TestCase):
    def test_buttons_are_linkedin_then_email(self):
        self.assertEqual([(c.key, c.label) for c in CONTACTS], [("linkedin", "LinkedIn"), ("email", "Email")])

    def test_each_button_is_a_felt_pill_with_its_label(self):
        for contact in CONTACTS:
            for theme in THEMES:
                with self.subTest(contact=contact.key, theme=theme.name):
                    svg = render_contact(contact, theme)
                    self.assertIn(f">{contact.label}<", svg)
                    self.assertEqual(size(svg)[0], CONTACT_W + 2 * CONTACT_MARGIN)

    def test_icon_and_label_are_centred_together(self):
        for contact in CONTACTS:
            with self.subTest(contact=contact.key):
                svg = render_contact(contact, THEMES[0])
                icon_x = float(re.search(r'<svg x="([\d.]+)" y=', svg).group(1))
                label_x = float(re.search(r'<text x="([\d.]+)"', svg).group(1))
                self.assertAlmostEqual(icon_x, CONTACT_W - (label_x + contact.label_w), delta=0.6)

    def test_every_rounded_corner_fits_its_shape(self):
        # SVG clamps an oversized rx/ry pair independently, which would leave the ends oval.
        for svg in (render_contact(CONTACTS[0], THEMES[0]), render_npm(NPM, THEMES[0], tagline=TAGLINE)):
            for rect in parse(svg).getElementsByTagName("rect"):
                if rect.getAttribute("rx"):
                    self.assertLessEqual(2 * float(rect.getAttribute("rx")), float(rect.getAttribute("height")))

    def test_no_address_is_drawn_on_the_button(self):
        for contact in CONTACTS:
            drawn = re.sub(r"data:[^)\"]+", "", render_contact(contact, THEMES[0]))
            self.assertNotRegex(drawn, r"[\w.+-]+@[\w-]+\.\w+")  # no e-mail address anywhere


class CharacterTests(unittest.TestCase):
    def setUp(self):
        self.plain = render_overview(profile(), THEMES[0], TODAY)
        self.seated = render_overview(profile(), THEMES[0], TODAY, CHARACTER)

    def rule(self, cls):
        return re.search(r"\." + re.escape(cls) + r"\{[^}]*\}", self.seated).group(0)

    def test_character_adds_room_above_the_card_and_every_motion_respects_reduced_motion(self):
        self.assertEqual(size(self.seated)[1], size(self.plain)[1] + SIT_H)
        self.assertEqual(size(self.seated)[0], size(self.plain)[0])
        reduced = re.search(r"prefers-reduced-motion:reduce\)\{([^{]*)\{animation:none\}", self.seated).group(1)
        self.assertEqual(sorted(reduced.split(",")), sorted(f".{cls}" for cls in ANIMATED))
        styles = self.seated[:self.seated.index("@media (prefers-reduced-motion")]
        moving = re.findall(r"\.([\w-]+)\{[^}]*animation:", styles)
        self.assertEqual(sorted(moving), sorted(ANIMATED))  # nothing animates that reduced motion does not stop

    def test_every_moving_part_is_drawn_once(self):
        for cls in ANIMATED:
            self.assertEqual(self.seated.count(f'class="{cls}"'), 2 if cls == "lid" else 1, cls)

    def test_greeting_plays_once_and_the_rest_arrives_once_then_idles_forever(self):
        hello = self.rule("hello")
        self.assertIn(" 1 both", hello)
        self.assertNotIn("infinite", hello)
        for track in TRACKS:
            runs = self.rule(track.cls).removeprefix(f".{track.cls}{{animation:").removesuffix("}").split(",")
            if track.arrival:
                self.assertEqual(runs.pop(0), f"{track.cls}-in {ARRIVAL:g}s {track.timing} 1")
            # the loop starts when the arrival ends, so the two never fight over one part
            self.assertEqual(runs, [f"{track.cls} {LOOP:g}s {track.timing} {ARRIVAL:g}s infinite"])

    def test_every_track_starts_and_ends_at_rest_so_the_loop_has_no_jump(self):
        for name in re.findall(r"@keyframes ([\w-]+)\{", self.seated):
            if name in ("breathe", "blink", "hello"):
                continue
            body = re.search(r"@keyframes " + name + r"\{((?:[^{}]*\{[^{}]*\})*)\}", self.seated).group(1)
            frames = re.findall(r"([\d.]+)%\{([^}]*)\}", body)
            self.assertEqual((frames[0][0], frames[-1][0]), ("0", "100"), name)
            self.assertEqual(frames[0][1], frames[-1][1], name)
            self.assertNotRegex(frames[0][1], r"[1-9]", name)  # all zeros: as photographed

    def test_steps_run_forward_and_stay_inside_their_clip(self):
        for track in TRACKS:
            for steps, total in ((track.arrival, ARRIVAL), (track.idle, LOOP)):
                times = [step[0] for step in steps]
                self.assertEqual(times, sorted(set(times)), track.cls)
                self.assertTrue(all(0 <= t <= total for t in times), track.cls)
                marks = [_percent(t, total) for t in times]
                self.assertEqual(len(marks), len(set(marks)), track.cls)  # no two steps round to one keyframe

    def test_he_never_jumps_out_of_the_space_above_the_card(self):
        tracks = {track.cls: track.arrival + track.idle for track in TRACKS}
        self.assertEqual(min(step[1] for step in tracks["hop"]), -HOP)  # what headroom() allows for
        self.assertEqual(min(step[2] for step in tracks["head"]), -HEAD_RISE)
        self.assertLessEqual(headroom(CHARACTER.rig), SIT_H)

    def test_keyframes_pad_with_rest_and_trim_percentages(self):
        made = keyframes("k", 8.0, ((2.0, 3, -1), (3.0, 0, 0)), lambda a, b: f"x:{a:g},{b:g}")
        self.assertEqual(made, "@keyframes k{0%{x:0,0}25%{x:3,-1}37.5%{x:0,0}100%{x:0,0}}")
        whole = keyframes("k", 8.0, ((0.0, 0), (8.0, 0)), lambda a: f"x:{a:g}")
        self.assertEqual(whole, "@keyframes k{0%{x:0}100%{x:0}}")

    def test_greeting_and_open_mouth_are_hidden_without_animation(self):
        self.assertIn(GREETING, self.seated)
        self.assertEqual(self.seated.count('<g class="hello" opacity="0">'), 1)  # no CSS: no bubble
        self.assertEqual(self.seated.count('<path class="talk" opacity="0"'), 1)  # and a closed smile

    def test_greeting_bubble_fits_the_empty_space_above_the_card(self):
        tip_x, tip_y = map(float, re.search(
            r'<g transform="translate\(([\d.]+) ([\d.]+)\)"><g class="hello"', self.seated).groups())
        self.assertGreater(tip_x - BUBBLE_W - TAIL_W, PAD)  # clear of the card's left padding
        self.assertLess(tip_y + BUBBLE_H / 2, SIT_H)  # wholly above the card edge

    def test_character_sits_in_front_of_the_card_on_its_top_edge(self):
        card_surface = self.seated.index(f'fill="{THEMES[0].bg}"')
        self.assertGreater(self.seated.index('<use href="#plush-body"/>'), card_surface)
        self.assertIn(f'translate({SEAT_CENTRE_X:.1f} {SIT_H:.1f}) scale', self.seated)  # seat on the edge

    def test_pupils_are_under_the_head_that_masks_them_and_the_face_is_over_it(self):
        order = [self.seated.index(CHARACTER.images[name]) for name in ("pupils", "head", "brows")]
        self.assertEqual(order, sorted(order))
        self.assertLess(self.seated.index("<ellipse"), order[0])  # the whites, behind the pupils
        self.assertGreater(self.seated.index('class="lid"'), order[2])

    def test_head_parts_turn_together_about_the_neck(self):
        groups = {g.getAttribute("class"): g for g in parse(self.seated).getElementsByTagName("g")}
        nx, ny = CHARACTER.rig.neck
        self.assertEqual(groups["head"].parentNode.getAttribute("transform"), f"translate({nx} {ny})")

        def inside(node, cls):
            while node is not None and node.nodeType == node.ELEMENT_NODE:
                if node.getAttribute("class") == cls:
                    return True
                node = node.parentNode
            return False

        within = [n.getAttribute("class") for tag in ("g", "path") for n in groups["head"].getElementsByTagName(tag)
                  if n.getAttribute("class")]
        self.assertEqual(sorted(within), ["brow", "lid", "lid", "look", "talk"])
        for cls in ("arm", "kick-l", "kick-r"):
            self.assertFalse(inside(groups[cls], "head"), cls)
        for cls in ("head", "arm", "kick-l", "kick-r"):  # and all of him hops, sways and breathes as one
            for outer in ("hop", "sway", "breathe"):
                self.assertTrue(inside(groups[cls], outer), (cls, outer))

    def test_seat_shadow_falls_only_on_the_card(self):
        self.assertIn(f'<clipPath id="on-card"><rect x="0" y="{SIT_H}"', self.seated)
        self.assertIn('<g clip-path="url(#on-card)">', self.seated)

    def test_shadow_is_cast_from_exactly_where_the_figure_stands(self):
        figure_x, figure_y = map(float, re.search(r'translate\(([\d.]+) ([\d.]+)\) scale\(0.5\)"><g class="hop"',
                                                  self.seated).groups())
        offset_x, offset_y = map(float, re.search(r'translate\(-([\d.]+) -([\d.]+)\)">\s*<use href="#plush-body"/>',
                                                  self.seated).groups())
        shadow_x, shadow_y = map(float, re.search(r'clip-path="url\(#on-card\)"><g transform="translate\(([\d.]+) ([\d.]+)\)',
                                                  self.seated).groups())
        self.assertAlmostEqual(shadow_x, figure_x - offset_x * 0.5, delta=0.06)
        self.assertAlmostEqual(shadow_y, figure_y - offset_y * 0.5, delta=0.06)

    def test_ids_are_unique_within_each_card(self):
        for svg in (self.seated, render_solving(SOLVING, THEMES[1]), render_languages([("Python", 1.0)], THEMES[1]),
                    render_npm(NPM, THEMES[1], tagline=TAGLINE), render_contact(CONTACTS[0], THEMES[1])):
            ids = re.findall(r' id="([^"]+)"', svg)
            self.assertEqual(len(ids), len(set(ids)), ids)

    def test_every_layer_is_embedded_exactly_once(self):
        for name in LAYERS:
            self.assertEqual(self.seated.count(CHARACTER.images[name]), 1, name)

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
