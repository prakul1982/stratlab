"""The X-ray of your holdings as a PDF report (the owner, 29 Dec 2026: "can we make a nice pdf report than a csv"): every picture and table of the page, drawn with the
theme decks' kit (theme_engine/layout Scene, tokens and measured type; render/pdf.py) from the page's own two answers, xray.build and xray_line.against, for the filters
picked. No AI and nothing worked out here: a figure is one of theirs, formatted.

It is the signed-in person's own: made when asked, never stored, never kept for anyone else (main.holdings_xray_pdf answers "no-store"). `pages` is pure."""
from __future__ import annotations

from datetime import date

from .deckkit.figures import MINUS
from .money_itr import indian
from .theme_engine.layout import brand, measure as ms, tokens as tk
from .theme_engine.layout.scene import Scene
from .theme_engine.render import pdf

C = tk.C
X0, W = tk.MARGIN, tk.CONTENT_W
TOP, FOOT = tk.CONTENT_Y, tk.PAGE_H - tk.FOOTER - tk.MARGIN / 2
MOVES = 400                       # cash flows printed; the CSV has every one
ACCOUNTS = {"": "files and typed in", "kite": "Zerodha", "ibkr": "Interactive Brokers", "upstox": "Upstox", "dhan": "Dhan", "cas": "your statements"}       # lib/holdingsPicture VIA
SHOW = {"value": "Value", "gain": "Gain", "pct": "Gain in %"}
SIZE = {"Large": "Large (NIFTY 50)", "Mid": "Mid (Midcap 150)", "Small": "Small (Smallcap 250)"}


def day(s: str | None) -> str:
    return f"{int(s[8:10])} {date.fromisoformat(s[:10]):%b %Y}" if s else "–"


def pc(v: float | None, dp: int = 1, signed: bool = False) -> str:
    if v is None:
        return "–"
    t = f"{abs(v):.{dp}f}"
    return f"{MINUS if v < 0 and float(t) else '+' if signed and float(t) else ''}{t}%"


def cash(v: float | None, us: bool = False, signed: bool = False) -> str:
    if v is None:
        return "–"
    if not v:
        return "nil"                 # ov252: nothing is said so, never "₹0"
    if not round(abs(v)):
        return f"{MINUS if v < 0 else ''}<{'$' if us else '₹'}1"
    n = f"${abs(v):,.0f}" if us else f"₹{indian(round(abs(v)))}"
    return f"{MINUS if v < 0 and round(abs(v)) else '+' if signed and round(abs(v)) else ''}{n}"


def points(v: float | None) -> str:
    return "–" if v is None else f"{'+' if v > 0 else MINUS if v < 0 else ''}{abs(v):.1f} points"


class Book:
    """The report's pages: a title over each, its foot, and the room left on it."""

    def __init__(self, foot: str):
        self.foot, self.out, self.sc, self.y = foot, [], None, 0.0

    def page(self, title: str, note: str = "") -> Scene:
        sc = Scene(tk.PAGE_W, tk.PAGE_H, kind="page", id=title, title=title, bg=C["paper"])
        self.out.append(sc)
        brand.mark(sc, X0, tk.MARGIN - 0.08, 0.42)
        x = X0 + brand.mark_width(0.42) + 0.16
        sc.text(x, tk.MARGIN - 0.09, W - 0.5, title, tk.TITLE, max_lines=1, head=True)
        if note:
            sc.text(x, tk.MARGIN + 0.32, W - 0.5, note, tk.SMALL, max_lines=2, color=C["muted"])
        sc.line(X0, tk.PAGE_H - 0.52, X0 + W, tk.PAGE_H - 0.52)
        sc.text(X0, tk.PAGE_H - 0.44, W - 1.2, self.foot, tk.SMALL, max_lines=1, color=C["muted"], role="footer")
        sc.text(X0 + W - 1.1, tk.PAGE_H - 0.44, 1.1, f"Page {len(self.out) + 1}", tk.SMALL, color=C["muted"], align="right", role="footer")
        self.sc, self.y = sc, TOP
        return sc

    def room(self, h: float, title: str, note: str = "") -> Scene:
        """The page to draw `h` more inches on: this one, or a new one of the same name."""
        if self.sc is None or self.y + h > FOOT:
            self.page(title if title.endswith("(continued)") else f"{title} (continued)", note)
        return self.sc

    def head(self, text: str, title: str) -> None:
        sc = self.room(1.5, title)      # a name never stands alone at a page's foot: its table's first row fits under it
        sc.text(X0, self.y, W, text, tk.HEADING, bold=True)
        self.y += 0.38

    def say(self, text: str, title: str, color: str = C["muted"], w: float = W) -> None:
        h = ms.text_height([text], tk.SMALL, w) + 0.1
        self.room(h, title).text(X0, self.y, w, text, tk.SMALL, color=color)
        self.y += h

    def table(self, cols: list[tuple[str, float, str]], rows: list[list], title: str) -> None:
        """Columns as (name, share of the width, alignment); a cell is text, or (text, colour). A row is as tall as its longest cell; a page's end carries the names on."""
        total = sum(c[1] for c in cols)
        ws = [W * c[1] / total for c in cols]

        def names():
            x = X0
            self.sc.rect(X0, self.y, W, 0.32, C["chip"], radius=0.05, role="ground")
            for (name, _s, al), w in zip(cols, ws):
                self.sc.text(x + 0.1, self.y + 0.06, w - 0.2, name, tk.SMALL, max_lines=1, bold=True, align=al, color=C["muted"])
                x += w
            self.y += 0.36
        self.room(1.1, title)
        names()
        for r in rows:
            cells = [c if isinstance(c, tuple) else (c, C["ink"]) for c in r]
            h = max(ms.text_height([str(t)], tk.SMALL, w - 0.2, bold=i == 0) for i, ((t, _c), w) in enumerate(zip(cells, ws))) + 0.13
            if self.y + h > FOOT:
                self.room(9, title)
                names()
            x = X0
            for i, ((t, color), (_n, _s, al), w) in enumerate(zip(cells, cols, ws)):
                self.sc.text(x + 0.1, self.y + 0.06, w - 0.2, t, tk.SMALL, align=al, color=color, bold=i == 0)
                x += w
            self.y += h
            self.sc.line(X0, self.y, X0 + W, self.y, C["line"], 0.5)
        self.y += 0.2

    def tiles(self, got: list[tuple[str, str, str, str]], title: str) -> None:
        """Figures side by side: (label, figure, note, colour)."""
        sc, gap = self.room(1.15, title), 0.18
        w = (W - gap * (len(got) - 1)) / len(got)
        for i, (label, v, note, color) in enumerate(got):
            x = X0 + i * (w + gap)
            sc.rect(x, self.y, w, 1.05, C["card"], stroke=C["line2"], radius=0.08, role="ground")
            sc.text(x + 0.15, self.y + 0.1, w - 0.3, label, tk.SMALL, max_lines=1, color=C["muted"])
            sc.text(x + 0.15, self.y + 0.33, w - 0.3, v, tk.HEADING, max_lines=1, bold=True, color=color)
            sc.text(x + 0.15, self.y + 0.7, w - 0.3, note, tk.SMALL, max_lines=1, color=C["muted"])
        self.y += 1.25

    def bars(self, rows: list[dict], title: str, name_w: float = 3.6) -> None:
        """A bar for each on one scale: {name, value, text, tag, color}. A figure under zero goes left of a zero line."""
        vals = [r["value"] or 0 for r in rows]
        lo, hi = min(0, *vals), max(0, *vals) or 1
        x0, w = X0 + name_w + 0.15, W - name_w - 0.15 - 3.3
        unit, zero = w / ((hi - lo) or 1), x0 + w * -lo / ((hi - lo) or 1)
        for r in rows:
            lines = ms.wrap(r["name"], tk.BODY, name_w, True)
            h = max(0.36, len(lines) * ms.lh(tk.BODY) + 0.12)
            sc = self.room(h, title)
            sc.text(X0, self.y + 0.05, name_w, r["name"], tk.BODY, bold=True)
            sc.rect(x0, self.y + 0.07, w, 0.19, C["chip"], radius=0.04, role="ground")
            v = r["value"] or 0
            if v:
                bw = max(0.03, abs(v) * unit)
                sc.rect(zero if v > 0 else zero - bw, self.y + 0.07, bw, 0.19, r["color"], radius=0.04 if bw > 0.1 else 0)
            sc.text(x0 + w + 0.1, self.y + 0.05, 1.35, r["text"], tk.BODY, bold=True, align="right")
            sc.text(x0 + w + 1.55, self.y + 0.06, 1.75, r["tag"][0], tk.SMALL, align="right", color=r["tag"][1])
            self.y += h
        self.y += 0.12

    def split(self, name: str, parts: list[dict], title: str) -> None:
        """One bar cut into its parts, five largest then the others, each named under it with its share."""
        parts = [p for p in parts if p.get("pct")]
        if not parts:
            return
        shown = parts if len(parts) <= 6 else parts[:5] + [{"name": f"{len(parts) - 5} others", "pct": sum(p["pct"] for p in parts[5:])}]
        total = sum(p["pct"] for p in shown)
        sc = self.room(1.25, title)
        sc.text(X0, self.y, W, name, tk.BODY, bold=True)
        x = X0
        for i, p in enumerate(shown):
            w = W * p["pct"] / total
            color = C["rest"] if p["name"].endswith(" others") or p["name"].startswith(("Not in", "In no", "Not classified")) else tk.category(i)
            sc.rect(x, self.y + 0.28, max(0.02, w - 0.03), 0.26, color)
            x += w
        x, y = X0, self.y + 0.66
        for i, p in enumerate(shown):
            text = f"{SIZE.get(p['name'], p['name'])} {pc(p['pct'])}"
            w = ms.width(text, tk.SMALL) + 0.42
            if x + w > X0 + W and x > X0:
                x, y = X0, y + 0.24
            color = C["rest"] if p["name"].endswith(" others") or p["name"].startswith(("Not in", "In no", "Not classified")) else tk.category(i)
            sc.rect(x, y + 0.04, 0.11, 0.11, color, radius=0.02)
            sc.text(x + 0.17, y, w - 0.2, text, tk.SMALL, max_lines=1)
            x += w
        self.y = y + 0.42


def _tone(v: float | None) -> str:
    return C["ink"] if not v else C["up"] if v > 0 else C["down"]


def cover(x: dict, line: dict, main: dict | None, picked: str) -> Scene:
    sc = Scene(tk.PAGE_W, tk.PAGE_H, kind="cover", id="cover", title="X-ray of your holdings", bg=C["dark"])
    brand.mark(sc, 0.9, 0.9, 0.8)
    sc.text(0.9 + brand.mark_width(0.8) + 0.2, 1.08, 4, "StratLab", tk.TITLE, color=C["on_dark"], head=True)
    sc.text(0.9, 2.2, 11, "X-ray of your holdings", 38, color=C["on_dark"], head=True)
    sc.text(0.9, 2.95, 11, f"As of {day(x['as_of'])}. {picked}", tk.BODY, color=C["dark_muted"])
    b, c, us = line.get("block") or {}, x["concentration"], line["market"] == "US"
    mine, fall = b.get("xirr"), line.get("deepest")
    up = lambda v: C["on_dark"] if not v else "3FC795" if v > 0 else "F08A84"  # noqa: E731
    got = [("Your return a year", pc(None if mine is None else mine * 100, signed=True), "by the day each dollar went in" if us else "by the day each rupee went in", up(mine))]
    if main:
        got += [(f"Same money, {main['name']}", pc(None if main["xirr"] is None else main["xirr"] * 100, signed=True), f"compared from {day(main['starts'])} only" if main.get("starts") else "on the same days", up(main["xirr"])),
                ("Difference", points(main["gap_pp"]), "a year", up(main["gap_pp"]))]
    got += [("Largest stock", pc((c.get("largest") or {}).get("pct")), (c.get("largest") or {}).get("name") or "No stocks held directly", C["on_dark"])]
    got += [("Worst fall as held", pc(fall["pct"], signed=True), f"from its best, on {day(fall['low'])}" if fall["pct"] < 0 else "from its best", up(fall["pct"]))] if fall else \
           [("The five largest", pc(c["top5"]["pct"]), "of everything you hold", C["on_dark"])]
    gap = 0.16
    w = (tk.PAGE_W - 1.8 - gap * (len(got) - 1)) / len(got)
    for i, (label, v, note, color) in enumerate(got):
        x0 = 0.9 + i * (w + gap)
        sc.rect(x0, 4.0, w, 1.55, C["dark2"], stroke=C["dark_line"], radius=0.1, role="ground")
        sc.text(x0 + 0.14, 4.12, w - 0.28, label, tk.SMALL, max_lines=2, color=C["dark_muted"])
        sc.text(x0 + 0.14, 4.55, w - 0.28, v, tk.TITLE if len(v) < 9 else tk.HEADING, max_lines=1, color=color, bold=True)
        sc.text(x0 + 0.14, 4.96, w - 0.28, note, tk.SMALL, max_lines=2, color=C["dark_muted"])
    sc.text(0.9, 6.2, 11.5, "Made from your own stored holdings, trades and funds. Facts about the past, not investment advice. Only you can see it: StratLab keeps no copy of this report.",
            tk.SMALL, color=C["dark_muted"])
    return sc


def _nice(lo: float, hi: float, n: int = 5) -> list[float]:
    import math
    raw = (hi - lo or abs(hi) or 1) / n
    p = 10 ** math.floor(math.log10(raw))
    step = next((m * p for m in (1, 2, 2.5, 5, 10) if m * p >= raw), 10 * p)
    v, out = math.ceil(lo / step) * step, []
    while v <= hi + step * 1e-9:
        out.append(0.0 if abs(v) < step * 1e-9 else v)
        v += step
    return out


def short(v: float, us: bool) -> str:
    a, sign = abs(v), MINUS if v < 0 else ""
    if not v:
        return "0"
    if us:
        return f"{sign}${a / 1e6:,.3g}m" if a >= 1e6 else f"{sign}${a:,.0f}"
    return f"{sign}₹{a / 1e7:,.3g} crore" if a >= 1e7 else f"{sign}₹{a / 1e5:,.3g} lakh" if a >= 1e5 else f"{sign}₹{indian(round(a))}"


def drawn(line: dict, show: str, values: list[float]) -> list[float | None]:
    """A line as the page draws it (lib/xrayPage.drawn): the value, or the gain over the money put in, in money or in percent of it."""
    put = line["put_in"]
    return values if show == "value" else [v - p for v, p in zip(values, put)] if show == "gain" else [(v / p - 1) * 100 if p > 0 else None for v, p in zip(values, put)]


def lines_page(book: Book, x: dict, line: dict, order: list[str], show: str) -> None:
    us = line["market"] == "US"
    title = {"value": "Your shares against the same money in the index", "gain": "Your gain against the index's, on the same money"}.get(show, "Your gain against the index's, in % of the money put in")
    sc = book.page(title, "What you held on each day beside the same money put into the index on the same days.")
    if len(line["days"]) < 2:
        book.say(f"The line starts once there is a day to compare: what you hold here was saved on {day(line['first'])}." if line.get("first") else "No dated cash flows to work from yet.", title, C["ink"])
        return
    idx = sorted((i for i in line["index"] if i["key"] in order), key=lambda i: order.index(i["key"]))[:3]
    lines = [("Your shares", drawn(line, show, line["value"]), C["bar"])] + [(f"Same money in {i['name']}" if i["key"] in ("gold",) else f"Same money in the {i['name']}" if i["key"] != "fd" else i["name"], drawn(line, show, i["values"]), col)
                                                                            for i, col in zip(idx, (C["ink"], tk.CATEGORICAL[2], tk.CATEGORICAL[1]))]
    vals = [v for _n, row, _c in lines for v in row if v is not None]
    lo, hi = min(vals + ([0] if show != "value" else [])), max(vals + ([0] if show != "value" else []))
    pad = (hi - lo or abs(hi) or 1) * 0.06
    lo, hi = lo - pad, hi + pad
    under = line.get("under")
    x0, w, y0, h = X0 + 1.15, W - 1.25, TOP + 0.05, 3.2 if under else 4.0
    at = lambda i: x0 + w * i / (len(line["days"]) - 1)  # noqa: E731
    y = lambda v: y0 + h * (1 - (v - lo) / (hi - lo))  # noqa: E731
    for v in _nice(lo, hi):
        sc.line(x0, y(v), x0 + w, y(v), C["line"], 0.5)
        sc.text(X0, y(v) - 0.1, 1.05, pc(v, 0) if show == "pct" else short(v, us), tk.SMALL, max_lines=1, align="right", color=C["muted"], role="tick")

    def path(row, y_of, color, width):
        was = None
        for i, v in enumerate(row):
            if v is not None and was is not None:
                sc.line(at(i - 1), y_of(was), at(i), y_of(v), color, width)
            was = v
    for _n, row, color in reversed(lines):
        path(row, y, color, 1.6 if color == C["bar"] else 1.1)
    foot = y0 + h
    if under:
        low = min(under) or -1
        uy = lambda v: foot + 0.22 + 0.62 * v / low  # noqa: E731
        if min(under) < 0:
            sc.poly([(at(0), uy(0))] + [(at(i), uy(v)) for i, v in enumerate(under)] + [(at(len(under) - 1), uy(0))], C["down_soft"])
            path(under, uy, C["down"], 0.8)
            sc.text(X0, uy(low) - 0.1, 1.05, pc(low), tk.SMALL, align="right", color=C["muted"], max_lines=1)
        foot += 0.95
    days, last = line["days"], -9.0
    for i, d in enumerate(days):
        if (i == 0 or d[:4] != days[i - 1][:4]) and at(i) - last > 0.75 and at(i) < x0 + w - 0.4:
            sc.text(at(i) - 0.4 if i else at(i), foot + 0.04, 0.8, d[:4] if i else day(d)[-4:], tk.SMALL, align="center" if i else "left", color=C["muted"], max_lines=1)
            last = at(i)
    kx = X0
    for n, _row, color in lines + ([("How far under its best", None, C["down"])] if under else []):
        sc.rect(kx, foot + 0.37, 0.12, 0.12, color, radius=0.02)
        kw = ms.width(n, tk.SMALL) + 0.45
        sc.text(kx + 0.18, foot + 0.32, kw - 0.2, n, tk.SMALL, max_lines=1)
        kx += kw
    book.y = foot + 0.62
    book.say(made_of(line), title)


def made_of(d: dict) -> str:
    """Whose days the line follows (the page's own sentence, pages/XrayTab madeOf)."""
    c = d["covers"]
    n = lambda k, one: f"{k} {one}{'' if k == 1 else 's'}"  # noqa: E731
    bits = [b for b in (f"{n(c['stocks_trades'], 'stock')} from the days your tradebooks bought and sold on" if c["stocks_trades"] else "",
                        f"{n(c['stocks_saved'], 'stock')} from the day saved, at cost" if c["stocks_saved"] else "", f"{n(c['funds'], 'mutual fund')} from your statement" if c["funds"] else "") if b]
    left = c["stocks_left_out"] + c["funds_left_out"]
    return f"Drawn from {', '.join(bits) or 'nothing dated'}." + (f" Left out: {', '.join(left)}." if left else "") + (f" No past prices for {', '.join(d['flat'])}: drawn at what was paid." if d["flat"] else "")


def return_page(book: Book, x: dict) -> None:
    title = "Your yearly return against each index"
    book.page(title, x["method"])
    book.y += 0.12
    if x["xirr"]["empty"]:
        book.say("No dated cash flows to work from yet: upload your broker's tradebook or a mutual fund statement, or save your holdings.", title, C["ink"])
    for key, name in (("india", "India, in rupees"), ("us", "US, in dollars")):
        b = x["xirr"][key]
        if not b:
            continue
        book.head(name, title)
        if b["short"]:
            book.say(f"Your cash flows span {b['days']} days; a yearly rate over under 30 days isn't worked out.", title, C["ink"])
            continue
        rows = [{"name": "Your money", "value": (b["xirr"] or 0) * 100, "text": pc(None if b["xirr"] is None else b["xirr"] * 100), "tag": ("a year", C["muted"]), "color": C["bar"]}]
        rows += [{"name": i["name"], "value": (i["xirr"] or 0) * 100, "text": pc(None if i["xirr"] is None else i["xirr"] * 100), "color": C["rest"],
                  "tag": (f"closes from {day(i['starts'])}", C["muted"]) if i.get("starts") else ("no prices read", C["muted"]) if not i["available"] else ("not worked out", C["muted"]) if i["gap_pp"] is None else (f"you: {points(i['gap_pp'])}", _tone(i["gap_pp"]))} for i in
                 sorted(b["index"], key=lambda i: -(i["xirr"] if i["xirr"] is not None else -9))]
        book.bars(rows, title)
        cov = b.get("covers")
        book.say(f"From {day(b['from'])} to {day(b['to'])} ({indian(b['days'])} days), {b['flows']} dated cash flows." + (
            f" Counted: {cov['stocks_trades']} stocks from your tradebooks, {cov['stocks_saved']} at their cost on the day saved, {cov['funds']} mutual funds, {cov.get('dividends') or 0} stocks with stored dividends." if cov else "")
            + (f" Left out (the files don't add up): {', '.join(cov['stocks_left_out'])}." if cov and cov["stocks_left_out"] else "")
            + (f" Left out (no average price saved): {', '.join(cov['stocks_no_cost'])}." if cov and cov.get("stocks_no_cost") else "")
            + (f" Funds left out (no cost or NAV): {', '.join(cov['funds_left_out'])}." if cov and cov["funds_left_out"] else "") + (f" {b['note']}" if b.get("note") else ""), title)
        for text in dict.fromkeys(i["label"] for i in b["index"] if i["available"]):
            book.say(text, title)


def holdings_pages(book: Book, x: dict) -> None:
    c, title = x["concentration"], "Your largest holdings"
    book.page(title, f"Everything you hold is worth {cash(c['total'])}. A share is of everything held that has a value, stocks and funds together.")
    if not c["holdings"]:
        return book.say("No holdings with a value yet.", title, C["ink"])
    big = c.get("largest")
    book.tiles([("Top 5", pc(c["top5"]["pct"]), f"{c['top5']['n']} holdings, {cash(c['top5']['value'])}", C["ink"]), ("Top 10", pc(c["top10"]["pct"]), f"{c['top10']['n']} holdings, {cash(c['top10']['value'])}", C["ink"]),
                ("Largest stock", pc(big["pct"]) if big else "–", big["name"] if big and ms.width(big["name"], tk.SMALL) < 3.5 else cash(big["value"]) if big else "No stocks held directly", C["ink"])], title)
    book.bars([{"name": f"{h['rank']}  {h['name']}", "value": h["pct"], "text": cash(h["value"]), "tag": (pc(h["pct"]) + (" · fund" if h["kind"] == "fund" else ""), C["ink"]),
                "color": tk.CATEGORICAL[5] if h["kind"] == "fund" else C["bar"]} for h in c["holdings"]], title, 4.6)
    via = [h for h in c["holdings"] if h["via"]]
    if via:
        book.head("Held through your funds", title)
        book.table([("Holding", 3, "left"), ("Held directly", 1.4, "right"), ("Through funds", 1.4, "right"), ("Which", 4, "left")],
                   [[h["name"], cash(h["direct"]), cash(sum(v["value"] for v in h["via"])), ", ".join(v["fund"] for v in h["via"])] for h in via], title)
    if c.get("note"):
        book.say(c["note"], title)
    if c["us_left_out"]:
        book.say(f"US stocks ({', '.join(c['us_left_out'])}) are left out: there is no dollar rate to convert them to rupees right now.", title)


def made_pages(book: Book, x: dict) -> None:
    m, themes, title = x["mix"], ((x.get("flags_themes") or {}).get("themes") or {}), "What it is made of"
    book.page(title, "Each bar is everything of its kind; the five largest parts, then the others. The lists with every part and what is in it follow.")
    rows = themes.get("themes") or []
    none = themes.get("none")
    parts = [("Sectors", m["sector"], "Stocks and ETFs, by value."), ("Size of your Indian stocks", m["size"], m["size_basis"]), ("Funds, by category", m["funds"], m["funds_basis"]),
             ("Themes", [{"name": t["theme"], "pct": t["pct"], "value": t["value"], "holdings": [h["name"] for h in t["holdings"]]} for t in rows] + ([{"name": none["label"], "pct": none["pct"], "value": none["value"], "holdings": []}] if none else []), themes.get("note") or "")]
    for name, got, _n in parts:
        book.split(name, got, title)
        if not got:
            book.say(f"{name}: " + ("no Indian stocks held directly." if m["size_known"] and name.startswith("Size") else "the index lists that size is read from aren't stored yet." if name.startswith("Size") else "nothing to show."), title)
    for name, got, note in parts:
        if got:
            book.head(name, title)
            book.table([("Part", 3, "left"), ("Value", 1.3, "right"), ("Share", 1, "right"), ("What you hold in it", 5, "left")],
                       [[SIZE.get(p["name"], p["name"]), cash(p["value"]), pc(p["pct"]), ", ".join(p.get("holdings") or []) or "–"] for p in got], title)
            if note:
                book.say(note, title)


def falls_page(book: Book, x: dict) -> None:
    f, title = x.get("fall"), "Past falls"
    if not f:
        return
    sc = book.page(title, f"From {day(f['since'])}, at the shares you hold today. The strip under the line follows the shares you held on each day instead, so the two can differ.")
    book.y += 0.12
    r_, eps = f["result"], (f["result"] or {}).get("episodes") or []
    if not r_:
        return book.say("Not enough price history for your holdings to work out a fall.", title, C["ink"])
    if eps:
        most, w = max(abs(e["fall_pct"]) for e in eps), W / len(eps)
        sc.line(X0, book.y, X0 + W, book.y, C["line2"])
        for i, e in enumerate(eps):
            h, bw = 1.05 * abs(e["fall_pct"]) / most, min(1.1, w * 0.6)
            cx = X0 + w * (i + 0.5)
            sc.rect(cx - bw / 2, book.y, bw, h, C["down"] if abs(e["fall_pct"]) == most else "D59C97")
            sc.text(cx - w / 2 + 0.05, book.y + h + 0.06, w - 0.1, pc(e["fall_pct"]), tk.BODY, bold=True, align="center", color=C["down"])
        book.y += 1.5
        book.table([("Fall", 1, "left"), ("High", 1.2, "left"), ("Low", 1.2, "left"), ("Back above the high", 1.4, "left"), ("Worth at the high", 1.4, "right"), ("Worth at the low", 1.4, "right")],
                   [[(pc(e["fall_pct"]), C["down"]), day(e["peak"]), day(e["trough"]), day(e["recovered"]) if e["recovered"] else "Not yet", cash(e["peak_value"]), cash(e["trough_value"])] for e in eps], title)
    else:
        book.say(f"No fall of 5% or more. The largest was {pc(r_['fall_pct'])}, from {day(r_['peak'])} to {day(r_['trough'])}." if r_["fall_pct"] else "No fall in this period.", title, C["ink"])
    book.say(f["note"], title)
    book.say(f"{f['stocks']} stocks counted." + (f" No price history for {', '.join(f['left_out'])}." if f["left_out"] else "") + (f" Funds left out: {', '.join(f['funds_left_out'])}." if f["funds_left_out"] else ""), title)


def funds_page(book: Book, x: dict) -> None:
    c, o, title = x["concentration"], x.get("overlap"), "Your funds and how much they repeat"
    if not c["funds"]:
        return
    book.page(title)
    state = lambda f: "Not an equity fund: kept as one line" if not f["equity"] else f"Look-through is on {x.get('plan') or 'Basic'}" if not c["look_through"] else (  # noqa: E731
        f"Its own shares are added to yours, list of {day(f['as_of'])}" if f["stored"] and f["as_of"] else "Its own shares are added to yours" if f["stored"] else "Its list isn't stored: kept as one line")
    book.table([("Fund", 4, "left"), ("Worth", 1.3, "right"), ("Its shares", 4, "left")], [[f["name"], cash(f["value"]), state(f)] for f in c["funds"]], title)
    if o:
        book.head("How much each pair repeats", title)
        if o["pairs"]:
            book.table([("Fund", 4, "left"), ("and fund", 4, "left"), ("The same", 1.4, "right"), ("Lists of", 1.4, "left")],
                       [[p["a"], p["b"], "not available" if p["overlap_pct"] is None else pc(p["overlap_pct"]), day(p["as_of"])] for p in o["pairs"]], title)
        else:
            book.say("Overlap needs two or more equity funds in your mutual fund statement." if o["funds"] < 2 else "No pairs to compare.", title, C["ink"])
        book.say(o["note"] or "Overlap is, for each stock both funds hold, the smaller of its two weights, added up.", title)
        book.say("Not available means a fund's monthly portfolio disclosure isn't stored.", title)


def filings_pages(book: Book, x: dict) -> None:
    ft = x.get("flags_themes") or {}
    f, cards = ft.get("flags"), (ft.get("changes") or {}).get("cards") or []
    if f:
        title = "What the filings show"
        book.page(title, f"{f['carry']} of the {f['decks']} holdings with a company deck built carry a check that stands out.")
        if f["holdings"]:
            book.table([("Holding", 2.4, "left"), ("Stands out", 4, "left"), ("Positive", 4, "left"), ("Deck of", 1.3, "left")],
                       [[h["name"], ("; ".join(c["name"] for c in h["stand_out"]) or "No check stands out", C["accent"] if h["stand_out"] else C["muted"]), ("; ".join(c["name"] for c in h["positives"]) or "–", C["up"] if h["positives"] else C["muted"]), day(h["built_at"])]
                        for h in f["holdings"]], title)
        else:
            book.say("None of your holdings has a company deck built yet.", title, C["ink"])
        book.say(f["note"], title)
    if cards:
        title = "What changed since the last deck"
        book.page(title, "From each company's filings and stored figures, as its own deck states them.")
        for k in cards:
            h = 0.42 + sum(ms.text_height([ln], tk.SMALL, W - 1.7) + 0.05 for ln in k["lines"])
            sc = book.room(min(h, FOOT - TOP), title)
            sc.text(X0, book.y, 1.4, day(k["date"]), tk.SMALL, color=C["muted"])
            sc.text(X0 + 1.5, book.y - 0.03, W - 1.5, f"{k['name']}: {'results day' if k['kind'] == 'results_day' else 'new deck'}{', since ' + day(k['since']) if k.get('since') else ''}", tk.BODY, bold=True)
            y = book.y + 0.27
            for ln in k["lines"]:
                sc.text(X0 + 1.5, y, W - 1.7, ln, tk.SMALL)
                y += ms.text_height([ln], tk.SMALL, W - 1.7) + 0.05
            book.y = y + 0.14


def flows_pages(book: Book, x: dict) -> None:
    title = "Your cash flows"
    rows = [m for k in ("india", "us") if x["xirr"][k] for m in x["xirr"][k].get("moves") or []]
    if not rows:
        return
    book.page(title, "The days money went in and out: your yearly return is worked out from these.")
    book.table([("Date", 1.3, "left"), ("What", 1.6, "left"), ("Which", 5, "left"), ("Amount", 1.8, "right")],
               [[day(m["day"]), m["what"], m["name"], (cash(m["amount"], m["currency"] == "USD", True), _tone(m["amount"]))] for m in rows[:MOVES]], title)
    if len(rows) > MOVES:
        book.say(f"The newest {MOVES} of {indian(len(rows))}; the CSV has every one.", title)


def pages(x: dict, line: dict, *, order: list[str], show: str = "value", picked: str = "") -> list[Scene]:
    """Every page. `order`: the indices picked, the one compared with first; `picked`: the filters in words."""
    book = Book(f"X-ray of your holdings, {day(x['as_of'])}. Facts, not investment advice.")
    main = next((i for i in (line.get("block") or {}).get("index") or [] if order and i["key"] == order[0]), None)
    first = cover(x, line, main, picked)
    lines_page(book, x, line, order, show if show in SHOW else "value")
    return_page(book, x)
    holdings_pages(book, x)
    made_pages(book, x)
    falls_page(book, x)
    funds_page(book, x)
    filings_pages(book, x)
    flows_pages(book, x)
    title = "How these figures are made"
    book.page(title)
    for text in x["how"]:
        book.say(text, title, C["ink"])
    if x["level"] != "pro":
        book.say(("The stocks inside your funds added to yours are on the Basic plan. " if x["level"] == "free" else "") + "How much your funds overlap and your drawdown history are on the Pro plan.", title)
    return [first, *book.out]


def made_here(x: dict) -> list[float]:
    """What the report adds up itself: a holding's worth through all funds, the parts after the fifth together, and the 5% a fall is counted from."""
    themes = ((x.get("flags_themes") or {}).get("themes") or {})
    parts = [*(x["mix"].get(k) or [] for k in ("sector", "size", "funds")), (themes.get("themes") or []) + ([themes["none"]] if themes.get("none") else [])]
    return [5.0, *(sum(v["value"] for v in h["via"]) for h in x["concentration"]["holdings"]), *(sum(q["pct"] or 0 for q in [q for q in p if q.get("pct")][5:]) for p in parts)]


def render(x: dict, line: dict, **k) -> bytes:
    """The report as a file, its pages through the last check first (engine_door.report); engine_door.Refused when one does not pass."""
    from . import engine_door
    engine_door.xray(x)
    engine_door.finite(line, "xray line")
    with ms.measuring():
        got = pages(x, line, **k)
        if bad := engine_door.report(got, [x, line], made_here(x)):
            raise engine_door.Refused(bad)
        return engine_door.checked(pdf.render(got, "X-ray of your holdings"))
