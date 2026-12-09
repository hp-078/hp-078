"""The three cards. Pure functions: data + theme in, SVG text out."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from character import CSS as CHARACTER_CSS
from character import SIT_H, Character, render_sitting
from gh_data import GitHubProfile, Week
from codolio_data import SolvingStats
from npm_data import NpmTotal
from metrics import MONTHS, active_days, compact, format_range, month_ticks, streaks
from svg import BAR_GAP, card, clip, column, esc, icon, segmented_bar, text, tspan
from theme import Theme

OVERVIEW_W, OVERVIEW_H = 840, 322
SMALL_W, SMALL_H = 410, 206
PAD = 36
SMALL_PAD = 30
CARD_GAP = OVERVIEW_W - 2 * SMALL_W  # between the two small cards, and below the overview
BASELINE_GAP = 6  # the line box already leaves this much below the overview image
NPM_H = 84  # the slim full-width npm card
NAME_LIMIT, HANDLE_LIMIT = 40, 24
ROW_Y, ROW_STEP, BAR_Y = 92, 26, 170  # shared by both small cards so they line up


@dataclass(frozen=True)
class Tile:
    icon: str
    label: str
    value: str
    unit: str
    sub: str


# ---------------------------------------------------------------- overview ---

def overview_tiles(profile: GitHubProfile, this_year: int) -> tuple[Tile, ...]:
    _, longest = streaks(profile.all_days)
    stars = f"{profile.stars} star" + ("" if profile.stars == 1 else "s")
    return (
        Tile("pulse", "Contributions", compact(profile.all_time_contributions), "", "all time"),
        Tile("calendar", "Past year", compact(profile.past_year_contributions), "", "contributions"),
        Tile("git-commit", "Active days", compact(active_days(profile.past_year_days)), "", "in the past year"),
        Tile("flame", "Longest streak", str(longest.length), " days" if longest.length != 1 else " day",
             format_range(longest.start, longest.end, this_year)),
        Tile("repo", "Public repos", compact(profile.public_repos), "", stars),
    )


def _tiles(tiles: Sequence[Tile], theme: Theme) -> list[str]:
    width = (OVERVIEW_W - 2 * PAD) / len(tiles)
    out: list[str] = []
    for i, tile in enumerate(tiles):
        x0 = PAD + i * width
        x = x0 + (18 if i else 0)
        if i:
            out.append(f'<line x1="{x0:.1f}" y1="110" x2="{x0:.1f}" y2="182" stroke="{theme.hairline}"/>')
        out.append(icon(tile.icon, x, 114, 14, theme.muted))
        out.append(text(x + 20, 125.5, esc(tile.label), size=12.5, fill=theme.muted))
        value = tspan(tile.value) + (tspan(tile.unit, size=14, fill=theme.muted, weight=400) if tile.unit else "")
        out.append(text(x, 160, value, size=28, fill=theme.text, weight=600))
        out.append(text(x, 180, esc(tile.sub), size=11.5, fill=theme.muted))
    return out


def _weekly_chart(weeks: Sequence[Week], theme: Theme) -> list[str]:
    if not weeks:
        return []
    top, base = 242.0, 282.0
    slot = (OVERVIEW_W - 2 * PAD) / len(weeks)
    peak = max(w.total for w in weeks)
    out = [text(PAD, 214, "Weekly contributions · past 12 months", size=12, fill=theme.muted),
           f'<line x1="{PAD}" y1="{base + 0.5}" x2="{OVERVIEW_W - PAD}" y2="{base + 0.5}" stroke="{theme.hairline}"/>']
    peak_index = max((i for i, w in enumerate(weeks) if w.total == peak), default=0)
    for i, week in enumerate(weeks):
        if week.total <= 0 or peak <= 0:
            continue
        height = max(2.5, (base - top) * week.total / peak)
        colour = theme.accent if i == len(weeks) - 1 else theme.bar
        out.append(column(PAD + i * slot + BAR_GAP / 2, base, slot - BAR_GAP, height, colour))
    if peak > 0:
        px = min(max(PAD + (peak_index + 0.5) * slot, PAD + 10), OVERVIEW_W - PAD - 10)
        out.append(text(px, top - 5, compact(peak), size=11, fill=theme.text, weight=600, anchor="middle"))
    for index, label in month_ticks([w.start for w in weeks]):
        x = PAD + index * slot
        if x < OVERVIEW_W - PAD - 22:
            out.append(text(x + 1, 300, label, size=11, fill=theme.muted))
    return out


def render_overview(profile: GitHubProfile, theme: Theme, today: date, character: Character | None = None) -> str:
    """With `character`, the plush sits on the card's top edge above the last tile."""
    joined = date.fromisoformat(profile.created_at[:10])
    tiles = overview_tiles(profile, today.year)
    body = [
        text(PAD, 58, esc(clip(profile.name, NAME_LIMIT)), size=22, fill=theme.text, weight=600),
        text(PAD, 82, esc(f"@{profile.login} · on GitHub since {MONTHS[joined.month - 1]} {joined.year}"),
             size=13, fill=theme.muted),
        *_tiles(tiles, theme),
        *_weekly_chart(profile.past_year_weeks, theme),
    ]
    desc = "; ".join(f"{t.label}: {t.value}{t.unit} {t.sub}".strip() for t in tiles)
    title = f"{profile.name} on GitHub"
    if character is None:
        return card(OVERVIEW_W, OVERVIEW_H, theme, title, desc, body)
    # Centred over the last tile, opposite the name.
    centre_x = PAD + (len(tiles) - 0.5) * (OVERVIEW_W - 2 * PAD) / len(tiles)
    seat = render_sitting(centre_x, (0, SIT_H, OVERVIEW_W, OVERVIEW_H), character, theme)
    return card(OVERVIEW_W, OVERVIEW_H, theme, title, desc, body, margin_top=SIT_H,
                front=[seat], extra_css=CHARACTER_CSS)


# ---------------------------------------------------------------- languages --

def _percent(share: float) -> str:
    return "<0.1%" if 0 < share < 0.001 else f"{share * 100:.1f}%"


def render_languages(shares: Sequence[tuple[str, float]], theme: Theme) -> str:
    colour = {name: theme.languages.get(name, theme.other) for name, _ in shares}
    inner = SMALL_W - 2 * SMALL_PAD
    col_w = inner / 2
    body = [
        text(SMALL_PAD, 50, "Languages", size=16, fill=theme.text, weight=600),
        text(SMALL_W - SMALL_PAD, 50, "public repos", size=12, fill=theme.muted, anchor="end"),
        segmented_bar(SMALL_PAD, BAR_Y, inner, 8, [(s, colour[n]) for n, s in shares], "langbar"),
    ]
    for i, (name, share) in enumerate(shares[:6]):
        x = SMALL_PAD + (i % 2) * (col_w + 6)
        y = ROW_Y + (i // 2) * ROW_STEP
        body.append(f'<circle cx="{x + 5}" cy="{y - 4.5}" r="5" fill="{colour[name]}"/>')
        body.append(text(x + 18, y, esc(name), size=13, fill=theme.text))
        body.append(text(x + col_w - 14, y, _percent(share), size=13, fill=theme.muted, anchor="end", cls="num"))
    desc = ", ".join(f"{n} {_percent(s)}" for n, s in shares)
    return card(SMALL_W, SMALL_H, theme, "Languages in public repositories", desc, body,
                margin_right=CARD_GAP // 2, margin_top=CARD_GAP - BASELINE_GAP)


# ---------------------------------------------------------- problem solving ---

SOLVING_ROWS, SOLVING_ROW_Y, SOLVING_ROW_STEP = 5, 76, 19


def solving_rows(stats: SolvingStats, limit: int = SOLVING_ROWS) -> list[tuple[str, str, int]]:
    """(key, name, solved) rows, most solved first; past `limit` the tail folds into "Other"."""
    rows = [(p.key, p.name, p.solved) for p in stats.platforms]
    if len(rows) <= limit:
        return rows
    # "_other" cannot clash with a real platform id (ids are plain words like "leetcode").
    return rows[: limit - 1] + [("_other", "Other", sum(r[2] for r in rows[limit - 1:]))]


def render_npm(total: NpmTotal, theme: Theme) -> str:
    """A slim full-width card under the two small ones: the package on the left, its total
    downloads on the right, set like the overview's tiles (small label over a big value).
    It takes the small cards' padding, so its text lines up with theirs right above it."""
    left, right = SMALL_PAD, OVERVIEW_W - SMALL_PAD
    downloads = f"{total.downloads:,}"
    body = [
        icon("package", left, 22, 14, theme.muted),
        text(left + 20, 33.5, "npm package", size=12.5, fill=theme.muted),
        text(left, 62, esc(clip(total.package, NAME_LIMIT)), size=20, fill=theme.text, weight=600),
        text(right, 33.5, "total downloads", size=12.5, fill=theme.muted, anchor="end"),
        text(right, 62, downloads, size=26, fill=theme.text, weight=600, anchor="end", cls="num"),
    ]
    return card(OVERVIEW_W, NPM_H, theme, f"{total.package} on npm",
                f"{total.package}: {downloads} total downloads on npm", body,
                margin_top=CARD_GAP - BASELINE_GAP)


def render_solving(stats: SolvingStats, theme: Theme) -> str:
    inner = SMALL_W - 2 * SMALL_PAD
    right = SMALL_W - SMALL_PAD
    rows = solving_rows(stats)
    colour = {key: theme.platforms.get(key, theme.other) for key, _, _ in rows}
    count = len(stats.platforms)
    across = f"across {count} platform" + ("" if count == 1 else "s")
    body = [
        text(SMALL_PAD, 50, "Problem solving", size=16, fill=theme.text, weight=600),
        text(right, 50, "on Codolio", size=12, fill=theme.muted, anchor="end"),
        text(SMALL_PAD, 114, compact(stats.total), size=40, fill=theme.text, weight=600),
        text(SMALL_PAD, 136, "questions solved", size=12.5, fill=theme.muted),
        text(SMALL_PAD, 153, across, size=12.5, fill=theme.muted),
    ]
    for i, (key, name, solved) in enumerate(rows):
        y = SOLVING_ROW_Y + i * SOLVING_ROW_STEP
        body.append(f'<circle cx="195" cy="{y - 4.5}" r="5" fill="{colour[key]}"/>')
        body.append(text(208, y, esc(name), size=12.5, fill=theme.text))
        body.append(text(right, y, f"{solved:,}", size=12.5, fill=theme.text, weight=600, anchor="end", cls="num"))
    total = max(stats.total, 1)
    body.append(segmented_bar(SMALL_PAD, BAR_Y, inner, 8, [(r[2] / total, colour[r[0]]) for r in rows], "solvebar"))
    desc = f"{stats.total} questions solved {across}: " + ", ".join(f"{r[1]} {r[2]}" for r in rows)
    return card(SMALL_W, SMALL_H, theme, "Problem solving across coding platforms", desc, body,
                margin_left=CARD_GAP // 2, margin_top=CARD_GAP - BASELINE_GAP)
