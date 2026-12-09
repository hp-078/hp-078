"""Build the profile stat cards into assets/stats/ (light + dark variant of each).

Env: GITHUB_TOKEN (required), GH_LOGIN, LEETCODE_USER, OUT_DIR.
A failing LeetCode fetch keeps the previous LeetCode cards; a failing GitHub fetch
exits non-zero and leaves every committed card untouched.
"""
from __future__ import annotations

import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from cards import render_languages, render_leetcode, render_overview
from gh_data import fetch_github
from lc_data import fetch_leetcode
from metrics import language_shares
from net import FetchError
from theme import EXCLUDED_LANGUAGES, LIGHT, THEMES

LOG = logging.getLogger("profile-stats")
MIN_LANGUAGE_SHARE = 0.02


def write_if_changed(path: Path, content: str) -> bool:
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8", newline="\n")
    tmp.replace(path)
    return True


def render_all(out_dir: Path, name: str, render) -> int:
    changed = 0
    for theme in THEMES:
        changed += write_if_changed(out_dir / f"{name}-{theme.name}.svg", render(theme))
    return changed


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        LOG.error("GITHUB_TOKEN is not set")
        return 2
    login = os.environ.get("GH_LOGIN", "hp-078")
    leetcode_user = os.environ.get("LEETCODE_USER", "hp078")
    out_dir = Path(os.environ.get("OUT_DIR", "assets/stats"))
    today = datetime.now(timezone.utc).date()

    try:
        profile = fetch_github(login, token)
    except FetchError as exc:
        LOG.error("GitHub fetch failed, cards left as they were: %s", exc)
        return 1

    shares = language_shares(
        [{"languages": r.languages} for r in profile.repos],
        exclude=set(EXCLUDED_LANGUAGES),
        known=set(LIGHT.languages),
        min_share=MIN_LANGUAGE_SHARE,
    )
    changed = render_all(out_dir, "overview", lambda t: render_overview(profile, t, today))
    changed += render_all(out_dir, "languages", lambda t: render_languages(shares, t))

    try:
        stats = fetch_leetcode(leetcode_user)
        changed += render_all(out_dir, "leetcode", lambda t: render_leetcode(stats, t))
    except FetchError as exc:
        LOG.warning("LeetCode fetch failed, previous LeetCode cards kept: %s", exc)

    LOG.info("%d card file(s) updated in %s", changed, out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
