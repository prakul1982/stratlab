"""deck241 (the owner, 25 Dec, of the new deck pictures: "this is how the decks should be properly looking like this"): the company deck's
and the comparison deck's drawn slides, ported from the approved pictures (slides 33 to 37), every word and figure from the document:

- `company_cover`: the cover with the share's own price line as a mountain range, its highest and latest closes marked;
- `hundred_coins`: a hundred coins, one for each rupee (or dollar) of a hundred of sales, coloured by where it went;
- `peer_circles`: the company and its peers, a circle each: return across, multiple up, market value the circle's area;
- `split_cover`: the comparison's cover, a slanted panel a company, its market value in a circle;
- `face_bars`: the measures side by side, each on its own scale (two companies facing each other; three or four in columns).

The pictures were approved at 1120 px across; `P` is one of those pixels in inches on the 13.333 in page, so the drawings keep their
proportions. No figure is worked out here: a value only sets a length, an area or a place, and what is printed is the document's own text."""
from __future__ import annotations

import math
from datetime import date

from ..layout import measure as ms
from ..layout import tokens as tk
from ..layout.grid import Box
from ..layout.scene import Scene
from ..narrative.text import stopped
from .base import drop, names_note, nice_ticks, tick_text

P = tk.PAGE_W / 1120.0               # one pixel of the approved pictures
C = tk.C
WHITE = C["white"]


def blend(a: str, b: str, k: float) -> str:
    """Colour `a` laid over `b` at opacity k (the scene's shapes are solid, so a tint is worked out once here)."""
    x, y = [[int(c[i:i + 2], 16) for i in (0, 2, 4)] for c in (a, b)]
    return "".join(f"{round(p * k + q * (1 - k)):02X}" for p, q in zip(x, y))


# the approved pictures' own shades of the palette (the page's blue, orange and green, lighter or darker)
SHADES = {"wear": "E3A77A", "sign": "8D8470", "ring": "7C9ADC", "up_pale": "A9CDBF", "far": "24304E", "mid": "1D2740", "near": "181F31",
          "ridge": "7EA0F0", "gold": "F0C46B", "panel_blue": "16357C", "panel_green": "0B4A36", "panel_brown": "5E3514", "panel_plum": "40355C"}
PANELS = ("panel_blue", "panel_green", "panel_brown", "panel_plum")


def _pt(px: float) -> float:
    """A picture's type size in points, never under the 11 pt floor, to the half point."""
    return max(float(tk.FLOOR), round(px * P * 72 * 2) / 2)


def _size(text: str, w: float, sizes, **kw) -> float:
    """The largest of `sizes` at which the text takes one line of `w`; the smallest of them when none does."""
    return next((float(z) for z in sizes if ms.width(text, z, **kw) <= w), float(sizes[-1]))


def _scene(kind: str, w: float, h: float, title: str, how: str, vid: str) -> Scene:
    sc = Scene(w, h, kind=kind, id=vid or kind, title=title, how_to_read=how)
    sc.meta["width_class"] = "narrow" if w < 6.0 else "wide"
    if not how:
        sc.overflow.append(f"{sc.id}: no 'how to read' line")
    return sc


def _sub(sc: Scene, text: str) -> float:
    """The line under the page's title, across the top of the picture; returns where the drawing may start."""
    if not text:
        return 0.0
    t = sc.text(0, 0, sc.w, text, _pt(14.5) if sc.w >= 6 else tk.SMALL, color=C["muted"], role="note")
    return t.need_h() + tk.S2


def _centred(sc: Scene, x: float, cy: float, w: float, text: str, size: float, **kw):
    """Text whose middle line sits on `cy`."""
    n = len(ms.wrap(text, size, w, kw.get("bold", False), kw.get("head", False)))
    return sc.text(x, cy - n * ms.lh(size) / 2, w, text, size, **kw)


# ---------- 34: where every hundred goes ----------
COIN_FILL = {"costs": (C["rest"], SHADES["sign"]), "interest": (SHADES["wear"], WHITE), "wear": (SHADES["wear"], WHITE),
             "tax": (C["accent"], WHITE), "items": (C["accent"], WHITE), "profit": (C["bar"], WHITE),
             "dep": (tk.category(3), WHITE)}               # a lender's wear of equipment, beside the interest it pays


def halves(values: list[float]) -> list[int]:
    """How many of the 200 half coins each part takes: the largest remainders, so they always add to 200."""
    total = sum(values)
    if total <= 0:
        return [0] * len(values)
    exact = [v / total * 200 for v in values]
    got = [int(x) for x in exact]
    for i in sorted(range(len(values)), key=lambda i: got[i] - exact[i])[: 200 - sum(got)]:
        got[i] += 1
    return got


def _coin(sc: Scene, cx: float, cy: float, r: float, a: str, b: str) -> None:
    fa, fb = COIN_FILL[a][0], COIN_FILL[b][0]
    sc.circle(cx, cy, r, fa, role="coin")
    if a != b:                          # a coin shared by two parts: its right half in the second one's colour
        sc.poly([(cx + r * math.sin(t * math.pi / 24), cy - r * math.cos(t * math.pi / 24)) for t in range(25)], fb, role="coin")


def hundred_coins(parts: list[dict], *, w: float, h: float, sign: str = "₹", sub: str = "", kept: str = "", peer: str = "", peers: str = "",
                  title: str = "", how: str = "", vid: str = "hundred_coins") -> Scene:
    """parts: [{"key" (COIN_FILL), "name", "value" (of a hundred), "display"}], the profit kept last. `kept`: the line under the profit;
    `peer` and `peers`: the card's two lines (left out without them)."""
    sc = _scene("hundred_coins", w, h, title, how, vid)
    top = _sub(sc, sub)
    if any(p["key"] == "interest" for p in parts):
        parts = [{**p, "key": "dep"} if p["key"] == "wear" else p for p in parts]
    seq = [p["key"] for p, n in zip(parts, halves([float(p["value"]) for p in parts])) for _ in range(n)]
    wide = w >= 6.0
    if wide:
        rows, cols, room = 10, 10, h - top
        ph = min(39.8 * P, room / 10)
        pw = min(48.2 * P, 0.45 * w / 10, ph * 1.3)
        gx, gy = 0.0, top + (room - ph * 10) / 2 if ph * 10 > room - 0.2 else top + 0.06
        lx, ly, lw, lh_ = gx + pw * cols + 0.55, gy, w - (gx + pw * cols + 0.55), ph * 10
    else:
        rows, cols = 5, 20
        pw = ph = min(w / 20, 0.3)
        gx, gy = 0.0, top
        lx, ly, lw, lh_ = 0.0, top + ph * 5 + tk.S1, w, h - top - ph * 5 - tk.S1
    r = min(pw, ph) * 0.42
    for i in range(100):
        cx, cy = gx + (i // rows + 0.5) * pw, gy + (i % rows + 0.5) * ph
        a, b = seq[2 * i], seq[2 * i + 1]
        _coin(sc, cx, cy, r, a, b)
        if len(sign) == 1 and 2 * r >= ms.lh(tk.FLOOR) + 0.02:          # ov252: a currency of three letters ("CNY") is said beside the coins, not on each
            _centred(sc, cx - r, cy, 2 * r, sign, tk.FLOOR, bold=True, align="center", color=COIN_FILL[a if a == b else b][1], role="coin")
    shown = list(reversed(parts))
    card_h = 0.0
    if peer:
        ps, ns = (_pt(16), _pt(13)) if wide else (tk.SMALL, tk.SMALL)
        pad = 0.2 if wide else 0.08
        while wide and ps > tk.FLOOR and ms.width(peer, ps, True) > lw - 2 * pad:
            ps -= 0.5
        card_h = 2 * pad * 0.8 + ms.text_height([peer], ps, lw - 2 * pad, True) + (ms.text_height([peers], ns, lw - 2 * pad) + 0.04 if peers else 0)
    big_z, val_z, big_l, lab_z = (_pt(40), _pt(26), _pt(18), _pt(16)) if wide else (15.0, 12.0, 12.0, tk.SMALL)
    lh_ -= (ph * 0.08 if wide else 0.0)                 # the list and its card end where the last coin does
    room = lh_ - card_h - (0.22 if card_h else 0.0)
    weights = [74.0 if i == 0 else 60.0 for i in range(len(shown))]
    step = min(1.3 * P, room / sum(weights))
    vw = max(ms.width(p["display"], big_z if i == 0 else val_z, head=True) for i, p in enumerate(shown)) + 0.06
    dot = min(9 * P, 0.1)
    y = ly
    for i, p in enumerate(shown):
        rh = weights[i] * step
        if i:
            sc.line(lx, y, lx + lw, y, C["line2"], 0.75, role="rule")
        cy = y + rh / 2
        tx, tw = lx + 2 * dot + 0.12, lw - 2 * dot - 0.12 - vw - 0.1
        sc.circle(lx + dot, cy if i or not kept else cy - 0.1, dot, COIN_FILL[p["key"]][0], role="key")
        z = big_l if i == 0 else lab_z
        while z > tk.FLOOR and len(ms.wrap(p["name"], z, tw, True)) > (1 if i == 0 else 2):
            z -= 0.5
        nh = len(ms.wrap(p["name"], z, tw, True)) * ms.lh(z)
        kh = ms.text_height([kept], _pt(13), tw) if kept and i == 0 else 0.0
        sc.text(tx, cy - (nh + kh) / 2, tw, p["name"], z, bold=True, color=C["ink"], role="part")
        if kh:
            sc.text(tx, cy - (nh + kh) / 2 + nh, tw, kept, _pt(13), color=C["muted"], role="note")
        _centred(sc, lx + lw - vw, cy, vw, p["display"], big_z if i == 0 else val_z, max_lines=1, head=True, align="right",
                 color=C["bar"] if i == 0 else C["ink"], role="value")
        y += rh
    if card_h:
        cy = ly + lh_ - card_h
        sc.rect(lx, cy, lw, card_h, C["card"], stroke=C["line2"], stroke_w=0.75, radius=6 * P, role="card")
        t = sc.text(lx + pad, cy + pad * 0.8, lw - 2 * pad, peer, ps, bold=True, color=C["ink"], role="peer")
        if peers:
            sc.text(lx + pad, t.y + t.need_h() + 0.04, lw - 2 * pad, peers, ns, color=C["muted"], role="note")
    sc.meta["halves"] = {p["key"]: seq.count(p["key"]) for p in parts}
    return sc


# ---------- 35: the peers as circles ----------
R_MAX, R_MIN = 60 * P, 0.07
INSIDE = 30 * P                      # a circle this large may hold its own name
FOOT_MOST = 12                       # names said under the scale; past them, counted
AWAY_OWN = (0.06, 0.2, 0.4, 0.65, 1.0, 1.3, 1.7)          # and, for the company of the page, further places
NAME_W = 1.9                         # a name beside its circle wider than this takes two lines
AWAY = (0.0, 0.12, 0.28, 0.5, 0.8)


def _domain(vals: list[float], pads: list[float], length: float) -> tuple[float, float, list[float]]:
    """(lo, hi, ticks): a scale on which each value's circle (its radius in `pads`, inches) stays inside `length`."""
    lo, hi = min(vals), max(vals)
    if hi - lo < 1e-9:
        lo, hi = lo - max(1.0, abs(lo) * 0.2), hi + max(1.0, abs(hi) * 0.2)
    a, b = lo, hi
    for _ in range(12):
        per = (b - a) / length
        a2, b2 = min(v - p * per for v, p in zip(vals, pads)), max(v + p * per for v, p in zip(vals, pads))
        a, b = a2, b2
    if lo >= 0 and a < 0 and lo - a < 0.0:
        a = 0.0
    ticks = [t for t in nice_ticks(a, b, 6) if a - 1e-9 <= t <= b + 1e-9]
    if lo >= 0:
        ticks = [t for t in ticks if t >= 0] or ticks          # ov r1 (NVIDIA: a step of "-200" on a scale of P/E, room for the circles only)
    return a, b, ticks


def _hits(b: Box, circles: list[tuple[float, float, float]], gap: float = 0.02) -> bool:
    for cx, cy, r in circles:
        dx, dy = max(b.x - cx, 0.0, cx - b.right), max(b.y - cy, 0.0, cy - b.bottom)
        if dx * dx + dy * dy < (r + gap) ** 2:
            return True
    return False


NAMES_APART = 0.1               # clear space at each side of a name, in inches


def peer_circles(points: list[dict], *, w: float, h: float, x_label: str = "Return", y_label: str = "P/E", unit: str = "", y_word: str = "",
                 sub: str = "", missing: str = "", title: str = "", how: str = "", vid: str = "peer_circles") -> Scene:
    """points: [{"name", "x", "y", "display_x", "display_y", "size" (market value), "me"}]. `y_word`: the multiple's short name, printed with
    its figure under each company's name; `missing`: the line naming the companies with no figure to be drawn with."""
    from .points import OFF_NOTE, _fence
    sc = _scene("peer_circles", w, h, title, how, vid)
    top = _sub(sc, sub)
    shown = [p for p in points if p.get("x") is not None and p.get("y") is not None]
    for p in points:
        if p not in shown:
            drop(sc, p["name"], "no figure on one of the two scales")
    foot = missing or names_note("Not drawn (no figure)", [d.member for d in sc.dropped])
    if not shown:
        return sc
    lab = ms.lh(tk.SMALL)
    fx, fy = _fence([p["x"] for p in shown]), _fence([p["y"] for p in shown])
    far = {id(p) for p in shown if not (fx[0] <= p["x"] <= fx[1] and fy[0] <= p["y"] <= fy[1])}
    if far:
        foot = (foot + " " if foot else "") + OFF_NOTE
    base, items = foot, len(sc.items)
    me = next((p["name"] for p in shown if p.get("me")), "")

    def draw(front: bool) -> list[str]:
        said, foot = [], base
        for _ in range(6):                    # a circle with no clear room for its name is named under the scale, in a line kept for it
            first: list = []
            for _again in range(5):           # the names that found no room are placed first, before one goes under the scale
                left = _circles(sc, shown, far, (fx, fy), Box(0, top, w, h - top), foot, x_label, y_label, unit, y_word, lab, said, first, front)
                new = [n for n in left if n not in said]
                if not new or len(shown) > 20:
                    break
                first = new + [n for n in first if n not in new]
                del sc.items[items:]
            if not new:
                break
            del sc.items[items:]
            said += new
            foot = (base + " " if base else "") + "Also drawn, with no clear room for a name: " + "; ".join(said[:FOOT_MOST]) + (
                f"; and {len(said) - FOOT_MOST} more" if len(said) > FOOT_MOST else "") + "."
        return said
    said = draw(False)
    # ov r1 (Pony AI: its own circle, under three others, was the one with no name): where the company of the page finds no room for its name, it is
    # drawn over its peers and holds it
    unnamed = lambda names: bool(me) and any(n.startswith(f"{me}, ") for n in names)          # noqa: E731
    if unnamed(said):
        del sc.items[items:]
        said = draw(True)
        if unnamed(said):
            del sc.items[items:]
            said = draw(False)
    sc.meta["named"] = [p["name"] for p in shown if not any(n.startswith(p["name"]) for n in said)]
    return sc


def _circles(sc, shown, far, fences, area: Box, foot: str, x_label, y_label, unit, y_word, lab, said, first, front=False) -> list[str]:
    from ..layout.scene import seg_hits_box
    fh = ms.text_height([foot], tk.SMALL, area.w) + tk.S1 if foot else 0.0
    narrow = area.w < 6
    ax_w = 0.62 if not narrow else 0.45
    plot = Box(area.x + ax_w, area.y + lab + tk.S1, area.w - ax_w - 0.05, area.h - fh - 3 * lab - 2 * tk.S1 - 0.04)
    if plot.h < 0.8:
        sc.overflow.append(f"{sc.id}: no room for the plot ({plot.h:.2f} in high)")
        return []
    top_size = max((float(p.get("size") or 0) for p in shown), default=0.0)
    most = min(R_MAX, plot.h * 0.18, plot.w * 0.12)
    rad = {id(p): max(R_MIN, most * math.sqrt(max(0.0, float(p.get("size") or 0)) / top_size)) if top_size else 0.1 for p in shown}
    (x0, x1), (y0, y1) = fences
    vx = {id(p): min(max(float(p["x"]), x0), x1) for p in shown}
    vy = {id(p): min(max(float(p["y"]), y0), y1) for p in shown}
    ids = [id(p) for p in shown]
    xlo, xhi, xt = _domain([vx[i] for i in ids], [rad[i] + 0.04 for i in ids], plot.w)
    ylo, yhi, yt = _domain([vy[i] for i in ids], [rad[i] + 0.04 for i in ids], plot.h)

    def X(v):
        return plot.x + (v - xlo) / (xhi - xlo) * plot.w

    def Y(v):
        return plot.bottom - (v - ylo) / (yhi - ylo) * plot.h
    # the axes: a line across at each step of the multiple, the return's steps along the foot
    sc.text(area.x, area.y, area.w, y_label, tk.SMALL, h=lab, max_lines=1, bold=True, color=C["ink"], role="axis")
    for t, s in zip(yt, tick_text(yt, "")):
        sc.line(plot.x, Y(t), plot.right, Y(t), C["line2"], 0.75, role="grid")
        ty = min(max(Y(t) - lab / 2, area.y + lab + 0.01), plot.bottom + 0.02 - lab)       # clear of the scale's name and of the foot's steps
        sc.text(area.x, ty, ax_w - 0.1, s, tk.SMALL, h=lab, align="right", color=C["muted"], role="tick", group=f"{sc.id}:y")
    for t, s in zip(xt, tick_text(xt, unit)):
        half = ms.width(s, tk.SMALL) / 2 + 0.02
        cx = min(max(X(t), plot.x + half - ax_w), area.right - half)
        sc.text(cx - half, plot.bottom + 0.04, 2 * half, s, tk.SMALL, h=lab, align="center", color=C["muted"], role="tick", group=f"{sc.id}:x")
    sc.text(plot.x, plot.bottom + 0.04 + lab, plot.w, x_label, tk.SMALL, h=lab, max_lines=1, bold=True, color=C["ink"], role="axis")
    if foot:
        sc.text(area.x, area.bottom - fh + tk.S1, area.w, foot, tk.SMALL, color=C["muted"], role="note")
    # the largest at the back, the company over a peer of its size, so no circle hides a smaller one
    order = sorted(shown, key=lambda p: (front and bool(p.get("me")), -rad[id(p)], bool(p.get("me"))))
    if front:                           # (a peer wholly under it stays in sight: then no name is worth it)
        a = order[-1]
        if any(math.hypot(X(vx[id(q)]) - X(vx[id(a)]), Y(vy[id(q)]) - Y(vy[id(a)])) + rad[id(q)] <= rad[id(a)] + 0.03 for q in order[:-1]):
            return [f"{a['name']}, "]
    circ = {}
    for p in order:
        i = id(p)
        cx, cy, r = X(vx[i]), Y(vy[i]), rad[i]
        me = bool(p.get("me"))
        sc.circle(cx, cy, r, C["card"] if i in far else C["bar"] if me else C["bar_soft"], stroke=C["bar"] if me else SHADES["ring"],
                  role="offscale" if i in far else "circle", tip=f"{p['name']}: {p.get('display_x') or ''}, {p.get('display_y') or ''}")
        circ[i] = (cx, cy, r)
    placed: list[Box] = [t.ink() for t in sc.items if getattr(t, "t", "") == "text"]
    frame_ = Box(plot.x, area.y + lab, area.right - plot.x, plot.bottom - area.y - lab)
    leads: list[tuple] = []
    left: list[str] = []
    lone = {id(p): order[k + 1:] for k, p in enumerate(order)}       # the circles drawn over this one
    def turn(p):
        n = next((k for k, x in enumerate(first) if x.startswith(f"{p['name']}, ")), len(first))
        return (not p.get("me"), n, -rad[id(p)])          # ov r1 (Organogenesis: the one circle with no name was the deck's own company)
    for p in sorted(shown, key=turn):
        i = id(p)
        cx, cy, r = circ[i]
        me = bool(p.get("me"))
        val = f"{y_word} {p.get('display_y') or ''}".strip()
        if i in far:
            val = ", ".join(x for x in (val, f"{p.get('display_x') or ''}") if x)
        nz = _pt(18) if me and r >= 50 * P else tk.SMALL
        over = [circ[id(q)] for q in lone[i]]
        if f"{p['name']}, {val}" in said:         # named under the scale already
            left.append(f"{p['name']}, {val}")
            continue
        done = False
        if r >= INSIDE and i not in far:
            lines = ms.wrap(p["name"], nz, 1.75 * r, True)
            if any(ms.width(x, nz, True) > 1.75 * r for x in lines) or len(lines) > 2:
                nz = float(tk.SMALL)
                lines = ms.wrap(p["name"], nz, 1.75 * r, True)
            bw = max([ms.width(x, nz, True) for x in lines] + [ms.width(val, tk.SMALL)]) + 0.01
            bh = len(lines) * ms.lh(nz) + lab
            half = math.hypot(bw / 2, bh / 2)
            # (ov252: "Therapeutic" / "sMD" in its circle took the peers page out of a deck: a name of one long word stands beside its circle)
            if len(lines) <= 2 and half <= r * 1.02 and not ms.cut_words(p["name"], nz, bw, True):
                slack = max(0.0, r * 1.02 - half)
                spots = [(0.0, 0.0)] + [(slack * k * math.cos(a * math.pi / 4), slack * k * math.sin(a * math.pi / 4)) for k in (0.5, 1.0) for a in range(8)]
                for dx, dy in spots:
                    b = Box(cx + dx - bw / 2, cy + dy - bh / 2, bw, bh)
                    # ov r37 (Zelio E-Mobility: the line to Hero MotoCorp struck out "P/B 8.8x" in Eicher's circle): a name inside keeps clear of the lines drawn
                    if not _hits(b, over, 0.0) and not any(b.overlaps(q) for q in placed) and not any(seg_hits_box(*s, b, -LINE_APART) for s in leads):
                        ink = WHITE if me else C["ink"]
                        sc.text(b.x, b.y, bw, p["name"], nz, bold=True, align="center", color=ink, role="inside")
                        sc.text(b.x, b.bottom - lab, bw, val, tk.SMALL, h=lab, align="center", color=ink, role="inside")
                        placed.append(b)
                        done = True
                        break
        if done:
            continue
        nz = float(tk.SMALL)
        nw = next((x for x in (NAME_W, 2.4, 3.2, 9.0) if len(ms.wrap(p["name"], nz, x, True)) <= 2 and not ms.cut_words(p["name"], nz, x, True)))
        lines = ms.wrap(p["name"], nz, nw, True)
        bw, bh = max([ms.width(x, nz, True) for x in lines] + [ms.width(val, nz)]) + 0.01, (len(lines) + 1) * lab
        # the layout gate (scene.mark_overlaps, L5) measures a label against the square a circle stands in; so does its place here
        squares = [Box(a - q, b_ - q, 2 * q, 2 * q) for a, b_, q in circ.values()]
        for gap in AWAY + (AWAY_OWN if me else ()):          # ov r1 (Welcure: its own small circle in the corner, under a full scale of peers, had no name)
            g = r + 0.08 + gap
            d = r + 0.01 + gap
            for x, y, al in ((cx + g, cy - bh / 2, "left"), (cx - g - bw, cy - bh / 2, "right"), (cx - bw / 2, cy - g - bh, "center"),
                             (cx - bw / 2, cy + g, "center"), (cx + d, cy - d - bh, "left"), (cx - d - bw, cy - d - bh, "right"),
                             (cx + d, cy + d, "left"), (cx - d - bw, cy + d, "right"),
                             *(((cx + g, cy - g - bh, "left"), (cx + g, cy - bh, "left"), (cx + g, cy, "left"), (cx - r, cy - g - bh, "left"),
                                (cx - g - bw, cy - bh, "right"), (cx - g - bw, cy, "right"), (cx + r - bw, cy - g - bh, "right")) if me else ())):
                b = Box(x, y, bw, bh)
                if any(seg_hits_box(*s, b, -LINE_APART) for s in leads):
                    continue
                wide = Box(x - NAMES_APART, y, bw + 2 * NAMES_APART, bh)          # ov r1 ("Chemical & Mining Co of Knife River"): two names never read as one line
                if not frame_.contains(b) or any(b.overlaps(q, 0.0) for q in squares) or any(wide.overlaps(q) for q in placed):
                    continue
                seg = _to_circle(b, (cx, cy, r), over, [c for j, c in circ.items() if j != i], placed, leads)
                if seg is None:
                    continue
                if seg:
                    sc.line(*seg, C["muted"], 0.5, role="leader")
                    leads.append(seg)
                sc.rect(b.x - 0.02, b.y + 0.02, bw + 0.04, bh - 0.04, C["paper"], role="behind")        # no line of the scale runs through a name
                sc.text(b.x, b.y, bw, p["name"], nz, h=bh - lab, bold=True, align=al, color=C["ink"], role="label")
                sc.text(b.x, b.bottom - lab, bw, val, nz, h=lab, align=al, color=C["muted"], role="label")
                placed.append(b)
                done = True
                break
            if done:
                break
        if not done:
            left.append(f"{p['name']}, {val}")
    return left


LINE_APART = 0.03                    # ov r37 (South Plains Financial: the line to Southern Missouri Bancorp stood on the "F" of Financial Institutions)
CLOSE = 0.13                         # a name this near its own circle, in inches, needs no line to it


def _to_circle(b: Box, own: tuple, over: list[tuple], others: list[tuple], placed: list[Box], leads: list[tuple]) -> tuple | None:
    """The line that ties a name's box to its own circle; () where the name stands right beside it, None where no line can be drawn clear. ov r1 (Atlantic Union
    Bankshares: "Associated Banc-Corp" stood off the corner of its circle and nearer the eye to Ameris Bancorp's; C4 Therapeutics: the line from "Ginkgo Bioworks"
    ended on C4's own circle, which covers that side of Ginkgo's): the line ends on a part of the circle that is in sight."""
    cx, cy, r = own

    def seg_at(px, py):
        return px, py, min(max(px, b.x), b.right), min(max(py, b.y), b.bottom)
    ex, ey = min(max(cx, b.x), b.right), min(max(cy, b.y), b.bottom)
    dist = math.hypot(ex - cx, ey - cy) or 1e-9
    near = (cx + (ex - cx) * r / dist, cy + (ey - cy) * r / dist)
    seen = lambda p: all(math.hypot(p[0] - x, p[1] - y) > q + 0.03 for x, y, q in over)          # noqa: E731
    if dist - r <= CLOSE and seen(near):
        return ()
    ring = [near] + [(cx + r * math.cos(k * math.pi / 24), cy + r * math.sin(k * math.pi / 24)) for k in range(48)]
    ends = sorted((s for s in (seg_at(*p) for p in ring if seen(p))), key=lambda s: math.hypot(s[2] - s[0], s[3] - s[1]))
    for s in ends:
        mid = ((s[0] + s[2]) / 2, (s[1] + s[3]) / 2)
        if math.hypot(mid[0] - cx, mid[1] - cy) < r:          # it would run through the circle itself
            continue
        if _clear_lead(s, placed, [c for c in others if math.hypot(s[0] - c[0], s[1] - c[1]) >= c[2]], leads):
            return s
    return None


def _clear_lead(seg: tuple, boxes: list[Box], circles: list[tuple], leads: list[tuple]) -> bool:
    from ..layout.scene import seg_hits_box, segs_cross
    if any(seg_hits_box(*seg, b, -LINE_APART) for b in boxes) or any(segs_cross(seg, o) for o in leads):
        return False
    x1, y1, x2, y2 = seg
    ll = (x2 - x1) ** 2 + (y2 - y1) ** 2 or 1e-9
    for cx, cy, r in circles:
        t = min(1.0, max(0.0, ((cx - x1) * (x2 - x1) + (cy - y1) * (y2 - y1)) / ll))
        if math.hypot(x1 + t * (x2 - x1) - cx, y1 + t * (y2 - y1) - cy) < r:
            return False
    return True


# ---------- 37: the companies face to face ----------
def _bar_colours(ci: int, n: int) -> tuple[str, str]:
    """(the larger figure's colour, a smaller one's): the approved blue and green for two companies, each company's own colour for more."""
    if n == 2:
        return (C["bar"], C["bar_soft"]) if ci == 0 else (C["up"], SHADES["up_pale"])
    full = tk.category(ci)
    return full, blend(full, C["paper"], 0.34)


def face_bars(measures: list[dict], names: list[str], *, w: float, h: float, sub: str = "", title: str = "", how: str = "",
              vid: str = "face_bars") -> Scene:
    """measures: [{"name", "cells": [{"value", "display"} a company, in the order of `names`]}]; a cell with no value prints its words."""
    sc = _scene("face_bars", w, h, title, how, vid)
    top = _sub(sc, sub)
    if len(names) == 2:
        _facing(sc, measures, names, top)
    else:
        _columns(sc, measures, names, top)
    return sc


def _largest(cells: list[dict]) -> set[int]:
    """Which cells hold the largest figure (those that print the same are the same)."""
    vals = [c["value"] for c in cells if c.get("value") is not None]
    if not vals:
        return set()
    best = next(c["display"] for c in cells if c.get("value") == max(vals))
    return {i for i, c in enumerate(cells) if c.get("value") is not None and c["display"] == best}


def _facing(sc: Scene, measures: list[dict], names: list[str], top: float) -> None:
    w, h, n = sc.w, sc.h, len(measures)
    wide = w >= 6.0
    vz, lz = (_pt(14), _pt(14.5)) if wide else (float(tk.SMALL), float(tk.SMALL))
    val_w = max(ms.width(c["display"], vz, True) for m in measures for c in m["cells"]) + 0.12
    if wide:
        mid = max(244 * P, max(ms.width(m["name"], lz, True) for m in measures) + 0.3)
        mid = min(mid, w - 2 * (val_w + 1.2))
        lx, rx = w / 2 - mid / 2, w / 2 + mid / 2
    else:
        lx, rx = w / 2 - 0.05, w / 2 + 0.05
    long = lx - val_w - 0.1
    nz = _size(max(names, key=lambda x: ms.width(x, 15, head=True)), lx if wide else lx - 0.05, (_pt(18), 14, 13, 12, 11), head=True)
    nh = max(len(ms.wrap(x, nz, lx, head=True)) for x in names) * ms.lh(nz)
    for i, name in enumerate(names):
        full, _pale = _bar_colours(i, 2)
        k = len(ms.wrap(name, nz, lx, head=True)) * ms.lh(nz)
        sc.text(0 if i == 0 else rx, top + nh - k, lx if i == 0 else w - rx, name, nz, max_lines=2, head=True, align="right" if i == 0 else "left", color=full,
                role="name")
    y0 = top + nh + tk.S1
    pitch = min((h - y0) / n, 51 * P * 1.05)
    lab_h = 0.0 if wide else ms.lh(lz)
    bh = min(34 * P, pitch - lab_h - (0.12 if wide else 0.03))
    if bh < (ms.lh(vz) if wide else 0.14):
        sc.overflow.append(f"{sc.id}: no room for {n} measures ({pitch:.2f} in each)")
        bh = max(bh, 0.05)
    for j, m in enumerate(measures):
        y = y0 + j * pitch + (0.0 if wide else lab_h)
        cy = y + bh / 2
        if wide:
            _centred(sc, lx, cy, rx - lx, m["name"], lz, bold=True, align="center", color=C["ink"], role="measure")
        else:
            sc.text(0, y - lab_h, w, m["name"], lz, h=lab_h, max_lines=1, bold=True, align="center", color=C["ink"], role="measure")
        most = max((abs(c["value"]) for c in m["cells"] if c.get("value") is not None), default=0.0)
        big = _largest(m["cells"])
        for i, c in enumerate(m["cells"]):
            full, pale = _bar_colours(i, 2)
            v = c.get("value")
            bw = long * max(0.0, float(v)) / most if v is not None and most else 0.0
            if bw > 0.01:
                sc.rect(lx - bw if i == 0 else rx, y, bw, bh, full if i in big else pale, radius=min(3 * P, bw / 2), role="bar")
            tx = lx - bw - 0.1 - val_w if i == 0 else rx + bw + 0.1
            _value(sc, tx, cy, val_w, c, vz, i in big, "right" if i == 0 else "left")


def _value(sc: Scene, x: float, cy: float, w: float, c: dict, z: float, big: bool, align: str) -> None:
    v = c.get("value")
    _centred(sc, x, cy, w, c["display"], z, bold=big, align=align, color=C["muted"] if v is None else C["down"] if v < 0 else C["ink"], role="value")


def _columns(sc: Scene, measures: list[dict], names: list[str], top: float) -> None:
    """Three or four companies: a column a company, the measures down the side, each row on its own scale."""
    w, h, n, k = sc.w, sc.h, len(measures), len(names)
    lz, vz = _pt(14.5), _pt(14)
    lw = min(max(ms.width(m["name"], lz, True) for m in measures) + 0.2, w * 0.24)
    gap = 0.2
    cw = (w - lw - gap * k) / k
    nz = _size(max(names, key=lambda x: ms.width(x, 15, head=True)), cw, (_pt(18), 14, 13, 12, 11), head=True)
    nh = max(len(ms.wrap(x, nz, cw, head=True)) for x in names) * ms.lh(nz)
    y0 = top + nh + tk.S2
    pitch = min((h - y0) / n, 51 * P * 1.05)
    bh = min(34 * P, pitch - 0.12)
    if bh < ms.lh(vz):
        sc.overflow.append(f"{sc.id}: no room for {n} measures ({pitch:.2f} in each)")
        bh = max(bh, 0.05)
    val_w = max(ms.width(c["display"], vz, True) for m in measures for c in m["cells"]) + 0.12
    for i, name in enumerate(names):
        x = lw + gap + i * (cw + gap)
        t = len(ms.wrap(name, nz, cw, head=True)) * ms.lh(nz)
        # the name in ink with its company's colour under it (two of the four colours are too light for words)
        sc.text(x, top + nh - t, cw, name, nz, max_lines=2, head=True, color=C["ink"], role="name")
        sc.rect(x, top + nh + 0.02, cw, 0.035, _bar_colours(i, k)[0], role="key")
    for j, m in enumerate(measures):
        y = y0 + j * pitch + (pitch - bh) / 2
        cy = y + bh / 2
        if j:
            sc.line(0, y0 + j * pitch, w, y0 + j * pitch, C["line"], 0.5, role="rule")
        _centred(sc, 0, cy, lw, m["name"], lz, bold=True, color=C["ink"], role="measure")
        most = max((abs(c["value"]) for c in m["cells"] if c.get("value") is not None), default=0.0)
        big = _largest(m["cells"])
        for i, c in enumerate(m["cells"]):
            full, pale = _bar_colours(i, k)
            x, v = lw + gap + i * (cw + gap), c.get("value")
            bw = (cw - val_w - 0.08) * max(0.0, float(v)) / most if v is not None and most else 0.0
            if bw > 0.01:
                sc.rect(x, y, bw, bh, full if i in big else pale, radius=min(3 * P, bw / 2), role="bar")
            _value(sc, x + (bw + 0.08 if bw > 0.01 else 0.0), cy, val_w, c, vz, i in big, "left")


# ---------- the covers (theme_engine/files.COVERS) ----------
COVER_MARK_Y = 0.5                   # files.COVER_MARK_Y: the row the known-issues line shares


def _brand_row(sc: Scene, ink: str) -> None:
    from ..layout import brand
    brand.mark(sc, tk.MARGIN, COVER_MARK_Y, 0.42)
    sc.text(tk.MARGIN + brand.mark_width(0.42) + 0.14, COVER_MARK_Y + 0.04, 2.5, "StratLab", _pt(20), head=True, color=ink, role="brand")


def _foot(sc: Scene, foot: str, ink: str, rule: str | None) -> None:
    fy = tk.PAGE_H - tk.MARGIN / 2 - tk.FOOTER
    if rule:
        sc.line(tk.MARGIN, fy, tk.PAGE_W - tk.MARGIN, fy, rule, 0.75, role="rule")
    sc.text(tk.MARGIN, fy + 0.06, tk.CONTENT_W, foot, tk.SMALL, max_lines=1, color=ink, role="footer")


def _block(spec: dict, bid: str) -> dict | None:
    return next((b for s in spec.get("sections") or [] for b in s.get("blocks") or [] if b.get("id") == bid), None)


def ended(paras: list[str]) -> list[str]:
    """rel247 ("... in the year to Mar 2026 Below, ten years of its share price"): each paragraph with its full stop, so another may follow it."""
    return [stopped(p) for p in paras]


def price_line(spec: dict) -> list[tuple[date, float, str]]:
    """(day, close, its printed text) of the deck's own price line, oldest first."""
    out = []
    for p in ((_block(spec, "price_line") or {}).get("meta") or {}).get("line") or []:
        try:
            if p.get("value") is not None:
                out.append((date.fromisoformat(str(p["date"])[:10]), float(p["value"]), str((p.get("cell") or {}).get("text") or "")))
        except (KeyError, TypeError, ValueError):
            continue
    return sorted(out)


def span_words(a: date, b: date) -> str:
    """How long the price line runs, in words ("ten years of its share price")."""
    from ..narrative.text import number_word
    months = round((b - a).days / 30.44)
    if months < 11:
        return "its share price in recent months"
    years = max(1, round(months / 12))
    return ("a year" if years == 1 else f"{number_word(years)} years") + " of its share price"


COVER_POINTS = 20                    # fewer closes than this make no range: the plain cover is drawn
LINE_BASE, YEARS_H, STATS_Y = 5.32, 0.05, 5.78


def company_cover(spec: dict, facts: dict) -> Scene | None:
    pts = price_line(spec)
    if len(pts) < COVER_POINTS or pts[-1][0] <= pts[0][0] or max(p[1] for p in pts) <= 0:
        from .bold_account import years_skyline
        return years_skyline(spec, facts)             # rel247: no price history: a building a year, as tall as the year's sales
    W, M, CW = tk.PAGE_W, tk.MARGIN, tk.CONTENT_W
    sc = Scene(tk.PAGE_W, tk.PAGE_H, kind="page", id="cover", bg=C["dark"])
    stars = [((i * 197) % 1120 * P, (i * 83) % 220 * P, ((i * 7) % 3 * 0.35 + 0.5) * P) for i in range(60)]
    star = blend(C["on_dark"], C["dark"], 0.35)
    # the words first (measured), so the range rises only as high as they leave room for
    words = Scene(tk.PAGE_W, tk.PAGE_H)
    _brand_row(words, C["on_dark"])
    if facts["kicker"]:
        words.text(M, 1.06, CW, facts["kicker"], tk.SMALL, max_lines=1, bold=True, color=C["brand"], role="kicker")
    z = next((x for x in (_pt(54), 42, 38, 34, 30) if ms.fit_lines(facts["name"], x, CW, 1, head=True)[1]), 30)
    t = words.text(M, 1.06 + ms.lh(tk.SMALL) + 0.01, CW, facts["name"], z, max_lines=2, head=True, color=C["on_dark"], role="title")
    y = t.y + t.need_h() + 0.02
    first, last = pts[0], pts[-1]
    peak = max(pts, key=lambda p: p[1])
    from ..files import _sentences
    tail = f"Below, {span_words(first[0], last[0])}."
    paras = ended(_sentences(facts["about"]))
    aw = min(CW, 10.4)
    while True:                               # whole sentences only, as the plain cover: at most three lines
        said = " ".join([*paras, tail])
        az = next((x for x in (_pt(16), 13, 12) if len(ms.wrap(said, x, aw)) <= (2 if x > 12 else 3)), None)
        if az or not paras:
            break
        paras = paras[:-1]
    about = words.text(M, y, aw, said, az or 12, color=C["dark_muted"], role="about")
    days = (last[0] - first[0]).days

    def X(d):
        return (d - first[0]).days / days * W
    pz, dz = _pt(14), float(tk.SMALL)
    lab_h = ms.lh(pz) + ms.lh(dz)
    texts = [i.ink() for i in words.items if getattr(i, "t", "") == "text"]
    hi = peak[1]
    px = X(peak[0])
    pw = max(ms.width(peak[2], pz, True), ms.width(_month(peak[0]), dz)) + 0.02
    plx = min(max(px - pw / 2, M), W - M - pw)
    tall = 265 * P
    while tall > 0.8:                         # the range and its highest label clear of every word above it
        pk = Box(plx, LINE_BASE - tall - 0.12 - lab_h, pw, lab_h)
        if pk.y > COVER_MARK_Y + 0.6 and not any(pk.overlaps(b, 0) for b in (Box(b.x - 0.1, b.y - 0.05, b.w + 0.2, b.h + 0.1) for b in texts)) and all(
                LINE_BASE - v / hi * tall > b.bottom + 0.06 for d, v, _c in pts for b in texts if b.x - 0.1 <= X(d) <= b.right + 0.1):
            break
        tall -= 0.05
    for x, yy, r in stars:
        if not any(b.x - 0.05 < x < b.right + 0.05 and b.y - 0.05 < yy < b.bottom + 0.05 for b in texts + [pk]):
            sc.circle(x, yy, r, star, role="star")
    line = [(X(d), LINE_BASE - v / hi * tall) for d, v, _c in pts]
    for k, c in ((1.0, "far"), (0.72, "mid"), (0.46, "near")):
        sc.poly([(0, LINE_BASE)] + [(x, LINE_BASE - (LINE_BASE - yy) * k) for x, yy in line] + [(W, LINE_BASE)], SHADES[c], role="range")
    for a, b in zip(line, line[1:]):
        sc.line(*a, *b, SHADES["ridge"], 1.75, role="ridge")
    sc.items.extend(words.items)
    sc.overflow.extend(words.overflow)
    sc.cut.extend(words.cut)
    r = 4 * P
    sc.circle(min(max(px, r), W - r), line[pts.index(peak)][1], r, SHADES["gold"], role="peak")
    sc.text(plx, pk.y, pw, peak[2], pz, h=ms.lh(pz), bold=True, align="center", color=C["on_dark"], role="price")
    sc.text(plx, pk.y + ms.lh(pz), pw, _month(peak[0]), dz, h=ms.lh(dz), align="center", color=C["dark_muted"], role="price")
    lx, ly = line[-1]
    if peak is not last:
        sc.circle(min(lx, W - r), ly, r, SHADES["gold"], role="last")
        day = _day(last[0])
        lw = max(ms.width(last[2], pz, True), ms.width(day, dz)) + 0.02
        x0 = W - M - lw
        # under the line where the range is tall enough to hold it, else over the line's own highest point there
        near = [yy for x, yy in line if x >= x0 - 0.1]
        ty = max(near) + 0.12
        if ty + lab_h > LINE_BASE - 0.05:
            ty = min(near) - 0.12 - lab_h
        if Box(x0, ty, lw, lab_h).overlaps(Box(pk.x - 0.1, pk.y, pk.w + 0.2, pk.h + 0.12), 0):
            ty = min(max(near) + 0.05, LINE_BASE - lab_h)
        sc.text(x0, ty, lw, last[2], pz, h=ms.lh(pz), bold=True, align="right", color=C["on_dark"], role="price")
        sc.text(x0, ty + ms.lh(pz), lw, day, dz, h=ms.lh(dz), align="right", color=C["dark_muted"], role="price")
    _years(sc, first[0], last[0], X, LINE_BASE + YEARS_H)
    # the figures, one size for the row, each with what it is under it
    tiles = _tiles(spec, facts)
    n = len(tiles)
    if n:
        step = CW / max(n, 4)
        one = min(_size(v, step - 0.2, (_pt(22), 18, 17, 16, 15, 14, 13, 12), head=True) for v, _l in tiles)
        for i, (v, lab) in enumerate(tiles):
            sc.text(M + i * step, STATS_Y, step - 0.1, v, one, max_lines=1, head=True, color=C["on_dark"], role="number")
            sc.text(M + i * step, STATS_Y + ms.lh(one), step - 0.2, lab, tk.SMALL, max_lines=2, color=C["dark_muted"], role="label")
    _foot(sc, facts["foot"], C["dark_muted"], C["dark_line"])
    return sc


def _years(sc: Scene, a: date, b: date, X, y: float) -> None:
    every = max(1, math.ceil((b.year - a.year) / 6))
    if b.year - a.year < 2:                   # a year or two of closes: its months
        marks = [(date(a.year + (a.month - 1 + k) // 12, (a.month - 1 + k) % 12 + 1, 1), None) for k in range(1, 26, 3)]
        marks = [(d, d.strftime("%b %Y")) for d, _n in marks]
    else:
        marks = [(date(yr, 1, 1), str(yr)) for yr in range(a.year, b.year + 1) if (b.year - yr) % every == 0]
    for d, s in marks:
        x = X(d) if a <= d <= b else -1
        w = ms.width(s, tk.SMALL) + 0.02
        if x - w / 2 > 0.1 and x + w / 2 < tk.PAGE_W - 0.1:
            sc.text(x - w / 2, y, w, s, tk.SMALL, h=ms.lh(tk.SMALL), align="center", color=C["dark_muted"], role="tick")


def _month(d: date) -> str:
    return d.strftime("%B %Y")


def _day(d: date) -> str:
    return f"{d.day} {d.strftime('%B %Y')}"


def _tiles(spec: dict, facts: dict) -> list[tuple[str, str]]:
    """(figure, what it is) of the cover's tiles, the span a growth is over after its name ("Sales growth, a year over five years")."""
    subs = {}
    sec = next((s for s in spec.get("sections") or [] if s.get("id") == "cover"), {})
    for b in sec.get("blocks") or []:
        for t in (b.get("meta") or {}).get("tiles") or [] if b.get("kind") == "kpi_tiles" else []:
            sub = "".join(str(x.get("text") or "") for x in t.get("sub") or [])
            if sub.startswith("a year over"):
                subs[str(t.get("label") or "")] = sub
    return [(v, f"{lab}, {subs[lab]}" if lab in subs else lab) for lab, v in facts["tiles"]]


def leads_of(spec: dict) -> dict[str, list[str]]:
    """What each company has the largest figure of among the three the cover names (market value, sales, profit), from the document's own
    face-to-face measures: {symbol: ["cap", "sales"]}; {} without them."""
    ms_ = {m.get("key"): m for m in ((_block(spec, "face") or {}).get("meta") or {}).get("measures") or []}
    out: dict[str, list[str]] = {}
    for k in ("cap", "sales", "profit"):
        cells = {s: c for s, c in ((ms_.get(k) or {}).get("cells") or {}).items() if isinstance(c.get("value"), (int, float))}
        if len(cells) < len((ms_.get(k) or {}).get("cells") or {}) or len(cells) < 2:
            continue                          # a company without the figure: which is larger is not said
        best = max(cells.values(), key=lambda c: c["value"])
        top = [s for s, c in cells.items() if c.get("text") == best.get("text")]
        for s in cells:
            out.setdefault(s, [])
        if len(top) == 1:
            out[top[0]].append(k)
    return out


def _sales_and_profit(spec: dict, sym: str, lender: bool) -> list[str]:
    """Three or four companies: a panel's foot has the company's sales and profit, as the face-to-face page prints them."""
    ms_ = {m.get("key"): m for m in ((_block(spec, "face") or {}).get("meta") or {}).get("measures") or []}
    got = [(lab, ((ms_.get(k) or {}).get("cells") or {}).get(sym) or {}) for k, lab in (("sales", "Revenue" if lender else "Sales"), ("profit", "Net profit"))]
    return [f"{lab} {c['text']}" for lab, c in got if isinstance(c.get("value"), (int, float))]


def lead_words(name: str, keys: list[str], lender: bool = False) -> str:
    """"ITC sells more and earns more profit.", of two companies."""
    word = {"cap": "is worth more", "sales": "has more revenue" if lender else "sells more", "profit": "earns more profit"}
    got = [word[k] for k in keys]
    if not got:
        return ""
    return f"{name} " + (got[0] if len(got) == 1 else ", ".join(got[:-1]) + " and " + got[-1]) + "."


def split_cover(spec: dict, facts: dict) -> Scene | None:
    head = spec.get("header") or {}
    syms = list(head.get("symbols") or [])
    tiles = ((_block(spec, "cover_tiles") or {}).get("meta") or {}).get("tiles") or []
    n = len(syms)
    by_ci = {t.get("ci"): t for t in tiles}
    if not 2 <= n <= 4 or not tiles:
        return None
    names = {i: str(by_ci[i].get("label")) for i in by_ci}
    from ..narrative.text import short_name
    for i, s in enumerate(syms):
        names.setdefault(i, short_name((head.get("names") or {}).get(s) or s))
    W, H, M = tk.PAGE_W, tk.PAGE_H, tk.MARGIN
    sc = Scene(W, H, kind="page", id="cover", bg=C["dark"])
    lean = (160 if n == 2 else 90 if n == 3 else 64) * P
    tops = [W * 640 / 1120] if n == 2 else [W * (i + 1) / n + lean / 2 for i in range(n - 1)]
    edges = [(0.0, 0.0)] + [(t, t - lean) for t in tops] + [(W, W)]          # (x at the top, x at the foot) of each edge

    def edge(k, y):
        a, b = edges[k]
        return a + (b - a) * y / H
    fills = [SHADES[PANELS[i]] for i in range(n)]
    for i in range(n):
        (a, a2), (b, b2) = edges[i], edges[i + 1]
        over = 0.02 if i else 0.0             # a hair over its neighbour, so no line of the page shows between two panels
        sc.poly([(a - over, 0), (b, 0), (b2, H), (a2 - over, H)], fills[i], role="panel")
    _brand_row(sc, WHITE)
    if facts["kicker"]:
        sc.text(M, 1.06, 6.0, facts["kicker"], tk.SMALL, max_lines=1, bold=True, color=C["on_dark"], role="kicker")
    # each panel's own room for words at a height: clear of both its slanted edges, and of the page's margins
    pad = 0.24

    def room(i, y0, y1):
        lo = M if i == 0 else max(edge(i, y0), edge(i, y1)) + pad
        up = W - M if i == n - 1 else min(edge(i + 1, y0), edge(i + 1, y1)) - pad
        return lo, up - lo
    ny, nmax = 1.3, 1.3
    sizes = (_pt(44), 34, 30, 27, 24, 22, 20, 18, 16, 14)
    one = min(next((z for z in sizes if ms.fit_lines(names[i], z, room(i, ny, ny + nmax)[1], 1 if n == 2 and z > 30 else 2 if z > 18 else 3, head=True)[1]
                    and len(ms.wrap(names[i], z, room(i, ny, ny + nmax)[1], head=True)) * ms.lh(z) <= nmax), 14) for i in range(n))
    cy, r_most = 372 * P, (128 if n == 2 else 104 if n == 3 else 84) * P
    vals = {i: (t.get("value") or {}).get("value") for i, t in by_ci.items()}
    top = max((float(v) for v in vals.values() if isinstance(v, (int, float))), default=0.0)
    texts = {i: str((by_ci[i].get("value") or {}).get("text") or "") if i in by_ci else "" for i in range(n)}

    def centre(i):
        """(the circle's middle, the width its words may take) in panel i."""
        x, rw = room(i, cy - 0.35, cy + 0.35)
        cx = (290 if i == 0 else 830) * P if n == 2 else x + rw / 2
        return cx, 2 * min(cx - x, x + rw - cx)
    vz = min(_size(t, min(centre(i)[1], 2 * r_most) if n == 2 else centre(i)[1], (_pt(32), 24, 22, 20, 18, 16, 14, 12), head=True)
             for i, t in texts.items() if t)
    lead = leads_of(spec)
    lender = any(str(f) in ("banks", "nbfc", "insurance", "life_insurance", "mortgage_insurance") for f in (head.get("families") or {}).values())
    ly = 6.04
    if n == 2:
        lines = {i: [lead_words(names[i], lead.get(s) or [], lender)] for i, s in enumerate(syms)}
        for i in (0, 1):
            if lead and len(lead.get(syms[1 - i]) or []) == 3:
                lines[i] = [f"{names[i]} is smaller on all three."]
    else:
        lines = {i: _sales_and_profit(spec, s, lender) for i, s in enumerate(syms)}
    lz = min([next((z for z in (_pt(17), 13, 12, 11) if ms.text_height(x, z, room(i, ly, ly + 0.45)[1], True) <= 0.5), 11)
              for i, x in lines.items() if any(x)] or [11])
    for i in range(n):
        al = "right" if n == 2 and i == 1 else "left"
        x, rw = room(i, ny, ny + nmax)
        sc.text(x, ny, rw, names[i], one, max_lines=3, head=True, align=al, color=WHITE, role="title")
        v = vals.get(i)
        cx, bw = centre(i)
        soft = blend(WHITE, fills[i], 0.12)
        if isinstance(v, (int, float)) and v > 0 and top > 0:
            sc.circle(cx, cy, max(0.12, r_most * math.sqrt(v / top)), soft, role="worth")
        note = blend(WHITE, fills[i], 0.8)
        sc.text(cx - bw / 2, cy + 0.13 - ms.lh(vz), bw, texts[i] or "No market value stored", vz if texts[i] else tk.SMALL, max_lines=1, head=bool(texts[i]),
                align="center", color=WHITE, role="number" if texts[i] else "note")
        if texts[i]:
            sc.text(cx - bw / 2, cy + 0.12, bw, "market value", _pt(13.5) if n == 2 else tk.SMALL, max_lines=1, align="center", color=note, role="inside")
        if any(lines[i]):
            x, rw = room(i, ly, ly + 0.45)
            sc.text(x, ly, rw, "", lz, paras=lines[i], bold=True, align=al, color=WHITE, role="lead")
    _foot(sc, facts["foot"], blend(WHITE, fills[0], 0.8), None)
    return sc
