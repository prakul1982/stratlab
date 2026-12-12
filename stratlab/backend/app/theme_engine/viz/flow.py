"""Flow visuals: the value-chain flow (stages as chevrons, left to right) and the money-flow map (any actor to any actor; ported from v1
deck.py moneymap_layout: the industry in the middle, payers on the left, payees on the right, flows between two outer actors written as
lines under the picture)."""
from __future__ import annotations

import math

from ..layout import measure as ms
from ..layout import tokens as tk
from ..layout.scene import Scene
from .base import drop, frame, names_note, narrow, note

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
    box = note(sc, box, names_note("A step with no name, not drawn", [d.member for d in sc.dropped]))
    if not shown:
        return sc
    if narrow(w):
        return _value_chain_down(sc, box, shown, vid)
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


def _value_chain_down(sc: Scene, box, shown: list[dict], vid: str) -> Scene:
    """The narrow class: the stages top to bottom, each a coloured box pointing down to the next with its lines beside it."""
    size = tk.SMALL
    bw = min(1.8, box.w * 0.4)
    tw = box.w - bw - tk.S2
    rows = []
    for s in shown:
        nh = len(ms.wrap(s["name"], tk.BODY, bw - 2 * tk.S2, True)) * ms.lh(tk.BODY) + 2 * tk.S2
        th = sum(len(ms.wrap(s[k], size, tw)) * ms.lh(size) + tk.S1 for k in ("text", "sub") if s.get(k))
        rows.append(max(nh, th) + TIP)
    need = sum(rows) + tk.S1 * (len(rows) - 1)
    if need > box.h + 0.01:
        sc.overflow.append(f"{vid}: needs {need:.2f} in, has {box.h:.2f}")
    gap = max(tk.S1, min(tk.S4, (box.h - sum(rows)) / max(1, len(rows) - 1)))
    y = box.y
    for k, (s, rh) in enumerate(zip(shown, rows)):
        y1 = y + rh - TIP
        last = k == len(shown) - 1
        pts = [(box.x, y), (box.x + bw, y), (box.x + bw, y1)] + ([] if last else [(box.x + bw / 2, y1 + TIP)]) + [(box.x, y1)]
        if last:
            pts = [(box.x, y), (box.x + bw, y), (box.x + bw, y1 + TIP), (box.x, y1 + TIP)]
        sc.poly(pts, tk.category(k), role=f"cat:{k}")
        nh = len(ms.wrap(s["name"], tk.BODY, bw - 2 * tk.S2, True)) * ms.lh(tk.BODY)
        sc.text(box.x + tk.S2, y + (y1 - y - nh) / 2, bw - 2 * tk.S2, s["name"], tk.BODY, h=nh, max_lines=2, bold=True,
                color=tk.C["white"], role="name")
        yy = y
        for key, col in (("text", tk.C["ink2"]), ("sub", tk.C["muted"])):
            if s.get(key):
                t = sc.text(box.x + bw + tk.S2, yy, tw, s[key], size, color=col, role="label")
                yy += t.need_h() + tk.S1
        y += rh + gap
    sc.meta["orientation"] = "down"
    return sc


def _arrow(sc: Scene, x1, y1, x2, y2, color, width=1.5):
    ang = math.atan2(y2 - y1, x2 - x1)
    hl, hw = 0.13, 0.075
    bx, by = x2 - hl * math.cos(ang), y2 - hl * math.sin(ang)
    sc.line(x1, y1, bx, by, color, width, role="arrow")
    px, py = -math.sin(ang) * hw, math.cos(ang) * hw
    sc.poly([(x2, y2), (bx + px, by + py), (bx - px, by - py)], color, role="arrow")


def _money_list(sc: Scene, box, items: list[dict], flows: list[dict], vid: str) -> Scene:
    """The narrow class: every flow as a row, payer and payee side by side with an arrow between them and what the money is for
    under them (a map of boxes and arrows does not fit 5 in; every flow is drawn, none goes to a footnote)."""
    size = tk.SMALL
    aw = 0.45
    cw = (box.w - aw - 2 * tk.S1) / 2
    plan = []
    for f in flows:
        a, b = items[f["a"]]["title"], items[f["b"]]["title"]
        ch = max(len(ms.wrap(a, size, cw - 2 * tk.S1, True)), len(ms.wrap(b, size, cw - 2 * tk.S1, True))) * ms.lh(size) + 2 * tk.S1
        th = len(ms.wrap(f["text"], size, box.w)) * ms.lh(size)
        plan.append((f, ch, th))
    need = sum(ch + th + tk.S1 for _f, ch, th in plan) + tk.S2 * (len(plan) - 1)
    if need > box.h + 0.01:
        sc.overflow.append(f"{vid}: needs {need:.2f} in, has {box.h:.2f}")
    gap = tk.S2 if len(plan) < 2 else max(tk.S2, min(tk.S4, (box.h - need + tk.S2 * (len(plan) - 1)) / (len(plan) - 1)))
    y = box.y
    for f, ch, th in plan:
        for k, (i, x) in enumerate(((f["a"], box.x), (f["b"], box.x + cw + aw + 2 * tk.S1))):
            col = tk.category(i)
            sc.rect(x, y, cw, ch, col, radius=0.06, role=f"cat:{i}")
            sc.text(x + tk.S1, y + tk.S1, cw - 2 * tk.S1, items[i]["title"], size, h=ch - 2 * tk.S1, max_lines=2, bold=True,
                    color=tk.C["white"], align="center", role="name")
        _arrow(sc, box.x + cw + tk.S1, y + ch / 2, box.x + cw + tk.S1 + aw, y + ch / 2, tk.C["ink2"])
        sc.text(box.x, y + ch + tk.S1, box.w, f["text"], size, h=th, color=tk.C["ink2"], role="label")
        y += ch + tk.S1 + th + gap
    sc.meta["orientation"] = "list"
    return sc


def money_flow(items: list[dict], flows: list[dict], *, w: float, h: float, title: str = "",
               how: str = "Arrows run from who pays to who is paid; the words on an arrow say what the money is for.",
               vid: str = "money_flow") -> Scene:
    """items: [{"title", "text"}], items[0] the industry itself; flows: [{"a", "b", "text"}] (indices, money from a to b), any to any.
    Flows touching the industry are arrows (two per actor at most); the rest are written as lines under the picture."""
    sc, box = frame("money_flow", w, h, title, how, vid)
    n = len(items)
    for f in flows:
        if f.get("a") == f.get("b") or not (0 <= f.get("a", -1) < n and 0 <= f.get("b", -1) < n):
            drop(sc, str(f.get("text") or "a flow"), "its payer or payee is not on the map")
    flows = [f for f in flows if f.get("a") != f.get("b") and 0 <= f.get("a", -1) < n and 0 <= f.get("b", -1) < n]
    box = note(sc, box, names_note("Not on the map (payer or payee missing)", [d.member for d in sc.dropped]))
    if narrow(w):
        return _money_list(sc, box, items, flows, vid)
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
