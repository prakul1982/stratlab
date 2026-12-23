"""Flow visuals: the value-chain flow (stages as chevrons, left to right) and the money-flow map (any actor to any actor; ported from v1
deck.py moneymap_layout: the industry in the middle, payers on the left, payees on the right, flows between two outer actors written as
lines under the picture)."""
from __future__ import annotations

import math

from ..layout import measure as ms
from ..layout import tokens as tk
from ..layout.scene import Scene
from .base import drop, frame, names_note, narrow, note, two_line_width

TIP = 0.15
NUM_BAND = 0.34          # a chevron that carries only its step's number (the name under it)


def value_chain(stages: list[dict], *, w: float, h: float, title: str = "",
                how: str = "Each step hands its product to the next, in the order of the arrows; the words with a step say who is in it.",
                vid: str = "value_chain", start: int = 0) -> Scene:
    """stages: [{"name", "text", "sub"}] in the order goods move; a stage without a name is dropped. `start`: the stages before these
    (rel164: a chain taller than a page is drawn in parts, bridge.split_tall; a later part numbers and colours its stages on from the
    stages before it)."""
    sc, box = frame("value_chain", w, h, title, how, vid)
    if start:
        sc.meta["start"] = start
    o = start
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
    size = tk.BODY if n <= 5 else tk.SMALL
    pers = sorted({max(1, -(-n // r)) for r in (1, 2, 3, 4, 5)}, reverse=True)

    def inner(cw, k):
        return cw - TIP - (TIP if k else 0) - 2 * tk.S2

    def cwidth(per):
        return (box.w - gap * (per - 1)) / per

    def band_of(per):
        """A chevron as tall as the longest name it holds needs (two lines at most), never under 0.45 in."""
        cw = cwidth(per)
        lines = max(len(ms.wrap(s_["name"], size, inner(cw, k % per), True)) for k, s_ in enumerate(shown))
        return max(0.45, min(lines, 2) * ms.lh(size) + 2 * tk.S2)

    # names inside their chevrons on one row, else on two or three rows; else numbers in the chevrons and the names under them whole;
    # else the stages run down the page. A name is never cut and never takes more than two lines (L3).
    def row_h(per):
        rows = -(-n // per)
        return (box.h - tk.S3 * (rows - 1)) / rows

    def words_h(s_, cw, with_name):
        hh = (len(ms.wrap(s_["name"], size, cw - tk.S1, True)) * ms.lh(size) + tk.S1) if with_name else 0.0
        return hh + sum(len(ms.wrap(s_[k], tk.SMALL, cw - tk.S1)) * ms.lh(tk.SMALL) + tk.S1 for k in ("text", "sub") if s_.get(k))

    plan = None          # a plan holds only when every stage's name and words fit its part of the height (no plan relies on luck)
    for per in pers:
        cw = cwidth(per)
        if all(ms.fit_lines(s_["name"], size, inner(cw, k % per), 2, True)[1]
               and len(ms.wrap(s_["name"], size, inner(cw, k % per), True)) * ms.lh(size) <= band_of(per) - tk.S2
               and words_h(s_, cw, False) <= row_h(per) - band_of(per) - tk.S2 + 1e-6 for k, s_ in enumerate(shown)):
            plan = (per, "inside")
            break
    if plan is None:
        for per in pers:
            cw = cwidth(per)
            if all(ms.fit_lines(s_["name"], size, cw - tk.S1, 2, True)[1]
                   and words_h(s_, cw, True) <= row_h(per) - NUM_BAND - tk.S2 + 1e-6 for s_ in shown):
                plan = (per, "below")
                break
    if plan is None:
        return _value_chain_grid(sc, box, shown, vid)
    per, mode = plan
    rows = -(-n // per)
    cw = cwidth(per)
    rh = row_h(per)
    band = band_of(per) if mode == "inside" else NUM_BAND
    sc.meta["names"] = mode
    sc.meta["rows"] = rows
    for k, s in enumerate(shown):
        r, c = divmod(k, per)
        x = box.x + c * (cw + gap)
        y0 = box.y + r * (rh + tk.S3)
        y1 = y0 + band
        pts = [(x, y0), (x + cw - TIP, y0), (x + cw, (y0 + y1) / 2), (x + cw - TIP, y1), (x, y1)]
        if c:
            pts.append((x + TIP, (y0 + y1) / 2))
        sc.poly(pts, tk.C["bar"], role="step")             # design round 1: one ink; the order is the arrows'
        tx, tw_ = x + (TIP if c else 0) + tk.S2, inner(cw, c)
        y = y1 + tk.S2
        bottom = y0 + rh
        if mode == "inside":
            nh = len(ms.wrap(s["name"], size, tw_, True)) * ms.lh(size)
            sc.text(tx, y0 + (band - nh) / 2, tw_, s["name"], size, h=nh, max_lines=2, bold=True, color=tk.C["white"], role="name")
        else:
            sc.text(tx, y0 + (band - ms.lh(tk.BODY)) / 2, tw_, str(k + o + 1), tk.BODY, h=ms.lh(tk.BODY), max_lines=1, bold=True,
                    color=tk.C["white"], role="number")
            t = sc.text(x, y, cw - tk.S1, s["name"], size, max_lines=2, bold=True, color=tk.C["ink"], role="name")
            y += t.need_h() + tk.S1
        for key, col in (("text", tk.C["ink2"]), ("sub", tk.C["muted"])):
            if s.get(key):
                t = sc.text(x, y, cw - tk.S1, s[key], tk.SMALL, h=max(ms.lh(tk.SMALL), bottom - y), color=col, role="label")
                y += t.need_h() + tk.S1
    return sc


def _value_chain_grid(sc: Scene, box, shown: list[dict], vid: str) -> Scene:
    """Too many stages, or too many words, for chevrons in rows: numbered cards in reading order, two to four across (the fewest rows
    whose cards fit; names whole on at most two lines, the words under them in full). Else the stages run down the page."""
    o = sc.meta.get("start", 0)          # the stages drawn in the parts before this one
    size, d = tk.SMALL, 0.34
    gx = tk.S4
    best = None
    for cols in (4, 3, 2):
        cw = (box.w - gx * (cols - 1)) / cols
        tw = cw - d - tk.S2
        if not all(ms.fit_lines(s_["name"], tk.SMALL, tw, 2, True)[1] for s_ in shown):
            continue
        hs = []
        for s_ in shown:
            hh = len(ms.wrap(s_["name"], size, tw, True)) * ms.lh(size) + tk.S1
            hh += sum(len(ms.wrap(s_[k], size, tw)) * ms.lh(size) + tk.S1 for k in ("text", "sub") if s_.get(k))
            hs.append(max(d, hh))
        rows = [max(hs[r * cols:(r + 1) * cols]) for r in range(-(-len(shown) // cols))]
        total = sum(rows) + tk.S3 * (len(rows) - 1)
        if best is None or total < best[0]:
            best = (total, cols, cw, tw, rows)
    if best is None or narrow(box.w):
        return _value_chain_down(sc, box, shown, vid)
    total, cols, cw, tw, rows = best
    if total > box.h + 0.01:
        # int163 (live Automotive, 10 layers, and Utilities, 9: the cards in rows needed 4.74 and 4.65 in of a page's 4.53, each row as
        # tall as its wordiest card): the cards down columns instead, each column as tall as its own cards
        down = _chain_columns(shown, box)
        if down is not None and down[0] < total:
            return _value_chain_columns(sc, box, shown, vid, down)
        sc.overflow.append(f"{vid}: needs {total:.2f} in, has {box.h:.2f}")
    gap = tk.S3 if len(rows) < 2 else max(tk.S3, min(tk.S5, (box.h - sum(rows)) / (len(rows) - 1)))
    y = box.y
    for r, rh in enumerate(rows):
        for c in range(cols):
            k = r * cols + c
            if k >= len(shown):
                break
            s_ = shown[k]
            x = box.x + c * (cw + gx)
            sc.circle(x + d / 2, y + d / 2, d / 2, tk.C["bar"], role="step")
            sc.text(x, y + (d - ms.lh(size)) / 2, d, str(k + o + 1), size, h=ms.lh(size), bold=True, color=tk.C["white"], align="center",
                    role="number")
            tx = x + d + tk.S2
            t = sc.text(tx, y, tw, s_["name"], size, max_lines=2, bold=True, color=tk.C["ink"], role="name")
            yy = y + t.need_h() + tk.S1
            for key, col in (("text", tk.C["ink2"]), ("sub", tk.C["muted"])):
                if s_.get(key):
                    t = sc.text(tx, yy, tw, s_[key], size, color=col, role="label")
                    yy += t.need_h() + tk.S1
        y += rh + gap
    sc.meta["orientation"] = "grid"
    sc.meta["cols"] = cols
    return sc


def _card_h(s_: dict, tw: float, size: float, d: float) -> float:
    hh = len(ms.wrap(s_["name"], size, tw, True)) * ms.lh(size) + tk.S1
    hh += sum(len(ms.wrap(s_[k], size, tw)) * ms.lh(size) + tk.S1 for k in ("text", "sub") if s_.get(k))
    return max(d, hh)


def _split(hs: list[float], cols: int, gap: float) -> list[int]:
    """The stages in order cut into at most `cols` runs (a run a column) so the tallest column is as short as it can be: the index each
    run starts at."""
    n = len(hs)

    def run(i, j):
        return sum(hs[i:j]) + gap * (j - i - 1)
    best = {(n, 0): (0.0, [])}

    def go(i, k):
        if (i, k) in best:
            return best[(i, k)]
        if k == 0:
            return (float("inf"), [])
        out = (float("inf"), [])
        for j in range(i + 1, n + 1):
            rest = go(j, k - 1) if j < n else (0.0, [])
            h = max(run(i, j), rest[0])
            if h < out[0] - 1e-9:
                out = (h, [i, *rest[1]])
        best[(i, k)] = out
        return out
    return go(0, cols)[1]


def _chain_columns(shown: list[dict], box) -> tuple | None:
    """(height, cols, card width, text width, the runs' starts, the cards' heights) of the numbered cards down two to four columns in
    reading order (down the first column, then the next), the shortest that holds every name whole on at most two lines; None if none does."""
    size, d, gx = tk.SMALL, 0.34, tk.S4
    best = None
    for cols in (4, 3, 2):
        cw = (box.w - gx * (cols - 1)) / cols
        tw = cw - d - tk.S2
        if len(shown) < cols or not all(ms.fit_lines(s_["name"], size, tw, 2, True)[1] for s_ in shown):
            continue
        hs = [_card_h(s_, tw, size, d) for s_ in shown]
        starts = _split(hs, cols, tk.S3)
        ends = [*starts[1:], len(shown)]
        total = max(sum(hs[a:b]) + tk.S3 * (b - a - 1) for a, b in zip(starts, ends))
        if best is None or total < best[0] - 1e-9:
            best = (total, cols, cw, tw, starts, hs)
    return best


def _value_chain_columns(sc: Scene, box, shown: list[dict], vid: str, plan: tuple) -> Scene:
    """The numbered cards down columns in reading order, each card as tall as its own words (a row of cards is as tall as its wordiest)."""
    o = sc.meta.get("start", 0)          # the stages drawn in the parts before this one
    total, _cols, cw, tw, starts, hs = plan
    size, d, gx = tk.SMALL, 0.34, tk.S4
    if total > box.h + 0.01:
        sc.overflow.append(f"{vid}: needs {total:.2f} in, has {box.h:.2f}")
    ends = [*starts[1:], len(shown)]
    for c, (a, b) in enumerate(zip(starts, ends)):
        x = box.x + c * (cw + gx)
        y = box.y
        for k in range(a, b):
            s_ = shown[k]
            sc.circle(x + d / 2, y + d / 2, d / 2, tk.C["bar"], role="step")
            sc.text(x, y + (d - ms.lh(size)) / 2, d, str(k + o + 1), size, h=ms.lh(size), bold=True, color=tk.C["white"], align="center",
                    role="number")
            tx = x + d + tk.S2
            t = sc.text(tx, y, tw, s_["name"], size, max_lines=2, bold=True, color=tk.C["ink"], role="name")
            yy = y + t.need_h() + tk.S1
            for key, col in (("text", tk.C["ink2"]), ("sub", tk.C["muted"])):
                if s_.get(key):
                    t = sc.text(tx, yy, tw, s_[key], size, color=col, role="label")
                    yy += t.need_h() + tk.S1
            y += hs[k] + tk.S3
    sc.meta["orientation"] = "columns"
    sc.meta["cols"] = len(starts)
    return sc


def _value_chain_down(sc: Scene, box, shown: list[dict], vid: str) -> Scene:
    """The narrow class: the stages top to bottom, each a coloured box pointing down to the next with its lines beside it."""
    size = tk.SMALL
    need_w = max(two_line_width(s["name"], tk.BODY, True) for s in shown) + 2 * tk.S2
    if need_w > box.w * 0.5:
        return _value_chain_list(sc, box, shown, vid)
    bw = min(max(1.8, need_w), box.w * 0.5)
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
        sc.poly(pts, tk.C["bar"], role="step")             # design round 1: one ink; the order is the arrows'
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


def _value_chain_list(sc: Scene, box, shown: list[dict], vid: str) -> Scene:
    """Names too long for a box of half the width: each stage a numbered marker on a line down the left, its name in bold and its
    lines beside it at the full width."""
    o = sc.meta.get("start", 0)          # the stages drawn in the parts before this one
    size, d = tk.SMALL, 0.36
    tw = box.w - d - tk.S3
    rows = []
    for s in shown:
        hh = len(ms.wrap(s["name"], tk.BODY, tw, True)) * ms.lh(tk.BODY)
        hh += sum(len(ms.wrap(s[k], size, tw)) * ms.lh(size) + tk.S1 for k in ("text", "sub") if s.get(k))
        rows.append(max(d, hh))
    need = sum(rows) + tk.S2 * (len(rows) - 1)
    if need > box.h + 0.01:
        sc.overflow.append(f"{vid}: needs {need:.2f} in, has {box.h:.2f}")
    gap = tk.S2 if len(rows) < 2 else max(tk.S2, min(tk.S4, (box.h - sum(rows)) / (len(rows) - 1)))
    if len(rows) > 1:
        sc.line(box.x + d / 2, box.y + d / 2, box.x + d / 2, box.y + sum(rows[:-1]) + gap * (len(rows) - 1) + d / 2, tk.C["line2"], 2.0,
                role="spine")
    y = box.y
    for k, (s, rh) in enumerate(zip(shown, rows)):
        sc.circle(box.x + d / 2, y + d / 2, d / 2, tk.C["bar"], role="step")
        sc.text(box.x, y + (d - ms.lh(tk.BODY)) / 2, d, str(k + o + 1), tk.BODY, h=ms.lh(tk.BODY), bold=True, color=tk.C["white"], align="center",
                role="number")
        t = sc.text(box.x + d + tk.S3, y, tw, s["name"], tk.BODY, max_lines=2, bold=True, color=tk.C["ink"], role="name")
        yy = y + t.need_h() + tk.S1
        for key, col in (("text", tk.C["ink2"]), ("sub", tk.C["muted"])):
            if s.get(key):
                t = sc.text(box.x + d + tk.S3, yy, tw, s[key], size, color=col, role="label")
                yy += t.need_h() + tk.S1
        y += rh + gap
    sc.meta["orientation"] = "list"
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
            hub = i == 0              # design round 1: the industry in navy, the others it pays or is paid by in a light chip
            sc.rect(x, y, cw, ch, tk.C["bar"] if hub else tk.C["chip"], radius=0.04, role="actor")
            sc.text(x + tk.S1, y + tk.S1, cw - 2 * tk.S1, items[i]["title"], size, h=ch - 2 * tk.S1, max_lines=2, bold=True,
                    color=tk.C["white"] if hub else tk.C["ink"], align="center", role="name")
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
    low = lambda t: t if t[1:2].isupper() else t[:1].lower() + t[1:]
    also_lines = [f"Also, from {items[f['a']]['title']} to {items[f['b']]['title']}: {low(f['text'])}." for f in also]
    also_h = (ms.text_height(also_lines, tk.SMALL, box.w, gap=0) + tk.S2) if also_lines else 0.0
    H = box.h - also_h
    nw, hw = min(2.2, box.w * 0.21), min(2.4, box.w * 0.22)
    g = (box.w - 2 * nw - hw) / 2
    hx = box.x + nw + g
    hub = sc.rect(hx, box.y, hw, H, tk.C["bar"], radius=0.04, role="actor")
    head = tk.HEADING
    nh = len(ms.wrap(items[0]["title"], head, hw - 0.24, True)) * ms.lh(head)
    sc.text(hx + 0.12, box.y + H / 2 - nh / 2, hw - 0.24, items[0]["title"], head, h=nh, max_lines=3, bold=True, color=tk.C["white"],
            align="center", role="name")

    def has_room(s_: str) -> bool:
        mine = [i for i in range(1, n) if side[i] == s_]
        tall = [len(ms.wrap(items[i]["title"], tk.BODY, nw - 0.2, True)) * ms.lh(tk.BODY) + 0.26 +
                len(ms.wrap(str(items[i].get("text") or ""), tk.SMALL, nw - 0.2)) * ms.lh(tk.SMALL) for i in mine]
        return bool(mine) and max(tall) + tk.S2 <= H / len(mine)
    roles = {s_: has_room(s_) for s_ in ("L", "R")}
    for s_, nx in (("L", box.x), ("R", hx + hw + g)):
        mine = [i for i in range(1, n) if side[i] == s_]
        if not mine:
            continue
        slot = H / len(mine)
        for k, i in enumerate(mine):
            name = items[i]["title"]
            nl = len(ms.wrap(name, tk.BODY, nw - 0.2, True))
            # R211: a box says what the one in it does, where every box of the side has the height for it
            role = str(items[i].get("text") or "") if roles[s_] else ""
            rl = len(ms.wrap(role, tk.SMALL, nw - 0.2)) if role else 0
            bh = max(0.5, nl * ms.lh(tk.BODY) + 0.22 + (rl * ms.lh(tk.SMALL) + 0.04 if rl else 0))
            top = box.y + k * slot + (slot - bh) / 2
            sc.rect(nx, top, nw, bh, tk.C["chip"], radius=0.04, role="actor")
            th = nl * ms.lh(tk.BODY)
            if rl:
                sc.text(nx + 0.1, top + 0.15 + th, nw - 0.2, role, tk.SMALL, h=rl * ms.lh(tk.SMALL), max_lines=rl, color=tk.C["ink2"], align="center",
                        role="label")
            sc.text(nx + 0.1, top + 0.11 if rl else top + (bh - th) / 2, nw - 0.2, name, tk.BODY, h=th, max_lines=2, bold=True, color=tk.C["ink"],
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
