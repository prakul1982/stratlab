"""The exchange's daily per-stock files, shared by the per-stock market desks: stock futures (stock_futures.py), stock
lending (slb.py) and margin-funded positions (mtf.py).

Each desk reads one trading day's files (the exchange's archive host, through the positioning feed's client: its
cookies, retry on a bot guard and its breaker), turns them into one small row per stock, and keeps:
- one row per day ({prefix}d:<YYYY-MM-DD> = {"rows": {symbol: row}, "meta": {...}}), for today's whole-market table;
- each stock's history in a few shards ({prefix}s:<n> = {symbol: [[day, ...point], ...]}), so one stock's year is one
  small read instead of a year of whole-market rows;
- the list of stored days ({prefix}days) and the desk's own state ({prefix}state: the last run, tries, the archive walk).

One job runs every desk: each evening after the files are out (retried every twenty minutes until they are), at any
other time it catches up on recent days a run missed, and outside market hours it walks the archive back a few days at
a time, politely paced. The cash market's closing prices (the exchange's cash bhavcopy) are read once per day for
every desk that needs them.

Facts and arithmetic only: nothing here reads a number as a signal."""
import csv
import gzip
import io
import json
import threading
import time
import zipfile
import zlib
from datetime import date, datetime, timedelta

from . import db, memguard
from .intel.net import SourceError, TTLCache, num
from .newsletter import job as news_job
from .positioning import IST, Feed, ist_now

ARCHIVE = "https://nsearchives.nseindia.com"
CASH_BHAV = ARCHIVE + "/content/cm/BhavCopy_NSE_CM_0_0_0_{ymd}_F_0000.csv.zip"
CATCH_UP_DAYS = 10            # recent trading days a missed run looks back over
CATCH_UP_TRIES = 3            # times a recent day is asked for before it's taken as not published
RETRY_DAYS = 10               # after that, asked once a day this many more times (a refusal can look like a missing file)
GAP_DAYS = 45                 # how far back a run looks for days missing since the newest stored one
BACKFILL_STEP = 6             # past days one archive walk reads, so a run never hammers the exchange
MISS_RUN = 6                  # trading days in a row the archive hasn't got: it's turning us away, not missing them
SHAPE = "wasn't in the expected shape"
RETRY_MINUTES = 20
PACE = 1.5                    # seconds between two archive files
QUIET = ("09:00", "15:45")    # the archive walk rests while the market is open
_cache = TTLCache(max_items=400, max_bytes=48 * 1024 * 1024)
_lock = threading.Lock()


def clear_cache():
    _cache.clear()


# ---------- reading files ----------
def unpack(data: bytes | None, want: str = ".csv") -> str | None:
    """A file's text from what the archive sent: a zip (its first member ending in `want`), a gzip, or plain text."""
    if data is None:
        return None
    if data[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                names = [n for n in z.namelist() if n.lower().endswith(want)] or z.namelist()
                if not names:
                    return None
                data = z.read(names[0])
        except zipfile.BadZipFile:
            return None
    elif data[:2] == b"\x1f\x8b":
        try:
            data = gzip.decompress(data)
        except OSError:
            return None
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return data.decode(enc).replace("\x00", "")
        except UnicodeDecodeError:
            continue
    return None


class Files:
    """The exchange's archive files through the positioning feed (`Feed`): `text(url)` is the file's text, None when
    it isn't published (404, or a page instead of the file); an outage or a refusal raises SourceError."""

    def __init__(self, feed: Feed, sleep=time.sleep, pace: float = PACE):
        self.feed, self.sleep, self.pace = feed, sleep, pace
        self._asked = 0

    def text(self, url: str, want: str = ".csv") -> str | None:
        if self._asked and self.pace:
            self.sleep(self.pace)
        self._asked += 1
        return unpack(self.feed.raw(url), want)


def files_of(feed_fn, sleep=time.sleep, pace: float = PACE) -> Files:
    """Files from whatever main.py hands the desks: the exchange client (filings_feed, or its NSE part)."""
    f = feed_fn()
    if isinstance(f, Files):
        return f
    if not isinstance(f, Feed):
        f = Feed(getattr(f, "nse", f), sleep=sleep)
    return Files(f, sleep=sleep, pace=pace)


def dmy(d: date) -> str:
    return d.strftime("%d%m%Y")


def rows_of(text: str) -> list[dict]:
    """A CSV's rows with stripped header names and values."""
    reader = csv.DictReader(io.StringIO(text))
    return [{str(k or "").strip(): str(v or "").strip() for k, v in r.items() if k is not None} for r in reader]


def cash_rows(text: str) -> dict[str, dict]:
    """The cash market's common bhavcopy: {symbol: {"close", "prev", "series", "open", "high", "low"}} for the equity series (EQ, BE, BZ, SM,
    ST) and the units of REITs and InvITs (RR, IV), which trade like shares (LIVE9B-025: an InvIT's dividend row had no price or
    yield). A file without that shape is an error."""
    out: dict[str, dict] = {}
    rows = rows_of(text)
    if rows and "TckrSymb" not in rows[0]:
        raise ValueError("not the cash bhavcopy")
    for r in rows:
        sym, series = r.get("TckrSymb", "").upper(), r.get("SctySrs", "").upper()
        if not sym or series not in ("EQ", "BE", "BZ", "SM", "ST", "RR", "IV"):
            continue
        close = num(r.get("ClsPric")) or num(r.get("LastPric"))
        if close is None or close <= 0:
            continue
        if sym in out and out[sym]["series"] == "EQ":
            continue                                    # a stock's main line wins over its other series
        # the session's high and low too, so a 52-week range moved to that close takes in the day's own extremes (LIVE11B-012)
        out[sym] = {"close": close, "prev": num(r.get("PrvsClsgPric")), "series": series, "open": num(r.get("OpnPric")),
                    "high": num(r.get("HghPric")), "low": num(r.get("LwPric"))}
    return out


WEEK52 = ARCHIVE + "/content/CM_52_wk_High_low_{dmy}.csv"
_W52_DATES = ("%d-%b-%Y", "%d-%m-%Y", "%Y-%m-%d", "%d %b %Y", "%d/%m/%Y")


def _w52_day(v: str) -> str | None:
    v = str(v or "").strip().title()
    for f in _W52_DATES:
        try:
            return datetime.strptime(v, f).date().isoformat()
        except ValueError:
            continue
    return None


def week52_rows(text: str) -> dict[str, list]:
    """The exchange's daily 52-week high and low report: {symbol: [high, its day, low, its day]} for the equity series
    (the main EQ line wins). The file opens with a disclaimer and the day it is for; its figures are adjusted for bonus
    issues, splits and rights, as the broker's daily candles are. A file without that shape is an error."""
    lines = (text or "").splitlines()
    start = next((i for i, ln in enumerate(lines) if "SYMBOL" in ln.upper() and "52" in ln), None)
    if start is None:
        raise ValueError("not the 52-week high and low report")
    rows = rows_of("\n".join(lines[start:]))
    if not rows:
        return {}
    cols = list(rows[0])

    def col(word: str, dated: bool) -> str | None:
        for c in cols:
            u = c.upper()
            if word in u and "52" in u and (("DATE" in u or u.endswith("_DT") or u.endswith(" DT")) == dated):
                return c
        return None
    hi, hi_d, lo, lo_d = col("HIGH", False), col("HIGH", True), col("LOW", False), col("LOW", True)
    if not hi or not lo:
        raise ValueError("not the 52-week high and low report")
    out: dict[str, list] = {}
    for r in rows:
        sym, series = r.get("SYMBOL", "").upper(), r.get("SERIES", "EQ").upper()
        h, lw = num(r.get(hi)), num(r.get(lo))
        if not sym or series not in ("EQ", "BE", "BZ", "SM", "ST") or not h or not lw or h <= 0 or lw <= 0:
            continue
        if sym in out and out[sym][4] == "EQ":
            continue
        out[sym] = [h, _w52_day(r.get(hi_d) or "") if hi_d else None, lw, _w52_day(r.get(lo_d) or "") if lo_d else None, series]
    return {k: v[:4] for k, v in out.items()}


def week52(files: Files, day: date) -> dict[str, list] | None:
    """The 52-week high and low report of a day; None when it isn't published."""
    text = files.text(WEEK52.format(dmy=dmy(day)))
    if text is None:
        return None
    try:
        return week52_rows(text)
    except ValueError:
        raise SourceError("the exchange", "The exchange's 52-week high and low report wasn't in the expected shape.") from None


def cash_closes(files: Files, day: date) -> dict[str, dict] | None:
    """A day's cash-market closes, read once and kept in memory for every desk that needs them; None when the file
    isn't published."""
    key = ("cash", day.isoformat())
    hit = _cache.get(key)
    if hit is not None:
        return hit or None
    text = files.text(CASH_BHAV.format(ymd=day.strftime("%Y%m%d")))
    if text is None:
        _cache.set(key, {}, 600)
        return None
    try:
        got = cash_rows(text)
    except ValueError:
        raise SourceError("the exchange", "The exchange's cash bhavcopy wasn't in the expected shape.") from None
    _cache.set(key, got, 6 * 3600)
    return got


# ---------- storage ----------
def _load(key: str, default, ttl: float = 300):
    hit = _cache.get(("k", key))
    if hit is not None:
        return hit
    try:
        v = db.json_value(db.get_setting(key), default)
    except Exception:
        return default
    _cache.set(("k", key), v, ttl)
    return v


def _save(key: str, value):
    db.set_setting(key, json.dumps(value, separators=(",", ":")))
    _cache.set(("k", key), value, 300)


class DayStore:
    """One desk's days, kept as described above. `point(row)` is what a stock's history keeps for one day (a short
    list); `keep` is how many trading days are kept."""

    def __init__(self, prefix: str, keep: int, point=None, shards: int = 16, rows_keep: int | None = None):
        self.prefix, self.keep, self.shards = prefix, keep, shards
        # rows_keep: how many of the newest days also keep their whole day record (every stock's full row). The stock series (`point`) go back `keep`
        # days; a full record is read for the latest day and the one before it only, so the older ones are not stored (O3: a year of series
        # without a year of full records, which were ten times the size)
        self.rows_keep = min(rows_keep, keep) if rows_keep else keep
        self.point = point or (lambda row: row)

    def _shard(self, symbol: str) -> str:
        return f"{self.prefix}s:{zlib.crc32(symbol.encode()) % self.shards}"

    def days(self) -> list[str]:
        return [d for d in _load(self.prefix + "days", {}).get("days") or [] if isinstance(d, str)]

    def get(self, day: str) -> dict | None:
        rec = _load(f"{self.prefix}d:{day}", {}, 3600)
        return rec if rec.get("rows") is not None else None

    def latest(self, before: str | None = None) -> tuple[str, dict] | None:
        for d in reversed(self.days()):
            if before is None or d < before:
                rec = self.get(d)
                if rec:
                    return d, rec
        return None

    def has(self, day: str) -> bool:
        return day in set(self.days())

    def put(self, day: str, rows: dict, meta: dict | None = None):
        self.put_many([(day, rows, meta or {})])

    def put_many(self, items: list[tuple[str, dict, dict]]):
        """Store several days at once: each day's row, then every shard touched once."""
        if not items:
            return
        with _lock:
            idx = db.json_value(db.get_setting(self.prefix + "days"), {})
            days = sorted(set(idx.get("days") or []) | {d for d, _, _ in items})
            drop = days[:-self.keep] if len(days) > self.keep else []
            days = days[len(drop):]
            # the newest `rows_keep` days keep a full record; the ones before them are left unwritten, and those already stored are deleted once
            rows_from = days[-self.rows_keep] if len(days) > self.rows_keep else (days[0] if days else None)
            for day, rows, meta in items:
                if rows_from and day >= rows_from:
                    _save(f"{self.prefix}d:{day}", {"rows": rows, "meta": meta or {}})
            cut = days[0] if days else None
            by_shard: dict[str, dict[str, dict[str, list]]] = {}
            for day, rows, _ in items:
                for sym, row in rows.items():
                    p = self.point(row)
                    if p is not None:
                        by_shard.setdefault(self._shard(sym), {}).setdefault(sym, {})[day] = p
            touched = set(by_shard)
            if drop:
                touched |= {f"{self.prefix}s:{i}" for i in range(self.shards)}
            for key in sorted(touched):
                cur = db.json_value(db.get_setting(key), {})
                for sym, new in by_shard.get(key, {}).items():
                    old = {s[0]: s[1:] for s in cur.get(sym) or [] if isinstance(s, list) and s}
                    old.update({d: list(p) for d, p in new.items()})
                    cur[sym] = [[d, *old[d]] for d in sorted(old)]
                if cut:
                    cur = {s: kept for s, ser in cur.items() if (kept := [x for x in ser if x[0] >= cut])}
                _save(key, cur)
            was_from = idx.get("rows_from")
            _save(self.prefix + "days", {"days": days, "rows_from": rows_from})
            # full records that fell out of the window: the days dropped from the store, and (once) the days between the old window and the new
            gone = list(drop)
            if rows_from and self.rows_keep < self.keep:
                gone += [d for d in days if d < rows_from and (was_from is None or d >= was_from or d in {x for x, _, _ in items})]
            for d in gone:
                try:
                    db.delete_setting(f"{self.prefix}d:{d}")
                except Exception:
                    pass
                _cache.set(("k", f"{self.prefix}d:{d}"), {}, 60)

    def series(self, symbol: str, since: str | None = None) -> list[list]:
        """One stock's stored points, oldest first: [[day, ...point], ...]."""
        ser = _load(self._shard(symbol), {}).get(symbol) or []
        return [s for s in ser if isinstance(s, list) and s and (not since or s[0] >= since)]

    def all_series(self) -> dict[str, list[list]]:
        """Every stock's points (the whole-market table's streaks): every shard, cached."""
        out = {}
        for i in range(self.shards):
            out.update(_load(f"{self.prefix}s:{i}", {}))
        return out

    def state(self) -> dict:
        return _load(self.prefix + "state", {})

    def set_state(self, **parts):
        with _lock:
            st = db.json_value(db.get_setting(self.prefix + "state"), {})
            st.update(parts)
            _save(self.prefix + "state", st)


# ---------- the days ----------
def trading(d: date) -> bool:
    from .data.calendar import is_trading_day
    return is_trading_day("IN", d)


def prev_trading(d: date) -> date:
    d -= timedelta(days=1)
    for _ in range(15):
        if trading(d):
            return d
        d -= timedelta(days=1)
    return d


def expected(now: datetime, ready_at: str, lag: int = 0) -> date | None:
    """The newest trading day whose file should be out by `now`: today after `ready_at` (India time), else the trading
    day before; `lag` trading days further back for a file published a day late (the margin trading disclosure)."""
    local = now.astimezone(IST)
    d = local.date() if local.strftime("%H:%M") >= ready_at else local.date() - timedelta(days=1)
    for _ in range(15):
        if trading(d):
            break
        d -= timedelta(days=1)
    else:
        return None
    for _ in range(lag):
        d = prev_trading(d)
    return d


def day_words(iso: str | None) -> str:
    try:
        d = date.fromisoformat(str(iso)[:10])
    except ValueError:
        return str(iso or "")
    return f"{d.day} {d:%b %Y}"


def status(desk, now: datetime | None = None) -> dict:
    """Whether the newest stored day is the one expected, and a line on why not: for the pages' "as of" line."""
    now = now or ist_now()
    exp = expected(now, desk.ready_at, desk.lag)
    got = desk.store.days()
    have = got[-1] if got else None
    st = desk.store.state()
    out = {"as_of": have, "expected": exp.isoformat() if exp else None, "days": len(got), "first": got[0] if got else None,
           "checked": st.get("checked"), "error": st.get("error"),
           "backfill_done": bool((st.get("backfill") or {}).get("done")), "backfill_target": desk.backfill_days}
    if have and exp and have >= exp.isoformat():
        out["status"], out["reason"] = "ok", None
    elif st.get("error"):
        out["status"] = "pending" if have else "none"
        out["reason"] = f"The last try ({day_words(st.get('checked'))}, {str(st.get('checked'))[11:16]} IST) didn't get it: {st['error']}"
    elif not have:
        out["status"] = "none"
        out["reason"] = (f"Not read yet. StratLab reads the exchange's {desk.what} each trading evening once it's published, "
                         f"and catches up within {RETRY_MINUTES} minutes when a run was missed.")
    else:
        out["status"] = "pending"
        missing = missing_days(have, exp) if exp else 0
        out["missing"] = missing
        if missing > 1:
            # more than the one day still to come: the stored figures are older than they look (R43A-003: "Data up to
            # 30 Sep" beside "hasn't published 15 Oct's … yet", with 1 to 14 Oct missing too)
            out["reason"] = (f"The figures are from {day_words(have)}: the {desk.what} for the {missing} trading days since, up to "
                             f"{day_words(exp.isoformat())}, hasn't been read yet. StratLab keeps trying each evening.")
        else:
            out["reason"] = f"The exchange hasn't published {day_words(exp.isoformat() if exp else None)}'s {desk.what} yet."
    return out


def missing_days(have: str, exp: date) -> int:
    """How many trading days after `have` up to and including `exp` aren't stored."""
    try:
        d = date.fromisoformat(str(have)[:10])
    except ValueError:
        return 0
    n = 0
    while d < exp and n < 400:
        d += timedelta(days=1)
        if trading(d):
            n += 1
    return n


def mine(uid: str, limit: int = 120) -> tuple[list[str], list[str]]:
    """(the user's Indian holdings, largest first; their Indian watchlist), as exchange symbols, at most `limit` all told."""
    ok = lambda s: bool(s) and len(s) <= 20 and all(ch.isalnum() or ch in "&-" for ch in s)     # noqa: E731
    try:
        from . import holdings
        held = [s.upper() for s in holdings.symbols(uid)]
    except Exception:
        held = []
    try:
        from .intel.filings import watchlist_symbols
        watch = [s.upper() for s in watchlist_symbols(uid, "IN")]
    except Exception:
        watch = []
    held = [s for s in dict.fromkeys(held) if ok(s)][:limit]
    watch = [s for s in dict.fromkeys(watch) if ok(s) and s not in held][:max(0, limit - len(held))]
    return held, watch


def quantities(uid: str) -> dict[str, float]:
    """How many of each Indian share the user holds (My Holdings), by symbol: a desk's figures against their own shares."""
    try:
        from . import holdings
        out: dict[str, float] = {}
        for i in holdings.indian(holdings.load(uid)["items"]):
            out[i["symbol"].upper()] = out.get(i["symbol"].upper(), 0) + float(i.get("qty") or 0)
        return out
    except Exception:
        return {}


# ---------- the desks and the run ----------
class Desk:
    """One kind of daily file. A desk says where its days are kept (`store`), when the file is out (`ready_at`,
    India time, `lag` trading days late), how far back the archive is walked (`backfill_days`), and reads one day:
    `read(files, day)` -> (rows, meta), or None when the day's file isn't published. `after(day, rows, prev_rows)`
    returns the alert events of a newly stored newest day."""
    name = "desk"
    what = "file"
    ready_at = "19:00"
    lag = 0
    backfill_days = 120
    store: DayStore

    def read(self, files: Files, day: date) -> tuple[dict, dict] | None:
        raise NotImplementedError

    def after(self, day: str, rows: dict, prev: dict | None) -> list[dict]:
        return []


class Runner:
    """Reads the desks' days: the newest ones a run missed (catch_up) and the archive, a few days at a time (backfill).
    Every day is stored as soon as it's read, so a stop half-way loses nothing."""

    def __init__(self, desks: list[Desk], feed_fn, sleep=time.sleep, pace: float = PACE, fire=None):
        self.desks = {d.name: d for d in desks}
        self.feed_fn, self.sleep, self.pace = feed_fn, sleep, pace
        self.fire = fire or (lambda events, now: 0)
        self.running = False

    def _files(self) -> Files:
        return files_of(self.feed_fn, self.sleep, self.pace)

    def _read(self, desk: Desk, files: Files, day: date) -> tuple[str, tuple | None]:
        try:
            got = desk.read(files, day)
        except SourceError as e:
            return str(e)[:200], None
        except (ValueError, KeyError, TypeError) as e:
            return f"The exchange's {desk.what} wasn't in the expected shape ({str(e)[:80]}).", None
        if got is None:
            return "missing", None
        return "ok", (day.isoformat(), got[0], got[1])

    def read_day(self, desk: Desk, files: Files, day: date) -> str:
        """Read and store one day: "ok", "missing" (not published) or the error, in a line."""
        r, got = self._read(desk, files, day)
        if got:
            desk.store.put_many([got])
        return r

    def catch_up(self, desk: Desk, now: datetime | None = None) -> dict:
        """The recent trading days the store hasn't got, newest first; then the newest day's alerts (see alert)."""
        now = now or ist_now()
        exp = expected(now, desk.ready_at, desk.lag)
        if not exp:
            return {}
        st = desk.store.state()
        tries = dict(st.get("tries") or {})
        tried_on = dict(st.get("tried_on") or {})
        today = now.astimezone(IST).date().isoformat()
        days = desk.store.days()
        have = set(days)
        res: dict = {}
        files = None
        d = exp
        # back to the newest stored day when that is older than the usual window, so a gap is filled (R43A-003: margin
        # funding stopped at 30 Sep while 1 to 14 Oct were published), at most GAP_DAYS back
        stop = exp - timedelta(days=CATCH_UP_DAYS)
        if days:
            try:
                stop = max(min(stop, date.fromisoformat(days[-1])), exp - timedelta(days=GAP_DAYS))
            except ValueError:
                pass
        self.running = True
        try:
            while d > stop:
                key = d.isoformat()
                # a day taken as not published after CATCH_UP_TRIES is asked again once a day, up to RETRY_DAYS times: a
                # refusal that looks like a missing file (a page in place of the file) mustn't lose the day for good
                due = tries.get(key, 0) < CATCH_UP_TRIES or (tried_on.get(key, "") < today and tries.get(key, 0) < CATCH_UP_TRIES + RETRY_DAYS)
                if trading(d) and key not in have and due:
                    files = files or self._files()
                    r = self.read_day(desk, files, d)
                    res[key] = r
                    if r == "missing":
                        tries[key] = tries.get(key, 0) + 1
                        tried_on[key] = today
                    elif r != "ok":
                        break                           # busy or refusing: the next run tries again
                d -= timedelta(days=1)
        finally:
            self.running = False
        stamp = now.astimezone(IST).isoformat(timespec="minutes")
        bad = next((r for r in res.values() if r not in ("ok", "missing")), None)
        cut = (exp - timedelta(days=GAP_DAYS)).isoformat()
        desk.store.set_state(checked=stamp if res else st.get("checked"), error=bad if res else st.get("error"),
                             tries={k: v for k, v in tries.items() if k > cut},
                             tried_on={k: v for k, v in tried_on.items() if k > cut})
        try:
            n = self.alert(desk, exp, now, fresh=res.get(exp.isoformat()) == "ok")
            if n:
                res["alerts"] = n
        except Exception as e:
            print(f"{desk.name}: alerts", str(e)[:160])
        return res

    def alert(self, desk: Desk, day: date, now: datetime, fresh: bool = False) -> int | None:
        """Fire a stored day's alerts once (None: not stored, or already fired). Marked after firing, so a run that died
        between storing the day and firing fires them on the next pass (each alert skips what it already sent). A store
        from before the marker counts its newest day as fired, unless this run just stored it."""
        key = day.isoformat()
        st = desk.store.state()
        rec = desk.store.get(key) if st.get("fired") != key else None
        if rec is None:
            return None
        if "fired" not in st and not fresh:
            desk.store.set_state(fired=key)
            return None
        prev = desk.store.latest(before=key)
        events = desk.after(key, rec.get("rows") or {}, (prev[1].get("rows") if prev else None))
        n = self.fire(events, now) if events else 0
        n, failed = n if isinstance(n, tuple) else (n, 0)
        if not failed:                      # a user it failed for gets it next pass (each alert remembers what it sent)
            desk.store.set_state(fired=key)
        return n

    def deep(self, desk: Desk, today: date, now: datetime | None = None) -> dict:
        """A desk's long history, a few archive files at a time (see the desk's own `deep`)."""
        self.running = True
        try:
            return desk.deep(self._files(), today, now)
        finally:
            self.running = False

    def backfill(self, desk: Desk, today: date, step: int = BACKFILL_STEP, days: int | None = None) -> dict:
        """Read up to `step` more past days, walking back from the oldest one tried; done when it reaches the desk's
        depth. Five days in a row the archive hasn't got is the archive turning us away: the next run tries them again
        (three times), then passes them by."""
        days = desk.backfill_days if days is None else days
        st = desk.store.state()
        bf = dict(st.get("backfill") or {})
        if bf.get("done"):
            return bf
        stop = today - timedelta(days=int(days * 7 / 5) + 10)       # trading days to calendar days, with holidays
        d = date.fromisoformat(bf["next"]) if bf.get("next") else prev_trading(today)
        have = set(desk.store.days())
        read, misses, streak = 0, 0, None
        stuck = dict(bf.get("stuck") or {})
        files = None
        batch: list[tuple] = []
        self.running = True
        try:
            while d >= stop and read < step:
                if trading(d) and d.isoformat() not in have:
                    files = files or self._files()
                    r, got = self._read(desk, files, d)
                    if got:
                        batch.append(got)
                    if r not in ("ok", "missing") and SHAPE in r:
                        # a day whose file this reader can't make sense of, twice: passed by, said in the state, and the walk goes on
                        # (LIVE2: MTF's walk stopped for good at a revised file on 18 Aug and the chart's history began the day after)
                        bad = dict(bf.get("bad") or {})
                        bad[d.isoformat()] = bad.get(d.isoformat(), 0) + 1
                        bf["bad"] = bad
                        if bad[d.isoformat()] < 2:
                            bf["error"] = r
                            break
                        r = "missing"
                    if r not in ("ok", "missing"):
                        bf["error"] = r
                        break
                    read += 1
                    bf["read"] = bf.get("read", 0) + (r == "ok")
                    misses, streak = (misses + 1, streak or d) if r == "missing" else (0, None)
                    if misses >= MISS_RUN and stuck.get(streak.isoformat(), 0) < 3:
                        stuck = {streak.isoformat(): stuck.get(streak.isoformat(), 0) + 1}
                        bf["stuck"] = stuck
                        bf["error"] = f"The archive had none of {MISS_RUN} trading days in a row from {day_words(streak.isoformat())}; trying again later."
                        d = streak
                        break
                d -= timedelta(days=1)
            else:
                bf.pop("error", None)
        finally:
            desk.store.put_many(batch)                  # the days read so far, every shard written once
            self.running = False
        bf["next"] = d.isoformat()
        if d < stop or len(desk.store.days()) >= desk.store.keep:
            bf["done"] = True
        desk.store.set_state(backfill=bf)
        return bf


class Job(news_job.Job):
    """Every five minutes, for each desk: when the newest expected day isn't stored, read it (at most every twenty
    minutes, so an evening before publication asks a few times, then again after); outside market hours, walk the
    archive back a few days. A restart loses nothing: what's stored says what's left."""

    def __init__(self, runner: Runner):
        super().__init__("stock-desks")
        self.runner = runner
        self._tried: dict[str, float] = {}
        self.status.update(desks={})

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="stock-desks").start()

    def tick(self, now: datetime) -> int:
        if self.runner.running:
            return 0
        local = now.astimezone(IST)
        hhmm = local.strftime("%H:%M")
        self.status["last_error"] = None            # what this pass finds wrong, never an earlier pass's (it stood until a restart)
        for name, desk in self.runner.desks.items():
            try:
                exp = expected(now, desk.ready_at, desk.lag)
                days = desk.store.days()
                behind = exp is not None and (not days or days[-1] < exp.isoformat())
                if behind and time.time() - self._tried.get(name, 0.0) >= RETRY_MINUTES * 60:
                    self._tried[name] = time.time()
                    with memguard.heavy("stock-desks", force_release=True):        # the evening's exchange files, one heavy job at a time (MEM-001)
                        self.status["desks"][name] = {"catch_up": self.runner.catch_up(desk, now), "at": now.isoformat()}
                    continue
                if exp is not None and desk.store.get(exp.isoformat()) and desk.store.state().get("fired") != exp.isoformat():
                    try:                    # a stored day whose alerts are owed; the walk back goes on whatever comes of them
                        self.status["desks"].setdefault(name, {})["alerts"] = self.runner.alert(desk, exp, now)
                    except Exception as e:
                        self.status["last_error"] = f"{name}: {str(e)[:180]}"
                if not (QUIET[0] <= hhmm <= QUIET[1]) and not (desk.store.state().get("backfill") or {}).get("done"):
                    with memguard.heavy("stock-desks", force_release=True):
                        self.status["desks"].setdefault(name, {})["backfill"] = self.runner.backfill(desk, local.date())
                elif not (QUIET[0] <= hhmm <= QUIET[1]) and hasattr(desk, "deep"):
                    # the long history (O2), once the daily window's walk is done: a few files a run, then each new day
                    with memguard.heavy("stock-desks", force_release=True):
                        self.status["desks"].setdefault(name, {})["deep"] = self.runner.deep(desk, local.date(), now)
            except Exception as e:
                self.status["last_error"] = f"{name}: {str(e)[:180]}"
        self.status["last_run"] = now.isoformat(timespec="minutes")
        return 0
