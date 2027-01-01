"""One close per Indian stock or ETF across every page (R7O-004, R7O-007).

Daily candles keep a day's last trade. The exchange's official close is a different number: the volume-weighted price
of the session's last half hour, which is what the broker's quote shows after the bell and what the exchange's cash
bhavcopy lists (TCS, 8 Oct 2026: the candle's 2,077.00, the official 2,076.00; ICICIBANK 1,344.90 against 1,349.00;
MOGSEC, a thinly traded G-Sec ETF, 62.50 against 64.87). The company page and the app read the quote; the public
pages, the screens built from them and the ETF table read candles or a last trade. Here every page gets the same
figure: the bhavcopy's close of the day when it is out (stored once a day for every symbol), else the quote's price
when the quote is of that same day, else the candle as it was.

Facts only: a price is replaced only by the exchange's own close of the same day."""
from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

from . import db
from .intel.net import TTLCache

KEY = "closes:IN:"            # closes:IN:<YYYY-MM-DD> = {symbol: close}
KEEP_DAYS = 12                # days of closes kept
GONE_FOR = 6 * 3600           # seconds a day no longer kept isn't asked for again (read_ahead)
PUBLISHED_AT = 18             # India hour after which a day's bhavcopy is asked for
RETRY = 20 * 60               # a day whose file isn't out is asked again after this long
IST = timezone(timedelta(hours=5, minutes=30))
_mem = TTLCache(max_items=2000, max_bytes=16 * 1024 * 1024)
saves = [0]                   # how many times a day's closes were stored since the start: what a page keeps of them is made again after one
_lock = threading.Lock()
_src: dict = {"files": None, "quotes": None, "all": None}
QUOTES_FOR = 10 * 60          # how long the broker's after-the-close quotes of every stock are reused
QUOTES_EARLY = 60             # ...and in the first minutes after the auction, while a quote may still be catching up
QUOTES_STALE = 30 * 60        # an older copy of them a page may use while a fresh one is read in the background
PAGE_WAIT = 1.0               # how long the first page waits on the whole-market quotes before going on without them
PAGE_QUOTE_WAIT = 4.0         # ...and on its one stock's quote instead (as the page's own quote, Research.PAGE_QUOTE_WAIT)

# R29A-001: the India company page took 12 to 13 s on every load in the evening. Its daily candles go through
# history_close, which after the close read every NSE stock's quote (six broker calls of 500, each queued behind the jobs'
# reads) on the page's request, under the lock the exchange-file reads also hold. The whole-market quotes and the
# "asked already" marks were kept in _mem, a 2,000-item LRU that a walk over the BSE-only companies (one quote each) fills,
# so they were dropped and read again on the next page. After 18:00 the page also read the exchange's files itself, and
# waited out a source that hung (two 10 s timeouts in a row). Now the marks and the quotes are kept outside _mem; the
# reads run in the background, one at a time; a page never waits on an exchange file, waits PAGE_WAIT at most for the
# first whole-market read, and else uses its own stock's quote.
_asked: dict = {}             # (kind, day) -> until when a file isn't asked for again (time.time())
_allq: dict = {"value": None, "until": 0.0, "stale": 0.0, "flight": None}
_allq_lock = threading.Lock()
_flights: dict = {}           # (kind, day) -> the background read of an exchange file under way
_files_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="official-files")
_quotes_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="official-quotes")   # never behind a hanging file


def setup(files_fn=None, quotes_fn=None, force: bool = False, all_quotes_fn=None):
    """Where the closes come from: `files_fn()` gives exchange_days.Files (the bhavcopy), `quotes_fn(symbols)` the
    broker's quotes ({symbol: {"price", "at"}}), `all_quotes_fn()` the same for every NSE stock in one go (read after
    the close, in batches). Any may be None (a server without the broker login). With OFFICIAL_CLOSE_FETCH=0 (the
    tests) nothing is read unless `force`."""
    import os
    if os.environ.get("OFFICIAL_CLOSE_FETCH") == "0" and not force:
        files_fn = quotes_fn = all_quotes_fn = None
    _src["files"], _src["quotes"], _src["all"] = files_fn, quotes_fn, all_quotes_fn
    _forget_quotes()


def forget():
    _mem.clear()
    _asked.clear()
    _forget_quotes()


def _forget_quotes():
    with _allq_lock:
        _allq.update(value=None, until=0.0, stale=0.0, flight=None)


def _on_request() -> bool:
    """Whether this runs for someone's request (the sources' short rate-limit wait is set), not for a job."""
    from .intel.net import JOB_WAIT, rate_wait
    return rate_wait() < JOB_WAIT


def _was_asked(kind: str, d: str) -> bool:
    until = _asked.get((kind, d))
    return until is not None and time.time() < until


def _mark_asked(kind: str, d: str) -> None:
    if len(_asked) > 200:
        _asked.clear()
    _asked[(kind, d)] = time.time() + RETRY


def _in_background(kind: str, d: str, fn):
    """fn() (an exchange file's read) in the background, one at a time per (kind, day): a job waits for it, a page never
    does (None until it is in; it is stored for the next page)."""
    with _allq_lock:
        f = _flights.get((kind, d))
        if f is None or f.done():
            f = _flights[(kind, d)] = _files_pool.submit(fn)
    if not _on_request():
        return f.result()
    return f.result() if f.done() else None


def _page_wait(f):
    """A background read's answer for a page: the first page to ask waits PAGE_WAIT for it at most, the ones asking while
    it is still under way don't wait again (the answer is stored for the next page). None when it isn't in."""
    if not f.done():
        if getattr(f, "page_waited", False):
            return None
        f.page_waited = True
    try:
        return f.result(timeout=PAGE_WAIT)
    except Exception:              # still reading (or failed): the page goes on without it
        return None


def _day(d) -> str:
    return d.isoformat() if isinstance(d, date) else str(d or "")[:10]


def stored(day) -> dict[str, float] | None:
    """A day's official closes as stored; None when that day isn't stored."""
    d = _day(day)
    hit = _mem.get(("day", d))
    if hit is not None:
        return hit or None
    if _mem.get(("gone", d)) is not None:
        return None
    try:
        got = db.json_value(db.get_setting(KEY + d), {})         # a dict default: json_value keeps only that kind
    except Exception:
        got = None
    rows = {str(k): float(v) for k, v in (got or {}).items() if isinstance(v, (int, float)) and v > 0} if isinstance(got, dict) else {}
    if rows:
        _mem.set(("day", d), rows, 6 * 3600)
    return rows or None


def read_ahead(days) -> None:
    """The stored closes of several days in one call, for a page that looks at many of them (the IPO list: the listing day of each of some
    170 issues). Each day was its own trip to the database, so the list's first open after a restart took about 7 seconds (30 Dec 2026).
    A day older than the KEEP_DAYS kept and found missing stays missing: it is not asked for again for GONE_FOR (every open asked for some
    hundred listing days whose closes were dropped long ago; 31 Dec 2026)."""
    want = [d for d in sorted({_day(x) for x in days if x}) if _mem.get(("day", d)) is None and _mem.get(("gone", d)) is None]
    if not want or db._memo.get() is None:                            # (outside a request or db.reading there is nowhere to keep them)
        return
    db.prefetch_settings([KEY + d for d in want])
    old = (datetime.now(timezone.utc).date() - timedelta(days=KEEP_DAYS + 3)).isoformat()
    for d in want:
        try:
            if d < old and db.get_setting(KEY + d) is None:           # (in hand from the read above; a read that failed raises, and marks nothing)
                _mem.set(("gone", d), 1, GONE_FOR)
        except Exception:
            return


def save(day, rows: dict[str, float]) -> int:
    d = _day(day)
    rows = {str(k).upper(): round(float(v), 2) for k, v in (rows or {}).items() if isinstance(v, (int, float)) and v > 0}
    if not rows:
        return 0
    db.set_setting(KEY + d, json.dumps(rows, separators=(",", ":")))
    _mem.set(("day", d), rows, 6 * 3600)
    _mem.pop(("none", d))
    _mem.pop(("gone", d))
    saves[0] += 1
    _prune(d)
    return len(rows)


def _prune(newest: str):
    try:
        cut = (date.fromisoformat(newest) - timedelta(days=KEEP_DAYS)).isoformat()
        for k, _ in db.all_settings_with_prefix(KEY):
            if k[len(KEY):] < cut:
                db.delete_setting(k)
    except Exception as e:                       # old days left over do no harm
        print("official closes: prune:", str(e)[:120])


def closes(day, now: datetime | None = None) -> dict[str, float] | None:
    """A day's official closes: stored, else read from the exchange's cash bhavcopy once it is published (in the
    evening, India time) and stored. None while it isn't out or can't be read (asked again after RETRY)."""
    d = _day(day)
    got = stored(d)
    files_fn = _src.get("files")
    if files_fn and d:
        fetch_ranges(d, now)            # the same evening's 52-week report, read once beside the closes (R8B-009)
    if got:
        return got
    if not files_fn or not d:
        return None
    now = (now or datetime.now(timezone.utc)).astimezone(IST)
    if d > now.date().isoformat() or (d == now.date().isoformat() and now.hour < PUBLISHED_AT):
        return None
    if _was_asked("asked", d):
        return None
    return _in_background("closes", d, lambda: _read_closes(d, files_fn))


def _read_closes(d: str, files_fn) -> dict[str, float] | None:
    with _lock:
        got = stored(d)
        if got:
            return got
        if _was_asked("asked", d):
            return None
        _mark_asked("asked", d)
        try:
            from . import exchange_days
            rows = exchange_days.cash_closes(files_fn(), date.fromisoformat(d)) or {}
        except Exception as e:
            print("official closes:", d, str(e)[:120])
            return None
        n = save(d, {s: r.get("close") for s, r in rows.items() if isinstance(r, dict)})
    return stored(d) if n else None


def settled(day, now: datetime | None = None) -> bool:
    """Whether a day's official closes are in, or will no longer be waited for (the next morning, India time): until
    then the price job keeps looking at the day's pages."""
    d = _day(day)
    if closes(d, now):
        return True
    now = (now or datetime.now(timezone.utc)).astimezone(IST)
    try:
        return now >= datetime.combine(date.fromisoformat(d) + timedelta(days=1), datetime.min.time(), IST) + timedelta(hours=9)
    except ValueError:
        return True


def quote_close(symbol: str, day, now: datetime | None = None) -> float | None:
    """The broker's quote for a stock when it is of `day` (after the bell its price is the official close). Never before
    that day's closing auction has matched: until then the quote is the last continuous trade (R8B-001)."""
    fn = _src.get("quotes")
    if not fn:
        return None
    try:
        if (now or datetime.now(timezone.utc)) < out_at(day):
            return None
    except ValueError:
        return None
    try:
        q = (fn([symbol]) or {}).get(symbol.upper()) or {}
    except Exception:
        return None
    if q.get("price") and str(q.get("at") or "")[:10] == _day(day):
        return float(q["price"])
    return None


BASIS_SLACK = 0.25            # an official close this far (as a share) from the candle's close is another basis: left alone
EX_FOR = 600                  # how long the calendar's bonus and split ex-dates are reused


def same_basis(official_close: float | None, candle_close) -> bool:
    """Whether the exchange's close can stand in for the candle's close. The bhavcopy keeps each day's traded close; a
    candle adjusted for a split or bonus is on the new basis, so laying the traded close over it plants a jump (a 1:10
    split's 1,010 over an adjusted 101). A close more than BASIS_SLACK from the candle's is such a mismatch (the same idea
    as RANGE_SLACK for the 52-week report), and the candle's own close stands."""
    try:
        c, b = float(official_close), float(candle_close)
    except (TypeError, ValueError):
        return True
    if not (c > 0 and b > 0):
        return True
    return abs(c / b - 1) <= BASIS_SLACK


def _ex_dates() -> dict[str, tuple[str, ...]]:
    """{symbol: the ex-dates of its bonuses and splits in the corporate-actions calendar, oldest first}, reused for a few
    minutes. The calendar reads two months ahead, so some of these dates are still to come."""
    hit = _mem.get(("exd",))
    if hit is not None:
        return hit
    got: dict[str, set] = {}
    try:
        from . import corp_actions
        for r in corp_actions.load("IN")["rows"]:
            if corp_actions.adjusts(r) and r.get("ex_date"):
                got.setdefault(base_symbol(r.get("symbol")), set()).add(str(r["ex_date"])[:10])
    except Exception as e:                         # no calendar: the closes are judged by the candle alone
        print("official closes: ex-dates:", str(e)[:120])
    out = {s: tuple(sorted(v)) for s, v in got.items()}
    _mem.set(("exd",), out, EX_FOR)
    return out


def before_ex_date(symbol: str, day, now: datetime | None = None) -> bool:
    """Whether a bonus or split of the stock has gone ex after `day`, on or before today (India time): `day`'s stored close
    is the unadjusted traded one, while the broker's candles of such a day are adjusted back, so it is not laid over them.
    An ex-date still ahead (an announced split) changes nothing yet: every close until then is on today's basis."""
    d = _day(day)
    if not d:
        return False
    today = (now or datetime.now(timezone.utc)).astimezone(IST).date().isoformat()
    return any(d < ex <= today for ex in _ex_dates().get(base_symbol(symbol), ()))


def parted_since(symbol: str, day, now: datetime | None = None) -> bool:
    """Whether a demerger of the stock has gone ex after `day`, on or before today (India time): a price of `day` is the whole company's."""
    d = _day(day)
    try:
        from . import demergers
        today = (now or datetime.now(timezone.utc)).astimezone(IST).date().isoformat()
        return bool(d and demergers.since("IN", base_symbol(symbol), d, today))
    except Exception as e:                       # judged by the prices alone, as before
        print("official closes: demergers:", symbol, str(e)[:120])
        return False


def day_range(symbol: str, day) -> tuple[float | None, float | None] | None:
    """(high, low) of one stock's session on `day` from the exchange's cash bhavcopy (read once a day and kept in memory), for the
    price job: a page moved to that day's official close takes the day's own high and low into its 52-week range (LIVE11B-012:
    KOTAKBANK's 499.90 high of 17 Nov was missing from its "vs 52-week high" after the close). None when the file isn't at hand."""
    files_fn = _src.get("files")
    sym = str(symbol or "").upper()
    if not files_fn or not sym or before_ex_date(sym, day):
        return None
    try:
        from . import exchange_days
        row = (exchange_days.cash_closes(files_fn(), date.fromisoformat(_day(day))) or {}).get(sym)
    except Exception as e:                       # no range today: the close alone, as before
        print("official closes: day range:", sym, str(e)[:120])
        return None
    return (row.get("high"), row.get("low")) if isinstance(row, dict) else None


def official(symbol: str, day, use_quote: bool = True, now: datetime | None = None) -> float | None:
    """The exchange's close of one stock on one day: the bhavcopy's, else (with `use_quote`) a same-day quote's."""
    sym = str(symbol or "").upper()
    if before_ex_date(sym, day, now):
        return None
    got = closes(day, now)
    if got and got.get(sym):
        return got[sym]
    return quote_close(sym, day, now) if use_quote else None


def overlay_bars(bars: list[dict], symbol: str, use_quote: bool = True, now: datetime | None = None) -> list[dict]:
    """Daily candles with the last one's close set to the exchange's official close of that day (when known), so a
    public page, a screen and the company page show one close. Its high and low widen to take it in, never narrow."""
    if not bars:
        return bars
    last = bars[-1]
    day = str(last.get("t") or "")[:10]
    c = official(symbol, day, use_quote, now) if day else None
    if c is None or c == last.get("c") or not same_basis(c, last.get("c")):
        return bars
    fixed = {**last, "c": c, "h": max(c, last.get("h") or c), "l": min(c, last.get("l") or c), "official": True}
    return bars[:-1] + [fixed]


def with_reference(bars: list[dict], symbol: str, ref_day, now: datetime | None = None) -> list[dict]:
    """Daily candles with the close of the last session on or before `ref_day` set to the exchange's official close of
    that day (the bhavcopy's, stored), so a change since that day is measured between two official closes: the same pair
    the company page's "Last close ... +3.85%" uses (R11P-002: TCS 2,156.00 against 2,076.00, not 2,171.50 against
    2,077.00). Only the stored closes are read, never a quote. Candles given are never changed in place. A day before a demerger keeps the
    candle's close, which is set level (demergers.py); the stored one is of the whole company."""
    ref = _day(ref_day)
    if parted_since(symbol, ref, now):
        return bars
    for i in range(len(bars) - 1, -1, -1):
        d = str(bars[i].get("t") or "")[:10]
        if d and d <= ref:
            c = official(symbol, d, use_quote=False, now=now)
            if c is None or c == bars[i].get("c") or not same_basis(c, bars[i].get("c")):
                return bars
            b = bars[i]
            out = list(bars)
            out[i] = {**b, "c": c, "h": max(c, b.get("h") or c), "l": min(c, b.get("l") or c), "official": True}
            return out
    return bars


# ---------- the daily candles every reader gets (R8B-001) ----------
# The broker's daily candle of an Indian stock keeps the session's last continuous trade until its own end-of-day run,
# which for a stock with derivatives is the 15:15 price, before the closing auction (TCS, 9 Oct 2026: the candle's
# 2,171.50 at 16:46 IST against the official close of 2,156.00; the My Stocks email of 16:19 IST said "TCS 2,171.50
# ▲ 4.60%" from it). Every daily candle read from the broker (the charts, the scans and screens, the briefs and My
# Stocks, the alerts that read candles, backtests and paper trading) goes through history_close, which sets a day's
# close to the exchange's: the bhavcopy's once it is out, else, once the auction has matched, the broker's quote of that
# day when its last trade is from the auction or after it (no stock with derivatives trades between 15:15 and the
# auction's match, so such a trade is the auction's or the post-close session's, both at the official close).
def base_symbol(symbol: str) -> str:
    """An NSE symbol as the exchange's files name it: without the broker's "-BE"-style series suffix."""
    sym = str(symbol or "").upper()
    head, _, tail = sym.rpartition("-")
    return head if head and tail in ("BE", "BZ", "SM", "ST", "SZ", "GB", "RR", "IV") else sym


def out_at(day, kind: str = "cas") -> datetime:
    """When a day's official close is out for a kind of stock ("cas": a stock with derivatives, once its closing
    auction has matched; "cash": any other stock, its close is the last half hour's average when continuous trading
    ends)."""
    from .data import sessions as S
    d = date.fromisoformat(_day(day))
    return S.at(d, S.close_known(kind, d))


def _traded_from(day, kind: str) -> datetime:
    """A trade at or after this time of the day is at the official close: the auction's or the post-close session's."""
    from .data import sessions as S
    d = date.fromisoformat(_day(day))
    return S.at(d, S.continuous(kind, d)[1])


def _stored_quick(d: str) -> dict[str, float] | None:
    """stored(), with a day that isn't stored remembered as such for two minutes (a chart asks many times a minute)."""
    if _mem.get(("none", d)) is not None:
        return None
    got = stored(d)
    if not got:
        _mem.set(("none", d), 1, 120)
    return got


def _all_quotes(now: datetime) -> dict | None:
    """Every NSE stock's quote, read in one go after the close and reused for a few minutes. One read at a time, in the
    background: a job waits for it; a page uses the last copy (QUOTES_STALE), or with none waits briefly (_page_wait),
    else gets None (it reads its own stock's quote instead)."""
    fn = _src.get("all")
    if not fn:
        return {}
    t = time.time()
    with _allq_lock:
        value, until, stale, f = _allq["value"], _allq["until"], _allq["stale"], _allq["flight"]
        if value is not None and t < until:
            return value
        if f is None or f.done():
            f = _allq["flight"] = _quotes_pool.submit(_read_all_quotes, fn, now)
    if not _on_request():
        return f.result()
    if value is not None and t < stale:      # a page: the last copy while the fresh one is read
        return value
    return _page_wait(f)


def _read_all_quotes(fn, now: datetime) -> dict:
    try:
        got = {base_symbol(k): v for k, v in (fn() or {}).items() if isinstance(v, dict)}
    except Exception as e:
        print("official closes: quotes:", str(e)[:120])
        got = {}
    early = now.astimezone(IST) < out_at(now.astimezone(IST).date()) + timedelta(minutes=5)
    t = time.time()
    with _allq_lock:
        if got:
            _allq.update(value=got, until=t + (QUOTES_EARLY if early else QUOTES_FOR), stale=t + QUOTES_STALE)
        elif _allq["value"] and t < _allq["stale"]:        # a failed read: the last copy while it may still be used
            _allq["until"] = min(t + QUOTES_EARLY, _allq["stale"])
        else:
            _allq.update(value=got, until=t + QUOTES_EARLY, stale=t + QUOTES_EARLY)
        return _allq["value"]


def _quote_of(symbol: str, exchange: str, now: datetime) -> dict | None:
    if exchange == "NSE" and _src.get("all"):
        got = _all_quotes(now)
        # a page whose stock the whole-market read hasn't got (not read yet, or its batch was refused) reads its own
        if got is not None and (got.get(base_symbol(symbol)) or not _on_request()):
            return got.get(base_symbol(symbol))
    key = ("q1", exchange, str(symbol).upper())
    hit = _mem.get(key)
    if hit is not None:
        return hit or None
    fn = _src.get("quotes")
    if not fn:
        return None
    try:
        if _on_request():          # a page's one quote: its turn behind the jobs' broker reads, PAGE_QUOTE_WAIT at most
            try:
                got = fn([symbol], max_wait=PAGE_QUOTE_WAIT)
            except TypeError:      # a source without the wait
                got = fn([symbol])
        else:
            got = fn([symbol])
        got = (got or {}).get(str(symbol).upper()) or {}
    except Exception:
        got = {}
    _mem.set(key, got, QUOTES_EARLY)
    return got or None


def day_close(symbol: str, day, kind: str = "cas", exchange: str = "NSE", now: datetime | None = None,
              fetch: bool = True) -> float | None:
    """The exchange's close of one stock on one day, for its daily candle: None until it is out (for a stock with
    derivatives, once the auction has matched), then the bhavcopy's (stored, or read once it is published; with
    `fetch` False only stored) or, for the day itself, the quote of that day whose last trade is the auction's or later."""
    d = _day(day)
    now = (now or datetime.now(timezone.utc)).astimezone(IST)
    try:
        if now < out_at(d, kind):
            return None
    except ValueError:
        return None
    sym = base_symbol(symbol) if exchange == "NSE" else str(symbol or "").upper()
    if exchange == "NSE" and before_ex_date(sym, d, now):
        return None                                   # a day before a split or bonus: the file's close is unadjusted
    got = None
    if exchange == "NSE":                             # the exchange's file names NSE's stocks
        got = _stored_quick(d)
        if (not got and fetch and _src.get("files") and not _was_asked("asked", d)
                and (d < now.date().isoformat() or now.hour >= PUBLISHED_AT)):
            got = closes(d, now)
    if got and got.get(sym):
        return got[sym]
    if d != now.date().isoformat():
        return None                                   # an older day is set from the exchange's file only
    q = _quote_of(symbol, exchange, now)
    if not q or not q.get("price") or str(q.get("at") or "")[:10] != d:
        return None
    try:
        at = datetime.fromisoformat(str(q["at"]))
    except ValueError:
        return None
    at = at if at.tzinfo else at.replace(tzinfo=IST)
    if at < _traded_from(d, kind):
        return None                                   # its last trade is from before the close: not the official close
    return float(q["price"])


# ---------- the exchange's own 52-week high and low (R8B-009) ----------
# The broker's daily candle can miss the day's extreme the exchange printed: INFY's candle of 3 Feb 2026 reads open
# 1,690.60 and high 1,691.40, gapping up from 1,594.90, while the exchange's high that day, its 52-week high, was 1,728.00;
# ITC's of 31 Oct 2025, the session after its results, reads high 406.55 against the exchange's 426.40. Every 52-week
# figure StratLab shows (the company page, the public pages, the screens, the 52-week alerts) is read from the candles, so
# both were off. The exchange publishes its 52-week high and low with their days each evening; the candle of that day is
# widened to them (never narrowed), so the chart, the range and everything built on the candles say the exchange's figure.
RANGE_KEY = "range52:IN"        # {"day": the report's day, "rows": {symbol: [high, its day, low, its day]}}
RANGE_SLACK = 1.25              # a report figure this far beyond the candle's is another basis (an unadjusted one): left alone


def ranges() -> dict | None:
    """The newest stored 52-week report ({"day", "rows"}), or None."""
    hit = _mem.get(("w52",))
    if hit is not None:
        return hit or None
    # speed175: every Indian company page reads this report; a request whose copy's ten minutes are over is answered from that copy while one
    # thread reads it again, and a report too large for the cache above (every NSE security: "cache: not kept, too big") is kept here, one
    # copy, instead of being read and parsed whole on every page
    held = _w52.get("value")
    # (only the copy this cache still vouches for: a cleared cache, a test's or a deploy's, is read again at once)
    if held is not None and db.in_request() and _mem.get(("w52-mark",)) == _w52.get("mark") and _w52.get("client") == _client_id():
        if time.time() < _w52.get("until", 0):
            return held or None
        with _w52_lock:
            again = not _w52.get("reading")
            _w52["reading"] = True
        if again:
            try:
                threading.Thread(target=_stored_ranges, daemon=True, name="w52").start()
            except RuntimeError:
                with _w52_lock:
                    _w52["reading"] = False
                return _stored_ranges() or None
        return held or None
    return _stored_ranges() or None


_w52_lock = threading.Lock()


def _client_id():
    """The database client's identity, so a copy read through another client (a test's world) is never served; None with none set up."""
    try:
        return id(db.sb())
    except Exception:
        return None
_w52: dict = {}            # speed175: {"value": the report as last read, "until": when it is read again, "reading": a read under way}


def _stored_ranges() -> dict:
    try:
        got = db.json_value(db.get_setting(RANGE_KEY), {})
    except Exception:
        got = None
    got = got if isinstance(got, dict) and isinstance(got.get("rows"), dict) else {}
    _mem.set(("w52",), got, 600)
    with _w52_lock:
        mark = int(_w52.get("mark") or 0) + 1
        _w52.update(value=got, until=time.time() + 600, reading=False, mark=mark, client=_client_id())
    _mem.set(("w52-mark",), mark, 6 * 3600)
    return got


def save_ranges(day, rows: dict[str, list]) -> int:
    rows = {str(k).upper(): v for k, v in (rows or {}).items() if isinstance(v, (list, tuple)) and len(v) >= 4}
    if not rows:
        return 0
    got = {"day": _day(day), "rows": rows}
    db.set_setting(RANGE_KEY, json.dumps(got, separators=(",", ":")))
    _mem.set(("w52",), got, 600)
    with _w52_lock:
        mark = int(_w52.get("mark") or 0) + 1
        _w52.update(value=got, until=time.time() + 600, mark=mark, client=_client_id())
    _mem.set(("w52-mark",), mark, 6 * 3600)
    return len(rows)


def fetch_ranges(day, now: datetime | None = None) -> dict | None:
    """The 52-week report of `day` once it is published (the evening), stored as the newest; asked again after RETRY."""
    d = _day(day)
    have = ranges()
    if have and have.get("day", "") >= d:
        return have
    files_fn = _src.get("files")
    now = (now or datetime.now(timezone.utc)).astimezone(IST)
    if not files_fn or d > now.date().isoformat() or (d == now.date().isoformat() and now.hour < PUBLISHED_AT) \
            or d < (now.date() - timedelta(days=5)).isoformat():          # only the newest report is kept
        return have
    if _was_asked("w52asked", d):
        return have
    got = _in_background("w52", d, lambda: _read_ranges(d, files_fn))
    return got if got is not None else have


def _read_ranges(d: str, files_fn) -> dict | None:
    if _was_asked("w52asked", d):
        return ranges()
    _mark_asked("w52asked", d)
    try:
        from . import exchange_days
        rows = exchange_days.week52(files_fn(), date.fromisoformat(d))
    except Exception as e:
        print("52-week report:", d, str(e)[:120])
        return ranges()
    if rows:
        save_ranges(d, rows)
    return ranges()


def report_through(report: dict | None) -> str | None:
    """The newest session a 52-week report's figures cover: the latest day any of its rows names for a high or a low (every
    session some stock makes a new 52-week high or low), never after the report's own day. The file of a day can still end on
    the session before it (LIVE12B-015), and a candle after the covered session is not the report's to correct. None for a
    report that names no day."""
    if not isinstance(report, dict) or not isinstance(report.get("rows"), dict):
        return None
    key = ("w52through", report.get("day"), len(report["rows"]))
    hit = _mem.get(key)
    if hit is not None:
        return hit or None
    days = [str(v[i] or "")[:10] for v in report["rows"].values() if isinstance(v, (list, tuple)) and len(v) >= 4 for i in (1, 3)]
    newest = max((d for d in days if len(d) == 10 and d[4] == "-"), default="")
    own = str(report.get("day") or "")[:10]
    got = min(newest, own) if newest and own else newest
    _mem.set(key, got, 600)
    return got or None


def range_row(symbol: str, report: dict | None, now: datetime | None = None) -> list | None:
    """One stock's row of a 52-week report ([high, its day, low, its day]), or None. A report of a day before a bonus or
    split went ex is on the old basis, while the broker's candles are adjusted back: its row is not used for that stock
    (the next evening's report is on the new basis). Nor is one whose high or low is of a day before a demerger: the exchange steps those
    figures its own way (VEDL's 416.10 for a day the whole company traded at 795), the candles by the one rule (demergers.py)."""
    row = ((report or {}).get("rows") or {}).get(base_symbol(symbol))
    if not row or before_ex_date(symbol, (report or {}).get("day") or "", now):
        return None
    oldest = min((str(row[i])[:10] for i in (1, 3) if len(row) > i and row[i]), default=None)
    if oldest and parted_since(symbol, oldest, now):
        return None
    return row


def widen_to_range(bars: list[dict], symbol: str, report: dict | None, now: datetime | None = None) -> list[dict]:
    """Daily candles with the exchange's 52-week high and low taken in, on the days the report gives for them."""
    row = range_row(symbol, report, now) if bars else None
    if not row:
        return bars
    hi, hi_day, lo, lo_day = row[:4]
    out = None
    for i, b in enumerate(bars):
        d = str(b.get("t") or "")[:10]
        nb = None
        if d == hi_day and hi and b.get("h") and b["h"] < hi <= b["h"] * RANGE_SLACK:
            nb = {**b, "h": float(hi)}
        if d == lo_day and lo and b.get("l") and b["l"] > lo >= b["l"] / RANGE_SLACK:
            nb = {**(nb or b), "l": float(lo)}
        if nb:
            out = out or list(bars)
            out[i] = nb
    return out if out is not None else bars


def history_close(bars: list[dict], symbol: str, kind: str = "cas", exchange: str = "NSE",
                  now: datetime | None = None) -> list[dict]:
    if exchange == "NSE" and bars:
        try:
            bars = widen_to_range(bars, symbol, ranges(), now)
        except Exception as e:                    # the candles as they are rather than none
            print("52-week report for candles:", symbol, str(e)[:120])
    return _closes_in(bars, symbol, kind, exchange, now)


def _closes_in(bars: list[dict], symbol: str, kind: str = "cas", exchange: str = "NSE",
               now: datetime | None = None) -> list[dict]:
    """history_close: a stock's daily candles with each recent day's close set to the exchange's official close (day_close): the
    bhavcopy's for the days it is stored, and the latest day's as soon as it is out. High and low widen to take the close
    in, never narrow. The candles given are never changed in place (they are the broker's cached copy)."""
    if not bars:
        return bars
    now = (now or datetime.now(timezone.utc)).astimezone(IST)
    cut = (now.date() - timedelta(days=KEEP_DAYS)).isoformat()
    out = None
    for i in range(len(bars) - 1, -1, -1):
        b = bars[i]
        d = str(b.get("t") or "")[:10]
        if not d or d < cut:
            break
        c = day_close(symbol, d, kind, exchange, now, fetch=i == len(bars) - 1)
        if c is None or (c == b.get("c") and b.get("official")) or not same_basis(c, b.get("c")):
            continue
        if out is None:
            out = list(bars)
        out[i] = {**b, "c": c, "h": max(c, b.get("h") or c), "l": min(c, b.get("l") or c), "official": True}
    return out if out is not None else bars


def waiting(day, now: datetime | None = None) -> bool:
    """Whether a day's official closes are still to come and worth waiting for: the exchange's files are read here, and
    that day's closes are neither stored nor given up on (the next morning). A job that stores numbers read from the day's
    candles reads them again once the closes are in (R11C-008: a trend scan stored at 18:57 IST matched CPPLUS on its last
    trade, 4,244.30, above the 52-week high of 4,188.90; the official close, 4,185.20, is below it)."""
    if not _src.get("files"):
        return False
    try:
        return not settled(day, now)
    except Exception:                            # can't tell: nothing to wait for
        return False


# ---------- the indices' official closes (LIVE3-025) ----------
# Breadth's NIFTY 500 "final" level was the 15:30 round's last tick (22,770.80) and its previous close a daily candle's (22,518.85),
# against the exchange's closing values 22,769.20 and 22,520.35. The exchange's daily file of every index's close
# (ind_close_all_DDMMYYYY.csv) is read once it is out, kept, and used wherever an index's close of that day is shown.
INDEX_KEY = "closes:INIDX:"         # closes:INIDX:<YYYY-MM-DD> = {INDEX NAME: close}
INDEX_FILE = "/content/indices/ind_close_all_{dmy}.csv"
INDEX_FROM = 16                     # India hour after which a day's index file is asked for


def index_closes(day, fetch: bool = False, now: datetime | None = None) -> dict[str, float] | None:
    """A day's official index closes ({"NIFTY 500": 22769.2, ...}): stored, else (with `fetch`, from a job, never a page) read from the
    exchange's file once it is out, at most once per RETRY a day. None while it isn't known."""
    d = _day(day)
    hit = _mem.get(("idx", d))
    if hit is not None:
        return hit or None
    try:
        got = db.json_value(db.get_setting(INDEX_KEY + d), {})
    except Exception:
        got = {}
    rows = {str(k): float(v) for k, v in (got or {}).items() if isinstance(v, (int, float)) and v > 0}
    if rows:
        _mem.set(("idx", d), rows, 6 * 3600)
        return rows
    files_fn = _src.get("files")
    if not fetch or not files_fn or not d:
        return None
    local = (now or datetime.now(timezone.utc)).astimezone(IST)
    if d > local.date().isoformat() or (d == local.date().isoformat() and local.hour < INDEX_FROM) or _was_asked("idx", d):
        return None
    _mark_asked("idx", d)
    try:
        from . import exchange_days
        text = files_fn().text(exchange_days.ARCHIVE + INDEX_FILE.format(dmy=exchange_days.dmy(date.fromisoformat(d))))
        rows = parse_index_closes(text or "")
    except Exception as e:
        print("official index closes:", d, str(e)[:120])
        return None
    if rows:
        db.set_setting(INDEX_KEY + d, json.dumps(rows, separators=(",", ":")))
        _mem.set(("idx", d), rows, 6 * 3600)
        try:                                   # a month of days kept: the breadth run takes its last OFFICIAL_INDEX_DAYS
            cut = (date.fromisoformat(d) - timedelta(days=31)).isoformat()
            for k, _ in db.all_settings_with_prefix(INDEX_KEY):
                if k[len(INDEX_KEY):] < cut:
                    db.delete_setting(k)
        except Exception as e:
            print("official index closes: prune:", str(e)[:120])
    return rows or None


def parse_index_closes(text: str) -> dict[str, float]:
    """{INDEX NAME: closing value} from the exchange's daily index file ("Index Name,Index Date,...,Closing Index Value,...")."""
    from . import exchange_days
    out = {}
    for r in exchange_days.rows_of(text):
        name = (r.get("Index Name") or "").strip().upper()
        try:
            v = float((r.get("Closing Index Value") or "").replace(",", ""))
        except ValueError:
            continue
        if name and v > 0:
            out[name] = round(v, 2)
    return out


def index_close(name: str, day, fetch: bool = False, now: datetime | None = None) -> float | None:
    return (index_closes(day, fetch, now) or {}).get(str(name or "").upper())


# ---------- special sessions, from the exchange's own file (LIVE8A-014) ----------
# Diwali's Muhurat trading on Sunday 8 Nov 2026 was on no calendar this server read, though the exchange published its daily file of
# index closes for that day (NIFTY 50 24,986.40, -0.18%): the 9 Nov brief measured 9 Nov against 6 Nov (+0.06% where the exchange said
# +0.23%), and the week was told as 4 sessions. A day the calendar has as shut on which that file exists held a session.
SESSION_LOOKBACK = 10               # days back a shut day is looked at
SWEPT_KEY = "closes:sessions-swept"  # the India day the last look was made: one look a day


def find_sessions(now: datetime | None = None) -> list[str]:
    """The shut days of the last SESSION_LOOKBACK days (weekends, holidays) for which the exchange published its daily file of index
    closes: each is noted as a special session (data/calendar.note_session), so a day's change, the session before a day and a week's
    count of sessions take it in. One look a day (a job's, never a page's); a day already known as a session is not asked again.
    Returns the days found."""
    from .data import calendar as tc
    local = (now or datetime.now(timezone.utc)).astimezone(IST)
    today = local.date().isoformat()
    try:
        if db.get_setting(SWEPT_KEY) == today:
            return []
        db.set_setting(SWEPT_KEY, today)
    except Exception:
        return []
    known = tc.special_days("IN")
    out = []
    for k in range(1, SESSION_LOOKBACK + 1):
        d = local.date() - timedelta(days=k)
        if tc.is_trading_day("IN", d) or d.isoformat() in known:
            continue
        if index_closes(d.isoformat(), fetch=True, now=now):
            tc.note_session("IN", d)
            out.append(d.isoformat())
    return out


# ---------- the daily check of stored closes against the official file (acc113, LIVE20-038) ----------
CLOSE_TOL = 0.0025            # a stored close more than this share from the exchange's official close is a mismatch (the official close is the
                              # volume-weighted last half hour: a few tenths of a percent from the last trade is normal; ICICI "1,650.00" was not)
CLOSE_ALERT_MIN = 5           # this many mismatches, or CLOSE_ALERT_SHARE of the stocks checked, raises the alert in Admin
CLOSE_ALERT_SHARE = 0.01


def compare_closes(day, closes: dict[str, float], official: dict[str, float] | None) -> dict:
    """{"day", "checked", "mismatched", "worst": [{"symbol", "stored", "official", "pct"}], "alert": bool, "pending": bool}: each stored close
    against the exchange's official close of that day. `pending`: the official file isn't out (or isn't stored) yet, nothing checked."""
    d = _day(day)
    if not official:
        return {"day": d, "checked": 0, "mismatched": 0, "worst": [], "alert": False, "pending": True}
    bad, checked = [], 0
    for sym, got in (closes or {}).items():
        off = official.get(str(sym).upper())
        if not isinstance(got, (int, float)) or not off or off <= 0 or got <= 0:
            continue
        checked += 1
        pct = (got / off - 1) * 100
        if abs(pct) > CLOSE_TOL * 100:
            bad.append({"symbol": str(sym).upper(), "stored": round(float(got), 2), "official": round(float(off), 2), "pct": round(pct, 2)})
    bad.sort(key=lambda r: -abs(r["pct"]))
    alert = bool(bad) and (len(bad) >= CLOSE_ALERT_MIN or len(bad) >= CLOSE_ALERT_SHARE * checked)
    return {"day": d, "checked": checked, "mismatched": len(bad), "worst": bad[:5], "alert": alert, "pending": False}


def verify_stored(day, kept: dict[str, float]) -> dict:
    """The daily check: the closes the day's run stored, against the stored official closes of that day (read without asking the exchange:
    the evening's file is read by the closes' own job, see `closes`)."""
    return compare_closes(day, kept, stored(day) or closes_of(day))


def closes_of(day) -> dict[str, float] | None:
    try:
        return globals()["closes"](day)       # (`closes` is the parameter's name above: the module's function, read here)
    except Exception:
        return None
