"""Who sells what: companies down the side, products (segments, sub-themes) across the top, a filled dot where the company sells it (with
its share printed when given), a faint ring where it does not.

Column heads print whole: on up to three lines under the wide class; when a head does not fit its column (the narrow class, or many
columns) the columns are numbered and a key under the matrix names each number, so nothing is shortened past the short-label
dictionary and nothing is left out. A company that sells none of the columns, and a column nobody sells, are dropped and named. Rows
that do not fit the height are reported (L1), not cut: the block asks for more height or the paginator moves it."""
from __future__ import annotations

from ..layout import measure as ms
from ..layout import tokens as tk
from ..layout.scene import Scene, Text
from .base import drop, frame, names_note, narrow, note, show

ROW_MIN = 0.26
NAME_GAP = 0.04             # between a row's name and the next row's


NAME_MIN = 1.4             # design round 3: the companies' names column never narrower than this when the heads take their widths


def _two_line_width(text: str, size: float) -> float:
    """The narrowest width at which a head takes at most two lines, its words whole."""
    lo = max((ms.width(wd, size, True) for wd in str(text).split()), default=0.0) + 0.005
    hi = ms.width(text, size, True) + 0.005
    if len(ms.wrap(text, size, lo, True)) <= 2:
        return lo
    for _ in range(18):
        mid = (lo + hi) / 2
        if len(ms.wrap(text, size, mid, True)) <= 2:
            hi = mid
        else:
            lo = mid
    return hi


def _mark(v) -> tuple[bool, float | None, str | None]:
    """(sells, share, display) of one cell: True/False, a number (its share, > 0 sells), or {"value", "display"}."""
    if isinstance(v, dict):
        val = v.get("value")
        if isinstance(val, bool):
            return val, None, v.get("display")
        return (val is not None and val > 0), val, v.get("display")
    if isinstance(v, bool) or v is None:
        return bool(v), None, None
    return v > 0, float(v), None


def who_sells_what(rows: list[dict], cols: list[str], *, w: float, h: float, unit: str = "%", dp: int = 0, title: str = "",
                   short: dict[str, str] | None = None,
                   how: str = "A filled dot: the company sells it (the figure, where given, is its share of the company's sales); a ring: it does not.",
                   vid: str = "who_sells_what") -> Scene:
    """rows: [{"name", "cells": {col: True | False | share | {"value", "display"}}}]; cols: the products in order."""
    sc, box = frame("who_sells_what", w, h, title, how, vid)
    size = tk.SMALL
    lab_h = ms.lh(size)
    sells = {c: False for c in cols}
    keep_rows = []
    for r in rows:
        marks = {c: _mark((r.get("cells") or {}).get(c)) for c in cols}
        if not any(m[0] for m in marks.values()):
            drop(sc, r["name"], "sells none of the products shown")
            continue
        for c, m in marks.items():
            sells[c] = sells[c] or m[0]
        keep_rows.append((r, marks))
    keep_cols = []
    for c in cols:
        if sells[c]:
            keep_cols.append(c)
        else:
            drop(sc, c, "no company shown sells it")
    box = note(sc, box, names_note("Not shown", [d.member for d in sc.dropped]))
    if not keep_rows or not keep_cols:
        return sc
    nar = narrow(w)
    names = [r["name"] for r, _m in keep_rows]
    nw = min(max(ms.width(n, size) for n in names) + tk.S2, box.w * (0.42 if nar else 0.3))
    cw = (box.w - nw) / len(keep_cols)
    heads = [short.get(c, c) if short else c for c in keep_cols]
    head_lines = [ms.wrap(hd, size, cw - tk.S1, True) for hd in heads]
    # rel164 (live Telecom's "Towers and passive infrastructure" over a column of the wide page: three lines, an L3 P0): a head is a name,
    # and a name takes at most two lines (L3), at either width; a head that needs more puts the columns' names in a numbered key
    whole = all(len(hl) <= 2 and not ms.breaks_words(hd, size, cw - tk.S1, True) for hd, hl in zip(heads, head_lines))
    cws = [cw] * len(keep_cols)
    if not whole:
        # design round 3 (the coordinator: columns carry their segments' names, never numbers): each column as wide as its name needs on
        # two lines, the names of the companies in the room left (never under NAME_MIN), the spare shared out
        need = [_two_line_width(hd, size) + tk.S1 for hd in heads]
        nw2 = min(max(ms.width(n, size) for n in names) + tk.S2, box.w - sum(need))
        if nw2 >= min(NAME_MIN, max(ms.width(n, size) for n in names) + tk.S2):
            spare = (box.w - nw2 - sum(need)) / len(need)
            nw, cws = nw2, [c + spare for c in need]
            head_lines = [ms.wrap(hd, size, c - tk.S1, True) for hd, c in zip(heads, cws)]
            whole = all(len(hl) <= 2 and not ms.breaks_words(hd, size, c - tk.S1, True) for hd, hl, c in zip(heads, head_lines, cws))
            if not whole:
                nw, cws, head_lines = min(max(ms.width(n, size) for n in names) + tk.S2, box.w * (0.42 if nar else 0.3)), [cw] * len(keep_cols), \
                    [ms.wrap(hd, size, cw - tk.S1, True) for hd in heads]
    xs = [box.x + nw + sum(cws[:i]) for i in range(len(cws))]
    mode = "heads" if whole else "key"
    if mode == "key":
        key = " · ".join(f"{i + 1} {c}" for i, c in enumerate(keep_cols))
        box = note(sc, box, key)
        head_lines = [[str(i + 1)] for i in range(len(keep_cols))]
    sc.meta["heads"] = mode
    hh = max(len(hl) for hl in head_lines) * lab_h
    for i, hl in enumerate(head_lines):
        x, cw = xs[i], cws[i]
        sc.add(Text(x + tk.S1 / 2, box.y + hh - len(hl) * lab_h, cw - tk.S1, len(hl) * lab_h, hl, size, tk.C["ink2"], bold=True,
                    align="center", role="name" if mode == "heads" else "label"))
    y0 = box.y + hh + tk.S1
    sc.line(box.x, y0, box.right, y0, tk.C["line2"], 0.75, role="rule")
    # f4 (lanes20: us-reits' matrix once every member's figures are read: "Blackstone Real Estate Income Trust", a name on two lines in a
    # row of one line's height, ran into the names above and below it, L5): each row is at least as tall as its name (at most two lines)
    # with a gap, and the room left is shared out; rows that do not fit the height are reported (L1), so the block asks for more height
    name_h = [min(max(len(ms.wrap(r["name"], size, nw - tk.S1)), 1), 2) * lab_h for r, _m in keep_rows]
    need = [max(ROW_MIN, nh + NAME_GAP) for nh in name_h]
    room = box.bottom - y0
    if room < sum(need) - 1e-9:
        sc.overflow.append(f"{vid}: {len(keep_rows)} rows need {sum(need):.2f} in, the matrix has {room:.2f}")
    spare = max(0.0, room - sum(need)) / len(keep_rows)
    heights = [n + spare for n in need]
    r_dot = min(0.08, min(heights) * 0.3, min(cws) * 0.18)
    y = y0
    for k, (r, marks) in enumerate(keep_rows):
        rh = heights[k]
        if k % 2:
            sc.rect(box.x, y, box.w, rh, tk.C["paper2"], role="band")
        nh = name_h[k]
        sc.text(box.x, y + (rh - nh) / 2, nw - tk.S1, r["name"], size, h=nh, max_lines=2, color=tk.C["ink"], role="name")
        for i, c in enumerate(keep_cols):
            on, share, disp = marks[c]
            cw = cws[i]
            cx = xs[i] + cw / 2
            cy = y + rh / 2
            if not on:
                sc.circle(cx, cy, r_dot * 0.7, tk.C["card"], stroke=tk.C["line2"], role="off", tip=f"{r['name']}: not {c}")
                continue
            text = show(share, disp, unit, dp) if (share is not None or disp) else ""
            tip = f"{r['name']}: {c}" + (f", {text}" if text else "")
            if text and ms.width(text, size) + 2 * r_dot + tk.S1 <= cw - tk.S1:
                tw = ms.width(text, size)
                gx = cx - (2 * r_dot + tk.S1 + tw) / 2
                sc.circle(gx + r_dot, cy, r_dot, tk.category(0), role="cat:0", tip=tip)
                sc.text(gx + 2 * r_dot + tk.S1, cy - lab_h / 2, tw + 0.002, text, size, h=lab_h, color=tk.C["ink"], role="value",
                        group=f"{vid}:values")
            elif text and ms.width(text, size) <= cw - tk.S1 and rh >= lab_h + 2 * r_dot:
                sc.circle(cx, y + r_dot + 0.02, r_dot, tk.category(0), role="cat:0", tip=tip)
                sc.text(cx - cw / 2 + tk.S1 / 2, y + 2 * r_dot + 0.03, cw - tk.S1, text, size, h=lab_h, align="center", color=tk.C["ink"],
                        role="value", group=f"{vid}:values")
            else:
                sc.circle(cx, cy, r_dot, tk.category(0), role="cat:0", tip=tip)
                if text:
                    sc.overflow.append(f"{vid}: {r['name']}'s {c} figure '{text}' has no room in its cell")
        y += rh
    return sc
