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


class FetchError(RuntimeError):
    """A data source could not be reached or answered with something unusable."""

    def __init__(self, message: str, transient: bool = False) -> None:
        super().__init__(message)
        self.transient = transient


def _post_once(request: urllib.request.Request, timeout: float) -> dict:
    url = request.full_url
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise FetchError(f"{url} answered HTTP {exc.code}", transient=exc.code >= 500) from exc
    except (OSError, http.client.HTTPException, ValueError) as exc:  # URLError, timeouts, bad JSON/UTF-8
        raise FetchError(f"{url} unreachable or unreadable: {exc}", transient=True) from exc
    if not isinstance(data, dict):
        raise FetchError(f"{url} answered with something other than a JSON object")
    if data.get("errors"):
        messages = "; ".join(str(e.get("message", e)) if isinstance(e, dict) else str(e) for e in data["errors"])
        raise FetchError(f"{url} returned errors: {messages}")
    return data


def post_json(url: str, payload: Mapping, headers: Mapping[str, str] | None = None, timeout: float = 30,
              retries: int = RETRIES) -> dict:
    """POST JSON, return the decoded object. Retries only transient failures (5xx, network)."""
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT, **(headers or {})},
    )
    for attempt in range(retries + 1):
        try:
            return _post_once(request, timeout)
        except FetchError as exc:
            if not exc.transient or attempt == retries:
                raise
            time.sleep(BACKOFF_SECONDS * (attempt + 1))
    raise AssertionError("unreachable")
