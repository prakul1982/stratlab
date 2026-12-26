"""The stock lending (SLB) desk: what lending fees shares actually traded at on the exchange's Securities Lending and
Borrowing segment, for the stocks you hold or watch.

The exchange's daily SLB bhavcopy lists every series that traded that day: the series (named for the month it ends),
its expiry, the lending fee per share (open, high, low, close), the shares lent and the fee paid in all, and the
number of trades. StratLab keeps each day's traded lines (the stock desks' job, exchange_days.py) with the share's
closing price that day, and works out:
- the average fee per share a day's trades paid (fee paid / shares), and that fee as a percent of the share price,
  annualised over the calendar days the series had left;
- for the last 30 and 90 days: the days with any trade, the shares lent and the range of annualised fees.
The exchange's eligibility list says whether a stock can be lent on the segment at all.

Facts with dates. Past traded fees aren't what lending would fetch: demand and fees vary, most stocks see little or no
lending, and StratLab doesn't arrange lending (that goes through an approved intermediary, usually your broker)."""
import re
from datetime import date, timedelta

from fastapi import APIRouter, Depends

from . import exchange_days as X
from .auth import current_profile
from .intel.net import TTLCache, num
from .responses import err, ok

PREFIX = "slb:"
_cache = TTLCache(max_items=24)           # the market over the days readers typed
SLB_BHAV = X.ARCHIVE + "/archives/slbs/bhavcopy/SLBM_BC_{dmy}.DAT"
ELIGIBLE = X.ARCHIVE + "/archives/slbs/seclist/SLB_ELG_SEC_{dmy}.csv"
ELIGIBLE_KEY = PREFIX + "eligible"        # {"as_of", "symbols": [...]}
KEEP = 260                                # trading days kept: about a year (O3; it was six months)
WINDOWS = (30, 90)
MAX_SYMBOLS = 120                         # stocks one request can ask about
SYMBOL = re.compile(r"^[A-Z0-9&\-]{1,20}$")
SOURCE = "the exchange's daily securities lending file and its list of securities eligible for lending"
NOTE = ("Past traded lending fees with their dates, from the exchange's SLB segment. Actual demand and fees vary, many "
        "stocks see no lending on most days, and StratLab doesn't arrange lending: that goes through an approved "
        "intermediary, usually your broker.")
FACTS = [
    ("How it works", "You lend shares you hold for a fixed series (up to about a year) and get a fee per share; the "
                     "borrower returns the same number of shares when the series ends."),
    ("Dividends and corporate actions", "While the shares are lent, the borrower pays you the value of dividends and "
                                        "other corporate-action benefits through the clearing corporation. You can't "
                                        "vote the shares while they're lent."),
    ("Recall", "A lender can ask for the shares back early (a recall) by borrowing back in the market, at that day's "
               "fee, which may differ from the fee earned."),
    ("Tax", "The lending fee is taxed as other income at your slab rate. Lending isn't a sale: the holding period and "
            "the cost of the shares don't change."),
    ("Session", "The SLB segment trades from 9:00 to 17:00 on trading days (from 7 Sep 2026)."),
]


# ---------- reading the files ----------
def _day(v: str) -> str | None:
    from datetime import datetime
    try:
        return datetime.strptime(str(v or "").strip(), "%d-%b-%Y").date().isoformat()
    except ValueError:
        return None


def bhav_rows(text: str) -> tuple[str | None, dict[str, list[list]]]:
    """The SLB bhavcopy: (its trade day, {symbol: [[series, expiry, open, high, low, close, shares, fee paid, trades],
    ...]}). Each line reads: name, symbol, series, expiry, a flag, the previous close, open, high, low and close fee
    per share, a blank, shares, value, the series' high and low, the trade date and the number of trades."""
    out: dict[str, list[list]] = {}
    day = None
    seen = 0
    for line in str(text or "").splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 17:
            continue
        sym, series, exp = parts[1].upper(), parts[2].upper(), _day(parts[3])
        qty, value, trades = num(parts[11]), num(parts[12]), num(parts[16])
        if not SYMBOL.match(sym) or not exp or not qty or qty <= 0:
            continue
        seen += 1
        day = day or _day(parts[15])
        out.setdefault(sym, []).append([series, exp, num(parts[6]), num(parts[7]), num(parts[8]), num(parts[9]),
                                        int(qty), round(value or 0.0, 2), int(trades or 0)])
    if text and text.strip() and not seen and "<html" in text[:300].lower():
        raise ValueError("not the SLB bhavcopy")
    return day, out


def eligible_rows(text: str) -> set[str]:
    """The symbols eligible for lending (normal eligibility "E" in any series)."""
    out = set()
    for r in X.rows_of(text):
        r = {k.lower(): v for k, v in r.items()}
        if (r.get("normal eligibility") or "").upper() == "E" and SYMBOL.match((r.get("symbol") or "").upper()):
            out.add(r["symbol"].upper())
    return out


# ---------- the arithmetic ----------
def avg_fee(line: list) -> float | None:
    """The average fee per share a day's trades in one series paid: fee paid / shares lent."""
    qty, value = line[6], line[7]
    return round(value / qty, 4) if qty and value else None


def annualised(fee: float | None, price: float | None, day: str, expiry: str) -> float | None:
    """A fee per share as a percent of the share price, over the calendar days the series had left, scaled to a year."""
    if not fee or not price or price <= 0:
        return None
    days = (date.fromisoformat(expiry) - date.fromisoformat(day)).days
    if days <= 0:
        return None
    return round(100 * fee / price * 365 / days, 2)


def point(row: dict) -> list | None:
    """A stock's day: [the share's close, [[series, expiry, average fee, annualised %, shares, trades], ...]]."""
    return [row.get("p"), [[ln[0], ln[1], avg_fee(ln), ln_ann, ln[6], ln[8]] for ln, ln_ann in zip(row["l"], row.get("a") or [])]]


def summary(series: list[list], today: str, days: int) -> dict:
    """The last `days` calendar days of a stock's traded lines: days with any trade, shares lent, fee paid, the range
    and share-weighted average of the annualised fee, and the newest trade."""
    since = (date.fromisoformat(today) - timedelta(days=days)).isoformat()
    return {"days": days, **summed([p for p in series if p[0] > since])}


def summed(series: list[list]) -> dict:
    """What a stock's days of traded lines come to; `summary` over its last days, or any days a reader typed (Release 241)."""
    hit = [p for p in series if p[2]]
    lines = [(p[0], ln) for p in hit for ln in p[2]]
    anns = [(ln[3], ln[4]) for _, ln in lines if ln[3] is not None]
    qty = sum(ln[4] or 0 for _, ln in lines)
    newest = max(lines, key=lambda x: (x[0], x[1][4] or 0)) if lines else None
    return {"traded_days": len({d for d, _ in lines}), "shares": qty, "lines": len(lines),
            "fee_paid": round(sum((ln[2] or 0) * (ln[4] or 0) for _, ln in lines), 2),
            "ann_low": min((a for a, _ in anns), default=None), "ann_high": max((a for a, _ in anns), default=None),
            "ann_avg": round(sum(a * q for a, q in anns) / sum(q for _, q in anns), 2) if anns and sum(q for _, q in anns) else None,
            "last": {"day": newest[0], "series": newest[1][0], "expiry": newest[1][1], "fee": newest[1][2], "ann": newest[1][3]} if newest else None}


# ---------- the desk ----------
class Desk(X.Desk):
    name = "slb"
    what = "daily securities lending file"
    ready_at = "19:00"
    backfill_days = 260
    store = X.DayStore(PREFIX, KEEP, point, shards=8, rows_keep=40)      # a year of each lender's series, whole day records for the newest forty

    def read(self, files: X.Files, day: date):
        text = files.text(SLB_BHAV.format(dmy=X.dmy(day)), want=".dat")
        if text is None:
            return None
        got_day, lines = bhav_rows(text)
        if got_day and got_day != day.isoformat():
            return None
        cash = X.cash_closes(files, day) or {}
        rows = {}
        for sym, ls in lines.items():
            price = (cash.get(sym) or {}).get("close")
            rows[sym] = {"p": price, "l": ls, "a": [annualised(avg_fee(ln), price, day.isoformat(), ln[1]) for ln in ls]}
        self._eligible(files, day)
        return rows, {"stocks": len(rows), "lines": sum(len(v) for v in lines.values())}

    def _eligible(self, files: X.Files, day: date):
        """The eligibility list, read with the newest day only (it changes rarely)."""
        cur = X._load(ELIGIBLE_KEY, {})
        if str(cur.get("as_of") or "") >= day.isoformat():
            return
        try:
            text = files.text(ELIGIBLE.format(dmy=X.dmy(day)))
        except Exception:
            return
        syms = eligible_rows(text) if text else set()
        if len(syms) >= 20:                     # the real list has over a thousand; a stub is a broken answer
            X._save(ELIGIBLE_KEY, {"as_of": day.isoformat(), "symbols": sorted(syms)})


DESK = Desk()


def eligible() -> dict:
    return X._load(ELIGIBLE_KEY, {})


# ---------- views ----------
def span(start: str, end: str) -> tuple[str, str] | None:
    """The two days a reader typed, both inside the days kept (400 in plain words otherwise); None when they typed none."""
    if not (start or end):
        return None
    try:
        a, b = date.fromisoformat(start).isoformat(), date.fromisoformat(end).isoformat()
    except ValueError:
        err(400, "bad_days", "Give two days, the first and the last.")
    days = DESK.store.days()
    if a > b:
        err(400, "bad_days", "The first day can't be after the last one.")
    if not days or a < days[0] or b > days[-1]:
        err(400, "not_held", f"Lending is kept from {X.day_words(days[0])} to {X.day_words(days[-1])}: pick two days inside that." if days else "No lending day is kept yet.")
    if not any(a <= d <= b for d in days):
        err(400, "not_held", "The exchange was shut on every day from the first to the last of those.")
    return a, b


def for_symbol(symbol: str, with_days: bool = True, own: tuple[str, str] | None = None) -> dict:
    """One stock's lending facts: eligibility, the 30- and 90-day summaries and, with `with_days`, each traded line. `own`: two days a
    reader typed, whose summary comes as `own` and whose lines are listed too when they go back further."""
    sym = symbol.upper()
    days = DESK.store.days()
    today = days[-1] if days else None
    elig = eligible()
    ser = DESK.store.series(sym)
    out = {"symbol": sym, "eligible": (sym in set(elig.get("symbols") or [])) if elig.get("symbols") else None,
           "eligible_as_of": elig.get("as_of"), "as_of": today}
    if not today:
        return {**out, "summaries": [], "trades": []}
    out["summaries"] = [summary(ser, today, n) for n in WINDOWS]
    if own:
        out["own"] = summed([p for p in ser if own[0] <= p[0] <= own[1]])
    if with_days:
        since = (date.fromisoformat(today) - timedelta(days=max(WINDOWS))).isoformat()
        if own:
            since = min(since, (date.fromisoformat(own[0]) - timedelta(days=1)).isoformat())
        out["trades"] = [{"day": p[0], "price": p[1], "series": ln[0], "expiry": ln[1], "fee": ln[2], "ann": ln[3],
                          "shares": ln[4], "trades": ln[5]}
                         for p in reversed(ser) if p[0] > since for ln in (p[2] or [])]
        out["history"] = daily_fees(ser)
    return out


def daily_fees(series: list[list]) -> list[dict]:
    """A stock's lending day by day for as long as it is stored, oldest first: the share-weighted annualised fee of the day's trades,
    the shares lent and the fee paid in all, only for days with trades (a day with none has no fee to draw)."""
    out = []
    for p in series:
        lines = p[2] or []
        qty = sum(ln[4] or 0 for ln in lines)
        if not qty:
            continue
        w = [(ln[3], ln[4] or 0) for ln in lines if ln[3] is not None]
        out.append({"day": p[0], "ann": round(sum(a * q for a, q in w) / sum(q for _, q in w), 2) if w and sum(q for _, q in w) else None,
                    "shares": qty, "fee_paid": round(sum((ln[2] or 0) * (ln[4] or 0) for ln in lines), 2)})
    return out


def market(rec: tuple[str, dict] | None = None) -> dict | None:
    """The whole segment on its newest stored day, one row per stock that had lending trades: shares lent, fee paid,
    trades and the share-weighted annualised fee, most shares lent first (DF-022: with no holdings or watchlist the page
    had nothing to show). Facts of one day, not what lending would fetch."""
    rec = rec if rec is not None else DESK.store.latest()
    if not rec:
        return None
    day, data = rec
    rows = []
    for sym, row in (data.get("rows") or {}).items():
        lines, anns = row.get("l") or [], row.get("a") or []
        shares = sum(int(ln[6] or 0) for ln in lines)
        if not shares:
            continue
        weighted = [(a, int(ln[6] or 0)) for ln, a in zip(lines, anns) if a is not None]
        rows.append({"symbol": sym, "value": round(shares * row["p"], 2) if row.get("p") else None, "shares": shares, "fee_paid": round(sum(ln[7] or 0 for ln in lines), 2), "trades": sum(int(ln[8] or 0) for ln in lines),
                     "series": len(lines), "price": row.get("p"),
                     "ann": round(sum(a * q for a, q in weighted) / sum(q for _, q in weighted), 2) if weighted and sum(q for _, q in weighted) else None})
    rows.sort(key=lambda r: (-r["shares"], r["symbol"]))
    return {"day": day, "rows": rows, "stocks": len(rows)}


def market_between(a: str, b: str) -> dict:
    """The whole segment over the days from `a` to `b` (Release 241), one row per stock that had lending trades in them: the shares lent and what
    they were worth at each day's close, the fee paid, the trades, the days with any, and the lowest, highest and share-weighted fee a year."""
    key = ("market", a, b, len(DESK.store.days()), DESK.store.days()[-1])
    hit = _cache.get(key)
    if hit is not None:
        return hit
    rows = []
    for sym, ser in DESK.store.all_series().items():
        days = [p for p in ser if a <= p[0] <= b and p[2]]
        s = summed(days)
        if not s["shares"]:
            continue
        lent = [(p[1], sum(ln[4] or 0 for ln in p[2])) for p in days]
        rows.append({"symbol": sym, "value": round(sum(x * q for x, q in lent), 2) if all(x for x, _ in lent) else None, "shares": s["shares"], "fee_paid": s["fee_paid"],
                     "trades": sum(ln[5] or 0 for p in days for ln in p[2]), "series": len({ln[0] for p in days for ln in p[2]}), "price": days[-1][1], "ann": s["ann_avg"],
                     "days": s["traded_days"], "ann_low": s["ann_low"], "ann_high": s["ann_high"]})
    rows.sort(key=lambda r: (-r["shares"], r["symbol"]))
    out = {"day": b, "from": a, "rows": rows, "stocks": len(rows), "trading_days": sum(1 for d in DESK.store.days() if a <= d <= b)}
    _cache.set(key, out, 600)
    return out


def table(symbols: list[str], own: tuple[str, str] | None = None) -> dict:
    return {"rows": [for_symbol(s, with_days=False, own=own) for s in symbols], "status": X.status(DESK), "note": NOTE, "market": market_between(*own) if own else market(),
            "source": SOURCE, "facts": [{"title": t, "text": x} for t, x in FACTS], "windows": list(WINDOWS),
            "coverage": {"days": len(DESK.store.days()), "first": (DESK.store.days() or [None])[0]}}


# ---------- the routes ----------
router = APIRouter(prefix="/invest/stock-lending", tags=["invest"])


@router.get("")
def stock_lending(start: str = "", end: str = "", profile=Depends(current_profile)):
    """Lending fees that traded across the market and for the stocks you hold and watch: the newest day's and the last 30 and 90 days', or
    those of any days kept (`start` and `end`)."""
    held, watch = X.mine(profile["id"])
    syms = list(dict.fromkeys(held + watch))[:MAX_SYMBOLS]
    out = table(syms, span(start, end))
    qty = X.quantities(profile["id"])
    for r in out["rows"]:
        r["qty"] = qty.get(r["symbol"])
        r["held"], r["watched"] = r["symbol"] in held, r["symbol"] in watch
    return ok(out)


@router.get("/{symbol}")
def stock_lending_one(symbol: str, start: str = "", end: str = "", profile=Depends(current_profile)):
    """One stock's traded lending fees, day by day for 90 days, or back to the first of two days typed."""
    sym = str(symbol or "").upper()
    if not SYMBOL.match(sym):
        err(400, "bad_symbol", "That doesn't look like a stock symbol.")
    return ok({**for_symbol(sym, own=span(start, end)), "status": X.status(DESK), "note": NOTE})
