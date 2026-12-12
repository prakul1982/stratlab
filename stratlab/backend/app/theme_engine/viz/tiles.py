"""KPI tiles: a row of tiles, each a label, its value, a sub line, and a sparkline of its series with the peer median as a dashed line.
A sparkline keeps a minimum span (a flat series is not stretched into a slope)."""
from __future__ import annotations

from ..layout import measure as ms
from ..layout import tokens as tk
from .base import drop, frame

MIN_SPAN = 0.1            # a sparkline's value span is at least 10% of its largest absolute value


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
    if not shown:
        return sc
    n = len(shown)
    gap = tk.S3
    tw = (box.w - gap * (n - 1)) / n
    pad = tk.S2
    for i, t in enumerate(shown):
        x = box.x + i * (tw + gap)
        sc.rect(x, box.y, tw, box.h, tk.C["card"], stroke=tk.C["line"], radius=0.06, role="tile")
        y = box.y + pad
        lab = sc.text(x + pad, y, tw - 2 * pad, t["label"], tk.SMALL, max_lines=2, color=tk.C["muted"], role="label")
        y += lab.need_h() + tk.S1
        vsize = tk.TITLE if ms.width(t["value"], tk.TITLE, True) <= tw - 2 * pad else tk.HEADING
        sc.text(x + pad, y, tw - 2 * pad, t["value"], vsize, max_lines=1, bold=True, color=tk.C["ink"], role="number")
        y += ms.lh(vsize) + tk.S1
        if t.get("sub"):
            sub = sc.text(x + pad, y, tw - 2 * pad, t["sub"], tk.SMALL, max_lines=2, color=tk.C["ink2"], role="label")
            y += sub.need_h() + tk.S1
        series = [v for v in (t.get("series") or []) if v is not None]
        sh = box.bottom - pad - y
        if len(series) >= 2 and sh >= 0.2:
            pm = t.get("peer_median")
            vals = series + ([pm] if pm is not None else [])
            lo, hi = min(vals), max(vals)
            need = MIN_SPAN * max(abs(lo), abs(hi), 1e-9)
            if hi - lo < need:
                mid = (hi + lo) / 2
                lo, hi = mid - need / 2, mid + need / 2
            X = lambda k: x + pad + k / (len(series) - 1) * (tw - 2 * pad)          # noqa: E731
            Y = lambda v: y + sh - (v - lo) / (hi - lo) * sh                       # noqa: E731
            if pm is not None:
                sc.line(x + pad, Y(pm), x + tw - pad, Y(pm), tk.C["muted"], 0.75, dash=[0.04, 0.03], role="peer")
            for k in range(len(series) - 1):
                sc.line(X(k), Y(series[k]), X(k + 1), Y(series[k + 1]), tk.category(0), 1.5, role="spark")
            sc.circle(X(len(series) - 1), Y(series[-1]), 0.035, tk.category(0), role="cat:0")
    return sc
