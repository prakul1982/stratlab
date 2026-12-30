"""C: valuation over time and what today's price assumes (company plan 3.3 "Valuation", pages 12 and 13). History and arithmetic over
named inputs only: never a "fair value", a target, a single base case or a word on whether the price is high or low (S2).

1. The multiple's history (`history`, one ValuationBand a multiple): the P/E, P/B and EV/EBITDA at each month end over up to BAND_MAX_MONTHS,
   with its median, p10 and p90; and the dividend yield the same way. Worked out from:
   - month-end closes: the kept ones (figures/kept.py "company:closes": the deep dive's candles and the upkeep's one long read) and the
     month ends of the daily closes in the inputs (figures/price);
   - the per-share figures known at each month end: a year's EPS, book value per share (net worth over the shares, statements' `shares`),
     EBITDA, borrowings and cash are taken as known YEAR_LAG_DAYS after the year's end (results are filed within 60 days); where four
     quarters' EPS are stored, the trailing four quarters known QUARTER_LAG_DAYS after the latest quarter's end replace the year's EPS;
     the dividend a share is the year's EPS times its payout.
   - rel247: the newest balance sheet filed (`newest_book`: the half-year's in India, the latest quarter's in the US) from QUARTER_LAG_DAYS after
     its date: the page's own book value a share, and its borrowings and cash. So the latest months stand on the figures the cover's P/B and
     EV/EBITDA stand on (IndiGo's cover said 41.1x on September's book value and this page 29.4x on March's).
   A month whose denominator is nil or negative (a loss, no book) is left out and counted (`excluded`), never shown as a negative multiple.
   A month whose multiple is over FAR times the median of all its months, and apart from the rest (`far_from`), is left out too (IndiGo's book was
   near nil in 2021: 600 to 800 times, on whose scale every other month is one flat line). `left_out` names both kinds of months; the median, p10 and p90 are of the months kept,
   and `current` is the latest month's multiple whether it is kept or not.
   The band is drawn ("ok") from BAND_MIN_MONTHS month ends; with fewer it is "short" and says how many it has; with no closes stored it is
   "not_read_yet". The family's basis (the lens "company" block's valuation_basis) is the one the deck leads with; the others are kept.
2. What the price assumes (`assumes`, page 13, shown only to COMPANY_ASSUMES_AUDIENCE): for each discount rate in DISCOUNT_RATES and each
   exit multiple (the family's median among the peers, `family_median`; the company's own median over the band, `own_median`), the yearly
   growth over YEARS years the current multiple needs for the price to equal the discounted value at the exit multiple:
       today's multiple x (1 + r)^N = exit multiple x (1 + g)^N   =>   g = ((today's multiple / exit multiple) x (1 + r)^N)^(1/N) - 1
   for profit at the P/E (dividends not counted), or for book value at the P/B (a lender's or an insurer's; r is then a stated cost of
   equity). Beside it, what the company delivered over 3, 5 and 10 years (profit CAGR, model/ratios; a lender's book-value growth, worked
   out by model/ratios.growth) and the family's median of 5-year profit growth when the peers give one (cfix191: it was the 3-year).
   Labelled "not a forecast".
Pure: everything is read from the model's own parts and the inputs passed in."""
from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from ...theme_engine.contracts import Close, FigureValue, Period, SourceRef
from ..contracts import Assumes, AssumeRow, DataGap, LeftOut, Newest, Statements, Valuation, ValuationBand
from . import ratios as R

BAND_MIN_MONTHS = 36
BAND_MAX_MONTHS = 120
YEAR_LAG_DAYS = 60
QUARTER_LAG_DAYS = 45
FAR, APART = 5, 1.5          # rel247: a month over FAR times the median of all the months is not drawn nor counted, when it stands apart: every month
#                              left out is at least APART times the highest one kept (Hindustan Unilever's 62.4 beside a 62.0 stays)
DISCOUNT_RATES = (10.0, 12.0, 14.0)
YEARS = 10
METRICS = ("pe", "pb", "ev_ebitda", "div_yield")
WORDS = {"pe": "P/E", "pb": "P/B", "ev_ebitda": "EV/EBITDA", "div_yield": "dividend yield"}
UNITS = {"pe": "x", "pb": "x", "ev_ebitda": "x", "div_yield": "%"}
NOTE = "Arithmetic on today's price, not a forecast."
BOOK_FAMILIES = ("banks", "nbfc", "insurance", "life_insurance", "mortgage_insurance")


def _n(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _d(s) -> date | None:
    try:
        return date.fromisoformat(str(s or "")[:10])
    except ValueError:
        return None


def _r(x, places: int = 2):
    return None if x is None else round(float(x), places)


# ---------- month-end closes ----------
def month_closes(inputs: dict, daily_month_ends: list[Close]) -> tuple[list[tuple[str, float]], str]:
    """[(ISO day, close)] one a month, oldest first, at most BAND_MAX_MONTHS + 12; and where they came from."""
    piece = ((inputs.get("kept") or {}).get("closes")) if isinstance(inputs.get("kept"), dict) else None
    by: dict[str, tuple[str, float]] = {}
    srcs = []
    for row in (piece or {}).get("rows") or [] if isinstance(piece, dict) else []:
        if isinstance(row, list) and len(row) == 2 and _d(row[0]) and _n(row[1]):
            by[str(row[0])[:7]] = (str(row[0])[:10], float(row[1]))
    today = str(inputs.get("as_of") or "")[:7]
    by = {m: x for m, x in by.items() if not today or m < today}          # a month still trading has no month end yet, whoever kept it
    if by:
        srcs.append("kept month-end closes (" + ", ".join((piece or {}).get("sources") or ["the server's candles"]) + ")")
    n0 = len(by)
    for c in daily_month_ends or []:
        if c.date and c.price and (not today or c.date[:7] < today):
            if c.date[:7] not in by or by[c.date[:7]][0] <= c.date:
                by[c.date[:7]] = (c.date, float(c.price))
    if len(by) > n0 or (daily_month_ends and not srcs):
        srcs.append("the month ends of the stored daily closes")
    rows = [by[m] for m in sorted(by)][-(BAND_MAX_MONTHS + 12):]
    return rows, "; ".join(srcs)


# ---------- the per-share figures known at a day ----------
def _line(st: Statements, line: str) -> list[tuple[date, float | None]]:
    out = []
    for y, fv in zip(st.years, st.lines.get(line) or []):
        e = _d(y.end)
        if e is not None:
            out.append((e, fv.value if fv.usable() else None))
    return out


def _known(rows: list[tuple[date, float | None]], d: date, lag: int) -> tuple[date | None, float | None]:
    """The latest (end, value) whose end + lag is on or before d (its value may be None: not stated)."""
    got = [(e, v) for e, v in rows if e + timedelta(days=lag) <= d]
    return got[-1] if got else (None, None)


def ttm_eps(quarters, d: date) -> float | None:
    """The sum of the four latest quarters' EPS known at d (QUARTER_LAG_DAYS after the latest one's end), when all four are stated and
    consecutive; else None."""
    qs = [(q, _d(q.period_end)) for q in quarters or [] if _d(q.period_end) and _d(q.period_end) + timedelta(days=QUARTER_LAG_DAYS) <= d]
    qs.sort(key=lambda t: t[1])
    last = qs[-4:]
    if len(last) < 4 or any(q.eps is None for q, _e in last):
        return None
    if any(not (80 <= (b - a).days <= 100) for (_q, a), (_q2, b) in zip(last, last[1:])):
        return None
    return sum(q.eps for q, _e in last)


@dataclass(frozen=True)
class Book:
    """The newest balance sheet filed: its date, and what of it is held (a share's book value, the shares, borrowings less cash)."""
    end: date
    lag: int
    bvps: float | None = None
    shares: float | None = None
    net_debt: float | None = None


def _month_end(label: str) -> date | None:
    """"Sep 2026" -> 30 Sep 2026; None for a label that names no month."""
    try:
        d = datetime.strptime(str(label or "").strip(), "%b %Y").date()
    except ValueError:
        return None
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def _latest_sheet(st: Statements, quarters, region: str) -> date | None:
    """The date of the newest balance sheet a company has filed when no table names it: every quarter's end in the US; in India the year's end and the
    half-year's, so the latest quarter's end that is one of the two."""
    ends = sorted(e for q in quarters or [] if (e := _d(q.period_end)))
    last = next((e for y in reversed(st.years) if (e := _d(y.end))), None)
    if region != "US" and last is not None:
        ends = [e for e in ends if (e.month - last.month) % 6 == 0]
    return max([e for e in (last, ends[-1] if ends else None) if e], default=None)


def newest_book(inputs: dict, newest: Newest | None, st: Statements, quarters) -> Book | None:
    """rel247: the balance sheet the page's own P/B stands on (its `book_value`), with the date it is of: the page's, else the newest balance sheet
    held (`newest.at`), else the latest one due (_latest_sheet). None when neither a book value nor a balance sheet is held."""
    pf = inputs.get("page_facts") if isinstance(inputs.get("page_facts"), dict) else {}
    page = _n(pf.get("book_value")) if (pf.get("basis") or st.basis) == st.basis else None
    at = _month_end(newest.at) if newest is not None else None
    equity = newest.equity if at else None
    if page is None and equity is None:
        return None
    end = _month_end(pf.get("book_as_of")) or at or _latest_sheet(st, quarters, str(inputs.get("region") or ""))
    year = next((e for y in reversed(st.years) if (e := _d(y.end))), None)
    if end is None or (year is not None and end < year):
        return None
    same = at == end
    shares = equity / page if same and equity and page and equity / page > 0 else None
    if page is None and same:
        _e, held = _known(_line(st, "shares"), date.max - timedelta(days=YEAR_LAG_DAYS), 0)
        page = equity / held if equity is not None and held else None
        shares = held
    debt = newest.debt - (newest.cash or 0.0) - (newest.short_term_investments or 0.0) if same and newest.debt is not None else None
    return Book(end, YEAR_LAG_DAYS if end == year else QUARTER_LAG_DAYS, page, shares, debt)


def per_share(st: Statements, quarters, d: date, book: Book | None = None) -> dict:
    """The figures known at day d: eps, bvps, dps, ebitda, net_debt, shares (None where not stated)."""
    lines = {k: _line(st, k) for k in ("eps", "net_worth", "shares", "ebitda", "borrowings", "cash", "dividend_payout")}
    end, eps = _known(lines["eps"], d, YEAR_LAG_DAYS)
    q = ttm_eps(quarters, d)
    if q is not None:
        eps = q
    _e, nw = _known(lines["net_worth"], d, YEAR_LAG_DAYS)
    _e, sh = _known(lines["shares"], d, YEAR_LAG_DAYS)
    _e, ebitda = _known(lines["ebitda"], d, YEAR_LAG_DAYS)
    _e, debt = _known(lines["borrowings"], d, YEAR_LAG_DAYS)
    _e, cash = _known(lines["cash"], d, YEAR_LAG_DAYS)
    _e, payout = _known(lines["dividend_payout"], d, YEAR_LAG_DAYS)
    _e, y_eps = _known(lines["eps"], d, YEAR_LAG_DAYS)
    bvps = nw / sh if nw is not None and sh else None
    net_debt = (debt or 0.0) - (cash or 0.0) if debt is not None else None
    if book is not None and book.end + timedelta(days=book.lag) <= d:
        bvps = book.bvps if book.bvps is not None else bvps
        if book.net_debt is not None and book.shares:
            sh, net_debt = book.shares, book.net_debt
    return {"eps": eps, "bvps": bvps, "shares": sh, "ebitda": ebitda, "net_debt": net_debt,
            "dps": y_eps * payout / 100 if y_eps is not None and payout is not None and y_eps > 0 else None, "year_end": end}


def multiple_at(metric: str, close: float, ps: dict) -> tuple[str, float | None]:
    """("ok", value) | ("excluded", None) a loss or no book | ("unavailable", None) not stated."""
    if metric == "pe":
        e = ps["eps"]
        return ("unavailable", None) if e is None else ("excluded", None) if e <= 0 else ("ok", close / e)
    if metric == "pb":
        b = ps["bvps"]
        return ("unavailable", None) if b is None else ("excluded", None) if b <= 0 else ("ok", close / b)
    if metric == "ev_ebitda":
        if ps["shares"] is None or ps["ebitda"] is None or ps["net_debt"] is None:
            return "unavailable", None
        if ps["ebitda"] <= 0:
            return "excluded", None
        return "ok", (close * ps["shares"] + ps["net_debt"]) / ps["ebitda"]
    if metric == "div_yield":
        return ("unavailable", None) if ps["dps"] is None else ("ok", ps["dps"] / close * 100)
    return "unavailable", None


def _pct(xs: list[float], p: float) -> float:
    """The p-th percentile (0..100), linear between the closest ranks (statistics.quantiles' inclusive method)."""
    s = sorted(xs)
    if len(s) == 1:
        return s[0]
    k = (len(s) - 1) * p / 100
    lo = int(k)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def far_from(vals: list[float]) -> float | None:
    """The lowest multiple that is far beyond the rest: over FAR times the median of them all and at least APART times the next one below it. None when
    no month stands apart."""
    if not vals:
        return None
    s, limit = sorted(vals), FAR * statistics.median(vals)
    return next((b for a, b in zip(s, s[1:]) if b > limit and b >= APART * a), None)


def _spans(months: list[tuple[str, str]]) -> list[LeftOut]:
    """The runs of months left out, from [(month label, "" kept | "nil" | "far")] oldest first."""
    out: list[LeftOut] = []
    before = ""
    for lab, why in months:
        if why and why == before:
            out[-1] = out[-1].model_copy(update={"last": lab})
        elif why:
            out.append(LeftOut(first=lab, last=lab, why=why))
        before = why
    return out


LEFT_WHY = {"pe": "it had no profit to set the price against", "pb": "its net worth was nil or below", "ev_ebitda": "its EBITDA was nil or below"}


def left_words(b: ValuationBand | None) -> str:
    """"Not drawn: Jun 2022 to May 2024, when its net worth was nil or below; ...": the months left out of a multiple's history and the rule its median
    and percentiles are worked out by, in words; "" when every month is in it."""
    if b is None or not b.left_out:
        return ""
    def runs(why):
        xs = [x.first if x.first == x.last else f"{x.first} to {x.last}" for x in b.left_out if x.why == why]
        return ", ".join(xs[:-1]) + (" and " if len(xs) > 1 else "") + xs[-1] if xs else ""
    parts = [f"{runs('nil')}, when {LEFT_WHY.get(b.metric, 'there was nothing to set the price against')}"] if runs("nil") else []
    if runs("far"):
        parts.append(f"{runs('far')}, when the multiple was over five times its median and far above every other month")
    return f"Not drawn: {'; '.join(parts)}. The median and the percentiles are of the months drawn."


def band(metric: str, closes: list[tuple[str, float]], st: Statements, quarters, sym: str, src: str, book: Book | None = None) -> ValuationBand:
    """One multiple's month-end band (see the module's note)."""
    unit = UNITS[metric]
    pts, excluded = [], 0
    months: list[tuple[str, str]] = []
    for day, close in closes[-BAND_MAX_MONTHS:]:
        d = _d(day)
        state, v = multiple_at(metric, close, per_share(st, quarters, d, book))
        months.append((d.strftime("%b %Y"), "nil" if state == "excluded" else ""))
        if state == "excluded":
            excluded += 1
        if state != "ok" or v is None:
            continue
        pts.append(FigureValue(key=metric, value=_r(v), unit=unit, period=Period(label=d.strftime("%b %Y"), end=day),
                               source=SourceRef(kind="valuation", ref=f"valuation:{metric}:{sym}:{day}", as_of=day)))
    basis = {"pe": "price over the trailing earnings a share known at the month end (four quarters' EPS where stored, else the year's)",
             "pb": "price over the book value a share of the latest balance sheet filed by the month end (a year's, or the newest half-year's or quarter's)",
             "ev_ebitda": "market value plus the borrowings less the cash of the latest balance sheet filed, over the latest year's EBITDA",
             "div_yield": "the latest year's dividends a share, special ones included (EPS times its payout), over the price; today's is of the regular dividends alone"}[metric]
    if not closes:
        return ValuationBand(metric=metric, state="not_read_yet", basis=basis, note="no month-end closes are stored for the company yet")
    if not pts:
        why = "every month a loss or nil" if excluded else "the per-share figures it needs are not stated"
        return ValuationBand(metric=metric, state="not_meaningful" if excluded else "not_read_yet", months=0, excluded=excluded,
                             basis=basis, note=why)
    current, left_out = pts[-1], []
    if metric != "div_yield":
        limit = far_from([p.value for p in pts])
        far = {p.period.label for p in pts if limit is not None and p.value >= limit}
        pts = [p for p in pts if p.period.label not in far]
        left_out = _spans([(lab, "far" if lab in far else why) for lab, why in months])
    vals = [p.value for p in pts]
    since, until = pts[0].period.end, pts[-1].period.end

    def stat(name, v):
        return FigureValue(key=f"{metric}_{name}", value=_r(v), unit=unit, period=Period(label=f"{pts[0].period.label} to {pts[-1].period.label}",
                           end=until, months=len(pts)), source=SourceRef(kind="valuation", ref=f"valuation:{metric}:{sym}:{name}", as_of=until))
    state = "ok" if len(pts) >= BAND_MIN_MONTHS else "short"
    note = "" if state == "ok" else f"{len(pts)} month ends stored; the band needs {BAND_MIN_MONTHS}"
    return ValuationBand(series=pts, median=stat("median", statistics.median(vals)), p10=stat("p10", _pct(vals, 10)),
                         p90=stat("p90", _pct(vals, 90)), metric=metric, state=state, months=len(pts), since=since, until=until,
                         basis=basis + f" ({src})" if src else basis, current=current, excluded=excluded, note=note, left_out=left_out)


# ---------- what the price assumes ----------
def implied_growth(now_multiple: float, exit_multiple: float, rate: float, years: int = YEARS) -> float | None:
    """The yearly growth g (in %) with now x (1 + r)^N = exit x (1 + g)^N; None when either multiple is nil or negative."""
    if not now_multiple or not exit_multiple or now_multiple <= 0 or exit_multiple <= 0:
        return None
    return R.r((((now_multiple / exit_multiple) * (1 + rate / 100) ** years) ** (1 / years) - 1) * 100)


SAME_GROWTH = 1.0            # points a year: growth a share and in all this close say the same thing (rel206)


def _quartile(xs: list[float], q: float) -> float | None:
    if len(xs) < 3:
        return None
    k = (len(xs) - 1) * q
    lo = int(k)
    return xs[lo] + (xs[min(lo + 1, len(xs) - 1)] - xs[lo]) * (k - lo)


def assumes(val: Valuation, family: str, lender: bool, st: Statements, ratios, peers, history: dict[str, ValuationBand]) -> Assumes:
    book = lender or family in BOOK_FAMILIES
    metric = "pb" if book else "pe"
    grows = "book" if book else "profit"
    now = getattr(val, metric)
    exits: dict[str, FigureValue] = {}
    agg = (peers.aggregates or {}).get(metric) if peers is not None and peers.enough else None
    if agg is not None and agg.value is not None and agg.value > 0 and agg.n >= 3:
        exits["family_median"] = FigureValue(key=f"{metric}_family_median", value=_r(agg.value), unit="x",
                                             period=Period(label=f"{agg.n} peers"), source=SourceRef(kind="peers", ref=f"co:peers:{metric}"))
    b = history.get(metric)
    if b is not None and b.state == "ok" and b.median is not None and b.median.value and b.median.value > 0:
        exits["own_median"] = b.median
    if len(exits) == 1:
        # us211 (the live US decks: one exit multiple, one wide column): its low and high beside it, a quarter of the way in from either
        # end of the peers' (one of them at hundreds of times its earnings is no exit) or, for the company's own, the tenth and ninetieth of
        # its month ends
        if agg is not None and "family_median" in exits:
            got = sorted(fv.value for p in peers.members if (fv := p.figures.get(metric)) is not None and fv.usable() and fv.value > 0)
            ends = {"family_low": _quartile(got, 0.25), "family_high": _quartile(got, 0.75)}
        else:
            ends = {"own_low": b.p10.value if b.p10 is not None else None, "own_high": b.p90.value if b.p90 is not None else None}
        mid = next(iter(exits.values()))
        for k, v in ends.items():
            if v and v > 0 and _r(v) != mid.value:
                exits[k] = mid.model_copy(update={"key": f"{metric}_{k}", "value": _r(v)})
    hist = {}
    # deep206deck: the multiple is a price over book value or earnings a share, so the growth it needs is a share's, and the growth
    # delivered is said a share too wherever the share counts are stated (HDFC Bank's book grew +22.8% a year over five years with the
    # July 2023 merger's new shares in it; a share's book grew far less); the company's total where they are not
    line = "net_worth" if book else "profit"
    each = {n: R.growth(st, line, n, f"{'book' if book else 'profit'}_ps_cagr_{n}y", per_share=True) for n in (3, 5, 10)}
    whole = {n: (R.growth(st, "net_worth", n, f"book_cagr_{n}y") if book else ratios.values.get(f"profit_cagr_{n}y")) for n in (3, 5, 10)}
    # a share's growth only where new shares were issued in the ten years (else a share's and the company's are one, and the peers'
    # median, a company's total, stays beside them)
    per_share = bool(R.share_jumps(st)) and any(fv.usable() for fv in each.values()) and all(
        each[n].usable() or not (whole[n] is not None and whole[n].usable()) for n in (3, 5, 10))
    for n in (3, 5, 10):
        fv = each[n] if per_share else whole[n]
        if fv is not None:
            hist[f"{n}y"] = fv.model_copy(update={"unit": "%"})
    fam = None
    # cfix191: the peers' five-year profit growth (model/peers keeps it under the company's own id), the years the page names beside the
    # company's own five ("Family median, five years"); it was their three-year growth under that label
    # rel206: the peers' median is of their total profit growth, so beside growth a share it is printed only where the company's share count
    # makes no odds (its two five-year rates within SAME_GROWTH points of each other), never where new shares or a buy-back part them
    e5, w5 = each[5], whole[5]
    same = not per_share or (e5.usable() and w5 is not None and w5.usable() and abs(e5.value - w5.value) < SAME_GROWTH)
    a5 = (peers.aggregates or {}).get("profit_cagr_5y") if peers is not None and peers.enough and not book and same else None
    if a5 is not None and a5.value is not None and a5.n >= 3:
        fam = FigureValue(key="profit_growth_family_median", value=_r(a5.value), unit="%", period=Period(label=f"{a5.n} peers"),
                          source=SourceRef(kind="peers", ref="co:peers:profit_cagr_5y"))
    named = [f"today's {WORDS[metric]} ({now.period.label if now is not None else 'not stated'})", f"{YEARS} years",
             "discount rates " + ", ".join(f"{r:g}%" for r in DISCOUNT_RATES) + (" (a stated cost of equity)" if book else ""),
             "exit multiples: " + (", ".join({"family_median": "the family's median among the peers", "own_median": "the company's own "
                                                "median over its month-end history", "family_low": "the multiple a quarter of the peers are under",
                                                "family_high": "the one a quarter are over", "own_low": "its low (a tenth of the months were lower)",
                                                "own_high": "its high (a tenth were higher)"}[k] for k in exits) or "none stored"),
             "dividends not counted"]
    base = dict(grows=grows, per_share=per_share, issued=R.share_jumps(st), metric=metric, years=YEARS, price=val.close if val.close.price else None, start=now, exits=exits,
                discount_rates=list(DISCOUNT_RATES), note=NOTE, inputs_named=named, company_history=hist, family_median=fam)
    if now is not None and now.state == "n.a." and "loss" in now.flags:        # ov r1 (Emerald Leisures: "Today's P/E is not stated: not read yet" of a year of loss)
        return Assumes(**base, state="not_meaningful", why=f"a year of loss has no {WORDS[metric]}")
    if now is None or not now.usable() or (now.value or 0) <= 0:
        return Assumes(**base, state="not_meaningful" if now is not None and now.usable() else "not_read_yet",
                       why=f"today's {WORDS[metric]} is " + ("nil or negative" if now is not None and now.usable() else "not stated"))
    if not exits:
        return Assumes(**base, state="not_read_yet", why="no exit multiple is stored: the peers' median needs 3 peers with figures, the "
                                                          f"company's own median needs {BAND_MIN_MONTHS} month ends of history")
    grid = [AssumeRow(discount_rate=r, exit_multiple=x.value, implied_growth_10y=implied_growth(now.value, x.value, r), exit_basis=k,
                      metric=metric) for k, x in exits.items() for r in DISCOUNT_RATES]
    return Assumes(**base, grid=grid, state="ok")


def history_and_assumes(val: Valuation, inputs: dict, daily_month_ends: list[Close], st: Statements, quarters, ratios, peers,
                        family: str, lender: bool, basis: str, newest: Newest | None = None) -> tuple[Valuation, list[DataGap]]:
    """The valuation with its month-end history (every multiple) and what the price assumes; the gaps."""
    sym = str(inputs.get("symbol") or "")
    closes, src = month_closes(inputs, daily_month_ends)
    metrics = [m for m in METRICS if not (lender and m == "ev_ebitda")]
    book = newest_book(inputs, newest, st, quarters)
    hist = {m: band(m, closes, st, quarters, sym, src, book) for m in metrics}
    hist = {m: b for m, b in hist.items() if b.state != "not_read_yet" or m == basis or (basis not in hist and m == "pe")}
    out = val.model_copy(update={"history": hist})
    out = out.model_copy(update={"assumes": assumes(out, family, lender, st, ratios, peers, hist)})
    gaps = []
    lead = hist.get(basis) or hist.get("pe")
    if lead is not None and lead.state != "ok":
        gaps.append(DataGap(section="valuation", what=f"the {WORDS[lead.metric]}'s month-end history: {lead.note or lead.state}", why="not_read_yet"))
    if out.assumes.state not in ("ok", "not_meaningful"):          # one that has no meaning (a loss) is nothing left unread
        gaps.append(DataGap(section="assumes", what=f"what the price assumes: {out.assumes.why}", why="not_read_yet"))
    return out, gaps
