"""The last good price StratLab itself read, kept for when its source doesn't answer (Release 242).

US, UK, European and Japanese stocks, currencies and commodities have one free source; Indian stocks and index levels have the broker's feed
and, behind it, the same source delayed. When none of them answers, a read-only page shows the price kept here with its own time, never as
today's: a price of an earlier session comes back without a day's change and marked `stale`, and every row from here is marked `kept`.

Only pages that are read ask for these (Research.page_quotes, the Market Watch board, the index levels, a company's page). Never orders, paper
trades, alerts or option chains (an Indian alert may go on from the delayed price of the moment, saying so: stock_alerts.as_of).

Bounded: KEEP symbols a market, the ones read longest ago dropped first, in memory and in one setting a market written at most every
WRITE_EVERY seconds by the read that brings a new price (no job of its own). A price older than KEEP_DAYS is not shown at all."""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timedelta, timezone

from . import db

KEY = "prices:last:"               # prices:last:<market> = {symbol: [price, previous close, time of the trade, currency]}
KEEP = 500
KEEP_DAYS = 14
WRITE_EVERY = 15 * 60
MARKETS = ("IN", "US", "UK", "EU", "JP", "FX", "CMDTY", "CRYPTO")

_lock = threading.Lock()
_rows: dict[str, dict[str, list]] = {}
_loaded: set[str] = set()
_wrote: dict[str, float] = {}


def _when(at) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(at).replace("Z", "+00:00")) if at else None
    except ValueError:
        return None
    return t.replace(tzinfo=timezone.utc) if t and t.tzinfo is None else t


def _good(row) -> bool:
    return (isinstance(row, list) and len(row) == 4 and isinstance(row[0], (int, float)) and not isinstance(row[0], bool) and row[0] > 0
            and _when(row[2]) is not None)


def _newest(*tables: dict) -> dict[str, list]:
    """Tables of rows put together, the later trade of each symbol, the KEEP last read (the last table's are the newest reads)."""
    out: dict[str, list] = {}
    for t in tables:
        for s, row in (t or {}).items():
            if not _good(row):
                continue
            old = out.pop(s, None)
            out[s] = old if old and _when(old[2]) > _when(row[2]) else row
    return dict(list(out.items())[-KEEP:])


def _load(market: str) -> None:
    if market in _loaded:
        return
    try:
        saved = db.json_value(db.get_setting(KEY + market), {})
    except Exception:
        return                      # asked again with the next price
    with _lock:
        _loaded.add(market)
        _rows[market] = _newest(saved if isinstance(saved, dict) else {}, _rows.get(market, {}))


def keep(market: str, symbol: str, q: dict | None) -> None:
    """Note a price just read from its source. One without the time of its trade is not kept: its day couldn't be said. Never raises."""
    try:
        if market not in MARKETS or not q or q.get("kept") or q.get("edge_stale"):
            return
        row = [q.get("price"), q.get("prev_close"), str(q.get("at") or ""), q.get("currency")]
        if not _good(row):
            return
        now = time.time()
        with _lock:
            rows = _rows.setdefault(market, {})
            rows.pop(symbol, None)
            rows[symbol] = row
            while len(rows) > KEEP:
                rows.pop(next(iter(rows)))
            if now - _wrote.get(market, 0.0) < WRITE_EVERY:
                return
            _wrote[market] = now
            mine = dict(rows)
        db.update_setting(KEY + market, lambda cur: json.dumps(_newest(db.json_value(cur, {}) or {}, mine), separators=(",", ":")))
    except Exception as e:
        print("last prices: not kept:", market, type(e).__name__, str(e)[:80])


def _session(at: datetime, market: str, now: datetime) -> bool:
    """Whether a trade's day is the market's latest one: its change is then still the day's change."""
    from .intel.company import market_open, market_today, session_between, session_day
    region = market if market in ("IN", "US", "UK", "EU", "JP") else None
    if region is None:
        return (now - at) < timedelta(hours=12)
    day, today = session_day(at.isoformat(), region), market_today(region, now)
    if day == today:
        return True
    if market_open(region, now):
        return False
    from .last_session import latest_day
    try:
        return day == latest_day(region, now)
    except Exception:
        return bool(day) and not session_between(region, day, today)


def last(market: str, symbol: str, now: datetime | None = None) -> dict | None:
    """The kept price as a quote ({"price", "prev_close", "change", "change_pct", "at", "kept": True}), or None. Of an earlier session than the
    market's latest: `stale`, and no change (it would be read as today's)."""
    now = now or datetime.now(timezone.utc)
    _load(market)
    with _lock:
        row = (_rows.get(market) or {}).get(symbol)
    if not row or not _good(row):
        return None
    price, prev, at, currency = row
    t = _when(at)
    if now - t > timedelta(days=KEEP_DAYS):
        return None
    out = {"price": price, "prev_close": None, "change": None, "change_pct": None, "at": at, "kept": True, "stale": True}
    if currency:
        out["currency"] = currency
    if _session(t, market, now):
        ok = isinstance(prev, (int, float)) and prev > 0
        out.update(stale=False, prev_close=prev if ok else None, change=price - prev if ok else None, change_pct=(price / prev - 1) * 100 if ok else None)
    return out


def forget() -> None:
    """Tests: nothing kept in memory."""
    with _lock:
        _rows.clear()
        _loaded.clear()
        _wrote.clear()
