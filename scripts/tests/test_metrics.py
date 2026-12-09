"""Unit tests for the pure stat calculations (no network)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from metrics import (  # noqa: E402
    Streak,
    active_days,
    compact,
    format_range,
    language_shares,
    month_ticks,
    streaks,
    weekly_totals,
)


def days(*pairs):
    return [{"date": d, "count": c} for d, c in pairs]


class StreakTests(unittest.TestCase):
    def test_current_streak_runs_through_last_day(self):
        cal = days(("2026-12-01", 0), ("2026-12-02", 3), ("2026-12-03", 1), ("2026-12-04", 2))
        current, longest = streaks(cal)
        self.assertEqual(current, Streak(3, "2026-12-02", "2026-12-04"))
        self.assertEqual(longest, Streak(3, "2026-12-02", "2026-12-04"))

    def test_today_without_activity_does_not_break_current_streak(self):
        cal = days(("2026-12-01", 1), ("2026-12-02", 1), ("2026-12-03", 0))
        current, _ = streaks(cal)
        self.assertEqual(current, Streak(2, "2026-12-01", "2026-12-02"))

    def test_two_idle_days_end_the_current_streak(self):
        cal = days(("2026-12-01", 4), ("2026-12-02", 0), ("2026-12-03", 0))
        current, longest = streaks(cal)
        self.assertEqual(current.length, 0)
        self.assertEqual(longest, Streak(1, "2026-12-01", "2026-12-01"))

    def test_longest_streak_is_found_in_the_past(self):
        cal = days(
            ("2026-01-01", 1), ("2026-01-02", 1), ("2026-01-03", 1), ("2026-01-04", 0),
            ("2026-01-05", 1), ("2026-01-06", 0),
        )
        _, longest = streaks(cal)
        self.assertEqual(longest, Streak(3, "2026-01-01", "2026-01-03"))

    def test_missing_dates_break_a_streak(self):
        cal = days(("2026-01-01", 1), ("2026-01-03", 1))
        _, longest = streaks(cal)
        self.assertEqual(longest.length, 1)

    def test_duplicate_dates_across_year_queries_are_merged(self):
        cal = days(("2025-12-31", 2), ("2026-01-01", 1), ("2025-12-31", 2))
        current, _ = streaks(cal)
        self.assertEqual(current, Streak(2, "2025-12-31", "2026-01-01"))

    def test_empty_calendar(self):
        self.assertEqual(streaks([]), (Streak(0, None, None), Streak(0, None, None)))


class AggregateTests(unittest.TestCase):
    def test_weekly_totals_sum_each_week(self):
        weeks = [[{"count": 1}, {"count": 2}], [{"count": 0}], [{"count": 5}, {"count": 5}]]
        self.assertEqual(weekly_totals(weeks), [3, 0, 10])

    def test_active_days_counts_days_with_any_contribution(self):
        self.assertEqual(active_days(days(("a", 0), ("b", 1), ("c", 7))), 2)

    def test_month_ticks_mark_the_first_week_of_each_month(self):
        starts = ["2026-01-25", "2026-02-01", "2026-02-08", "2026-03-01", "2026-03-08"]
        self.assertEqual(month_ticks(starts), [(1, "Feb"), (3, "Mar")])


class LanguageShareTests(unittest.TestCase):
    REPOS = [
        {"languages": {"JavaScript": 900, "CSS": 5000}},
        {"languages": {"JavaScript": 100, "TypeScript": 400}},
        {"languages": {"Python": 100}},
    ]

    def test_excluded_languages_are_ignored_and_shares_sum_to_one(self):
        shares = language_shares(self.REPOS, exclude={"CSS"}, known={"JavaScript", "TypeScript", "Python"})
        names = [n for n, _ in shares]
        self.assertNotIn("CSS", names)
        self.assertAlmostEqual(sum(s for _, s in shares), 1.0, places=9)

    def test_weighting_blends_bytes_and_repo_count(self):
        shares = dict(language_shares(self.REPOS, exclude={"CSS"}, known={"JavaScript", "TypeScript", "Python"}))
        # JavaScript: sqrt(1000)*sqrt(2); TypeScript: sqrt(400)*1; Python: sqrt(100)*1
        js, ts, py = (1000 ** 0.5) * (2 ** 0.5), 20.0, 10.0
        self.assertAlmostEqual(shares["JavaScript"], js / (js + ts + py), places=9)

    def test_unknown_and_tiny_languages_fold_into_other_last(self):
        repos = [{"languages": {"JavaScript": 10_000, "Go": 9_000, "Python": 1}}]
        shares = language_shares(repos, exclude=set(), known={"JavaScript", "Python"}, min_share=0.02)
        self.assertEqual([n for n, _ in shares], ["JavaScript", "Other"])

    def test_no_languages_returns_empty(self):
        self.assertEqual(language_shares([], exclude=set(), known=set()), [])


class FormatTests(unittest.TestCase):
    def test_compact_keeps_full_numbers_under_ten_thousand(self):
        self.assertEqual(compact(7), "7")
        self.assertEqual(compact(1284), "1,284")
        self.assertEqual(compact(12_900), "12.9K")
        self.assertEqual(compact(4_200_000), "4.2M")

    def test_compact_rolls_over_to_millions_instead_of_1000k(self):
        self.assertEqual(compact(999_960), "1M")
        self.assertEqual(compact(999_940), "999.9K")

    def test_format_range_same_year_omits_year(self):
        self.assertEqual(format_range("2026-03-03", "2026-04-16", this_year=2026), "3 Mar – 16 Apr")

    def test_format_range_past_year_shows_year(self):
        self.assertEqual(format_range("2025-03-03", "2025-04-16", this_year=2026), "3 Mar – 16 Apr 2025")

    def test_format_range_single_day(self):
        self.assertEqual(format_range("2026-12-09", "2026-12-09", this_year=2026), "9 Dec")

    def test_format_range_none(self):
        self.assertEqual(format_range(None, None, this_year=2026), "")


if __name__ == "__main__":
    unittest.main()
