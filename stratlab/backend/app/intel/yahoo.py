"""Prices from Yahoo Finance's public chart and search endpoints (no key).

Used for index levels, charts, Indian quotes when Kite is offline, and as the
data source for US, UK, European, Japanese and forex backtests."""
import re
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
from zoneinfo import ZoneInfo

import httpx

from .net import BROWSER_UA, NotFound, Source, SourceError, TTLCache
from ..candles import whole_all
from ..columns import Columns

# Yahoo's intraday history only goes back so far
INTERVAL = {"1d": ("1d", 3650 * 3), "1h": ("60m", 729), "15m": ("15m", 59), "5m": ("5m", 59)}


STEP = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600}      # an intraday candle's length, seconds


def _fold_live(candles: list[dict], step: int) -> list[dict]:
    """While a session trades, the source ends each intraday answer with one more row stamped at the moment it was read (15:12:53)
    instead of a candle's start: the market's latest price, beside the candle it belongs to. Drawn as it came it is a one-price
    candle next to the real one, and the live candle then grows on a grid shifted by those seconds all session (MWR1-019). The
    row goes into the candle that holds it (its close, high and low), or is that candle when the answer has none yet (a
    1-minute chart has no row for the minute in progress)."""
    out: list[dict] = []
    for b in candles:
        t = datetime.fromisoformat(b["t"])
        if t.second == 0 and t.microsecond == 0:
            out.append(b)
            continue
        if out:
            s = datetime.fromisoformat(out[-1]["t"])
            start = s + timedelta(seconds=((t - s).total_seconds() // step) * step)
        else:
            start = t.replace(second=0, microsecond=0)
        if out and start == datetime.fromisoformat(out[-1]["t"]):
            last = out[-1]
            last["c"], last["h"], last["l"] = b["c"], max(last["h"], b["h"]), min(last["l"], b["l"])
        else:
            out.append({**b, "t": start.isoformat()})
    return out


def _from_quote(meta: dict, tz, day: datetime, ohl: tuple, prev_close: float | None) -> tuple:
    """For London and Frankfurt, Yahoo often sends the latest session's daily candle with a blank close, while the
    same answer's quote has that session's last price and day range. Rebuild that one candle from the quote; any
    other blank day stays blank. The open, if also blank, is the previous close kept inside the day's range."""
    o, h, l = ohl
    at, price = meta.get("regularMarketTime"), meta.get("regularMarketPrice")
    if not at or price is None or datetime.fromtimestamp(at, timezone.utc).astimezone(tz).date() != day.date():
        return o, h, l, None
    h = h if h is not None else meta.get("regularMarketDayHigh")
    l = l if l is not None else meta.get("regularMarketDayLow")
    if h is None or l is None:
        return o, h, l, None
    if o is None:
        o = min(max(prev_close if prev_close is not None else price, l), h)
    c = float(price)
    return o, max(h, o, c), min(l, o, c), c


def _session_day(meta: dict, tz, ts: float):
    """The trading day a moment belongs to, in the exchange's zone: its calendar day, except inside a session that opens the evening
    before its day (CME gold and oil: the session of Wed 18 Nov opens at 18:00 New York time on Tue 17 Nov), whose moments are of the
    session's own day. LIVE12B-005: at 23:00 New York time the live gold price was written into 17 Nov's settled candle and its change
    measured from 16 Nov's close, under a "17 Nov" label. The current session is the answer's currentTradingPeriod; a period that runs
    midnight to midnight (a coin) is a calendar day."""
    day = datetime.fromtimestamp(ts, tz).date()
    try:
        p = meta["currentTradingPeriod"]["regular"]
        start, end = float(p.get("start") or 0), float(p["end"])
    except (KeyError, TypeError, ValueError):
        return day
    if meta.get("instrumentType") == "CRYPTOCURRENCY" or not start <= ts < end:
        return day
    s, e = datetime.fromtimestamp(start, tz), datetime.fromtimestamp(end, tz)
    evening = s.date() < e.date() and (e.hour, e.minute) != (0, 0)
    return e.date() if evening and e.date() > day else day


def _meta_day(meta: dict) -> str | None:
    """The exchange day of the quote's last trade (its session's day: `_session_day`)."""
    last = meta.get("regularMarketTime")
    try:
        return _session_day(meta, ZoneInfo(meta.get("exchangeTimezoneName") or "UTC"), last).isoformat() \
            if isinstance(last, (int, float)) else None
    except (OverflowError, OSError, ValueError):
        return None


def _session_close(meta: dict, candles: list[dict]) -> dict | None:
    """The newest traded session's close when the quote is not that session's (the monthly audit, 1 Nov: thin OTC stocks).
    The quote can lag the daily candles by days (MVNC's said 0.18 from 16 Oct, though it traded at 0.12 on 29 Oct; NGTF's
    3.30 from 26 Oct beside 5.70 on 2 Nov), or be a print outside its own session's range (WSKEF: 12.50 on 16 Oct, a day
    that traded 9.06 to 9.75 and closed 9.23). None when the quote stands: a later session (one in progress), or the same
    session at a price inside its range."""
    traded = [c for c in candles if c.get("c") is not None and (c.get("v") or 0) > 0]
    if not traded:
        return None
    last, day, price = traded[-1], _meta_day(meta), meta.get("regularMarketPrice")
    cday = last["t"][:10]
    if day and day > cday:
        return None
    if day == cday and price is not None and last.get("l") is not None and last.get("h") is not None \
            and last["l"] * 0.999 <= price <= last["h"] * 1.001:
        return None
    before = [c["c"] for c in candles if c.get("c") is not None and c["t"][:10] < cday]
    return {"price": last["c"], "prev": before[-1] if before else None, "high": last.get("h"), "low": last.get("l"), "at": cday}


def share_of(symbol: str) -> tuple[str, str] | None:
    """(region, symbol) of the company a price symbol is of: SYM.NS and SYM.BO are India's, a bare ticker is the US's; None for an index, a
    currency, a fund by its number or another country's stock."""
    s = str(symbol or "").upper()
    if s.endswith((".NS", ".BO")):
        return ("IN", s[:-3]) if not s[:-3].isdigit() else None
    return ("US", s) if s and not re.search(r"[\^=.]", s) else None


def _spin_offs(symbol: str, splits: dict | None, tz) -> list[dict]:
    """The spin-offs a US history records as "splits" of a ratio no company splits by (corp_actions.price_adjustment), as demergers' rows."""
    who = share_of(symbol) if splits else None
    if who is None or who[0] != "US":
        return []
    from .. import corp_actions
    out = []
    for s in splits.values():
        try:
            num, den = float(s["numerator"]), float(s["denominator"])
            if num > 0 and den > 0 and not corp_actions.split_ratio(num, den):
                out.append(corp_actions.price_adjustment(who[1], datetime.fromtimestamp(int(s["date"]), timezone.utc).astimezone(tz).date(), num, den))
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            continue
    return out


def _levelled(symbol: str, got: dict) -> dict:
    """A chart's answer with its candles set level over a demerger or spin-off; the very answer given when there is nothing to do."""
    who = share_of(symbol)
    if who is None or not got.get("candles"):
        return got
    from .. import demergers
    try:
        bars = demergers.level(*who, got["candles"], got.get("spins"))
    except Exception as e:                       # the candles as they are rather than none
        print("demergers in candles:", symbol, type(e).__name__, str(e)[:120])
        return got
    return got if bars is got["candles"] else {**got, "candles": bars}


def _previous_close(meta: dict, candles: list[dict]) -> float | None:
    """The close of the session before the last trade's. The meta's chartPreviousClose is the close before the chart's
    window (about a week back for a 7-day window), so a "day's change" read from it is really the week's."""
    last = meta.get("regularMarketTime")
    try:
        day = _session_day(meta, ZoneInfo(meta.get("exchangeTimezoneName") or "UTC"), last).isoformat() \
            if isinstance(last, (int, float)) else (candles[-1]["t"][:10] if candles else None)
    except (OverflowError, OSError, ValueError):
        day = candles[-1]["t"][:10] if candles else None
    before = [c["c"] for c in candles if day and c["t"][:10] < day]
    if before:
        return before[-1]
    # a stock's first session has no close before it: the reference is its issue price, while "previousClose" is the
    # listing auction's price, the day's open (DD-010: ZETWERK -13.19% against ₹159.25, not -8.4% against ₹151)
    if day and _first_trade_day(meta) == day:
        return _issue_price(meta, candles)
    return meta.get("previousClose") or meta.get("chartPreviousClose")


def _issue_price(meta: dict, candles: list[dict]) -> float | None:
    """A listing's issue price, from the day's own change fields (price less the day's change: ZETWERK 138.25 - -12.75 =
    151, TONBO 700). The chart's chartPreviousClose is the issue price only for a "range" request; for the explicit
    period this reader asks it is the day's open (RC1-001: 159.25 and 1,160 shown as the "issue price"). When neither
    change field is there, chartPreviousClose stands only if it isn't the first candle's open; else None."""
    price = meta.get("regularMarketPrice")
    if isinstance(price, (int, float)) and price > 0:
        change, pct = meta.get("fulldayChange"), meta.get("regularMarketChangePercent")
        if isinstance(change, (int, float)) and price - change > 0:
            return round(price - change, 2)
        if isinstance(pct, (int, float)) and pct > -100:
            return round(price / (1 + pct / 100), 2)
    ref = meta.get("chartPreviousClose")
    opened = candles[0].get("o") if candles else None
    return ref if isinstance(ref, (int, float)) and ref > 0 and (opened is None or abs(ref - opened) > 1e-6) else None


def _first_trade_day(meta: dict) -> str | None:
    """The day (in the exchange's zone) of a listing's first trade, from the answer's firstTradeDate; None without one."""
    t = meta.get("firstTradeDate")
    try:
        return datetime.fromtimestamp(t, ZoneInfo(meta.get("exchangeTimezoneName") or "UTC")).date().isoformat() \
            if isinstance(t, (int, float)) else None
    except (OverflowError, OSError, ValueError):
        return None


OTHER_HOST = "https://query2.finance.yahoo.com"     # the source's second host (its search already lives there)
EDGE_STALE = 600             # seconds: an answer whose own session trades now and whose last trade is older is a kept copy (LIVE14A-001)
EDGE_AFTER = 6 * 3600        # ...and for this long after the session's close, a last trade that far before the close


def stale_edge(meta: dict, now: float, after: float | None = EDGE_AFTER) -> bool:
    """Whether an answer looks like a copy the source's edge kept: its own regular session (its currentTradingPeriod) is trading now and
    its last trade is over EDGE_STALE seconds old, or the session closed under `after` seconds ago and its last trade is that far before
    the close. `after` None: at any time after that close (LIVE16A-001: a kept copy's trading period is the one it was kept in, so a
    copy of 18 Nov at 10:52 ET read on 19 Nov still names the 18 Nov session, which closed at 16:00 ET). False when it can't be said."""
    try:
        p = meta["currentTradingPeriod"]["regular"]
        start, end = float(p.get("start") or 0), float(p["end"])
    except (KeyError, TypeError, ValueError):
        return False
    t = meta.get("regularMarketTime")
    if not isinstance(t, (int, float)) or now < start or (after is not None and now >= end + after) or meta.get("instrumentType") == "CRYPTOCURRENCY":
        return False
    # in the session: over EDGE_STALE old now; after it: a last trade over EDGE_STALE before the close (a copy from mid-session)
    return min(now, end) - t > EDGE_STALE


# the market whose trading days a Yahoo answer follows, by its instrument type, else by its exchange's zone
MARKET_OF = {"CURRENCY": "FX", "FUTURE": "CMDTY", "Asia/Kolkata": "IN", "America/New_York": "US", "Europe/London": "UK",
             "Europe/Berlin": "EU", "Asia/Tokyo": "JP"}


def _partial(out: dict, now: float | None = None) -> bool:
    """Whether the last daily candle is of a session still trading: today's candle, on a trading day of its market, with
    the answer's own session open now. Crypto trades all day: today's (UTC) candle is still forming."""
    from ..data.calendar import is_trading_day
    now = now or time.time()
    try:
        meta = out["meta"]
        tz = ZoneInfo(meta.get("exchangeTimezoneName") or "UTC")
        # the session trading now's day: a futures session that opened last evening is of the day after (LIVE12B-005)
        today = _session_day(meta, tz, now)
        if out["candles"][-1]["t"][:10] != today.isoformat():
            return False
        if meta.get("instrumentType") == "CRYPTOCURRENCY":
            return True
        market = MARKET_OF.get(meta.get("instrumentType")) or MARKET_OF.get(meta.get("exchangeTimezoneName"))
        if market and not is_trading_day(market, today):
            return False
        period = meta["currentTradingPeriod"]["regular"]
        return (period.get("start") or 0) <= now < period["end"]
    except (KeyError, IndexError, TypeError, ValueError):
        return False


class Yahoo(Source):
    name = "Yahoo Finance"

    def __init__(self, transport: httpx.BaseTransport | None = None):
        super().__init__("https://query1.finance.yahoo.com", per_minute=90, burst=15,
                         headers={"User-Agent": BROWSER_UA, "Accept": "application/json"}, transport=transport)
        # (symbol, timeframe) -> (when the source answered, days, the chart): mem257, its candles by column (app/columns.py), and bounded in
        # bytes in the caches' one budget (500 companies' two years, as dicts, were over 100 MB outside it)
        self._recent = TTLCache(max_items=500, max_bytes=20 * 1024 * 1024)
        self._named = {}

    def check(self, r: httpx.Response):
        # a symbol the source has never heard of is answered 404: a wrong symbol, not a fault (RC1-004: Compare with "ZZZZ" said
        # "Prices couldn't be read just now" because the chart route answered it as a 502)
        if r.status_code == 404:
            raise NotFound(self.name, "No prices found for that symbol. Check it and try again.")
        super().check(r)

    bse_name = staticmethod(lambda code: None)       # main.py sets it: a BSE scrip code -> its trading symbol
    _named: dict[str, str] = {}                      # "508571.BO" -> the symbol the source has it under (only those found by name)

    def _history(self, symbol: str, params: dict, ttl: float, host: str = "") -> tuple[dict, float]:
        """(a symbol's price history as the source answers it, when it answered). ov257 (live, 28-31 Dec: no chart overnight for some fifty BSE
        companies a night, "No prices found for that symbol"): the source knows some BSE companies by their trading symbol only, not by
        their six-digit code, so one it doesn't know by code is asked for by name (`bse_name`), and by that name from then on."""
        path = f"{host}/v8/finance/chart/"
        known = self._named.get(symbol)
        try:
            return self.fetch(path + (known or symbol), params, ttl=ttl, with_time=True)
        except NotFound:
            code = symbol[:-3]
            name = None if known or not (symbol.endswith(".BO") and len(code) == 6 and code.isdigit()) else self.bse_name(code)
            if not name or name == code:
                raise
            got = self.fetch(f"{path}{quote(name)}.BO", params, ttl=ttl, with_time=True)
            res = ((got[0] or {}).get("chart") or {}).get("result") or [{}]
            if len(res[0].get("timestamp") or []) < 2:            # the name is known, and no history kept under it
                raise
            self._named[symbol] = f"{quote(name)}.BO"
            return got

    RECENT_FOR = 12 * 3600       # the longest any caller reuses a chart for (`ttl`)
    WINDOW = 760                 # days of daily candles fetched when looking an instrument up (scan and rotation need ~700)

    def chart(self, symbol: str, tf: str = "1d", days: int = 365, ttl: float | None = None, exact: bool = False) -> dict:
        """chart_as_sent's answer with a demerger or a spin-off set level (demergers.level): the other of the two doors every price history
        comes in by."""
        return _levelled(symbol, self.chart_as_sent(symbol, tf, days, ttl=ttl, exact=exact))

    def chart_as_sent(self, symbol: str, tf: str = "1d", days: int = 365, ttl: float | None = None, exact: bool = False) -> dict:
        """{"meta": {...}, "candles": [{t, o, h, l, c, v}]} with times in the exchange's zone. A shorter window of
        daily candles is cut from a longer one fetched recently, so a lookup followed by a backtest costs one call."""
        interval, max_days = INTERVAL[tf]
        days = max(1, min(days, max_days))
        keep = ttl if ttl is not None else (1800 if tf == "1d" else 60)
        recent = self._recent.get((symbol, tf)) if tf == "1d" and not exact else None
        # a copy kept here is as old as when the source answered it (it may have come from the source's cache), never
        # older than this caller allows (R7V-005: candles read in the minutes after the close, before the close was
        # final, given to the page that asked for a read after it)
        if recent and ttl is None and time.time() - recent[0] >= 60 and _partial(recent[2]):
            recent = None             # a daily candle of a session still trading is reused for a minute at most
        if recent and recent[1] >= days and time.time() - recent[0] < keep:
            cut = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
            return {**recent[2], "candles": [b for b in recent[2]["candles"] if b["t"][:10] >= cut]}
        out, at = self._chart(symbol, tf, days, interval, ttl, with_time=True)
        if tf == "1d" and ttl is None and time.time() - at >= 60 and _partial(out):
            out, at = self._chart(symbol, tf, days, interval, 60, with_time=True)
        if tf == "1d" and not exact and (not recent or days >= recent[1] or time.time() - recent[0] >= keep):
            self._recent.set((symbol, tf), (at, days, {**out, "candles": Columns.of(out["candles"])}), self.RECENT_FOR)
        return out

    def _raw_chart(self, symbol: str, tf: str, days: int) -> dict:
        """The source's answer as sent, uncached: for diagnosing missing candles."""
        interval, _ = INTERVAL[tf]
        now = int(time.time())
        return self.fetch(f"/v8/finance/chart/{symbol}", {"interval": interval, "period1": now - days * 86400,
                                                          "period2": now, "includePrePost": "false"}, ttl=0)

    def _chart(self, symbol: str, tf: str, days: int, interval: str, ttl: float | None, with_time: bool = False,
               fresh: bool = False):
        """`fresh`: the other host and a window rounded to the minute, an address the source's edge has not kept (see meta)."""
        now = int(time.time())
        # round the window so repeated calls share a cache entry
        step = 3600 if tf == "1d" and not fresh else 60
        end = now - now % step + step
        params = {"interval": interval, "period1": end - days * 86400, "period2": end,
                  "includePrePost": "false", "events": "div,splits"}
        data, at = self._history(symbol, params, ttl if ttl is not None else (1800 if tf == "1d" else 60), OTHER_HOST if fresh else "")
        res = ((data or {}).get("chart") or {}).get("result") or []
        if not res:
            err = ((data or {}).get("chart") or {}).get("error") or {}
            raise SourceError(self.name, err.get("description") or f"Yahoo has no prices for {symbol}.")
        r = res[0]
        meta = r.get("meta") or {}
        tz = ZoneInfo(meta.get("exchangeTimezoneName") or "UTC")
        q = ((r.get("indicators") or {}).get("quote") or [{}])[0]
        candles, blank = [], []
        for i, ts in enumerate(r.get("timestamp") or []):
            try:
                o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
            except (KeyError, IndexError):
                continue
            t = datetime.fromtimestamp(ts, timezone.utc).astimezone(tz)
            filled = c is None and tf == "1d"
            if filled:
                o, h, l, c = _from_quote(meta, tz, t, (o, h, l), candles[-1]["c"] if candles else None)
            if None in (o, h, l, c):
                if tf == "1d":
                    blank.append(t.date().isoformat())
                continue
            if tf == "1d":   # daily candles are stamped at the session open; keep the date only (the session's own day: LIVE12B-005)
                day = _session_day(meta, tz, ts)
                t = t.replace(year=day.year, month=day.month, day=day.day, hour=0, minute=0, second=0, microsecond=0)
            v = (q.get("volume") or [None] * (i + 1))[i]
            if filled and not v:
                v = meta.get("regularMarketVolume")
            candles.append({"t": t.isoformat(), "o": float(o), "h": float(h), "l": float(l), "c": float(c),
                            "v": float(v or 0)})
        if tf in STEP:
            candles = _fold_live(candles, STEP[tf])
        # Yahoo sometimes repeats the live bar; keep the last copy of each time
        dedup = {}
        for b in candles:
            dedup[b["t"]] = b
        if blank:
            for b in self._from_hours(symbol, blank, tz).values():
                dedup.setdefault(b["t"], b)
        out = {"meta": meta, "candles": whole_all(sorted(dedup.values(), key=lambda b: b["t"]))}
        if spins := _spin_offs(symbol, (r.get("events") or {}).get("splits"), tz):
            out["spins"] = spins
        return (out, at) if with_time else out

    BLANK_DAYS = 30          # how far back a blank daily candle is rebuilt from hourly ones

    def _from_hours(self, symbol: str, days: list[str], tz) -> dict[str, dict]:
        """Daily candles for recent sessions the daily answer sent blank, built from that day's hourly candles (R81-002:
        Yahoo sent 21 Oct blank for NVDA, AAPL, MSFT and AMZN, so their charts skipped the day and their day's change was
        measured from 20 Oct). {day: candle}; nothing when the hours aren't there either."""
        today = datetime.now(tz).date()
        want = sorted(d for d in set(days) if (today - datetime.fromisoformat(d).date()).days <= self.BLANK_DAYS)
        if not want:
            return {}
        span = (today - datetime.fromisoformat(want[0]).date()).days + 2
        try:
            hours = self._chart(symbol, "1h", span, INTERVAL["1h"][0], 3600)["candles"]
        except Exception:                     # the hours unreadable too: the day stays out, as before
            return {}
        out = {}
        for d in want:
            hs = [b for b in hours if b["t"][:10] == d]
            if not hs:
                continue
            start = datetime.fromisoformat(hs[0]["t"]).replace(hour=0, minute=0, second=0, microsecond=0)
            out[d] = {"t": start.isoformat(), "o": hs[0]["o"], "h": max(b["h"] for b in hs), "l": min(b["l"] for b in hs),
                      "c": hs[-1]["c"], "v": float(sum(b.get("v") or 0 for b in hs))}
        return out

    def events(self, symbol: str, days: int = 1100) -> dict:
        """The dividends and splits in a stock's daily price history, by ex-date in the exchange's zone:
        {"dividends": [{"date", "amount"}], "splits": [{"date", "numerator", "denominator"}]}. Past ex-dates only."""
        now = int(time.time())
        end = now - now % 3600 + 3600
        data, _ = self._history(symbol, {"interval": "1d", "period1": end - days * 86400, "period2": end, "includePrePost": "false",
                                         "events": "div,splits"}, 12 * 3600)
        res = ((data or {}).get("chart") or {}).get("result") or []
        if not res:
            raise SourceError(self.name, f"No price history for {symbol}.")
        tz = ZoneInfo((res[0].get("meta") or {}).get("exchangeTimezoneName") or "UTC")
        ev = res[0].get("events") or {}
        day = lambda ts: datetime.fromtimestamp(int(ts), timezone.utc).astimezone(tz).date().isoformat()
        out = {"dividends": [], "splits": []}
        for d in (ev.get("dividends") or {}).values():
            try:
                out["dividends"].append({"date": day(d["date"]), "amount": float(d["amount"])})
            except (KeyError, TypeError, ValueError, OverflowError, OSError):
                continue
        for s in (ev.get("splits") or {}).values():
            try:
                out["splits"].append({"date": day(s["date"]), "numerator": float(s["numerator"]), "denominator": float(s["denominator"])})
            except (KeyError, TypeError, ValueError, OverflowError, OSError):
                continue
        return out

    EDGE_MISS_FOR = 600          # seconds a symbol whose fresh re-ask was no newer is not re-asked (a thin stock's old last trade)

    def _fresher(self, symbol: str, got: dict, now: float | None = None) -> dict:
        """LIVE14A-001: on 18 Nov the source's edge answered some addresses with a copy frozen at 10:52 ET for hours while NYSE traded
        (^IXIC 24,322.71 and LOW $217.71 on one host and address, the live level on the other), so Mood's index rows and the results
        page's prices stayed at 10:52 under "today". An answer whose own session is trading and whose last trade is over EDGE_STALE
        old is asked once more at an address the edge has not kept; the newer of the two answers stands."""
        now = time.time() if now is None else now
        if not stale_edge(got.get("meta") or {}, now):
            return got
        misses = self.__dict__.setdefault("_edge_miss", {})
        if now - misses.get(symbol, 0.0) < self.EDGE_MISS_FOR:
            return got
        try:
            alt = _levelled(symbol, self._chart(symbol, "1d", 7, INTERVAL["1d"][0], 60, fresh=True))
        except SourceError:
            return got
        if (alt["meta"].get("regularMarketTime") or 0) > (got["meta"].get("regularMarketTime") or 0) and not stale_edge(alt["meta"], now):
            misses.pop(symbol, None)
            return alt
        if len(misses) > 2000:
            misses.clear()
        misses[symbol] = now
        return alt if (alt["meta"].get("regularMarketTime") or 0) > (got["meta"].get("regularMarketTime") or 0) else got

    def closing_chart(self, symbol: str, days: int, ttl: float = 300, now: float | None = None) -> dict | None:
        """Daily candles whose newest one is the session's real close, for a page that is written from the day's closes (LIVE15A-001: the
        18 Nov US brief, built at 16:50 ET, printed S&P 500 7,303.98 −0.50%, the 10:52 ET level an edge copy kept, against a close of
        7,323.63 −0.23%). An answer the edge kept (stale_edge) is asked again at an address it has not kept; when that one is a kept
        copy too, None: no close is given rather than an older level."""
        now = time.time() if now is None else now
        got = self.chart(symbol, "1d", days, ttl=ttl)
        if not stale_edge(got.get("meta") or {}, now, after=None):
            return got
        try:
            alt = _levelled(symbol, self._chart(symbol, "1d", days, INTERVAL["1d"][0], 60, fresh=True))
        except SourceError:
            return None
        return None if stale_edge(alt.get("meta") or {}, now, after=None) else alt

    def meta(self, symbol: str) -> dict:
        """Price, previous close, day range and 52-week range for one symbol."""
        # exact: a fresh short window, never cut from a long download, so the last sessions are today's
        got = self._fresher(symbol, self.chart(symbol, "1d", 7, ttl=60, exact=True))
        m = got["meta"]
        day = _meta_day(m)
        if day and not any(c["t"][:10] >= day for c in got["candles"]):
            # a thin stock's last trade before this window: the session it is of, from a longer window (WSKEF, 1 Nov)
            try:
                got = {**got, "candles": self.chart(symbol, "1d", 40, ttl=3600)["candles"]}
            except SourceError:
                pass
        price, prev = m.get("regularMarketPrice"), _previous_close(m, got["candles"])
        fix = _session_close(m, got["candles"])
        out = {**self._meta_out(m, symbol, fix["price"], fix["prev"]), "high": fix["high"], "low": fix["low"], "at": fix["at"]} if fix \
            else self._meta_out(m, symbol, price, prev)
        # LIVE16A-001: still a kept copy after asking again (a mid-session level, after the close too): said so, so a page that keeps the
        # day's closes for hours (company.quotes) does not keep it, and the Mood card neither words the day from it nor lists it
        if stale_edge(m, time.time(), after=None):
            out["edge_stale"] = True
        return out

    @staticmethod
    def _meta_out(m: dict, symbol: str, price, prev) -> dict:
        return {
            "symbol": m.get("symbol", symbol), "name": m.get("longName") or m.get("shortName"),
            "currency": m.get("currency"), "exchange": m.get("fullExchangeName") or m.get("exchangeName"),
            "price": price, "prev_close": prev,
            "change": (price - prev) if price is not None and prev else None,
            "change_pct": ((price / prev - 1) * 100) if price is not None and prev else None,
            "high": m.get("regularMarketDayHigh"), "low": m.get("regularMarketDayLow"),
            "volume": m.get("regularMarketVolume"),
            "high52": m.get("fiftyTwoWeekHigh"), "low52": m.get("fiftyTwoWeekLow"),
            "tz": m.get("exchangeTimezoneName"), "type": m.get("instrumentType"),
            # the listing's first trading day: a new listing's first session is changed against its issue price (DD-010)
            "first_trade": _first_trade_day(m),
            "at": datetime.fromtimestamp(m["regularMarketTime"], timezone.utc).isoformat(timespec="seconds") if isinstance(m.get("regularMarketTime"), (int, float)) else None,
        }

    def search(self, q: str, limit: int = 15) -> list[dict]:
        data = self.fetch("https://query2.finance.yahoo.com/v1/finance/search",
                          {"q": q, "quotesCount": limit, "newsCount": 0, "listsCount": 0}, ttl=24 * 3600)
        return [x for x in (data or {}).get("quotes") or [] if x.get("symbol")]
