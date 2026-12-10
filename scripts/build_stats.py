"""Build the profile stat cards into assets/stats/ (light + dark variant of each).

Env: GITHUB_TOKEN (required), GH_LOGIN, LEETCODE_USER, CODOLIO_USER, NPM_PACKAGE, OUT_DIR;
HEADLINE and NPM_TAGLINE override the texts below (an empty value drops the line).
Each source fails on its own: a failing Codolio fetch keeps the previous problem-solving
cards (a failing LeetCode fetch only loses the live LeetCode top-up), a failing npm fetch
keeps the previous npm cards, and a failing GitHub fetch or missing token keeps the
overview and language cards and exits non-zero once the other cards are refreshed.
"""
from __future__ import annotations

import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from cards import CONTACTS, render_contact, render_languages, render_npm, render_overview, render_solving
from character import load_character
from codolio_data import fetch_codolio, with_live_count
from gh_data import fetch_github
from lc_data import fetch_leetcode
from metrics import language_shares
from npm_data import fetch_npm_total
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


def build_solving(out_dir: Path, codolio_user: str, leetcode_user: str) -> int:
    """Codolio's per-platform counts, topped up with LeetCode's live count (Codolio can lag)."""
    try:
        solving = fetch_codolio(codolio_user)
    except FetchError as exc:
        LOG.warning("Codolio fetch failed, previous problem-solving cards kept: %s", exc)
        return 0
    try:
        solving = with_live_count(solving, "leetcode", fetch_leetcode(leetcode_user).solved)
    except FetchError as exc:
        LOG.warning("LeetCode live count unavailable, using Codolio's: %s", exc)
    return render_all(out_dir, "solving", lambda t: render_solving(solving, t))


DEFAULT_HEADLINE = "Full-stack developer · TypeScript, Python & AI automation"
DEFAULT_TAGLINE = "Automatic checkpoints before Git can hurt you"


def build_github(out_dir: Path, login: str, token: str, headline: str) -> int:
    """Overview + languages. Raises FetchError, leaving both cards as they were."""
    profile = fetch_github(login, token)
    today = datetime.now(timezone.utc).date()
    shares = language_shares(
        [{"languages": r.languages} for r in profile.repos],
        exclude=set(EXCLUDED_LANGUAGES),
        known=set(LIGHT.languages),
        min_share=MIN_LANGUAGE_SHARE,
    )
    character = load_character()
    if character is None:
        LOG.warning("Character layers missing, unreadable or resized; overview card drawn without him")
    changed = render_all(out_dir, "overview", lambda t: render_overview(profile, t, today, character, headline))
    return changed + render_all(out_dir, "languages", lambda t: render_languages(shares, t))


def build_npm(out_dir: Path, package: str, tagline: str) -> int:
    """Total downloads of the owner's npm package, summed over every day npm has counted."""
    try:
        total = fetch_npm_total(package, datetime.now(timezone.utc).date())
    except FetchError as exc:
        LOG.warning("npm fetch failed, previous npm cards kept: %s", exc)
        return 0
    return render_all(out_dir, "npm", lambda t: render_npm(total, t, tagline=tagline))


def build_contacts(out_dir: Path) -> int:
    """The contact buttons carry no data: drawn every run, written only when the drawing changed."""
    return sum(render_all(out_dir, f"contact-{c.key}", lambda t, c=c: render_contact(c, t)) for c in CONTACTS)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    out_dir = Path(os.environ.get("OUT_DIR", "assets/stats"))
    status, changed = 0, 0
    changed += build_contacts(out_dir)  # no network: nothing later can keep them from being drawn
    if not token:
        LOG.error("GITHUB_TOKEN is not set; overview and language cards left as they were")
        status = 2
    else:
        try:
            changed += build_github(out_dir, os.environ.get("GH_LOGIN", "hp-078"), token,
                                    os.environ.get("HEADLINE", DEFAULT_HEADLINE).strip())
        except FetchError as exc:
            LOG.error("GitHub fetch failed, overview and language cards left as they were: %s", exc)
            status = 1
    changed += build_solving(out_dir, os.environ.get("CODOLIO_USER", "hp-078"),
                             os.environ.get("LEETCODE_USER", "hp078"))
    changed += build_npm(out_dir, os.environ.get("NPM_PACKAGE", "easegit-cli"),
                         os.environ.get("NPM_TAGLINE", DEFAULT_TAGLINE).strip())
    LOG.info("%d card file(s) updated in %s", changed, out_dir)
    return status


if __name__ == "__main__":
    sys.exit(main())
