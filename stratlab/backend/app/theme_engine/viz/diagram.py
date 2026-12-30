"""Diagrams for the guide (ported in spirit from v1 deck.py icons_layout / lanes_layout and guide_deck.py _b_nodes, drawn as scenes):
- icons: items in a grid, each its name in bold and its plain line beside a short accent rule (ui197: three or more findings with
  figures are cards, each led by its figure large in the serif; beside a chart, a list led by its figures); a mark (a badge the item brings: "n.m.",
  "‡") is set as text where the rule would be; numbers only when the order is the point (`numbered`): no decorative numbered circles;
- lanes: how each part of an industry earns, a lane a part, its steps as chevrons to the right;
- nodes: the parts in their order as numbered stops on one line.

The narrow class re-lays each one out rather than shrinking it: icons go to one column, lanes put each part's name over its steps and
the steps one under another, nodes run down the page instead of across. Text is wrapped whole; what does not fit the height is
reported (L1), never cut. An item with neither a name nor a line is dropped and named."""
from __future__ import annotations

from ..layout import measure as ms
from ..layout import tokens as tk
from ..layout.grid import Box
from ..layout.scene import Scene
from .base import drop, frame, narrow, two_line_width
from .mix import text_on

BADGE = 0.4
TIP = 0.15


def _usable(sc: Scene, items: list[dict], key: str = "title") -> list[dict]:
    out = []
    for i, it in enumerate(items):
        if not str(it.get(key) or "").strip() and not str(it.get("text") or "").strip():
            drop(sc, f"item {i + 1}", "no name and no text")
        else:
            out.append(it)
    return out


def _fits(sc: Scene, vid: str, need: float, box: Box) -> None:
    if need > box.h + 0.01:
        sc.overflow.append(f"{vid}: needs {need:.2f} in, has {box.h:.2f}")


FIGURE = 18               # ui197: a card's leading figure, in the serif (larger, 24 to 36 pt, where every card's figure fits)
CARD_PAD = tk.S3
CARDS_MIN = 3             # cards from three findings: one or two stay lines beside the table they lead
LED_MAX = 1.7             # the widest a list's figure column is
GROW_SIZES = (16.0, 14.0)  # round 2: the sizes a short list's words take where the height given allows
LIST_GAP_MAX = 0.7         # round 2: a short list spreads down the height it is given, its rows at most this far apart


def _item_h(it: dict, tw: float, size: float, fig: float = FIGURE) -> float:  # noqa: D103
    hh = (ms.lh(fig) + tk.S1) if it.get("figure") else 0.0
    hh += len(ms.wrap(it["title"], size, tw, True)) * ms.lh(size) if it.get("title") else 0.0
    hh += (tk.S1 + len(ms.wrap(it["text"], size, tw)) * ms.lh(size)) if it.get("text") else 0.0
    hh += (tk.S1 + len(ms.wrap(it["sub"], tk.SMALL, tw)) * ms.lh(tk.SMALL)) if it.get("sub") else 0.0
    return max(BADGE, hh)


def icons(items: list[dict], *, w: float, h: float, cols: int = 2, size: float = tk.BODY, title: str = "", beside: bool = False,
          fallback: bool = False,
          how: str = "Each item is one part; its first line names it, the next says what it does.", vid: str = "icons",
          numbered: bool = False) -> Scene:
    """items: [{"badge", "title", "text", "sub", "color"}]; `cols` columns at the wide class, one at the narrow class."""
    sc, box = frame("icons", w, h, title, how, vid)
    shown = _usable(sc, items)
    if not shown:
        return sc
    cols = 1 if narrow(w) else max(1, min(cols, len(shown)))
    gx = tk.S5
    cw = (box.w - gx * (cols - 1)) / cols
    marks = numbered or any(str(it.get("badge") or "") for it in shown)
    cp = CARD_PAD
    figured = not marks and sum(1 for it in shown if it.get("figure")) * 2 >= len(shown)
    cards = figured and len(shown) >= CARDS_MIN and not beside
    if cards and fallback and not narrow(w):
        # ui197: findings that may be a list (a theme's cover, under its tiles) are cards only where the cards fit the height given
        k = max(1, min(4, cols + 1, len(shown)))
        cw_ = (box.w - tk.S3 * (k - 1)) / k - 2 * CARD_PAD
        least = sum(max(_item_h(it, cw_, tk.SMALL, FIGURE) for it in shown[r * k:(r + 1) * k]) + 2 * CARD_PAD
                    for r in range(-(-len(shown) // k))) + tk.S3 * (-(-len(shown) // k) - 1)
        cards = least <= box.h + 1e-6
    led = figured and not cards and (beside or fallback)   # a list, each line led by its figure in the serif
    lead, led_fig = BADGE if marks else 0.04 + tk.S1, FIGURE
    if led:
        # ov r1 (Telecom: "₹12.54 lakh cr" gave way to a bare mark): every figure alike, at the largest size the widest of them fits its column
        led_fig = next((z for z in (FIGURE, 16, 14, 12) if max(ms.width(it.get("figure") or "", z, head=True) for it in shown) + 0.02 <= LED_MAX), 12)
        lead = min(LED_MAX, max(ms.width(it.get("figure") or "", led_fig, head=True) for it in shown) + 0.02)
    tw = cw - lead - tk.S2
    if cards:                # ui197: findings with their figures as cards, each leading with its figure large (the v1 decks' tiles),
        # side by side: up to four a row, two rows alike
        cp = CARD_PAD if len(shown) > 4 else tk.S4          # a few cards stand larger, with more air
        lead, gx = cp - tk.S2, tk.S3
        size = tk.SMALL
        if not narrow(w):        # a list set in k columns is cards k + 1 a row (at most four): each card wide enough for its figure large
            cols = max(1, min(4, cols + 1, len(shown)))
    rows = -(-len(shown) // cols)
    fig = FIGURE
    if cards:
        cw = (box.w - gx * (cols - 1)) / cols
        tw = cw - 2 * cp
        rows = -(-len(shown) // cols)
        # the largest figure at which every card's figure fits its width and the cards fit the height given: four cards or fewer,
        # 36 or 30 pt (a page of a few findings is their large figures); more, down to 18 pt (they share a page with others)
        sizes = (36, 30) if len(shown) <= 4 else (36, 30, 24, FIGURE)
        fits_w = [z for z in sizes if all(ms.width(it.get("figure") or "", z, head=True) <= tw for it in shown)]
        # round 2 ("the space is not properly used"): their words as large as the height given lets them be, 16 pt at most
        done = False
        for z in fits_w or [FIGURE]:
            for ts in GROW_SIZES + ((tk.BODY if z >= 30 else tk.SMALL),):
                fig, size = z, ts
                hh = sum(max(_item_h(it, tw, size, fig) for it in shown[r * cols:(r + 1) * cols]) + 2 * cp for r in range(rows))
                if hh + tk.S3 * (rows - 1) <= box.h + 1e-6:
                    done = True
                    break
            if done:
                break

    def heights(sz):
        if led:
            return [max(max(ms.lh(FIGURE), _item_h({**it, "figure": ""}, tw, sz)) for it in shown[r * cols:(r + 1) * cols])
                    for r in range(rows)]
        return [max(_item_h(it, tw, sz, fig) for it in shown[r * cols:(r + 1) * cols]) + (2 * cp if cards else 0.0) for r in range(rows)]
    if not cards:                # round 2: a short list set larger where its height allows (16 pt at most), never under its own size
        for ts in [z for z in GROW_SIZES if z > size] + [size]:
            if sum(heights(ts)) + tk.S3 * (rows - 1) <= box.h + 1e-6 or ts == size:
                size = ts
                break
    rh = heights(size)
    if cards and rows > 0:       # the cards share the height they are given, a row's cards alike
        spare = box.h - sum(rh) - tk.S3 * (rows - 1) - 0.08          # ov r1 (Public sector banks): the last row stood on the footer's rule
        if spare > 0:
            rh = [x + min(spare / rows, 0.6) for x in rh]
    gap = tk.S3 if rows < 2 or cards else min(LIST_GAP_MAX, max(tk.S3, (box.h - sum(rh)) / (rows - 1)))
    _fits(sc, vid, sum(rh) + tk.S3 * (rows - 1), box)
    y = box.y
    for r in range(rows):
        for c in range(cols):
            k = r * cols + c
            if k >= len(shown):
                break
            it = shown[k]
            x = box.x + c * (cw + gx)
            badge = str(it.get("badge") or (k + 1 if numbered else ""))
            if cards:
                sc.rect(x, y, cw, rh[r], tk.C["card"], stroke=tk.C["line"], stroke_w=0.75, radius=0.06, role="tile")
            elif led and it.get("figure") and ms.width(it["figure"], led_fig, head=True) <= lead:
                sc.text(x, y, lead, it["figure"], led_fig, h=ms.lh(led_fig), max_lines=1, head=True, color=tk.C["ink"], role="number",
                        group=f"{vid}:figure:{k}")
            elif badge:               # a mark or an order: the badge as bold text in the accent, no circle
                sc.text(x, y, BADGE, badge, tk.BODY, h=ms.lh(tk.BODY), max_lines=1, bold=True, color=tk.C["accent"], role="number")
            else:                     # design round 1: a short rule in the accent, no decorative numbered circle
                sc.rect(x, y + 0.03, 0.04, max(ms.lh(size), _item_h({**it, "figure": ""}, tw, size) - 0.06), tk.C["accent"], role="rule")
            tx = x + lead + tk.S2
            yy = y + (cp if cards else 0.0)
            if cards and it.get("figure"):
                sc.text(tx, yy, tw, it["figure"], fig, h=ms.lh(fig), max_lines=1, head=True, color=tk.C["ink"], role="number",
                        group=f"{vid}:figure:{k}")
                yy += ms.lh(fig) + tk.S1
            if it.get("title"):
                t = sc.text(tx, yy, tw, it["title"], size, bold=True, color=tk.C["ink"], role="label")
                yy += t.need_h() + tk.S1
            if it.get("text"):
                t = sc.text(tx, yy, tw, it["text"], size, color=tk.C["ink2"], role="label")
                yy += t.need_h() + tk.S1
            if it.get("sub"):
                sc.text(tx, yy, tw, it["sub"], tk.SMALL, color=tk.C["muted"], role="label")
        y += rh[r] + gap
    sc.meta["cols"] = cols
    return sc


CHIP_H = 0.3
LANE_GROW = 0.6            # round 2: the most a lane grows by to share the height it is given


def _chip_rows(names: list[str], w: float, size: float) -> list[list[tuple[str, float]]]:
    rows: list[list[tuple[str, float]]] = [[]]
    x = 0.0
    for n in names:
        cw = min(ms.width(n, size) + 2 * tk.S2 + 0.02, w)
        if rows[-1] and x + cw > w + 1e-6:
            rows.append([])
            x = 0.0
        rows[-1].append((n, cw))
        x += cw + tk.S1
    return rows


def _parts(sc: Scene, box: Box, shown: list[dict], vid: str) -> Scene:
    """ui197 (the live Cement guide's "The parts of the industry": a label box and one line of names a part, two-thirds of the page
    empty): a row a part: its name on its band with its count, its revenue as a bar on one scale (the largest part the longest), and its
    largest companies as chips; the rows share the page's height."""
    lab, size = tk.BODY, tk.SMALL
    lw = max(min(2.4, box.w * 0.2), max(two_line_width(ln["title"], lab, True) for ln in shown) + 2 * tk.S2 + 0.01)
    vals = [ln["value"] for ln in shown if isinstance(ln.get("value"), (int, float)) and ln["value"] > 0]
    top = max(vals + [ln.get("of") or 0.0 for ln in shown]) if vals else 0.0          # ov r1 (Media: a part of $35.6 bn as long as one of $145.6 bn, on two pages)
    bw = (box.w - lw) * 0.36 if top else 0.0
    vw = max([ms.width(ln.get("display") or "", size, True) for ln in shown] + [0.0]) + tk.S2
    cx0 = box.x + lw + tk.S3 + (bw + vw + tk.S3 if top else 0.0)
    cw_ = box.right - cx0
    gap = tk.S1

    def planned(compact: bool):
        out = []
        for ln in shown:
            th = len(ms.wrap(ln["title"], lab, lw - 2 * tk.S2, True)) * ms.lh(lab)
            ch = ms.lh(size) if ln.get("count") else 0.0
            rows = _chip_rows(ln.get("chips") or [], cw_, size)
            words = None
            if compact and len(rows) > 1:
                # deep206deck (ten guides' parts page ran onto a second page, D2, its rows half the page each): where the rows do not fit
                # the page, a part's largest companies are its first row of chips, and a row of the smaller parts' names (no revenue bar)
                # is one line of words, wrapped, never a chip a line
                if isinstance(ln.get("value"), (int, float)) and ln["value"] > 0:
                    rows = rows[:1]
                else:
                    words = ms.wrap("; ".join(ln.get("chips") or []), size, cw_)
                    rows = []
            body = (len(words) * ms.lh(size) if words else len(rows) * (CHIP_H + tk.S1) - tk.S1) + 2 * tk.S1
            need = max(th + ch + 2 * tk.S1 + (tk.S1 if ch else 0.0), body)
            out.append((ln, th, ch, rows, need, words))
        return out
    plan = planned(False)
    if sum(p[4] for p in plan) + gap * (len(plan) - 1) > box.h + 0.01:
        plan = planned(True)
    total = sum(p[4] for p in plan)
    _fits(sc, vid, total + gap * (len(plan) - 1), box)
    extra = max(0.0, (box.h - total - gap * (len(plan) - 1)) / len(plan))
    extra = min(extra, 0.5)
    y = box.y
    for ln, th, ch, rows, need, words in plan:
        hh = need + extra
        sc.rect(box.x, y, lw, hh, tk.C["chip"], radius=0.04, role="band")
        ty = y + (hh - th - ch - (tk.S1 if ch else 0.0)) / 2
        sc.text(box.x + tk.S2, ty, lw - 2 * tk.S2, ln["title"], lab, h=th, bold=True, color=tk.C["ink"], role="name", max_lines=2)
        if ch:
            sc.text(box.x + tk.S2, ty + th + tk.S1, lw - 2 * tk.S2, ln["count"], size, h=ch, max_lines=1, color=tk.C["muted"], role="label")
        if top:
            bx = box.x + lw + tk.S3
            v = ln.get("value")
            if isinstance(v, (int, float)) and v > 0:
                L = max(0.02, bw * v / top)
                bh = min(0.34, hh * 0.5)
                sc.rect(bx, y + (hh - bh) / 2, L, bh, tk.category(0), role="cat:0", tip=f"{ln['title']}: {ln.get('display') or ''}")
                sc.text(bx + L + tk.S1, y + (hh - ms.lh(size)) / 2, vw, ln.get("display") or "", size, h=ms.lh(size), max_lines=1, bold=True,
                        color=tk.C["ink"], role="value", group=f"{vid}:revenue")
            else:                 # no revenue total for the part: its own reason said (sweep198's size_why), never a blank row
                why = ln.get("why") or "no revenue total"
                wh = len(ms.wrap(why, size, bw + vw)) * ms.lh(size)
                sc.text(bx + tk.S2, y + (hh - wh) / 2, bw + vw, why, size, h=wh, max_lines=2, color=tk.C["muted"], role="note")
            sc.line(bx, y, bx, y + hh, tk.C["line2"], 0.75, role="zero")
        if words:
            wh = len(words) * ms.lh(size)
            sc.text(cx0, y + (hh - wh) / 2, cw_, "; ".join(ln.get("chips") or []), size, h=wh, max_lines=len(words), color=tk.C["ink"],
                    role="label")
        cy = y + (hh - (len(rows) * (CHIP_H + tk.S1) - tk.S1)) / 2
        for r in rows:
            x = cx0
            for name, cw in r:
                sc.rect(x, cy, cw, CHIP_H, tk.C["card"], stroke=tk.C["line"], stroke_w=0.75, radius=0.06, role="chip")
                sc.text(x + tk.S2, cy + (CHIP_H - ms.lh(size)) / 2, cw - 2 * tk.S2, name, size, h=ms.lh(size), max_lines=1,
                        color=tk.C["ink"], role="label")
                x += cw + tk.S1
            cy += CHIP_H + tk.S1
        y += hh + gap
    sc.meta["form"] = "parts"
    return sc


def _chevron(x, y0, w, y1, first: bool) -> list[tuple[float, float]]:
    pts = [(x, y0), (x + w - TIP, y0), (x + w, (y0 + y1) / 2), (x + w - TIP, y1), (x, y1)]
    if not first:
        pts.append((x + TIP, (y0 + y1) / 2))
    return pts


def lanes(items: list[dict], *, w: float, h: float, size: float = tk.SMALL, title: str = "",
          how: str = "A lane a part of the industry: read its steps left to right to see how that part earns.", vid: str = "lanes") -> Scene:
    """items: [{"title", "sub", "color", "steps": [{"title", "text"}]}]. A lane with no steps is drawn as its name alone."""
    sc, box = frame("lanes", w, h, title, how, vid)
    shown = _usable(sc, items)
    if not shown:
        return sc
    if not narrow(w) and not any(ln.get("steps") for ln in shown) and any(ln.get("chips") for ln in shown):
        return _parts(sc, box, shown, vid)
    lab = tk.BODY
    # the name column is as wide as the longest name needs for two lines (L3), from 18% to 35% of the width; past that the lanes are
    # laid out as at the narrow class (each name a band over its steps)
    lw = max(min(2.0, box.w * 0.18), max(two_line_width(ln["title"], lab, True) for ln in shown) + 2 * tk.S2 + 0.01)
    if not narrow(w) and lw <= box.w * 0.35:
        plan = []
        for ln in shown:
            steps = ln.get("steps") or []
            n = max(1, len(steps))
            sx0 = box.x + lw + tk.S2
            cw = (box.right - sx0 - 0.06 * (n - 1)) / n
            need = len(ms.wrap(ln["title"], lab, lw - 2 * tk.S2, True)) * ms.lh(lab) + 2 * tk.S2
            if ln.get("sub") and steps:
                need += len(ms.wrap(ln["sub"], tk.SMALL, lw - 2 * tk.S2)) * ms.lh(tk.SMALL) + tk.S1
            elif ln.get("sub"):            # no steps: the line beside the name, across the lane
                need = max(need, len(ms.wrap(ln["sub"], tk.SMALL, box.right - sx0)) * ms.lh(tk.SMALL) + 2 * tk.S1)
            cells = []
            for k, st in enumerate(steps):
                tw = cw - TIP - (TIP if k else 0) - 2 * tk.S1
                hh = 2 * tk.S1 + len(ms.wrap(st["title"], size, tw, True)) * ms.lh(size)
                if st.get("text"):
                    hh += tk.S1 + len(ms.wrap(st["text"], size, tw)) * ms.lh(size)
                need = max(need, hh)
                cells.append((sx0 + k * (cw + 0.06), cw, tw))
            plan.append((ln, max(0.6, need), cells))
        total = sum(p[1] for p in plan) + tk.S2 * (len(plan) - 1)
        _fits(sc, vid, total, box)
        # round 2: the lanes share the height they are given (each at most LANE_GROW taller), their words centred in them
        extra = min(LANE_GROW, max(0.0, box.h - total - tk.S3 * (len(plan) - 1)) / len(plan))
        plan = [(ln, lh_ + extra, cells) for ln, lh_, cells in plan]
        gap = tk.S2 if len(plan) < 2 else min(tk.S5, max(tk.S2, (box.h - sum(p[1] for p in plan)) / (len(plan) - 1)))
        y = box.y
        for i, (ln, lh_, cells) in enumerate(plan):
            col = ln.get("color") or tk.C["chip"]          # design round 1: one light band, navy words
            sc.rect(box.x, y, lw, lh_, col, radius=0.04, role="band")
            th = len(ms.wrap(ln["title"], lab, lw - 2 * tk.S2, True)) * ms.lh(lab)
            beside = bool(ln.get("sub")) and not ln.get("steps")
            sh = len(ms.wrap(ln["sub"], tk.SMALL, lw - 2 * tk.S2)) * ms.lh(tk.SMALL) if ln.get("sub") and not beside else 0.0
            ty = y + (lh_ - th - (sh + tk.S1 if sh else 0)) / 2
            sc.text(box.x + tk.S2, ty, lw - 2 * tk.S2, ln["title"], lab, h=th, bold=True, color=text_on(col), role="name", max_lines=2)
            if sh:
                sc.text(box.x + tk.S2, ty + th + tk.S1, lw - 2 * tk.S2, ln["sub"], tk.SMALL, h=sh, color=text_on(col), role="label")
            if beside:
                sx0 = box.x + lw + tk.S2
                bh = len(ms.wrap(ln["sub"], tk.SMALL, box.right - sx0)) * ms.lh(tk.SMALL)
                sc.text(sx0, y + (lh_ - bh) / 2, box.right - sx0, ln["sub"], tk.SMALL, h=bh, color=tk.C["ink2"], role="label")
            for k, (st, (sx, cw, tw)) in enumerate(zip(ln.get("steps") or [], cells)):
                sc.poly(_chevron(sx, y, cw, y + lh_, k == 0), tk.C["chip"], role="step")
                tx = sx + (TIP if k else 0) + tk.S1
                ch = len(ms.wrap(st["title"], size, tw, True)) * ms.lh(size)
                ch += (tk.S1 + len(ms.wrap(st["text"], size, tw)) * ms.lh(size)) if st.get("text") else 0.0
                ty0 = y + max(tk.S1, (lh_ - ch) / 2)
                t = sc.text(tx, ty0, tw, st["title"], size, bold=True, color=tk.C["ink"], role="label")
                if st.get("text"):
                    sc.text(tx, ty0 + t.need_h() + tk.S1, tw, st["text"], size, color=tk.C["ink2"], role="label")
            y += lh_ + gap
        return sc
    # narrow (or names too long for a column): each lane's name as a band, its steps numbered one under another (a lane with no steps:
    # its line under the band)
    y = box.y
    need = 0.0
    blocks = []
    for ln in shown:
        th = len(ms.wrap(ln["title"], lab, box.w - 2 * tk.S2, True)) * ms.lh(lab) + 2 * tk.S1
        steps = []
        for st in ln.get("steps") or []:
            line = st["title"] + (f": {st['text']}" if st.get("text") else "")
            steps.append((line, len(ms.wrap(line, size, box.w - 0.3)) * ms.lh(size)))
        sub_h = len(ms.wrap(ln["sub"], size, box.w)) * ms.lh(size) + tk.S1 if ln.get("sub") else 0.0
        hh = th + sub_h + sum(s[1] + tk.S1 for s in steps)
        blocks.append((ln, th, steps, hh))
        need += hh + tk.S2
    _fits(sc, vid, need - tk.S2, box)
    for i, (ln, th, steps, hh) in enumerate(blocks):
        col = ln.get("color") or tk.C["chip"]
        sc.rect(box.x, y, box.w, th, col, radius=0.04, role="band")
        sc.text(box.x + tk.S2, y + tk.S1, box.w - 2 * tk.S2, ln["title"], lab, bold=True, color=text_on(col), role="name", max_lines=2)
        yy = y + th + tk.S1
        if ln.get("sub"):
            t = sc.text(box.x, yy, box.w, ln["sub"], size, color=tk.C["ink2"], role="label")
            yy += t.need_h() + tk.S1
        for k, (line, sh) in enumerate(steps):
            sc.text(box.x, yy, 0.26, f"{k + 1}", size, h=ms.lh(size), bold=True, color=tk.C["ink2"], role="label")
            sc.text(box.x + 0.3, yy, box.w - 0.3, line, size, h=sh, color=tk.C["ink2"], role="label")
            yy += sh + tk.S1
        y += hh + tk.S2
    return sc


def nodes(items: list[dict], *, w: float, h: float, title: str = "",
          how: str = "The parts in the order goods and money pass through them, first to last.", vid: str = "nodes") -> Scene:
    """items: [{"title", "text"}] in order. Wide: numbered stops on one line across; narrow: down the page."""
    sc, box = frame("nodes", w, h, title, how, vid)
    shown = _usable(sc, items)
    if not shown:
        return sc
    n = len(shown)
    d = 0.42
    size = tk.SMALL
    across = not narrow(w)
    nsize = tk.BODY
    if across:              # across while every name fits two lines under its stop (at 12 pt, else 11 pt); else down the page
        iw = box.w / n - tk.S2
        fits = [z for z in (tk.BODY, tk.SMALL) if all(ms.fit_lines(it.get("title") or "", z, iw, 2, True)[1] for it in shown)]
        across = bool(fits)
        nsize = fits[0] if fits else tk.BODY
    sc.meta["orientation"] = "across" if across else "down"
    if across:
        cw = box.w / n
        cy = box.y + d / 2
        if n > 1:
            sc.line(box.x + cw / 2, cy, box.right - cw / 2, cy, tk.C["line2"], 2.0, role="spine")
        need = 0.0
        for i, it in enumerate(shown):
            cx = box.x + i * cw + cw / 2
            col = tk.C["bar"]                           # numbered stops: the order is the point; one ink
            sc.circle(cx, cy, d / 2, col, role="step")
            sc.text(cx - d / 2, cy - ms.lh(tk.BODY) / 2, d, str(i + 1), tk.BODY, h=ms.lh(tk.BODY), bold=True, color=text_on(col),
                    align="center", role="number")
            iw = cw - tk.S2
            y = box.y + d + tk.S2
            t = sc.text(box.x + i * cw + tk.S1, y, iw, it.get("title") or "", nsize, bold=True, align="center", color=tk.C["ink"],
                        role="name", max_lines=2)
            y += t.need_h() + tk.S1
            if it.get("text"):
                t2 = sc.text(box.x + i * cw + tk.S1, y, iw, it["text"], size, align="center", color=tk.C["ink2"], role="label")
                y += t2.need_h()
            need = max(need, y - box.y)
        _fits(sc, vid, need, box)
        return sc
    tw = box.w - d - tk.S3
    rows = []
    for it in shown:
        th = len(ms.wrap(it.get("title") or "", tk.BODY, tw, True)) * ms.lh(tk.BODY)
        xh = len(ms.wrap(it["text"], size, tw)) * ms.lh(size) + tk.S1 if it.get("text") else 0.0
        rows.append(max(d, th + xh))
    gap = tk.S2 if n < 2 else max(tk.S2, min(tk.S5, (box.h - sum(rows)) / (n - 1)))
    _fits(sc, vid, sum(rows) + tk.S2 * (n - 1), box)
    if n > 1:
        last_y = box.y + sum(rows[:-1]) + gap * (n - 1) + d / 2
        sc.line(box.x + d / 2, box.y + d / 2, box.x + d / 2, last_y, tk.C["line2"], 2.0, role="spine")
    y = box.y
    for i, (it, rh) in enumerate(zip(shown, rows)):
        col = tk.C["bar"]
        sc.circle(box.x + d / 2, y + d / 2, d / 2, col, role="step")
        sc.text(box.x, y + (d - ms.lh(tk.BODY)) / 2, d, str(i + 1), tk.BODY, h=ms.lh(tk.BODY), bold=True, color=text_on(col), align="center",
                role="number")
        t = sc.text(box.x + d + tk.S3, y, tw, it.get("title") or "", tk.BODY, bold=True, color=tk.C["ink"], role="name", max_lines=2)
        if it.get("text"):
            sc.text(box.x + d + tk.S3, y + t.need_h() + tk.S1, tw, it["text"], size, color=tk.C["ink2"], role="label")
        y += rh + gap
    return sc
