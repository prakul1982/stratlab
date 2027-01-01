"""deck241: the theme deck's large pictures (the owner's approved slides 26 to 32) and the industry guide's (38, 39), one drawing a slide:

- value_map (27): every company's market value as a box, the boxes grouped by part;
- profit_pool (28): a block a part, as wide as its sales and as tall as what it keeps of them, so its area is its operating profit;
- year_bubbles (29): every company by its share price's past year, the index as a dashed line;
- part_share (30): how much of a part its largest company sells, beside its companies' figures;
- price_profit (31): one company's share price over its net profit, on the same years;
- parts_flow (32): the theme's sales run out to its parts, a band as thick as the part's sales;
- hundred_note (38): a note of 100 cut into running costs, wear, interest and tax, and the profit kept;
- year_dial (39): the four quarters' shares of a year's sales as a dial;
- skyline (26): the cover, a building a company, a street a part (a drawing for files.register_cover, not a block).

They are drawn in the documents (PDF and PPTX) only: the web page keeps its own blocks. Every figure printed is the display string it was
given (the model's), never formatted here. Sizes: the approved pictures are 1120 x 630 px for a 13.333 x 7.5 in page, so 1 px is
0.0119 in; no text is under 11 pt. In a narrow box (viz/base.NARROW) each is drawn as plain rows, one an item, every figure kept."""
from __future__ import annotations

import math
from typing import Any

from ..layout import measure as ms
from ..layout import tokens as tk
from ..layout.grid import Box
from ..layout.scene import Scene
from .base import drop, frame, names_note, narrow, note
from .mix import text_on
from ...what_it_does import credit_words

PIC = tk.T["picture"]
RAMP = PIC["ramp"]
U = tk.PAGE_W / 1120.0             # an approved picture's pixel, in inches
SMALL, BODY, HEAD = float(tk.SMALL), float(tk.BODY), float(tk.HEADING)


def blend(a: str, b: str, t: float) -> str:
    """The colour t of the way from a to b (the scenes have no transparency)."""
    ca, cb = [int(a[i:i + 2], 16) for i in (0, 2, 4)], [int(b[i:i + 2], 16) for i in (0, 2, 4)]
    return "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(ca, cb))


def ramp(i: int) -> str:
    return RAMP[min(max(i, 0), len(RAMP) - 1)]


def val(x: Any) -> float | None:
    v = x.get("value") if isinstance(x, dict) else x
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def said(x: Any) -> str:
    """The words of a cell, or a plain string."""
    if isinstance(x, dict):
        return str(x.get("text") or x.get("display") or "")
    return "" if x is None else str(x)


def a_share(x: Any) -> str:
    """A share's words, or none where it prints as nothing (ov r1: Winsome Breweries, "₹0.7 cr of sales, 0.0% of the part's")."""
    return "" if said(x) in ("0.0%", "0%") else said(x)


HOW = {"value_map": "A box is a company, as large as its market value, inside its part's box.",
       "profit_pool": "A block is a part: as wide as its sales, as tall as what it keeps of them, so its area is its operating profit.",
       "year_bubbles": "A circle is a company, as large as its market value, placed by its return over the past year.",
       "part_share": "The circle is the largest company's share of the sales of the companies in the part, counted whole; a row is a company.",
       "price_profit": "The line is the share price; under it, a column is a year's net profit.",
       "parts_flow": "A band is a part, as thick as the sales of the companies in it, counted whole.",
       "hundred_note": "The note is what customers pay; a cut is as wide as the cost it goes on.",
       "year_dial": "A quarter's slice is as large as its share of a year's sales.",
       # rel247: the company deck's (viz/bold_account)
       "parts_map": "A tile is as large as its part of the whole; the largest is in orange.",
       "coins_over": "A coin is one in a hundred of the year's sales; the ringed ones are spent beyond them.",
       "ground": "A step is a year's sales; under it, the year's profit stands on the ground and a loss hangs below it.",
       "tracks": "A row is a measure: the company's mark and its peers' on one line, nil marked.",
       "cash_flow": "A band is as thick as the cash it carries.",
       "towers": "A floor is as tall as its amount; the two towers are as tall as each other.",
       "day_squares": "A square is a day.",
       "seats": "A share is drawn as a hundred seats, that many of them filled.",
       "hundred_shares": "A square is one part in a hundred.",
       "dated_line": "A mark on the line is the day a filing was made."}


def opened(kind: str, w: float, h: float, title: str, how: str, vid: str, lead: str) -> tuple[Scene, Box]:
    """The scene and the box under its opening line: the picture's own sentence (muted, 12 pt), else its title."""
    sc, box = frame(kind, w, h, "" if lead else title, how or HOW[kind], vid)
    sc.title = title
    if lead:
        t = sc.text(0, 0, w, lead, BODY, color=tk.C["muted"], role="note")
        box = Box(0, t.need_h() + tk.S2, w, max(0.0, h - t.need_h() - tk.S2))
    return sc, box


def put(sc: Scene, x: float, y: float, text: str, size: float, *, color: str = tk.C["ink"], bold=False, head=False, align="left", role="label",
        w: float | None = None):
    """One line of text at (x, y-top), as wide as it needs, x its left, middle or right."""
    w = ms.width(text, size, bold, head) + 0.02 if w is None else w
    x0 = x if align == "left" else x - w if align == "right" else x - w / 2
    return sc.text(x0, y, w, text, size, color=color, bold=bold, head=head, align=align, role=role)


def fits(text: str, w: float, h: float, sizes, bold=True, head=False, lines: int = 3) -> tuple[float, list[str]] | None:
    """The largest of `sizes` at which `text` stands whole in w x h, on `lines` lines at most: (size, its lines); None when none does."""
    for z in sizes:
        if ms.cut_words(text, z, w, bold, head) or ms.breaks_words(text, z, w, bold, head):
            continue
        ls = ms.wrap(text, z, w, bold, head)
        if len(ls) <= lines and len(ls) * ms.lh(z) <= h + 1e-6:
            return z, ls
    return None


def rows_only(sc: Scene, box: Box, rows: list[tuple[str, str]]) -> Scene:
    """A narrow box: a row an item, its name and its figures under one another, whole."""
    y = box.y
    for name, figs in rows:
        nw = box.w * 0.52
        a = sc.text(box.x, y, nw, name, SMALL, bold=True, color=tk.C["ink2"], role="row")
        b = sc.text(box.x + nw + tk.S2, y, box.w - nw - tk.S2, figs, SMALL, align="right", role="row")
        y += max(a.need_h(), b.need_h()) + 0.03
    if y > sc.h + 0.03 + 1e-6:
        sc.overflow.append(f"{sc.id}: {len(rows)} rows need {y:.2f} in, there are {sc.h:.2f}")
    return sc


def squarify(items: list[dict], x: float, y: float, w: float, h: float) -> list[tuple[dict, Box]]:
    """Boxes for `items` ({"v"}), the largest first, each as near a square as they can be (the approved treemap's own layout)."""
    a = sorted((i for i in items if i["v"] > 0), key=lambda i: -i["v"])
    total = sum(i["v"] for i in a)
    if not a or w <= 0 or h <= 0:
        return []
    k = w * h / total
    area = [i["v"] * k for i in a]
    out: list[tuple[dict, Box]] = []

    def worst(r, s):
        t = sum(r)
        return max(max(s * s * q / (t * t), t * t / (s * s * q)) for q in r)
    at = 0
    while at < len(a):
        s = min(w, h)
        row = [area[at]]
        while at + len(row) < len(a) and worst(row + [area[at + len(row)]], s) <= worst(row, s):
            row.append(area[at + len(row)])
        t = sum(row)
        if w >= h:
            rw, yy = t / h, y
            for n, q in enumerate(row):
                out.append((a[at + n], Box(x, yy, rw, q / rw)))
                yy += q / rw
            x, w = x + rw, w - rw
        else:
            rh, xx = t / w, x
            for n, q in enumerate(row):
                out.append((a[at + n], Box(xx, y, q / rh, rh)))
                xx += q / rh
            y, h = y + rh, h - rh
        at += len(row)
    return out


# ---------- 27: where the value sits ----------
TILE_LEAST = 0.0035        # in2: a company's box under this is folded into its part's last box, when more than TILE_MANY are drawn
TILE_MANY = 150


def value_map(groups: list[dict], *, w: float, h: float, title: str = "", how: str = "", vid: str = "value_map", lead: str = "") -> Scene:
    """groups: [{"name", "share" (display), "value", "items": [{"name", "value", "display"}]}], a part each; a company or a part with no
    market value is dropped and named."""
    sc, box = opened("value_map", w, h, title, how, vid, lead)
    shown = []
    for g in groups:
        its = []
        for i in g.get("items") or []:
            v = val(i.get("value"))
            if v is None or v <= 0:
                drop(sc, said(i.get("name")), "no market value")
            else:
                its.append({"v": v, "name": said(i.get("name")), "display": said(i.get("display")) or said(i.get("value"))})
        if its:
            shown.append({"v": sum(i["v"] for i in its), "name": said(g.get("name")), "share": a_share(g.get("share")), "tiny": said(g.get("share")) in ("0.0%", "0%"), "items": its})
    if not shown:
        return sc
    if narrow(w):
        box = note(sc, box, names_note("No market value", [d.member for d in sc.dropped]))
        return rows_only(sc, box, [(g["name"], f"{len(g['items'])}: " + ", ".join(i["name"] for i in g["items"][:3])
                                    + (f" {g['share']}" if g["share"] else "")) for g in sorted(shown, key=lambda g: -g["v"])])
    line = names_note("No market value", [d.member for d in sc.dropped])
    many = sum(len(g["items"]) for g in shown) > TILE_MANY
    small = 0
    named_, bare = [], []                                      # the companies whose name is in their box, and those whose name is not
    said_: set[int] = set()                                    # the parts whose name and share are on the map
    inner = box.h - 2 * ms.lh(SMALL) - tk.S1                   # two lines under the map: what is too small for its words
    for gi, (g, b) in enumerate(squarify(shown, box.x, box.y, box.w, inner)):
        fill = ramp(gi)
        ink = text_on(fill)
        gap = 1.5 * U
        sc.rect(b.x + gap, b.y + gap, max(b.w - 2 * gap, 0.01), max(b.h - 2 * gap, 0.01), fill, radius=0.045, role="block",
                tip=f"{g['name']} {g['share']}".strip())
        hd = 0.0
        room = b.w - 0.26
        shw = ms.width(g["share"], SMALL) + 0.12 if g["share"] else 0.0
        if b.h > 0.72 and b.w > 0.8:
            beside = fits(g["name"], room - shw, 2 * ms.lh(13), (13.0, 12.0, SMALL), lines=1) or (fits(g["name"], room - shw, 2 * ms.lh(13),
                                                                                                         (12.0, SMALL), lines=2) if b.h > 1.0 else None)
            named = beside or fits(g["name"], room, 2 * ms.lh(SMALL), (SMALL,), lines=2 if b.h > 1.0 else 1)
            if named:
                z, ls = named
                hd = len(ls) * ms.lh(z) + 0.09
                sc.text(b.x + 0.13, b.y + 0.07, room - shw if beside else room, g["name"], z, bold=True, color=ink, role="part")
                if g["share"] and beside:
                    said_.add(gi)
                    put(sc, b.right - 0.13, b.y + 0.07, g["share"], SMALL, color=ink, align="right", role="value")
        its = g["items"]
        ib = Box(b.x + 4 * U, b.y + 4 * U + hd, b.w - 8 * U, b.h - 8 * U - hd)
        if ib.w <= 0.02 or ib.h <= 0.02:
            small += len(its)
            continue
        if many:                                               # hundreds of companies: the smallest of a part share its last box
            k = ib.w * ib.h / sum(i["v"] for i in its)
            tiny = [i for i in its if i["v"] * k < TILE_LEAST]
            if len(tiny) > 1:
                its = [i for i in its if i not in tiny] + [{"v": sum(i["v"] for i in tiny), "name": "", "display": ""}]
                small += len(tiny) - 1
        cell, edge = blend(fill, ink, 0.1 if ink == tk.C["white"] else 0.05), blend(fill, ink, 0.3)
        for it, q in squarify(its, ib.x, ib.y, ib.w, ib.h):
            sc.rect(q.x + U, q.y + U, max(q.w - 2 * U, 0.004), max(q.h - 2 * U, 0.004), cell, stroke=edge, stroke_w=0.5, role="cell",
                    tip=f"{it['name']} {it['display']}".strip())
            pad = 0.1 if q.w > 1.1 else 0.06
            tw = q.w - 1.6 * pad
            got = None
            if it["name"] and tw > 0.3:
                serif = q.w > 190 * U and q.h > 90 * U
                got = (fits(it["name"], tw, q.h - 0.46, (17.0, 15.0), head=True, bold=False) if serif else None)
                got = got and (*got, True) or None
                if got is None:
                    f = fits(it["name"], tw, q.h - 0.12, (12.5, SMALL) if q.w > 110 * U and q.h > 50 * U else (SMALL,), lines=4)
                    got = (*f, False) if f else None
            if got is None:
                small += 1
                bare += [it] if it["name"] else []
                continue
            named_.append(it["v"])
            z, ls, serif = got
            sc.text(q.x + pad, q.y + 0.06, tw, it["name"], z, bold=not serif, head=serif, color=ink, role="named")
            y2 = q.y + 0.06 + len(ls) * ms.lh(z) + 0.02
            vz = 12.0 if serif else SMALL
            if it["display"] and y2 + ms.lh(vz) <= q.bottom - 0.04 and ms.width(it["display"], vz) <= tw:
                put(sc, q.x + pad, y2, it["display"], vz, color=ink, role="value")
    order = sorted(shown, key=lambda g: -g["v"])
    # ov r1 (US Space and satellites: "Satellite imagery and data providers 1.2%, Space components and defense electronics."): among shares, a
    # part too small to print one says so
    rest = [f"{g['name']} {g['share'] or ('under 0.1%' if g['tiny'] else '')}".strip() for i, g in enumerate(order) if i not in said_]
    tail = "A box too small for a name is in the list of every company at the back." if small else ""
    words = (("The other parts" if said_ else "The parts") + ", the largest first: " + ", ".join(rest) + ". " if rest else "") + line
    # round 42 (IN Non-bank lenders: the third largest company, ₹1.50 lakh cr, in a large box with no name, its long word wider than the box, beside named
    # ones a third its size): a company larger than half of the named ones is named under the map
    wide = sorted((i for i in bare if named_ and i["v"] > sorted(named_)[len(named_) // 2]), key=lambda i: -i["v"])[:3]
    long_ = ("Too narrow for its name: " if len(wide) == 1 else "Too narrow for their names: ") + ", ".join(f"{i['name']} {i['display']}".strip() for i in wide) + "." if wide else ""
    room = 2 * ms.lh(SMALL)
    for t in (" ".join(x for x in w3 if x).strip() for w3 in ((words.strip(), long_, tail), (words.strip(), long_), (words.strip(), tail), (long_, tail), (words.strip(),), (tail,))):
        if t and ms.text_height([t], SMALL, box.w) <= room + 1e-6:
            sc.text(box.x, box.bottom - room, box.w, t, SMALL, color=tk.C["muted"], role="note")
            break
    return sc


# ---------- 28: who makes the profit ----------
def profit_pool(parts: list[dict], *, w: float, h: float, title: str = "", how: str = "", vid: str = "profit_pool", lead: str = "",
                foot: str = "", axis: str = "Kept from each sale") -> Scene:
    """parts: [{"name", "sales", "margin", "profit", "share"}], each {"value", "text"}: a block a part, the most profit first. A part with
    no operating profit is dropped and named."""
    sc, box = opened("profit_pool", w, h, title, how, vid, lead)
    ps = []
    for p in parts:
        s, m, e = val(p.get("sales")), val(p.get("margin")), val(p.get("profit"))
        if not s or s <= 0 or m is None or e is None or e <= 0:
            drop(sc, said(p.get("name")), "no operating profit" if e is not None else "no figure")
        else:
            ps.append({"s": s, "m": m, "e": e, **p, "name": said(p.get("name"))})
    ps.sort(key=lambda p: -p["e"])
    gone = [f"{said(p.get('name'))} {said(p.get('profit'))}".strip() for p in parts if said(p.get("name")) in {d.member for d in sc.dropped}]
    if gone:
        box = note(sc, box, "Not drawn, no operating profit: " + ", ".join(gone) + ". Each share is of the parts drawn.")   # ov r1: 94.9% beside two parts with losses
    if not ps:
        return sc
    if narrow(w):
        return rows_only(sc, box, [(p["name"], f"{said(p['profit'])}, {said(p['share'])} of all; keeps {said(p['margin'])} of {said(p['sales'])}")
                                   for p in ps])
    lab = ms.lh(SMALL)
    if foot:
        sc.text(box.x, box.bottom - ms.text_height([foot], SMALL, box.w), box.w, foot, SMALL, color=tk.C["muted"], role="note")
        box = box.top(box.h - ms.text_height([foot], SMALL, box.w) - tk.S1)
    top = max(p["m"] for p in ps)
    step = 10 if top > 20 else 5 if top > 8 else 2 if top > 3 else 1
    hi = max(step, math.ceil(top / step - 1e-9) * step)
    while hi / step > 8:
        step *= 2
        hi = math.ceil(top / step - 1e-9) * step
    x0 = box.x + 42 * U
    x1 = box.right
    ytop = box.y + lab + 0.12
    W = sum(p["s"] for p in ps)
    wide = [max(p["s"] / W * (x1 - x0), 0.0) for p in ps]

    def words_of(p, pw, y0):
        """A block's words: (name's size and lines, amount's size, small lines, height, whether they stand inside), or None with no room for
        them inside the block or over it."""
        mw = pw - 0.26
        words = [f"{said(p['share'])} of all", f"keeps {said(p['margin'])}"]
        if pw < 85 * U or any(ms.width(q, SMALL) > mw for q in words):
            return None
        fit = fits(p["name"], mw, 3 * ms.lh(12), (12.0, SMALL), lines=3)
        if not fit:
            return None
        z, ls = fit
        big = pw > 180 * U
        amt = next((q for q in ((22, 20, 18, 16, 14, 12) if big else (15, 14, 12, 11)) if ms.width(said(p["profit"]), q, head=True) <= mw), 11)
        tall = p["m"] / hi * (y0 - ytop)

        def need():
            return 0.12 + len(ls) * ms.lh(z) + 0.06 + ms.lh(amt) + len(words) * lab + 0.06
        if tall < need() and ms.width(", ".join(words), SMALL) <= mw:       # a low, wide block: the two small lines are one
            words = [", ".join(words)]
            if big:
                full = amt
                amt = next((q for q in (22, 20, 18, 16) if q <= full and need() - ms.lh(full) + ms.lh(q) <= tall), full)
        inside = tall >= need()
        if not inside and y0 - tall - (need() - 0.1) < ytop - lab - 0.05:
            return None
        return z, ls, amt, words, need(), inside
    # the blocks too narrow for their own words, or with no room for them, are said, with every figure, in lines under the axis
    small: list[dict] = []
    while True:
        keyed = [f"{p['name']}: {said(p['profit'])}, {said(p['share'])} of all; keeps {said(p['margin'])} of its {said(p['sales'])} of sales" for p in small]
        # ov r1 (round 33, Capital goods: "The narrow blocks", one of them wider than the first): a block may be wide and low
        key = ("The blocks with no name on them, from the left: " if len(small) > 1 else "The block with no name on it: ") + ". ".join(keyed) + "." if small else ""
        key_h = ms.text_height([key], SMALL, box.w) + tk.S1 if key else 0.0
        y0 = box.bottom - key_h - 2 * lab - 0.12
        put_in = {id(p): words_of(p, pw, y0) for p, pw in zip(ps, wide)}
        more = [p for p in ps if put_in[id(p)] is None or any(p is q for q in small)]
        if len(more) == len(small) or y0 - ytop < 1.2:
            break
        small = more
    if y0 - ytop < 1.2:
        sc.overflow.append(f"{sc.id}: {y0 - ytop:.2f} in for the blocks")
        return sc

    def Y(v):
        return y0 - v / hi * (y0 - ytop)
    v = 0
    while v <= hi + 1e-9:
        sc.line(x0, Y(v), x1, Y(v), tk.C["line2"] if v else tk.C["ink2"], 0.75, role="grid" if v else "zero")
        put(sc, x0 - 0.1, Y(v) - lab / 2, f"{v:g}%", SMALL, color=tk.C["muted"], align="right", role="tick")
        v += step
    put(sc, box.x, box.y, axis, SMALL, color=tk.C["muted"], role="axis")
    x = x0
    at_small = {id(p) for p in small}
    for i, (p, pw) in enumerate(zip(ps, wide)):
        t = Y(p["m"])
        fill = ramp(i)
        ink = text_on(fill)
        edge = min(U, pw / 4)
        bw = max(pw - 2 * edge, 0.01)
        sc.rect(min(x + edge, x1 - bw), t, bw, y0 - t, fill, radius=min(0.035, bw / 3), role="block", tip=f"{p['name']} {said(p['profit'])}")
        if id(p) not in at_small:
            z, ls, amt, words, need, inside = put_in[id(p)]
            mw, nh = pw - 0.26, len(ls) * ms.lh(z)
            yy = t + 0.1 if inside else t - (need - 0.1)
            tc = ink if inside else tk.C["ink"]
            if not inside:                                      # no line of the scale runs through the words over a block
                tw = max([ms.width(l, z, bold=True) for l in ls] + [ms.width(said(p["profit"]), amt, head=True)] + [ms.width(s, SMALL) for s in words])
                sc.rect(x + 0.09, yy - 0.02, min(tw + 0.08, pw - 0.1), min(need - 0.1, t - yy - 0.01), tk.C["paper"], role="behind")
            sc.text(x + 0.13, yy, mw, p["name"], z, bold=True, color=tc, role="part")
            yy += nh + 0.05
            put(sc, x + 0.13, yy, said(p["profit"]), amt, head=True, color=tc, role="amount")
            yy += ms.lh(amt)
            for s in words:
                sc.text(x + 0.13, yy, mw, s, SMALL, color=tc, role="share")
                yy += lab
            s = said(p["sales"])
            if ms.width(s, SMALL) <= pw - 0.04:
                put(sc, x + pw / 2, y0 + 0.06, s, SMALL, color=tk.C["muted"], align="center", role="value")
        x += pw
    put(sc, x0, y0 + 0.06 + lab, "Sales in the latest year", SMALL, color=tk.C["muted"], role="axis")
    if key:
        sc.text(box.x, box.bottom - key_h + tk.S1, box.w, key, SMALL, color=tk.C["ink2"], role="note")
    return sc


# ---------- 29: the past year ----------
YEAR_LO, YEAR_HI = -50.0, 150.0        # the axis: a company past either end stands at it


def year_bubbles(items: list[dict], *, w: float, h: float, title: str = "", how: str = "", vid: str = "year_bubbles", lead: str = "",
                 bench: dict | None = None, bench_name: str = "") -> Scene:
    """items: [{"name", "value" (the past year, %), "display", "size" (market value)}]; `bench` {"value", "text"}: the index's past year."""
    sc, box = opened("year_bubbles", w, h, title, how, vid, lead)
    ms_ = []
    for i in items:
        v, s = val(i.get("value")), val(i.get("size"))
        if v is None or not s or s <= 0:
            drop(sc, said(i.get("name")), "no price a year ago" if v is None else "no market value")
        else:
            ms_.append({"v": v, "s": s, "name": said(i.get("name")), "display": said(i.get("display")) or said(i.get("value"))})
    b = val(bench)
    if not ms_ or b is None:
        if not ms_:
            return sc
        b = 0.0
    if narrow(w):
        box = note(sc, box, names_note("No figure", [d.member for d in sc.dropped]))
        top = sorted(ms_, key=lambda c: -c["s"])
        room = max(1, int(box.h / (2 * ms.lh(SMALL) + 0.03)) - 1)
        return rows_only(sc, box, [(bench_name or "The index", said(bench))] + [(c["name"], c["display"]) for c in top[:room]])
    gone = names_note("No price a year ago", [d.member for d in sc.dropped if d.why.startswith("no price")])
    if gone:
        box = note(sc, box, gone)
    lab = ms.lh(SMALL)
    top, base = box.y + lab + 0.06, box.bottom - lab - 0.08
    xl, xr = box.x + 22 * U, box.right - 2 * U

    def X(v):
        return xl + (min(YEAR_HI, max(YEAR_LO, v)) - YEAR_LO) / (YEAR_HI - YEAR_LO) * (xr - xl)
    call = lab + 0.12                      # a row kept under the circles for the two called out
    mid, half = (top + base - call) / 2, (base - call - top) / 2
    ms_.sort(key=lambda c: (-c["s"], c["name"]))
    big = max(c["s"] for c in ms_)
    k = min(62 * U, half * 0.55)
    placed: list[dict] = []
    for _try in range(14):
        placed, ok = [], True
        for c in ms_:
            r = max(4.5 * U if len(ms_) <= 120 else 3 * U, k * math.sqrt(c["s"] / big))
            x = min(max(X(c["v"]), box.x + r), box.right - r)
            y = None
            d = 0.0
            while d <= half - r + 1e-9 and y is None:
                for s in (-1, 1):
                    yy = mid + s * d
                    if all(math.hypot(q["x"] - x, q["y"] - yy) > q["r"] + r + 0.02 for q in placed):
                        y = yy
                        break
                d += 0.025
            if y is None:
                ok = False
                break
            placed.append({**c, "x": x, "y": y, "r": r})
        if ok:
            break
        k *= 0.86
    if not ok:
        sc.overflow.append(f"{sc.id}: {len(ms_)} circles do not stand apart")
    for v in range(int(YEAR_LO), int(YEAR_HI) + 1, 50):
        sc.line(X(v), top, X(v), base, tk.C["line2"], 0.75, role="grid")
        end = v == YEAR_HI
        t = "+150% or more" if end else f"{'+' if v > 0 else tk_minus(v)}{abs(v)}%" + (" or less" if v == YEAR_LO else "")
        put(sc, box.right if end else max(X(v), box.x + ms.width(t, SMALL) / 2 + 0.02) if v == YEAR_LO else X(v), base + 0.06, t, SMALL,
            color=tk.C["muted"], align="right" if end else "center", role="tick")
    if bench is not None and val(bench) is not None:
        sc.line(X(b), top - 0.1, X(b), base, tk.C["accent"], 1.3, dash=[0.06, 0.05], role="bench")
        t = f"{bench_name} {said(bench)}".strip()
        right = X(b) - 0.1 - ms.width(t, SMALL, True) < box.x
        put(sc, X(b) + (0.1 if right else -0.1), top - lab - 0.02, t, SMALL, bold=True, color=tk.C["accent"], align="left" if right else "right",
            role="bench_name")
    for q in placed:
        beat = q["v"] > b
        fill = tk.C["bar"] if beat else PIC["behind"]
        sc.circle(q["x"], q["y"], q["r"], fill, role="dot", tip=f"{q['name']} {q['display']}")
        q["named"] = False
        side = q["r"] * 1.72
        got = fits(q["name"], side, q["r"] * 1.35, (12.0, SMALL), lines=3)          # its whole name, or none
        if got is None:
            continue
        z, ls = got
        withv = (len(ls) + 1) * ms.lh(z) <= q["r"] * 1.45
        hh = (len(ls) + (1 if withv else 0)) * ms.lh(z)
        sc.text(q["x"] - side / 2, q["y"] - hh / 2, side, q["name"], z, bold=True, color=text_on(fill), align="center", role="inside")
        if withv:
            sc.text(q["x"] - side / 2, q["y"] - hh / 2 + len(ls) * ms.lh(z), side, q["display"], SMALL, color=text_on(fill), align="center",
                    role="inside")
        q["named"] = True
    # the best and the worst, called out under the circles when their own circle is too small for a name
    ends = [max(placed, key=lambda q: q["v"]), min(placed, key=lambda q: q["v"])] if placed else []
    spans: list[tuple[float, float]] = []
    for q in ends:
        if q["named"]:
            continue
        t = f"{q['name']} {q['display']}"
        tw = ms.width(t, 11.5, True) + 0.02
        x = min(max(q["x"] - 0.07, box.x), box.right - tw)
        if any(x < b1 + 0.1 and a1 < x + tw + 0.1 for a1, b1 in spans):
            continue
        spans.append((x, x + tw))
        clear = all(p is q or not (p["x"] - p["r"] - 0.02 < q["x"] < p["x"] + p["r"] + 0.02 and p["y"] > q["y"]) for p in placed)
        ty = base - call + 0.06
        if clear:
            sc.line(q["x"], q["y"] + q["r"] + 0.03, q["x"], ty - 0.01, tk.C["muted"], 0.6, role="call")
        sc.text(x, ty, tw, t, 11.5, bold=True, role="called")
    return sc


def tk_minus(v: float) -> str:
    return "−" if v < 0 else ""


# ---------- 30: one part ----------
KEPT_MAX = 50.0


def part_share(rows: list[dict], *, w: float, h: float, title: str = "", how: str = "", vid: str = "part_share", lead: str = "",
               cols: list[dict] | None = None, whole: dict | None = None, others: str = "", foot: str = "", must: int = 5, noun: str = "sales",
               short: bool = False) -> Scene:
    """rows: [{"name", "sales", "bar", "does", "cells": {column id: cell}}], the largest first; `whole`: the part's sales; `cols`:
    [{"id", "label"}], the first of them ("bar") drawn as a bar; `others`: the words for the light ring. Rows past `must` are drawn where
    there is room."""
    sc, box = opened("part_share", w, h, title, how, vid, lead)
    cols = list(cols or [])
    rows = [r for r in rows if said(r.get("name"))]
    if not rows:
        return sc
    lead_v, all_v = val(rows[0].get("sales")), val(whole)
    if narrow(w) or not lead_v or not all_v:
        return rows_only(sc, box, [(said(r["name"]), ", ".join([f"{noun} {said(r.get('sales'))}"] + [f"{c['label']} {said((r.get('cells') or {}).get(c['id']))}"
                                                                                                    for c in cols])) for r in rows[:must]])
    lab = ms.lh(SMALL)
    zone = box.w * 0.355
    R = min(165 * U, (box.h - lab - 0.2) / 2, zone / 2 - 0.05)
    cx, cy = box.x + zone / 2, box.y + (box.h - lab - 0.15) / 2
    r = R * math.sqrt(min(1.0, lead_v / all_v))
    sc.circle(cx, cy, R, PIC["ring"], role="ring", tip=said(whole))
    iy = cy + R - r - (0.012 if r < R else 0)
    sc.circle(cx, iy, r, tk.C["bar"], role="leader", tip=f"{said(rows[0]['name'])} {said(rows[0].get('sales'))}")
    name, amount = said(rows[0]["name"]), said(rows[0].get("sales"))
    amt = next((z for z in (27.0, 24.0, 20.0, 17.0, 15.0) if ms.width(amount, z, head=True) <= r * 1.7), None)
    got = fits(name, r * 1.6, r * 0.62, (13.5, 12.0, SMALL), lines=3) if amt else None
    hh = len(got[1]) * ms.lh(got[0]) + 0.04 + ms.lh(amt) + lab if got and amt else 0.0
    # ov252 (US regional banks, M&T Bank: "income in a year" in white ran over its small circle's edge): the last line is as wide as the circle where it stands
    if got and amt and hh - 0.04 <= r * 1.55 and ms.width(f"{noun} in a year", SMALL) / 2 <= math.sqrt(max(0.0, r * r - (hh / 2) ** 2)):
        z, ls = got
        y = iy - hh / 2
        ink = text_on(tk.C["bar"])
        sc.text(cx - r * 0.8, y, r * 1.6, name, z, bold=True, color=ink, align="center", role="inside")
        y += len(ls) * ms.lh(z) + 0.04
        put(sc, cx, y, amount, amt, head=True, color=ink, align="center", role="amount")
        put(sc, cx, y + ms.lh(amt), f"{noun} in a year", SMALL, color=ink, align="center", role="inside")
    else:                                    # the largest is a small part of it: its words stand over it, in the ring
        room = 2 * R - 2 * r - 0.1
        side = R * 1.45
        got = fits(name, side, max(room - ms.lh(15) - lab, lab), (13.5, 12.0, SMALL), lines=2)
        if got and len(got[1]) * ms.lh(got[0]) + ms.lh(15) + lab <= room:
            z, ls = got
            y = iy - r - (len(ls) * ms.lh(z) + ms.lh(15) + lab) - 0.06
            sc.text(cx - side / 2, y, side, name, z, bold=True, align="center", role="inside")
            put(sc, cx, y + len(ls) * ms.lh(z), amount, 15.0, head=True, align="center", role="amount")
            put(sc, cx, y + len(ls) * ms.lh(z) + ms.lh(15), f"{noun} in a year", SMALL, color=tk.C["ink2"], align="center", role="inside")
    if others:
        sc.text(box.x, cy + R + 0.1, zone, others, SMALL, max_lines=1 if ms.width(others, SMALL) <= zone else 2, color=tk.C["muted"], align="center",
                role="note")
    # the companies: a name, its sales and what it does, a bar and the other figures
    x0, x1 = box.x + zone + 0.2, box.right
    size = 12.0
    right = x1
    at: list[tuple[dict, float]] = []
    for c in reversed(cols[1:]):
        cw = max([ms.width(c["label"], SMALL)] + [ms.width(said((r_.get("cells") or {}).get(c["id"])), size, True) for r_ in rows])
        at.append((c, right))
        right -= cw + 0.2
    at.reverse()
    bar = cols[0] if cols else None
    bw = bx = 0.0
    if bar:
        vw = max(ms.width(said((r_.get("cells") or {}).get(bar["id"])), size, True) for r_ in rows) + 0.05
        bw = min(1.55, max(0.7, (right - x0) * 0.32))
        bx = right - vw - 0.08 - bw
        lw = ms.width(bar["label"], SMALL)
        if lw > right - bx:
            bx = right - lw - 0.02
        right = bx - 0.18
    nw = right - x0
    fh = ms.text_height([foot], SMALL, x1 - x0) + 0.05 if foot else 0.0
    y = box.y
    put(sc, x0, y, "Company", SMALL, color=tk.C["muted"], role="head")
    if bar:
        put(sc, bx, y, bar["label"], SMALL, color=tk.C["muted"], role="head")
    for c, xr in at:
        put(sc, xr, y, c["label"], SMALL, color=tk.C["muted"], align="right", role="head")
    y += lab + 0.05
    sc.line(x0, y, x1, y, tk.C["ink2"], 0.75, role="rule")
    y += 0.07

    base = f"the {said(whole)}" if short and said(whole) else "the companies' together"          # ov r1: a total that lacks some of the part's companies is no whole of the part

    def words(r_):
        s = f"{said(r_.get('sales'))} of {noun}" if val(r_.get("sales")) is not None else f"No {noun} figure"
        s += f", {a_share(r_['share'])} of {base}" if a_share(r_.get("share")) else ""
        return s + (f". {said(r_.get('does'))}" if said(r_.get("does")) else "")

    def high(r_):
        return len(ms.wrap(said(r_["name"]), size + 0.5, nw, True)) * ms.lh(size + 0.5) + ms.text_height([words(r_)], SMALL, x1 - x0) + 0.13
    keep, used = [], 0.0
    room = box.bottom - fh - y
    for i, r_ in enumerate(rows):
        hh = high(r_)
        if i >= must and used + hh > room + 1e-6:
            break
        keep.append((r_, hh))
        used += hh
    if used > room + 1e-6:
        sc.overflow.append(f"{sc.id}: the companies need {used:.2f} in, there are {room:.2f}")
    # ov r1 (Oil and gas: "The lines on ConocoPhillips, Occidental Petroleum and Expand Energy are from Wikipedia" under five rows, Expand Energy's not
    # among them for want of room): the credit is of the rows drawn
    if foot and (full := credit_words([said(r_["name"]) for r_ in rows if r_.get("theirs")])):
        foot = " ".join(foot.replace(full, credit_words([said(r_["name"]) for r_, _h in keep if r_.get("theirs")])).split())
    air = min(0.14, max(0.0, (room - used) / max(len(keep), 1)))
    scale_top = KEPT_MAX if bar is None or bar.get("max") is None else bar["max"]
    for i, (r_, hh) in enumerate(keep):
        t = sc.text(x0, y, nw, said(r_["name"]), size + 0.5, bold=True, role="named")
        if bar:
            c = (r_.get("cells") or {}).get(bar["id"])
            v = val(c)
            usable = v is not None and any(ch.isdigit() for ch in said(c))
            if usable:
                sc.rect(bx, y + 0.045, bw, 0.155, PIC["track"], radius=0.035, role="track")
                part = max(0.0, min(scale_top, v)) / scale_top * bw
                if part > 0.01:
                    sc.rect(bx, y + 0.045, part, 0.155, tk.C["bar"] if i == 0 else ramp(3), radius=0.035, role="bar")
            put(sc, bx + bw + 0.08 if usable else bx, y, said(c) if said(c) not in ("", "–") else "No figure", size, bold=usable,
                color=tk.C["ink"] if usable else tk.C["muted"], role="cell")
        for c, xr in at:
            tx = said((r_.get("cells") or {}).get(c["id"]))
            ok = any(ch.isdigit() for ch in tx)
            put(sc, xr, y, tx or "–", size, bold=ok, color=tk.C["ink"] if ok else tk.C["muted"], align="right", role="cell")
        sc.text(x0, y + t.need_h() + 0.03, x1 - x0, words(r_), SMALL, color=tk.C["muted"], role="does")
        y += hh + air
        sc.line(x0, y - 0.05 - air / 2, x1, y - 0.05 - air / 2, tk.C["line2"], 0.6, role="rule")
    if foot:
        sc.text(x0, box.bottom - fh + 0.05, x1 - x0, foot, SMALL, color=tk.C["muted"], role="note")
    return sc


# ---------- 31: one company's price over its profit ----------
def _day(iso: str) -> float:
    from datetime import date
    return float(date.fromisoformat(str(iso)[:10]).toordinal())


def price_profit(line: list[dict], bars: list[dict], *, w: float, h: float, title: str = "", how: str = "", vid: str = "price_profit",
                 lead: str = "", last: dict | None = None, high: dict | None = None, foot: str = "", bars_name: str = "Net profit") -> Scene:
    """line: [{"date", "value"}], the closes oldest first; bars: [{"label", "end" (ISO), "value", "display"}], a year each; `last`
    {"text", "on"} and `high` {"text", "date"}: the two closes printed; `foot`: the figures' line."""
    sc, box = opened("price_profit", w, h, title, how, vid, lead)
    pts = [(_day(p["date"]), val(p.get("value"))) for p in line if val(p.get("value")) is not None]
    bs = [b for b in bars if val(b.get("value")) is not None]
    for b in bars:
        if val(b.get("value")) is None:
            drop(sc, said(b.get("label")), "no figure")
    if len(pts) < 2 or not bs:
        return sc
    if foot:
        fh = ms.text_height([foot], BODY, box.w)
        sc.text(box.x, box.bottom - fh, box.w, foot, BODY, color=tk.C["ink2"], role="note")
        box = box.top(box.h - fh - tk.S2)
    if narrow(w):
        box = note(sc, box, names_note("No figure", [d.member for d in sc.dropped]))
        return rows_only(sc, box, [("Share price", said((last or {}).get("text")))] + [(said(b["label"]), said(b.get("display"))) for b in bs])
    lab = ms.lh(SMALL)
    ends = [_day(b["end"]) for b in bs]
    t0, t1 = min(ends) - 365.25, max(pts[-1][0], max(ends))
    pts = [p for p in pts if p[0] >= t0]
    if len(pts) < 2:
        return sc
    lt, lo_ = said((last or {}).get("text")), said((last or {}).get("on"))
    mr = max(ms.width(lt, 13, True), ms.width(lo_, SMALL)) + 0.2
    x0, x1 = box.x, box.right - mr

    def X(d):
        return x0 + (d - t0) / (t1 - t0) * (x1 - x0)
    top = box.y + 1.25 * lab + tk.S1
    py1 = box.y + (box.h - 2.2 * lab) * 0.62
    hi_v = max(v for _d, v in pts) * 1.05

    def Y(v):
        return py1 - v / hi_v * (py1 - top)
    for e in ends:
        sc.line(X(e), top, X(e), py1, tk.C["line2"], 0.75, dash=[0.03, 0.05], role="grid")
    step = max(1, len(pts) // 260)
    pts = pts[:-1:step] + [pts[-1]]
    poly = [(X(d), Y(v)) for d, v in pts]
    sc.poly(poly + [(poly[-1][0], py1), (poly[0][0], py1)], blend(tk.C["paper"], tk.C["bar"], 0.13), role="area")
    sc.poly(_stroke(poly, 0.027), tk.C["bar"], role="price")
    sc.line(x0, py1, x1, py1, tk.C["ink2"], 0.75, role="zero")
    put(sc, x0, box.y, "Share price", 11.5, bold=True, role="head")
    lx, ly = poly[-1]
    sc.circle(lx, ly, 0.055, tk.C["bar"], role="mark")
    ty = min(max(ly - ms.lh(13) / 2, box.y), py1 - ms.lh(13) - lab)
    put(sc, lx + 0.13, ty, lt, 13.0, bold=True, role="amount")
    put(sc, lx + 0.13, ty + ms.lh(13), lo_, SMALL, color=tk.C["muted"], role="value")
    if high and said(high.get("text")):
        hx = X(_day(high["date"]))
        hy = Y(max(v for _d, v in pts)) if not val(high.get("value")) else Y(val(high.get("value")))
        t = f"High {said(high['text'])}"
        tw = ms.width(t, 11.5, True) + 0.02
        if lx - hx > 0.25:
            sc.circle(hx, hy, 0.045, tk.C["accent"], role="mark")
            tx = min(max(hx - tw / 2, x0 + 1.1), lx - 0.1 - tw)
            sc.text(tx, max(hy - 0.08 - ms.lh(11.5), box.y), tw, t, 11.5, bold=True, role="high")
        else:                                  # the high is the last days': said beside the panel's name, no second dot
            sc.text(x0 + 1.1, box.y, tw, t, 11.5, bold=True, role="high")
    # the profit, a bar a year, on the same years
    by0, by1 = py1 + 0.12 + 1.1 * lab + 0.08 + lab, box.bottom - lab - 0.06
    put(sc, x0, py1 + 0.12, bars_name, 11.5, bold=True, role="head")
    vals = [val(b["value"]) for b in bs]
    lo, hi = min(0.0, min(vals)), max(0.0, max(vals))
    if hi - lo <= 0:
        hi = lo + 1
    pad = lab if lo < 0 else 0.0
    if by1 - pad - by0 < 0.25:
        sc.overflow.append(f"{sc.id}: {by1 - pad - by0:.2f} in for the profit bars")
        return sc

    def B(v):
        return by1 - pad - (v - lo) / (hi - lo) * (by1 - pad - by0)
    yw = min([X(b) - X(a) for a, b in zip(ends, ends[1:])] + [X(ends[0]) - x0])
    for i, (b, e, v) in enumerate(zip(bs, ends, vals)):
        a, z = max(X(e) - yw, x0) + 4 * U, X(e) - 4 * U
        t, bt = min(B(v), B(0.0)), max(B(v), B(0.0))
        sc.rect(a, t, max(z - a, 0.05), max(bt - t, 0.012), tk.C["bar"] if i == len(bs) - 1 else tk.C["bar_soft"], radius=0.035, role="bar")
        mid = (a + z) / 2
        d = said(b.get("display"))
        ok = ms.width(d, 11.5, True) <= yw - 0.02
        put(sc, mid, (t - ms.lh(11.5) - 0.03) if v >= 0 else bt + 0.02, d, 11.5 if ok else SMALL, bold=ok, align="center", role="amount")
        put(sc, mid, box.bottom - lab, said(b["label"]), SMALL, color=tk.C["muted"], align="center", role="value")
    if lo < 0:
        sc.line(x0, B(0.0), X(max(ends)), B(0.0), tk.C["ink2"], 0.6, role="zero")
    return sc


def _stroke(pts: list[tuple[float, float]], width: float) -> list[tuple[float, float]]:
    """A line through `pts` as one closed shape `width` thick (one shape in the PPTX, not one a point)."""
    up, down = [], []
    for i, (x, y) in enumerate(pts):
        (ax, ay), (bx, by) = pts[max(0, i - 1)], pts[min(len(pts) - 1, i + 1)]
        n = math.hypot(bx - ax, by - ay) or 1.0
        nx, ny = -(by - ay) / n * width / 2, (bx - ax) / n * width / 2
        up.append((x + nx, y + ny))
        down.append((x - nx, y - ny))
    return up + down[::-1]


# ---------- 32: the parts as one flow ----------
def parts_flow(parts: list[dict], *, w: float, h: float, title: str = "", how: str = "", vid: str = "parts_flow", lead: str = "",
               total: dict | None = None, count: str = "", noun: str = "sales") -> Scene:
    """parts: [{"name", "text" (its companies), "value", "display"}], the most sales first; `total`: the theme's sales, `count` its
    companies in words. A part with no sales total keeps its row, with no band."""
    sc, box = opened("parts_flow", w, h, title, how, vid, lead)
    ps = [{"name": said(p.get("name")), "text": said(p.get("text")), "v": max(0.0, val(p.get("value")) or 0.0),
           "display": said(p.get("display")) or said(p.get("value"))} for p in parts if said(p.get("name"))]
    for p in parts:
        if not said(p.get("name")):
            drop(sc, "nameless", "no name")
    if not ps:
        return sc
    ps.sort(key=lambda p: -p["v"])
    if narrow(w):
        return rows_only(sc, box, [(p["name"], f"{p['display']} {p['text']}".strip()) for p in ps])
    x0, bw = box.x, 202 * U
    vw = max(ms.width(p["display"], 13, True) for p in ps) + 0.05
    for end in (542, 500, 460, 420, 380, 340, 300, 270):                      # the bands are shorter when the parts' words need the width
        xe = box.x + end * U
        tx = xe + 22 * U
        nw = box.right - tx - vw - 0.15
        need = []
        for p in ps:
            p["z"], p["ls"] = fits(p["name"], nw, 2 * ms.lh(13), (13.0, 12.0, SMALL), lines=2) or (SMALL, ms.wrap(p["name"], SMALL, nw, True))
            need.append(len(p["ls"]) * ms.lh(p["z"]) + ms.text_height([p["text"]], SMALL, nw) + 0.07)
        if sum(need) <= box.h * 0.92:
            break
    if sum(need) > box.h + 1e-6:
        sc.overflow.append(f"{sc.id}: the parts need {sum(need):.2f} in, there are {box.h:.2f}")
        return sc
    tot = sum(p["v"] for p in ps) or 1.0
    # one scale at both ends: the bands take as much height as they can with each row as tall as its words or its band, whichever is more
    lo, hi = 0.0, box.h * 0.8
    for _ in range(40):
        mid = (lo + hi) / 2
        if sum(max(n, p["v"] / tot * mid + 0.09) for n, p in zip(need, ps)) <= box.h:
            lo = mid
        else:
            hi = mid
    H = max(lo, 0.4)
    rh = [max(n, p["v"] / tot * H + 0.09) for n, p in zip(need, ps)]
    air = max(0.0, (box.h - sum(rh)) / len(ps))
    rh = [r + air for r in rh]
    ys = box.y + (box.h - H) / 2
    sy, y = ys, box.y
    for i, (p, r) in enumerate(zip(ps, rh)):
        t = p["v"] / tot * H
        cy = y + r / 2
        if t > 0:
            band = max(t, 1.4 * U)
            y2 = cy - band / 2
            sc.poly(_ribbon(x0 + bw, sy, sy + band, xe, y2, y2 + band), RAMP[min(i, 5)], role="band")
        sy += t
        th = len(p["ls"]) * ms.lh(p["z"])
        ty = cy - (need[i] - 0.07) / 2
        sc.text(tx, ty, nw, p["name"], p["z"], bold=True, role="part")
        if p["text"]:
            sc.text(tx, ty + th, nw, p["text"], SMALL, color=tk.C["muted"], role="does")
        put(sc, box.right, cy - ms.lh(13) / 2, p["display"], 13.0, bold=True, align="right", role="value")
        y += r
    sc.rect(x0, ys, bw, H, tk.C["ink"], radius=0.045, role="total")
    tt = said(total)
    z = next((q for q in (32.0, 28.0, 24.0, 20.0, 17.0, 15.0) if ms.width(tt, q, head=True) <= bw - 0.36), 15.0)
    hh = ms.lh(13) + 0.05 + ms.lh(z) + ms.lh(12)
    ty = ys + (min(0.3, (H - hh) / 2) if H > hh else 0.0)
    if H < hh:
        sc.overflow.append(f"{sc.id}: {H:.2f} in for the total")
    if count:
        put(sc, x0 + 0.2, ty, count, 13.0, color=tk.C["on_dark"], role="inside")
    put(sc, x0 + 0.2, ty + ms.lh(13) + 0.05, tt, z, head=True, color=tk.C["on_dark"], role="amount")
    put(sc, x0 + 0.2, ty + ms.lh(13) + 0.05 + ms.lh(z), f"of {noun} in a year", 12.0, color=tk.C["dark_muted"], role="inside")
    return sc


def _ribbon(xa: float, ya0: float, ya1: float, xb: float, yb0: float, yb1: float, n: int = 28) -> list[tuple[float, float]]:
    """A band from (xa, ya0..ya1) to (xb, yb0..yb1), eased at both ends (the approved picture's curves)."""
    def cub(a, b, t):                      # a cubic with both handles at half way, level at its ends
        return a * ((1 - t) ** 3 + 3 * (1 - t) ** 2 * t) + b * (3 * (1 - t) * t * t + t ** 3)
    xm = (xa + xb) / 2
    ts = [i / n for i in range(n + 1)]
    xs = [xa * (1 - t) ** 3 + xm * 3 * (1 - t) ** 2 * t + xm * 3 * (1 - t) * t * t + xb * t ** 3 for t in ts]
    return [(x, cub(ya0, yb0, t)) for x, t in zip(xs, ts)] + [(x, cub(ya1, yb1, t)) for x, t in reversed(list(zip(xs, ts)))]


# ---------- 38: a note of 100 ----------
def hundred_note(cuts: list[dict], *, w: float, h: float, title: str = "", how: str = "", vid: str = "hundred_note", lead: str = "",
                 left: str = "", foot: str = "") -> Scene:
    """cuts: three of [{"name", "value" (of 100), "display", "short"}]: running costs, wear, interest and tax, the profit kept; `left`:
    the line on what stands before the second cut, `foot`: the line under it."""
    sc, box = opened("hundred_note", w, h, title, how, vid, lead)
    cs = [{**c, "v": val(c.get("value")) or 0.0} for c in cuts]
    if len(cs) != 3 or any(c["v"] < 0 for c in cs) or sum(c["v"] for c in cs) <= 0:
        sc.overflow.append(f"{sc.id}: not a note cut in three")
        return sc
    if narrow(w):
        for t in (foot, left):
            box = note(sc, box, t)
        return rows_only(sc, box, [(said(c["name"]), said(c.get("display")) or said(c.get("value"))) for c in cs])
    tot = sum(c["v"] for c in cs)
    lab = ms.lh(SMALL)
    fills = (PIC["note"], tk.C["accent"], tk.C["bar"])
    wide = [box.w * c["v"] / tot for c in cs]
    # what stands under the note: a cut too narrow for its words is said beneath it, by a line from it
    texts = []
    for c, cw in zip(cs, wide):
        amount = said(c.get("display")) or said(c.get("value"))
        big = next((z for z in (50.0, 44.0, 38.0, 33.0, 28.0, 24.0, 20.0) if ms.width(amount, z, head=True) <= cw - 0.35), None)
        nm = fits(said(c["name"]), cw - 0.35, 3 * ms.lh(13), (13.5, 12.0, SMALL), bold=False, lines=3) if big else None
        texts.append((amount, big, nm))
    texts[2] = (texts[2][0], min(texts[2][1], 33.0) if texts[2][1] else None, texts[2][2])
    texts[1] = (texts[1][0], min(texts[1][1], 33.0) if texts[1][1] else None, texts[1][2])
    under = [i for i, t in enumerate(texts) if t[1] is None or t[2] is None]
    uh = (0.24 + ms.lh(20) + lab * 2) if under else 0.12
    below = [t for t in (left, foot) if t]
    bh = sum(ms.text_height([t], BODY, box.w) + 0.06 for t in below)
    lw = box.w                                                  # the lines under the note keep clear of the words under its narrow cuts
    said_at: dict[int, tuple[float, float]] = {}                # a narrow cut's words: (their left, their width), side by side under the cuts
    edge_r = box.right
    for i in reversed(under):
        sw = max(ms.width(texts[i][0], 20, head=True), ms.width(said(cs[i]["name"]), SMALL)) + 0.06
        mid = box.x + sum(wide[:i]) + wide[i] / 2
        lx = min(max(mid - sw / 2, box.x), edge_r - sw)
        said_at[i] = (lx, sw)
        edge_r = lx - 0.25
    if under:
        first = said_at[min(under)][0] - 0.15
        if first - box.x > box.w * 0.5:
            lw = first - box.x - 0.1
            l1 = ms.text_height([left], BODY, lw) + 0.08 if left else 0.0
            bh = max(l1, uh) + (ms.text_height([foot], BODY, box.w) + 0.06 if foot else 0.0) - uh
    nh = min(box.h - uh - bh - 0.1, 330 * U)
    if nh < 1.2:
        sc.overflow.append(f"{sc.id}: {nh:.2f} in for the note")
        return sc
    y = box.y + 0.02
    x = box.x
    for i, (c, cw, (amount, big, nm)) in enumerate(zip(cs, wide, texts)):
        gx = 4 * U if i else 0.0
        fill = fills[i]
        sc.rect(x + gx, y, max(cw - gx, 0.02), nh, fill, radius=0.045, role="cut", tip=f"{said(c['name'])} {amount}")
        ink = text_on(fill)
        if i == 0:
            if cw > 1.2:
                sc.rect(x + 16 * U, y + 16 * U, cw - 32 * U, nh - 32 * U, None, stroke=PIC["note_line"], stroke_w=1.05, radius=0.035, role="mark")
            rr = min(78 * U, nh / 2 - 20 * U)
            words_w = max(ms.width(amount, big, head=True) if big else 0, max((ms.width(s, nm[0]) for s in nm[1]), default=0) if nm else 0) + 0.5
            if cw - 32 * U - words_w > 2 * rr + 0.2:                       # the note's own rosette, where the words leave room for it
                for k in reversed(range(9)):
                    sc.circle(x + cw - rr - 40 * U, y + nh / 2, rr * (18 + k * 7.5) / 78, fill, stroke=PIC["note_line"], role="mark")
        mid = x + gx + (cw - gx) / 2
        if i not in under:
            z, ls = nm
            hh = ms.lh(big) + 0.03 + len(ls) * ms.lh(z)
            ty = y + (nh - hh) / 2
            if i == 0:
                put(sc, x + 40 * U, ty, amount, big, head=True, color=ink, role="amount")
                sc.text(x + 40 * U, ty + ms.lh(big) + 0.03, cw - 0.35, said(c["name"]), z, color=tk.C["ink2"], role="part")
            else:
                put(sc, mid, ty, amount, big, head=True, color=ink, align="center", role="amount")
                sc.text(mid - (cw - 0.35) / 2, ty + ms.lh(big) + 0.03, cw - 0.35, said(c["name"]), z, color=ink, align="center", role="part")
        else:
            lx, sw = said_at[i]
            cx = lx + sw / 2
            for ax, ay, bx, by in ((mid, 0.05, mid, 0.14), (mid, 0.14, cx, 0.14), (cx, 0.14, cx, 0.24)):          # its line steps aside to its words
                if abs(ax - bx) + abs(ay - by) > 0.01:
                    sc.line(ax, y + nh + ay, bx, y + nh + by, fills[i], 1.1, role="call")
            put(sc, cx, y + nh + 0.25, amount, 20.0, head=True, align="center", role="amount")
            put(sc, cx, y + nh + 0.25 + ms.lh(20), said(c["name"]), SMALL, color=tk.C["muted"], align="center", role="part")
        x += cw
    ty = y + nh + (0.14 if lw < box.w else uh + 0.02)
    if left:
        t = sc.text(box.x, ty, lw, left, BODY, color=tk.C["ink2"], role="note")
        ty += t.need_h() + 0.08
    if foot:
        ty = max(ty, y + nh + uh + 0.04) if under else ty
        sc.text(box.x, ty, box.w, foot, BODY, color=tk.C["muted"], role="note")
    return sc


# ---------- 39: the year as a dial ----------
DIAL = (RAMP[2], RAMP[3], RAMP[2], RAMP[4])


def year_dial(quarters: list[dict], *, w: float, h: float, title: str = "", how: str = "", vid: str = "year_dial", lead: str = "",
              level: dict | None = None, foot: str = "") -> Scene:
    """quarters: the four of [{"label", "value", "display"}], January to March first; the busiest in orange; `level`: a quarter's share of
    a level year, the dashed ring."""
    sc, box = opened("year_dial", w, h, title, how, vid, lead)
    qs = [{"label": said(q.get("label")), "v": val(q.get("value")), "display": said(q.get("display")) or said(q.get("value"))} for q in quarters]
    if len(qs) != 4 or any(q["v"] is None or q["v"] < 0 for q in qs) or max(q["v"] for q in qs) <= 0:
        sc.overflow.append(f"{sc.id}: a year has four quarters")
        return sc
    if narrow(w):
        box = note(sc, box, foot)
        return rows_only(sc, box, [(q["label"], q["display"]) for q in qs])
    top = max(range(4), key=lambda i: qs[i]["v"])
    peak = max(qs[top]["v"], val(level) or 0.0)
    cx = box.x + 302 * U
    R = min(205 * U, box.h / 2 - 0.03, 302 * U)
    cy = box.y + box.h / 2
    s0 = R * 46 / 195

    def sc_(v):
        return math.sqrt(s0 * s0 + v * (R * R - s0 * s0) / peak)

    def at(a, r):
        return cx + r * math.cos(a), cy + r * math.sin(a)
    lv = val(level)
    if lv:                                            # drawn first, so the ring shows only past the quarters shorter than it
        rr, n = sc_(lv), 180
        for k in range(0, n, 2):
            (ax, ay), (bx, by) = at(2 * math.pi * k / n, rr), at(2 * math.pi * (k + 1) / n, rr)
            sc.line(ax, ay, bx, by, tk.C["muted"], 0.9, role="level")
    for i, q in enumerate(qs):
        a0 = -math.pi / 2 + i * math.pi / 2 + 0.02
        a1 = a0 + math.pi / 2 - 0.04
        r = sc_(q["v"])
        n = 40
        arc = [a0 + (a1 - a0) * k / n for k in range(n + 1)]
        fill = tk.C["accent"] if i == top else DIAL[i]
        sc.poly([at(a, r) for a in arc] + [at(a, s0) for a in reversed(arc)], fill, role="quarter")
        if r - s0 > 0.62:
            mx, my = at((a0 + a1) / 2, (r + s0) / 2 + 0.04)
            z = 21.0 if r - s0 > 0.95 else 15.0
            put(sc, mx, my - ms.lh(z) / 2, q["display"], z, head=True, color=text_on(fill), align="center", role="amount")
    put(sc, cx, cy - ms.lh(12) / 2, "A year", 12.0, bold=True, align="center", role="part")
    x, x1 = box.x + 592 * U, box.right
    step = min(66 * U, (box.h - (ms.text_height([foot], SMALL, x1 - x) + 0.2 if foot else 0)) / 4)
    y = box.y + (box.h - 4 * step - (ms.text_height([foot], SMALL, x1 - x) + 0.2 if foot else 0)) / 2
    for i, q in enumerate(qs):
        c = y + step / 2
        sc.rect(x, c - 8 * U, 16 * U, 16 * U, tk.C["accent"] if i == top else DIAL[i], radius=0.035, role="key")
        put(sc, x + 28 * U, c - ms.lh(14.5) / 2, q["label"], 14.5, bold=True, role="part")
        put(sc, x1, c - ms.lh(20) / 2, q["display"], 20.0, head=True, align="right", role="value")
        sc.line(x, y + step, x1, y + step, tk.C["line2"], 0.75, role="rule")
        y += step
    if foot:
        sc.text(x, y + 0.2, x1 - x, foot, SMALL, color=tk.C["muted"], role="note")
    return sc


# ---------- 26: the cover ----------
WINDOWS_MAX = 1400                 # windows drawn at most (a PPTX shape each)


def skyline(spec: dict, facts: dict) -> Scene | None:
    """The theme's cover: a building a company, as tall and wide as its market value, a street a part (files.register_cover). None when the
    document holds no market values to build from (fewer than three companies), and the plain cover is used."""
    from ..files import COVER_MARK_Y
    from ..layout import brand
    streets = city_of(spec)
    n_all = sum(len(s["items"]) for s in streets)
    if n_all < 3:
        return None
    C = tk.C
    M, W = tk.MARGIN, tk.CONTENT_W
    sc = Scene(tk.PAGE_W, tk.PAGE_H, kind="page", id="cover", bg=C["dark"])
    for i in range(70):
        sc.circle(((i * 197) % 1120) * U, max(((i * 83) % 300) * U, 0.03), (((i * 7) % 3) * 0.35 + 0.5) * U, PIC["star"], role="star")
    brand.mark(sc, M, COVER_MARK_Y, 0.62)
    sc.text(M + brand.mark_width(0.62) + 0.12, COVER_MARK_Y + 0.1, 3.0, "StratLab", 19, head=True, color=C["on_dark"], role="brand")
    y = 1.22
    if facts["kicker"]:
        sc.text(M, y, W, facts["kicker"], 12, max_lines=1, bold=True, color=C["brand"], role="kicker")
        y += ms.lh(12) + 0.02
    size = next((z for z in (50, 46, 42, 38, 34, 30, 28) if ms.fit_lines(facts["name"], z, W - 1.0, 1, head=True)[1]), 28)
    t = sc.text(M, y, W - 1.0, facts["name"], size, max_lines=2, head=True, color=C["on_dark"], role="title")
    y += t.need_h() + 0.03
    n_said = next((v for lb, v in facts["tiles"] if lb == "Companies counted"), "")
    line = (f"{n_said} companies, one city. " if n_said not in ("", "1") else "") + "Every building is a company, and a bigger building is worth more."
    best = sorted((i for s in streets for i in s["items"]), key=lambda i: -i["v"])[:5]
    line += "".join(f" {i['name']} is drawn as large as its {i['own']} business alone." for i in best if i["own"])          # ov266: a part of its value under its name
    t = sc.text(M, y, W, line, 14.5, color=C["dark_muted"], role="about")
    y += t.need_h()
    # the figures' row, over the foot's rule and the line a Free plan's mark takes
    fy = tk.PAGE_H - tk.MARGIN / 2 - tk.FOOTER
    tiles = list(facts["tiles"])
    subs = list(facts.get("subs") or [])
    fig_top = fy - 0.32
    if tiles:
        n = len(tiles)
        labs = [lb + (f", {subs[i]}" if i < len(subs) and subs[i] else "") for i, (lb, _v) in enumerate(tiles)]
        vz, gap = 18.0, 0.18
        wide = [max(ms.width(v, vz, head=True), ms.width(lb, SMALL)) + 0.03 for (_l, v), lb in zip(tiles, labs)]
        if sum(wide) + gap * (n - 1) <= W:                 # one line each, the room left shared between them
            gap = min(1.2, (W - sum(wide)) / max(n - 1, 1))
        else:
            gap = 0.25
            wide = [(W - gap * (n - 1)) / n] * n
            vz = next((q for q in (17.0, 16.0, 15.0, 14.0, 12.0) if all(ms.width(v, q, head=True) <= wide[0] for _l, v in tiles)), 12.0)
        lh = max(ms.text_height([x], SMALL, cw) for x, cw in zip(labs, wide))
        fig_top = fy - 0.3 - lh - ms.lh(vz)
        x = M
        for (_lb, v), lb, cw in zip(tiles, labs, wide):
            put(sc, x, fig_top, v, vz, head=True, color=C["on_dark"], role="number")
            sc.text(x, fig_top + ms.lh(vz), cw, lb, SMALL, color=C["dark_muted"], role="label")
            x += cw + gap
    # the city
    lab = ms.lh(SMALL)
    base = fig_top - 0.12 - 2 * lab - 0.06
    sky = base - y - 0.62                             # the tallest building leaves room for its name and value over it
    left, right = 40 * U, tk.PAGE_W - 40 * U
    if sky < 1.0:
        return None
    gc, gp = 3 * U, 18 * U
    if n_all > 90:
        gc, gp = max(0.4 * U, 3 * U * 90 / n_all), 10 * U
    root = [math.sqrt(i["v"]) for s in streets for i in s["items"]]
    avail = right - left - gp * (len(streets) - 1) - gc * (n_all - len(streets))
    if avail <= 1.0:
        return None
    k = avail / sum(root)
    if k * max(root) > 2.2:                            # a few companies: wide blocks would be sheds, so the street is narrower, in the middle
        k = 2.2 / max(root)
        left += (avail - k * sum(root)) / 2
    asp = min(4.4 if n_all <= 60 else 7.0, sky / (k * max(root)))          # many companies: thin buildings, so taller ones for their width
    streets.sort(key=lambda s: -s["v"])
    s6 = streets + [None] * (6 - len(streets))
    order = [s for s in (s6[5], s6[3], s6[0], s6[1], s6[2], s6[4], *streets[6:]) if s]
    x = left
    windows = 0
    fifth = sorted((i["v"] for s in streets for i in s["items"]), reverse=True)[:5][-1]
    tall: list[tuple[dict, float, float, float]] = []  # each street's largest and the five largest of all: the left edge, the width and the top
    for st in order:
        its = sorted(st["items"], key=lambda i: -i["v"])
        row: list[dict] = []
        for i, it in enumerate(its):
            row.insert(0, it) if i % 2 else row.append(it)
        st["x0"] = x
        for i, it in enumerate(row):
            bw = k * math.sqrt(it["v"])
            bh = bw * asp
            big = bw > 38 * U
            sc.rect(x, base - bh, max(bw, 0.006), max(bh, 0.006), PIC["night2"] if big else PIC["night"], role="building",
                    tip=f"{it['name']} {it['display']}")
            if bw > 9 * U and windows < WINDOWS_MAX:
                cw = (5 if big else 3.4) * U * (bw / (125 * U) if bw > 125 * U else 1.0)
                stp = cw * 2
                nx, ny = int((bw - 6 * U) / stp), int((bh - 10 * U) / (stp * 1.25))
                ox = (bw - (nx * stp - cw)) / 2
                seed = sum(ord(ch) * (3 if j == 0 else 1) for j, ch in enumerate((it["key"] or it["name"])[:2]))
                for a in range(nx):
                    for b in range(ny):
                        if (a * 13 + b * 7 + seed) % 5 < 2 and windows < WINDOWS_MAX:
                            sc.rect(x + ox + a * stp, base - bh + 8 * U + b * stp * 1.25, cw, cw * 1.3, PIC["window"], role="window")
                            windows += 1
            if it["v"] >= fifth or it is its[0] and big:
                tall.append((it, x, bw, base - bh))
            x += bw + (gc if i < len(row) - 1 else 0)
        st["x1"] = x
        x += gp
    names: list[Box] = []
    for it, bx, bw, top in sorted(tall, key=lambda q: q[3]):          # named once every building stands, so no name goes behind one
        nw = max(ms.width(it["name"], SMALL, True), ms.width(it["display"], SMALL)) + 0.04
        cx, edge = bx + bw / 2, abs(nw - bw) / 2                  # in the middle, else level with one of its building's sides
        for aside in (0.0, -nw / 4, nw / 4, -edge, edge, -nw / 2.2, nw / 2.2):
            box = Box(min(max(cx + aside - nw / 2, M), tk.PAGE_W - M - nw), top - 2 * lab - 0.06, nw, 2 * lab)
            if not any(box.overlaps(o) for o in names) and not _behind(sc, box):
                names.append(box)
                sc.text(box.x, box.y, nw, it["name"], SMALL, bold=True, color=C["on_dark"], align="center", role="named")
                sc.text(box.x, box.y + lab, nw, it["display"], SMALL, color=C["dark_muted"], align="center", role="value")
                break
    sc.line(0, base, tk.PAGE_W, base, PIC["ground"], 1.1, role="ground")
    under: list[Box] = []
    for st in sorted(order, key=lambda s: -s["v"]):   # the streets' names under them, the largest first, a little wider than the street if need be
        mid, own = (st["x0"] + st["x1"]) / 2, st["x1"] - st["x0"] + gp - 0.06
        for w, aside in [(w, a) for a in (0.0, 0.12, -0.12, 0.25, -0.25) for w in (own, *(0.7 + 0.1 * k for k in range(14)))]:
            got = fits(st["name"], w, 2 * lab, (SMALL,), bold=False, lines=2)
            if not got:
                continue
            w = max(ms.width(x, SMALL) for x in got[1]) + 0.04
            b = Box(min(max(mid + aside - w / 2, 0.15), tk.PAGE_W - 0.15 - w), base + 0.07, w, 2 * lab)
            if not any(Box(b.x - 0.08, b.y, b.w + 0.16, b.h).overlaps(o) for o in under):
                under.append(b)
                sc.text(b.x, b.y, b.w, st["name"], SMALL, color=C["dark_muted"], align="center", role="part")
                break
    sc.line(M, fy, tk.PAGE_W - M, fy, C["dark_line"], 0.75, role="rule")
    sc.text(M, fy + 0.06, W, facts["foot"], SMALL, max_lines=1, color=C["dark_muted"], role="footer")
    return sc


def _behind(sc: Scene, box: Box) -> bool:
    """Whether a taller building already drawn stands where a name would go."""
    return any(getattr(it, "role", "") == "building" and it.box().overlaps(box) for it in sc.items)


def city_of(spec: dict) -> list[dict]:
    """The streets of a document's cover: its cover section's companies by part, with their market values ([] when it holds none)."""
    sec = next((s for s in (spec or {}).get("sections") or [] if s.get("id") == "cover"), None) or {}
    for b in sec.get("blocks") or []:
        got = []
        for g in (b.get("meta") or {}).get("groups") or []:
            its = [{"key": str(i.get("key") or ""), "name": said(i.get("name")), "v": val(i.get("cell")) or 0.0, "display": said(i.get("cell")), "own": str(i.get("own") or "")}
                   for i in g.get("items") or []]
            its = [i for i in its if i["v"] > 0]
            if its:
                got.append({"name": said(g.get("name")), "v": sum(i["v"] for i in its), "items": its})
        if got:
            return got
    return []
