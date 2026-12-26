"""Price events (company plan section 4, cdeck2b): one dated line over time (a share's closes, or a multiple at each month end), with an
optional second line (the index, rebased to the first line's scale by the model), an optional band (the line's own p10-p90 over the
window, its median dashed) and dated markers (results days, rating actions) on the time axis.

The time axis is the calendar (points placed by their dates, so a daily year and ten years of month ends read alike); its ticks are years
over a long window, months over a short one. The first line ends in its last value (bold); the second in its own; the band's median is
labelled at the right edge. A marker is a small triangle under the plot with a faint rule up to the line, keyed by its letter in one line
under the chart ("R results day, A rating action"). Nothing is computed for print: every printed figure is the display string it came
with."""
from __future__ import annotations

from datetime import date

from ..layout import measure as ms
from ..layout import tokens as tk
from ..layout.grid import Box
from .base import Label, drop, frame, legend, legend_height, note, place_labels, show, span_domain, y_axis

MIN_POINTS = 2
MONTH_GAP = 45           # rel247: days between two points of a month-end line past which a month is missing between them
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _day(d) -> date | None:
    try:
        return date.fromisoformat(str(d)[:10])
    except (TypeError, ValueError):
        return None


def _ord(d: date) -> float:
    return float(d.toordinal())


def _ticks(lo: date, hi: date) -> list[tuple[date, str]]:
    """Year ticks (1 Jan) over a window of two years or more, else a tick every few months ("Mar 26" style is avoided: the month's name
    and, on January, the year)."""
    days = (hi - lo).days
    out: list[tuple[date, str]] = []
    if days >= 730:
        step = 1 if days < 365 * 7 else 2
        for y in range(lo.year + 1, hi.year + 1, step):
            out.append((date(y, 1, 1), str(y)))
        return out
    step = 1 if days < 120 else 2 if days < 240 else 3
    y, m = lo.year, lo.month
    while True:
        m += 1
        if m > 12:
            y, m = y + 1, 1
        d = date(y, m, 1)
        if d > hi:
            break
        if (m - 1) % step == 0:
            out.append((d, f"{MONTHS[m - 1]} {y}" if m == 1 or not out else MONTHS[m - 1]))
    return out


MARK_GAP = 0.04          # cfix192: the least room between two markers' letters under the plot (in)


def mark_keys(marks: list[tuple[float, str, str]], size: float) -> list[tuple[float, float, list[str], str]]:
    """cfix192: the markers' letters under the plot as [(first x, last x, the distinct letters in date order, the first date)]. Markers
    whose letters would touch (live APOLLOHOSP and ULTRACEMCO: a rating action and a results day a few days apart, 'A' printed over 'R')
    share one label centred under their triangles ("A R"), each letter said once; a merged label that then reaches its neighbour takes it
    in too. Every triangle and rule is still drawn at its own date."""
    out: list[list] = []
    for x, key, day in sorted(marks, key=lambda m: (m[0], m[2])):
        if out:
            x0, x1, keys, d0 = out[-1]
            text = " ".join(keys + ([key] if key not in keys else []))
            prev_right = (x0 + x1) / 2 + (ms.width(" ".join(keys), size) + 0.02) / 2
            if x - (ms.width(key, size) + 0.02) / 2 < prev_right + MARK_GAP:
                out[-1] = [x0, x, text.split(" "), d0]
                while len(out) > 1:                 # the wider label may now reach the one before it
                    a0, a1, ak, ad = out[-2]
                    b0, b1, bk, _bd = out[-1]
                    a_right = (a0 + a1) / 2 + (ms.width(" ".join(ak), size) + 0.02) / 2
                    b_left = (b0 + b1) / 2 - (ms.width(" ".join(bk), size) + 0.02) / 2
                    if b_left >= a_right + MARK_GAP:
                        break
                    out[-2:] = [[a0, b1, ak + [k for k in bk if k not in ak], ad]]
                continue
        out.append([x, x, [key], day])
    return [(a, b, k, d) for a, b, k, d in out]


def price_events(line: list[dict], *, w: float, h: float, index: list[dict] | None = None, band: dict | None = None,
                 markers: list[dict] | None = None, unit: str = "", dp: int = 1, title: str = "", line_name: str = "",
                 index_name: str = "", how: str = "", vid: str = "price_events", monthly: bool = False):
    """line, index: [{"date", "value", "display"}] in time order; band: {"lo", "hi", "median"} each {"value", "display"} (any may be
    missing); markers: [{"date", "key" (one letter), "name" (what the letter means), "tip"}]. `monthly`: a point a
    month, so where a month or more is left out the line stops and starts again (rel247), never a stroke across months that have no figure."""
    how = how or "The line is the figure over time, oldest on the left; the bold figure is the latest."
    sc, box = frame("price_events", w, h, title, how, vid)
    pts = [p for p in line or [] if p.get("value") is not None and _day(p.get("date"))]
    if len(pts) < MIN_POINTS:
        drop(sc, line_name or "the line", "fewer than two dated figures")
        return sc
    idx = [p for p in index or [] if p.get("value") is not None and _day(p.get("date"))]
    if index and len(idx) < MIN_POINTS:
        drop(sc, index_name or "the index", "fewer than two dated figures")
        idx = []
    d0 = min(_day(p["date"]) for p in pts + idx)
    d1 = max(_day(p["date"]) for p in pts + idx)
    if d1 <= d0:
        drop(sc, line_name or "the line", "a single day")
        return sc
    mk = [m for m in markers or [] if _day(m.get("date")) and d0 <= _day(m["date"]) <= d1]
    out_mk = [m for m in markers or [] if m not in mk]
    for m in out_mk:
        drop(sc, f"{m.get('name') or 'marker'} {m.get('date')}", "outside the window drawn")
    size = tk.SMALL
    lab_h = ms.lh(size)
    # the key of the markers and the lines' names, in one legend over the chart
    entries = []
    if idx:
        entries = [(line_name or "Company", tk.category(0)), (index_name or "Index", tk.C["bar_soft"])]
    kinds = []
    for m in mk:
        if (m.get("key"), m.get("name")) not in kinds:
            kinds.append((m.get("key"), m.get("name")))
    key_line = "; ".join(f"{k}: {n}" for k, n in kinds if k and n)
    if key_line:
        box = note(sc, box, "Marked under the chart: " + key_line + ".")
    if entries:
        lg = legend_height(entries, box.w)
        legend(sc, box, entries)
        box = box.below(lg, tk.S2)
    vals = [p["value"] for p in pts + idx]
    b = band or {}
    for k in ("lo", "hi", "median"):
        if isinstance(b.get(k), dict) and b[k].get("value") is not None:
            vals.append(b[k]["value"])
    lo, hi = span_domain(vals, 0.1)
    last = pts[-1]
    last_txt = show(last["value"], last.get("display"), unit, dp)
    med = b.get("median") if isinstance(b.get("median"), dict) and b["median"].get("value") is not None else None
    end_texts = [last_txt] + ([show(idx[-1]["value"], idx[-1].get("display"), unit, dp)] if idx else [])
    if med:
        end_texts.append("median " + show(med["value"], med.get("display"), unit, dp))
    end_w = max(ms.width(t, size, True) for t in end_texts) + tk.S2
    mark_h = (0.1 + lab_h + tk.S1 / 2) if mk else 0.0
    ax_h = lab_h + tk.S1 / 2
    px0, Y, (lo, hi) = y_axis(sc, Box(box.x, box.y, box.w - end_w, box.h - ax_h - mark_h), lo, hi, unit, vid)
    px1 = box.right - end_w
    o0, o1 = _ord(d0), _ord(d1)

    def X(d: date) -> float:
        return px0 + (_ord(d) - o0) / (o1 - o0) * (px1 - px0)

    plot_bottom = box.bottom - ax_h - mark_h
    if px1 - px0 < 1.0 or plot_bottom - box.y < 0.6:
        sc.overflow.append(f"{vid}: no room for the plot ({px1 - px0:.2f} x {plot_bottom - box.y:.2f} in)")
    sc.meta["headline"] = {"series": line_name, "label": str(last.get("date")), "value": last["value"], "display": last_txt}
    # the band (p10 to p90) and its median
    if isinstance(b.get("lo"), dict) and isinstance(b.get("hi"), dict) and b["lo"].get("value") is not None and b["hi"].get("value") is not None:
        ylo, yhi = Y(b["lo"]["value"]), Y(b["hi"]["value"])
        sc.rect(px0, min(ylo, yhi), px1 - px0, abs(ylo - yhi), tk.C["chip"], role="band")
    obstacles: list[Box] = []
    ends: list[Label] = []
    if med:
        ym = Y(med["value"])
        sc.line(px0, ym, px1, ym, tk.C["muted"], 0.75, dash=[0.05, 0.04], role="median")
        ends.append(Label(end_texts[-1], size, (px1, ym), [(px1 + 0.08, ym - lab_h / 2, "left"), (px1 + 0.08, ym + 0.02, "left"),
                                                            (px1 + 0.08, ym - lab_h - 0.02, "left")], color=tk.C["muted"], role="value",
                          group=f"{vid}:ends", optional=True))
    # the time axis
    for d, t in _ticks(d0, d1):
        x = X(d)
        sc.line(x, box.y, x, plot_bottom, tk.C["line"], 0.5, role="grid")
        tw = ms.width(t, size) + 0.02
        sc.text(x - tw / 2, box.bottom - lab_h, tw, t, size, h=lab_h, align="center", color=tk.C["muted"], role="tick",
                group=f"{vid}:xticks")
    # the lines: the index first (under), then the company's
    for series, col, width, role in ((idx, tk.C["bar_soft"], 1.2, "series"), (pts, tk.category(0), 1.8, "cat:0")):
        runs: list[list] = []                    # the line stops where a month is left out and starts again after it (the web's monthBreaks)
        for p in series:
            day = _day(p["date"])
            if not runs or (monthly and (day - runs[-1][-1][2]).days > MONTH_GAP):
                runs.append([])
            runs[-1].append((X(day), Y(p["value"]), day))
        for run in runs:
            for (xa, ya, _), (xb, yb, _) in zip(run, run[1:]):
                sc.line(xa, ya, xb, yb, col, width, role="series")
            if monthly and len(run) == 1:        # a month alone between two gaps is a dot, never left off
                sc.circle(run[0][0], run[0][1], 0.02, col, role="mark")
    if idx:
        li = idx[-1]
        x, y = X(_day(li["date"])), Y(li["value"])
        sc.circle(x, y, 0.04, tk.C["bar_soft"], role="mark", tip=f"{index_name or 'Index'}: {end_texts[1]}")
        ends.append(Label(end_texts[1], size, (x, y), [(x + 0.08, y - lab_h / 2, "left"), (x + 0.08, y + 0.02, "left"),
                                                        (x + 0.08, y - lab_h - 0.02, "left"), (x + 0.08, y + lab_h, "left"),
                                                        (x + 0.08, y - 2 * lab_h, "left")], color=tk.C["muted"], role="value",
                          group=f"{vid}:ends", optional=True))
    x, y = X(_day(last["date"])), Y(last["value"])
    sc.circle(x, y, 0.06, tk.category(0), stroke=tk.C["card"], role="cat:0", tip=f"{line_name or 'Latest'}: {last_txt}")
    obstacles.append(Box(x - 0.06, y - 0.06, 0.12, 0.12))
    ends.insert(0, Label(last_txt, size, (x, y), [(x + 0.1, y - lab_h / 2, "left"), (x + 0.1, y - lab_h * 1.4, "left"),
                                                 (x + 0.1, y + lab_h * 0.4, "left"), (x, y - 0.1 - lab_h, "center")],
                         color=tk.C["ink"], bold=True, role="value", group=f"{vid}:ends"))
    # the markers: a triangle under the plot and a faint rule up to the line
    ty = plot_bottom + 0.02
    for m in mk:
        mx = X(_day(m["date"]))
        sc.line(mx, box.y, mx, plot_bottom, tk.C["line2"], 0.5, dash=[0.02, 0.04], role="marker")
        sc.poly([(mx - 0.045, ty + 0.08), (mx + 0.045, ty + 0.08), (mx, ty)], tk.C["accent"], role="marker")
    for x0, x1, keys, day in mark_keys([(X(_day(m["date"])), str(m["key"]), str(m.get("date"))) for m in mk if m.get("key")], size):
        t = " ".join(keys)
        kw = ms.width(t, size) + 0.02
        cx = min(max((x0 + x1) / 2, box.x + kw / 2), box.right - kw / 2)
        sc.text(cx - kw / 2, ty + 0.08, kw, t, size, h=lab_h, align="center", color=tk.C["accent"], role="marker",
                group=f"{vid}:marks:{day}")
    place_labels(sc, ends, obstacles=obstacles, area=Box(px0, box.y, box.right - px0, plot_bottom - box.y))
    sc.meta.update({"points": len(pts), "index": len(idx), "markers": len(mk), "band": bool(b)})
    return sc
