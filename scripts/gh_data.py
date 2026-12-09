"""GitHub data via GraphQL. Only public data is read, so the Action's GITHUB_TOKEN is enough.

Private work shows up only as the anonymous counts GitHub already publishes on the
profile calendar ("include private contributions"); no private repo is named or read.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from net import FetchError, post_json

API = "https://api.github.com/graphql"

PROFILE_QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    name
    createdAt
    contributionsCollection {
      contributionYears
      contributionCalendar {
        totalContributions
        weeks { firstDay contributionDays { date contributionCount } }
      }
    }
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100, after: $after) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        name
        stargazerCount
        languages(first: 20, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } }
      }
    }
  }
}
"""

YEAR_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


@dataclass(frozen=True)
class Week:
    start: str
    total: int


@dataclass(frozen=True)
class Repo:
    name: str
    stars: int
    languages: dict


@dataclass(frozen=True)
class GitHubProfile:
    login: str
    name: str
    created_at: str
    public_repos: int
    stars: int
    all_time_contributions: int
    past_year_contributions: int
    past_year_weeks: tuple[Week, ...]
    past_year_days: tuple[dict, ...]
    all_days: tuple[dict, ...]
    repos: tuple[Repo, ...]


def _query(token: str, query: str, variables: dict) -> dict:
    data = post_json(API, {"query": query, "variables": variables}, {"Authorization": f"bearer {token}"})
    user = data.get("data", {}).get("user")
    if user is None:
        raise FetchError(f"GitHub user {variables.get('login')!r} not found")
    return user


def _days(calendar: dict) -> list[dict]:
    return [
        {"date": d["date"], "count": d["contributionCount"]}
        for week in calendar["weeks"]
        for d in week["contributionDays"]
    ]


def _repos(token: str, login: str, first_page: dict) -> tuple[int, list[dict]]:
    page = first_page["repositories"]
    nodes = list(page["nodes"])
    cursor = None
    while page["pageInfo"]["hasNextPage"]:
        next_cursor = page["pageInfo"]["endCursor"]
        if not next_cursor or next_cursor == cursor:
            raise FetchError("GitHub repository pagination did not advance")
        cursor = next_cursor
        page = _query(token, PROFILE_QUERY, {"login": login, "after": cursor})["repositories"]
        nodes.extend(page["nodes"])
    return page["totalCount"], nodes


def _year_calendar(token: str, login: str, year: int, now: datetime) -> dict:
    start = datetime(year, 1, 1, tzinfo=timezone.utc)
    end = min(datetime(year, 12, 31, 23, 59, 59, tzinfo=timezone.utc), now)
    variables = {"login": login, "from": start.isoformat(), "to": end.isoformat()}
    return _query(token, YEAR_QUERY, variables)["contributionsCollection"]["contributionCalendar"]


def fetch_github(login: str, token: str, profile_repo: str | None = None) -> GitHubProfile:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    user = _query(token, PROFILE_QUERY, {"login": login, "after": None})
    collection = user["contributionsCollection"]
    calendar = collection["contributionCalendar"]

    all_days: list[dict] = []
    all_time = 0
    for year in sorted(collection["contributionYears"]):
        year_calendar = _year_calendar(token, login, year, now)
        all_time += year_calendar["totalContributions"]
        all_days.extend(_days(year_calendar))

    total_repos, nodes = _repos(token, login, user)
    repos = tuple(
        Repo(
            name=n["name"],
            stars=n["stargazerCount"],
            languages={e["node"]["name"]: e["size"] for e in n["languages"]["edges"]},
        )
        for n in nodes
        if n["name"] != (profile_repo or login)
    )
    return GitHubProfile(
        login=login,
        name=user["name"] or login,
        created_at=user["createdAt"],
        public_repos=total_repos,
        stars=sum(r.stars for r in repos),
        all_time_contributions=all_time,
        past_year_contributions=calendar["totalContributions"],
        past_year_weeks=tuple(
            Week(w["firstDay"], sum(d["contributionCount"] for d in w["contributionDays"])) for w in calendar["weeks"]
        ),
        past_year_days=tuple(_days(calendar)),
        all_days=tuple(all_days),
        repos=repos,
    )
