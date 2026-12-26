"""Derivatives positioning: who holds what in index futures and options, and what the option chains show.

Three kinds of facts, each with its date:
- Participant-wise open interest and volume: the exchange's daily files of contracts held (and traded) long and short
  by clients, DIIs, FIIs and proprietary traders in index and stock futures and options, published each evening
  (fao_participant_oi_DDMMYYYY.csv and fao_participant_vol_DDMMYYYY.csv).
- FII/FPI and DII buying and selling in the cash market: the exchange's provisional numbers for the day, in ₹ crore.
- Option-chain facts for the index options: the put-call ratio by open interest and by volume, the max-pain strike,
  open interest and its change by strike, the strikes with the most call and put open interest, and the at-the-money
  implied volatility with its percentile and rank over StratLab's own recorded chains.

Facts and arithmetic only: nothing here reads a number as a signal, or says what anyone should do with it.

A job reads the exchange's files after they are published (from 18:40 India time, retried until 21:30), keeps a
history by day and fills in the past from the exchange's archives, a few files at a time and politely paced; at other
times it catches up on whatever an evening run missed (a restart, a server started on a weekend). The
option-chain history comes from the recorded option chains (options/recorder.py), one summary per day."""
import csv
import io
import json
import math
import re
import threading
import time
from datetime import date, datetime, time as dtime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

from . import db, memguard
from .intel import nse_archive
from .intel.net import SourceError, TTLCache, num
from .data.expiries import cycle as expiry_cycle, fits as expiry_fits
from .newsletter import job as news_job
from .options.greeks import black76, implied_vol, struck_at, years_to  # noqa: F401  (Black's formula lives with the Greeks)

IST = ZoneInfo("Asia/Kolkata")
UNDERLYINGS = (("NFO", "NIFTY"), ("NFO", "BANKNIFTY"), ("NFO", "FINNIFTY"), ("NFO", "MIDCPNIFTY"), ("BFO", "SENSEX"))
NAMES = {n: ex for ex, n in UNDERLYINGS}
# the exchange's "Pro" (brokers trading their own money) is named "Prop desks": "Pro" sat beside the account's Pro plan (DC-006)
PARTICIPANTS = (("client", "Client"), ("dii", "DII"), ("fii", "FII"), ("pro", "Prop desks"))
# the exchange's column names (lower case, spaces collapsed) -> our keys
COLUMNS = {
    "future index long": "fut_idx_long", "future index short": "fut_idx_short",
    "future stock long": "fut_stk_long", "future stock short": "fut_stk_short",
    "option index call long": "opt_idx_call_long", "option index put long": "opt_idx_put_long",
    "option index call short": "opt_idx_call_short", "option index put short": "opt_idx_put_short",
    "option stock call long": "opt_stk_call_long", "option stock put long": "opt_stk_put_long",
    "option stock call short": "opt_stk_call_short", "option stock put short": "opt_stk_put_short",
    "total long contracts": "total_long", "total short contracts": "total_short",
}
KINDS = ("oi", "vol")
# each file at its address on the archive; every archive host is asked in turn (nse_archive, fix98), so the older host the exchange
# still answers on is no longer listed as an address of its own
FILE_URLS = ("https://nsearchives.nseindia.com/content/nsccl/fao_participant_{kind}_{d}.csv",)
CASH_PATHS = ("/api/fiidiiTradeReact", "/api/fiidiiTradeNse")
CASH_PAGE = "https://www.nseindia.com/reports/fii-dii"
PUBLISH_FROM, PUBLISH_UNTIL = "18:40", "21:30"     # the job's window, India time: the files usually land 18:30-20:00
RETRY_MINUTES = 20
BACKFILL_DAYS = 1830         # how far back the archives are read on a new server: five years (O3; the participant files go back to 2019), about 1.5 MB
BACKFILL_STEP = 25           # days of archive files read per run, so one run never hammers the exchange
MISS_RUN = 5                 # trading days in a row the archive hasn't got: it's refusing, not missing them
CATCH_UP_DAYS = 10           # recent days whose files the catch-up looks for when the evening run missed them
CATCH_UP_TRIES = 3           # times the catch-up asks for a recent day's file before it takes the day as not there
PACE = 1.5                   # seconds between two archive files
KEEP_CHAIN_DAYS = 400        # daily option-chain summaries kept per index
AROUND_LIVE = 40             # strikes each side of the money read for today's chain
NEAR = 15                    # strikes each side of the money the recorder keeps: the history's window
IV_MIN_DAYS = 20             # recorded days needed before the IV percentile and rank mean anything
RANGES = {"3m": 92, "6m": 183, "1y": 366, "all": 3660}
STATE_KEY = "pos:state"
SOURCE = "the exchange's daily participant-wise open interest and volume files, its provisional FII/DII cash market " \
         "numbers, and StratLab's own recordings of the option chains"
NOTE = ("Exchange data as published, and arithmetic on recorded option chains. These numbers describe positions that "
        "were open; they say nothing about what anyone will do next.")
_cache = TTLCache(max_items=200, max_bytes=32 * 1024 * 1024)      # a value may be a quarter of it: a year of one family is 5.3 MB by December
_lock = threading.Lock()


def ist_now() -> datetime:
    return datetime.now(IST)


# ---------- reading the exchange's files ----------
def _key(h) -> str:
    return re.sub(r"\s+", " ", str(h or "").replace("\t", " ")).strip().lower()


def _int(v) -> int | None:
    n = num(v)
    return int(round(n)) if n is not None else None


def _who(v) -> str | None:
    s = _key(v)
    if s in ("client", "clients"):
        return "client"
    if s.startswith("dii"):
        return "dii"
    if s.startswith(("fii", "fpi")):
        return "fii"
    if s.startswith("pro"):
        return "pro"
    if s.startswith("total"):
        return "total"
    return None


def _title_day(text: str) -> str | None:
    """The date in a file's title line: "... as on Oct 03, 2026" or "as on 03-Oct-2026"."""
    for pat, fmt in ((r"([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2}),?\s*(\d{4})", "%b %d %Y"), (r"(\d{1,2})-([A-Za-z]{3})-(\d{4})", "%d %b %Y")):
        m = re.search(pat, text)
        if m:
            try:
                return datetime.strptime(" ".join(m.groups()).title(), fmt).date().isoformat()
            except ValueError:
                continue
    return None


def participant_rows(text: str) -> dict:
    """One participant-wise file (open interest or volume): {"as_of": ISO day from its title or None, "rows":
    {"client"|"dii"|"fii"|"pro"|"total": {fut_idx_long: contracts, ...}}}. A page instead of the file, or a file
    without the four participants, is an error."""
    text = str(text or "").replace("\x00", "").lstrip("﻿")
    if not text.strip() or "<html" in text[:500].lower():
        raise ValueError("not a participant file")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    head = next((i for i, ln in enumerate(lines) if "client type" in ln.lower()), None)
    if head is None:
        raise ValueError("no header row")
    title = " ".join(lines[:head])
    reader = csv.reader(io.StringIO("\n".join(lines[head:])))
    cols = [COLUMNS.get(_key(h).strip('"')) for h in next(reader)]
    rows = {}
    for r in reader:
        who = _who(r[0] if r else "")
        if not who:
            continue
        rows[who] = {c: _int(v) for c, v in zip(cols, r) if c}
    if not all(p in rows for p, _ in PARTICIPANTS) or not any(rows["fii"].values()):
        raise ValueError("the four participants aren't all there")
    return {"as_of": _title_day(title), "rows": rows}


def cash_rows(data) -> dict:
    """The provisional cash-market numbers: {"as_of": ISO day, "fii": {"buy", "sell", "net"}, "dii": {...}} in ₹ crore."""
    rows = data.get("data") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise ValueError("not a list")
    out: dict = {"as_of": None}
    for r in rows:
        if not isinstance(r, dict):
            continue
        cat = str(r.get("category") or "").upper()
        who = "fii" if ("FII" in cat or "FPI" in cat) else "dii" if "DII" in cat else None
        if not who:
            continue
        buy, sell, net = num(r.get("buyValue")), num(r.get("sellValue")), num(r.get("netValue"))
        if net is None and buy is not None and sell is not None:
            net = buy - sell
        out[who] = {"buy": buy, "sell": sell, "net": round(net, 2) if net is not None else None}
        try:
            out["as_of"] = datetime.strptime(str(r.get("date") or "").strip().title(), "%d-%b-%Y").date().isoformat()
        except ValueError:
            pass
    if "fii" not in out or "dii" not in out or not out["as_of"]:
        raise ValueError("FII and DII rows with a date weren't there")
    return out


class Feed:
    """The exchange's files and the cash numbers, through the exchange client (its cookies, browser headers and
    rate limit), with a breaker of its own: three outages in a row and it rests a minute. A file that isn't at any
    of its addresses (404) isn't an outage: it's not published yet, or the archive doesn't have that day."""
    name = "the exchange"

    def __init__(self, nse, sleep=time.sleep):
        self.nse, self.sleep = nse, sleep
        self._fails, self._down = 0, 0.0

    def _outage(self):
        self._fails += 1
        if self._fails >= 3:
            self._fails, self._down = 0, time.time() + 60

    def _text(self, url: str) -> str | None:
        """One file's text; None when it isn't there (404, or a page instead of the file)."""
        r = self._response(url)
        return r.text if r is not None else None

    def raw(self, url: str) -> bytes | None:
        """One file's bytes (a zip or a gzip as published); None when it isn't there. The per-stock desks
        (exchange_days.py) read the exchange's daily files through this, with the same cookies, retry and breaker."""
        r = self._response(url)
        return r.content if r is not None else None

    def _response(self, url: str):
        if time.time() < self._down:
            raise SourceError(self.name, "The exchange's files aren't answering right now. Try again in a minute.", busy=True)
        try:
            self.nse._prime()                        # the archive host checks for the cookies the website hands out
        except SourceError:
            pass
        for attempt in range(2):
            try:
                r = nse_archive.get(self.nse.http, url, headers={"Accept": "text/csv,text/plain,*/*", "Referer": "https://www.nseindia.com/"})
            except httpx.HTTPError as e:
                self._outage()
                raise SourceError(self.name, f"Couldn't reach the exchange's files ({e.__class__.__name__}).", busy=True) from None
            if r.status_code in (401, 403, 429) and attempt == 0:
                self.sleep(2.0)
                try:
                    self.nse._prime(force=True)
                except SourceError:
                    pass
                continue
            break
        if r.status_code == 404:
            self._fails = 0
            return None
        if r.status_code == 429 or r.status_code >= 500 or r.status_code in (401, 403):
            self._outage()
            raise SourceError(self.name, f"The exchange's file was refused ({r.status_code}).", busy=True)
        if r.status_code >= 400:
            raise SourceError(self.name, f"The exchange's file was refused ({r.status_code}).")
        self._fails = 0
        if b"<html" in r.content[:500].lower():
            return None
        return r

    def participants(self, kind: str, day: date) -> dict | None:
        """A day's participant-wise file, parsed; None when it isn't published (or archived)."""
        shape = False
        for url in FILE_URLS:
            text = self._text(url.format(kind=kind, d=day.strftime("%d%m%Y")))
            if text is None:
                continue
            try:
                got = participant_rows(text)
            except ValueError:
                shape = True
                continue
            if got["as_of"] and got["as_of"] != day.isoformat():
                continue                                # another day's file under this name
            got["as_of"] = day.isoformat()
            return got
        if shape:
            raise SourceError(self.name, "The exchange's participant-wise file wasn't in the expected shape.")
        return None

    def cash(self) -> dict:
        """Today's provisional FII/DII cash-market numbers (the exchange keeps only the latest day)."""
        last = None
        for path in CASH_PATHS:
            try:
                return cash_rows(self.nse._get(path, {}, referer=CASH_PAGE, circuit="positioning"))
            except SourceError as e:
                last = e
                if e.busy:
                    raise
            except (ValueError, TypeError, AttributeError):
                last = SourceError(self.name, "The exchange's FII/DII numbers weren't in the expected shape.")
        raise last or SourceError(self.name, "The exchange's FII/DII numbers weren't there.")


# ---------- storage ----------
def _year_key(prefix: str, year: int) -> str:
    return f"pos:{prefix}:{year}"


def _load(key: str, default):
    hit = _cache.get(("k", key))
    if hit is not None:
        return hit
    try:
        v = db.json_value(db.get_setting(key), default)
    except Exception:
        return default
    _cache.set(("k", key), v, 300)
    return v


def _save(key: str, value):
    db.set_setting(key, json.dumps(value, separators=(",", ":")))
    _cache.set(("k", key), value, 300)


def _by_day(prefix: str, years: list[int]) -> dict:
    out = {}
    for y in years:
        out.update(_load(_year_key(prefix, y), {}))
    return out


def store_day(prefix: str, day: str, value: dict):
    """Keep one day's numbers under its year (pos:part:2026, pos:cash:2026)."""
    key = _year_key(prefix, int(day[:4]))
    with _lock:
        cur = db.json_value(db.get_setting(key), {})
        cur[day] = value
        _save(key, dict(sorted(cur.items())))


def history(prefix: str, since: str | None = None) -> list[tuple[str, dict]]:
    """Every stored day from `since` (ISO) on, oldest first."""
    today = ist_now().date()
    first = int(since[:4]) if since else today.year - 10
    years = [y for y in range(max(first, 2000), today.year + 1)]
    rows = _by_day(prefix, years)
    return sorted((d, v) for d, v in rows.items() if isinstance(v, dict) and (not since or d >= since))


def latest(prefix: str, before: str | None = None, need: str | None = None) -> tuple[str, dict] | None:
    """The newest stored day (before `before`, with the part `need` when given)."""
    today = ist_now().date()
    for y in range(today.year, today.year - 3, -1):
        rows = _load(_year_key(prefix, y), {})
        for d in sorted(rows, reverse=True):
            if (before is None or d < before) and isinstance(rows[d], dict) and (need is None or rows[d].get(need)):
                return d, rows[d]
    return None


def state() -> dict:
    return _load(STATE_KEY, {})


def _set_state(**parts):
    with _lock:
        st = db.json_value(db.get_setting(STATE_KEY), {})
        st.update(parts)
        _save(STATE_KEY, st)


def clear_cache():
    _cache.clear()
    _last_live.clear()


# ---------- the maths ----------
# a recorded chain row: [strike, ce bid, ce ask, ce ltp, ce oi, pe bid, pe ask, pe ltp, pe oi, ce volume, pe volume]
def _at(r, i):
    v = r[i] if len(r) > i else None
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def near(rows: list[list], spot: float | None, each_side: int = NEAR) -> list[list]:
    """The strikes within `each_side` steps of the one nearest the spot: the recorder's window."""
    rows = sorted((r for r in rows if r and _at(r, 0) is not None), key=lambda r: r[0])
    if not rows or spot is None:
        return rows
    i = min(range(len(rows)), key=lambda k: abs(rows[k][0] - spot))
    return rows[max(0, i - each_side): i + each_side + 1]


def pcr(rows: list[list]) -> dict:
    """The put-call ratio: total put open interest over total call open interest, and the same for the day's volume.
    None when the calls have none (or the chain has no volume, as older recordings don't)."""
    def ratio(ci, pi):
        calls = sum(_at(r, ci) or 0 for r in rows)
        puts = sum(_at(r, pi) or 0 for r in rows)
        have = any(_at(r, ci) is not None or _at(r, pi) is not None for r in rows)
        return (round(puts / calls, 3) if calls > 0 and have else None), calls, puts
    oi, coi, poi = ratio(4, 8)
    vol, cv, pv = ratio(9, 10)
    return {"oi": oi, "vol": vol, "call_oi": coi, "put_oi": poi, "call_vol": cv if vol is not None else None,
            "put_vol": pv if vol is not None else None}


def max_pain(rows: list[list]) -> float | None:
    """The strike at which the options open now would be worth the least in total at expiry: for each strike S, every
    call's open interest times max(0, S − its strike) plus every put's times max(0, its strike − S). The lowest
    strike wins a tie. None without open interest."""
    pts = [(r[0], _at(r, 4) or 0, _at(r, 8) or 0) for r in rows if _at(r, 0) is not None]
    if not pts or not any(c or p for _, c, p in pts):
        return None
    best = None
    for s, _, _ in sorted(pts):
        pay = sum(c * max(0.0, s - k) + p * max(0.0, k - s) for k, c, p in pts)
        if best is None or pay < best[1] - 1e-9:
            best = (s, pay)
    return best[0]


def top_strikes(rows: list[list]) -> dict:
    """The strikes with the most call and the most put open interest."""
    def top(i):
        have = [(r[0], _at(r, i)) for r in rows if _at(r, i)]
        if not have:
            return None
        k, v = max(have, key=lambda x: (x[1], -x[0]))
        return {"strike": k, "oi": v}
    return {"call": top(4), "put": top(8)}


def _price(bid, ask, ltp):
    if bid and ask and ask >= bid > 0:
        return (bid + ask) / 2
    return ltp if ltp and ltp > 0 else None


def atm_iv(rows: list[list], spot: float | None, expiry: str, at: datetime) -> dict | None:
    """The at-the-money implied volatility in percent: at the strike nearest the spot, the forward from put-call parity
    (strike + call − put), then the call's and the put's implied volatility from Black's formula with no interest
    rate, averaged. Prices are the bid-ask middle, else the last trade. None when the prices can't give one."""
    if spot is None or not rows:
        return None
    t = years_to(expiry, struck_at(at))       # a chain read after the close is timed from the close (R54-001)
    if t <= 0:
        return None
    r = min((r for r in rows if _at(r, 0) is not None), key=lambda r: abs(r[0] - spot), default=None)
    if r is None:
        return None
    k = r[0]
    c, p = _price(_at(r, 1), _at(r, 2), _at(r, 3)), _price(_at(r, 5), _at(r, 6), _at(r, 7))
    f = k + c - p if c is not None and p is not None else spot
    if f <= 0:
        return None
    ivs = [v for v in (implied_vol(c, f, k, t, "CE") if c else None, implied_vol(p, f, k, t, "PE") if p else None) if v]
    if not ivs:
        return None
    return {"iv": round(100 * sum(ivs) / len(ivs), 2), "strike": k, "forward": round(f, 2), "days": round(t * 365, 2)}


def iv_stats(today: float | None, past: list[float]) -> dict:
    """Where today's IV sits among the recorded days': the percentile (the share of days with a lower IV) and the
    rank ((today − lowest) / (highest − lowest)), both 0-100. Empty until IV_MIN_DAYS days are recorded."""
    past = [v for v in past if isinstance(v, (int, float)) and math.isfinite(v)]
    out = {"days": len(past), "need": IV_MIN_DAYS, "percentile": None, "rank": None, "low": None, "high": None}
    if today is None or len(past) < IV_MIN_DAYS:
        return out
    lo, hi = min(past), max(past)
    out.update(percentile=round(100 * sum(1 for v in past if v < today) / len(past), 1),
               rank=round(100 * (today - lo) / (hi - lo), 1) if hi > lo else None, low=lo, high=hi)
    if out["rank"] is not None:
        out["rank"] = max(0.0, min(100.0, out["rank"]))
    return out


def chain_stats(rows: list[list], spot: float | None, expiry: str, at: datetime) -> dict:
    """Every fact the page and the daily summary keep for one chain. The headline PCR and max pain are over the recorder's
    window (NEAR strikes either side of the money), so a live chain of 61-81 strikes and the history's recordings of 31
    give one figure for one chain; the top strikes are over every strike read."""
    win = near(rows, spot)
    iv = atm_iv(rows, spot, expiry, at)
    return {"expiry": expiry, "spot": spot, "pcr": pcr(rows), "pcr_near": pcr(win)["oi"], "pcr_near_vol": pcr(win)["vol"],
            "max_pain": max_pain(win), "top": top_strikes(rows), "atm_iv": iv["iv"] if iv else None,
            "atm": iv["strike"] if iv else None}


# ---------- participant views ----------
def _net(row: dict, a: str, b: str):
    x, y = row.get(a), row.get(b)
    return x - y if isinstance(x, int) and isinstance(y, int) else None


# the long/short pairs in the file: (segment, long column, short column)
SEGMENTS = (("fut_idx", "fut_idx_long", "fut_idx_short"), ("fut_stk", "fut_stk_long", "fut_stk_short"),
            ("opt_idx_call", "opt_idx_call_long", "opt_idx_call_short"), ("opt_idx_put", "opt_idx_put_long", "opt_idx_put_short"),
            ("opt_stk_call", "opt_stk_call_long", "opt_stk_call_short"), ("opt_stk_put", "opt_stk_put_long", "opt_stk_put_short"))


def shares(row: dict, a: str, b: str) -> tuple[float | None, float | None]:
    """The long and the short side's share of long + short, in percent (one decimal, adding up to 100); None, None
    when either side is missing or both are zero."""
    lo, sh = row.get(a), row.get(b)
    if not isinstance(lo, int) or not isinstance(sh, int) or lo < 0 or sh < 0 or lo + sh <= 0:
        return None, None
    long_pct = round(100 * lo / (lo + sh), 1)
    return long_pct, round(100 - long_pct, 1)


def long_share(row: dict, a: str, b: str) -> float | None:
    """The long side's share of long + short in percent, unrounded (for a change between two days: LIVE18B-005)."""
    lo, sh = row.get(a), row.get(b)
    if not isinstance(lo, int) or not isinstance(sh, int) or lo < 0 or sh < 0 or lo + sh <= 0:
        return None
    return 100 * lo / (lo + sh)


def participant_view(rows: dict, prev: dict | None) -> list[dict]:
    """Each participant's index and stock futures and options: long, short and net, each side's share of long +
    short, with the change from the day before."""
    out = []
    for p, label in (*PARTICIPANTS, ("total", "Total")):
        r = rows.get(p) or {}
        if not r:
            continue
        q = (prev or {}).get(p) or {}
        item = {"id": p, "label": label}
        for k in COLUMNS.values():
            item[k] = r.get(k)
            if q and isinstance(r.get(k), int) and isinstance(q.get(k), int):
                item[k + "_chg"] = r[k] - q[k]
        for seg, a, b in SEGMENTS:
            name = seg + "_net"
            item[name] = _net(r, a, b)
            was = _net(q, a, b) if q else None
            if item[name] is not None and was is not None:
                item[name + "_chg"] = item[name] - was
            item[seg + "_long_pct"], item[seg + "_short_pct"] = shares(r, a, b)
            # the change from the two days' unrounded shares, then rounded (LIVE18B-005: 34.15% − 32.45% read "+1.6 pts" from the rounded
            # 34.1 and 32.5; the files give +1.70)
            now_pct, was_pct = long_share(r, a, b), long_share(q, a, b) if q else None
            if now_pct is not None and was_pct is not None:
                item[seg + "_long_pct_chg"] = round(now_pct - was_pct, 1)
        out.append(item)
    return out


def expected_day(now: datetime) -> date | None:
    """The latest trading day whose files should be out by `now`: today from 18:30, else the trading day before."""
    from .data.calendar import is_trading_day
    local = now.astimezone(IST)
    d = local.date() if local.strftime("%H:%M") >= "18:30" else local.date() - timedelta(days=1)
    for _ in range(12):
        if is_trading_day("IN", d):
            return d
        d -= timedelta(days=1)
    return None


def trading_today(now: datetime) -> bool:
    from .data.calendar import is_trading_day
    return is_trading_day("IN", now.astimezone(IST).date())


WHAT = {"participants": "participant files", "cash": "FII/DII numbers"}


def run_sentence(res) -> tuple[str, bool]:
    """(a sentence, waiting) for an evening run's result {"participants", "cash", "chains"}: "Participant files not out yet;
    FII/DII numbers in; 5 option chains summarised." `waiting` is True while a file hasn't been published, so Admin shows
    it as Check rather than a green OK (R9R-006: the raw dict beside OK while participants were missing). A file that
    couldn't be read is a Check too."""
    if not isinstance(res, dict):
        return (str(res or ""), False)
    waiting = False
    parts = []
    for key, label in (("participants", "Participant files"), ("cash", "FII/DII numbers")):
        v = res.get(key)
        if v is None:
            continue
        if v == "ok":
            parts.append(f"{label} in")
        elif v == "missing":
            waiting = True
            parts.append(f"{label} not out yet")
        else:
            waiting = True                      # couldn't be read: a Check too, not a green OK
            parts.append(f"{label} couldn't be read ({str(v)[:80]})")
    n = res.get("chains")
    if isinstance(n, int) and not isinstance(n, bool):
        parts.append(f"{n} option chain{'' if n == 1 else 's'} summarised")
    return ("; ".join(parts) + "." if parts else "", waiting)


def _day_words(iso: str | None) -> str:
    try:
        d = date.fromisoformat(str(iso)[:10])
    except ValueError:
        return str(iso or "")
    return f"{d.day} {d:%b %Y}"


def reason(st: dict, part: str) -> str | None:
    """Why the expected day's numbers aren't shown, in a line: not read yet, not published yet, or what went wrong
    the last time they were asked for. None when they're there."""
    what = WHAT[part]
    if st.get("status") == "ok":
        return None
    if st.get("error"):
        return f"The last try ({_day_words(st.get('checked'))}, {str(st.get('checked'))[11:16]} IST) didn't get them: {st['error']}"
    if st.get("status") == "none" and not st.get("checked"):
        return (f"Not read yet. StratLab reads the {what} each trading evening once the exchange publishes them, "
                f"and catches up within {RETRY_MINUTES} minutes when a run was missed.")
    if st.get("expected"):
        return f"The exchange hasn't published {_day_words(st['expected'])}'s {what} yet."
    return None


def _status(have: str | None, now: datetime, part: str) -> dict:
    """Whether the newest stored day is the one expected: "ok", "pending" (not published yet), "none"; and `reason`,
    a line on why when it isn't "ok"."""
    exp = expected_day(now)
    local = now.astimezone(IST)
    st = (state().get("parts") or {}).get(part) or {}
    out = {"as_of": have, "expected": exp.isoformat() if exp else None, "error": st.get("error"), "checked": st.get("checked")}
    if have and exp and have >= exp.isoformat():
        out["status"] = "ok"
    elif not have:
        out["status"] = "none"
    else:
        out["status"] = "pending"
    if trading_today(now) and local.strftime("%H:%M") >= "15:30" and (not have or have < local.date().isoformat()):
        out["today"] = "pending"           # today's numbers come in the evening
    out["reason"] = reason(out, part)
    return out


def participants_today(now: datetime | None = None) -> dict:
    """The newest day's participant-wise open interest and volume, each with the change from the day before."""
    now = now or ist_now()
    got = latest("part", need="oi")
    out = {"kind": "participants", **_status(got[0] if got else None, now, "participants"), "oi": [], "vol": [], "prev": None}
    if not got:
        return out
    day, v = got
    prev = latest("part", before=day, need="oi")
    out["prev"] = prev[0] if prev else None
    out["oi"] = participant_view(v.get("oi") or {}, (prev[1].get("oi") if prev else None))
    # the volume change is against the same day as the label ("Changes are from <prev>"), never an older day's volume
    # file: without that day's, the change is left blank
    out["vol"] = participant_view(v.get("vol") or {}, (prev[1].get("vol") if prev else None)) if v.get("vol") else []
    return out


def cash_today(now: datetime | None = None) -> dict:
    now = now or ist_now()
    got = latest("cash", need="fii")
    out = {"kind": "cash", **_status(got[0] if got else None, now, "cash")}
    if got:
        out.update(fii=got[1].get("fii"), dii=got[1].get("dii"))
    return out


# ---------- the option chains ----------
def _ist_day_bounds(day: date) -> tuple[str, str]:
    start = datetime.combine(day, dtime(0, 0), IST).astimezone(timezone.utc)
    return start.isoformat(), (start + timedelta(days=1)).isoformat()


def recorded_last(name: str, day: date) -> list[dict]:
    """The last recorded chain of each expiry on a day (India time), nearest expiry first."""
    key = ("day", name, day.isoformat())
    hit = _cache.get(key)
    if hit is not None:
        return hit
    since, until = _ist_day_bounds(day)
    rows = db.option_snapshots(name, since, until, limit=12)
    out: dict[str, dict] = {}
    for r in rows:
        e = str(r.get("expiry") or "")[:10]
        if e and e not in out and isinstance(r.get("chain"), list):
            out[e] = r
    got = [out[e] for e in sorted(out)]
    _cache.set(key, got, 120)                 # today's recordings grow every few minutes; a past day's never change
    return got


def recorded_before(name: str, expiry: str, day: date) -> dict | None:
    """The last recorded chain of an expiry before a day began (for the change in open interest)."""
    key = ("before", name, expiry, day.isoformat())
    hit = _cache.get(key)
    if hit is not None:
        return hit or None
    since, _ = _ist_day_bounds(day)
    found = None
    try:
        for r in db.option_snapshots(name, _ist_day_bounds(day - timedelta(days=10))[0], since, limit=12):
            if str(r.get("expiry") or "")[:10] == expiry and isinstance(r.get("chain"), list):
                found = r
                break
    except Exception:
        found = None
    _cache.set(key, found or {}, 600)
    return found


def _taken(r: dict) -> datetime:
    try:
        t = datetime.fromisoformat(str(r.get("taken_at")).replace("Z", "+00:00"))
    except ValueError:
        return ist_now()
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def front(expiries: list[str], day: date) -> str | None:
    """The nearest expiry after the day itself (an expiry-day chain is mostly time running out)."""
    later = sorted(e for e in expiries if e > day.isoformat())
    return later[0] if later else (sorted(expiries)[-1] if expiries else None)


def summarise_day(name: str, day: date) -> dict | None:
    """One day's chain facts from its last recordings: {"front": expiry, "x": {expiry: stats}}; None unrecorded."""
    snaps = recorded_last(name, day)
    if not snaps:
        return None
    x = {}
    for r in snaps:
        e = str(r["expiry"])[:10]
        x[e] = chain_stats(r["chain"], r.get("spot"), e, _taken(r))
    return {"front": front(list(x), day), "x": x, "at": max(_taken(r) for r in snaps).isoformat(timespec="minutes"),
            "final": all(is_final(r) for r in snaps)}


def chain_history(name: str) -> dict:
    return _load(f"pos:chain:{name}", {})


def store_chain_day(name: str, day: str, summary: dict):
    key = f"pos:chain:{name}"
    with _lock:
        cur = db.json_value(db.get_setting(key), {})
        cur[day] = summary
        keep = dict(sorted(cur.items())[-KEEP_CHAIN_DAYS:])
        _save(key, keep)


def chain_series(name: str, since: str | None = None, roll_expiry_day: bool = False) -> list[dict]:
    """The front expiry's facts on each recorded day: day, expiry, PCR (near the money, by OI and volume), max pain,
    ATM IV, spot. With roll_expiry_day, a day that is the front expiry's own expiry day takes the next expiry recorded
    that day instead (the India VIX card's IV line, R63-001: an expiring chain's model IV in its last hours read 34% beside
    a VIX of 14.7)."""
    out = []
    for d, s in sorted(chain_history(name).items()):
        if since and d < since or not isinstance(s, dict):
            continue
        x = s.get("x") or {}
        front = s.get("front") or ""
        if roll_expiry_day and front[:10] == d:
            later = sorted(e for e in x if str(e)[:10] > d)
            front = later[0] if later else front
        st = x.get(front) or {}
        out.append({"day": d, "expiry": front or None, "pcr_oi": st.get("pcr_near"), "pcr_vol": st.get("pcr_near_vol"),
                    "max_pain": st.get("max_pain"), "atm_iv": st.get("atm_iv"), "spot": st.get("spot"),
                    # the exchange's end-of-day open interest, or a recording read at the close (DC-003)
                    "final": bool(s.get("final"))})
    return out


def _compact(chain: dict) -> list[list]:
    from .options.recorder import compact
    return compact(chain)


_live_lock = threading.Lock()


# The last chain read for each index, kept a few minutes past its minute: when the minute is up, a page gets that one
# at once while the next read runs in the background, instead of waiting a second or more on the feed.
_last_live: dict[tuple, tuple[float, dict]] = {}
# how old that last chain may be and still answer at once: past it a page waits for a fresh read (or a fresh recording).
# Ten minutes let the first page after a quiet spell show a 9-minute-old chain under "live chain" (R8O-012, 11:39:59 at
# 11:49:08); the page also says a chain's time instead of "live" once it is over two minutes old
LIVE_STALE_FOR = 150
_refreshing: set[tuple] = set()
_refreshing_lock = threading.Lock()


def live_chains(options_data, names: tuple, choice: str, quick: bool = False) -> dict[str, dict | None]:
    """Today's chains for several indices from the live feed, compacted like a recording and kept a minute; None for an
    index when the feed is offline. Every index's quotes go out together (one request for the spots, then the
    contracts in as few requests as the feed allows), since the feed takes about one request a second for everyone.
    Once the minute is up, the last chain (up to LIVE_STALE_FOR old) answers while a fresh one is read behind it."""
    out, need, behind = {}, [], []
    for name in names:
        key = ("live", NAMES[name], name, choice)
        hit = _cache.get(key)
        if hit is not None:
            out[name] = hit or None
        elif (last := _last_live.get(key)) and time.time() - last[0] < LIVE_STALE_FOR:
            out[name] = last[1]
            behind.append(name)
        else:
            need.append(name)
    # a chain the recorder saved in the last few minutes answers at once while the live one is read behind it: the
    # first visitor after a quiet spell waited 6 to 16 s for the feed's one-request-a-second reads (R5O-025)
    for name in list(need):
        # `quick` (the PCR table): today's newest recording of any age answers at once, the live read running behind it
        rec = _fresh_recording(name, choice, None if quick else RECORDED_FRESH)
        if rec:
            out[name] = rec
            need.remove(name)
            behind.append(name)
    if behind:
        _refresh_behind(options_data, behind, choice)
    if not need:
        return out
    with _live_lock:                        # a second caller waits for the first one's answer instead of asking again
        for name in list(need):
            hit = _cache.get(("live", NAMES[name], name, choice))
            if hit is not None:
                out[name] = hit or None
                need.remove(name)
        got = _read_live(options_data, need, choice) if need else {}
        for name in need:
            out[name] = got.get(name)
            _keep_live(name, choice, got.get(name))
    return out


RECORDED_FRESH = 300          # seconds a recording stands in for the live chain while that one is read


def _fresh_recording(name: str, choice: str, max_age: float | None = RECORDED_FRESH) -> dict | None:
    """The recorder's chain for this index and expiry, when it was taken in the last `max_age` seconds (any time today
    when None); else None."""
    try:
        today = ist_now().date()
        if not recorded_last(name, today):          # nothing recorded today: don't walk back through older days
            return None
        got = recorded_chain(name, choice, today, ist_now())
        at = datetime.fromisoformat(str((got or {}).get("taken_at")).replace("Z", "+00:00"))
    except (TypeError, ValueError, KeyError):
        return None
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)
    return got if 0 <= time.time() - at.timestamp() <= (max_age if max_age is not None else 86400) else None


def _keep_live(name: str, choice: str, chain: dict | None):
    key = ("live", NAMES[name], name, choice)
    _cache.set(key, chain or {}, 60 if chain else 30)
    if chain:
        _last_live[key] = (time.time(), chain)
    else:
        _last_live.pop(key, None)          # the feed went offline: no older chain stands in for it


def _refresh_behind(options_data, names: list[str], choice: str):
    """Read these indices' chains again in a background thread (one at a time per index and choice)."""
    with _refreshing_lock:                  # not _live_lock: that one is held while a chain is read
        todo = [n for n in names if (n, choice) not in _refreshing]
        _refreshing.update((n, choice) for n in todo)
    if not todo:
        return

    def work():
        try:
            with _live_lock:
                left = [n for n in todo if _cache.get(("live", NAMES[n], n, choice)) is None]
                got = _read_live(options_data, left, choice) if left else {}
                for n in left:
                    _keep_live(n, choice, got.get(n))
        except Exception as e:
            print("positioning: background chain read failed:", str(e)[:120])
        finally:
            with _refreshing_lock:
                _refreshing.difference_update((n, choice) for n in todo)
    threading.Thread(target=work, daemon=True, name="positioning-live").start()


def _read_live(options_data, names: list[str], choice: str) -> dict[str, dict]:
    got: dict[str, dict] = {}
    try:
        if not options_data.ready():
            return got
        cs = {n: options_data.contracts(NAMES[n], n, choice) for n in names}
        cs = {n: c for n, c in cs.items() if c}
        sk = {n: options_data.spot_key(NAMES[n], n, c.expiry) for n, c in cs.items()}
        spots = options_data.quotes([k for k in sk.values() if k])
        plan = {}
        for n, c in cs.items():
            q = spots.get(sk[n]) if sk[n] else None
            spot = q.get("ltp") if q else None
            mid = c.atm(spot) if spot else c.strikes[len(c.strikes) // 2]
            i = c.strikes.index(mid)
            plan[n] = (c, spot, c.strikes[max(0, i - AROUND_LIVE): i + AROUND_LIVE + 1])
        keys = [k for c, _, ks in plan.values() for s in ks for o in ("CE", "PE") if (k := c.key(o, s))]
        q = options_data.quotes(keys)
        now, source = chain_time(ist_now())
        for n, (c, spot, ks) in plan.items():
            rows = [{"strike": s, "ce": q.get(c.key("CE", s)), "pe": q.get(c.key("PE", s))} for s in ks]
            if spot is None or not any(r["ce"] or r["pe"] for r in rows):
                continue
            got[n] = {"expiry": c.expiry, "expiries": options_data.expiries(NAMES[n], n)[:6], "spot": spot,
                      "chain": _compact({"rows": rows}), "taken_at": now, "source": "live", "at_close": source == "close",
                      "lot": getattr(c, "lot", None)}
            if source == "close":
                got[n] = at_the_close(n, got[n], spots.get(sk[n]) if sk[n] else None)
    except Exception as e:
        print("positioning: live chains", ",".join(names), str(e)[:120])
    return got


def at_the_close(name: str, live: dict, spot_q: dict | None) -> dict:
    """A chain read out of hours stands for the last close (chain_time): the recording of that close, with the spot
    recorded with it, when there is one, so the chain, its ATM IV and PCR are the very figures the day's recorded history
    keeps (R7T-005: before 9 Oct's open the chain "at the close, 8 Oct" used 9 Oct's pre-open spot, 22,314.95 against an
    8 Oct close of 22,231.80, and one day carried three IVs). Without a recording, the close's own spot: the index's
    previous close while the next session hasn't opened, else its last level."""
    close_at = datetime.fromisoformat(live["taken_at"])
    for r in recorded_last(name, close_at.date()):
        if str(r.get("expiry"))[:10] == live["expiry"] and isinstance(r.get("chain"), list) and r.get("spot"):
            return {**live, "spot": r["spot"], "chain": r["chain"], "at_close": True, "close_recording": True,
                    "taken_at": _taken(r).astimezone(IST).isoformat(timespec="minutes"), "lot": r.get("lot") or live.get("lot"),
                    "final": is_final(r)}
    today = ist_now().date()
    prev = (spot_q or {}).get("close")
    if close_at.date() < today and prev:
        return {**live, "spot": prev}
    return live


def chain_time(now: datetime) -> tuple[str, str]:
    """(the time a chain read from the feed is of, "live" or "close"): now during market hours; outside them the
    feed's prices are the last session's close, so the chain is of that close (R6O-019: "Live chain, 8 Oct, 23:45
    IST" after a 15:30 close)."""
    from .data import sessions
    from .data.calendar import is_trading_day
    local = now.astimezone(IST) if now.tzinfo else now.replace(tzinfo=IST)
    hm = local.strftime("%H:%M")
    # options trade until the derivatives segment closes (15:40 since 3 Aug 2026), so the chain is live until then and its
    # close is that time's (R8B-006: the chain "at the close" was read and stamped while F&O still traded)
    end = sessions.fo_close(local.date()).strftime("%H:%M")
    if is_trading_day("IN", local.date()) and "09:15" <= hm < end:
        return local.isoformat(timespec="seconds"), "live"
    day = local.date() if is_trading_day("IN", local.date()) and hm >= end else local.date() - timedelta(days=1)
    for _ in range(10):
        if is_trading_day("IN", day):
            break
        day -= timedelta(days=1)
    close = sessions.fo_close(day)
    return datetime(day.year, day.month, day.day, close.hour, close.minute, tzinfo=IST).isoformat(timespec="seconds"), "close"


def live_chain(options_data, exchange: str, name: str, choice: str) -> dict | None:
    return live_chains(options_data, (name,), choice).get(name)


def cycle_of(exchange: str, name: str, expiry) -> str:
    """"monthly" for a date that is its month's last expiry, a weekly index's too (Release 225: "NIFTY 29 Dec · weekly" beside "BANKNIFTY 29 Dec ·
    monthly", the same day), else the underlying's own cycle."""
    from .data.expiries import monthly_expiry
    try:
        d = date.fromisoformat(str(expiry)[:10])
        if d == monthly_expiry(exchange, d.year, d.month):
            return "monthly"
    except (ValueError, KeyError):
        pass
    return expiry_cycle(exchange, name)


def recorded_chain(name: str, choice: str, today: date, now: datetime | None = None) -> dict | None:
    """The newest recorded chain for the expiry asked for, when the live feed is offline. With `now`, today's own expiry
    counts as past once its options stopped trading (the derivatives close, 15:40 since 3 Aug 2026): the next one is "current"."""
    from .options.data import expired_today
    over = now is not None and expired_today(NAMES[name], now)
    for back in range(0, 8):
        # a monthly-only index's recordings of a date it can't expire on (an old weekly list) are left out
        snaps = [s for s in recorded_last(name, today - timedelta(days=back)) if expiry_fits(NAMES[name], name, str(s["expiry"])[:10])
                and (str(s["expiry"])[:10] > today.isoformat() or (str(s["expiry"])[:10] == today.isoformat() and not over))]   # an expiry already past is not "current"
        if not snaps:
            continue
        exps = [str(s["expiry"])[:10] for s in snaps]
        if choice == "current":
            pick = snaps[0]
        elif choice == "next":
            pick = snaps[1] if len(snaps) > 1 else snaps[0]
        elif choice == "month":            # the last expiry of the nearest month, as options/data.py picks it
            pick = [s for s, e in zip(snaps, exps) if e[:7] == exps[0][:7]][-1]
        else:
            pick = next((s for s, e in zip(snaps, exps) if e == choice), None)
            if pick is None:
                continue
        return {"expiry": str(pick["expiry"])[:10], "expiries": exps, "spot": pick.get("spot"), "chain": pick["chain"],
                "taken_at": _taken(pick).astimezone(IST).isoformat(timespec="minutes"), "source": "recorded", "lot": pick.get("lot"),
                "final": is_final(pick)}
    return None


# ---------- the exchange's end-of-day open interest ----------
# The recorder's last chain of a day is read from the feed at the close, before the exchange settles the day's open
# interest: per-strike OI was off by up to 12% and the change by up to 36% (DC-003, DB-013). Each evening the day's chains
# are read again from the exchange's F&O bhavcopy (its final open interest, the day's volume and close by strike) and kept
# as one more recording of the day, stamped FINAL_AT, so the day's summary, the history and the panel all use it.
FO_BHAV = "https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{ymd}_F_0000.csv.zip"
FINAL_AT = dtime(18, 0)      # the time a chain from the end-of-day file is stamped with (no recording is taken after the close)
FINAL_BACK_DAYS, FINAL_STEP = 130, 3   # past recorded days re-read from the archive, a few each quiet run


def final_stamp(day: date) -> datetime:
    return datetime.combine(day, FINAL_AT, IST)


def is_final(r: dict) -> bool:
    """Whether a recording is the exchange's end-of-day chain (stamped FINAL_AT), not one read from the feed."""
    t = _taken(r).astimezone(IST)
    return t.time() == FINAL_AT


def bhav_chains(text: str, names) -> dict[str, dict[str, dict]]:
    """{index: {expiry: {"spot", "lot", "rows": {strike: {"CE": (close, oi, volume), "PE": ...}}}}} from the F&O common
    bhavcopy's index options (FinInstrmTp IDO): open interest in shares, the day's volume in contracts (as the file has
    it), the underlying's close."""
    from .exchange_days import rows_of
    want = set(names)
    out: dict[str, dict[str, dict]] = {}
    rows = rows_of(text)
    if rows and "FinInstrmTp" not in rows[0]:
        raise ValueError("not the F&O bhavcopy")
    for r in rows:
        name = r.get("TckrSymb", "").upper()
        if r.get("FinInstrmTp") != "IDO" or name not in want or r.get("OptnTp") not in ("CE", "PE"):
            continue
        exp, k = str(r.get("XpryDt") or "")[:10], num(r.get("StrkPric"))
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", exp) or k is None:
            continue
        e = out.setdefault(name, {}).setdefault(exp, {"spot": num(r.get("UndrlygPric")), "lot": int(num(r.get("NewBrdLotQty")) or 0) or None,
                                                      "rows": {}})
        e["rows"].setdefault(k, {})[r["OptnTp"]] = (num(r.get("ClsPric")), int(num(r.get("OpnIntrst")) or 0), int(num(r.get("TtlTradgVol")) or 0))
    return out


def final_rows(day: dict) -> list[list]:
    """One expiry from bhav_chains as a recording's compact rows, the AROUND_LIVE strikes each side of the money: the
    close as the last price (no bid or ask after the day), open interest in shares, volume in shares (contracts × lot),
    as the recorder keeps them."""
    lot = day.get("lot") or 1

    def side(x):
        return [None, None, x[0], x[1]] if x else [None, None, None, None]
    rows = [[k, *side(v.get("CE")), *side(v.get("PE")), (v["CE"][2] * lot) if v.get("CE") else None,
             (v["PE"][2] * lot) if v.get("PE") else None] for k, v in sorted(day["rows"].items())]
    return near(rows, day.get("spot"), AROUND_LIVE)


def keep_final_chains(text: str, day: date, save=None) -> int:
    """Keep the end-of-day chain of each NSE index expiry the recorder recorded on `day` (the ones the page and the
    history read). Returns how many were kept; a day already kept is left as it is."""
    save = save or db.add_option_snapshot
    nse = [n for n, ex in NAMES.items() if ex == "NFO"]
    got = bhav_chains(text, nse)
    n = 0
    for name in nse:
        snaps = recorded_last(name, day)
        if not snaps or any(is_final(s) for s in snaps):
            continue
        for s in snaps:
            e = str(s.get("expiry") or "")[:10]
            if e not in (got.get(name) or {}):
                continue
            fin = got[name][e]
            rows = final_rows(fin)
            if not rows:
                continue
            save({"taken_at": final_stamp(day).astimezone(timezone.utc).isoformat(), "exchange": "NFO", "name": name, "expiry": e,
                  "spot": fin.get("spot") or s.get("spot"), "lot": fin.get("lot"), "chain": rows})
            n += 1
        _cache.pop(("day", name, day.isoformat()))
    return n


def lot_of(options_data, name: str, expiry: str | None, got: dict | None = None) -> int | None:
    """Shares in one contract of an index's options: the chain's own (recorded with it, or the day's instrument list's),
    else the list's for that expiry, else the exchange's F&O contract file's for that month (DC-004, DB-011: with the feed
    offline the page said "the lot size for this expiry couldn't be read" and showed shares); None when none says."""
    lot = (got or {}).get("lot")
    if not lot and expiry:
        try:
            c = options_data.contracts(NAMES[name], name, expiry) if options_data.ready() else None
            lot = getattr(c, "lot", None)
        except Exception:
            lot = None
    if not lot and expiry:
        lot = contract_file_lot(name, expiry)
    try:
        lot = int(lot) if lot else None
    except (TypeError, ValueError):
        lot = None
    return lot if lot and lot > 0 else None


def contract_file_lot(name: str, expiry: str) -> int | None:
    """An index's lot for an expiry's month as the exchange's F&O market lots file lists it (kept by fo_changes.py)."""
    try:
        from . import fo_changes
        rows = (fo_changes.load_state().get("lots") or {}).get("rows") or {}
        lots = (rows.get(name) or {}).get("lots") or {}
        return lots.get(str(expiry)[:7])
    except Exception:
        return None


def in_lots(v, lot: int | None):
    """A count of shares as contracts (lots), as the exchange's chain and the participant table count them (R7T-002: 1.4
    crore "contracts" at NIFTY 23,000 CE were shares, 65 to a lot; the exchange showed 216,713). Unchanged without a lot."""
    if v is None or not lot:
        return v
    return int(round(v / lot))


def chain_now(options_data, name: str, choice: str, now: datetime) -> tuple[dict | None, datetime | None, dict | None]:
    """(the chain, the time it is of, its stats) for an index now: the live chain, else the newest recording. One reading
    and one computation for every place that shows it (the chain panel, the PCR table and the VIX card's ATM IV): a
    recording's or a close's own time, never the moment of asking (R7T-005: ATM IV 14.40% on the VIX card, 13.3% in the
    chain panel and 13.51 recorded for the same 8 Oct close)."""
    got = live_chain(options_data, NAMES[name], name, choice) or recorded_chain(name, choice, now.date(), now)
    if not got:
        return None, None, None
    at = datetime.fromisoformat(got["taken_at"]) if got["source"] == "recorded" or got.get("at_close") else now
    stats = chain_stats(sorted(got["chain"], key=lambda r: r[0]), got.get("spot"), got["expiry"], at)
    return got, at, stats


def chain_view(options_data, name: str, choice: str = "current", full: bool = False, now: datetime | None = None) -> dict:
    """One index's option chain as facts: open interest and its change by strike, in contracts (lots), the PCR, max pain,
    the strikes with the most open interest and the ATM IV; with `full` (Basic), the IV's percentile and rank over
    recorded days. The headline PCR is the one the recorded history keeps: open interest within NEAR strikes of the money."""
    now = now or ist_now()
    ex = NAMES[name]
    got, at, stats = chain_now(options_data, name, choice, now)
    out = {"name": name, "exchange": ex, "choice": choice, "source": None, "rows": [], "note": NOTE,
           "recorded": chain_coverage(name)}
    if not got:
        return out
    rows = sorted(got["chain"], key=lambda r: r[0])
    expiry = got["expiry"]
    # a chain's own time: a recording's, or the close a live read before the open stands for (its change is then against
    # the day before that close, not against the close itself, which made every change zero before 9:15 IST)
    taken_day = at.astimezone(IST).date()
    prev = recorded_before(name, expiry, taken_day)
    lot = lot_of(options_data, name, expiry, got)
    lot_before = lot_of(options_data, name, expiry, prev) or lot if prev else None
    before = {r[0]: r for r in (prev or {}).get("chain") or []}
    strikes = []
    for r in near(rows, got.get("spot"), 20):
        p = before.get(r[0])
        co, po = in_lots(_at(r, 4), lot), in_lots(_at(r, 8), lot)
        pco, ppo = (in_lots(_at(p, 4), lot_before), in_lots(_at(p, 8), lot_before)) if p else (None, None)
        strikes.append({"strike": r[0], "call_oi": co, "put_oi": po, "call_vol": in_lots(_at(r, 9), lot), "put_vol": in_lots(_at(r, 10), lot),
                        "call_chg": co - pco if co is not None and pco is not None else None,
                        "put_chg": po - ppo if po is not None and ppo is not None else None})
    top = {k: ({**v, "oi": in_lots(v["oi"], lot)} if v else None) for k, v in (stats["top"] or {}).items()}
    near_pcr = pcr(near(rows, got.get("spot")))
    out.update(source=got["source"], at_close=bool(got.get("at_close")), as_of=got["taken_at"], expiry=expiry, expiries=got.get("expiries") or [],
               spot=got.get("spot"), rows=strikes, change_from=_taken(prev).astimezone(IST).isoformat(timespec="minutes") if prev else None,
               strikes_counted=len(rows), window_strikes=len(near(rows, got.get("spot"))), lot=lot, unit="lots" if lot else "shares", near_strikes=NEAR, top=top,
               pcr_all=stats["pcr"]["oi"], **{k: stats[k] for k in ("pcr_near", "pcr_near_vol", "max_pain", "atm_iv", "atm")},
               # in the session a recording answers at once while the live chain is read behind it; the page asks again
               # shortly (R83-002: "recorded chain, 09:21 IST" stayed up after the live one was read)
               reading=chain_time(now)[1] == "live" and got["source"] == "recorded",
               # the exchange's end-of-day open interest, or a chain read from the feed in the day (DC-003): the page says which
               final=bool(got.get("final")), oi_basis="final" if got.get("final") else "intraday")
    out["pcr"] = {**stats["pcr"], "oi": near_pcr["oi"], "vol": near_pcr["vol"],
                  **{k: in_lots(near_pcr[k], lot) for k in ("call_oi", "put_oi", "call_vol", "put_vol")}}
    out["iv"] = None
    # the recorded history is the front expiry's (the nearest after the day itself): another expiry's IV, or the expiring
    # chain's on its last day, is not comparable with it, so no percentile is given for them
    later = sorted(e for e in (out["expiries"] or [expiry]) if e > taken_day.isoformat())
    if full and later and later[0] == expiry:
        past = [p["atm_iv"] for p in chain_series(name) if p["day"] < taken_day.isoformat()]
        out["iv"] = iv_stats(stats["atm_iv"], past)
    return out


def pcr_table(options_data, now: datetime | None = None, names: tuple = tuple(NAMES)) -> list[dict]:
    """Each index's nearest-expiry PCR now (the live chain, else the newest recording): the headline figures over the
    strikes near the money that the recorded history keeps (NEAR each side), so the table, the chain panel and the
    history give one PCR for one chain; `pcr_all` over every strike read."""
    now = now or ist_now()
    out = []
    # The table answers at once (R10O-008: "Reading each index's chain…" took 7 s with the market shut, five live reads at a
    # request a second). Out of hours the newest recording is the close's chain and needs no feed; in hours the last
    # live chain, else today's newest recording, answers while the live read runs behind it. Only an index with neither
    # waits for a live read.
    chains: dict[str, dict | None] = {}
    session = chain_time(now)[1] == "live"
    if session:
        chains = live_chains(options_data, tuple(names), "current", quick=True)
    else:
        close_day = chain_time(now)[0][:10]
        for name in names:
            rec = recorded_chain(name, "current", now.date(), now)
            # the close's own recording only: an older one (the recorder down that day) is shown with its date, not as "the close"
            if (rec and str(rec["expiry"])[:10] >= now.astimezone(IST).date().isoformat()     # not an expiry that has passed
                    and rec["taken_at"][:10] == close_day):
                chains[name] = {**rec, "at_close": True}
        left = tuple(n for n in names if not chains.get(n))
        if left:
            chains.update(live_chains(options_data, left, "current"))
    for name in names:
        ex = NAMES[name]
        got = chains.get(name) or recorded_chain(name, "current", now.date(), now)
        if not got:
            out.append({"name": name, "exchange": ex, "source": None})
            continue
        win = near(got["chain"], got.get("spot"))
        p, w = pcr(got["chain"]), pcr(win)
        counted = window_read(win)
        out.append({"name": name, "exchange": ex, "expiry": got["expiry"], "cycle": cycle_of(ex, name, got["expiry"]), "pcr_oi": w["oi"], "pcr_vol": w["vol"],
                    "pcr_near": w["oi"], "pcr_all": p["oi"], "strikes_read": len(got["chain"]), "near_strikes": NEAR, "spot": got.get("spot"),
                    # R24-004: every row's PCR is over the same window, and says how many of its strikes had open interest read
                    # (the live chain reads 81 strikes, a recording 31: "Strikes read" showed 81 or 31 beside the same 31-strike PCR)
                    "basis": "near", "strikes_counted": counted, "strikes_window": 2 * NEAR + 1, "partial": counted < 2 * NEAR + 1,
                    "source": got["source"], "at_close": bool(got.get("at_close")), "as_of": got["taken_at"],
                    # in the session a recording stands in while the live chain is read behind it: the page asks again
                    # shortly (R83-001: the table kept 09:41's recording, PCR 1.00, beside the panel's live 1.03)
                    "reading": session and got["source"] == "recorded"})
    return out


def window_read(rows: list[list]) -> int:
    """How many strikes of a PCR's window had open interest read on both the call and the put: fewer than the window's
    2 x NEAR + 1 is a partial read (strikes with no quote back, or a chain that ends inside the window)."""
    return sum(1 for r in rows if _at(r, 4) is not None and _at(r, 8) is not None)


def summary(options_data, full: bool, brief: bool = False, with_pcr: bool = True, now: datetime | None = None) -> dict:
    """The page's opening answer: the newest participant numbers and cash flows, and each index's PCR (the page asks
    for those on their own, so the stored numbers show without waiting on the live chains)."""
    now = now or ist_now()
    out = {"participants": participants_today(now), "cash": cash_today(now),
           "pcr": pcr_table(options_data, now, ("NIFTY",) if brief else tuple(NAMES)) if with_pcr else None,
           "names": list(NAMES), "full": full, "note": NOTE, "source": SOURCE, "today": now.date().isoformat()}
    if not brief:
        out["coverage"] = coverage()
    if brief:
        out["participants"].pop("vol", None)
        out["participants"]["oi"] = [r for r in out["participants"]["oi"] if r["id"] == "fii"]
    return out


def _point(r: dict) -> dict:
    """One participant's day for the history charts: each segment's net and long share, and the futures' two sides."""
    out = {"fut_idx_long": r.get("fut_idx_long"), "fut_idx_short": r.get("fut_idx_short")}
    for seg, a, b in SEGMENTS:
        out[seg + "_net"] = _net(r, a, b)
        out[seg + "_long_pct"] = shares(r, a, b)[0]
    return out


def _span(days: list[str]) -> dict:
    return {"days": len(days), "first": days[0] if days else None, "last": days[-1] if days else None}


def chain_coverage(name: str) -> dict:
    """The days of an index's chain StratLab has summarised from its own recordings: how many, the first and last."""
    return _span(sorted(d for d, v in chain_history(name).items() if isinstance(v, dict)))


def coverage() -> dict:
    """How much history is stored, for the page's source lines: the participant files' days (and whether the archive
    walk has finished), the cash numbers' days, and each index's recorded chain days."""
    bf = state().get("backfill") or {}
    parts = [d for d, v in history("part") if v.get("oi")]
    return {"participants": {**_span(parts), "backfill_done": bool(bf.get("done")), "backfill_target": BACKFILL_DAYS},
            "cash": _span([d for d, v in history("cash") if v.get("fii")]),
            "chains": {n: chain_coverage(n) for n in NAMES}}


def history_view(kind: str, name: str | None, rng: str, now: datetime | None = None) -> dict:
    """The stored history for the Basic charts: participants' positions, the cash flows, or one index's chain facts."""
    now = now or ist_now()
    since = (now.date() - timedelta(days=RANGES[rng])).isoformat()
    if kind == "participants":
        pts = []
        for d, v in history("part", since):
            oi = v.get("oi") or {}
            if not oi:
                continue
            pts.append({"day": d, **{p: _point(oi.get(p) or {}) for p, _ in PARTICIPANTS}})
        return {"kind": kind, "range": rng, "points": pts, "stored": coverage()["participants"]}
    if kind == "cash":
        pts = [{"day": d, "fii": (v.get("fii") or {}).get("net"), "dii": (v.get("dii") or {}).get("net")}
               for d, v in history("cash", since)]
        return {"kind": kind, "range": rng, "points": pts}
    return {"kind": kind, "range": rng, "name": name, "points": chain_series(name or "NIFTY", since),
            "recorded": chain_coverage(name or "NIFTY")}


# ---------- the daily run ----------
class Runner:
    """Reads one day's files and cash numbers, and summarises the day's recorded chains; and walks the archives back a
    few days at a time. Every result is stored as soon as it's read, so a stop half-way loses nothing."""

    def __init__(self, feed_fn, sleep=time.sleep, pace: float = PACE):
        self.feed_fn, self.sleep, self.pace = feed_fn, sleep, pace
        self.running = False

    def _feed(self) -> Feed:
        f = self.feed_fn()
        return f if isinstance(f, Feed) else Feed(getattr(f, "nse", f), sleep=self.sleep)

    def participants_day(self, feed: Feed, day: date) -> str:
        """Read both of a day's files: "ok", "missing" (not published) or the error."""
        got = {}
        for kind in KINDS:
            try:
                r = feed.participants(kind, day)
            except SourceError as e:
                return str(e)[:200]
            if r:
                got[kind] = r["rows"]
            if self.pace:
                self.sleep(self.pace)
        if "oi" not in got:
            return "missing"
        old = _load(_year_key("part", day.year), {}).get(day.isoformat()) or {}
        store_day("part", day.isoformat(), {**old, **got})
        return "ok"

    def cash(self, feed: Feed, day: date) -> str:
        try:
            c = feed.cash()
        except SourceError as e:
            return str(e)[:200]
        store_day("cash", c["as_of"], {"fii": c["fii"], "dii": c["dii"]})
        return "ok" if c["as_of"] >= day.isoformat() else "missing"

    def chains(self, day: date) -> int:
        n = 0
        for name in NAMES:
            try:
                s = summarise_day(name, day)
            except Exception as e:
                print("positioning: chain summary", name, str(e)[:120])
                continue
            if s:
                store_chain_day(name, day.isoformat(), s)
                n += 1
        return n

    def run_day(self, day: date, now: datetime | None = None) -> dict:
        """The evening run for one trading day."""
        now = now or ist_now()
        self.running = True
        try:
            feed = self._feed()
            parts = state().get("parts") or {}
            final = self.final_day(feed, day)          # before the summary, so the day's summary is of the final OI
            res = {"participants": self.participants_day(feed, day), "cash": self.cash(feed, day), "chains": self.chains(day),
                   "final_chains": final}
            stamp = now.astimezone(IST).isoformat(timespec="minutes")
            for part in ("participants", "cash"):
                r = res[part]
                parts[part] = {"checked": stamp, "error": None if r in ("ok", "missing") else r,
                               "missing": day.isoformat() if r == "missing" else None}
            _set_state(parts=parts, last_run=stamp)
            return res
        finally:
            self.running = False

    def backfill(self, today: date, step: int = BACKFILL_STEP, days: int = BACKFILL_DAYS) -> dict:
        """Read up to `step` more past days of archive files, walking back from the oldest one tried, and summarise any
        recorded chains not yet summarised. Stops for good when it reaches `days` back."""
        from .data.calendar import is_trading_day
        bf = dict(state().get("backfill") or {})
        if bf.get("done") and (bf.get("target") or 365) < days:
            # a walk that finished when the target was shorter (a year) goes on from its oldest day to the new target (O3)
            old = min((k for k, v in history("part", (today - timedelta(days=days)).isoformat()) if v.get("oi")), default=None)
            bf = {**bf, "done": False, "next": (date.fromisoformat(old) - timedelta(days=1)).isoformat() if old else None, "target": days}
            bf.pop("error", None)
        if bf.get("done"):
            return bf
        bf["target"] = days
        self.running = True
        try:
            feed = self._feed()
            d = date.fromisoformat(bf["next"]) if bf.get("next") else today - timedelta(days=1)
            stop = today - timedelta(days=days)
            have = {k for k, _ in history("part", stop.isoformat())}
            read, misses, streak = 0, 0, None
            stuck = dict(bf.get("stuck") or {})
            while d >= stop and read < step:
                if is_trading_day("IN", d) and d.isoformat() not in have:
                    r = self.participants_day(feed, d)
                    if r not in ("ok", "missing"):
                        bf["error"] = r
                        break                       # the exchange is busy or refusing: try again on the next run
                    read += 1
                    bf["read"] = bf.get("read", 0) + (r == "ok")
                    misses, streak = (misses + 1, streak or d) if r == "missing" else (0, None)
                    # the archive keeps every trading day's files: five in a row not there is the archive turning us
                    # away (a page instead of the file), so walk back from the first of them on the next run instead
                    # of passing them by for good; after three such runs at the same day, take them as not there
                    if misses >= MISS_RUN and stuck.get(streak.isoformat(), 0) < 3:
                        stuck = {streak.isoformat(): stuck.get(streak.isoformat(), 0) + 1}
                        bf["stuck"] = stuck
                        bf["error"] = f"The archive had none of {MISS_RUN} trading days in a row from {_day_words(streak.isoformat())}; trying again later."
                        d = streak
                        break
                d -= timedelta(days=1)
            else:
                bf.pop("error", None)
            bf["next"] = d.isoformat()
            if d < stop:
                bf["done"] = True
                bf["chains"] = self.chain_backfill(today)
            _set_state(backfill=bf)
            return bf
        finally:
            self.running = False

    def catch_up(self, now: datetime | None = None) -> dict:
        """Fill in what the evening run missed (a restart, a server started on a weekend or holiday, an evening the
        exchange was slow): the participant files of the last few trading days that aren't stored, and the cash
        numbers when the stored ones are older than the latest trading day's. The exchange's cash numbers only ever
        show its latest day, so they're read as soon as they're found missing: a day passed by can't be read later."""
        from .data.calendar import is_trading_day
        now = now or ist_now()
        exp = expected_day(now)
        if not exp:
            return {}
        self.running = True
        try:
            st = state()
            tries = dict(st.get("catch_up") or {})
            have = {d for d, v in history("part", (exp - timedelta(days=CATCH_UP_DAYS)).isoformat()) if v.get("oi")}
            res: dict = {}
            feed = None
            d = exp
            while d > exp - timedelta(days=CATCH_UP_DAYS):
                key = d.isoformat()
                if is_trading_day("IN", d) and key not in have and tries.get(key, 0) < CATCH_UP_TRIES:
                    feed = feed or self._feed()
                    r = self.participants_day(feed, d)
                    res.setdefault("participants", {})[key] = r
                    if r == "missing":
                        tries[key] = tries.get(key, 0) + 1
                    elif r != "ok":
                        break                          # busy or refusing: the next catch-up tries again
                d -= timedelta(days=1)
            got = latest("cash", need="fii")
            if not got or got[0] < exp.isoformat():
                feed = feed or self._feed()
                res["cash"] = self.cash(feed, exp)
            stamp = now.astimezone(IST).isoformat(timespec="minutes")
            parts = dict(st.get("parts") or {})
            if res.get("participants"):
                newest = res["participants"].get(exp.isoformat())
                bad = next((r for r in res["participants"].values() if r not in ("ok", "missing")), None)
                if newest is not None or bad:
                    parts["participants"] = {"checked": stamp, "error": bad, "missing": exp.isoformat() if newest == "missing" else None}
            if "cash" in res:
                r = res["cash"]
                parts["cash"] = {"checked": stamp, "error": None if r in ("ok", "missing") else r,
                                 "missing": exp.isoformat() if r == "missing" else None}
            cutoff = (exp - timedelta(days=CATCH_UP_DAYS)).isoformat()
            _set_state(parts=parts, catch_up={k: v for k, v in tries.items() if k > cutoff}, last_catch_up=stamp)
            return res
        finally:
            self.running = False

    def final_day(self, feed, day: date) -> str:
        """Keep a day's end-of-day chains from the exchange's F&O bhavcopy (DC-003): "ok", "kept" (already there), "none"
        (nothing recorded that day), "missing" (the file isn't out yet) or the error. Remembered in the state."""
        from .exchange_days import Files
        st = dict(state().get("finals") or {})
        days = dict(st.get("days") or {})
        key = day.isoformat()
        if days.get(key) in ("ok", "none"):
            return "kept"
        if not any(recorded_last(n, day) for n, ex in NAMES.items() if ex == "NFO"):
            res = "none"
        else:
            try:
                text = Files(feed if isinstance(feed, Feed) else Feed(getattr(feed, "nse", feed), sleep=self.sleep),
                             sleep=self.sleep, pace=0).text(FO_BHAV.format(ymd=day.strftime("%Y%m%d")))
                if text is None:
                    res = "missing"
                else:
                    keep_final_chains(text, day)
                    res = "ok"
            except (SourceError, ValueError) as e:
                res = str(e)[:160]
        if res in ("ok", "none"):
            days[key] = res
        else:
            days[key] = (days.get(key) if isinstance(days.get(key), int) else 0) + 1
        keep = dict(sorted(days.items())[-(FINAL_BACK_DAYS + 30):])
        _set_state(finals={**st, "days": keep})
        return res

    def final_backfill(self, today: date, step: int = FINAL_STEP, days: int = FINAL_BACK_DAYS) -> int:
        """Re-read a few past recorded days' end-of-day chains from the archive (DC-003: the history's PCR and max pain
        came from recordings taken before the exchange's final open interest), newest first, and summarise them again."""
        from .data.calendar import is_trading_day
        done = (state().get("finals") or {}).get("days") or {}
        feed, n = None, 0
        for back in range(1, days + 1):
            if n >= step:
                break
            d = today - timedelta(days=back)
            seen = done.get(d.isoformat())
            if not is_trading_day("IN", d) or seen in ("ok", "none") or (isinstance(seen, int) and seen >= CATCH_UP_TRIES):
                continue
            feed = feed or self._feed()
            res = self.final_day(feed, d)
            if res == "ok":
                for name in NAMES:
                    s = summarise_day(name, d)
                    if s:
                        store_chain_day(name, d.isoformat(), s)
            elif res not in ("none", "missing", "kept"):
                break                                  # busy or refusing: the next quiet run tries again
            n += 1
        return n

    def chain_backfill(self, today: date, days: int = 130) -> int:
        """Summarise every recorded day not summarised yet (the recordings are kept a few months)."""
        n = 0
        from .data.calendar import is_trading_day
        for name in NAMES:
            have = chain_history(name)
            for back in range(1, days + 1):
                d = today - timedelta(days=back)
                if d.isoformat() in have or not is_trading_day("IN", d):
                    continue
                try:
                    s = summarise_day(name, d)
                except Exception:
                    s = None
                if s:
                    store_chain_day(name, d.isoformat(), s)
                    n += 1
        return n


class Job(news_job.Job):
    """Every five minutes: on a trading day from 18:40 India time, read the day's files until they're all in (every
    twenty minutes until 21:30, when it gives up for the day); the newsletter job's run marker (newsjob:positioning)
    remembers a finished day across restarts. At any other time it catches up on what an evening run missed (every
    twenty minutes while something is behind), and outside market hours it walks the archives back a few days."""

    status_key = "positioning"

    def __init__(self, runner: Runner):
        super().__init__()
        self.runner = runner
        self._tried = self._caught = self._finals = 0.0
        self.status.update(last_result=None, backfill=None, catch_up=None)

    @staticmethod
    def _behind(now: datetime) -> bool:
        """Whether the stored participant files or cash numbers are older than the latest trading day's."""
        exp = expected_day(now)
        if not exp:
            return False
        part, cash = latest("part", need="oi"), latest("cash", need="fii")
        return any(not got or got[0] < exp.isoformat() for got in (part, cash))

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="positioning").start()

    def tick(self, now: datetime) -> int:
        local = now.astimezone(IST)
        if self.runner.running:                  # an admin's run is going: wait for the next check
            return 0
        day = self.due("positioning", now, "Asia/Kolkata", PUBLISH_FROM, region="IN")
        if day and time.time() - self._tried >= RETRY_MINUTES * 60:
            self._tried = time.time()
            with memguard.heavy("positioning", force_release=True):      # the evening's files and option chains: one heavy job at a time (MEM-001)
                res = self.runner.run_day(day, now)
            self.status.update(last_run=now.isoformat(), last_result=res, last_error=None)
            finished = res["participants"] == "ok" and res["cash"] == "ok"
            if finished or local.strftime("%H:%M") >= PUBLISH_UNTIL:
                self.mark("positioning", day)
            return 0
        # any other time (a weekend, a holiday, after a restart), fill in what the evening run missed, every twenty minutes
        if not day and time.time() - self._caught >= RETRY_MINUTES * 60 and self._behind(now):
            self._caught = time.time()
            with memguard.heavy("positioning", force_release=True):
                self.status["catch_up"] = self.runner.catch_up(now)
            return 0
        hhmm = local.strftime("%H:%M")
        if not ("09:00" <= hhmm <= "15:45") and not (state().get("backfill") or {}).get("done"):
            with memguard.heavy("positioning", force_release=True):
                self.status["backfill"] = self.runner.backfill(local.date())
        elif not ("09:00" <= hhmm <= "18:30") and time.time() - self._finals >= RETRY_MINUTES * 60:
            self._finals = time.time()
            try:
                with memguard.heavy("positioning", force_release=True):
                    self.status["final_backfill"] = self.runner.final_backfill(local.date())
            except Exception as e:                 # one day's surprise never stops the job
                print("positioning: end-of-day chains", str(e)[:120])
        return 0
