"""Solved-question counts per coding platform, from Codolio's public profile endpoint.

The endpoint is the one codolio.com's own profile page calls; it is unofficial, so any
change of shape becomes a FetchError and the previous card is kept. The response also
carries personal details (e-mail, college): only platform names and counts are read,
and the response is never logged.
"""
from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from urllib.parse import urlencode

from net import FetchError, get_json

API = "https://api.codolio.com/profile"

NAMES = MappingProxyType({
    "leetcode": "LeetCode", "geeksforgeeks": "GeeksforGeeks", "codechef": "CodeChef",
    "hackerrank": "HackerRank", "codeforces": "Codeforces", "atcoder": "AtCoder",
    "codestudio": "Code360", "code360": "Code360", "interviewbit": "InterviewBit",
})


@dataclass(frozen=True)
class Platform:
    key: str  # Codolio's id, e.g. "leetcode"
    name: str
    solved: int


@dataclass(frozen=True)
class SolvingStats:
    user_key: str
    platforms: tuple[Platform, ...]  # solved > 0, most solved first

    @property
    def total(self) -> int:
        return sum(p.solved for p in self.platforms)


NAME_LIMIT = 16  # longest platform name that fits a card row


def _ranked(platforms: list[Platform]) -> tuple[Platform, ...]:
    return tuple(sorted(platforms, key=lambda p: p.solved, reverse=True))


def _display_name(key: str) -> str:
    if key in NAMES:
        return NAMES[key]
    name = " ".join(key.replace("_", " ").replace("-", " ").split()).title()
    return name if len(name) <= NAME_LIMIT else name[: NAME_LIMIT - 1].rstrip() + "…"


def _count(value: object) -> int:
    """A solved count: a non-negative whole number (or its digit string). Anything else
    (floats, Infinity, booleans, text) means the API changed: refuse rather than guess."""
    if value is None:
        return 0
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    if isinstance(value, str) and value.isascii() and value.isdigit():
        return int(value)
    raise ValueError("count is not a whole number")  # never echo the value: it is foreign data


def _parse(response: dict, user_key: str) -> SolvingStats:
    if not response["status"]["success"]:
        raise FetchError(f"Codolio has no profile {user_key!r}")
    solved_by_name: dict[str, tuple[str, int]] = {}  # aliases (codestudio/code360) share one row
    for entry in response["data"]["platformProfiles"]["platformProfiles"] or []:
        key = str(entry["platform"]).lower()
        solved = _count((entry.get("totalQuestionStats") or {}).get("totalQuestionCounts"))
        name = _display_name(key)
        first_key, total = solved_by_name.get(name, (key, 0))
        solved_by_name[name] = (first_key, total + solved)
    return SolvingStats(user_key, _ranked([Platform(k, n, c) for n, (k, c) in solved_by_name.items() if c > 0]))


def fetch_codolio(user_key: str) -> SolvingStats:
    response = get_json(f"{API}?{urlencode({'userKey': user_key})}", timeout=25)
    try:
        stats = _parse(response, user_key)
    except (KeyError, TypeError, AttributeError, ValueError, OverflowError) as exc:
        # Only the exception type: its text could quote personal fields from the response.
        raise FetchError(f"Codolio answered in an unexpected shape ({type(exc).__name__})") from None
    if not stats.platforms:
        raise FetchError("Codolio lists no solved questions (profile empty or not synced)")
    return stats


def with_live_count(stats: SolvingStats, key: str, live: int) -> SolvingStats:
    """Codolio re-syncs a platform only when refreshed on its site, so it can lag the
    platform's own live count. Solved counts never go down: the higher number is current."""
    platforms = [p if p.key != key else Platform(p.key, p.name, max(p.solved, live)) for p in stats.platforms]
    if live > 0 and all(p.key != key for p in stats.platforms):
        platforms.append(Platform(key, _display_name(key), live))
    return SolvingStats(stats.user_key, _ranked(platforms))
