"""Colours taken from the felt plush avatar: camel felt, chocolate hair, and the
shirt's ochre / navy / terracotta. Every categorical set below was validated
(OKLab CVD dE >= 8 across all pairs, normal-vision dE >= 15, contrast >= 3:1);
re-validate before changing a value.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

FONT = "'CardSans',-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"

# Markup/styling/config, not programming languages: left out of the language card.
EXCLUDED_LANGUAGES = frozenset(
    {"CSS", "SCSS", "Sass", "Less", "HTML", "EJS", "Handlebars", "Pug", "Procfile", "Dockerfile", "Makefile", "Batchfile",
     "Jupyter Notebook"}
)


@dataclass(frozen=True)
class Theme:
    name: str
    bg: str
    border: str
    stitch: str
    grain: float  # opacity of the felt texture
    text: str
    muted: str
    hairline: str
    bar: str  # weekly columns
    accent: str  # the current week
    languages: Mapping[str, str]  # fixed colour per language, never by rank
    other: str
    shadow: str  # what the seated character casts on the card
    shadow_alpha: float
    platforms: Mapping[str, str]  # fixed colour per coding platform (Codolio id), same validated hues


LIGHT = Theme(
    name="light",
    bg="#FBF6EE",
    border="#E9DCC9",
    stitch="#D9B48A",
    grain=0.11,
    text="#2B1D14",
    muted="#76604E",
    hairline="#E6D8C4",
    bar="#AD7B4B",
    accent="#97310C",
    languages=MappingProxyType(
        {"JavaScript": "#A87418", "TypeScript": "#365495", "Python": "#2E9C76", "Java": "#97310C", "C++": "#A860A7"}
    ),
    other="#A89A8A",
    shadow="#4A2E18",
    shadow_alpha=0.32,
    platforms=MappingProxyType(
        {"leetcode": "#A87418", "geeksforgeeks": "#2E9C76", "codechef": "#97310C", "codeforces": "#365495", "hackerrank": "#A860A7"}
    ),
)

DARK = Theme(
    name="dark",
    bg="#1B1410",
    border="#33261C",
    stitch="#5A4231",
    grain=0.13,
    text="#F3E6D3",
    muted="#B29C84",
    hairline="#382A1F",
    bar="#B88A5C",
    accent="#D2643F",
    languages=MappingProxyType(
        {"JavaScript": "#CF880D", "TypeScript": "#366CB5", "Python": "#47A681", "Java": "#9B4E38", "C++": "#C776C6"}
    ),
    other="#6E6156",
    shadow="#000000",
    shadow_alpha=0.55,
    platforms=MappingProxyType(
        {"leetcode": "#CF880D", "geeksforgeeks": "#47A681", "codechef": "#9B4E38", "codeforces": "#366CB5", "hackerrank": "#C776C6"}
    ),
)

THEMES = (LIGHT, DARK)

# Octicons 16px (MIT, github.com/primer/octicons); "linkedin" is Bootstrap Icons 16px (MIT, icons.getbootstrap.com).
ICONS = MappingProxyType(
    {
        "pulse": "M6 2c.306 0 .582.187.696.471L10 10.731l1.304-3.26A.751.751 0 0 1 12 7h3.25a.75.75 0 0 1 0 1.5h-2.742l-1.812 4.528a.751.751 0 0 1-1.392 0L6 4.77 4.696 8.03A.75.75 0 0 1 4 8.5H.75a.75.75 0 0 1 0-1.5h2.742l1.812-4.529A.751.751 0 0 1 6 2Z",
        "calendar": "M4.75 0a.75.75 0 0 1 .75.75V2h5V.75a.75.75 0 0 1 1.5 0V2h1.25c.966 0 1.75.784 1.75 1.75v10.5A1.75 1.75 0 0 1 13.25 16H2.75A1.75 1.75 0 0 1 1 14.25V3.75C1 2.784 1.784 2 2.75 2H4V.75A.75.75 0 0 1 4.75 0ZM2.5 7.5v6.75c0 .138.112.25.25.25h10.5a.25.25 0 0 0 .25-.25V7.5Zm10.75-4H2.75a.25.25 0 0 0-.25.25V6h11V3.75a.25.25 0 0 0-.25-.25Z",
        "git-commit": "M11.93 8.5a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 0 1 0-1.5h3.32a4.002 4.002 0 0 1 7.86 0h3.32a.75.75 0 0 1 0 1.5Zm-1.43-.75a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z",
        "flame": "M9.533.753V.752c.217 2.385 1.463 3.626 2.653 4.81C13.37 6.74 14.498 7.863 14.498 10c0 3.5-3 6-6.5 6S1.5 13.512 1.5 10c0-1.298.536-2.56 1.425-3.286.376-.308.862 0 1.035.454C4.46 8.487 5.581 8.419 6 8c.282-.282.341-.811-.003-1.5C4.34 3.187 7.035.75 8.77.146c.39-.137.726.194.763.607ZM7.998 14.5c2.832 0 5-1.98 5-4.5 0-1.463-.68-2.19-1.879-3.383l-.036-.037c-1.013-1.008-2.3-2.29-2.834-4.434-.322.256-.63.579-.864.953-.432.696-.621 1.58-.046 2.73.473.947.67 2.284-.278 3.232-.61.61-1.545.84-2.403.633a2.79 2.79 0 0 1-1.436-.874A3.198 3.198 0 0 0 3 10c0 2.53 2.164 4.5 4.998 4.5Z",
        "repo": "M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8ZM5 12.25a.25.25 0 0 1 .25-.25h3.5a.25.25 0 0 1 .25.25v3.25a.25.25 0 0 1-.4.2l-1.45-1.087a.249.249 0 0 0-.3 0L5.4 15.7a.25.25 0 0 1-.4-.2Z",
        "package": "m8.878.392 5.25 3.045c.54.314.872.89.872 1.514v6.098a1.75 1.75 0 0 1-.872 1.514l-5.25 3.045a1.75 1.75 0 0 1-1.756 0l-5.25-3.045A1.75 1.75 0 0 1 1 11.049V4.951c0-.624.332-1.201.872-1.514L7.122.392a1.75 1.75 0 0 1 1.756 0ZM7.875 1.69l-4.63 2.685L8 7.133l4.755-2.758-4.63-2.685a.248.248 0 0 0-.25 0ZM2.5 5.677v5.372c0 .09.047.171.125.216l4.625 2.683V8.432Zm6.25 8.271 4.625-2.683a.25.25 0 0 0 .125-.216V5.677L8.75 8.432Z",
        "mail": "M1.75 2h12.5c.966 0 1.75.784 1.75 1.75v8.5A1.75 1.75 0 0 1 14.25 14H1.75A1.75 1.75 0 0 1 0 12.25v-8.5C0 2.784.784 2 1.75 2ZM1.5 12.251c0 .138.112.25.25.25h12.5a.25.25 0 0 0 .25-.25V5.809L8.38 9.397a.75.75 0 0 1-.76 0L1.5 5.809v6.442Zm13-8.181v-.32a.25.25 0 0 0-.25-.25H1.75a.25.25 0 0 0-.25.25v.32L8 7.88Z",
        "linkedin": "M0 1.146C0 .513.526 0 1.175 0h13.65C15.474 0 16 .513 16 1.146v13.708c0 .633-.526 1.146-1.175 1.146H1.175C.526 16 0 15.487 0 14.854zm4.943 12.248V6.169H2.542v7.225zm-1.2-8.212c.837 0 1.358-.554 1.358-1.248-.015-.709-.52-1.248-1.342-1.248S2.4 3.226 2.4 3.934c0 .694.521 1.248 1.327 1.248zm4.908 8.212V9.359c0-.216.016-.432.08-.586.173-.431.568-.878 1.232-.878.869 0 1.216.662 1.216 1.634v3.865h2.401V9.25c0-2.22-1.184-3.252-2.764-3.252-1.274 0-1.845.7-2.165 1.193v.025h-.016l.016-.025V6.169h-2.4c.03.678 0 7.225 0 7.225z",
        "code": "m11.28 3.22 4.25 4.25a.75.75 0 0 1 0 1.06l-4.25 4.25a.749.749 0 0 1-1.275-.326.749.749 0 0 1 .215-.734L13.94 8l-3.72-3.72a.749.749 0 0 1 .326-1.275.749.749 0 0 1 .734.215Zm-6.56 0a.751.751 0 0 1 1.042.018.751.751 0 0 1 .018 1.042L2.06 8l3.72 3.72a.749.749 0 0 1-.326 1.275.749.749 0 0 1-.734-.215L.47 8.53a.75.75 0 0 1 0-1.06Z",
    }
)
