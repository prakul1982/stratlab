"""Page templates (plan section 4): full, 8/4, 6/6, tiles plus visual, visual over table, and appendix. A template names the slots of a
page's content area on the 12-column grid; the paginator fills slots with blocks, and a slot's height follows what is placed in it."""
from __future__ import annotations

from . import tokens as tk
from .grid import CONTENT, Box, columns

# span names a block can ask for, as (first column, columns) pairs per template position
SPAN_COLS = {"full": 12, "wide": 8, "narrow": 4, "half": 6}

TEMPLATES = {
    # name: rows of slots; a row is a list of (slot name, first column, columns)
    "full": [[("main", 0, 12)]],
    "split_8_4": [[("main", 0, 8), ("side", 8, 4)]],
    "split_6_6": [[("left", 0, 6), ("right", 6, 6)]],
    "tiles_visual": [[("tiles", 0, 12)], [("main", 0, 12)]],
    "visual_table": [[("main", 0, 12)], [("table", 0, 12)]],
    "appendix": [[("main", 0, 12)]],
}

TILE_BAND = 1.35            # the KPI tile row's height in tiles_visual


def row_template(spans: list[str]) -> str:
    """The template a row of blocks with these spans takes."""
    if len(spans) == 1:
        return "full"
    if sorted(spans) == ["narrow", "wide"]:
        return "split_8_4"
    if spans == ["half", "half"]:
        return "split_6_6"
    raise ValueError(f"no template for a row of {spans}")


def page_template(row_spans: list[list[str]], kinds: list[list[str]] | None = None, appendix: bool = False) -> str:
    """A page's template name from its rows (for the layout report and the gates)."""
    if appendix:
        return "appendix"
    kinds = kinds or [[""] * len(r) for r in row_spans]
    flat = [k for r in kinds for k in r]
    if len(row_spans) >= 2 and flat and flat[0] == "tiles":
        return "tiles_visual"
    if len(row_spans) >= 2 and "table" in flat[1:] and flat[0] == "visual":
        return "visual_table"
    if len(row_spans) == 1:
        return row_template(row_spans[0])
    return "full"


def slots(name: str, heights: list[float] | None = None, area: Box = CONTENT, gap: float = tk.S4) -> dict[str, Box]:
    """The slot boxes of template `name`, its rows stacked with `gap` between them; `heights` gives each row's height (default: the
    tile band for a tiles row, the rest shared)."""
    rows = TEMPLATES[name]
    if heights is None:
        fixed = [TILE_BAND if r[0][0] == "tiles" else None for r in rows]
        free = area.h - sum(h for h in fixed if h) - gap * (len(rows) - 1)
        n_free = sum(1 for h in fixed if h is None) or 1
        heights = [h if h else free / n_free for h in fixed]
    out, y = {}, area.y
    for row, h in zip(rows, heights):
        for slot, first, n in row:
            c = columns(first, n, area)
            out[slot] = Box(c.x, y, c.w, h)
        y += h + gap
    return out
