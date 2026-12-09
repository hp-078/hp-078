"""Pure stat calculations. No network, no SVG — easy to test."""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


@dataclass(frozen=True)
class Streak:
    length: int
    start: str | None
    end: str | None


NO_STREAK = Streak(0, None, None)


def _merged_days(calendar: Iterable[Mapping]) -> list[tuple[date, int]]:
    """Deduplicate by date (year queries can overlap) and sort ascending."""
    by_date: dict[str, int] = {}
    for day in calendar:
        by_date[day["date"]] = max(by_date.get(day["date"], 0), int(day["count"]))
    return [(date.fromisoformat(d), c) for d, c in sorted(by_date.items())]


def _runs(days: list[tuple[date, int]]) -> list[Streak]:
    """Every run of consecutive calendar days with at least one contribution."""
    runs: list[Streak] = []
    start: date | None = None
    prev: date | None = None
    for day, count in days:
        contiguous = prev is not None and day - prev == timedelta(days=1)
        if count > 0 and start is not None and contiguous:
            prev = day
            continue
        if start is not None:
            runs.append(Streak((prev - start).days + 1, start.isoformat(), prev.isoformat()))
            start = None
        if count > 0:
            start = day
        prev = day
    if start is not None:
        runs.append(Streak((prev - start).days + 1, start.isoformat(), prev.isoformat()))
    return runs


def streaks(calendar: Iterable[Mapping]) -> tuple[Streak, Streak]:
    """(current, longest). An idle *last* day (today, not over yet) keeps the current streak alive."""
    days = _merged_days(calendar)
    if not days:
        return NO_STREAK, NO_STREAK
    runs = _runs(days)
    if not runs:
        return NO_STREAK, NO_STREAK
    longest = max(runs, key=lambda r: (r.length, r.end))
    last_day = days[-1][0]
    tail = runs[-1]
    tail_end = date.fromisoformat(tail.end)
    current = tail if (last_day - tail_end).days <= 1 else NO_STREAK
    return current, longest


def weekly_totals(weeks: Sequence[Sequence[Mapping]]) -> list[int]:
    return [sum(int(d["count"]) for d in week) for week in weeks]


def active_days(calendar: Iterable[Mapping]) -> int:
    return sum(1 for d in calendar if int(d["count"]) > 0)


def month_ticks(week_starts: Sequence[str]) -> list[tuple[int, str]]:
    """(week index, month label) for each week that opens a new month."""
    ticks: list[tuple[int, str]] = []
    for i in range(1, len(week_starts)):
        prev_m = date.fromisoformat(week_starts[i - 1]).month
        this_m = date.fromisoformat(week_starts[i]).month
        if this_m != prev_m:
            ticks.append((i, MONTHS[this_m - 1]))
    return ticks


def language_shares(
    repos: Iterable[Mapping],
    exclude: set[str],
    known: set[str],
    size_weight: float = 0.5,
    count_weight: float = 0.5,
    min_share: float = 0.0,
) -> list[tuple[str, float]]:
    """Share per language, weighted by bytes^size_weight * repo_count^count_weight.

    Languages without a colour slot (`known`) or below `min_share` fold into a
    trailing "Other" so a new language never gets a generated colour.
    """
    size: dict[str, int] = {}
    count: dict[str, int] = {}
    for repo in repos:
        for lang, nbytes in repo["languages"].items():
            if lang in exclude or nbytes <= 0:
                continue
            size[lang] = size.get(lang, 0) + nbytes
            count[lang] = count.get(lang, 0) + 1
    scores = {lang: math.pow(size[lang], size_weight) * math.pow(count[lang], count_weight) for lang in size}
    total = sum(scores.values())
    if total == 0:
        return []
    kept: list[tuple[str, float]] = []
    other = 0.0
    for lang, score in sorted(scores.items(), key=lambda kv: kv[1], reverse=True):
        share = score / total
        if lang in known and share >= min_share:
            kept.append((lang, share))
        else:
            other += share
    return kept + ([("Other", other)] if other > 0 else [])


def compact(n: int) -> str:
    """Full digits under 10,000; one-decimal K/M above."""
    if n < 10_000:
        return f"{n:,}"
    thousands = round(n / 1000, 1)
    if thousands < 1000:
        return f"{thousands:.1f}K".replace(".0K", "K")
    return f"{n / 1_000_000:.1f}M".replace(".0M", "M")


def _day_month(d: date) -> str:
    return f"{d.day} {MONTHS[d.month - 1]}"


def format_range(start: str | None, end: str | None, this_year: int) -> str:
    """'3 Mar – 16 Apr' (this year) or '3 Mar – 16 Apr 2025' (older)."""
    if not start or not end:
        return ""
    a, b = date.fromisoformat(start), date.fromisoformat(end)
    text = _day_month(a) if a == b else f"{_day_month(a)} – {_day_month(b)}"
    return text if b.year == this_year else f"{text} {b.year}"
