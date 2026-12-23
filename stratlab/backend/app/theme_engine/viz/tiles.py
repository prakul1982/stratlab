"""KPI tiles: a row of tiles, each a label, its value, a sub line, and a sparkline of its series with the peer median as a dashed line.
A sparkline keeps a minimum span (a flat series is not stretched into a slope)."""
from __future__ import annotations

from ..layout import measure as ms
from ..layout import tokens as tk
from .base import drop, frame, names_note, note, two_line_width

MIN_SPAN = 0.1            # a sparkline's value span is at least 10% of its largest absolute value
TILE_MIN = 1.45           # the narrowest a tile may be: tiles wrap onto another row before they get narrower
SPARK_MIN = 0.35           # round 2: the least height a tile's line keeps under a larger figure
SPARK_LEAST = 0.24         # depth210: ... under a figure of the title size, where a sub line takes two lines
VALUE_SIZES = (48, 40, 36, 30)
VALUE_SIZE = 24           # ui197: a tile's figure, in the serif, where the tile has room (else the title size, else the heading's)


SPARK_POINTS = 3     # gap211: a line between two figures (Siemens' order book, two quarters read) looks like a trend and is not one


def rows_of(n: int, per: int) -> list[int]:
    """depth210 (the live SIEMENS page: three tiles, one under them and half the page empty): how many tiles each row holds, at most `per`: as few
    rows as they take, as even as they can be, the fuller rows first (4 at three a row: 2 and 2; 5: 3 and 2; 7 at four: 4 and 3). Each row's
    tiles fill the width."""
    k = -(-n // max(1, per))
    return [n // k + (1 if i < n % k else 0) for i in range(k)]


def kpi_tiles(tiles: list[dict], *, w: float, h: float, title: str = "",
              how: str = "Each tile: the theme's figure, its last years as a line, the dashed line the peer median.", vid: str = "kpi_tiles"):
    """tiles: [{"label", "value" (display string), "sub", "series": [numbers], "peer_median": number}]; a tile with no value is dropped."""
    sc, box = frame("kpi_tiles", w, h, title, how, vid)
    shown = []
    for t in tiles:
        if not str(t.get("value") or "").strip():
            drop(sc, t.get("label", "?"), "no value")
        else:
            shown.append(t)
    box = note(sc, box, names_note("No value", [d.member for d in sc.dropped]))
    if not shown:
        return sc
    n = len(shown)
    gap = tk.S3
    pad0 = tk.S2
    # a tile is as wide as its value on one line (at 15 pt) and its label and sub line on two each need: tiles wrap onto more rows
    # (the narrow class) rather than shrink their words
    need = max([TILE_MIN] + [max(ms.width(t["value"], tk.HEADING, head=True), two_line_width(t["label"], tk.SMALL),
                                 two_line_width(t["sub"], tk.SMALL) if t.get("sub") else 0.0) + 2 * pad0 + 0.01 for t in shown])
    per = n
    while per > 1 and (box.w - gap * (per - 1)) / per < need:
        per -= 1
    grid = rows_of(n, per)
    rows = len(grid)
    th = (box.h - gap * (rows - 1)) / rows
    sc.meta["tiles_per_row"] = grid[0]
    pad = tk.S2
    places = [(r, c, (box.w - gap * (k - 1)) / k) for r, k in enumerate(grid) for c in range(k)]
    lines = [len([v for v in (t.get("series") or []) if v is not None]) >= SPARK_POINTS for t in shown]
    # depth210: the names of one row take the same height, so its figures stand on one line
    names = [max(min(ms.text_height([t["label"]], tk.SMALL, w_ - 2 * pad), 2 * ms.lh(tk.SMALL)) for t, (r_, _c, w_) in zip(shown, places) if r_ == r) for r in range(rows)]

    def room_of(t, line: bool, r: int, tw: float) -> float:
        sub_h = (ms.text_height([t["sub"]], tk.SMALL, tw - 2 * pad) + tk.S1) if t.get("sub") else 0.0
        return th - 2 * pad - names[r] - 2 * tk.S1 - sub_h - (SPARK_MIN if line else 0.0)

    def largest(t, line: bool, r: int, tw: float) -> float:
        # round 2: the figure as large as the tile's height and width allow
        room = room_of(t, line, r, tw)
        for z in (*VALUE_SIZES, VALUE_SIZE, tk.TITLE):
            if ms.width(t["value"], z, head=True) <= tw - 2 * pad and ms.lh(z) <= room + (SPARK_MIN - SPARK_LEAST if line and z == tk.TITLE else 0.0):
                return z
        return tk.HEADING
    figures = [any(ch.isdigit() for ch in str(t["value"])) for t in shown]
    # depth210 (78.4 printed twice the size of 20.6 beside it): every figure of the block at one size, the largest that all of them fit
    one = min((largest(t, ln, r, w_) for t, ln, f, (r, _c, w_) in zip(shown, lines, figures, places) if f), default=tk.HEADING)
    for i, t in enumerate(shown):
        r, c, tw = places[i]
        x = box.x + c * (tw + gap)
        top = box.y + r * (th + gap)
        bottom = top + th
        # ui197: the v1 decks' card again: a rounded tile on the card colour with a soft border, the figure large in the serif
        sc.rect(x, top, tw, th, tk.C["card"], stroke=tk.C["line"], stroke_w=0.75, radius=0.06, role="tile")
        if isinstance(t.get("ci"), int):      # feat207cmp (additive): a company's tile carries its colour, a short rule on its top edge, clear of the label
            sc.rect(x + pad, top, min(0.6, tw - 2 * pad), min(0.045, pad / 2), tk.category(t["ci"]), role=tk.role(t["ci"]))
        y = top + pad
        sc.text(x + pad, y, tw - 2 * pad, t["label"], tk.SMALL, max_lines=2, color=tk.C["muted"], role="label")
        y += names[r] + tk.S1
        figure, vsize = figures[i], one
        if not figure:          # ui197: a value that is no figure ("Not disclosed") in the muted ink, never set as a big figure
            vsize = tk.HEADING if ms.width(t["value"], tk.HEADING) <= tw - 2 * pad else tk.BODY
        if not any(ln for ln, (r_, _c, _w) in zip(lines, places) if r_ == r):
            # round 2: in a row with no lines, the figures and sub lines stand in the middle of the room under their labels
            spare = min(room_of(u, False, r, w_) for u, (r_, _c, w_) in zip(shown, places) if r_ == r) - ms.lh(max(one, vsize))
            if spare > 0.1:
                y += spare / 2
        sc.text(x + pad, y, tw - 2 * pad, t["value"], vsize, max_lines=1, head=figure, color=tk.C["ink"] if figure else tk.C["muted"],
                role="number")
        y += ms.lh(vsize) + tk.S1
        if t.get("sub"):
            sub = sc.text(x + pad, y, tw - 2 * pad, t["sub"], tk.SMALL, max_lines=2, color=tk.C["ink2"], role="label")
            y += sub.need_h() + tk.S1
        if y > bottom - pad + 0.01:
            sc.overflow.append(f"{vid}: tile '{t['label']}' needs {y + pad - top:.2f} in, has {th:.2f}")
        series = [v for v in (t.get("series") or []) if v is not None]
        sh = bottom - pad - y
        if len(series) >= SPARK_POINTS and sh >= 0.2:
            pm = t.get("peer_median")
            vals = series + ([pm] if pm is not None else [])
            lo, hi = min(vals), max(vals)
            need = MIN_SPAN * max(abs(lo), abs(hi), 1e-9)
            if hi - lo < need:
                mid = (hi + lo) / 2
                lo, hi = mid - need / 2, mid + need / 2
            X = lambda k, x=x, series=series: x + pad + k / (len(series) - 1) * (tw - 2 * pad)
            Y = lambda v, y=y, sh=sh, lo=lo, hi=hi: y + sh - (v - lo) / (hi - lo) * sh
            if pm is not None:
                sc.line(x + pad, Y(pm), x + tw - pad, Y(pm), tk.C["muted"], 0.75, dash=[0.04, 0.03], role="peer")
            for k in range(len(series) - 1):
                sc.line(X(k), Y(series[k]), X(k + 1), Y(series[k + 1]), tk.category(0), 1.5, role="spark")
            sc.circle(X(len(series) - 1), Y(series[-1]), 0.035, tk.category(0), role="cat:0")
    return sc
