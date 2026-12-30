"""What every visual shares: the frame (title, the one-line "how to read", the plot box), axis ticks (v1 deck.py nice_ticks), zero-based
scales, and label placement that tries each candidate position in turn, draws a leader line when a label moves off its mark, and reports
a collision only when no candidate is free."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

from ..layout import measure as ms
from ..layout import tokens as tk
from ..layout.grid import Box
from ..layout.scene import Dropped, Scene, Text

HOW = tk.SMALL
# ui197: the visuals whose "how to read" is a key to their marks (printed under them); every other visual's labels say what it shows
KEYED = frozenset({"layer_bars", "who_sells_what", "valuation", "margin_growth", "flag_strip", "scorecard"})


PERIOD = re.compile(r"^(?:(?:Q[1-4]|H[12]|9M)\s*)?(?:FY\s?'?\d{2,4}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+'?\d{2,4}|"
                    r"(?:19|20)\d{2}(?:-\d{2})?)$", re.I)


def periods(groups: list[dict]) -> bool:
    """Whether the bars are one whole over time (each group named by a period: "Mar 2025", "FY26", "Q1 FY26", "2024"), not several
    wholes side by side."""
    return len(groups) > 1 and all(PERIOD.match(str(g.get("name") or "").strip()) for g in groups)


def nice_ticks(lo: float, hi: float, n: int = 4) -> list[float]:
    """Round axis ticks from lo to hi (about n of them)."""
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / max(1, n)
    mag = 10 ** math.floor(math.log10(raw))
    step = next(s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw)
    start = math.floor(lo / step + 1e-9) * step
    out, t = [], start
    while len(out) < 12:
        out.append(round(t, 10))
        if t >= hi - 1e-9:
            break
        t += step
    return out


def zero_domain(values: list[float]) -> tuple[float, float]:
    """A bar scale's domain: always includes zero (bars start at zero), never empty."""
    lo, hi = min([0.0] + list(values)), max([0.0] + list(values))
    if hi - lo < 1e-12:
        hi = lo + 1.0
    return lo, hi


def fmt(v: float | None, unit: str = "", dp: int = 1) -> str:
    """A display number with a fixed precision (the docs formatter supplies display strings; this is only the visuals' fallback)."""
    if v is None:
        return "n.a."
    s = f"{v:,.{dp}f}".replace("-", "\u2212")            # ov r1: an axis's "-50%" beside figures that print "−50%": one minus sign everywhere
    return f"{s}{unit}" if unit in ("%", "x") else f"{s} {unit}".strip()


NARROW = 6.0             # a visual narrower than this is laid out for the narrow width class (tokens.json `width_classes`)


def narrow(w: float) -> bool:
    return w < NARROW


def how_lines(w: float) -> int:
    """The "how to read" is one sentence: a line at the wide class for the library's own; a longer one a document brings (a lens note)
    wraps to two, and to three at a narrow width (never cut, never dropped)."""
    return 2 if not narrow(w) else 3


def frame(kind: str, w: float, h: float, title: str = "", how: str = "", vid: str = "") -> tuple[Scene, Box]:
    """A visual's scene with its title on top and the plot box under it; its "how to read" kept on the scene (ui197: not printed)."""
    sc = Scene(w, h, kind=kind, id=vid or kind, title=title, how_to_read=how)
    sc.meta["width_class"] = "narrow" if narrow(w) else "wide"
    top, bottom = 0.0, h
    if title:
        t = sc.text(0, 0, w, title, tk.BODY, bold=True, max_lines=2, color=tk.C["ink2"], role="title")
        top = t.need_h() + tk.S2
    if how and kind in KEYED:
        lines = ms.wrap(how, HOW, w)
        hh = len(lines) * ms.lh(HOW)
        sc.text(0, h - hh, w, how, HOW, max_lines=how_lines(w), color=tk.C["muted"], role="how")
        bottom = h - hh - tk.S2
    elif not how:
        sc.overflow.append(f"{sc.id}: no 'how to read' line")
    # ui197 (the owner, of a sentence under every chart: the v1 decks had "very little meta-text"): the "how to read" stays the visual's
    # own (the scene carries it, the web's hover reads it, the gates still ask every visual for one) but is printed under it only where
    # its marks mean something no label on it says (KEYED: a whisker's range, a ring for "does not sell", a dot's colour)
    return sc, Box(0, top, w, max(0.0, bottom - top))


def drop(sc: Scene, member: str, why: str) -> None:
    sc.dropped.append(Dropped(member, why))


def show(v: float | None, display: str | None = None, unit: str = "", dp: int = 1) -> str:
    """What a value prints: the display string it came with (builder B's formatter, the same string everywhere: C2), else `fmt`."""
    return str(display) if display not in (None, "") else fmt(v, unit, dp)


def note(sc: Scene, box: Box, text: str, at: str = "bottom") -> Box:
    """A muted note line (members with no figure, what "Other" holds) at the bottom (or top) of `box`; the box that is left."""
    if not text:
        return box
    nh = ms.text_height([text], tk.SMALL, box.w)
    y = box.bottom - nh if at == "bottom" else box.y
    sc.text(box.x, y, box.w, text, tk.SMALL, color=tk.C["muted"], role="note")
    return box.top(box.h - nh - tk.S2) if at == "bottom" else box.below(nh, tk.S2)


def names_note(prefix: str, names: list[str], most: int = 6) -> str:
    """'No figure: A, B and 3 more' style lines, so a dropped member is named on the visual itself, not only in the scene."""
    if not names:
        return ""
    head = ", ".join(names[:most])
    return f"{prefix}: {head}" + (f" and {len(names) - most} more" if len(names) > most else "")


# ---------- name columns ----------

def two_line_width(name: str, size: float, bold: bool = False) -> float:
    """The narrowest width at which `name` takes at most two lines with every word whole."""
    lo = max((ms.width(wd, size, bold) for wd in str(name).split()), default=0.0) + 0.005
    hi = ms.width(name, size, bold) + 0.005
    if ms.fit_lines(name, size, lo, 2, bold)[1]:
        return lo
    for _ in range(20):
        mid = (lo + hi) / 2
        if ms.fit_lines(name, size, mid, 2, bold)[1]:
            hi = mid
        else:
            lo = mid
    return hi


def name_column(names: list[str], w: float, size: float = tk.SMALL, most: float = 0.45) -> tuple[str, float]:
    """Where a row chart's names go: ("left", column width) when every name fits two lines in at most `most` of the width (one line
    when it can), else ("above", w): each name on its own line(s) over its row, the full width, never cut (L3: names at most 2 lines)."""
    if not names:
        return "left", 0.5
    one = max(ms.width(n, size) for n in names) + tk.S2
    if one <= w * min(most, 0.36):
        return "left", one
    two = max(two_line_width(n, size) for n in names) + tk.S2
    if two <= w * most:
        return "left", max(two, min(one, w * 0.36))
    return "above", w


# ---------- legends ----------

SW = 0.14                 # a legend swatch


def _legend_rows(entries: list[tuple[str, str]], w: float, size: float) -> list[list[tuple[str, str, float]]]:
    rows: list[list[tuple[str, str, float]]] = [[]]
    x = 0.0
    for label, color in entries:
        ew = SW + tk.S1 + min(ms.width(label, size), w - SW - tk.S1)
        if rows[-1] and x + ew > w + 1e-6:
            rows.append([])
            x = 0.0
        rows[-1].append((label, color, ew))
        x += ew + tk.S3
    return rows


def legend_height(entries: list[tuple[str, str]], w: float, size: float = tk.SMALL) -> float:
    if not entries:
        return 0.0
    rows = _legend_rows(entries, w, size)
    return sum(max(len(ms.wrap(lb, size, ew - SW - tk.S1)) for lb, _c, ew in r) * ms.lh(size) for r in rows) + (len(rows) - 1) * tk.S1


def legend(sc: Scene, box: Box, entries: list[tuple[str, str]], size: float = tk.SMALL) -> Box:
    """Swatches with their labels in rows across the top of `box` (a label wider than the box wraps; nothing is cut). The box left."""
    if not entries:
        return box
    y = box.y
    for r in _legend_rows(entries, box.w, size):
        x = box.x
        rh = 0.0
        for k, (label, color, ew) in enumerate(r):
            sc.rect(x, y + (ms.lh(size) - SW) / 2, SW, SW, color, role=f"legend:{color}")
            t = sc.text(x + SW + tk.S1, y, ew - SW - tk.S1 + 0.002, label, size, color=tk.C["ink2"], role="legend")
            rh = max(rh, t.need_h())
            x += ew + tk.S3
        y += rh + tk.S1
    used = y - tk.S1 - box.y
    return box.below(used, tk.S2)


# ---------- category axis labels (the narrow class shortens them without hiding any) ----------

def axis_labels(labels: list[str], slot: float, size: float = tk.SMALL, short: dict[str, str] | None = None) -> dict:
    """How a category axis prints `labels` under slots `slot` wide, the first way that shows every label whole:
      1. "full": each label on one line;
      2. "grouped": a label "<head> <tail>" (Q1 FY24, Dec 2024) prints its head under its slot and each run of a shared tail once,
         centred under the run (Q1 Q2 Q3 Q4 over one FY24): every label is still read whole;
      3. "short": the short-label dictionary's forms on one line (the dictionary only: never a cut word);
      4. "stacked": each label on up to two lines, words whole;
      5. "overflow": none of these fit; labels drawn whole and the miss reported (L1), never cut.
    Returns {"mode", "lines": [[str]] per label, "groups": [(first, last, tail)], "rows": lines the axis takes}."""
    room = slot - 0.02
    one = [ms.width(lb, size) <= room for lb in labels]
    if all(one):
        return {"mode": "full", "lines": [[lb] for lb in labels], "groups": [], "rows": 1}
    parts = [lb.rsplit(" ", 1) if " " in lb else [lb, ""] for lb in labels]
    if all(t for _h, t in parts) and all(ms.width(h, size) <= room for h, _t in parts):
        groups, start = [], 0
        for i in range(1, len(parts) + 1):
            if i == len(parts) or parts[i][1] != parts[start][1]:
                groups.append((start, i - 1, parts[start][1]))
                start = i
        if any(b > a for a, b, _t in groups) and all(ms.width(t, size) <= slot * (b - a + 1) - 0.02 for a, b, t in groups):
            return {"mode": "grouped", "lines": [[h] for h, _t in parts], "groups": groups, "rows": 2}
    if short:
        sl = [short.get(lb, lb) for lb in labels]
        if all(ms.width(x, size) <= room for x in sl):
            return {"mode": "short", "lines": [[x] for x in sl], "groups": [], "rows": 1}
    st = [ms.wrap(lb, size, room) for lb in labels]
    if all(len(x) <= 2 and not ms.breaks_words(lb, size, room) for x, lb in zip(st, labels)):
        return {"mode": "stacked", "lines": st, "groups": [], "rows": max(len(x) for x in st)}
    return {"mode": "overflow", "lines": [[lb] for lb in labels], "groups": [], "rows": 1}


def draw_axis_labels(sc: Scene, ax: dict, x0: float, slot: float, y: float, size: float = tk.SMALL, vid: str = "") -> float:
    """Draw `axis_labels`' result under slots starting at x0; returns the height used."""
    lh = ms.lh(size)
    for i, lines in enumerate(ax["lines"]):
        cx = x0 + slot * i
        sc.add(Text(cx, y, slot, len(lines) * lh, lines, size, tk.C["ink2"], align="center", role="name"))
    used = ax["rows"] * lh if ax["mode"] != "grouped" else lh
    for a, b, tail in ax["groups"]:
        gx, gw = x0 + slot * a, slot * (b - a + 1)
        sc.line(gx + 0.03, y + lh + 0.02, gx + gw - 0.03, y + lh + 0.02, tk.C["line2"], 0.6, role="bracket")
        sc.add(Text(gx, y + lh + 0.04, gw, lh, [tail], size, tk.C["muted"], align="center", role="name"))
    if ax["groups"]:
        used = 2 * lh + 0.04
    if ax["mode"] == "overflow":
        sc.overflow.append(f"{vid or sc.id}: category labels do not fit {slot:.2f} in slots ({', '.join(lb for (lb,) in ax['lines'])[:60]})")
    return used


@dataclass
class Label:
    text: str
    size: float
    anchor: tuple[float, float]                 # the mark the label belongs to
    candidates: list[tuple[float, float, str]]  # (x, y-top, align) positions to try, nearest first
    color: str = tk.C["ink2"]
    bold: bool = False
    role: str = "label"
    group: str = ""
    optional: bool = False                      # a label the visual chose to add (not one asked for): left off when no place is free
    tag: str = ""                               # what the label belongs to (for the caller to name a label left off)


def place_labels(sc: Scene, labels: list[Label], obstacles: list[Box] | None = None, area: Box | None = None,
                 lines: list[tuple] | None = None, near: int | None = None) -> list[Label]:
    """Each label at its first candidate position free of the labels already placed (in this call, and the scene's value labels), the
    obstacles and the area's edges; a leader line
    from its mark when it is not at its first position; a collision reported when none is free (drawn at its first position, kept
    inside the area). An optional label with no free place is left off (its mark keeps its hover text); returns the labels left off
    (the caller names them elsewhere, e.g. in a note line)."""
    from ..layout.scene import Text
    placed: list[Box] = list(obstacles or []) + [it.ink() for it in sc.items if isinstance(it, Text) and any(ln.strip() for ln in it.lines)]
    area = area or Box(0, 0, sc.w, sc.h)
    skipped: list[Label] = []
    leads: list[tuple] = []
    for lb in labels:
        w = ms.width(lb.text, lb.size, lb.bold)
        h = ms.lh(lb.size)

        def box(c, w=w, h=h):
            x, y, al = c
            x0 = x if al == "left" else x - w if al == "right" else x - w / 2
            return Box(x0, y, w, h)

        choice = None
        cands = lb.candidates[:near] if near and lb.optional else lb.candidates
        # round 4: with `lines`, a place clear of the lines and of other leaders first; a label asked for (not optional) then takes any
        # place free of labels and dots, as before
        tiers = ((lines, True), ([], True), (None, False)) if lines is not None and not lb.optional else \
            (((lines, True),) if lines is not None else ((None, False),))
        for rules, strict in tiers:         # clear of the rules and other leaders; then of other leaders only; then as before
            for k, c in enumerate(cands):
                b = box(c)
                if area.contains(b) and not any(b.overlaps(p) for p in placed) and (not strict or _clear(lb.anchor, b, k, placed, rules, leads)):
                    choice = (k, c, b)
                    break
            if choice is not None:
                break
        if choice is None:
            if lb.optional:
                skipped.append(lb)
                continue
            c = lb.candidates[0]
            b = box(c)
            b = Box(min(max(b.x, area.x), area.right - b.w), min(max(b.y, area.y), area.bottom - b.h), b.w, b.h)
            choice = (0, c, b)
            sc.collisions.append(f"'{lb.text}' has no free place")
        k, c, b = choice
        placed.append(b)
        if k > 0:
            ax, ay = lb.anchor
            tx, ty = _leader_end(lb.anchor, b)
            sc.line(ax, ay, tx, ty, tk.C["muted"], 0.5, role="leader")
            leads.append((ax, ay, tx, ty))
        sc.text(b.x, b.y, w + 0.002, lb.text, lb.size, h=h, color=lb.color, bold=lb.bold, role=lb.role, group=lb.group)
    return skipped


def _leader_end(anchor: tuple[float, float], b: Box) -> tuple[float, float]:
    ax, ay = anchor
    return min(max(ax, b.x), b.right), (b.y if ay < b.y else min(ay, b.bottom))


def _clear(anchor: tuple[float, float], b: Box, k: int, placed: list[Box], lines: list[tuple], leads: list[tuple]) -> bool:
    """Round 4 (`lines` given: the scatter): a label place is free only when its box crosses none of the visual's own lines (the medians)
    and, away from its mark, its leader runs through no other label or dot (its own dot aside) and crosses no other leader."""
    from ..layout.scene import seg_hits_box, segs_cross
    if any(seg_hits_box(*ln, b, 0.0) for ln in lines):
        return False
    if k == 0:
        return True
    ax, ay = anchor
    seg = (ax, ay, *_leader_end(anchor, b))
    for p in placed:
        if p.x - 0.01 <= ax <= p.right + 0.01 and p.y - 0.01 <= ay <= p.bottom + 0.01:
            continue                                     # its own dot
        if seg_hits_box(*seg, p, 0.0):
            return False
    return not any(segs_cross(seg, o) for o in leads)


# ---------- value axes ----------

RUPEE_CR, USD_M = "₹ crore", "$ million"
MONEY_UNITS = (RUPEE_CR, USD_M)
_MONEY = re.compile(r"^[−-]?(?P<cur>[₹$]|(?!USD|INR)[A-Z]{3} )\s?(?P<num>[\d,]+(?:\.\d+)?)\s*(?P<word>lakh cr|cr|tn|bn|m)$")
_MULT = {("₹", "cr"): 1.0, ("₹", "lakh cr"): 1e5, ("$", "m"): 1.0, ("$", "bn"): 1e3, ("$", "tn"): 1e6}


def money_unit(points: list[dict]) -> str:
    """deep206deck (an axis of revenue in crore read "0 100,000 200,000 300,000", a beginner's guess at its unit): the money unit a chart's
    points print with, when every display is an amount as the docs formatter prints it ("₹2.34 lakh cr", "₹4,512 cr": values in ₹ crore;
    "$12.3 bn", "$450 m": values in $ million) and its value agrees with it; "" otherwise (a share price, a per-unit figure, a count)."""
    cur = None
    seen = 0
    for p in points:
        d, v = str((p or {}).get("display") or "").strip(), (p or {}).get("value")
        if not d:
            continue
        m = _MONEY.match(d)
        key = m and ("$" if m["cur"][0].isalpha() else m["cur"], m["word"])
        if not m or (cur and m["cur"] != cur) or key not in _MULT:
            return ""
        cur = m["cur"]
        if v is not None:
            want = float(m["num"].replace(",", "")) * _MULT[key]
            dp = len(m["num"].partition(".")[2])               # R217: agreement to the decimals printed ($1,050 m prints as "$1.1 bn")
            if abs(abs(float(v)) - want) > max(0.02 * want, 0.51 * _MULT[key] * 10 ** -dp):
                return ""
        seen += 1
    return "" if not seen else RUPEE_CR if cur == "₹" else USD_M if cur == "$" else cur + "million"


def is_money(unit: str) -> bool:
    return unit in MONEY_UNITS or bool(re.match(r"^[A-Z]{3} million$", unit or ""))       # ov252: a filer in another currency ("CNY million")


def _money_ticks(ticks: list[float], unit: str) -> list[str]:
    """Money ticks in the deck's own words: one scale for the whole axis (lakh crore from one lakh crore; $ bn from a thousand million),
    the fewest decimals that tell every tick apart; zero is "0"."""
    big = max((abs(t) for t in ticks), default=0.0)
    if unit == RUPEE_CR:
        scale, pre, suf = (1e5, "₹", " lakh cr") if big >= 1e5 else (1.0, "₹", " cr")
    else:
        sign = "$" if unit == USD_M else unit[:4]
        scale, pre, suf = (1e6, sign, " tn") if big >= 1e6 else (1e3, sign, " bn") if big >= 1e3 else (1.0, sign, " m")
    xs = [t / scale for t in ticks]
    dp = 0
    while dp < 2 and any(abs(x * 10 ** dp - round(x * 10 ** dp)) > 1e-6 for x in xs):
        dp += 1
    out = []
    for x in xs:
        if abs(x) < 1e-12:
            out.append("0")
            continue
        out.append(("−" if x < 0 else "") + f"{pre}{abs(x):,.{dp}f}{suf}")
    return out


MONEY_AXIS_SHARE = 0.16     # deep206deck: the most of a plot's width a money axis's labels take; past it (a narrow panel) the plain numbers

MONEY_AXIS_MORE = 0.16      # ...unless the words take no more than this many inches over them


def axis_text(ticks: list[float], unit: str, avail_w: float, size: float = tk.SMALL) -> list[str]:
    """A value axis's labels: a money axis in the deck's words where they take at most MONEY_AXIS_SHARE of the width the chart has, else
    (a narrow panel, the web's narrow width) the plain numbers, as before, so the plot keeps its room."""
    got = tick_text(ticks, unit)
    if is_money(unit) and got:
        wide = max(ms.width(t, size) for t in got)
        plain = tick_text(ticks, "")
        # ov252: the plain numbers only where they win the plot some room ("140,000" is as wide as "$140 bn", and says no unit)
        if wide > MONEY_AXIS_SHARE * avail_w and wide > max(ms.width(t, size) for t in plain) + MONEY_AXIS_MORE:
            return plain
    return got


def tick_text(ticks: list[float], unit: str = "") -> list[str]:
    """Tick labels with one shared precision (L7): the fewest decimals that tell every tick apart. deep206deck: a money axis (unit
    "₹ crore" or "$ million", money_unit) says its amounts as the deck's figures do ("₹2.5 lakh cr", "$12 bn")."""
    if is_money(unit):
        return _money_ticks(ticks, unit)
    dp = 0
    while dp < 3 and any(abs(t * 10 ** dp - round(t * 10 ** dp)) > 1e-6 for t in ticks):
        dp += 1
    return [fmt(t, unit, dp) for t in ticks]


def span_domain(values: list[float], min_span: float = 0.1, zero: bool = False) -> tuple[float, float]:
    """A line or dot scale's domain: the values' range, kept at least `min_span` x their largest magnitude wide (a flat series is not
    stretched into a slope), with zero in it when `zero` (bars and multiples) or when the values straddle it."""
    lo, hi = min(values), max(values)
    if zero or (lo < 0 < hi):
        lo, hi = min(lo, 0.0), max(hi, 0.0)
    need = min_span * max(abs(lo), abs(hi), 1e-9)
    if hi - lo < need:
        mid = (hi + lo) / 2
        lo, hi = mid - need / 2, mid + need / 2
        if zero and lo < 0 <= min(values):
            lo, hi = 0.0, need
    return lo, hi


def y_axis(sc: Scene, box: Box, lo: float, hi: float, unit: str = "", vid: str = "", n: int = 4, size: float = tk.SMALL):
    """Ticks and grid lines on the left of `box`; returns (x where the plot starts, Y(value) -> y, (lo, hi) as ticked). ui197: as few
    ticks as read apart (down to two) where the axis is short."""
    lab_h = ms.lh(size)
    py0, py1 = box.y + lab_h / 2, box.bottom - lab_h / 2
    for k in range(n, 1, -1):
        ticks = nice_ticks(lo, hi, k)
        if len(ticks) < 2 or (py1 - py0) / (len(ticks) - 1) >= lab_h:
            break
    lo, hi = min(lo, ticks[0]), max(hi, ticks[-1])
    labels = axis_text(ticks, unit, box.w, size)
    tw = max(ms.width(t, size) for t in labels) + tk.S1
    px0 = box.x + tw + tk.S1

    def Y(v):
        return py1 - (v - lo) / (hi - lo) * (py1 - py0)

    if len(ticks) > 1 and (py1 - py0) / (len(ticks) - 1) < lab_h:
        sc.overflow.append(f"{vid or sc.id}: no room for the value axis ({py1 - py0:.2f} in for {len(ticks)} ticks)")
    for t, s in zip(ticks, labels):
        sc.line(px0, Y(t), box.right, Y(t), tk.C["line"], 0.5, role="grid")
        sc.text(box.x, Y(t) - lab_h / 2, tw, s, size, h=lab_h, align="right", color=tk.C["muted"], role="tick", group=f"{vid}:yticks")
    if lo < 0 < hi:
        sc.line(px0, Y(0), box.right, Y(0), tk.C["ink2"], 0.75, role="zero")
    return px0, Y, (lo, hi)


def x_axis(sc: Scene, box: Box, lo: float, hi: float, unit: str = "", vid: str = "", n: int = 4, size: float = tk.SMALL):
    """Ticks and grid lines along the bottom of `box`; returns (y where the plot ends, X(value) -> x, (lo, hi) as ticked). ui197 (US
    Cybersecurity's P/E chart at the narrow width: "no room for the value axis"): as few ticks as read apart, down to two."""
    for k in range(n, 1, -1):
        ticks = nice_ticks(lo, hi, k)
        labels = tick_text(ticks, unit)
        half = max(ms.width(t, size) for t in labels) / 2 + 0.01
        if len(ticks) < 2 or (box.w - 2 * half) / (len(ticks) - 1) >= 2 * half + tk.S1:
            break
    lo, hi = min(lo, ticks[0]), max(hi, ticks[-1])
    lab_h = ms.lh(size)
    px0, px1 = box.x + half, box.right - half
    py1 = box.bottom - lab_h - tk.S1

    def X(v):
        return px0 + (v - lo) / (hi - lo) * (px1 - px0)

    if len(ticks) > 1 and (px1 - px0) / (len(ticks) - 1) < 2 * half + tk.S1:
        sc.overflow.append(f"{vid or sc.id}: no room for the value axis ({px1 - px0:.2f} in for {len(ticks)} ticks)")
    if py1 - box.y < lab_h:
        sc.overflow.append(f"{vid or sc.id}: no room for the plot ({py1 - box.y:.2f} in high)")
    for t, s in zip(ticks, labels):
        sc.line(X(t), box.y, X(t), py1, tk.C["line"], 0.5, role="grid")
        sc.text(X(t) - half, py1 + tk.S1, 2 * half, s, size, h=lab_h, align="center", color=tk.C["muted"], role="tick", group=f"{vid}:xticks")
    if lo < 0 < hi:
        sc.line(X(0), box.y, X(0), py1, tk.C["ink2"], 0.75, role="zero")
    return py1, X, (lo, hi)


def around(x: float, y: float, r: float, w: float, h: float) -> list[tuple[float, float, str]]:
    """Candidate label positions around a dot at (x, y) of radius r: right, left, above, below, the diagonals, then the same eight
    further out (a leader line then ties the label to its dot). (x, y-top, align) for place_labels."""
    out = []
    for k in (1.0, 2.5, 4.5, 7.0):
        g = r + 0.03 * k + (0.06 * (k - 1))
        out += [(x + g, y - h / 2, "left"), (x - g, y - h / 2, "right"), (x, y - g - h, "center"), (x, y + g, "center"),
                (x + g * 0.8, y - g * 0.8 - h, "left"), (x - g * 0.8, y - g * 0.8 - h, "right"), (x + g * 0.8, y + g * 0.8, "left"),
                (x - g * 0.8, y + g * 0.8, "right")]
    return out
