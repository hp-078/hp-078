"""LeetCode solved counts from LeetCode's public GraphQL endpoint."""
from __future__ import annotations

from dataclasses import dataclass

from net import FetchError, post_json

API = "https://leetcode.com/graphql"
DIFFICULTIES = ("Easy", "Medium", "Hard")

QUERY = """
query($username: String!) {
  matchedUser(username: $username) {
    username
    submitStatsGlobal { acSubmissionNum { difficulty count } }
  }
  allQuestionsCount { difficulty count }
}
"""


@dataclass(frozen=True)
class Difficulty:
    name: str
    solved: int
    total: int


@dataclass(frozen=True)
class LeetCodeStats:
    username: str
    solved: int
    total: int
    by_difficulty: tuple[Difficulty, ...]


def fetch_leetcode(username: str) -> LeetCodeStats:
    response = post_json(
        API,
        {"query": QUERY, "variables": {"username": username}},
        {"Referer": "https://leetcode.com"},
        timeout=20,
    )
    try:
        data = response["data"]
        user = data.get("matchedUser")
        if user is None:
            raise FetchError(f"LeetCode user {username!r} not found")
        solved = {row["difficulty"]: int(row["count"]) for row in user["submitStatsGlobal"]["acSubmissionNum"]}
        totals = {row["difficulty"]: int(row["count"]) for row in data["allQuestionsCount"]}
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        # LeetCode's API is unofficial: a changed shape must not take the GitHub cards down with it.
        raise FetchError(f"LeetCode answered in an unexpected shape: {exc!r}") from exc
    return LeetCodeStats(
        username=user["username"],
        solved=solved.get("All", 0),
        total=totals.get("All", 0),
        by_difficulty=tuple(Difficulty(d, solved.get(d, 0), totals.get(d, 0)) for d in DIFFICULTIES),
    )
