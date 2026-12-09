"""Total downloads of an npm package: every day npm has counted, summed.

npm's own page shows only weekly figures. Its public download counts (api.npmjs.org, no key)
begin on 10 Jan 2015 and answer a date range of up to 18 months, so the whole history is
asked for in one-year windows from that day to today. Days before the package existed
count as 0, so no publish date is needed and the registry document, which also lists the
maintainers' e-mail addresses, is never fetched. A parse failure reports the exception's
type, never the value that caused it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

from net import FetchError, get_json

POINT = "https://api.npmjs.org/downloads/point/"
FIRST_COUNTED_DAY = date(2015, 1, 10)  # npm's download counts begin here
WINDOW = timedelta(days=365)  # one request per year of history, well inside npm's 18 months
# npm package names: lowercase URL-safe characters, optionally scoped, never starting with . or _
NAME = re.compile(r"(?:@[a-z0-9~-][a-z0-9._~-]*/)?[a-z0-9~-][a-z0-9._~-]*")  # used with fullmatch
MAX_NAME = 214


@dataclass(frozen=True)
class NpmTotal:
    package: str
    downloads: int


def _windows(first: date, last: date) -> list[tuple[date, date]]:
    """Consecutive, non-overlapping [start, end] ranges covering first..last."""
    windows, start = [], first
    while start <= last:
        end = min(start + WINDOW - timedelta(days=1), last)
        windows.append((start, end))
        start = end + timedelta(days=1)
    return windows


def _count(value: object) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    raise ValueError("count is not a whole number")  # never echo the value: it is foreign data


def fetch_npm_total(package: str, today: date) -> NpmTotal:
    if len(package) > MAX_NAME or not NAME.fullmatch(package):
        raise FetchError(f"not an npm package name: {package!r}")
    total = 0
    try:
        for start, end in _windows(FIRST_COUNTED_DAY, today):
            answer = get_json(f"{POINT}{start.isoformat()}:{end.isoformat()}/{package}", timeout=25)
            total += _count(answer["downloads"])
    except (KeyError, TypeError, ValueError) as exc:
        raise FetchError(f"npm answered in an unexpected shape ({type(exc).__name__})") from None
    return NpmTotal(package, total)
