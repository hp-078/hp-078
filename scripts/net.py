"""Tiny JSON-over-HTTP helper (stdlib only, so the Action needs no pip install)."""
from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.request
from collections.abc import Mapping

USER_AGENT = "profile-stats (+https://github.com/hp-078/hp-078)"
RETRIES = 2
BACKOFF_SECONDS = 3.0
MAX_BYTES = 5_000_000  # far above any real answer; caps an unofficial endpoint gone wrong
ERROR_TEXT_LIMIT = 200
TRANSIENT_STATUS = 429  # rate limited: worth a retry, like any 5xx


class FetchError(RuntimeError):
    """A data source could not be reached or answered with something unusable."""

    def __init__(self, message: str, transient: bool = False) -> None:
        super().__init__(message)
        self.transient = transient


def _request_once(request: urllib.request.Request, timeout: float) -> dict:
    url = request.full_url
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise FetchError(f"{url} answered with more than {MAX_BYTES} bytes")
        data = json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        exc.close()
        transient = exc.code >= 500 or exc.code == TRANSIENT_STATUS
        raise FetchError(f"{url} answered HTTP {exc.code}", transient=transient) from None
    except (OSError, http.client.HTTPException, ValueError) as exc:  # URLError, timeouts, bad JSON/UTF-8
        raise FetchError(f"{url} unreachable or unreadable: {exc}", transient=True) from exc
    if not isinstance(data, dict):
        raise FetchError(f"{url} answered with something other than a JSON object")
    if data.get("errors"):
        messages = "; ".join(str(e.get("message", e)) if isinstance(e, dict) else str(e) for e in data["errors"])
        raise FetchError(f"{url} returned errors: {messages[:ERROR_TEXT_LIMIT]}")
    return data


def post_json(url: str, payload: Mapping, headers: Mapping[str, str] | None = None, timeout: float = 30,
              retries: int = RETRIES) -> dict:
    """POST JSON, return the decoded object. Retries only transient failures (5xx, 429, network)."""
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT, **(headers or {})},
    )
    return _with_retries(request, timeout, retries)


def get_json(url: str, headers: Mapping[str, str] | None = None, timeout: float = 30, retries: int = RETRIES) -> dict:
    """GET, return the decoded object. Same retry rules as post_json."""
    request = urllib.request.Request(
        url, method="GET", headers={"Accept": "application/json", "User-Agent": USER_AGENT, **(headers or {})}
    )
    return _with_retries(request, timeout, retries)


def _with_retries(request: urllib.request.Request, timeout: float, retries: int) -> dict:
    for attempt in range(retries + 1):
        try:
            return _request_once(request, timeout)
        except FetchError as exc:
            if not exc.transient or attempt == retries:
                raise
            time.sleep(BACKOFF_SECONDS * (attempt + 1))
    raise AssertionError("unreachable")
