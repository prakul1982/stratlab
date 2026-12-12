"""cdeck186 (the owner, 11 Dec: "the company deck puts only the deep-dive things in the deck, not everything"): the company page's other
sections in the company deck, picture first: the share price against its index with the 52-week range, margins and returns by year, the
quarters as bars, cash and debt, who owns it by quarter, the peers with the company marked, the stored AI read with its segment mix, and
the dated events. Each page reads only what the server already stores (gather); a page whose data isn't stored is left out, never drawn
empty. Every figure carries its period and its source. The deep dive's own pages (app/deck.py plan) stay as they are; `weave` puts these
among them, and the small helpers here keep that plan's pages clean (no "…", no column of dashes, no year label broken over two lines).
"""
from __future__ import annotations

import re
from datetime import date, datetime, timezone
from urllib.parse import urlparse

PRICE_DAYS = 252                 # about a year of trading days on the price chart
PRICE_MIN = 30                   # fewer closes than this: no price chart
YEAR_DAYS = 350                  # fix187: closes spanning at least this many days are "the year" and its range the 52-week one
HOLDERS = (("promoters", "Promoters"), ("fiis", "Foreign institutions"), ("diis", "Domestic institutions"), ("government", "Government"),
           ("public", "Public"), ("others", "Others"))
PEERS_SHOWN = 8
EVENTS_SHOWN = 9
INDEX = {"IN": ("^NSEI", "NIFTY 50"), "US": ("^GSPC", "S&P 500")}
AI_NOTE = "Written by AI from the company's reported figures and filings, and stored; an AI read can miss or misread things."


# ---------- small helpers for the deep dive's own pages ----------
def fy(year: str) -> str:
    """'Mar 2017' -> 'FY17': a year label that fits under a narrow column whole (cdeck186: "FY2 017", "Sep 201 7")."""
    m = re.search(r"(\d{4})", str(year or ""))
    return f"FY{m.group(1)[2:]}" if m else str(year or "")


def year_cats(years: list, w: float) -> list[str]:
    """Year labels for a column chart `w` inches wide, each whole on one line under its column: "FY17", else "’17" when the columns are too
    narrow for that (ten years in a half-width chart)."""
    from . import deck as D
    cats = [fy(y) for y in years]
    if all(len(ls) == 1 for ls in D.column_labels(cats, w - 0.75, 11)[0]):
        return cats
    return [("’" + c[2:]) if c.startswith("FY") else c for c in cats]


def words_whole(cats: list, labels: list[list[str]]) -> bool:
    """Whether each name under a chart's columns is drawn in whole words (its lines join back into it at its spaces)."""
    return all(" ".join(ls) == " ".join(str(c).split()) for c, ls in zip(cats, labels))


def quarters_title(n: int) -> str:
    """The quarters table's title, saying how many quarters it holds (a sparse company's three were titled "The last eight quarters")."""
    words = {1: "The latest quarter", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight"}
    return words[1] if n == 1 else f"The last {words.get(n, n)} quarters"


def short_quarter(q: str) -> str:
    """'Sep 2026' -> 'Sep 26'."""
    m = re.match(r"^([A-Za-z]{3})\w* (\d{4})$", str(q or "").strip())
    return f"{m.group(1)} {m.group(2)[2:]}" if m else str(q or "")


def _empty(cell) -> bool:
    return cell is None or (isinstance(cell, str) and cell.strip() in ("", "–", "-"))


def without_empty(head: list, rows: list, widths: list) -> tuple[list, list, list]:
    """A table without the columns (after the first) that hold no figure in any row."""
    keep = [i for i in range(len(head)) if i == 0 or not rows or any(not _empty(r[i]) for r in rows)]
    return [head[i] for i in keep], [[r[i] for i in keep] for r in rows], [widths[i] for i in keep]


def whole_quote(text: str) -> str:
    """A quote stored cut mid-word ("…as the growth happens and you d") said to its last whole sentence, else its last whole word."""
    t = str(text or "").strip()
    if not t or re.search(r"[.!?)\"”'’%\d]$", t):
        return t
    ends = [m.end() for m in re.finditer(r"[.!?](?=\s)", t)]
    if ends and ends[-1] >= 30:
        return t[:ends[-1]]
    return t.rsplit(" ", 1)[0].rstrip(",;:–- ") if " " in t else t


def check_value(x: dict) -> str:
    """A checklist row's value as printed: never the word None standing for no figure."""
    v = x.get("value")
    if v is None or str(v).strip() in ("None", ""):
        return "None filed" if "filed" in str(x.get("label") or "").lower() and x.get("state") != "na" else "–"
    return str(v)


def link_text(url: str) -> str:
    """A source's link as its site's name, whole (the old short form cut the file name with "…", which no page may print)."""
    try:
        host = (urlparse(url).hostname or "").replace("www.", "")
    except ValueError:
        host = ""
    return host or "Link"


# ---------- what the server stores (no source is asked anything while the deck is made) ----------
def _bars_from_cache(sym: str, region: str) -> list[dict] | None:
    """The company's daily candles as the scan cache holds them (the deep dive's own price check has just read them), or None.
    fix187 (every live company deck, 12 Dec: no "Share price over the year" page in TCS, Polycab, Subros or Apple): `sec` is app.intel's,
    never app's; the import failed outside the try, so gather left the price out for every company."""
    try:
        from . import main, scan, universes
        from .intel import sec
        s = sec.price_symbol(sym) if region == "US" else sym
        ids, _ = universes.resolve(main.markets, region, [{"symbol": s}])
        hit = scan._cache.get(ids[0]) if ids else None
    except Exception:
        return None
    bars = hit[1] if isinstance(hit, tuple) else hit
    return bars or None


def _index_from_cache(region: str) -> list[dict] | None:
    from . import scan
    code, name = INDEX[region]
    for key in (f"{region}:{code}", f"{region}:{name}"):
        hit = scan._cache.get(key)
        bars = hit[1] if isinstance(hit, tuple) else hit
        if bars:
            return bars
    return None


def closed_day(region: str) -> str:
    """fix187: the day of the market's latest completed session ("9999-12-31" when the calendar can't say): a candle after it is a session
    still trading, its price no close (main.with_session's rule), so the price page's "Last close" and range are of closed sessions only."""
    from . import last_session
    try:
        return last_session.latest_day(region) or "9999-12-31"
    except Exception:
        return "9999-12-31"


def gather(sym: str, region: str, base: dict) -> dict:
    """What the company page shows beside the deep dive, from what the server stores: the stored public page, the candles the price check
    just read, the shareholding pattern in the figures the deep dive read, the peers from the stored index, the stored AI read and the
    results calendar. A part that can't be read is left out (its page is skipped)."""
    from . import company_tables, main, results
    p = base.get("p") or {}
    out: dict = {"region": region}

    def part(key, read, shows=bool):
        try:
            got = read()
        except Exception:
            got = None
        if got and shows(got):
            out[key] = got

    def page():
        f = main.stock_page_store.peek(region, sym) or {}
        return {k: f.get(k) for k in ("price", "price_at", "high52", "low52", "range_since", "filings", "exchange") if f.get(k) is not None}

    def price():
        done = closed_day(region)
        bars = [{"t": str(b.get("t"))[:10], "c": b.get("c"), "h": b.get("h"), "l": b.get("l")} for b in (_bars_from_cache(sym, region) or [])
                if b.get("c") is not None and str(b.get("t"))[:10] <= done]
        if len(bars) < PRICE_MIN:
            return None
        idx = [{"t": str(b.get("t"))[:10], "c": b.get("c")} for b in (_index_from_cache(region) or [])
               if b.get("c") is not None and str(b.get("t"))[:10] <= done]
        return {"bars": bars[-PRICE_DAYS:], "index": {"name": INDEX[region][1], "bars": idx[-PRICE_DAYS - 10:]} if len(idx) >= PRICE_MIN else None}

    def ai():
        from .intel import ai as A
        read = A.get("company", (region, sym, True)) or A.get("company", (region, sym, False))
        if not read or not read.get("summary"):
            return None
        return {"summary": read.get("summary"), "segments": read.get("segments") or [], "generated_at": read.get("generated_at")}

    part("page", page)
    part("price", price)
    if region == "IN":
        part("holding", lambda: company_tables.holding_quarters(p.get("shareholding")))
    part("peers", lambda: company_tables._peers(region, sym, {"full": True, "export": False}), lambda x: x.get("own") and x.get("rows"))
    part("ai", ai)
    part("results", lambda: results.lookup(region, sym), lambda r: r.get("next") or r.get("last"))
    return out


# ---------- drawing: two infographics from the shared primitives (both files and the layout check draw them) ----------
def _install():
    from . import deck as D
    if getattr(D.Canvas, "b_holders", None):
        return

    def b_holders(self, b):
        """Who owns the company, quarter by quarter: one column a quarter, its holder groups stacked to 100%, the share printed inside a part
        tall enough to hold it. items: [{"quarter", key: pct}]; keys: [(key, label)]."""
        x, y, w, h = self._title_box(b)
        keys, qs = b["keys"], b["items"]
        # the key: a square and a name each, on as many lines as they take
        kx, ky = x, y
        for i, (_, label) in enumerate(keys):
            tw = D._width(label, D.BODY_MIN) + 0.12
            if kx + 0.22 + tw > x + w:
                kx, ky = x, ky + 0.3
            self.rect(kx, ky + 0.05, 0.14, 0.14, D.CAT[i % len(D.CAT)], radius=0.02)
            self.text(kx + 0.2, ky, tw, 0.26, [label], D.BODY_MIN, color=D.INK2)
            kx += 0.22 + tw + 0.18
        top = ky + 0.42
        foot = 0.32
        ph = y + h - foot - top
        n = len(qs)
        gap = 0.16
        cw = (w - gap * (n - 1)) / n
        for j, q in enumerate(qs):
            cx = x + j * (cw + gap)
            yy = top + ph
            total = sum(q.get(k) or 0 for k, _ in keys) or 100.0
            for i, (k, _) in enumerate(keys):
                v = q.get(k) or 0
                if v <= 0:
                    continue
                hh = ph * v / total
                yy -= hh
                self.rect(cx, yy, cw, hh, D.CAT[i % len(D.CAT)], radius=0)
                lab = f"{v:.0f}%" if v >= 1 else ""
                if lab and hh >= 0.26 and D._width(lab, D.BODY_MIN, True) <= cw - 0.06:
                    self.text(cx, yy + (hh - D._lh(D.BODY_MIN)) / 2, cw, D._lh(D.BODY_MIN) + 0.02, [lab], D.BODY_MIN, color=D.WHITE,
                              bold=True, align="center")
            lab = short_quarter(q["quarter"])
            if D._width(lab, D.BODY_MIN) <= cw + gap - 0.02:
                self.text(cx - gap / 2, top + ph + 0.06, cw + gap, 0.26, [lab], D.BODY_MIN, color=MUTED_OF(D), align="center")

    def b_range52(self, b):
        """The 52-week range as a bar from low to high with the last close marked, the three figures written whole beside it."""
        x, y, w, _h = self._title_box(b)
        lo, hi, now, f = b["low"], b["high"], b["now"], b["fmt"]
        by = y + 0.5
        self.rect(x, by, w, 0.16, D.BLUE_SOFT, radius=0.08)
        at = x + (0 if hi == lo else max(0.0, min(1.0, (now - lo) / (hi - lo)))) * w
        self.rect(at - 0.05, by - 0.12, 0.1, 0.4, D.BLUE, radius=0.03)
        half = w / 2 - 0.05
        self.text(x, y + 0.02, half, 0.3, [f"Low {f(lo)}"], D.BODY_MIN, color=MUTED_OF(D))
        self.text(x + w - half, y + 0.02, half, 0.3, [f"High {f(hi)}"], D.BODY_MIN, color=MUTED_OF(D), align="right")
        self.text(x, by + 0.38, w, 0.3, [f"Last close {f(now)}"], 12, color=D.INK, bold=True, align="center")

    def b_timeline(self, b):
        """Dated events down a line, newest first: the date, a dot (orange for one still ahead), what happened."""
        x, y, w, h = self._title_box(b)
        dw, lx = 1.5, x + 1.7
        tw = x + w - lx - 0.25
        yy = y + 0.05
        rows = timeline_rows(b["items"], tw, h)
        if rows:
            self.line(lx, y, lx, y + sum(r[3] for r in rows) - 0.1, D.LINE2, 1.2)
        for day, text, ahead, rh in rows:
            self.text(x, yy, dw, 0.3, [day], D.BODY_MIN + 1, color=D.ORANGE if ahead else D.INK2, bold=True, align="right")
            self.rect(lx - 0.07, yy + 0.06, 0.14, 0.14, D.ORANGE if ahead else D.BLUE, radius=0.07)
            self.text(lx + 0.25, yy, tw, rh, [text], D.BODY_MIN + 1, color=D.INK)
            yy += rh

    D.Canvas.b_holders, D.Canvas.b_range52, D.Canvas.b_timeline = b_holders, b_range52, b_timeline


def MUTED_OF(D):
    return D.MUTED


def timeline_rows(items: list[dict], tw: float, h: float) -> list[tuple]:
    """(day, text, ahead, row height) for as many events as fit the box whole."""
    from . import deck as D
    rows, used = [], 0.0
    for it in items:
        n = len(D.wrap(it["text"], D.BODY_MIN + 1, tw))
        rh = max(0.44, n * D._lh(D.BODY_MIN + 1) + 0.16)
        if used + rh > h:
            break
        rows.append((D._day(it["at"]), it["text"], bool(it.get("ahead")), rh))
        used += rh
    return rows


# ---------- the pages ----------
def _money(us: bool):
    return (lambda x: "–" if x is None else f"${x:,.2f}") if us else (lambda x: "–" if x is None else f"₹{x:,.2f}")


def _source(s, text: str):
    from . import deck as D
    s.add("text", (D.M, 6.42, D.CW, 0.4), paras=[text], size=D.BODY_MIN, floor=D.BODY_MIN, color=D.MUTED)


def _figs(values, us, unit):
    from . import deck as D
    k, label, dp = D.scale_for([x for x in values if x is not None], us, unit)
    return k, label, (D._cr if k == 1 and not us else (lambda x: D._plain(x, k, dp)))


def price_slide(v: dict, c: dict, eb):
    from . import deck as D
    pr = c.get("price") or {}
    bars = [b for b in pr.get("bars") or [] if b.get("c") is not None][-PRICE_DAYS:]
    if len(bars) < PRICE_MIN:
        return None
    us = v.get("region") == "US"
    fm = _money(us)
    last = bars[-1]
    lo = min(b.get("l") or b["c"] for b in bars)
    hi = max(b.get("h") or b["c"] for b in bars)
    first, end = bars[0]["t"], last["t"]
    chg = (last["c"] / bars[0]["c"] - 1) * 100 if bars[0]["c"] else None
    step = max(1, len(bars) // 60)
    pick = bars[::step] + ([] if (len(bars) - 1) % step == 0 else [last])
    # fix187 (the live Apple page drawn again: "Sep 26" under two points a month apart and no "Nov 26"; "Dec 25" read as a day): each
    # point by its own day ("11 Dec 2025"), so no label names a month twice or reads as a date it isn't
    cats = [D._day(b["t"]) for b in pick]
    # fix187: under about a year of closes (a share listed in the year) the page and its range say the days they are of, never "the year"
    # or "52-week"
    try:
        year = (date.fromisoformat(end[:10]) - date.fromisoformat(first[:10])).days >= YEAR_DAYS
    except ValueError:
        year = len(bars) >= PRICE_DAYS - 5
    span, range_ = ("over the year", "52-week range") if year else (f"since {D._day(first)}", f"Range since {D._day(first)}")
    idx = (pr.get("index") or {})
    ib = {b["t"]: b["c"] for b in idx.get("bars") or [] if b.get("c")}
    common = [b for b in pick if b["t"] in ib]
    stack = [(f"Last close, {D._day(end)}", fm(last["c"])), (f"Change since {D._day(first)}", D._pc(chg, True))]
    # fix187: the index set beside the share only over the same days, its first and last both (its change is of the share's period)
    if len(common) >= PRICE_MIN // step and common and common[0]["t"] == pick[0]["t"] and common[-1]["t"] == pick[-1]["t"]:
        b0, i0 = pick[0]["c"], ib[pick[0]["t"]]
        series = [(f"{v['name']}", [round(b["c"] / b0 * 100, 1) for b in pick], D.BLUE),
                  (idx["name"], [round(ib[b["t"]] / i0 * 100, 1) if b["t"] in ib else None for b in pick], D.ORANGE)]
        title = f"Close against the {idx['name']}, both set to 100 on {D._day(first)}"
        ichg = (ib[common[-1]["t"]] / i0 - 1) * 100
        stack.append((f"{idx['name']} since {D._day(first)}", D._pc(ichg, True)))
    else:
        series = [(f"Close ({'$' if us else '₹'})", [b["c"] for b in pick], D.BLUE)]
        title = f"Daily close, {'$' if us else '₹'}, {D._day(first)} to {D._day(end)}"
    fmt = "num1t"          # fix187: a whole value whole on the axis ("130", never "130.0")
    s = D.Slide(f"Share price {span}", f"{D._pc(chg, True)} from {D._day(first)} to the {D._day(end)} close; the "
                f"{range_[:1].lower() + range_[1:]} {fm(lo)} to {fm(hi)}", eyebrow=eb("Price"))
    s.add("lines", (D.M, 1.75, 8.55, 4.55), cats=cats, series=series, fmt=fmt, title=title)
    s.add("range52", (9.45, 1.75, D.W_IN - D.M - 9.45, 1.35), low=lo, high=hi, now=last["c"], fmt=fm, title=range_)
    s.add("stack", (9.45, 3.3, D.W_IN - D.M - 9.45, 3.0), items=stack[:3])
    _source(s, f"Source: the exchange's daily prices ({'US market' if us else 'NSE'}), {D._day(first)} to {D._day(end)}; the range is the "
               f"highest and lowest trade of those days.")
    return s


def margins_slide(v: dict, eb):
    from . import deck as D
    n = v["numbers"]
    years = [y for y in n.get("years") or [] if y.get("sales")][-10:]
    bank = bool(n.get("bank"))
    net = [None if y.get("profit") is None else round(y["profit"] / y["sales"] * 100, 1) for y in years]
    series = [] if bank else [("EBITDA margin", [y.get("opm") for y in years], D.BLUE)]
    series += [("Net margin", net, D.ORANGE), ("Return on equity", [y.get("roe") for y in years], D.UP, True)]
    series = [x for x in series if sum(1 for z in x[1] if z is not None) >= 2]
    if len(years) < 2 or not series:
        return None
    month = date(2000, int(n.get("fye") or 3), 1).strftime("%B")
    s = D.Slide("Margins and returns by year", f"As a share of {'revenue' if bank else 'sales'}, and profit over shareholders' equity; "
                f"financial years ending {month}", eyebrow=eb("Numbers"))
    s.add("lines", (D.M, 1.75, 8.55, 4.55), cats=[fy(y["year"]) for y in years], series=series, fmt="pct", title="% a year")
    lab = fy(years[-1]["year"])
    items = [(f"{name}, {lab}", D._pc(vals[-1])) for name, vals, *_ in series if vals[-1] is not None]
    if items:
        s.add("stack", (9.45, 1.85, D.W_IN - D.M - 9.45, min(4.4, 1.45 * len(items))), items=items)
    _source(s, "Source: the company's reported annual results; net margin is net profit over "
               + ("revenue" if bank else "sales") + "; EBITDA is operating profit before depreciation, interest and tax.")
    return s


def quarters_slide(v: dict, eb):
    from . import deck as D
    n = v["numbers"]
    q = [r for r in n.get("quarters") or [] if r.get("sales") is not None][-8:]
    if len(q) < 2:
        return None
    us = v.get("region") == "US" or (n.get("unit") or "").startswith("$")
    unit = n.get("unit") or ("$ million" if us else "₹ crore")
    bank = bool(n.get("bank"))
    name = "Revenue" if bank else "Sales"
    ks, ws, _ = _figs([r["sales"] for r in q], us, unit)
    kp, wp, _ = _figs([r["profit"] for r in q], us, unit)
    cats = [short_quarter(r["quarter"]) for r in q]
    yoy = q[-1].get("sales_yoy")
    s = D.Slide("Quarterly results", f"{name} in the {q[-1]['quarter']} quarter {D._pc(yoy, True)} on the same quarter a year before"
                if yoy is not None else f"{name} and net profit, quarter by quarter", eyebrow=eb("Numbers"))
    s.add("columns", (D.M, 1.75, 5.9, 4.55), cats=cats, inr=not us, series=[(f"{name} ({ws})", [r["sales"] / ks for r in q], D.BLUE)])
    s.add("columns", (D.M + 6.23, 1.75, 5.9, 4.55), cats=cats, inr=not us,
          series=[(f"Net profit ({wp})", [None if r["profit"] is None else r["profit"] / kp for r in q], D.ORANGE)])
    _source(s, f"Source: the company's reported quarterly results, {q[0]['quarter']} to {q[-1]['quarter']}; each chart on its own scale.")
    return s


def cash_slide(v: dict, eb):
    from . import deck as D
    n = v["numbers"]
    if n.get("bank"):
        return None
    years = [y for y in n.get("years") or [] if y.get("cfo") is not None or y.get("debt") is not None][-6:]
    if len(years) < 2:
        return None
    us = v.get("region") == "US" or (n.get("unit") or "").startswith("$")
    unit = n.get("unit") or ("$ million" if us else "₹ crore")
    k, word, f = _figs([x for y in years for x in (y.get("cfo"), y.get("fcf"), y.get("debt"))], us, unit)
    d = lambda x: None if x is None else x / k
    series = [(f"Cash from operations ({word})", [d(y.get("cfo")) for y in years], D.BLUE),
              (f"Free cash flow ({word})", [d(y.get("fcf")) for y in years], D.UP),
              (f"Debt ({word})", [d(y.get("debt")) for y in years], D.ORANGE)]
    series = [x for x in series if any(z is not None for z in x[1])]
    last = years[-1]
    s = D.Slide("Cash flow and debt", f"In {fy(last['year'])}: cash from operations {f(last.get('cfo'))}, debt {f(last.get('debt'))} ({word})",
                eyebrow=eb("Numbers"))
    s.add("columns", (D.M, 1.75, D.CW, 4.55), cats=[fy(y["year"]) for y in years], inr=not us, series=series)
    _source(s, "Source: the company's reported cash flow statements and balance sheets; free cash flow is cash from operations less capex"
               + (" as reported." if n.get("capex_reported") else " (capex estimated from the balance sheet)."))
    return s


def holders_slide(v: dict, c: dict, eb):
    from . import deck as D
    qs = [q for q in c.get("holding") or [] if any(q.get(k) is not None for k, _ in HOLDERS)][-12:]
    if not qs:
        return None
    keys = [(k, lab) for k, lab in HOLDERS if any((q.get(k) or 0) > 0 for q in qs)]
    last = qs[-1]
    back = qs[-5] if len(qs) >= 5 else None
    items = []
    moves = []
    for k, lab in keys[:3]:
        if last.get(k) is None:
            continue
        items.append((f"{lab}, {last['quarter']}", f"{last[k]:.2f}%"))       # one line each: a stack's label never runs into its figure
        if back and back.get(k) is not None:
            moves.append(f"{lab.lower()} {D._pts(last[k] - back[k])}")
    s = D.Slide("Who owns it", f"Shares held by each group at the end of each quarter, {qs[0]['quarter']} to {last['quarter']}", eyebrow=eb("Shareholding"))
    s.add("holders", (D.M, 1.75, 8.55, 4.55), items=qs, keys=keys, title="% of shares, by quarter")
    if items:
        s.add("stack", (9.45, 1.85, D.W_IN - D.M - 9.45, min(4.4, 1.45 * len(items))), items=items)
    _source(s, "Source: the shareholding pattern the company files with the exchange each quarter."
            + (f" Over the year to {last['quarter']}: " + ", ".join(moves) + "." if moves else ""))
    return s


def peers_slide(v: dict, c: dict, eb):
    from . import deck as D
    pv = c.get("peers") or {}
    own, rows = pv.get("own"), (pv.get("rows") or [])[:PEERS_SHOWN]
    if not own or not rows:
        return None
    us = v.get("region") == "US"
    lender = bool(pv.get("lender"))
    cap = (lambda x: "–" if x is None else D.money(x, "$ million")) if us else (lambda x: "–" if x is None else D.cap_inr(x))
    pc = lambda x: D._pc(x) 
    cols = [("Company", lambda r: r["name"], 3.4, False), ("Market value", lambda r: cap(r.get("market_cap")), 1.6, True),
            ("Sales growth, 3y", lambda r: D._pc(r.get("sales_growth"), True), 1.5, True)]
    if not lender:
        cols.append(("EBITDA margin", lambda r: pc(r.get("ebitda")), 1.4, True))
    cols += [("Net margin", lambda r: pc(r.get("net")), 1.3, True), (pv.get("return_label") or "ROCE", lambda r: pc(r.get("ret")), 1.2, True),
             ("P/E", lambda r: "–" if r.get("pe") is None else f"{r['pe']:.1f}×", 1.1, True)]
    every = sorted([own] + rows, key=lambda r: -(r.get("market_cap") or 0))
    body = [[f(r) for _, f, _, _ in cols] for r in every]
    at = next(i for i, r in enumerate(every) if r is own)
    med = pv.get("median") or {}
    if med:
        body.append(["Median of the peers shown"] + [f(dict(med, name="")) for _, f, _, _ in cols[1:]])
    keep = [j for j in range(len(cols)) if j == 0 or any(not _empty(r[j]) for r in body)]      # no column of dashes (a lender's margins)
    cols, body = [cols[j] for j in keep], [[r[j] for j in keep] for r in body]
    tint = {(at, j): D.BLUE for j in range(len(cols))}
    s = D.Slide("Peers", f"{v['name']} beside {len(rows)} listed companies of its industry, marked in blue", eyebrow=eb("Peers"))
    s.add("table", (D.M, 1.75, D.CW, 4.5), head=[h for h, _, _, _ in cols], rows=body, widths=[w for _, _, w, _ in cols],
          colors=tint, strong=[at] + ([len(body) - 1] if med else []), numeric=[n for _, _, _, n in cols])
    when = f" as stored on {D._day(pv['as_of'])}" if pv.get("as_of") else ""
    _source(s, f"Peers: {pv.get('basis_words') or 'same industry'}. Market value at the last close{when}; growth, margins and returns from "
               "each company's latest reported year.")
    return s


def ai_slide(v: dict, c: dict, eb):
    from . import deck as D
    ai = c.get("ai") or {}
    text = D.sentences(str(ai.get("summary") or ""), 900)
    if not text:
        return None
    when = ""
    try:
        when = datetime.fromtimestamp(float(ai.get("generated_at")), tz=D.IST).date().isoformat()
    except (TypeError, ValueError, OverflowError):
        pass
    segs = [x for x in ai.get("segments") or [] if isinstance(x, dict) and x.get("label") and isinstance(x.get("share"), (int, float)) and x["share"] > 0][:6]
    s = D.Slide("The AI read", (f"The read on the company page, written by AI on {D._day(when)}" if when else "The read on the company page, written by AI")
                + (", with the segment mix it states" if len(segs) >= 2 else ""), eyebrow=eb("The AI read"))
    if len(segs) >= 2:
        s.add("hbars", (D.M, 1.75, 5.6, 4.5), cats=[x["label"] for x in segs], vals=[float(x["share"]) for x in segs],
              title="Share of revenue by segment, %", fmt="pct0")
        s.add("text", (D.M + 5.95, 1.8, D.CW - 5.95, 4.45), paras=[text], size=15, floor=D.BODY_MIN)
    else:
        s.add("text", (D.M, 1.8, D.CW, 4.45), paras=[text], size=17, floor=D.BODY_MIN)
    _source(s, AI_NOTE + " Check the filings before relying on a point.")
    return s


def events(v: dict, c: dict, today: date | None = None) -> list[dict]:
    """The dated events the company page lists: the results calendar's next and last results, and the filings the public page keeps."""
    from . import deck as D
    today = today or datetime.now(timezone.utc).astimezone(D.IST).date()
    out, seen = [], set()
    res = c.get("results") or {}
    nxt, last = res.get("next") or {}, res.get("last") or {}
    if nxt.get("date"):
        out.append({"at": nxt["date"], "text": "Results due: " + (str(nxt.get("purpose") or "").strip() or "board meeting for the quarter's results"),
                    "ahead": nxt["date"] >= today.isoformat()})
    if last.get("date"):
        out.append({"at": last["date"], "text": "Results: " + (str(last.get("purpose") or "").strip() or "board meeting for the quarter's results")})
    for f in (c.get("page") or {}).get("filings") or []:
        at, title = str(f.get("at") or "")[:10], str(f.get("title") or "").strip()
        if not at or not title or (at, title) in seen:
            continue
        seen.add((at, title))
        out.append({"at": at, "text": title})
    return sorted(out, key=lambda x: x["at"], reverse=True)[:EVENTS_SHOWN]


def events_slide(v: dict, c: dict, eb, today: date | None = None):
    from . import deck as D
    items = events(v, c, today)
    if not items:
        return None
    us = v.get("region") == "US"
    s = D.Slide("Events and filings", f"The latest {len(items)} dated events, newest first: {D._day(items[-1]['at'])} to {D._day(items[0]['at'])}",
                eyebrow=eb("Events"))
    s.add("timeline", (D.M, 1.75, D.CW, 4.55), items=items)
    _source(s, "Source: the company's filings with " + ("the SEC" if us else "the exchange (NSE)") + " and the results calendar the exchange publishes.")
    return s


BUSINESS = ("Business model", "Capex and growth plans")
LATER = ("Management report card", "Investor checklist")
STILL = "Not in this deck yet"


def weave(slides: list, v: dict, eb) -> None:
    """The company page's other sections, among the deep dive's own pages: the price after At a glance, margins after sales and profit, the
    quarters' bars before their table, cash and debt before Capex and cash, then who owns it, the peers, the AI read and the events. Only
    for a view made with `gather` (its "company" key); a page with nothing stored is skipped."""
    if "company" not in v:
        return
    _install()
    c = v.get("company") or {}

    def at(pred, default):
        return next((i for i, s in enumerate(slides) if pred(s.title)), default)

    def put(i, s):
        if s is not None:
            slides.insert(i, s)
    tail = [holders_slide(v, c, eb), peers_slide(v, c, eb), ai_slide(v, c, eb), events_slide(v, c, eb)]
    # the company's own pages first (they lead the reader in), the page-wide ones before the business and the checklist
    for s in reversed([x for x in tail[:2] if x]):
        put(at(lambda t: t.startswith(BUSINESS + LATER) or t.endswith("measures") or t == STILL, len(slides)), s)
    for s in [x for x in tail[2:] if x]:
        put(at(lambda t: t.startswith(LATER) or t == STILL, len(slides)), s)
    put(at(lambda t: t == "Capex and cash", at(lambda t: t.startswith("Business model"), None) or len(slides)), cash_slide(v, eb))
    put(at(lambda t: t == "The latest quarter" or (t.startswith("The last ") and t.endswith(" quarters")), 2), quarters_slide(v, eb))
    put(at(lambda t: t.endswith("and net profit"), 1) + 1, margins_slide(v, eb))
    put(at(lambda t: t == "At a glance", 0) + 1, price_slide(v, c, eb))
