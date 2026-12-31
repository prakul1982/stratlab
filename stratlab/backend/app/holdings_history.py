"""My Holdings through the year (Release 241): each stock a person holds, day by day, so the page can draw its value against the money put in.

A holdings file says how many shares are held and what they cost, never when they were bought. So a stock whose uploaded trades add up to exactly what is
held follows those trades (its quantity and its cost step on the day of each buy and sale, first shares in, first out); every other one is drawn at today's
quantity and cost on every day, and the answer says how many are which. A day's price is the stored daily close (closes.py: no price source is read), a stock
those don't hold (an ETF, a bond) from its price chart, a few of them at most. Dollar stocks stand at today's rupee rate, as in the page's own totals.
Facts about the past; never the value an account really had on a day."""
from __future__ import annotations

import hashlib
import json
import threading
import time
from bisect import bisect_right
from collections import OrderedDict

from . import demergers
from .xray import MATCH, series_of

MOST = 600                       # the holdings drawn, largest first: every one a plan keeps (300, and a family's together). At 100, an account of 199 had
                                 # its line and "Money put in" from half of them, and the page said the others had no price (31 Dec 2026)
CHARTS = 12                      # of those, how many may read a price chart when the stored closes don't have them
INDEX = {"IN": [("nifty50", "NIFTY 50"), ("nifty500", "NIFTY 500")], "US": [("sp500", "S&P 500")]}
KEEP, KEPT = 600.0, 32           # an answer is reused for ten minutes, at most 32 of them
_cache: "OrderedDict[str, tuple[float, dict]]" = OrderedDict()
_lock = threading.Lock()


def steps(trades: list[dict], qty: float, avg: float | None) -> list[list] | None:
    """[[day, quantity held after it, what those shares cost]] of one stock's trades, first in, first out; None when the trades don't end at what is held
    (within 1% of the quantity and 2% of its cost), which is when they can't say when it was bought."""
    lots: list[list[float]] = []
    out: list[list] = []
    for t in sorted(trades, key=lambda t: (t["d"], t["side"] != "B")):
        if t["side"] == "B":
            lots.append([t["qty"], t["price"]])
        else:
            left = t["qty"]
            while left > 1e-9 and lots:
                took = min(left, lots[0][0])
                lots[0][0] -= took
                left -= took
                if lots[0][0] <= 1e-9:
                    lots.pop(0)
            if left > 1e-6:
                return None                  # more sold than these files bought
        row = [t["d"], round(sum(q for q, _ in lots), 4), round(sum(q * p for q, p in lots), 2)]
        if out and out[-1][0] == t["d"]:
            out[-1] = row
        else:
            out.append(row)
    if not out or not avg or abs(out[-1][1] - qty) > MATCH * qty or abs(out[-1][2] - qty * avg) > 0.02 * qty * avg:
        return None
    out[-1] = [out[-1][0], qty, round(qty * avg, 2)]      # the last step is the page's own figure, to the paisa
    return out


def _on(days: list[str], points: list[tuple[str, float]]) -> list[float | None]:
    """A series of (day, close) on a list of days: a day without one takes the last close before it, None before the first."""
    points = sorted(points)
    at = [d for d, _ in points]
    out = []
    for d in days:
        i = bisect_right(at, d) - 1
        out.append(points[i][1] if i >= 0 else None)
    return out


def _filled(line: list[float | None]) -> list[float | None]:
    out, last = [], None
    for c in line:
        last = c if c is not None else last
        out.append(last)
    return out


def build(rows: list[dict], usd_inr: float | None, trades: list[dict], lines_of, chart) -> dict:
    """`rows`: the page's own (holdings.view); `trades`: the uploaded tradebooks' (India); `lines_of(region, symbols, groups)`: closes.lines;
    `chart(region, symbol)`: candles of a year. Every stock's line is on one list of days, India's when anything Indian is held."""
    rate = lambda r: 1.0 if r["market"] == "IN" else usd_inr      # noqa: E731
    worth = lambda r: (r["value"] if r["value"] is not None else r["invested"] or 0) * (rate(r) or 0)      # noqa: E731
    # the same positions the page's totals count: one with no buy price has no money put in to stand against
    counted = [r for r in rows if rate(r) is not None and r["invested"] is not None]
    left = [r["symbol"] for r in rows if r not in counted]
    counted.sort(key=worth, reverse=True)
    left += [r["symbol"] for r in counted[MOST:]]
    counted = counted[:MOST]
    regions = [g for g in ("IN", "US") if any(r["market"] == g for r in counted)]
    held = {g: lines_of(g, [r["symbol"] for r in counted if r["market"] == g], [k for k, _ in INDEX[g]]) for g in regions}
    days: list[str] = next((held[g]["days"] for g in regions if held[g]["days"]), [])
    if len(days) < 2:
        return {"days": [], "stocks": {}, "index": [], "left_out": [], "traded": 0}
    by: dict[str, list[dict]] = {}
    for t in trades:
        by.setdefault(str(t.get("symbol") or t.get("sym") or "").upper(), []).append(t)
    out, asked, traded = {}, 0, 0
    for r in counted:
        g, s = r["market"], r["symbol"]
        own = held[g]
        if s in own["s"]:
            line = _filled(own["s"][s]) if own["days"] == days else _on(days, [(d, c) for d, c in zip(own["days"], own["s"][s]) if c])
        else:
            points = []
            if asked < CHARTS:
                asked += 1
                try:
                    points = series_of((chart(g, s) or {}).get("candles") or [])
                except Exception:
                    points = []
            line = _on(days, points)
        if not any(line):
            left.append(s)
            continue
        got = steps(by.get(s.upper(), []), r["qty"], r["avg"]) if g == "IN" else None
        traded += got is not None
        out[f"{g}:{s}"] = {"c": line, **({"steps": got} if got else {})}
    # a business split off within these days from a stock held before that: its earlier closes are set level (demergers.py), the buy price stays as paid
    parted = [{"symbol": r["symbol"], "ex_date": a["ex_date"]} for r in counted if f"{r['market']}:{r['symbol']}" in out
              for a in demergers.since(r["market"], r["symbol"], days[0], days[-1])[-1:] if demergers.named(a)
              and (not out[f"{r['market']}:{r['symbol']}"].get("steps") or out[f"{r['market']}:{r['symbol']}"]["steps"][0][0] < a["ex_date"])]
    index = [{"key": k, "name": name, "c": _filled(held[g]["i"][k])} for g in regions for k, name in INDEX[g] if k in held[g]["i"] and held[g]["days"] == days]
    return {"days": days, "stocks": out, "index": index, "left_out": sorted(left), "traded": traded, **({"parted": parted} if parted else {})}


def answer(uid: str, rows: list[dict], usd_inr: float | None, trades: list[dict], lines_of, chart) -> dict:
    """`build`, kept ten minutes for what it was worked from (the positions and the trades, not their prices, which the page has itself)."""
    held = [[r["market"], r["symbol"], r["qty"], r["avg"], r["value"] is None] for r in rows]
    key = hashlib.sha1(json.dumps([uid, held, usd_inr, trades], sort_keys=True, default=str).encode()).hexdigest()
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < KEEP:
            _cache.move_to_end(key)
            return hit[1]
    got = build(rows, usd_inr, trades, lines_of, chart)
    with _lock:
        _cache[key] = (time.time(), got)
        while len(_cache) > KEPT:
            _cache.popitem(last=False)
    return got
