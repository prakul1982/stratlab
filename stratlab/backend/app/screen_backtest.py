"""Backtest a screen (feat118): the past results of a formula screen's rule, run as a rebalanced equal-weight basket, after costs.
Facts only: it says what a rule would have done, never what to buy. Nothing here is a recommendation.

What the run does
- The screen is a formula (formula_screen.py: a saved one, a typed one or a ready-made scan). At each rebalance (the first trading day of
  every week, month, quarter, half-year or year, or every so many days, and a typed number of trading days later) the screen is read again over the universe as it stood on the day BEFORE, from what was known then:
  the price indicators from prices up to that close, the annual-statement fields from the annual reports already filed.
  The basket is the matches, equal weight, at most `cap` of them (the top `cap` by a chosen field; by default the most traded). Orders are
  filled at that day's open, with slippage, and every order pays the Indian cost model (engine/costs.py: brokerage, STT, stamp duty,
  exchange and SEBI fees, GST, the depository charge on a sale). The bt114 tax estimate (costs.tax_estimate) is worked on the sales.
- Benchmark: NIFTY 50 (India) and the S&P 500 (US) as price indexes. No total-return series is stored, and the basket's dividends are
  not added either, so both are price returns and the page says so.
- The checks are the "skill or luck?" checks of engine/verdict.py: unseen data (the last 30% of the test, against the benchmark on the same
  days), nearby settings (the number of holdings and the rebalance day moved a little), and the excess over the benchmark.

What it cannot do, said on the page (CAVEATS)
- Past values of ROCE, ROE, P/E, P/B, yield, market value, debt to equity, the quarter's growth, red-flag filings and Stage are not kept, so a
  screen using one is refused rather than tested on today's value (that would look ahead). The annual-statement fields kept for five years
  (sales growth 3Y, net margin, EBITDA margin) are used on the day each report counts as filed: its real filing date when stored (the newest
  report), else the year's end plus LAG_DAYS.
- The universe is the largest companies today (MAX_UNIVERSE of them): a company that was large then and is small now is missing, and
  companies delisted since are not in the list at all, which flatters the result.

Bounded: nothing is kept always on. A request starts a job in a thread (at most JOBS_RUNNING at once, one a person); prices are read one
company at a time into small arrays (a cache of PRICE_KEEP companies, PRICE_FOR seconds), answers are kept RESULT_KEEP at a time for
RESULT_FOR seconds. A job gives up reading prices after FETCH_BUDGET seconds and says how many companies it read."""
import json
import math
import re
import secrets
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import numpy as np
import pandas as pd

from . import demergers, formula_screen as FS
from .engine import costs as C, verdict as V
from .engine.indicators import rsi as _rsi, supertrend as _supertrend

MAX_UNIVERSE = 150          # companies read: the largest by market value today
DEFAULT_CAP, MAX_CAP = 30, MAX_UNIVERSE   # Release 241: any number held, up to every company read
LAG_DAYS = 120              # an annual report with no stored filing date counts as filed this long after its year ended (the legal limits are 60-90)
STALE_DAYS = 460            # an annual report older than this on the day isn't used (the company pages' own 15-month rule)
FRESH_DAYS = 7              # a price older than this on a day means the company wasn't trading then
MIN_BARS = FS.MIN_BARS
PRICE_KEEP, PRICE_FOR = 200, 3600
RESULT_KEEP, RESULT_FOR = 12, 3600
JOBS_KEEP, JOBS_RUNNING, JOB_FOR = 40, 2, 1800
FETCH_BUDGET = 150.0        # seconds a job spends reading prices
FETCH_WORKERS = 3
SERIES_POINTS = 700
SPLIT = 0.7                 # the unseen part is the last 30% of the test (engine/core.py SPLIT)
EVERY = {"month": (1,) * 12, "quarter": (1, 0, 0) * 4, "half": (1, 0, 0, 0, 0, 0) * 2, "year": (1,) + (0,) * 11}
GAPS = ("week", "days")       # Release 241 (the owner: "there should be a custom option everywhere"): every week, or any number of days
MAX_GAP, MAX_SHIFT = 3650, 15  # days between two rebalances; trading days after the period's first one
MIN_DAYS = 30                 # the shortest typed period
MAX_ROWS = 36_000             # rebalances times companies held that one answer lists (ten years of weekly changes of 50 and more)
MAX_YEARS = 20
MAX_DAYS = {"IN": 3650, "US": 7300}      # how far back the daily prices go
BENCH = {"IN": ("^NSEI", "NIFTY 50", "price index"), "US": ("^GSPC", "S&P 500", "price index")}
KIND = {"IN": "in_eq", "US": "us"}

# the fields whose value at a past day is known: every price indicator, and these from the annual statements kept
# val154 (LIVE25 A: 32 of 54 ready-made scans "not backtestable yet: needs past ROCE / P/E"): ROE, ROCE and debt to equity from the report
# filed by the day; P/E, P/B and market value from the day's close times today's share count over that report's profit and equity
FUND_PIT = ("sales_cagr_3y", "net_margin", "opm", "roe", "roce", "debt_equity", "pe", "pb", "market_cap")
PRICE_FIELDS = tuple(FS.INDICATORS)
RANK_EXTRA = {"traded_value": "Traded value (20-day average)"}

CAVEATS = [
    "Past results of a rule, after costs; not a recommendation. Nothing here is advice to trade.",
    f"Prices only: the basket and the benchmark are price returns. No total-return series is stored, so dividends are added to neither (an index's dividends are about 1% to 1.5% a year).",
    f"The universe is the {MAX_UNIVERSE} largest companies today. A company that was large then and is small now is missing, and companies delisted since are not in the list at all, so the result is flattered by survivors.",
    f"Annual-statement fields (sales growth 3Y, net margin, EBITDA margin, ROE, ROCE, debt to equity) are used on the day each report counts as filed: its stored filing date for the newest report, otherwise {LAG_DAYS} days after its year ended (later than the legal limit). Only the last five annual reports are kept, so a screen using them is tested on the years they cover.",
    "P/E, P/B and market value on a past day are that day's close times today's share count, over the profit and equity of the report filed by then: a company that bought back or issued shares since is measured on today's count. P/E uses the latest full year's profit, not the last four quarters.",
    "Each rebalance reads the screen on the day before, from prices up to that close, and trades at the open of the rebalance day with slippage. Fractions of a share are allowed.",
    "Tax is the rough estimate of a test's page (India shares, a financial year at a time); the shares still held at the end are not taxed.",
]


class BacktestError(ValueError):
    """A request that can't be run; the message says why in plain words."""


class PlanError(BacktestError):
    """A request the person's plan doesn't include (the page says which plan does)."""


# ---------- which fields can be tested ----------
def testable_ids() -> list[str]:
    """The field ids a screen may use and still be tested (the function fields are SMA, EMA and RSI of any length the formulas allow)."""
    return [*FUND_PIT, *PRICE_FIELDS, *(f"{k}{p}" for k, (_n, ps, _h) in FS.FUNCS.items() for p in ps)]


def unsupported(fields: list[str]) -> list[str]:
    """The formula's fields whose value on a past day isn't kept."""
    return [f for f in fields if f not in FUND_PIT and f not in PRICE_FIELDS and f[:3] not in FS.FUNCS]


def with_testable(scans: list[dict]) -> list[dict]:
    """deck143 (LIVE24 A: a value screen could be picked and then refused): each ready-made scan with "untested", the names of its fields
    whose past values aren't kept ([] when it can be backtested), so the list says it before anyone tries."""
    out = []
    for s in scans:
        try:
            bad = unsupported(FS.fields_of(FS.parse(s["formula"])))
        except Exception:
            bad = []
        out.append({**s, "untested": [FS.label_of(f) for f in bad]})
    return out


def rank_fields(fields: list[str]) -> list[dict]:
    """The fields the basket can be cut to its top N by: the formula's own testable fields, and the 20-day traded value."""
    out = [{"id": "traded_value", "label": RANK_EXTRA["traded_value"]}]
    for f in fields:
        if f not in unsupported([f]) and f != "traded_value":
            out.append({"id": f, "label": FS.label_of(f)})
    return out


def need_keys(fields: list[str], rank_by: str | None) -> set[str]:
    """The stored indicator keys (FS.IND_KEYS) a formula and a rank field read."""
    need = {"c", "va20"}
    for f in [*fields, rank_by or ""]:
        if f in ("supertrend",):
            need.add("st")
        elif f in ("high52", "from_high"):
            need |= {"h52"}
        elif f in ("low52", "from_low"):
            need |= {"l52"}
        elif f == "volume":
            need.add("v")
        elif f == "vol_avg":
            need.add("va20")
        elif f == "vol_ratio":
            need |= {"v", "va20"}
        elif f == "chg_1d":
            need.add("chg1")
        elif f.startswith("chg_"):
            need.add("r" + f[4:].upper())
        elif f[:3] in FS.FUNCS and f[3:].isdigit():
            need.add(f)
        elif f == "traded_value":
            need |= {"c", "va20"}
    return {k for k in need if k in FS.IND_KEYS}


# ---------- prices: small arrays, one company at a time ----------
_lock = threading.Lock()
_prices: "OrderedDict[tuple, tuple[float, int, dict]]" = OrderedDict()
_results: "OrderedDict[str, tuple[float, dict]]" = OrderedDict()
_jobs: "OrderedDict[str, dict]" = OrderedDict()


def forget() -> None:
    with _lock:
        _prices.clear()
        _results.clear()
        _jobs.clear()


def compact(bars: list[dict]) -> dict | None:
    """A company's daily candles as small arrays (day numbers and float32 columns); None with too few."""
    rows = [b for b in bars or [] if isinstance(b, dict) and b.get("t") and b.get("c") is not None]
    if len(rows) < MIN_BARS:
        return None
    try:
        t = np.array([str(b["t"])[:10] for b in rows], dtype="datetime64[D]")
        cols = {k: np.array([float(b.get(k, b["c"]) or 0.0) for b in rows], dtype=np.float32) for k in "ohlcv"}
    except (ValueError, TypeError):
        return None
    keep = np.concatenate(([True], t[1:] > t[:-1]))          # one candle a day, oldest first
    return {"t": t[keep], **{k: v[keep] for k, v in cols.items()}}


def kept_prices(region: str, symbol: str, days: int, load) -> dict | None:
    """The company's compact prices: from the bounded cache, else read once with `load(region, symbol, days)`."""
    key = (region, symbol)
    now = time.time()
    with _lock:
        hit = _prices.get(key)
        if hit and now - hit[0] < PRICE_FOR and hit[1] >= days:
            _prices.move_to_end(key)
            return hit[2]
    # a demerger inside them, by the rule every test uses (demergers.py): a holding kept over it isn't a false loss
    bars, parted = demergers.apply({"market": region, "type": "EQ", "symbol": symbol}, demergers.traded(load, region, symbol, days) or [])
    arr = compact(bars)
    if arr is not None:
        arr["demergers"] = parted
    with _lock:
        _prices[key] = (time.time(), days, arr)
        _prices.move_to_end(key)
        while len(_prices) > PRICE_KEEP:
            _prices.popitem(last=False)
    return arr


def columns(px: dict, keys: set[str]) -> dict[str, np.ndarray]:
    """The formula screens' indicator values (FS.indicator_row's, key by key) as whole series, each value from prices up to its own day
    only. Moving averages, RSI and Supertrend run from the first candle, not from the last 330 as the daily row does."""
    c = pd.Series(px["c"], dtype="float64")
    h = pd.Series(px["h"], dtype="float64")
    lo = pd.Series(px["l"], dtype="float64")
    v = pd.Series(px["v"], dtype="float64")
    out: dict[str, pd.Series] = {}
    for k in keys:
        if k == "c":
            out[k] = c
        elif k == "st":
            out[k] = _supertrend(pd.DataFrame({"o": px["o"], "h": h, "l": lo, "c": c}), 10, 3.0)
        elif k == "h52":
            out[k] = h.rolling(252, min_periods=1).max()
        elif k == "l52":
            out[k] = lo.rolling(252, min_periods=1).min()
        elif k == "v":
            out[k] = v
        elif k == "va20":
            out[k] = v.shift(1).rolling(20, min_periods=20).mean()
        elif k == "chg1":
            out[k] = (c / c.shift(1) - 1) * 100
        elif k.startswith("sma"):
            p = int(k[3:])
            out[k] = c.rolling(p, min_periods=p).mean()
        elif k.startswith("ema"):
            p = int(k[3:])
            out[k] = c.ewm(span=p, adjust=False, min_periods=p).mean()
        elif k.startswith("rsi"):
            out[k] = _rsi(c, int(k[3:]))
        elif k.startswith("r") and k[1:] in FS.RET_P:
            d = FS.RET_P[k[1:]]
            out[k] = (c / c.shift(d) - 1) * 100
    early = np.arange(len(c)) < MIN_BARS - 1                     # fewer than MIN_BARS candles up to a day: no indicators that day
    res = {}
    for k, s in out.items():
        a = s.to_numpy(dtype="float64", copy=True)
        a[early] = np.nan
        a[~np.isfinite(a)] = np.nan
        res[k] = a
    return res


def align(px: dict, cal: np.ndarray, cols: dict[str, np.ndarray] | None = None) -> dict:
    """A company's prices on the calendar's days: the last candle on or before each day (carried forward), a flag for days with a candle
    within FRESH_DAYS (the company was trading), the open of the day when it traded (else the carried close)."""
    idx = np.searchsorted(px["t"], cal, side="right") - 1
    ok = idx >= 0
    safe = np.where(ok, idx, 0)
    gap = (cal - px["t"][safe]).astype("timedelta64[D]").astype(int)
    fresh = ok & (gap <= FRESH_DAYS)
    nan = np.float32("nan")
    c = np.where(ok, px["c"][safe], nan).astype("float32")
    o = np.where(ok & (gap == 0), px["o"][safe], c).astype("float32")
    return {"c": c, "o": o, "fresh": fresh, "first": int(np.argmax(ok)) if ok.any() else len(cal),
            "cols": {k: np.where(ok, a[safe], np.nan).astype("float32") for k, a in (cols or {}).items()}}


# ---------- the statements known on a day ----------
def annual_rows(facts: dict | None) -> tuple[list[dict], bool]:
    """([{"end", "filed", "sales", "profit", "opm", "roe", "worth", "debt", "ebit", "shares"}] oldest first, bank) from a stored company page's
    annual table. The newest report's filing date is the stored one (annual_filed) when there is one; every other counts LAG_DAYS after its
    year ended. `shares` (val154): today's share count, the page's market value over its price, in the table's units (₹ crore, $ million)."""
    from . import stock_pages as SP
    f = facts or {}
    rows = []
    for y in f.get("years") or []:
        if not isinstance(y, dict) or str(y.get("year") or "").strip().upper() == "TTM":
            continue
        end = SP._month_end(re.sub(r"\s+\d+m$", "", str(y.get("year") or "")))
        if not end:
            continue
        pbt, interest = SP._num(y.get("pbt")), SP._num(y.get("interest"))
        rows.append({"end": end, "filed": (date.fromisoformat(end) + timedelta(days=LAG_DAYS)).isoformat(),
                     "sales": SP._num(y.get("sales")), "profit": SP._num(y.get("profit")), "opm": SP._num(y.get("opm")),
                     "roe": SP._num(y.get("roe")), "worth": SP._num(y.get("worth")), "debt": SP._num(y.get("debt")),
                     "ebit": pbt + (interest or 0.0) if pbt is not None else None})
    rows.sort(key=lambda r: r["end"])
    real = str(f.get("annual_filed") or "")[:10]
    if rows and re.fullmatch(r"\d{4}-\d{2}-\d{2}", real) and real >= rows[-1]["end"]:
        rows[-1]["filed"] = real
    cap, px = SP.shown_cap(f) if f else None, SP._num(f.get("price"))
    shares = cap / px if cap and px and cap > 0 and px > 0 else None
    for r in rows:
        r["shares"] = shares
    return rows, bool(f.get("bank"))


def fund_at(rows: list[dict], bank: bool, day: str, price: float | None = None) -> dict:
    """The annual-statement fields as known on `day`: from the newest report filed by then (none when it is older than STALE_DAYS). With the
    day's `price` (val154), P/E, P/B and market value on today's share count."""
    known = [r for r in rows if r["filed"] <= day]
    if not known:
        return {}
    last = known[-1]
    if (date.fromisoformat(day) - date.fromisoformat(last["end"])).days > STALE_DAYS:
        return {}
    out = {}
    s, p = last["sales"], last["profit"]
    if s and s > 0 and p is not None and abs(p / s * 100) <= 100:
        out["net_margin"] = round(p / s * 100, 2)
    if not bank and last["opm"] is not None and abs(last["opm"]) <= 100:
        out["opm"] = last["opm"]
    # val154: the ratios of the report itself, as the screens define them (banks report no debt to equity or ROCE)
    w, debt = last.get("worth"), last.get("debt")
    if last.get("roe") is not None and abs(last["roe"]) <= 200:
        out["roe"] = last["roe"]
    if not bank and w and w > 0:
        if debt is not None and debt >= 0:
            out["debt_equity"] = round(debt / w, 2)
        if last.get("ebit") is not None and (w + (debt or 0)) > 0:
            out["roce"] = round(last["ebit"] / (w + (debt or 0)) * 100, 2)
    sh = last.get("shares")
    if price and price > 0 and sh:
        cap = price * sh
        out["market_cap"] = round(cap, 2)
        if p is not None and p > 0:
            out["pe"] = round(cap / p, 2)
        if w and w > 0:
            out["pb"] = round(cap / w, 2)
    if len(known) >= 4 and s and s > 0:
        old = known[-4]
        gap = (date.fromisoformat(last["end"]) - date.fromisoformat(old["end"])).days
        if old["sales"] and old["sales"] > 0 and 1000 <= gap <= 1100:
            out["sales_cagr_3y"] = round(((s / old["sales"]) ** (1 / 3) - 1) * 100, 2)
    return out


# ---------- the plan of a run ----------
def month_starts(days: list[str], start: int, every: str, gap: int | None = None) -> list[int]:
    """The calendar index of each rebalance day from `start` on, the first day of the test always among them: the first trading day of each
    month (each quarter: January, April, July, October; each half-year; each year; each week), or with `days` the first trading day at
    least `gap` days after the one before."""
    if every in GAPS:
        dates = [date.fromisoformat(d) for d in days[start:]]
        out = []
        for i, d in enumerate(dates):
            if not out or (d.isocalendar()[:2] != dates[out[-1]].isocalendar()[:2] if every == "week" else (d - dates[out[-1]]).days >= gap):
                out.append(i)
        return [start + i for i in out]
    pattern = EVERY[every]
    out, seen = [], set()
    for i in range(start, len(days)):
        y, m = int(days[i][:4]), int(days[i][5:7])
        if (y, m) not in seen:
            seen.add((y, m))
            if pattern[m - 1] or not out:
                out.append(i)
    return out


def _num(x):
    return None if x is None or (isinstance(x, float) and not math.isfinite(x)) else float(x)


class World:
    """Everything a run reads: the calendar, each company's aligned prices and indicator values, its annual rows, the benchmark."""

    def __init__(self, days: list[str], bench: dict, names: dict[str, str]):
        self.days, self.bench, self.names = days, bench, names
        self.cal = np.array(days, dtype="datetime64[D]")
        self.syms: dict[str, dict] = {}
        self.demergers: dict[str, list] = {}         # the demergers each company's prices were adjusted for
        self.unread: list[str] = []                  # the companies whose prices could not be read this time
        self._match: dict[tuple, list] = {}

    def add(self, sym: str, aligned: dict, rows: list[dict], bank: bool) -> None:
        self.syms[sym] = {**aligned, "rows": rows, "bank": bank}

    def values(self, sym: str, i: int) -> dict:
        """Every field's value for a company on calendar day `i`, from what was known then (formula_screen._values' own mapping)."""
        s = self.syms[sym]
        ind = {k: _num(a[i]) for k, a in s["cols"].items()}
        px = _num(s["c"][i])
        fund = dict(fund_at(s["rows"], s["bank"], self.days[i], px), price=px)
        return FS._values(fund, ind)

    def matches(self, tree: dict, i: int, rank_by: str | None) -> list[tuple[str, float | None]]:
        """[(symbol, rank value)] of the companies trading on day `i` that meet the formula that day."""
        key = (json.dumps(tree, sort_keys=True), i, rank_by)
        got = self._match.get(key)
        if got is not None:
            return got
        out = []
        for sym, s in self.syms.items():
            if not s["fresh"][i] or i < s["first"]:
                continue
            vals = self.values(sym, i)
            if FS.evaluate(tree, vals):
                if rank_by == "traded_value":
                    r = vals["close"] * s["cols"]["va20"][i] if vals.get("close") and np.isfinite(s["cols"]["va20"][i]) else None
                else:
                    r = vals.get(rank_by) if rank_by else None
                out.append((sym, _num(r)))
        self._match[key] = out
        return out


def picks_of(matched: list[tuple[str, float | None]], cap: int, desc: bool) -> list[str]:
    """The basket: the top `cap` of the matches by the rank value (a company with none ranks last; ties by symbol)."""
    have = sorted((m for m in matched if m[1] is not None), key=lambda m: (-m[1] if desc else m[1], m[0]))
    rest = sorted((m for m in matched if m[1] is None), key=lambda m: m[0])
    return [s for s, _ in (have + rest)[:cap]]


def simulate(world: World, spec: dict, fills: list[int], cap: int) -> dict:
    """The basket through time: equal weight at every rebalance in `fills` (calendar indexes), the screen read on the day before.
    Returns the daily equity (from the first fill), the trades (a lot at a time, first in first out), the open lots, costs, turnover."""
    tree, rank_by, desc = spec["tree"], spec["rank_by"], spec["rank_desc"]
    kind, brokerage, slip = spec["kind"], spec["brokerage"], spec["slip"] / 100
    n_days = len(world.days)
    cash, pos, lots = float(spec["capital"]), {}, {}
    trades, items, history = [], {}, []
    bought = sold = 0.0
    eq = np.full(n_days, np.nan)
    first = fills[0] if fills else n_days
    free = bool(spec.get("free"))                 # the same trades with nothing taken out: the chart's "before costs" line
    est = 0.0 if free else slip + (0.0045 if kind == "in_eq" else 0.001)

    def mark(a: int, b: int) -> None:
        if a >= b:
            return
        v = np.full(b - a, cash, dtype="float64")
        for sym, q in pos.items():
            v += q * world.syms[sym]["c"][a:b].astype("float64")
        eq[a:b] = v

    def charge(side: str, q: float, fp: float) -> float:
        if free:
            return 0.0
        parts = C.order_costs(kind, side, q, fp, brokerage)
        if side == "sell" and kind in C.DP_KINDS:
            parts["dp"] = C.dp_charge()
        for k, x in parts.items():
            items[k] = items.get(k, 0.0) + x
        return C.total(parts)

    prev = first
    for fill in fills:
        mark(prev, fill)
        prev = fill
        matched = world.matches(tree, fill - 1, rank_by)
        picks = picks_of(matched, cap, desc)
        opens = {s: float(world.syms[s]["o"][fill]) for s in {*pos, *picks}}
        total = cash + sum(q * opens[s] for s, q in pos.items())
        target = total / len(picks) if picks else 0.0
        day = world.days[fill]
        before, paid = set(pos), sum(items.values())
        sells = []
        for sym in list(pos):
            cur = pos[sym] * opens[sym]
            want = target if sym in picks else 0.0
            if cur > want * 1.0000001:
                sells.append((sym, (cur - want) / opens[sym] if want else pos[sym]))
        for sym, q in sells:
            q = min(q, pos[sym])
            fp = opens[sym] * (1 - slip)
            cost = charge("sell", q, fp)
            cash += q * fp - cost
            sold += q * fp
            left, take = q, []
            while left > 1e-9 and lots.get(sym):
                lot = lots[sym][0]
                k = min(left, lot["qty"])
                part = k / lot["qty"]
                lot_cost = lot["cost"] * part
                take.append({"symbol": sym, "entry_t": lot["t"], "exit_t": day, "qty": k, "entry": lot["price"], "exit": fp,
                             "pnl": k * (fp - lot["price"]) - lot_cost - cost * k / q, "costs": lot_cost + cost * k / q})
                lot["qty"] -= k
                lot["cost"] -= lot_cost
                left -= k
                if lot["qty"] <= 1e-9:
                    lots[sym].pop(0)
            trades += take
            pos[sym] -= q
            if pos[sym] <= 1e-9:
                del pos[sym]
                lots.pop(sym, None)
        wants = [(s, target - pos.get(s, 0.0) * opens[s]) for s in picks if target - pos.get(s, 0.0) * opens[s] > 1e-6]
        if wants:
            need = sum(w for _, w in wants)
            scale = min(1.0, max(0.0, cash - brokerage * len(wants)) / (need * (1 + est))) if need else 0.0
            for sym, w in wants:
                fp = opens[sym] * (1 + slip)
                q = w * scale / fp
                if q * fp < 1e-6:
                    continue
                cost = charge("buy", q, fp)
                cash -= q * fp + cost
                bought += q * fp
                pos[sym] = pos.get(sym, 0.0) + q
                lots.setdefault(sym, []).append({"t": day, "qty": q, "price": fp, "cost": cost})
        history.append({"date": day, "signal": world.days[fill - 1], "matches": len(matched), "cash": round(cash, 2),
                        "value": round(total, 2), "cost": round(sum(items.values()) - paid, 2),
                        "holdings": [[s, round(pos[s] * float(world.syms[s]["c"][fill]) / max(total, 1e-9) * 100, 2)] for s in sorted(pos)],
                        "entered": sorted(set(pos) - before), "exited": sorted(before - set(pos))})
    mark(prev, n_days)
    last = n_days - 1
    open_lots = []
    for sym, ls in lots.items():
        px = float(world.syms[sym]["c"][last])
        for lot in ls:
            open_lots.append({"symbol": sym, "entry_t": lot["t"], "exit_t": None, "qty": lot["qty"], "entry": lot["price"], "exit": None,
                              "pnl": lot["qty"] * (px - lot["price"]) - lot["cost"], "costs": lot["cost"]})
    return {"equity": eq, "trades": trades, "open": open_lots, "items": items, "history": history, "bought": bought, "sold": sold, "first": first}


# ---------- numbers ----------
def drawdown(v: np.ndarray) -> float:
    peak = np.maximum.accumulate(v)
    return float(((peak - v) / peak).max() * 100) if len(v) else 0.0


def vol(v: np.ndarray) -> float | None:
    r = v[1:] / v[:-1] - 1
    return float(np.std(r, ddof=1) * math.sqrt(252) * 100) if len(r) > 2 else None


def cagr(a: float, b: float, years: float) -> float | None:
    return ((b / a) ** (1 / years) - 1) * 100 if a > 0 and b > 0 and years >= 0.25 else None


def year_returns(days: list[str], v: np.ndarray, first: int) -> dict[str, float]:
    """Each calendar year's change of the series from its previous year-end (the first year from the first day)."""
    out, base = {}, v[first]
    for i in range(first, len(days)):
        end = i == len(days) - 1 or days[i + 1][:4] != days[i][:4]
        if end:
            out[days[i][:4]] = float(v[i] / base - 1) * 100
            base = v[i]
    return out


def falls(v: np.ndarray) -> np.ndarray:
    """How far below its highest value so far each day is, in % (0 or less)."""
    peak = np.maximum.accumulate(v)
    return (v / peak - 1) * 100


def thin(days: list[str], *series: np.ndarray, points: int = SERIES_POINTS, also: tuple = ()):
    """At most `points` of the days, evenly, with the last one and the days in `also` (a line's lowest day is never left out)."""
    step = max(1, math.ceil(len(days) / points))
    keep = sorted({*range(0, len(days), step), len(days) - 1, *(int(i) for i in also)})
    return [days[i] for i in keep], [[round(float(s[i]), 2) for i in keep] for s in series]


def bench_series(world: World, first: int, capital: float) -> np.ndarray:
    b = world.bench
    base = float(b["o"][first])
    return b["c"].astype("float64") / base * capital


def run_once(world: World, spec: dict, every: str, cap: int, start: int, shift: int = 0) -> tuple[dict, list[int]]:
    shift += spec.get("shift") or 0
    fills = [min(i + shift, len(world.days) - 2) for i in month_starts(world.days, start, every, spec.get("gap"))]
    fills = sorted({f for f in fills if f >= 1 and f < len(world.days) - 1})
    return simulate(world, spec, fills, cap), fills


def excess_of(world: World, spec: dict, run: dict) -> float | None:
    """Basket CAGR less the benchmark's, in points, from the run's first fill to the last day."""
    f = run["first"]
    eq = run["equity"]
    if f >= len(eq) - 1 or not np.isfinite(eq[f:]).all():
        return None
    years = (date.fromisoformat(world.days[-1]) - date.fromisoformat(world.days[f])).days / 365.25
    a, b = cagr(spec["capital"], float(eq[-1]), years), cagr(spec["capital"], float(bench_series(world, f, spec["capital"])[-1]), years)
    return None if a is None or b is None else a - b


# ---------- the checks ----------
def checks_of(world: World, spec: dict, run: dict, every: str, cap: int, start: int) -> list[dict]:
    days, f, eq, capital = world.days, run["first"], run["equity"], spec["capital"]
    bench = bench_series(world, f, capital)
    split = f + int((len(days) - f) * SPLIT)
    split_day = days[split]
    every_t = [*run["trades"], *run["open"]]
    built = [t["entry_t"] < split_day for t in every_t]
    spans = [b and (t["exit_t"] or days[-1]) >= split_day for b, t in zip(built, every_t)]
    hold = float(bench[-1] / bench[split] - 1) * 100
    yr = lambda i: days[i][:4]                                                                  # noqa: E731
    who = "The basket"
    unseen = V.unseen_check(run["trades"], run["open"], capital, built, spans, (yr(f), yr(split), yr(split), yr(len(days) - 1)),
                            split - f, who, hold=hold)
    unseen["detail"] = unseen["detail"].replace("buying and holding", "the benchmark")
    # nearby settings: the number of holdings (0.8x, 1x, 1.2x) by the rebalance day (the day, one later, two later)
    caps = sorted({max(1, round(cap * m)) for m in (0.8, 1.0, 1.2)})
    caps = [c for c in caps if c <= MAX_CAP] or [cap]
    shifts = (0, 1, 2)
    grid, beat, total = [], 0, 0
    yours = [0, caps.index(cap) if cap in caps else 0]
    for si, sh in enumerate(shifts):
        row = []
        for ci, c in enumerate(caps):
            if sh == 0 and c == cap:
                ex = excess_of(world, spec, run)
            else:
                other, _ = run_once(world, spec, every, c, start, sh)
                ex = excess_of(world, spec, other)
            row.append(None if ex is None else round(ex, 2))
            if ex is not None:
                total += 1
                beat += ex > 0
        grid.append(row)
    share = beat / total if total else 0
    status = "pass" if share >= 0.6 else "warn" if share >= 0.4 else "fail"
    if not total:
        status = "skip"
    detail = {"pass": f"{beat} of {total} settings near yours beat the benchmark too.",
              "warn": f"{beat} of {total} settings near yours beat the benchmark: the result changes a lot with the exact settings.",
              "fail": f"{beat} of {total} settings near yours beat the benchmark; most trailed it.",
              "skip": "The nearby settings could not be run on this data."}[status]
    nearby = {"id": "nearby", "title": "Nearby settings", "status": status, "detail": detail,
              "data": {"grid": grid, "cols": caps, "rows": list(shifts), "col_label": "Holdings (at most)", "row_label": "Rebalance days later",
                       "yours": yours, "beat": beat, "total": total, "hold": hold, "cell": "Basket's CAGR less the benchmark's, points"}}
    # the excess over the benchmark: the whole test, and calendar year by calendar year
    years = (date.fromisoformat(days[-1]) - date.fromisoformat(days[f])).days / 365.25
    a, b = cagr(capital, float(eq[-1]), years), cagr(capital, float(bench[-1]), years)
    mine, theirs = year_returns(days, eq, f), year_returns(days, bench, f)
    ahead = sum(1 for k in mine if mine[k] > theirs.get(k, math.inf))
    if a is None or b is None:
        ex = {"id": "excess", "title": "Excess over the benchmark", "status": "skip",
              "detail": "The test is too short for a yearly rate.", "data": {"years": {}}}
    else:
        st = "fail" if a <= b else "pass" if ahead * 2 >= len(mine) else "warn"
        sign = lambda x: f"{'+' if x >= 0 else '−'}{abs(x):.1f}%"            # noqa: E731
        ex = {"id": "excess", "title": "Excess over the benchmark", "status": st,
              "detail": (f"The basket's {sign(a)} a year after costs against {sign(b)} for {spec['bench'][1]}; ahead of it in {ahead} of "
                         f"{len(mine)} calendar years." + (" Most of the lead came from a few years." if st == "warn" else "")),
              "data": {"cagr": a, "bench_cagr": b, "ahead": ahead, "of": len(mine),
                       "years": {k: [round(mine[k], 2), round(theirs.get(k, 0.0), 2)] for k in mine}}}
    return [unseen, nearby, ex]


def verdict_of(checks: list[dict], n_trades: int, ret: float, years: float) -> dict:
    """The same verdict words as the backtest page (engine/verdict.HEADLINES), from the checks of a basket."""
    by = {c["id"]: c["status"] for c in checks}
    if n_trades < 15 or years < 2:
        v, s = "not_enough", f"Only {n_trades} closed trades over {years:.1f} years: too few to tell a rule's result from luck."
    elif ret <= 0:
        v, s = "no_edge", "After costs, the basket lost money over the period."
    elif by.get("unseen") == "fail" or by.get("nearby") == "fail" or by.get("excess") == "fail":
        bits = [t for k, t in (("unseen", "it trailed the benchmark on the unseen part of the period"),
                               ("nearby", "most settings near yours trailed the benchmark"),
                               ("excess", "it trailed the benchmark over the whole period")) if by.get(k) == "fail"]
        v, s = "luck", "It made money overall, but " + " and ".join(bits) + "."
    elif by.get("unseen") == "pass" and by.get("nearby") in ("pass", "skip") and by.get("excess") == "pass":
        v, s = "edge", "It beat the benchmark after costs, including on the unseen part, and settings near yours did too."
    else:
        v, s = "mixed", f"It made money after costs, but {V.mixed_words(checks)}."
    return {"verdict": v, "headline": V.HEADLINES[v], "summary": s + " Past results of a rule; not a recommendation.",
            "checks": checks, "passed": sum(1 for c in checks if c["status"] == "pass"), "total": sum(1 for c in checks if c["status"] != "skip")}


# ---------- one whole run ----------
def first_day(region: str, today: date) -> date:
    """The oldest day a test can start on: as far back as the daily prices go."""
    return today - timedelta(days=MAX_DAYS[region])


def _day(x) -> str:
    return f"{x.day} {x:%b %Y}"


def period(req: dict, limits: dict, region: str, today: date) -> tuple[str | None, str | None]:
    """The two typed days of a test, or (None, None) when it asks for a number of years back. Nothing typed is changed: a day that isn't held,
    or that the plan doesn't reach, is refused in plain words."""
    a, b = req.get("from_day"), req.get("to_day")
    if not a and not b:
        return None, None
    try:
        a, b = date.fromisoformat(str(a or "")), date.fromisoformat(str(b or today))
    except ValueError:
        raise BacktestError("Give the period's first and last day.") from None
    if a >= b:
        raise BacktestError("The first day is after the last one: put the earlier day first.")
    if b > today:
        raise BacktestError(f"The newest day held is {_day(today)}: give that day or an earlier one.")
    if (b - a).days < MIN_DAYS:
        raise BacktestError(f"A test needs at least {MIN_DAYS} days between its first and last day.")
    top = limits.get("years")
    if top and a < today - timedelta(days=int(top * 365.25) + 1):
        raise PlanError(years_said(top, (today - a).days / 365.25))
    if a < first_day(region, today):
        raise BacktestError(f"The days held start on {_day(first_day(region, today))}: give that day or a later one.")
    return a.isoformat(), b.isoformat()


def years_said(top: int, asked: float) -> str:
    """How far back the reader's plan tests, and the plan that tests as far back as they asked: a Basic reader was told "Basic goes to 10"."""
    from .plans import PLANS
    basic = PLANS["basic"]["screen_backtest_years"]
    more = f"Basic goes to {basic} and Pro to the full history." if top < basic and asked <= basic else "Pro goes to the full history."
    return f"Your plan tests the last {top} years. {more}"


def clean(req: dict, limits: dict, today: date | None = None) -> dict:
    """The request as a spec, refusing what can't be tested or what the plan doesn't include."""
    region = str(req.get("region") or "IN").upper()
    if region not in FS.REGIONS:
        raise BacktestError("Pick India or the US.")
    try:
        got = FS.check(req.get("formula") or "")
    except FS.FormulaError as e:
        raise BacktestError(str(e)) from None
    bad = unsupported(got["fields"])
    if bad:
        names = ", ".join(FS.label_of(f) for f in bad)
        raise BacktestError(f"Past values of {names} aren't kept, so this screen can't be tested without looking ahead (using today's value on a past day). "
                            "A screen of price indicators, sales growth 3Y, net margin and EBITDA margin can be tested.")
    every = req.get("every") or "month"
    if every not in EVERY and every not in GAPS:
        raise BacktestError("Rebalance every week, month, quarter, half-year or year, or every so many days.")
    if every != "month" and not limits.get("quarterly"):
        raise PlanError(("Quarterly rebalancing is" if every == "quarter" else "Rebalancing at another gap is") + " on Basic and Pro. Free rebalances monthly.")
    gap = req.get("gap") if every == "days" else None
    if every == "days" and (not isinstance(gap, int) or not 1 <= gap <= MAX_GAP):
        raise BacktestError(f"Give the days between two rebalances: 1 to {MAX_GAP:,}.")
    shift = req.get("shift") or 0
    if not isinstance(shift, int) or not 0 <= shift <= MAX_SHIFT:
        raise BacktestError(f"The rebalance can be up to {MAX_SHIFT} trading days after the period's first one.")
    try:
        cap = int(req.get("cap") or DEFAULT_CAP)
        years = int(req.get("years") or (limits.get("years") or 10))
    except (TypeError, ValueError):
        raise BacktestError("Holdings and years are whole numbers.") from None
    cap = max(1, min(MAX_CAP, cap))
    top = limits.get("years")
    if years < 1 or years > MAX_YEARS:
        raise BacktestError(f"Test between 1 and {MAX_YEARS} years.")
    if top and years > top:
        raise PlanError(years_said(top, years))
    start, end = period(req, limits, region, today or date.today())
    rank_by = req.get("rank_by") or "traded_value"
    if rank_by not in RANK_EXTRA and rank_by not in [r["id"] for r in rank_fields(got["fields"])]:
        raise BacktestError("Rank by one of the screen's own fields, or traded value.")
    try:
        capital = float(req.get("capital") or (1_000_000 if region == "IN" else 10_000))
        brokerage = float(req.get("brokerage") if req.get("brokerage") is not None else (20 if region == "IN" else 0))
        slip = float(req.get("slip") if req.get("slip") is not None else 0.05)
    except (TypeError, ValueError):
        raise BacktestError("Capital, brokerage and slippage are numbers.") from None
    if not 10_000 <= capital <= 1e9 or not 0 <= brokerage <= 1000 or not 0 <= slip <= 5:
        raise BacktestError("Capital 10,000 to 1,000,000,000, brokerage 0 to 1,000 an order and slippage 0 to 5%.")
    return {"region": region, "formula": got["formula"], "fields": got["fields"], "tree": got["tree"], "every": every, "gap": gap, "shift": shift, "from": start, "to": end, "cap": cap, "years": years,
            "rank_by": rank_by, "rank_desc": req.get("rank_desc", True) is not False, "capital": capital, "brokerage": brokerage, "slip": slip,
            "kind": KIND[region], "bench": BENCH[region], "name": str(req.get("name") or "")[:60]}


def universe(region: str, index_rows: list[dict]) -> list[tuple[str, str]]:
    """The largest companies today: [(symbol, name)], MAX_UNIVERSE of them, by the index's market value."""
    rows = sorted((r for r in index_rows if r.get("symbol") and FS._r(r.get("market_cap"))), key=lambda r: (-float(r["market_cap"]), r["symbol"]))
    return [(r["symbol"], str(r.get("name") or r["symbol"])) for r in rows[:MAX_UNIVERSE]]


def run(spec: dict, deps, progress=None) -> dict:
    """The whole backtest of a spec. `deps`: load(region, symbol, days) -> candles, bench(region, days) -> candles, facts(region, symbol) ->
    stored page facts, rows(region) -> the screens' index rows, today() -> the day's date."""
    t0 = time.time()
    say = progress or (lambda *_: None)
    region, years = spec["region"], spec["years"]
    today = deps.today()
    asked_from, to = spec.get("from"), spec.get("to")
    start_day = asked_from or (today - timedelta(days=int(years * 365.25))).isoformat()
    # (the prices are read a year and more before the first day, for the averages of its first screen)
    days_needed = min((today - date.fromisoformat(asked_from)).days + 480 if asked_from else int(years * 366) + 480, MAX_DAYS[region])
    b = compact(deps.bench(region, days_needed))
    if b is None:
        raise BacktestError(f"The {spec['bench'][1]} prices could not be read just now. Try again in a minute.")
    cut = (date.fromisoformat(start_day) - timedelta(days=10)).isoformat()
    cal_all = b["t"].astype("datetime64[D]")
    if asked_from and str(cal_all[0]) > (date.fromisoformat(asked_from) + timedelta(days=10)).isoformat():
        raise BacktestError(f"The days held start on {_day(date.fromisoformat(str(cal_all[0])))}: give that day or a later one.")
    sel = cal_all >= np.datetime64(cut)
    if to:
        sel &= cal_all <= np.datetime64(to)
    cal = cal_all[sel]
    days = [str(d) for d in cal]
    start = next((i for i, d in enumerate(days) if d >= start_day), len(days))
    if len(days) < 260 if not asked_from else len(days) - start < 10:
        raise BacktestError("Not enough index history to test over.")
    changes = len(month_starts(days, start, spec["every"], spec.get("gap")))
    if changes * spec["cap"] > MAX_ROWS:
        raise BacktestError(f"That is {changes:,} rebalances of up to {spec['cap']} companies, more than one test lists. Take a longer gap, fewer companies or a shorter period.")
    bench = align(b, cal)
    uni = universe(region, deps.rows(region))
    if not uni:
        raise BacktestError("The company list isn't ready yet. Try again later.")
    need = need_keys(spec["fields"], spec["rank_by"])
    names = dict(uni)
    world = World(days, bench, names)
    parted = world.demergers
    say("prices", 0, len(uni))
    demergers.hold(region, [s for s, _ in uni])
    done = missed = 0
    deadline = t0 + FETCH_BUDGET

    def one(item):
        sym = item[0]
        px = kept_prices(region, sym, days_needed, deps.load)
        if px is None:
            return sym, None
        parted[sym] = px["demergers"]
        return sym, (align(px, cal, columns(px, need)), annual_rows(deps.facts(region, sym)))

    with ThreadPoolExecutor(FETCH_WORKERS) as pool:
        for k in range(0, len(uni), FETCH_WORKERS * 2):
            if time.time() > deadline:
                break
            for sym, got in pool.map(lambda it: _safe(one, it), uni[k:k + FETCH_WORKERS * 2]):
                done += 1
                if got is None:
                    missed += 1
                    world.unread.append(sym)
                    continue
                world.add(sym, got[0], *got[1])
            say("prices", done, len(uni))
    read = len(world.syms)
    if read < 10:
        raise BacktestError("Too few companies' prices could be read just now to test a screen. Try again in a few minutes.")
    say("running", read, len(uni))
    return finish(world, spec, start, read, len(uni), t0)


def _safe(fn, item):
    try:
        return fn(item)
    except Exception as e:                      # one company's read never stops the run
        print("screen backtest:", item[0], str(e)[:120])
        return item[0], None


def months_of(days: list[str], v: np.ndarray, bench: np.ndarray) -> list[list]:
    """[month, the basket's change in %, the benchmark's] for each calendar month, the first from the first day of the test."""
    out, at = [], 0
    for i in range(len(days)):
        if i == len(days) - 1 or days[i + 1][:7] != days[i][:7]:
            out.append([days[i][:7], round(float(v[i] / v[at] - 1) * 100, 2), round(float(bench[i] / bench[at] - 1) * 100, 2)])
            at = i
    return out


def by_company(world: World, base: dict, rebalances: int) -> list[dict]:
    """Each company the basket ever held: at how many rebalances, its average share of the account, the first and last of them, and what it
    made or lost after its own costs (a holding still open at the last close)."""
    out: dict[str, dict] = {}
    for h in base["history"]:
        for s, w in h["holdings"]:
            c = out.setdefault(s, {"symbol": s, "name": world.names.get(s, s), "times": 0, "weight": 0.0, "first": h["date"], "last": h["date"], "pnl": 0.0, "costs": 0.0, "held": False})
            c["times"] += 1
            c["weight"] += w
            c["last"] = h["date"]
    for t in [*base["trades"], *base["open"]]:
        c = out.get(t["symbol"])
        if c:
            c["pnl"] += t["pnl"]
            c["costs"] += t["costs"]
            c["held"] = c["held"] or t["exit_t"] is None
    for c in out.values():
        c.update(weight=round(c["weight"] / c["times"], 2), share=round(c["times"] / rebalances * 100, 1), pnl=round(c["pnl"], 2), costs=round(c["costs"], 2))
    return sorted(out.values(), key=lambda c: (-c["times"], c["symbol"]))


def finish(world: World, spec: dict, start: int, read: int, asked: int, t0: float) -> dict:
    """The page's answer from a world: numbers, curves, holdings, tax, checks."""
    days, capital = world.days, spec["capital"]
    base, fills = run_once(world, spec, spec["every"], spec["cap"], start)
    if not fills:
        raise BacktestError("No rebalance day falls in the period.")
    f = base["first"]
    eq = base["equity"]
    bench = bench_series(world, f, capital)
    years = (date.fromisoformat(days[-1]) - date.fromisoformat(days[f])).days / 365.25
    end_value, ret = float(eq[-1]), (float(eq[-1]) / capital - 1) * 100
    items = {k: v for k, v in base["items"].items() if v > 0.005}
    costs = sum(items.values())
    tax = C.tax_estimate(spec["kind"], base["trades"])
    avg = float(np.nanmean(eq[f:]))
    turnover = (base["bought"] + base["sold"]) / 2 / avg / years * 100 if years > 0 and avg > 0 else None
    stats = {"capital": capital, "end": round(end_value, 2), "ret": round(ret, 2), "cagr": _round(cagr(capital, end_value, years)),
             "mdd": round(drawdown(eq[f:]), 2), "vol": _round(vol(eq[f:])), "turnover": _round(turnover),
             "costs": round(costs, 2), "tax": tax["amount"], "kept": round(end_value - (tax["amount"] or 0.0), 2),
             "kept_cagr": _round(cagr(capital, end_value - (tax["amount"] or 0.0), years)),
             "bench_ret": round((float(bench[-1]) / capital - 1) * 100, 2), "bench_cagr": _round(cagr(capital, float(bench[-1]), years)),
             "bench_mdd": round(drawdown(bench[f:]), 2), "bench_vol": _round(vol(bench[f:])), "years": round(years, 2),
             "closed": len(base["trades"]), "open": len(base["open"]), "rebalances": len(fills),
             "avg_held": _round(float(np.mean([len(h["holdings"]) for h in base["history"]]))),
             "empty": sum(1 for h in base["history"] if not h["holdings"])}
    checks = checks_of(world, spec, base, spec["every"], spec["cap"], start)
    v = verdict_of(checks, len(base["trades"]), ret, years)
    # Release 241 (picture 73): owning every company in equal amounts, bought once on the first day; and the same trades before costs
    there = [s for s, w in world.syms.items() if w["fresh"][f] and w["o"][f] > 0]
    every_one = np.mean([world.syms[s]["c"][f:].astype("float64") / float(world.syms[s]["o"][f]) for s in there], axis=0) * capital if there else None
    gross = simulate(world, {**spec, "free": True, "brokerage": 0.0, "slip": 0.0}, fills, spec["cap"])["equity"][f:]
    lines = {"equity": eq[f:], "bench": bench[f:], "gross": gross, **({"all": every_one} if every_one is not None else {})}
    lows = {k: falls(x) for k, x in lines.items()}
    dates, rows = thin(days[f:], *lines.values(), *lows.values(), also=tuple(int(np.argmin(x)) for x in lows.values()))
    drawn = {**dict(zip(lines, rows)), **dict(zip((f"{k}_low" for k in lines), rows[len(lines):]))}
    stats.update(all_n=len(there), gross_ret=round((float(gross[-1]) / capital - 1) * 100, 2),
                 changed=_round(float(np.mean([len(h["entered"]) for h in base["history"][1:]]))) if len(base["history"]) > 1 else None)
    if every_one is not None:
        stats.update(all_ret=round((float(every_one[-1]) / capital - 1) * 100, 2), all_cagr=_round(cagr(capital, float(every_one[-1]), years)),
                     all_mdd=round(drawdown(every_one), 2), all_vol=_round(vol(every_one)))
    used = sorted({s for h in base["history"] for s, _ in h["holdings"]})
    unseen_from = days[f + int((len(days) - f) * SPLIT)]
    return {"spec": {k: spec[k] for k in ("region", "formula", "every", "cap", "years", "rank_by", "rank_desc", "capital", "brokerage", "slip", "name", "gap", "shift", "from", "to")},
            "range": {"from": days[f], "to": days[-1], "unseen_from": unseen_from},
            "stats": stats, "series": {"t": dates, **drawn}, "months": months_of(days[f:], eq[f:], bench[f:]), "companies": by_company(world, base, len(fills)),
            "no_price": {"unread": [world.names.get(s, s) for s in world.unread],
                         "later": [[s, world.names.get(s, s), days[w["first"]] if w["first"] < len(days) else None] for s, w in world.syms.items() if not w["fresh"][f]]},
            "bench": {"name": spec["bench"][1], "kind": spec["bench"][2]},
            "costs": [{"key": k, "label": C.LABELS.get(k, k), "amount": round(x, 2)} for k, x in sorted(items.items(), key=lambda kv: -kv[1])],
            "tax": {"amount": tax["amount"], "note": tax["note"], "steps": tax["steps"], "years": tax["years"]},
            "holdings": base["history"], "names": {s: world.names.get(s, s) for s in used},
            "data": {"universe": asked, "read": read, "as_of": days[-1], "lag_days": LAG_DAYS, "fund_fields": [x for x in spec["fields"] if x in FUND_PIT],
                     "indicators": [x for x in spec["fields"] if x not in FUND_PIT]},
            "verdict": v, "demerger_note": demergers.note([r for s in used for r in world.demergers.get(s) or [] if r["ex_date"] <= days[-1]], days[f],
                                                          where="in the basket"), "caveats": CAVEATS, "took": round(time.time() - t0, 1)}


def _round(x, n=2):
    return None if x is None else round(float(x), n)


# ---------- jobs and answers (request-scoped; nothing always on) ----------
def spec_key(spec: dict, stamp: str) -> str:
    return json.dumps([spec["region"], spec["formula"], spec["every"], spec["cap"], spec["years"], spec["rank_by"], spec["rank_desc"], spec["capital"],
                       spec["brokerage"], spec["slip"], spec.get("gap"), spec.get("shift"), spec.get("from"), spec.get("to"), stamp], separators=(",", ":"))


def cached(key: str) -> dict | None:
    with _lock:
        hit = _results.get(key)
        if hit and time.time() - hit[0] < RESULT_FOR:
            _results.move_to_end(key)
            return hit[1]
    return None


def start(uid: str, spec: dict, deps, stamp: str, count) -> dict:
    """Start the run as a job of this request (a thread that ends with it): {"job": id} or, when the same run was kept, {"result": ...}.
    `count()` records the plan's usage once a run has finished."""
    key = spec_key(spec, stamp)
    got = cached(key)
    if got is not None:
        return {"result": got, "cached": True}
    with _lock:
        now = time.time()
        for j in [j for j, x in _jobs.items() if now - x["at"] > JOB_FOR and x["state"] != "running"]:
            _jobs.pop(j, None)
        mine = [x for x in _jobs.values() if x["uid"] == uid and x["state"] == "running"]
        if mine:
            return {"job": next(j for j, x in _jobs.items() if x is mine[0])}
        if sum(1 for x in _jobs.values() if x["state"] == "running") >= JOBS_RUNNING:
            raise BacktestError("Other screens are being tested right now. Try again in a minute.")
        while len(_jobs) >= JOBS_KEEP:
            _jobs.popitem(last=False)
        jid = secrets.token_hex(8)
        job = {"uid": uid, "state": "running", "at": now, "progress": {"phase": "starting", "done": 0, "total": 0}, "result": None, "error": None}
        _jobs[jid] = job

    def progress(phase, done, total):
        job["progress"] = {"phase": phase, "done": done, "total": total}

    def work():
        try:
            out = run(spec, deps, progress)
            with _lock:
                _results[key] = (time.time(), out)
                _results.move_to_end(key)
                while len(_results) > RESULT_KEEP:
                    _results.popitem(last=False)
            try:
                count()
            except Exception as e:
                print("screen backtest: usage not recorded:", str(e)[:120])
            job.update(state="done", result=out)
        except BacktestError as e:
            job.update(state="error", error=str(e))
        except Exception as e:
            print("screen backtest failed:", str(e)[:200])
            job.update(state="error", error="The test could not be finished. Try again in a minute.")
        finally:
            job["at"] = time.time()

    threading.Thread(target=work, daemon=True, name="screen-backtest").start()
    return {"job": jid}


def status(jid: str, uid: str) -> dict | None:
    with _lock:
        job = _jobs.get(jid)
        if not job or job["uid"] != uid:
            return None
        return {"state": job["state"], "progress": job["progress"], "result": job["result"], "error": job["error"]}


def running(uid: str) -> int:
    with _lock:
        return sum(1 for x in _jobs.values() if x["uid"] == uid and x["state"] == "running")
