"""The design tokens (plan section 4): one file, tokens.json beside this one, read here for the backend and copied to the frontend
(frontend/src/lib/designTokens.json, written by `frontend_copy()`; CI checks the two agree).

Everything is in inches unless named `_pt`. Type sizes are points. The categorical palette is checked by colour-blindness simulation
(`palette_report`): every pair of its colours stays apart by at least `palette_rules.min_delta_e_ok` (OKLab distance x 100) under normal
vision and simulated protanopia, deuteranopia and tritanopia (Machado, Oliveira and Fernandes 2009, severity 1), and each colour keeps
at least `min_contrast_on_paper` against the paper. Labels never rely on a fill colour alone (they are drawn in ink beside the mark)."""
from __future__ import annotations

import itertools
import json
import math
from functools import lru_cache
from pathlib import Path

TOKENS_FILE = Path(__file__).with_name("tokens.json")


@lru_cache(maxsize=1)
def tokens() -> dict:
    return json.loads(TOKENS_FILE.read_text(encoding="utf-8"))


T = tokens()
PAGE_W, PAGE_H = T["page"]["w"], T["page"]["h"]
MARGIN = T["page"]["margin"]
TITLE_BAND = T["page"]["title_band"]
FOOTER = T["page"]["footer"]
GAP_BELOW_TITLE = T["page"]["gap_below_title"]
COLUMNS, GUTTER = T["grid"]["columns"], T["grid"]["gutter"]
BASELINE = T["grid"]["baseline_pt"] / 72.0
TYPE = T["type"]
DISPLAY, TITLE, HEADING, BODY, SMALL = (TYPE[k] for k in ("display", "title", "heading", "body", "small"))
KICKER, TITLE_MIN = TYPE["kicker"], TYPE["title_min"]        # the section's name over a page's action title; the least an action title is set
FLOOR = TYPE["floor"]
LINE_HEIGHT = TYPE["line_height"]
SPACE = [p / 72.0 for p in T["space_pt"]]           # 4 / 8 / 12 / 16 / 24 / 32 pt, in inches
S1, S2, S3, S4, S5, S6 = SPACE
C = T["color"]
CATEGORICAL = list(T["categorical"])
MIN_FILL = T["fill"]["min_page_fill"]
TARGET_FILL = T["fill"]["target_page_fill"]          # design round 1: what the paginator fills a page to (the gate's D1 floor is 60%)
MIN_PART_ROWS = T["fill"]["min_table_part_rows"]
APPENDIX_COMBINE_ROWS = T["fill"]["appendix_combine_max_rows"]
WIDTH_CLASSES = dict(T["width_classes"])

# the content area of a page: below the title band, above the footer, inside the margins
CONTENT_X = MARGIN
CONTENT_Y = MARGIN + TITLE_BAND + GAP_BELOW_TITLE
CONTENT_W = PAGE_W - 2 * MARGIN
CONTENT_H = PAGE_H - CONTENT_Y - FOOTER - MARGIN / 2


def category(i: int) -> str:
    """The i-th categorical colour; past the palette, the neutral `rest` colour (never a reused hue, which would read as the same part)."""
    return CATEGORICAL[i] if 0 <= i < len(CATEGORICAL) else C["rest"]


def role(i: int) -> str:
    """The scene role of category(i)'s fill: "cat:<i>" for a palette colour (checked by L9), "rest" past the palette."""
    return f"cat:{i}" if 0 <= i < len(CATEGORICAL) else "rest"


def snap(y: float) -> float:
    """y rounded up to the 6 pt baseline."""
    return math.ceil(round(y / BASELINE, 6)) * BASELINE


# ---------- colour-blindness simulation ----------

_CVD = {
    "protan": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
    "deutan": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
    "tritan": ((1.255528, -0.076749, -0.178779), (-0.078411, 0.930809, 0.147602), (0.004733, 0.691367, 0.303900)),
}


def _lin(c: float) -> float:
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    return tuple(_lin(int(h[i:i + 2], 16)) for i in (0, 2, 4))  # type: ignore[return-value]


def simulate(h: str, kind: str) -> tuple[float, float, float]:
    """Linear RGB of colour `h` as seen with `kind` (normal | protan | deutan | tritan)."""
    r = _rgb(h)
    if kind == "normal":
        return r
    m = _CVD[kind]
    return tuple(max(0.0, min(1.0, sum(m[i][j] * r[j] for j in range(3)))) for i in range(3))  # type: ignore[return-value]


def _oklab(r) -> tuple[float, float, float]:
    l_ = (0.4122214708 * r[0] + 0.5363325363 * r[1] + 0.0514459929 * r[2]) ** (1 / 3)
    m_ = (0.2119034982 * r[0] + 0.6806995451 * r[1] + 0.1073969566 * r[2]) ** (1 / 3)
    s_ = (0.0883024619 * r[0] + 0.2817188376 * r[1] + 0.6299787005 * r[2]) ** (1 / 3)
    return (0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
            1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
            0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_)


def delta_e(a: str, b: str, kind: str = "normal") -> float:
    """How far apart two colours look under `kind` vision: OKLab distance x 100 (about 2 is a just-noticeable difference)."""
    return 100.0 * math.dist(_oklab(simulate(a, kind)), _oklab(simulate(b, kind)))


def contrast(a: str, b: str) -> float:
    """WCAG contrast ratio of two colours."""
    def lum(h):
        r = _rgb(h)
        return 0.2126 * r[0] + 0.7152 * r[1] + 0.0722 * r[2]
    x, y = sorted((lum(a), lum(b)))
    return (y + 0.05) / (x + 0.05)


def palette_report(colors: list[str] | None = None) -> dict:
    """For each simulation, the closest pair of `colors` (default: the categorical palette) and its distance; `ok` when every pair stays
    at least min_delta_e_ok apart and every colour has min_contrast_on_paper against the paper."""
    colors = [c.lstrip("#").upper() for c in (colors if colors is not None else CATEGORICAL)]
    rules = T["palette_rules"]
    out: dict = {"pairs": {}, "low_contrast": [], "ok": True}
    for kind in rules["simulations"]:
        worst = min(((delta_e(a, b, kind), a, b) for a, b in itertools.combinations(colors, 2)), default=(math.inf, "", ""))
        out["pairs"][kind] = {"delta_e": round(worst[0], 2), "a": worst[1], "b": worst[2]}
        if worst[0] < rules["min_delta_e_ok"]:
            out["ok"] = False
    for c in colors:
        if contrast(c, C["paper"]) < rules["min_contrast_on_paper"]:
            out["low_contrast"].append(c)
            out["ok"] = False
    return out


def frontend_copy(path: str | Path) -> None:
    """Write the tokens for the frontend (builder C's frontend/src/lib/designTokens.json); the same JSON, so CI can compare them."""
    Path(path).write_text(json.dumps(tokens(), indent=2, sort_keys=False) + "\n", encoding="utf-8")
