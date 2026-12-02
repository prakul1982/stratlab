"""End-of-day option prices for options backtests: the exchanges' daily F&O files (the bhavcopy), read on demand.

Every trading day the exchange publishes one file with every F&O contract's open, high, low, close, settlement price and
open interest. A backtest needs, for one underlying, each trading day of its period; this module reads those days the
first time a backtest asks for them and keeps them, so the next backtest over the same days reads nothing.

Where the files come from (the same client the stock futures desk reads today's file with, exchange_days.Files: the
exchange's cookies, the retry on a bot guard, its breaker and the archive host fallbacks of intel/nse_archive.py):
- NSE from 8 Jul 2024: the common bhavcopy (UDiFF, BhavCopy_NSE_FO_..._F_0000.csv.zip), with each contract's lot size
  (NewBrdLotQty) and the underlying's close (UndrlygPric);
- NSE before that: the old derivatives bhavcopy (foDDMONYYYYbhav.csv.zip), without either: the lot is read off the open
  interest (every strike's open interest is a whole number of lots, as options/recorded.py reads it);
- BSE (SENSEX) from BSE_FROM: BSE's common bhavcopy in the same UDiFF columns. BSE published no such file before it, so a
  SENSEX backtest starts there.
On a contract's expiry day both formats write the underlying's final settlement price in the settlement column of the
expiring options: that is what an option held to expiry is settled against.

What is kept (bounded, PREFIX keys in the market data store): for each underlying and month, each day's expiries within
MAX_EXPIRY_DAYS and strikes within BAND of the underlying, each strike as [close, settlement, open interest, contracts
traded] for the call and the put, the expiry's lot and the underlying's close. Kept months are dropped least recently used
first once they pass CAP_BYTES. Nothing reads the exchange on a clock: a fetch runs only while a backtest is waiting for it,
one at a time, paced like the stock desks (exchange_days.PACE).

Facts as published and arithmetic on them only."""
from __future__ import annotations

import base64
import csv
import io
import json
import math
import threading
import time
import zlib
from datetime import date, datetime, timedelta

from .. import db
from ..intel.net import SourceError, TTLCache
from . import greeks as G

ARCHIVE = "https://nsearchives.nseindia.com"            # exchange_days.ARCHIVE (the archive host fallbacks apply to it)
NSE_NEW = ARCHIVE + "/content/fo/BhavCopy_NSE_FO_0_0_0_{ymd}_F_0000.csv.zip"      # the stock futures desk's FO_BHAV
NSE_OLD = ARCHIVE + "/content/historical/DERIVATIVES/{y}/{mon}/fo{dd}{mon}{y}bhav.csv.zip"
BSE_NEW = "https://www.bseindia.com/download/Bhavcopy/Derivative/BhavCopy_BSE_FO_0_0_0_{ymd}_F_0000.CSV"
UDIFF_FROM = date(2024, 7, 8)          # NSE's first common (UDiFF) F&O bhavcopy; the old file stops on 5 Jul 2024
BSE_FROM = date(2024, 1, 1)            # BSE's first F&O bhavcopy in these columns (checked 2 Dec 2026: 29 Dec 2023 has none)
FIRST_DAY = date(2020, 1, 1)           # the earliest day a backtest can start
MAX_DAYS = 3 * 366 + 1                 # the longest period one backtest asks for (about 750 trading days)
MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")

# the underlyings: an index's exchange, else a stock option on NSE
INDICES = {"NIFTY": "NFO", "BANKNIFTY": "NFO", "FINNIFTY": "NFO", "SENSEX": "BFO"}
INDEX_FROM = {"FINNIFTY": date(2021, 1, 11)}       # FINNIFTY options were first listed on 11 Jan 2021
MAX_EXPIRY_DAYS = 100                  # expiries kept: within this many calendar days of the day (weeklies and three monthlies)
BAND = {"index": 0.15, "stock": 0.25}  # strikes kept: within this share of the underlying's close
PREFIX = "optbt:"
MONTH_KEY = PREFIX + "m:{u}:{ym}"      # {day: one day's chains}, packed
INDEX_KEY = PREFIX + "idx"             # {"m": {"U:YYYY-MM": {"bytes", "used"}}, "miss": {"NSE"|"BSE": [days without a file]}}
CAP_BYTES = 40 * 1024 * 1024
SAVE_EVERY = 5                         # days a fetch reads before it writes the month it is in
SOURCE_NAME = "the exchanges' daily F&O files (bhavcopy): NSE, and BSE for SENSEX"
_cache = TTLCache(max_items=120, max_bytes=64 * 1024 * 1024)      # unpacked months, read by backtests
_lock = threading.Lock()


def forget():
    """Drop the months read into memory (tests, a store switched under the app)."""
    _cache.clear()


def kind_of(name: str) -> str:
    return "index" if name in INDICES else "stock"


def exchange_of(name: str) -> str:
    return INDICES.get(name, "NFO")


def first_day(name: str) -> date:
    """The earliest day a backtest of `name` can start: BSE's first common file for SENSEX, FINNIFTY's listing."""
    return max(FIRST_DAY, BSE_FROM if exchange_of(name) == "BFO" else FIRST_DAY, INDEX_FROM.get(name, FIRST_DAY))


# ---------- the files ----------
def urls_for(name: str, d: date) -> list[str]:
    """The addresses of a day's file, in the order to ask them: the common file from its first day, else the old one."""
    if exchange_of(name) == "BFO":
        return [BSE_NEW.format(ymd=d.strftime("%Y%m%d"))] if d >= BSE_FROM else []
    new = NSE_NEW.format(ymd=d.strftime("%Y%m%d"))
    mon = MONTHS[d.month - 1]
    old = NSE_OLD.format(y=d.year, mon=mon, dd=f"{d.day:02d}")
    return [new, old] if d >= UDIFF_FROM else [old, new]


def _day_iso(v: str) -> str | None:
    s = str(v or "").strip()
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%m-%Y", "%d-%B-%Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _f(v) -> float | None:
    try:
        x = float(str(v).strip().replace(",", ""))
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def read_file(text: str, names) -> tuple[str | None, dict[str, dict[str, dict]]]:
    """A day's F&O file (either format) for some underlyings: (its trade day, {name: {expiry: expiry's data}}), each
    expiry {"lot", "lot_from": "file"|"oi"|None, "spot", "fut", "settle_under", "rows": {strike: {"CE": [close, settle, oi,
    traded], "PE": [...]}}}. `settle_under` is set on the expiry's own day: the underlying's final settlement price."""
    want = {str(n).upper() for n in names}
    reader = csv.reader(io.StringIO(text))
    try:
        head = [h.strip() for h in next(reader)]
    except StopIteration:
        return None, {}
    col = {h: i for i, h in enumerate(head)}
    udiff = "FinInstrmTp" in col
    if not udiff and "INSTRUMENT" not in col:
        raise ValueError("not an F&O bhavcopy")
    if udiff:
        # the actual expiry where the file states one (a contract whose expiry day became a holiday expires the day before)
        exp_col = "FininstrmActlXpryDt" if "FininstrmActlXpryDt" in col else "XpryDt"
        c = {k: col.get(v) for k, v in dict(tp="FinInstrmTp", sym="TckrSymb", exp=exp_col, k="StrkPric", opt="OptnTp",
                                                close="ClsPric", settle="SttlmPric", oi="OpnIntrst", vol="TtlTradgVol",
                                                lot="NewBrdLotQty", under="UndrlygPric", day="TradDt").items()}
        opts, futs = {"IDO", "STO"}, {"IDF", "STF"}
    else:
        c = {k: col.get(v) for k, v in dict(tp="INSTRUMENT", sym="SYMBOL", exp="EXPIRY_DT", k="STRIKE_PR", opt="OPTION_TYP",
                                                close="CLOSE", settle="SETTLE_PR", oi="OPEN_INT", vol="CONTRACTS",
                                                lot=None, under=None, day="TIMESTAMP").items()}
        opts, futs = {"OPTIDX", "OPTSTK"}, {"FUTIDX", "FUTSTK"}
    n = len(head)
    get = lambda r, k: r[c[k]].strip() if c.get(k) is not None and c[k] < len(r) else ""     # noqa: E731
    out: dict[str, dict[str, dict]] = {}
    day = None
    for r in reader:
        if len(r) < min(n, 10):
            continue
        sym = get(r, "sym").upper()
        if sym not in want:
            continue
        tp = get(r, "tp")
        if tp not in opts and tp not in futs:
            continue
        exp = _day_iso(get(r, "exp"))
        if not exp and udiff:
            exp = _day_iso(r[col["XpryDt"]]) if col.get("XpryDt") is not None and col["XpryDt"] < len(r) else None
        if not exp:
            continue
        day = day or _day_iso(get(r, "day"))
        e = out.setdefault(sym, {}).setdefault(exp, {"lot": None, "lot_from": None, "spot": None, "fut": None,
                                                     "settle_under": None, "rows": {}, "_oi": []})
        lot = _f(get(r, "lot"))
        if lot and lot > 0 and not e["lot"]:
            e["lot"], e["lot_from"] = int(lot), "file"
        under = _f(get(r, "under"))
        if under and under > 0 and not e["spot"]:
            e["spot"] = under
        close, settle = _f(get(r, "close")), _f(get(r, "settle"))
        if tp in futs:
            e["fut"] = close or settle
            continue
        opt, k = get(r, "opt").upper(), _f(get(r, "k"))
        if opt not in ("CE", "PE") or not k or k <= 0:
            continue
        oi, vol = int(_f(get(r, "oi")) or 0), int(_f(get(r, "vol")) or 0)
        e["rows"].setdefault(k, {})[opt] = [close, settle, oi, vol]
        if oi > 0:
            e["_oi"].append(oi)
    for exps in out.values():
        for exp, e in exps.items():
            if day and exp == day:
                # the expiring options' settlement column is the underlying's final settlement price on their last day
                vals = [x[1] for side in e["rows"].values() for x in side.values() if x[1]]
                e["settle_under"] = max(set(vals), key=vals.count) if vals else None
            if not e["lot"]:
                lot = lot_from_oi(e["_oi"])
                if lot:
                    e["lot"], e["lot_from"] = lot, "oi"
            del e["_oi"]
    return day, out


def lot_from_oi(ois: list[int]) -> int | None:
    """The lot from open interest: every contract's open interest is a whole number of lots, so their greatest common
    divisor is the lot (as options/recorded.py reads a recorded chain's). None with too few to tell."""
    ois = [int(v) for v in ois if v and v > 0]
    if len(ois) < 6:
        return None
    g = 0
    for v in ois:
        g = math.gcd(g, v)
    return g if g > 1 else None


def reference(e: dict) -> float | None:
    """The underlying's level for an expiry: the close the file states, else the futures' close, else put-call parity."""
    if e.get("spot"):
        return e["spot"]
    if e.get("fut"):
        return e["fut"]
    k, c, p = _parity_pair(e["rows"])
    return k + (c - p) if k else None


def _parity_pair(rows: dict) -> tuple[float | None, float, float]:
    """The strike where the call and the put closes are nearest each other (both priced): (strike, call, put)."""
    best = None
    for k, side in rows.items():
        ce, pe = side.get("CE"), side.get("PE")
        if not ce or not pe or not ce[0] or not pe[0]:
            continue
        traded = bool(ce[3] and pe[3])
        key = (not traded, abs(ce[0] - pe[0]))
        if best is None or key < best[0]:
            best = (key, k, ce[0], pe[0])
    return (best[1], best[2], best[3]) if best else (None, 0.0, 0.0)


def trim(day: str, exps: dict[str, dict], name: str) -> dict[str, dict]:
    """What is kept of one underlying's day: expiries from the day to MAX_EXPIRY_DAYS on, strikes within BAND of the
    underlying (all of an expiring one's strikes are its own day's settlement, so they are kept within the band too)."""
    d0 = date.fromisoformat(day)
    near = sorted(e for e in exps if e >= day)
    ref = None
    for e in near:
        ref = reference(exps[e])
        if ref:
            break
    band = BAND[kind_of(name)]
    out = {}
    for e in near:
        if (date.fromisoformat(e) - d0).days > MAX_EXPIRY_DAYS:
            continue
        x = exps[e]
        rows = {k: v for k, v in x["rows"].items() if not ref or abs(k / ref - 1) <= band}
        if not rows:
            continue
        out[e] = {**x, "rows": rows}
    return out


def pack_day(exps: dict[str, dict]) -> dict:
    """One day's kept chains in the stored shape: {expiry: [lot, lot_from, spot, fut, settle_under, [[strike, ce..., pe...]]]},
    a missing side as nulls."""
    def side(v):
        return [round(v[0], 2) if v[0] is not None else None, round(v[1], 2) if v[1] is not None else None, v[2], v[3]] if v else [None] * 4
    return {e: [x["lot"], x["lot_from"], x["spot"], x["fut"], x["settle_under"],
                [[k, *side(s.get("CE")), *side(s.get("PE"))] for k, s in sorted(x["rows"].items())]] for e, x in exps.items()}


def unpack_day(raw: dict) -> dict[str, dict]:
    out = {}
    for e, (lot, lot_from, spot, fut, settle_under, rows) in raw.items():
        r = {}
        for row in rows:
            k = float(row[0])
            s = {}
            if row[1] is not None or row[2] is not None:
                s["CE"] = row[1:5]
            if row[5] is not None or row[6] is not None:
                s["PE"] = row[5:9]
            r[k] = s
        out[e] = {"lot": lot, "lot_from": lot_from, "spot": spot, "fut": fut, "settle_under": settle_under, "rows": r}
    return out


def _encode(obj) -> str:
    return base64.b85encode(zlib.compress(json.dumps(obj, separators=(",", ":")).encode(), 9)).decode()


def _decode(s: str):
    return json.loads(zlib.decompress(base64.b85decode(s.encode())).decode())


# ---------- the store ----------
def _index() -> dict:
    got = db.json_value(db.get_setting(INDEX_KEY), {})
    got = got if isinstance(got, dict) else {}
    got.setdefault("m", {})
    got.setdefault("miss", {})
    return got


def month_of(day: str) -> str:
    return day[:7]


def read_month(name: str, ym: str) -> dict[str, dict]:
    """A kept month of one underlying: {day: {expiry: data}} (unpacked)."""
    key = (name, ym)
    hit = _cache.get(key)
    if hit is not None:
        return hit
    raw = db.get_setting(MONTH_KEY.format(u=name, ym=ym))
    days = {}
    if raw:
        try:
            days = {d: unpack_day(v) for d, v in _decode(raw).items()}
        except Exception:
            days = {}
    _cache.set(key, days, 3600)
    return days


def write_month(name: str, ym: str, days: dict[str, dict]) -> None:
    """Keep a month (its days already unpacked) and note it in the index; drop the least recently used months past CAP_BYTES."""
    packed = _encode({d: pack_day(v) for d, v in sorted(days.items())})
    db.set_setting(MONTH_KEY.format(u=name, ym=ym), packed)
    _cache.set((name, ym), days, 3600)
    now = datetime.utcnow().isoformat(timespec="seconds")

    def change(raw):
        ix = db.json_value(raw, {}) if raw else {}
        ix = ix if isinstance(ix, dict) else {}
        ix.setdefault("m", {})[f"{name}:{ym}"] = {"bytes": len(packed), "used": now, "days": len(days)}
        ix.setdefault("miss", {})
        return json.dumps(ix)
    ix = db.json_value(db.update_setting(INDEX_KEY, change), {})
    _evict(ix, keep={f"{name}:{ym}"})


def _evict(ix: dict, keep: set[str]) -> list[str]:
    months = ix.get("m") or {}
    total = sum(int(v.get("bytes") or 0) for v in months.values())
    if total <= CAP_BYTES:
        return []
    dropped = []
    for mk, v in sorted(months.items(), key=lambda kv: kv[1].get("used") or ""):
        if total <= CAP_BYTES:
            break
        if mk in keep:
            continue
        name, ym = mk.rsplit(":", 1)
        db.delete_setting(MONTH_KEY.format(u=name, ym=ym))
        _cache.set((name, ym), None, 1)
        total -= int(v.get("bytes") or 0)
        dropped.append(mk)
    if dropped:
        def change(raw):
            x = db.json_value(raw, {}) if raw else {}
            for mk in dropped:
                (x.get("m") or {}).pop(mk, None)
            return json.dumps(x)
        db.update_setting(INDEX_KEY, change)
    return dropped


def touch(name: str, months: list[str]) -> None:
    """Mark months as just used, so the eviction keeps them longest."""
    now = datetime.utcnow().isoformat(timespec="seconds")

    def change(raw):
        x = db.json_value(raw, {}) if raw else {}
        m = x.setdefault("m", {})
        for ym in months:
            if f"{name}:{ym}" in m:
                m[f"{name}:{ym}"]["used"] = now
        return json.dumps(x)
    try:
        db.update_setting(INDEX_KEY, change)
    except Exception:
        pass


def kept_days(name: str, days: list[str]) -> dict[str, dict]:
    """The kept chains of the days asked for that are kept: {day: {expiry: data}}."""
    out = {}
    for ym in sorted({month_of(d) for d in days}):
        m = read_month(name, ym)
        for d in days:
            if month_of(d) == ym and d in m:
                out[d] = m[d]
    return out


def missing(name: str, days: list[str]) -> list[str]:
    """Of `days`, the ones neither kept nor known to have no file."""
    have = set()
    for ym in sorted({month_of(d) for d in days}):
        have |= set(read_month(name, ym))
    miss = set(_index()["miss"].get("BSE" if exchange_of(name) == "BFO" else "NSE") or [])
    return [d for d in days if d not in have and d not in miss]


def note_missing(exchange: str, day: str) -> None:
    def change(raw):
        x = db.json_value(raw, {}) if raw else {}
        lst = x.setdefault("miss", {}).setdefault(exchange, [])
        if day not in lst:
            lst.append(day)
            del lst[:-400]
        x.setdefault("m", {})
        return json.dumps(x)
    db.update_setting(INDEX_KEY, change)


def usage() -> dict:
    """What is kept: bytes, months and days per underlying, against the cap (for Admin and the backtest page)."""
    ix = _index()
    per: dict[str, dict] = {}
    for mk, v in ix["m"].items():
        name, ym = mk.rsplit(":", 1)
        p = per.setdefault(name, {"bytes": 0, "months": 0, "days": 0, "first": ym, "last": ym})
        p["bytes"] += int(v.get("bytes") or 0)
        p["months"] += 1
        p["days"] += int(v.get("days") or 0)
        p["first"], p["last"] = min(p["first"], ym), max(p["last"], ym)
    return {"bytes": sum(p["bytes"] for p in per.values()), "cap": CAP_BYTES, "underlyings": per}


# ---------- reading days ----------
class Source:
    """Where a day's file text comes from: the exchange client's archive files for NSE (exchange_days.Files) and BSE's
    download host for SENSEX. `text(url)` is None when the file isn't published; an outage raises SourceError."""

    def __init__(self, nse_files, bse_get=None, sleep=time.sleep, pace: float = 1.5):
        self.nse, self.bse_get, self.sleep, self.pace = nse_files, bse_get, sleep, pace
        self._asked = 0

    def text(self, url: str) -> str | None:
        if "bseindia.com" in url:
            if not self.bse_get:
                return None
            if self._asked and self.pace:
                self.sleep(self.pace)
            self._asked += 1
            raw = self.bse_get(url)
            from ..exchange_days import unpack
            return unpack(raw) if raw is not None else None
        self._asked += 1
        return self.nse.text(url)


def read_day(source, name: str, d: date) -> tuple[str, dict | None]:
    """One day of one underlying from its file: ("ok", kept chains), ("none", None) when no file is published for the day,
    ("shape", None) when the file wasn't one."""
    shape = False
    for url in urls_for(name, d):
        text = source.text(url)
        if text is None:
            continue
        try:
            got_day, chains = read_file(text, [name])
        except ValueError:
            shape = True
            continue
        if got_day and got_day != d.isoformat():
            continue                             # another day's file under this name
        exps = chains.get(name) or {}
        return "ok", trim(d.isoformat(), exps, name)
    return ("shape" if shape else "none"), None


# ---------- the on-demand fetch ----------
class Fetcher:
    """Reads the days a backtest is waiting for, one underlying at a time, in a thread that ends when they are read.
    `source_fn()` gives a Source. The state says what it is reading and how far it has got, for the page's progress line."""

    def __init__(self, source_fn, sleep=time.sleep):
        self.source_fn, self.sleep = source_fn, sleep
        self.state: dict = {"running": False}
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def status(self) -> dict:
        return dict(self.state)

    def start(self, name: str, days: list[str], wait: bool = False) -> dict:
        """Start reading `days` of `name` (those not kept), unless a read is already running: then its state says what
        it is reading. With `wait`, read them now in this thread (tests, the sample script)."""
        with self._lock:
            if self.state.get("running"):
                return self.status()
            todo = missing(name, days)
            self.state = {"running": bool(todo), "name": name, "total": len(todo), "done": 0, "failed": 0, "none": 0,
                          "started": time.time(), "error": None, "first": todo[0] if todo else None,
                          "last": todo[-1] if todo else None}
            if not todo:
                return self.status()
            if wait:
                self._run(name, todo)
                return self.status()
            self._thread = threading.Thread(target=self._run, args=(name, todo), daemon=True, name="optbt-fetch")
            self._thread.start()
            return self.status()

    def _run(self, name: str, todo: list[str]):
        ex = "BSE" if exchange_of(name) == "BFO" else "NSE"
        pending: dict[str, dict[str, dict]] = {}

        def save(ym):
            have = dict(read_month(name, ym))
            have.update(pending.pop(ym))
            write_month(name, ym, have)
        try:
            source = self.source_fn()
            misses_in_row = 0
            for i, d in enumerate(todo):
                try:
                    how, got = read_day(source, name, date.fromisoformat(d))
                except SourceError as e:
                    self.state["error"] = str(e)[:200]
                    self.state["failed"] += 1
                    if self.state["failed"] >= 3:
                        break
                    self.sleep(5)
                    continue
                if how == "ok":
                    misses_in_row = 0
                    pending.setdefault(month_of(d), {})[d] = got or {}
                    if len(pending[month_of(d)]) >= SAVE_EVERY:
                        save(month_of(d))
                elif how == "none":
                    misses_in_row += 1
                    self.state["none"] += 1
                    if misses_in_row >= 6:            # days in a row without a file: the archive is turning us away
                        self.state["error"] = "The exchange's archive didn't send the files; try again later."
                        break
                    note_missing(ex, d)
                for ym in [m for m in pending if m < month_of(d)]:
                    save(ym)
                self.state["done"] = i + 1
        except Exception as e:                      # a store or parse failure: say so, keep what was read
            self.state["error"] = str(e)[:200]
        finally:
            for ym in list(pending):
                try:
                    save(ym)
                except Exception as e:
                    self.state["error"] = str(e)[:200]
            self.state["running"] = False
            self.state["ended"] = time.time()


def default_source() -> Source:
    """The live source: the exchange client main.py hands the stock desks, and its BSE client for SENSEX."""
    from .. import exchange_days as X
    from .. import main
    feed = main.filings_feed
    nse = X.files_of(lambda: feed)

    def bse_get(url: str) -> bytes | None:
        bse = getattr(feed, "bse", None)
        http = getattr(bse, "http", None)
        if http is None:
            return None
        import httpx
        try:
            r = http.get(url, headers={"Referer": "https://www.bseindia.com/", "Accept": "text/csv,*/*"})
        except httpx.HTTPError as e:
            raise SourceError("the exchange", f"Couldn't reach BSE's files ({e.__class__.__name__}).", busy=True) from None
        if r.status_code == 404 or b"<html" in r.content[:500].lower():
            return None
        if r.status_code >= 400:
            raise SourceError("the exchange", f"BSE's file was refused ({r.status_code}).", busy=r.status_code in (401, 403, 429))
        return r.content
    return Source(nse, bse_get)


FETCHER = Fetcher(default_source)


# ---------- a day's chain, for the backtest ----------
def close_time(day: str) -> datetime:
    """When a day's closing prices stand for: the day's settlement time (data/sessions.py)."""
    d = date.fromisoformat(day)
    from ..data import sessions
    return datetime.combine(d, sessions.settle_at(d), G.IST)


def forward_of(day: str, expiry: str, e: dict, r: float = G.RATE) -> float | None:
    """The expiry's forward on the day: put-call parity at the strike where the call and put closes are nearest each other
    (both traded where possible); the underlying's close when no strike has both."""
    if expiry <= day:
        return e.get("settle_under") or e.get("spot") or reference(e)
    t = G.years_to(expiry, close_time(day))
    k, c, p = _parity_pair(e["rows"])
    if k and t > 0:
        f = G.parity_forward(k, c, p, t, r)
        ref = e.get("spot") or e.get("fut")
        if f > 0 and (not ref or abs(f / ref - 1) < 0.2):
            return f
    return e.get("spot") or e.get("fut") or reference(e)
