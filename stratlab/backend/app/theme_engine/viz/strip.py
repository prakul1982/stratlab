"""Flag strip (company plan section 4, page 19, cdeck3b; viz/points.py's style): one row a check, each on its own scale (the checks are of
different measures), with the family's p10-p90 as a shaded bar, its median as a dark tick and the company's figure as a dot. A check whose
figure lies beyond the family's tenth on the side the check looks at is a filled accent dot, its figure bold; the others are the plain
colour. The company's figure is printed at the row's right end, the band's ends under it. Nothing is computed for print: every printed
figure is the display string it came with."""
from __future__ import annotations

from ..layout import measure as ms
from ..layout import tokens as tk
from .base import drop, frame, show

DOT = 0.06
ROW_MIN = 0.42


def _v(c) -> float | None:
    v = c.get("value") if isinstance(c, dict) else c
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _d(c) -> str | None:
    return (c.get("display") or c.get("text")) if isinstance(c, dict) else None


def flag_strip(rows: list[dict], *, w: float, h: float, title: str = "", how: str = "", vid: str = "flag_strip"):
    """rows: [{"name", "value": {"value", "display"}, "lo", "hi", "median" (each {"value", "display"}), "out": bool}] in order."""
    how = how or "A row a check on its own scale: the bar is the family's middle eight in ten, the tick its median, the dot the company."
    sc, box = frame("flag_strip", w, h, title, how, vid)
    size = tk.SMALL
    lab_h = ms.lh(size)
    shown = []
    for r in rows or []:
        v, lo, hi, md = _v(r.get("value")), _v(r.get("lo")), _v(r.get("hi")), _v(r.get("median"))
        if v is None or lo is None or hi is None or md is None:
            drop(sc, str(r.get("name") or "a check"), "no family figures to compare")
            continue
        shown.append({**r, "v": v, "lo_v": lo, "hi_v": hi, "md_v": md})
    if not shown:
        return sc
    val_txt = [show(r["v"], _d(r.get("value"))) for r in shown]
    rw = max(ms.width(t, size, True) for t in val_txt) + tk.S2 + 0.05
    nw = min(max(ms.width(str(r.get("name") or ""), size) for r in shown) + tk.S2, box.w * 0.34)
    px0, px1 = box.x + nw, box.right - rw
    if px1 - px0 < 1.0:
        sc.overflow.append(f"{vid}: no room for the strips ({px1 - px0:.2f} in)")
    slot = box.h / len(shown)
    if slot < ROW_MIN:
        sc.overflow.append(f"{vid}: {len(shown)} rows in {box.h:.2f} in")
    for i, r in enumerate(shown):
        y0 = box.y + i * slot
        lo_d, hi_d = min(r["lo_v"], r["v"]), max(r["hi_v"], r["v"])
        pad = (hi_d - lo_d) * 0.12 or abs(hi_d) * 0.1 or 1.0
        a, b = lo_d - pad, hi_d + pad

        def X(x, a=a, b=b):
            return px0 + (x - a) / (b - a) * (px1 - px0)
        cy = y0 + min(slot * 0.42, lab_h * 1.4)
        nh = len(ms.wrap(str(r.get("name") or ""), size, nw - tk.S1)) * lab_h
        sc.text(box.x, cy - min(nh, slot * 0.8) / 2, nw - tk.S1, str(r.get("name") or ""), size, h=min(nh, slot * 0.8), max_lines=2,
                color=tk.C["ink"], role="name")
        sc.line(px0, cy, px1, cy, tk.C["line"], 0.5, role="row")
        x_lo, x_hi = X(r["lo_v"]), X(r["hi_v"])
        sc.rect(x_lo, cy - 0.07, max(0.01, x_hi - x_lo), 0.14, tk.C["chip"], role="band")
        xm = X(r["md_v"])
        sc.line(xm, cy - 0.11, xm, cy + 0.11, tk.C["ink"], 2.0, role="median")
        out = bool(r.get("out"))
        ci = r.get("ci")              # feat207cmp (additive): a company's own colour (outside its band said by its bold figure)
        col = tk.category(ci) if isinstance(ci, int) else tk.C["accent"] if out else tk.category(0)
        sc.circle(X(r["v"]), cy, DOT, col, stroke=tk.C["card"], role=tk.role(ci) if isinstance(ci, int) else "cat:0" if not out else "accent",
                  tip=f"{r.get('name')}: {val_txt[i]}")
        sc.text(px1 + tk.S2, cy - lab_h / 2, rw - tk.S2, val_txt[i], size, h=lab_h, max_lines=1, bold=out, color=tk.C["ink"], role="value",
                group=f"{vid}:values")
        ends = f"{show(r['lo_v'], _d(r.get('lo')))} to {show(r['hi_v'], _d(r.get('hi')))}; median {show(r['md_v'], _d(r.get('median')))}"
        ty = cy + 0.11
        if ty + lab_h <= y0 + slot + 0.01:
            sc.text(px0, ty, px1 - px0, ends, size, h=lab_h, max_lines=1, align="center", color=tk.C["muted"], role="note",
                    group=f"{vid}:ends:{i}")
    sc.meta.update({"rows": len(shown), "out": sum(1 for r in shown if r.get("out"))})
    return sc
