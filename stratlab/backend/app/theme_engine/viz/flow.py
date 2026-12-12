"""Flow visuals: the value-chain flow (stages as chevrons, left to right) and the money-flow map (any actor to any actor; ported from v1
deck.py moneymap_layout: the industry in the middle, payers on the left, payees on the right, flows between two outer actors written as
lines under the picture)."""
from __future__ import annotations

import math

from ..layout import measure as ms
from ..layout import tokens as tk
from ..layout.scene import Scene
from .base import drop, frame

TIP = 0.15


def value_chain(stages: list[dict], *, w: float, h: float, title: str = "",
                how: str = "Read left to right: each step hands its product to the next; the line under a step says who is in it.",
                vid: str = "value_chain") -> Scene:
    """stages: [{"name", "text", "sub"}] in the order goods move; a stage without a name is dropped."""
    sc, box = frame("value_chain", w, h, title, how, vid)
    shown = []
    for s in stages:
        if not str(s.get("name") or "").strip():
            drop(sc, str(s.get("text") or "?"), "a stage with no name")
        else:
            shown.append(s)
    if not shown:
        return sc
    n = len(shown)
    gap = 0.06
    cw = (box.w - gap * (n - 1)) / n
    band = min(box.h * 0.45, 1.1)
    size = tk.BODY if n <= 5 else tk.SMALL
    for k, s in enumerate(shown):
        x = box.x + k * (cw + gap)
        y0, y1 = box.y, box.y + band
        pts = [(x, y0), (x + cw - TIP, y0), (x + cw, (y0 + y1) / 2), (x + cw - TIP, y1), (x, y1)]
        if k:
            pts.append((x + TIP, (y0 + y1) / 2))
        sc.poly(pts, tk.category(k), role=f"cat:{k}")
        tx, tw_ = x + (TIP if k else 0) + tk.S2, cw - TIP - (TIP if k else 0) - 2 * tk.S2
        nh = len(ms.wrap(s["name"], size, tw_, True)) * ms.lh(size)
        sc.text(tx, y0 + (band - nh) / 2, tw_, s["name"], size, h=nh, max_lines=2, bold=True, color=tk.C["white"], role="name")
        y = y1 + tk.S2
        if s.get("text"):
            t = sc.text(x, y, cw - tk.S1, s["text"], tk.SMALL, h=max(0.0, box.bottom - y), color=tk.C["ink2"], role="label")
            y += t.need_h() + tk.S1
        if s.get("sub") and y + ms.lh(tk.SMALL) <= box.bottom + 1e-6:
            sc.text(x, y, cw - tk.S1, s["sub"], tk.SMALL, h=max(ms.lh(tk.SMALL), box.bottom - y), color=tk.C["muted"], role="label")
    return sc


def _arrow(sc: Scene, x1, y1, x2, y2, color, width=1.5):
    ang = math.atan2(y2 - y1, x2 - x1)
    hl, hw = 0.13, 0.075
    bx, by = x2 - hl * math.cos(ang), y2 - hl * math.sin(ang)
    sc.line(x1, y1, bx, by, color, width, role="arrow")
    px, py = -math.sin(ang) * hw, math.cos(ang) * hw
    sc.poly([(x2, y2), (bx + px, by + py), (bx - px, by - py)], color, role="arrow")


def money_flow(items: list[dict], flows: list[dict], *, w: float, h: float, title: str = "",
               how: str = "Arrows run from who pays to who is paid; the words on an arrow say what the money is for.",
               vid: str = "money_flow") -> Scene:
    """items: [{"title", "text"}], items[0] the industry itself; flows: [{"a", "b", "text"}] (indices, money from a to b), any to any.
    Flows touching the industry are arrows (two per actor at most); the rest are written as lines under the picture."""
    sc, box = frame("money_flow", w, h, title, how, vid)
    n = len(items)
    flows = [f for f in flows if f.get("a") != f.get("b") and 0 <= f.get("a", -1) < n and 0 <= f.get("b", -1) < n]
    hub_fl: dict[int, list] = {}
    also = []
    for f in flows:
        a, b = f["a"], f["b"]
        other = b if a == 0 else a
        if 0 in (a, b) and len(hub_fl.setdefault(other, [])) < 2:
            hub_fl[other].append(f)
        else:
            also.append(f)
    side = {}
    for i in range(1, n):
        fl = hub_fl.get(i, [])
        pays = sum(1 for f in fl if f["a"] == i)
        side[i] = "L" if pays * 2 > len(fl) else "R" if pays * 2 < len(fl) else None
    for i in range(1, n):
        if side[i] is None:
            side[i] = "L" if sum(1 for s in side.values() if s == "L") <= sum(1 for s in side.values() if s == "R") else "R"
    low = lambda t: t if t[1:2].isupper() else t[:1].lower() + t[1:]                    # noqa: E731
    also_lines = [f"Also, from {items[f['a']]['title']} to {items[f['b']]['title']}: {low(f['text'])}." for f in also]
    also_h = (ms.text_height(also_lines, tk.SMALL, box.w, gap=0) + tk.S2) if also_lines else 0.0
    H = box.h - also_h
    nw, hw = min(2.2, box.w * 0.21), min(2.4, box.w * 0.22)
    g = (box.w - 2 * nw - hw) / 2
    hx = box.x + nw + g
    hub = sc.rect(hx, box.y, hw, H, tk.category(0), radius=0.1, role="cat:0")
    head = tk.HEADING
    nh = len(ms.wrap(items[0]["title"], head, hw - 0.24, True)) * ms.lh(head)
    sc.text(hx + 0.12, box.y + H / 2 - nh / 2, hw - 0.24, items[0]["title"], head, h=nh, max_lines=3, bold=True, color=tk.C["white"],
            align="center", role="name")
    for s_, nx in (("L", box.x), ("R", hx + hw + g)):
        mine = [i for i in range(1, n) if side[i] == s_]
        if not mine:
            continue
        slot = H / len(mine)
        for k, i in enumerate(mine):
            name = items[i]["title"]
            nl = len(ms.wrap(name, tk.BODY, nw - 0.2, True))
            bh = max(0.5, nl * ms.lh(tk.BODY) + 0.22)
            top = box.y + k * slot + (slot - bh) / 2
            ci = 1 + (k if s_ == "L" else len([j for j in range(1, n) if side[j] == "L"]) + k)
            sc.rect(nx, top, nw, bh, tk.category(ci), radius=0.08, role=f"cat:{ci}")
            th = nl * ms.lh(tk.BODY)
            sc.text(nx + 0.1, top + (bh - th) / 2, nw - 0.2, name, tk.BODY, h=th, max_lines=2, bold=True, color=tk.C["white"],
                    align="center", role="name")
            fl = hub_fl.get(i, [])
            cy = top + bh / 2
            offs = [0.0] if len(fl) == 1 else [-0.12, 0.12]
            lw = g - 0.2
            for j, f in enumerate(fl):
                ay = cy + offs[j]
                x1, x2 = (nx + nw + 0.05, hx - 0.05) if s_ == "L" else (hx + hw + 0.05, nx - 0.05)
                start, end = (x1, x2) if (f["a"] == i) == (s_ == "L") else (x2, x1)
                _arrow(sc, start, ay, end, ay, tk.C["ink2"])
                lines = ms.wrap(f["text"], tk.SMALL, lw)
                lh = len(lines) * ms.lh(tk.SMALL)
                ly = ay - 0.05 - lh if j == 0 else ay + 0.06
                sc.text(min(x1, x2) + 0.1, ly, lw, f["text"], tk.SMALL, h=lh, max_lines=2, color=tk.C["ink2"], align="center", role="label")
    if also_lines:
        sc.text(box.x, box.y + H + tk.S2, box.w, "", tk.SMALL, paras=also_lines, h=also_h - tk.S2, color=tk.C["ink2"], role="note")
    if hub.h < 0.5:
        sc.overflow.append(f"{vid}: no room for the map")
    return sc
