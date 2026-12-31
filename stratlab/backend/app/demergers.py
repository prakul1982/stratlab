"""Demergers in every price history the app reads: one rule, in one place.

The price sources adjust their history for splits and bonus issues; for a demerger some do, some don't, and some do it their own way
(RELIANCE's of 20 Jul 2023: the broker's candles keep the drop from ₹2,841.85 to ₹2,580.00, the public history has already moved most of
it). Left alone, the value that moved to the new company reads as a loss: RELIANCE's buy and hold over 2021-26 said +8.7% for about +19.7%.

The rule (`adjust`): on a demerger's ex-date the exchange finds a new price before trading starts, and that first price is the base the
day is measured from. So every candle before the ex-date is scaled by (the ex-date's first price / the close before it), which puts the
two level. It is worked out from the candles themselves, so it can't be applied twice: a source that has already stepped its history has
only the small rest of the gap left to close, a history already level is left as it is, and every source ends at the same figures.
The number of shares traded doesn't change in a demerger, so volumes are left alone; a position held over the day is counted as the same
money at the new price (`PaperActions` in corp_actions.py), as the test counts it.

A US spin-off is recorded by the US price source with the ratio it has already adjusted its own history by, and there is no such opening
price for it, so its history is scaled by that ratio only where the candles still show the drop.

Where it is applied (30 Dec 2026: Vedanta "fell" 33% over the year on every market page, from splitting itself into listed companies): `level`,
at the only two doors a price history comes in by, the broker's candles (KiteService.history) and the public price history (Yahoo.chart), so
every chart, change, 52-week range, average, scan, map and alert reads one set of prices. It looks at what is stored only. What works the rule
out itself, with its own note and its own open position (a test, a replay, a SIP test, a paper position), or needs the price paid on a day (a tax
statement), asks for the history as it was sent: `traded`. A demerger whose first price can't be read leaves no candle before it: a period
that reaches back past it has no figure, never a false fall. The same goes for a first price or a last close that a large factor would rest on and
the days beside it don't bear out (`_backed`).

Which companies, and when, is the exchange's own list, never a name written here: a whole year of it is one read, kept in the database (a
year that is over is never read again), so a group of a hundred shares costs no more than one share."""
from __future__ import annotations

import json
import math
import os
import re
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime, timedelta, timezone

from . import db

KEY = "corpact:demergers:IN"      # {"<year>": {"at": ISO time read, "rows": [demerger rows]}}
PRICES = "corpact:demergers:IN:prices"     # {"<symbol>|<ex-date>": [the close before, the day's first price], or 0: not in the exchange's file}
PRICES_DAYS, PRICES_RUN = 400, 12  # of the demergers a year's dividends can stand before; files read in one evening
FRESH = 20 * 3600                 # this year's list is read again after this long
SETTLED_DAYS = 20                 # a past year read this long after it ended is final
RETRY = 15 * 60                   # after a failed read, how long the stored list is used without asking again
FIRST_YEAR = 2012                 # no test's candles go back further
LATE_DAYS = 10                    # the first candle on or after the ex-date is this near it, or its price isn't the ex-date's
LOW, HIGH = 0.02, 1.5             # an opening gap outside this is not a demerger's but a fault in the prices
BIG = 2.0                         # a factor above this (or below its inverse) is used only when the day on each side bears its price out (`_backed`)
APART = 1.35                      # ...a close more than this many times the price it stands beside doesn't
SCHEME_FALL = 0.95                # a "scheme of arrangement" that doesn't say demerger counts as one only with a fall this big
SAME = 0.02                       # intraday candles' own gap this near the daily one's takes the daily factor
_lock = threading.Lock()
_mem: dict = {"years": None, "by": {}, "failed": 0.0, "busy": False, "down": 0.0, "cal": {}, "seen": {}, "prices": None}
_src: dict = {"fn": None}
_asis: ContextVar[bool] = ContextVar("prices_as_sent", default=False)
CAL_FOR = 600                     # seconds the calendar's own demergers (the ones just gone ex) are held in memory
SEEN_MAX = 3000                   # companies whose last look `said` remembers
DOWN_FOR = 60                     # ...and after a stored list that couldn't be read, before it is asked for again


def setup(sources_fn=None, force: bool = False) -> None:
    """Where the exchange's list comes from: `sources_fn()` gives corp_actions.Job's sources. With OFFICIAL_CLOSE_FETCH=0 (the tests)
    nothing is read unless `force`."""
    _src["fn"] = sources_fn if force or os.environ.get("OFFICIAL_CLOSE_FETCH") != "0" else None
    forget()


def forget() -> None:
    _mem.update(years=None, by={}, failed=0.0, busy=False, down=0.0, cal={}, seen={}, prices=None)


def sources() -> dict | None:
    try:
        return _src["fn"]() if _src["fn"] else None
    except Exception as e:
        print("demergers: sources:", str(e)[:120])
        return None


# ---------- which companies, and when ----------
def _years() -> dict:
    """The list as kept ({} when the database can't be read, which is not remembered)."""
    if _mem["years"] is None:
        try:
            _keep(db.json_value(db.get_setting(KEY), {}))
        except Exception as e:
            print("demergers: the stored list:", type(e).__name__, str(e)[:120])
            return {}
    return _mem["years"]


def _keep(years: dict) -> None:
    by: dict[str, list[dict]] = {}
    for y in years.values():
        for r in (y or {}).get("rows") or []:
            if isinstance(r, dict) and r.get("symbol") and r.get("ex_date"):
                by.setdefault(r["symbol"], []).append(r)
    _mem["years"], _mem["by"] = years, by


def _due(year: int, got: dict | None, today: date) -> bool:
    try:
        at = datetime.fromisoformat((got or {})["at"])
    except (KeyError, TypeError, ValueError):
        return True
    if year < today.year:
        return at.date() < date(year + 1, 1, 1) + timedelta(days=SETTLED_DAYS)
    return (datetime.now(timezone.utc) - at).total_seconds() > FRESH


def read_years(first: int, last: int, src: dict | None, today: date | None = None) -> bool:
    """The exchange's demergers of these years, read where they aren't kept yet. False when a year has never been read."""
    today = today or datetime.now(timezone.utc).date()
    want = range(max(first, FIRST_YEAR), min(last, today.year) + 1)
    feed = getattr((src or {}).get("in"), "demergers", None)
    with _lock:
        years = _years()
        due = [y for y in want if _due(y, years.get(str(y)), today)]
        if due and feed is not None and time.time() - _mem["failed"] > RETRY:
            from .corp_actions import india_rows
            fresh = dict(years)
            for y in due:
                try:
                    raw = feed(y)
                    if not isinstance(raw, list):
                        break
                    rows = [_short(r) for r in india_rows(raw) if r["kind"] == "demerger"]
                    fresh[str(y)] = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "rows": rows}
                except Exception as e:                # the list down: what is stored stands
                    print("demergers:", y, type(e).__name__, str(e)[:120])
                    _mem["failed"] = time.time()
                    break
            if fresh != years:
                _keep(fresh)
                try:
                    db.set_setting(KEY, json.dumps(fresh, separators=(",", ":")))
                except Exception as e:
                    print("demergers: not kept:", str(e)[:120])
        return all(str(y) in _years() for y in want)


def kept(symbol: str, ex: str) -> float | None:
    """The part of an Indian company's price that stayed with it when a business was split off on `ex`: that day's first price over the close before
    it, both from the exchange's daily file as kept (`read_prices`). None when they aren't kept or make no sense."""
    if _mem["prices"] is None:
        try:
            _mem["prices"] = db.json_value(db.get_setting(PRICES), {})
        except Exception as e:
            print("demergers: the stored prices:", type(e).__name__, str(e)[:120])
            return None
    got = _mem["prices"].get(f"{symbol.upper()}|{ex}")
    if not isinstance(got, list) or len(got) != 2 or not all(isinstance(x, (int, float)) and x > 0 for x in got):
        return None
    part = got[1] / got[0]
    return min(part, 1.0) if LOW <= part <= HIGH else None


def read_prices(files, today: date | None = None, most: int = PRICES_RUN) -> int:
    """The exchange's daily file of the ex-date of each demerger of the last PRICES_DAYS days that isn't kept yet, `most` a run: the close before
    and the day's first price, kept for good. A company not in it (it has another symbol now) is kept as unknown."""
    today = today or datetime.now(timezone.utc).date()
    kept("", "")
    if _mem["prices"] is None or files is None:
        return 0
    from . import exchange_days
    since_, due = (today - timedelta(days=PRICES_DAYS)).isoformat(), {}
    for s, rows in (_years() and _mem["by"] or {}).items():
        for r in rows:
            if since_ < r["ex_date"] < today.isoformat() and named(r) and f"{s.upper()}|{r['ex_date']}" not in _mem["prices"]:
                due.setdefault(r["ex_date"], []).append(s.upper())
    got = {}
    for ex in sorted(due, reverse=True)[:most]:
        try:
            text = files.text(exchange_days.CASH_BHAV.format(ymd=ex.replace("-", "")))
            if text is None:
                continue                         # not published, or not given: asked for again the next evening
            day = exchange_days.cash_rows(text)
        except Exception as e:                   # what is kept stands
            print("demergers: prices of", ex, type(e).__name__, str(e)[:120])
            break
        for s in due[ex]:
            r = day.get(s) or {}
            got[f"{s}|{ex}"] = [r["prev"], r["open"]] if r.get("prev") and r.get("open") else 0
    if got:
        fresh = {**_mem["prices"], **got}
        db.set_setting(PRICES, json.dumps(fresh, separators=(",", ":")))
        _mem["prices"] = fresh
    return len(got)


def _short(r: dict) -> dict:
    return {k: r[k] for k in ("id", "region", "symbol", "kind", "ex_date", "label", "text") if k in r}


def listed(symbol: str) -> list[dict]:
    """A company's demergers in the exchange's list as kept (no read of the exchange)."""
    _years()
    return list(_mem["by"].get(symbol.upper()) or [])


def _calendar(region: str) -> dict[str, list[dict]]:
    """The demergers and spin-offs in the stored corporate actions calendar, by company: a day's own ex-dates are there before the year's list
    is read again. Read once every CAL_FOR seconds."""
    hit = _mem["cal"].get(region)
    if hit and time.time() - hit[0] < hit[2]:
        return hit[1]
    by: dict[str, list[dict]] = {}
    keep = CAL_FOR
    try:
        from . import corp_actions
        for r in corp_actions.load_cached(region)["rows"]:
            if r.get("kind") == "demerger" and r.get("symbol") and r.get("ex_date"):
                by.setdefault(str(r["symbol"]).upper(), []).append(r)
    except Exception as e:                       # no calendar: the year's list alone
        print("demergers: calendar:", type(e).__name__, str(e)[:120])
        keep = DOWN_FOR
    _mem["cal"][region] = (time.time(), by, keep)
    return by


def known(region: str, symbol: str) -> list[dict]:
    """A company's demergers (India) or spin-offs (US) from what is stored, oldest first, one a day. Never waits for the exchange."""
    symbol = symbol.upper()
    rows: list[dict] = []
    if region == "IN" and time.time() - _mem["down"] > DOWN_FOR:
        rows = listed(symbol)
        if _mem["years"] is None:
            _mem["down"] = time.time()
    by_day = {}
    for r in rows + (_calendar(region).get(symbol) or []):
        by_day.setdefault(r["ex_date"], r)
    return [by_day[d] for d in sorted(by_day)]


def since(region: str, symbol: str, after: str, to: str) -> list[dict]:
    """The company's demergers gone ex after `after`, up to `to`."""
    return [a for a in known(region, symbol) if after < a["ex_date"] <= to]


def gone_ex(region: str, after: str, to: str) -> set[str]:
    """Every company with a demerger gone ex after `after`, up to `to` (days close to now: from the calendar and the year's list)."""
    _years() if region == "IN" else None
    names = set(_calendar(region)) | (set(_mem["by"]) if region == "IN" else set())
    return {s for s in names if since(region, s, after, to)}


def refresh_soon() -> None:
    """The list read in the background when none is kept yet, for a page that only looks (it never waits on the exchange)."""
    if _mem["busy"] or _years() or _src["fn"] is None:
        return
    _mem["busy"] = True

    def work():
        try:
            y = datetime.now(timezone.utc).year
            read_years(y - 10, y, sources())
        except Exception as e:
            print("demergers: background read:", str(e)[:120])
        finally:
            _mem["busy"] = False
    threading.Thread(target=work, daemon=True, name="demergers").start()


def share_of(inst: dict | None) -> tuple[str, str] | None:
    """(region, symbol) of the company whose demergers move an instrument's price: a stock or ETF of India or the US, and an Indian
    stock's futures (their continuous series steps with the share). None for everything else."""
    inst = inst or {}
    market = inst.get("market") or "IN"
    if market not in ("IN", "US"):
        return None
    if market == "IN" and inst.get("type") == "FUT":
        return ("IN", str(inst["name"]).upper()) if inst.get("exchange") in ("NFO", "BFO") and inst.get("name") else None
    if inst.get("fno") or inst.get("exchange") in ("NFO", "BFO", "MCX", "CDS") or inst.get("type", "EQ") not in ("EQ", "ETF"):
        return None
    sym = str(inst.get("symbol") or "").upper()
    if market == "IN":
        from .official_close import base_symbol
        sym = base_symbol(sym)
    return (market, sym) if sym else None


def actions(inst: dict | None, frm: str, to: str, fetch: bool = True) -> list[dict]:
    """The demergers of an instrument's company with an ex-date after `frm`, up to `to`."""
    who = share_of(inst)
    if who is None:
        return []
    from . import corp_actions
    try:
        rows = corp_actions.unadjusted(who[0], who[1], frm, to, sources() if fetch else None)
    except Exception as e:                       # the candles as they are rather than no test
        print("demergers of", who[1], type(e).__name__, str(e)[:120])
        return []
    seen, out = set(), []
    for r in rows:
        if r["ex_date"] > frm and r["ex_date"] not in seen:
            seen.add(r["ex_date"])
            out.append(r)
    return out


def hold(region: str, symbols) -> None:
    """Before a test of a whole group: what is stored for all of them in one read, so each company's `apply` makes none of its own."""
    from . import corp_actions
    try:
        corp_actions.hold_unadjusted(region, [w[1] for s in symbols if (w := share_of({"market": region, "type": "EQ", "symbol": s}))])
    except Exception as e:                       # each is then read by itself
        print("demergers of a group:", type(e).__name__, str(e)[:120])


# ---------- the rule ----------
def _day(b: dict) -> str:
    return str(b.get("t") or "")[:10]


def named(a: dict) -> bool:
    """Whether the exchange calls the action a demerger or spin-off outright (else a "scheme of arrangement", which may be neither)."""
    return a.get("label") != "Demerger" or bool(re.search(r"demerg|spin", str(a.get("text") or ""), re.I))


def ratio_of(a: dict) -> float | None:
    """The ratio the US price source recorded a spin-off with (1253:1000 is 1.253); None for an Indian demerger, which states none."""
    m = re.fullmatch(r"adj(\d+(?:\.\d+)?):(\d+(?:\.\d+)?)", str(a.get("sub") or ""))
    return float(m[1]) / float(m[2]) if m and float(m[2]) > 0 and float(m[1]) > 0 else None


def factor(prev: float, first: float, a: dict, day_high: float | None = None) -> float | None:
    """What the prices before the ex-date are multiplied by: 1.0 when they need nothing, None when the prices can't say."""
    if not all(isinstance(x, (int, float)) and math.isfinite(x) and x > 0 for x in (prev, first)):
        return None
    gap = first / prev
    r = ratio_of(a)
    if r is not None:                            # nearer the recorded ratio than no jump: not adjusted yet (as corp_actions.paper_bars)
        return 1 / r if r > 1.03 and abs(math.log(gap * r)) < abs(math.log(gap)) else 1.0
    if not named(a):                             # it may be a merger: only a day traded wholly below the close before it says otherwise
        return gap if gap <= SCHEME_FALL and gap >= LOW and (day_high is None or day_high < prev) else 1.0
    return gap if LOW <= gap <= HIGH else None


def _gap(bars: list[dict], ex: str) -> tuple[int, dict | None]:
    """(the index of the first candle on or after `ex`, {"prev", "first", "high"}), or (index, None) without a price for that day, or with one
    that isn't borne out. A candle in which nothing traded only carries the last price on: the first price is the first trade's."""
    i = next((k for k, b in enumerate(bars) if _day(b) >= ex), len(bars))
    if i == 0 or i == len(bars):
        return i, None
    if bars[i].get("v") == 0:
        i = next((k for k in range(i, len(bars)) if bars[k].get("v")), i)
    day = _day(bars[i])
    if (date.fromisoformat(day) - date.fromisoformat(ex)).days > LATE_DAYS:
        return i, None
    highs = []
    for b in bars[i:]:
        if _day(b) != day:
            break
        highs.append(b.get("h") or b.get("o") or 0)
    if not _backed(bars, i, len(highs), ex):
        return i, None
    return i, {"prev": bars[i - 1].get("c"), "first": bars[i].get("o"), "high": max(highs)}


def _backed(bars: list[dict], i: int, n: int, ex: str) -> bool:
    """Whether a large gap at candle `i` (the first of `n` that day) is between two real prices: the close before it is of the days just before, and
    in keeping with the one before that; the first price is inside its own candle, and in keeping with that day's close. A stray print, a stale
    close or a source that has stepped its last candle alone fails, and the history then begins on the ex-date (BHAGYANGR, 8 Oct 2026: 454.55 to
    39.00, 11.7 times, is in the exchange's own file; one wrong price there would have multiplied every year before it)."""
    ok = lambda x: isinstance(x, (int, float)) and math.isfinite(x) and x > 0                          # noqa: E731
    near = lambda a, b: ok(a) and ok(b) and 1 / APART <= a / b <= APART                                 # noqa: E731
    was, b = bars[i - 1], bars[i]
    prev, first = was.get("c"), b.get("o")
    if not (ok(prev) and ok(first)):
        return False
    if 1 / BIG <= first / prev <= BIG:
        return True
    lo, hi = b.get("l"), b.get("h")
    return ((date.fromisoformat(ex) - date.fromisoformat(_day(was))).days <= LATE_DAYS
            and (i < 2 or near(prev, bars[i - 2].get("c")))
            and (not ok(lo) or first >= lo * 0.995) and (not ok(hi) or first <= hi * 1.005)
            and near(bars[i + n - 1].get("c"), first))


def adjust(bars: list[dict], acts: list[dict], daily=None) -> tuple[list[dict], list[dict]]:
    """(the candles with each demerger's gap closed, one row for each demerger with candles on both sides of it). The candles given are
    not changed. A row is {"id", "symbol", "ex_date", "named", "state", "factor"}: "adjusted", "level" (nothing needed changing) or "unread" (that
    day's first price isn't in the candles or makes no sense: they are left as they were). `daily()`: the instrument's daily candles, for
    an intraday test, so that it uses the daily test's factor."""
    if not bars or not acts:
        return bars, []
    steps, rows, day_bars = [], [], None
    for a in acts:
        i, g = _gap(bars, a["ex_date"])
        if i == 0 or i == len(bars):
            continue                             # no candle on one side of it: it isn't in this history
        f = factor(g["prev"], g["first"], a, g["high"]) if g else None
        if f is not None and f != 1.0 and daily is not None and ratio_of(a) is None:
            try:
                day_bars = day_bars if day_bars is not None else (daily() or [])
                _, dg = _gap(day_bars, a["ex_date"])
                df = factor(dg["prev"], dg["first"], a, dg["high"]) if dg else None
            except Exception as e:               # its own gap then
                print("demerger: daily candles:", str(e)[:120])
                day_bars, df = [], None
            if df and abs(math.log(df / f)) <= SAME:
                f = df
        if f is not None and abs(f - 1) < 1e-9:
            f = 1.0                              # level already, but for the last digit of an earlier scaling
        if f is not None and f != 1.0:
            steps.append((i, f))
        if f == 1.0 and not named(a):
            continue                             # a scheme of arrangement that moved no price: nothing to say
        rows.append({"id": a.get("id"), "symbol": a.get("symbol"), "ex_date": a["ex_date"], "named": named(a),
                     "state": "unread" if f is None else "level" if f == 1.0 else "adjusted", "factor": round(f, 6) if f else None})
    if not steps:
        return bars, rows
    out = list(bars)
    for k in range(max(i for i, _ in steps)):
        f = math.prod(x for i, x in steps if k < i)
        b = bars[k]
        out[k] = {**b, **{x: b[x] * f for x in ("o", "h", "l", "c") if isinstance(b.get(x), (int, float))}}
    return out, rows


def apply(inst: dict | None, bars: list[dict], daily=None, fetch: bool = True) -> tuple[list[dict], list[dict]]:
    """`adjust` for an instrument's candles, with its company's demergers looked up: what everything that loads past prices to test or
    trade on calls."""
    if not bars or share_of(inst) is None:
        return bars, []
    return adjust(bars, actions(inst, _day(bars[0]), _day(bars[-1]), fetch), daily)


@contextmanager
def _as_sent():
    was = _asis.set(True)
    try:
        yield
    finally:
        _asis.reset(was)


def traded(read, *a, **k):
    """`read(...)` with the price history as its source sends it, for what works the rule out itself or needs the price paid on a day."""
    with _as_sent():
        return read(*a, **k)


def level(region: str | None, symbol: str | None, bars: list[dict], extra: list[dict] | None = None) -> list[dict]:
    """A company's candles with every demerger inside them set level, by the stored list (and `extra`: the spin-offs the history itself
    records). The very list given when there is nothing to do, which is nearly always. Of a demerger whose first price can't be read, the
    candles before it are left out."""
    if not bars or not symbol or region not in ("IN", "US") or _asis.get():
        return bars
    first, last = _day(bars[0]), _day(bars[-1])
    acts = {a["ex_date"]: a for a in extra or []}
    acts.update({a["ex_date"]: a for a in known(region, symbol)})
    acts = [acts[d] for d in sorted(acts) if first < d <= last]
    if not acts:
        return bars
    out, rows = adjust(bars, acts)
    if len(_mem["seen"]) > SEEN_MAX:
        _mem["seen"].clear()
    _mem["seen"][(region, symbol.upper())] = {**_mem["seen"].get((region, symbol.upper()), {}), **{r["ex_date"]: (r["state"], ratio_of(a) is not None)
                                             for r in rows for a in acts if a["ex_date"] == r["ex_date"]}}
    cut = max((r["ex_date"] for r in rows if r["state"] == "unread"), default=None)
    if not cut:
        return out
    left = [b for b in out if _day(b) >= cut]
    return left[next((k for k, b in enumerate(left) if b.get("v")), 0):]      # nor a candle that only carries the old price on


def cut_from(region: str, symbol: str | None, bars: list[dict] | None) -> str | None:
    """The ex-date a history was cut at by `level`, its first price unread: such a history isn't a new listing's. None otherwise."""
    if not bars or not symbol:
        return None
    seen = _mem["seen"].get((region, str(symbol).upper())) or {}
    return max((ex for ex, (state, _us) in seen.items() if state == "unread" and ex <= _day(bars[0])), default=None)


def level_prev(region: str, symbol: str, day: str, prev: float | None, first: float | None) -> float | None:
    """The close a day's change is measured from. On a demerger's own ex-date it is that day's first price, as the exchange has it; None while
    there is no first price yet."""
    if not prev or _asis.get():
        return prev
    a = next((a for a in known(region, symbol) if a["ex_date"] == str(day)[:10]), None)
    if a is None or not named(a) or ratio_of(a) is not None:
        return prev
    f = factor(prev, first, a)
    return prev * f if f else None


def position_factor(bars: list[dict], a: dict) -> float | None:
    """What an open position's prices are divided by (and its shares multiplied by) for a demerger, from daily candles on both sides of the
    ex-date; None while that day's first price isn't in them."""
    if ratio_of(a):
        return ratio_of(a)
    _, g = _gap(bars, a["ex_date"])
    f = factor(g["prev"], g["first"], a) if g else None
    return 1 / f if f else None


def dividends(divs: list | None, rows: list[dict]) -> list | None:
    """Stored dividends [(ex-date, per share)] in the adjusted prices: one paid before a demerger was on the whole company's share."""
    done = [(r["ex_date"], r["factor"]) for r in rows or [] if r["state"] == "adjusted"]
    if not divs or not done:
        return divs
    return [(d, a * math.prod(f for ex, f in done if str(d)[:10] < ex)) for d, a in divs]


# ---------- the words ----------
SHOWN = 4          # companies named in one line


def _names(rows: list[dict]) -> str:
    def when(iso):
        d = date.fromisoformat(iso)
        return f"{d.day} {d:%b %Y}"
    got = [f"{r['symbol']} ({when(r['ex_date'])})" for r in rows]
    if len(got) > SHOWN:
        return ", ".join(got[:SHOWN]) + f" and {len(got) - SHOWN} more"
    return got[0] if len(got) == 1 else ", ".join(got[:-1]) + " and " + got[-1]


def note(rows: list[dict] | None, start: str = "", where: str = "here or in buy and hold") -> dict | None:
    """What the page says beside the headline, for the demergers inside the test: {"tone": "info" | "warn", "text"}; None without one.
    `where`: what would otherwise have carried the loss."""
    rows = sorted((r for r in rows or [] if r["ex_date"] > start), key=lambda r: r["ex_date"])
    done, unread, level = ([r for r in rows if r["state"] == s] for s in ("adjusted", "unread", "level"))
    bits = []
    if unread:
        bits.append(f"Not adjusted for a demerger: {_names(unread)}. That day's first price couldn't be read, so the drop when a business "
                    f"was split off may count as a loss {where}.")
    if done:
        bits.append(f"Adjusted for a demerger: {_names(done)}. Earlier prices are set level with that day's first price, so the business "
                    f"split off isn't counted as a loss {where}.")
    if level:
        bits.append(f"A business was split off in this period: {_names(level)}. The prices already allow for it.")
    return {"tone": "warn" if unread else "info", "text": " ".join(bits)} if bits else None


def _on(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%b %Y}"


def said(region: str, symbol: str, first: str, last: str) -> str | None:
    """What a company's page says beside its prices of `first` to `last`, as `level` last found them; None without a demerger."""
    seen = _mem["seen"].get((region, str(symbol or "").upper())) or {}
    of = lambda state, us: [_on(ex) for ex in sorted(seen) if seen[ex] == (state, us) and str(first)[:10] < ex <= str(last)[:10]]      # noqa: E731
    many = lambda got: got[0] if len(got) == 1 else ", ".join(got[:-1]) + " and " + got[-1]      # noqa: E731
    bits = []
    # a history cut at a demerger begins on its ex-date
    if cut := [_on(ex) for ex in sorted(seen) if seen[ex][0] == "unread" and str(first)[:10] <= ex <= str(last)[:10]][-1:]:
        bits.append(f"Prices before {cut[0]} aren't shown: a business was split off that day, and that day's first price couldn't be read.")
    if done := of("adjusted", False):
        bits.append(f"A business was split off on {many(done)}. Earlier prices are set level with that day's first price, so it isn't counted as a fall.")
    if same := of("level", False):
        bits.append(f"A business was split off on {many(same)}. The prices already allow for it.")
    if us := sorted(of("adjusted", True) + of("level", True)):
        bits.append(f"The prices allow for a spin-off, or a large payment to shareholders, on {many(us)}.")
    return " ".join(bits) or None


def refresh_for_run(region: str) -> None:
    """Before the evening's read of a whole market: the exchange's list of the last ten years, each read once and kept, and this year's."""
    if region != "IN" or _src["fn"] is None:
        return
    try:
        y = datetime.now(timezone.utc).year
        read_years(y - 10, y, sources())
        from . import official_close
        files = official_close._src.get("files")
        read_prices(files() if files else None)
    except Exception as e:                       # what is stored stands
        print("demergers: before the run:", str(e)[:120])


def saved_note(e: dict) -> dict | None:
    """The same for a result as it was saved: its own note, or, for one run before StratLab adjusted for demergers, a warning when the
    exchange's list has one inside it. Its figures stay as they were. `e`: an experiment, a library entry or a shared verdict."""
    if "demerger_note" in e:
        return e["demerger_note"]
    inst, group, rng = e.get("instrument") or {}, e.get("group") or {}, e.get("range") or {}
    market = inst.get("market") or group.get("market") or e.get("market")
    frm, to = str(rng.get("from") or "")[:10], str(rng.get("to") or "")[:10]
    if market != "IN" or not frm or not to:      # the US price source adjusts its own history for a spin-off
        return None
    members = [m for m in group.get("members") or [] if isinstance(m, dict) and m.get("symbol")]
    refresh_soon()
    hit = []
    for m in members or [inst]:
        who = share_of({"market": "IN", "symbol": m.get("symbol"), "name": m.get("name"), "type": m.get("type") or "EQ",
                        "fno": m.get("fno"), "exchange": m.get("exchange")})
        hit += [r for r in (listed(who[1]) if who else []) if named(r) and frm < r["ex_date"] <= to]
    if not hit:
        return None
    return {"tone": "warn", "text": f"Run before StratLab adjusted for demergers: {_names(sorted(hit, key=lambda r: r['ex_date']))}. The drop "
                                    "when a business was split off may count as a loss here or in buy and hold. Run it again for adjusted figures."}


def with_note(e: dict) -> dict:
    """A saved result with its note, for a page. A fault here never costs the page."""
    try:
        return {**e, "demerger_note": saved_note(e)}
    except Exception as ex:
        print("demerger note:", type(ex).__name__, str(ex)[:120])
        return {**e, "demerger_note": None}
