"""guide201 (owner, 19 Dec: "pictorial depiction is the fastest and easiest way to understand"; "Drawn icons and simple illustrations of the
steps"): the guide's illustrated pictures, beside viz/diagram's word cards.

- icon_cards: items as cards, each led by its drawn icon (viz/icons) on a disc at its left: the products and their buyers, the product
  types, the cost lines, what moves the industry, the words to know;
- step_flow: how the product is made and reaches its buyer, as icon circles joined by arrows, each with its name and one plain line under
  it; the rows wrap and balance (seven steps: four, then three, centred), an arrow turning down between rows; at the narrow class the steps
  run down the page.

Both take the largest sizes at which every item fits the height given and share what height is left; words are wrapped whole and what does
not fit is reported (L1), never cut. An item with neither a name nor a line is dropped and named; an icon key the library does not draw is
drawn as a neutral dot and counted (viz/icons.draw)."""
from __future__ import annotations

import math

from ..layout import measure as ms
from ..layout import tokens as tk
from ..layout.scene import Scene
from . import icons as I
from .base import frame, narrow
from .diagram import _fits, _usable

CARD_GROW = (18.0, 16.0, 15.0, 14.0, 13.0, 12.0, 11.0)      # an icon card's name size, the largest that fits (its line a point under, 11 pt at least)
ICON_D = (1.0, 0.9, 0.78, 0.66, 0.56, 0.46, 0.4)           # an icon card's disc, the largest that suits its card
CARD_WELL = 13.0                            # R217: under this a wide row of cards gives way to fewer columns
CARD_SPARE = 1.0                            # the most a row of cards grows by to share the height given


def _words(it: dict, size: float, tw: float) -> list[tuple[str, str, float, bool]]:
    out = []
    if it.get("title"):
        out.append(("title", it["title"], size, True))
    if it.get("text"):
        out.append(("text", it["text"], max(tk.SMALL, size - 1), False))
    if it.get("sub"):
        out.append(("sub", it["sub"], tk.SMALL, False))
    return out


def _words_h(it: dict, size: float, tw: float) -> float:
    ws = _words(it, size, tw)
    return sum(len(ms.wrap(t, z, tw, b)) * ms.lh(z) for _, t, z, b in ws) + tk.S1 * max(0, len(ws) - 1)


def icon_cards(items: list[dict], *, w: float, h: float, cols: int = 0, title: str = "",
               how: str = "Each card is one item: its drawing, its name and what it is.", vid: str = "icon_cards") -> Scene:
    """items [{"icon", "title", "text", "sub"}]; `cols` columns at the wide class (by the count when 0), one at the narrow class."""
    sc, box = frame("icon_cards", w, h, title, how, vid)
    shown = _usable(sc, items)
    if not shown:
        return sc
    n = len(shown)
    if narrow(w):
        cols = 1
    elif not cols:
        cols = n if n <= 3 else 2 if n == 4 else 3 if n <= 9 else 4 if n <= 12 else 5
    cols = max(1, min(cols, n))
    gx = gy = tk.S3

    def pad_of(size):          # a card set small (12 pt or under) keeps less air round its words
        return tk.S3 if size > 12 else tk.S2

    def layout(cols, size, d):
        """(the rows' heights, whether every word keeps whole) of the cards in `cols` columns."""
        pad = pad_of(size)
        tw = (box.w - gx * (cols - 1)) / cols - 2 * pad - d - tk.S3
        if tw < 0.5:
            return None, False
        hs = [max(d, _words_h(it, size, tw)) + 2 * pad for it in shown]
        whole = not any(ms.cut_words(s, z, tw, b) for it in shown for _, s, z, b in _words(it, size, tw))
        return [max(hs[k:k + cols]) for k in range(0, n, cols)], whole

    def best(cols):
        """(size, disc, the rows' heights) of the largest cards in `cols` columns that fit the height with every word whole; None when none does."""
        for size in CARD_GROW:
            for d in ICON_D:
                if d > (box.w - gx * (cols - 1)) / cols * 0.3 and d != ICON_D[-1]:
                    continue
                rh, whole = layout(cols, size, d)
                if whole and sum(rh) + gy * (len(rh) - 1) <= box.h + 1e-6:
                    return size, d, rh
        return None

    # R217 (the owner, 24 Dec: "Chemic als", "electrici ty" in six cards across a page): the columns asked for where every word keeps whole in them at
    # a size that reads well (CARD_WELL); else the columns that set the words largest, an even block before a row left short
    plan = best(cols)
    if plan is None or plan[0] < CARD_WELL and cols > 3:
        others = [(p[0], n % c == 0, c, p) for c in range(1, cols + 1) if (p := best(c))]
        if others:
            _s, _even, cols, plan = max(others, key=lambda o: o[:3])
        else:                                             # too much for the height in any: the columns whose words hold, said by _fits
            cols = next((c for c in range(cols, 0, -1) if layout(c, CARD_GROW[-1], ICON_D[-1])[1]), 1)
            plan = (CARD_GROW[-1], ICON_D[-1], layout(cols, CARD_GROW[-1], ICON_D[-1])[0])
    size, d, rh = plan
    rows = len(rh)
    cw = (box.w - gx * (cols - 1)) / cols
    pad = pad_of(size)
    _fits(sc, vid, sum(rh) + gy * (rows - 1), box)
    spare = box.h - sum(rh) - gy * (rows - 1)
    if spare > 0:
        rh = [x + min(spare / rows, CARD_SPARE) for x in rh]
    y = box.y + max(0.0, (box.h - sum(rh) - gy * (rows - 1)) / 2)     # what height is still left: above and below the cards alike
    for r in range(rows):
        for c in range(cols):
            k = r * cols + c
            if k >= n:
                break
            it = shown[k]
            x = box.x + c * (cw + gx)
            tw = cw - 2 * pad - d - tk.S3
            sc.rect(x, y, cw, rh[r], tk.C["card"], stroke=tk.C["line"], stroke_w=0.75, radius=0.06, role="tile")
            wh = _words_h(it, size, tw)
            body = max(d, wh)
            top = y + max(pad, (rh[r] - body) / 2)
            I.draw(sc, it.get("icon"), x + pad + d / 2, top + d / 2, d)
            yy = top + (body - wh) / 2
            for key, t, z, b in _words(it, size, tw):
                got = sc.text(x + pad + d + tk.S3, yy, tw, t, z, bold=b,
                              color=tk.C["ink"] if key == "title" else tk.C["ink2"] if key == "text" else tk.C["muted"], role="label")
                yy += got.need_h() + tk.S1
        y += rh[r] + gy
    sc.meta["cols"] = cols
    sc.meta["form"] = "icon_cards"
    return sc


STEP_CELL = 1.75            # the narrowest a step of the flow is laid out in, across
STEP_D = (1.4, 1.25, 1.1, 1.0, 0.9, 0.8, 0.7, 0.6, 0.5)
STEP_SIZES = (18.0, 16.0, 15.0, 14.0, 13.0, 12.0)
ROW_GAP = 0.42              # the least room between two rows of the flow (the arrow that turns runs in it)
ARROW_W = 1.6


ASK_GROW = (20.0, 18.0, 16.0, 15.0, 14.0, 13.0, 12.0, 11.0)     # a question's size, the largest at which every row fits (its answer a point under)
ASK_SPLIT = 0.46                            # the question's share of a row; what a sound answer looks like takes the rest


def question_rows(items: list[dict], *, w: float, h: float, title: str = "",
                  how: str = "Each row is one question to ask and what a sound answer looks like.", vid: str = "icons") -> Scene:
    """rel247 (the live Private banks guide's page of three questions, half of it empty): a sheet of questions, a row each across the page and as
    tall as the page gives it: the question at the left beside its mark, what a sound answer looks like (and the industry's median) on a panel
    at the right. items [{"icon", "title", "text", "sub"}]; a question with no answer line takes its whole row, and the narrow class stacks the two."""
    sc, box = frame("icons", w, h, title, how, vid)
    shown = _usable(sc, items)
    if not shown:
        return sc
    shown = [it if it.get("title") else {**it, "title": it.get("text"), "text": ""} for it in shown]       # a question of the figures' own is one line
    n, gy, pad = len(shown), tk.S2, tk.S3
    split = not narrow(w) and any(it.get("text") for it in shown)
    lw = box.w * ASK_SPLIT if split else box.w

    def halves(it, size, d):
        """((the question, size, width, height), [(key, words, size, height)], the answer's width) of one row."""
        qw = (lw if it.get("text") or not split else box.w) - 2 * pad - d - tk.S3
        aw = box.w - lw - 2 * pad if split else qw
        q = it.get("title") or ""
        rest = [(k, t, z, len(ms.wrap(t, z, aw, b)) * ms.lh(z)) for k, t, z, b in _words({**it, "title": ""}, size, aw)]
        return (q, size, qw, len(ms.wrap(q, size, qw, True)) * ms.lh(size) if q else 0.0), rest, aw

    def need(it, size, d):
        q, rest, _aw = halves(it, size, d)
        rh = sum(r[3] for r in rest) + tk.S1 * max(0, len(rest) - 1)
        return max(d, q[3], rh) + 2 * tk.S2 if split else max(d, q[3] + (tk.S1 + rh if rest else 0.0)) + 2 * tk.S2
    plan = None
    for size in ASK_GROW:
        for d in ICON_D:
            hs = [need(it, size, d) for it in shown]
            whole = not any(ms.cut_words(it.get("title") or "", size, halves(it, size, d)[0][2], True)
                            or any(ms.cut_words(t, z, halves(it, size, d)[2], False) for _k, t, z, _h in halves(it, size, d)[1]) for it in shown)
            if whole and max(hs) * n + gy * (n - 1) <= box.h + 1e-6:
                plan = (size, d, hs)
                break
        if plan:
            break
    size, d, hs = plan or (ASK_GROW[-1], ICON_D[-1], [need(it, ASK_GROW[-1], ICON_D[-1]) for it in shown])
    _fits(sc, vid, sum(hs) + gy * (n - 1), box)
    if plan:                                  # every row alike, and together the height given
        hs = [(box.h - gy * (n - 1)) / n] * n
    y = box.y
    for it, rh in zip(shown, hs):
        (q, _z, qw, qh), rest, aw = halves(it, size, d)
        sc.rect(box.x, y, box.w, rh, tk.C["card"], stroke=tk.C["line"], stroke_w=0.75, radius=0.06, role="tile")
        ah = sum(r[3] for r in rest) + tk.S1 * max(0, len(rest) - 1)
        body = qh if split or not rest else qh + tk.S1 + ah
        I.draw(sc, it.get("icon") or "question", box.x + pad + d / 2, y + rh / 2, d)
        tx, ty = box.x + pad + d + tk.S3, y + (rh - body) / 2
        if q:
            sc.text(tx, ty, qw, q, size, h=qh, bold=True, color=tk.C["ink"], role="label")
        if split and rest:
            sc.rect(box.x + lw, y, box.w - lw, rh, tk.C["chip"], radius=0.06, role="band")
            sc.rect(box.x + lw, y, 0.1, rh, tk.C["chip"], role="band")          # its inner edge square, against the question
        ax, ay = (box.x + lw + pad, y + (rh - ah) / 2) if split else (tx, ty + qh + tk.S1)
        for key, t, z, hh in rest:
            sc.text(ax, ay, aw, t, z, h=hh, color=tk.C["ink2"] if key == "text" else tk.C["muted"], role="label")
            ay += hh + tk.S1
        y += rh + gy
    sc.meta["form"] = "questions"
    return sc


def _arrow(sc: Scene, x1, y1, x2, y2, col, head=0.085) -> None:
    sc.line(x1, y1, x2, y2, col, ARROW_W, role="arrow")
    a = math.atan2(y2 - y1, x2 - x1)
    c, s = math.cos(a), math.sin(a)
    sc.poly([(x2 + 0.02 * c, y2 + 0.02 * s), (x2 - head * c + head * 0.6 * s, y2 - head * s - head * 0.6 * c),
             (x2 - head * c - head * 0.6 * s, y2 - head * s + head * 0.6 * c)], col, role="arrow")


def step_flow(items: list[dict], *, w: float, h: float, title: str = "",
              how: str = "Read the steps in order, left to right and row by row: each circle is one step, with its name and what happens "
                         "there.", vid: str = "step_flow") -> Scene:
    """items [{"icon", "title", "text"}] in order."""
    sc, box = frame("step_flow", w, h, title, how, vid)
    shown = _usable(sc, items)
    if not shown:
        return sc
    n = len(shown)
    col, disc = tk.C["muted"], tk.C["bar"]
    if narrow(w):
        d = 0.5
        tw = box.w - d - tk.S3
        hs = []
        for it in shown:
            hh = len(ms.wrap(it.get("title") or "", tk.BODY, tw, True)) * ms.lh(tk.BODY)
            if it.get("text"):
                hh += tk.S1 + len(ms.wrap(it["text"], tk.SMALL, tw)) * ms.lh(tk.SMALL)
            hs.append(max(d, hh))
        gap = max(tk.S3, min(0.5, (box.h - sum(hs)) / max(1, n - 1)))
        _fits(sc, vid, sum(hs) + tk.S3 * (n - 1), box)
        y = box.y
        for i, (it, hh) in enumerate(zip(shown, hs)):
            if i < n - 1:
                _arrow(sc, box.x + d / 2, y + d + 0.05, box.x + d / 2, y + hh + gap - 0.05, col)
            I.draw(sc, it.get("icon"), box.x + d / 2, y + d / 2, d, disc=disc, ink=tk.C["white"])
            t = sc.text(box.x + d + tk.S3, y, tw, it.get("title") or "", tk.BODY, bold=True, color=tk.C["ink"], role="name")
            if it.get("text"):
                sc.text(box.x + d + tk.S3, y + t.need_h() + tk.S1, tw, it["text"], tk.SMALL, color=tk.C["ink2"], role="label")
            y += hh + gap
        sc.meta["orientation"] = "down"
        return sc
    cap = max(1, int(box.w // STEP_CELL))
    nrows = -(-n // cap)
    per = -(-n // nrows)
    rows_ = [shown[i:i + per] for i in range(0, n, per)]
    cw = box.w / per
    tw = cw - 2 * tk.S2

    def row_h(row, d, ts):
        hh = 0.0
        for it in row:
            x = len(ms.wrap(it.get("title") or "", ts, tw, True)) * ms.lh(ts)
            if it.get("text"):
                x += tk.S1 + len(ms.wrap(it["text"], max(tk.SMALL, ts - 1), tw)) * ms.lh(max(tk.SMALL, ts - 1))
            hh = max(hh, x)
        return d + tk.S3 + hh
    pick = None
    for ts in STEP_SIZES:
        for d in STEP_D:
            if d > cw * 0.62:
                continue
            hs = [row_h(r, d, ts) for r in rows_]
            if sum(hs) + ROW_GAP * (len(rows_) - 1) <= box.h + 1e-6:
                pick = (ts, d, hs)
                break
        if pick:
            break
    if pick is None:
        ts, d = STEP_SIZES[-1], STEP_D[-1]
        pick = (ts, d, [row_h(r, d, ts) for r in rows_])
    ts, d, hs = pick
    _fits(sc, vid, sum(hs) + ROW_GAP * (len(rows_) - 1), box)
    spare = max(0.0, box.h - sum(hs) - ROW_GAP * (len(rows_) - 1))
    gap = ROW_GAP + (min(spare / 2, 0.45) if len(rows_) > 1 else 0.0)
    used = sum(hs) + gap * (len(rows_) - 1)
    y = box.y + max(0.0, (box.h - used) / 2)
    prev = None                     # the last circle of the row before: (cx, cy, the turn's x)
    for r, row in enumerate(rows_):
        x0 = box.x + (box.w - cw * len(row)) / 2
        cy = y + d / 2
        centres = [x0 + cw * (i + 0.5) for i in range(len(row))]
        if prev is not None:        # the arrow turning down from the row before: right, down, left above this row, down into its first
            px, py, turn = prev
            mid = y - gap / 2
            sc.line(px + d / 2 + 0.06, py, turn, py, col, ARROW_W, role="arrow")
            sc.line(turn, py, turn, mid, col, ARROW_W, role="arrow")
            sc.line(turn, mid, centres[0], mid, col, ARROW_W, role="arrow")
            _arrow(sc, centres[0], mid, centres[0], y - 0.06, col)
        for i, (it, cx) in enumerate(zip(row, centres)):
            if i < len(row) - 1:
                _arrow(sc, cx + d / 2 + 0.08, cy, centres[i + 1] - d / 2 - 0.08, cy, col)
            I.draw(sc, it.get("icon"), cx, cy, d, disc=disc, ink=tk.C["white"])
            yy = y + d + tk.S3
            t = sc.text(cx - tw / 2, yy, tw, it.get("title") or "", ts, bold=True, align="center", color=tk.C["ink"], role="name")
            if it.get("text"):
                sc.text(cx - tw / 2, yy + t.need_h() + tk.S1, tw, it["text"], max(tk.SMALL, ts - 1), align="center", color=tk.C["ink2"],
                        role="label")
        prev = (centres[-1], cy, min(box.right - 0.03, centres[-1] + cw / 2 - 0.03))
        y += hs[r] + gap
    sc.meta["orientation"] = "across"
    sc.meta["rows"] = [len(r) for r in rows_]
    return sc
