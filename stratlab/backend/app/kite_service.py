"""Zerodha Kite Connect: daily login, instruments, historical candles, live ticks.

NOTE: this uses ONE Kite subscription for the whole app. Check Zerodha's API terms and
exchange data rules before serving this data to paying users. All data access goes
through this file so it can be swapped for a licensed vendor later."""
import math
import secrets
import threading
import re
import time
from array import array
from datetime import date, datetime, time as dtime, timedelta
from zoneinfo import ZoneInfo

from kiteconnect import KiteConnect, KiteTicker
from kiteconnect.exceptions import TokenException

from .config import settings
from . import db, last_session, name_search
from .columns import Columns, each
from .candles import whole_candles

IST = ZoneInfo("Asia/Kolkata")
# our timeframe -> (kite interval, max days per request, candles per trading day)
INTERVALS = {"1d": ("day", 1900, 1), "1h": ("60minute", 380, 7), "15m": ("15minute", 190, 25), "5m": ("5minute", 95, 75),
             "1m": ("minute", 60, 375)}          # 1m: the chart's own (MW-1); a minute request reaches back 60 days at most
DEFAULT_SYMBOLS = [("NSE", "NIFTY 50"), ("NSE", "NIFTY BANK")]


NSE_SERIES = ("BE", "BZ", "SM", "ST", "SZ")     # trade-to-trade, z-group and SME series, on the broker as SYMBOL-BE…
UNIT_SERIES = ("GB", "RR", "IV")                # gold bonds, REITs and InvITs, when a file gives the symbol without them


def norm_name(n: str | None) -> str:
    """A company name for matching across exchanges: lower case, without Ltd, Limited, India and the like."""
    n = re.sub(r"[^a-z0-9 ]", " ", (n or "").lower())
    return " ".join(w for w in n.split() if w not in ("ltd", "limited", "the", "co", "company", "india", "inds", "industries"))


class Listing:
    """The day's instruments in the broker's order: NSE's stocks and indices, the F&O contracts, the BSE-only companies. mem253: read like the
    list of dicts it was; the stocks and indices (some twelve thousand) are still dicts, the contracts (some hundred thousand) are kept by
    column (app/columns.py) and given as a dict when one is read."""

    def __init__(self, nse: list[dict], fno, bse: list[dict]):
        self.nse, self.fno, self.bse = nse, fno if isinstance(fno, Columns) else Columns(fno), bse
        self.cash = nse + bse

    @classmethod
    def of(cls, rows) -> "Listing":
        return rows if isinstance(rows, cls) else cls([r for r in rows if not r.get("fno")], [r for r in rows if r.get("fno")], [])

    def __len__(self) -> int:
        return len(self.nse) + len(self.fno) + len(self.bse)

    def __iter__(self):
        yield from self.nse
        yield from self.fno
        yield from self.bse


class ByToken:
    """The day's instruments by their token."""

    def __init__(self, inst: Listing):
        self._cash, self._fno = {r["token"]: r for r in inst.cash}, inst.fno

    def get(self, token: int, default=None) -> dict | None:
        hit = self._cash.get(token)
        return hit if hit is not None else (self._fno.find("token", token) if len(self._fno) else None) or default

    def __getitem__(self, token: int) -> dict:
        hit = self.get(token)
        if hit is None:
            raise KeyError(token)
        return hit


def bse_only_rows(raw: list[dict], nse_rows: list[dict]) -> list[dict]:
    """BSE equities that aren't on NSE too (a company on both is the NSE one): matched by symbol and by name."""
    syms = {r["symbol"].upper() for r in nse_rows if r["exchange"] == "NSE"}
    names = {norm_name(r["name"]) for r in nse_rows if r["exchange"] == "NSE" and r["type"] == "EQ"}
    out = []
    for x in raw:
        ts, code = str(x.get("tradingsymbol") or ""), str(x.get("exchange_token") or "")
        if x.get("instrument_type") != "EQ" or x.get("segment") != "BSE" or not ts or not code.isdigit():
            continue
        if ts.upper() in syms or norm_name(x.get("name")) in names:
            continue
        if int(code) >= 600000 or norm_name(x.get("name")) in ("", code):
            continue                            # 6xxxxx-9xxxxx are bonds, bills and other debt, not companies
        if not_company(x.get("name")):
            continue                            # ETFs, mutual fund units, REITs and InvITs trade like shares but aren't companies
        out.append(x)
    # one row per scrip code: the broker's list can carry a company twice, once under its trading symbol and once under its
    # bare code (RHFL and 540709, both 540709), which made two suggestions with one key and left a stale one in the list
    # under every later search (DD-004); the one with a real trading symbol stays
    by_code: dict[str, dict] = {}
    for x in out:
        code = str(x["exchange_token"])
        had = by_code.get(code)
        if had is None or (str(had["tradingsymbol"]) == code and str(x["tradingsymbol"]) != code):
            by_code[code] = x
    return [x for x in out if by_code[str(x["exchange_token"])] is x]


def bse_twin_codes(raw: list[dict], nse_rows: list[dict]) -> dict[str, str]:
    """{NSE symbol: its BSE scrip code} for the companies listed on both exchanges, from the broker's full BSE list: the
    same trading symbol, else the same company name (one NSE company only). bse_only_rows leaves these out of the list,
    so a BSE code typed for such a company (500325 for RELIANCE) found nothing (DD-003)."""
    nse = {r["symbol"].upper(): r for r in nse_rows if r["exchange"] == "NSE" and r["type"] == "EQ"}
    by_name: dict[str, list[str]] = {}
    for sym, r in nse.items():
        by_name.setdefault(norm_name(r["name"]), []).append(sym)
    out: dict[str, str] = {}
    for x in raw or []:
        ts, code = str(x.get("tradingsymbol") or "").upper(), str(x.get("exchange_token") or "")
        if x.get("instrument_type") != "EQ" or x.get("segment") != "BSE" or not ts or not code.isdigit() or int(code) >= 600000:
            continue
        names = by_name.get(norm_name(x.get("name")), [])
        sym = ts if ts in nse else names[0] if len(names) == 1 else None
        if sym:
            out.setdefault(sym, code)
    return out


def bse_code_in(raw: list[dict], symbol: str, name: str | None = None) -> str | None:
    """The BSE scrip code of a company in Kite's full BSE list: the same trading symbol, else the same company name
    (BSE's equity rows, not its debt, which has codes from 600000)."""
    sym, want = str(symbol or "").strip().upper(), norm_name(name)
    by_name = None
    for ts, code, kind, segment, called in each(raw or [], "tradingsymbol", "exchange_token", "instrument_type", "segment", "name"):
        ts, code = str(ts or ""), str(code or "")
        if kind != "EQ" or segment != "BSE" or not ts or not code.isdigit() or int(code) >= 600000:
            continue
        if ts.upper() == sym:
            return code
        if want and by_name is None and norm_name(called) == want:
            by_name = code
    return by_name


# names of what BSE lists as equity but isn't a company: exchange-traded funds ("Nifty 50 ETF", "...Momen.Quali. 100ETF",
# "Gold Exchange Traded Fund", "...BeES"), mutual fund units, and real-estate and infrastructure trusts
NOT_COMPANY = re.compile(r"(?<![a-z])ETFs?\b|exchange traded|\bBeES\b|\bmutual fund\b|\bMF\b|fund of funds|\bFoF\b|"
                         r"\bInvIT\b|\bREIT\b|investment trust|real estate trust|infrastructure trust|\btrust\s*$", re.I)


def not_company(name) -> bool:
    """A fund or trust by its name; anything named "... Ltd" is a company whatever else it says ("Rajkot Investment
    Trust Ltd")."""
    n = str(name or "").strip()
    return bool(NOT_COMPANY.search(n)) and not re.search(r"\b(?:ltd|limited)\.?$", n, re.I)


def today_ist() -> str:
    return datetime.now(IST).date().isoformat()


def ist_date():
    """Today in India. The server's own clock is UTC, where "today" is still yesterday until 5:30 am IST."""
    return datetime.now(IST).date()


RESET_HOUR = 6        # Zerodha expires every token at about 6 am India time the next morning


CANCELLED_KEY = "kite_token_cancelled"      # the mark (token_mark) of a data-login token Zerodha has refused, for every container


def token_mark(tok: str | None) -> str:
    """A short fingerprint of an access token, to note which one was refused without storing it twice."""
    import hashlib
    return hashlib.sha256(str(tok or "").encode()).hexdigest()[:16] if tok else ""


def login_ends(now: datetime | None = None) -> datetime:
    """When Zerodha ends a token that is live now: the next 6 am in India."""
    now = (now or datetime.now(IST)).astimezone(IST)
    end = now.replace(hour=RESET_HOUR, minute=0, second=0, microsecond=0)
    return end if now < end else end + timedelta(days=1)


def token_valid(token_day: str | None, now: datetime | None = None) -> bool:
    """Today's token, or yesterday's until the 6 am reset (so the app doesn't go offline at midnight)."""
    now = (now or datetime.now(IST)).astimezone(IST)
    if not token_day:
        return False
    if token_day == now.date().isoformat():
        return True
    return now.hour < RESET_HOUR and token_day == (now.date() - timedelta(days=1)).isoformat()


_NO_NAMES: dict = {}


class KiteNotReady(Exception):
    pass


class KiteBusy(Exception):
    """The broker's request turns are booked further ahead than a caller can wait (a page's quote, not a job's read)."""


class _Guarded:
    """KiteConnect, noticing when Zerodha has cancelled the access token mid-day."""

    def __init__(self, inner, on_token_error):
        self._inner, self._on = inner, on_token_error

    def __getattr__(self, name):
        attr = getattr(self._inner, name)
        if not callable(attr) or name in ("generate_session", "login_url", "set_access_token"):
            return attr

        def call(*a, **kw):
            try:
                out = attr(*a, **kw)
            except TokenException as e:
                _health(False, "Zerodha cancelled the day's login")
                self._on(e)
                raise
            except Exception as e:
                # a request Zerodha answered with "no such instrument" or bad input is the broker answering; anything else (network,
                # its server, its rate limit) is a failed read (admin100: Data sources)
                _health(type(e).__name__ in ("InputException", "OrderException", "PermissionException"),
                        f"{type(e).__name__}: {str(e)[:120]}")
                raise
            _health(True)
            return out
        return call


def _health(ok: bool, error: str | None = None) -> None:
    """One call to the broker's API, for Admin's Data sources card. Never raises."""
    try:
        from . import source_health
        source_health.record("broker", ok, None if ok else error)
    except Exception:
        pass


class KiteService:
    # the exchange's list of companies, () -> {isin: [symbol, name]}, for search by full name and ISIN. Set by main.
    names_fn = None
    _reject_lock = threading.Lock()         # two calls refused at once are one event (R29B-006)

    def __init__(self):
        self.kite = _Guarded(KiteConnect(api_key=settings.KITE_API_KEY), self._token_rejected)
        self.invalid_reason: str | None = None
        self.on_invalid = None        # called once with a message when the token is cancelled
        self.access_token: str | None = None
        self.token_day: str | None = None
        self._lock = threading.Lock()
        self._last_call = 0.0
        self._inst: Listing | list[dict] = []
        self._by_token: ByToken | dict[int, dict] = {}
        self._inst_day: str | None = None
        self._raw: dict[str, tuple[str, list[dict]]] = {}      # exchange -> (day, Kite's raw instrument list): instruments_of
        self._idx: dict = {}
        self._idx_of: list | None = None
        self._names_of: tuple | None = None
        self._names_idx: dict = {}
        from .intel.net import SizedDict, TTLCache
        # mem257: candles are kept by column (app/columns.py), some 70 bytes each, and given as the dicts they were: as dicts they took some
        # 480, and the newest ones seen of each company sat outside every limit (up to 200 MB once the market audit had been round)
        self._cache = SizedDict(max_items=300, max_bytes=24 * 1024 * 1024)   # bounded, the market audit reads every company
        # (token, tf, continuous) -> (when, the newest candles seen), so no answer ends before them
        self._tails = TTLCache(max_items=2000, max_bytes=12 * 1024 * 1024)
        self.login_state: str | None = None
        self.session_close: dict[int, str] = {}   # token -> "HH:MM" IST when its segment closes (commodity and currency futures)

    def set_session_close(self, token: int, hhmm: str | None):
        """A futures contract whose segment closes later than the stock market (currency 17:00, commodity 23:30 or 23:55 IST):
        its daily candle is read again after its own close, not the stock market's (R9R-005: a CDS candle read before
        17:00 was kept for six hours, so the check after the close still saw the day before)."""
        if hhmm:
            self.session_close[int(token)] = hhmm
        else:
            self.session_close.pop(int(token), None)

    # ---------- auth ----------
    def load_saved_token(self):
        tok, day = db.get_setting("kite_access_token"), db.get_setting("kite_token_day")
        if tok and token_valid(day):
            self._set_token(tok, day)
            if db.get_setting(CANCELLED_KEY) == token_mark(tok):
                self.invalid_reason = self._cancelled_words()    # refused before this restart: still refused

    def _set_token(self, tok: str, day: str):
        self.access_token, self.token_day = tok, day
        self.invalid_reason = None
        self.kite.set_access_token(tok)

    def _token_rejected(self, e):
        """Zerodha refused today's token, usually because the account logged in to this API key somewhere else.
        Go offline rather than failing every request, and don't log in again automatically: that would cancel
        the other login's token in turn."""
        with self._reject_lock:
            if not self.ready():
                return
            self.invalid_reason = self._cancelled_words()
            refused = self.access_token
        try:
            # the other containers and My Holdings' shared login (connect/kite_user.py) see it too: their copy of the token
            # is the same one, refused the same way (R46-001: Settings said "Connected" all day after it was cancelled)
            db.set_setting(CANCELLED_KEY, token_mark(refused))
        except Exception as x:
            print("could not note the cancelled token:", x)
        print("Kite token rejected:", e)
        if self.on_invalid:
            try:
                self.on_invalid(self.invalid_reason)
            except Exception as x:
                print("token alert failed:", x)

    def _cancelled_words(self) -> str:
        return (f"Zerodha cancelled today's Kite token at {datetime.now(IST):%H:%M} IST. Zerodha does that when the "
                               "same account logs in to this Kite Connect app somewhere else (another bot or script using the "
                               "same API key), and when its own daily reset ends the login. To log in again, open Admin → Data "
                               "and jobs and press \"Run the automatic login now\" (or log in by hand there).")

    def ready(self) -> bool:
        return bool(self.access_token) and token_valid(self.token_day) and not self.invalid_reason

    def login_url(self) -> str:
        self.login_state = secrets.token_urlsafe(16)
        from urllib.parse import quote
        return self.kite.login_url() + "&redirect_params=" + quote(f"state={self.login_state}")

    def complete_login(self, request_token: str, state: str | None):
        if not self.login_state or not secrets.compare_digest(str(state or "").encode(), self.login_state.encode()):
            raise PermissionError("Login state did not match. Start the login again.")
        self.login_state = None
        return self.accept_request_token(request_token)

    def accept_request_token(self, request_token: str) -> dict:
        """Swap a request token (from the manual or automatic login) for today's access token and save it."""
        data = self.kite.generate_session(request_token, api_secret=settings.KITE_API_SECRET)
        day = today_ist()
        self._set_token(data["access_token"], day)
        db.set_setting("kite_access_token", data["access_token"])
        db.set_setting("kite_token_day", day)
        self._inst_day = None
        self._raw.clear()                    # ...and the day's raw lists of the other exchanges (instruments_of), like _inst_day
        return data

    def _require(self):
        if self.invalid_reason:
            # when it comes back is added where the answer is sent (main.offline_when): every morning's reset ends the
            # login, and the automatic login brings it back with no one doing anything (R49-008)
            raise KiteNotReady("Indian market data is offline: the broker login has ended.")
        if not self.ready():
            raise KiteNotReady("Market data is offline. The admin needs to complete today's data login.")

    GAP = 0.36                # seconds between requests: Kite allows about 3 a second on most endpoints

    def _throttle(self):
        self._slot(None)

    def _slot(self, max_wait: float | None):
        """Wait for this caller's turn to send a request. Each caller books the next free turn under the lock and sleeps
        for it outside the lock, so callers go in the order they asked and the lock is held for microseconds. It used to
        sleep while holding the lock: every job's reads (the breadth round's quote batches, the option chains, candle reads)
        queued on it in no particular order, and a page's quote could wait behind all of them (R24-001: the India pulse
        took 12.6 s at 09:46 IST, the RELIANCE page's quote over 25 s). `max_wait`: a caller whose turn is further off than
        this gives up at once (KiteBusy) without booking one."""
        with self._lock:
            now = time.time()
            turn = max(now, self._last_call + self.GAP)
            if max_wait is not None and turn - now > max_wait:
                raise KiteBusy(f"The broker's feed is busy: the next request slot is {turn - now:.0f} s away.")
            self._last_call = turn
        wait = turn - time.time()
        if wait > 0:
            time.sleep(wait)

    # ---------- instruments ----------
    # rel224 (24 Dec: after a deploy the first Indian page took 15-30 s): every page that met the day's empty list fetched and unpacked its own
    # copy of some hundred thousand rows, all at once. One reads it; the others wait for that one
    _inst_lock = threading.RLock()

    def _has_instruments(self) -> bool:
        return bool(self._inst_day == today_ist() and self._inst)

    def _load_instruments(self):
        if self._has_instruments():
            return
        self._require()
        with self._inst_lock:
            if not self._has_instruments():
                self._read_instruments()

    def _read_instruments(self):
        nse, fno, bse = [], [], []
        for exch in ("NSE", "NFO", "BSE"):
            self._throttle()
            try:
                raw = self.kite.instruments(exch)
            except Exception as e:
                if exch != "BSE":
                    raise
                print("BSE instruments unavailable:", e)       # NSE and F&O still work
                continue
            if exch == "BSE":
                # the full list kept as instruments_of keeps it: bse_twin finds an NSE company's BSE listing in it, in every
                # process (not only the one whose stock-list pass calls instruments_of) and right after a login or IST midnight
                self._raw["BSE"] = (today_ist(), Columns.of(raw))
                raw = bse_only_rows(raw, nse)
            rows = {"NSE": nse, "NFO": fno, "BSE": bse}[exch]
            for x in raw:
                itype = x.get("instrument_type")
                if exch == "NSE" and itype != "EQ" and x.get("segment") != "INDICES":
                    continue
                token, lot = int(x["instrument_token"]), int(x.get("lot_size") or 1)
                rows.append({
                    "id": f"IN:{token}",
                    "token": token,
                    "symbol": x["tradingsymbol"],
                    "name": x.get("name") or x["tradingsymbol"],
                    "exchange": exch,
                    "type": "INDEX" if x.get("segment") == "INDICES" else itype,
                    "lot": lot,
                    "step": lot if exch == "NFO" else 1,
                    "expiry": x["expiry"].isoformat() if x.get("expiry") else None,
                    "strike": x.get("strike") or None,
                    "fno": exch == "NFO",
                    "market": "IN", "currency": "INR", "tz": "Asia/Kolkata",
                    **({"bse_code": str(x["exchange_token"])} if exch == "BSE" else {}),
                })
            raw = x = None                   # a hundred thousand rows as the client gave them: let go before the next list is asked for
            if exch == "NFO":
                fno = Columns(fno)
        inst = Listing(nse, fno, bse)
        self._inst, self._by_token = inst, ByToken(inst)
        self._inst_day = today_ist()

    def derivative_names(self) -> set[str]:
        """The underlyings the derivatives segment lists today (stock symbols and index names). A stock in this set
        closes through the closing auction (data/sessions.py)."""
        self._load_instruments()
        if getattr(self, "_deriv_of", None) is not self._inst:
            self._deriv, self._deriv_of = {str(n).upper() for n in (lambda f: f.column("name") if len(f) else ())(Listing.of(self._inst).fno)}, self._inst
        return self._deriv

    def instruments_of(self, exchange: str) -> list[dict]:
        """Kite's raw instrument list for one exchange (MCX commodities, the full BSE list), fetched once a day."""
        got = self.instruments_cached(exchange)
        if got is not None:
            return got
        self._require()
        self._throttle()
        rows = Columns.of(self.kite.instruments(exchange))
        self._raw[exchange] = (today_ist(), rows)
        return rows

    def instruments_cached(self, exchange: str) -> list[dict] | None:
        """Today's raw list for an exchange when it has been read already (never a request to the broker), else None."""
        hit = self._raw.get(exchange)
        return hit[1] if hit and hit[0] == today_ist() else None

    def ltp_key(self, key: str) -> float | None:
        """Last price for an "EXCHANGE:SYMBOL" key."""
        self._require()
        self._throttle()
        v = self.kite.ltp([key]).get(key)
        return v["last_price"] if v else None

    def quote_key(self, key: str) -> dict | None:
        """The day's quote for any "EXCHANGE:SYMBOL" key (a currency or commodity contract too): {"price", "open",
        "high", "low", "volume", "at"}, the time aware in India's zone; None when the broker has none."""
        self._require()
        self._throttle()
        v = (self.kite.quote([key]) or {}).get(key)
        if not v:
            return None
        ohlc = v.get("ohlc") or {}
        at = v.get("last_trade_time") or v.get("timestamp")
        if hasattr(at, "tzinfo") and at.tzinfo is None:
            at = at.replace(tzinfo=IST)
        return {"price": v.get("last_price"), "open": ohlc.get("open"), "high": ohlc.get("high"), "low": ohlc.get("low"),
                "volume": v.get("volume"), "at": at.isoformat() if hasattr(at, "isoformat") else None}

    def instrument(self, token: int) -> dict | None:
        self._load_instruments()
        return self._by_token.get(int(token))

    def kept_instrument(self, token: int) -> dict | None:
        """The instrument from the last list held in memory, whatever day it was read, without asking the broker: names a token while
        the data login is off (a stored daily test, LIVE11B-013). None when no list is held."""
        return self._by_token.get(int(token))

    def defaults(self) -> list[dict]:
        self._load_instruments()
        out = []
        for exch, sym in DEFAULT_SYMBOLS:
            out += [r for r in Listing.of(self._inst).cash if r["exchange"] == exch and r["symbol"] == sym][:1]
        return out

    ALIASES = name_search.ALIASES["IN"]      # short names people use ("RIL", "Airtel"), and renamed symbols
    INDEX_DERIVATIVES = {"NIFTY 50": "NIFTY", "NIFTY BANK": "BANKNIFTY", "NIFTY FIN SERVICE": "FINNIFTY",
                         "NIFTY MID SELECT": "MIDCPNIFTY"}

    def _names(self) -> "name_search.NameIndex":
        """The day's stocks, indices and BSE-only companies by symbol, name, short name, BSE code and ISIN. The
        exchange's own list of companies (`names_fn`: {isin: [symbol, name]}) adds each company's full name and ISIN
        beside the broker's shortened one ("APOLLO HOSPITALS ENTER. L"). Rebuilt when either list changes."""
        self._load_instruments()
        try:
            listed = (self.names_fn() if self.names_fn else None) or _NO_NAMES
        except Exception:
            listed = _NO_NAMES
        if not self._names_of or self._names_of[0] is not self._inst or self._names_of[1] is not listed:
            full = {}
            for isin, v in listed.items():
                if isinstance(v, (list, tuple)) and len(v) == 2 and v[0]:
                    full[str(v[0]).upper()] = (str(v[1] or ""), str(isin).upper())
            from . import universes
            boost = {s for p in universes.PRESETS["IN"] for s in p["symbols"]}
            inst = Listing.of(self._inst)
            rows = inst.cash
            base = lambda r: r["symbol"].split("-")[0] if r["exchange"] == "NSE" else r["symbol"]    # noqa: E731
            idx = name_search.NameIndex(
                rows, names=lambda r: [full[base(r)][0]] if base(r) in full and r["type"] == "EQ" else [],
                codes=lambda r: [r.get("bse_code"), full[base(r)][1] if base(r) in full and r["type"] == "EQ" else None],
                rank=lambda r: 0 if r["type"] == "INDEX" else 1 if r["type"] == "EQ" else 2, boost=boost, aliases=self.ALIASES)
            self._names_idx = {"idx": idx, "fno": inst.fno,
                               "full": {s: v[0] for s, v in full.items() if v[0]}}
            self._names_of = (self._inst, listed)
        return self._names_idx

    def company_name(self, symbol: str) -> str | None:
        """The company's full name from the exchange's list ("Apollo Hospitals Enterprise Limited"), when it's known."""
        return self._names()["full"].get(symbol.split("-")[0].upper())

    def search(self, q: str, allow_fno: bool, limit: int = 25) -> list[dict]:
        """Stocks, indices and (when allowed) futures and options for what's typed, best first (name_search's groups),
        each a copy with `match` (its group) and the company's full name where the exchange's list has it. Contracts
        come after the stock or index they're on: by symbol, or by the company's name ("hdfc bank" → HDFCBANK futures)."""
        q = q.strip()
        if len(q) < 2:
            return []
        n = self._names()
        hits = n["idx"].search(q, limit)
        full = n["full"]

        def shown(r, t):
            name = full.get(r["symbol"].split("-")[0].upper()) if r["type"] == "EQ" and r["exchange"] == "NSE" else None
            return {**r, "match": t, **({"name": name} if name else {})}
        out = [(t, 0, (k,), r) for k, (t, r) in enumerate(hits)]
        if allow_fno:
            qs = q.upper()
            seen = set()
            ranked = {"FUT": 2}                 # futures before options, as before
            for r in n["fno"].starting("symbol", qs, ("expiry", "token")) if len(n["fno"]) else ():
                seen.add(r["token"])
                t = name_search.EXACT if r["symbol"] == qs else name_search.SYMBOL
                out.append((t, 1, (ranked.get(r["type"], 3), r["expiry"] or "", r["symbol"]), r))
            if hits and hits[0][0] <= name_search.NAME:
                top = hits[0][1]
                under = self.INDEX_DERIVATIVES.get(top["symbol"], top["symbol"]) if top["type"] == "INDEX" else top["symbol"]
                for r in n["fno"].where("name", under.upper()) if len(n["fno"]) else ():
                    if r["token"] not in seen:
                        out.append((hits[0][0], 1, (ranked.get(r["type"], 3), r["expiry"] or "", r["symbol"]), r))
        out.sort(key=lambda x: x[:3])
        return [shown(r, t) for t, _, _, r in out[:limit]]

    def ltp(self, token: int) -> float | None:
        self._require()
        inst = self.instrument(token)
        key = f"{inst['exchange']}:{inst['symbol']}" if inst else str(token)
        self._throttle()
        data = self.kite.ltp([key])
        v = data.get(key) or data.get(str(token)) or next(iter(data.values()), None)
        return v["last_price"] if v else None

    def equity(self, symbol: str) -> dict | None:
        """A listed company's stock: on NSE by symbol (also when it trades in a restricted or SME series, which the
        broker lists as SYMBOL-BE, -BZ, -SM…), or listed only on BSE, by its BSE symbol or six-digit code."""
        hit = self.by_symbol(symbol)
        if hit and hit["type"] == "EQ":
            return hit
        symbol = symbol.strip().upper()
        for series in NSE_SERIES + UNIT_SERIES:
            hit = self.by_symbol(f"{symbol}-{series}")
            if hit and hit["type"] == "EQ":
                return hit
        idx = self._index()
        return idx["sym"].get(("BSE", symbol)) or idx["bse"].get(symbol)

    def equity_by_name(self, name: str) -> dict | None:
        """A listed company's stock by its name as a broker writes it ("Reliance Industries Ltd"): NSE first, then
        listed only on BSE. Only an exact match after dropping Ltd, Limited, India and the like."""
        want = norm_name(name)
        if not want:
            return None
        idx = self._index()
        return idx["name"].get(("NSE", want)) or idx["name"].get(("BSE", want))

    def equities_named_like(self, name: str, limit: int = 3) -> list[dict]:
        """Stocks whose name, as the broker writes it, starts like this one or is the start of it ("CARVER ROBOW" for "Carver
        Roboweld Limited": the broker shortens some BSE and SME names), the first word the same, NSE before BSE. For a caller that
        checks the stock is the one it means by another fact (a new listing's first trading day), never on its own."""
        want = norm_name(name)
        if len(want) < 8:
            return []
        first = want.split()[0]
        out = []
        for (exch, key), r in self._index()["name"].items():
            if len(key) >= 8 and key.split()[0] == first and key != want and (key.startswith(want) or want.startswith(key)):
                out.append((exch != "NSE", -len(key), r))
        return [r for *_, r in sorted(out, key=lambda x: x[:2])][:limit]

    def equities(self) -> list[dict]:
        """Every company's stock in the day's list: NSE (any series), then those listed only on BSE."""
        self._load_instruments()
        return [r for r in Listing.of(self._inst).cash if r["type"] == "EQ" and r["exchange"] in ("NSE", "BSE")]

    def by_symbol(self, symbol: str, exchange: str = "NSE") -> dict | None:
        """The cash stock or index with this trading symbol (or, asked of "NFO", the contract)."""
        idx, symbol = self._index(), symbol.strip().upper()
        if exchange == "NFO" and len(idx["fno"]):
            return idx["fno"].find("symbol", symbol)
        return idx["sym"].get((exchange, symbol))

    def _index(self) -> dict:
        """The day's instrument list by (exchange, symbol), BSE code and (exchange, company name) for equities, the
        first in the list winning as before. Built once per list: walking ~100,000 instruments (F&O included) for every
        lookup let a file of made-up holdings lines tie up the server for minutes."""
        self._load_instruments()
        inst = self._inst
        if self._idx_of is not inst:
            sym, bse, name = {}, {}, {}
            day = Listing.of(inst)
            for r in day.cash:
                sym.setdefault((r["exchange"], r["symbol"]), r)
                if r.get("bse_code"):
                    bse.setdefault(r["bse_code"], r)
                if r["type"] == "EQ" and r["exchange"] in ("NSE", "BSE"):
                    name.setdefault((r["exchange"], norm_name(r["name"])), r)
            self._idx, self._idx_of = {"sym": sym, "bse": bse, "name": name, "fno": day.fno}, inst
        return self._idx

    def quote(self, symbols: list[str], max_wait: float | None = None) -> dict[str, dict]:
        """Last price, day range and previous close for stocks (NSE symbols, or BSE-only symbols or codes), in one
        call (Kite allows 500). Answers are keyed by the symbol asked for. `max_wait`: a page's read gives up (KiteBusy)
        rather than wait longer than this for its turn behind the jobs' reads."""
        self._require()
        self._load_instruments()
        keys: dict[str, str] = {}
        also: dict[str, list[str]] = {}          # a second name asked for the same listing (SLOWCO and SLOWCO-BE)
        for s in symbols[:500]:
            s = s.strip().upper()
            if not s:
                continue
            hit = self.equity(s)
            # the listing as the broker names it: a BSE-only company, and an NSE stock in a restricted series (SYMBOL-BE,
            # -BZ, -SM…), asked for as NSE:SYMBOL got no answer (R24-003: All NSE counts the exchange's EQ and BE series, and
            # its BE stocks had no live price; 219 of its 2,563 were unread at 09:50 IST)
            key = f"{hit['exchange']}:{hit['symbol']}" if hit else f"NSE:{s}"
            if key in keys and keys[key] != s:
                also.setdefault(key, []).append(s)
            else:
                keys[key] = s
        if not keys:
            return {}
        self._throttle() if max_wait is None else self._slot(max_wait)
        data = self.kite.quote(list(keys))
        out = {}
        for k, v in data.items():
            ohlc = v.get("ohlc") or {}
            prev = ohlc.get("close") or None
            last = v.get("last_price")
            traded = v.get("last_trade_time")
            if hasattr(traded, "tzinfo") and traded.tzinfo is None:
                traded = traded.replace(tzinfo=IST)          # the broker's clock is India's: say so, so no reader's zone moves it
            prev = self._prev(k, traded, prev, ohlc.get("open") or None)
            row = {
                "price": last, "prev_close": prev, "open": ohlc.get("open"), "high": ohlc.get("high"),
                "low": ohlc.get("low"), "volume": v.get("volume"), "at": traded.isoformat() if hasattr(traded, "isoformat") else None,
                "change": (last - prev) if last is not None and prev else None,
                "change_pct": ((last / prev - 1) * 100) if last is not None and prev else None,
            }
            out[keys.get(k, k.split(":", 1)[1])] = row
            for other in also.get(k, []):
                out[other] = row
        return out

    def index_quotes(self, keys: list[str], max_wait: float | None = None) -> dict[str, dict]:
        """Indices' live levels by their quote keys ("NSE:NIFTY 50", "BSE:SENSEX"): the level, the day's range, the previous
        close and the change against it, and the time of the reading. BSE's indices aren't in the day's instrument list
        (only BSE-only companies are kept), so each answer's instrument token is kept for its candles (index_token).
        `max_wait`: KiteBusy when the next request turn is further off than that (see _slot)."""
        self._require()
        self._slot(max_wait)
        data = self.kite.quote(list(keys))
        tokens = self.__dict__.setdefault("_index_tokens", {})
        out = {}
        for k, v in data.items():
            if v.get("instrument_token"):
                tokens[k] = int(v["instrument_token"])
            ohlc = v.get("ohlc") or {}
            prev = ohlc.get("close") or None
            last = v.get("last_price")
            at = v.get("timestamp") or v.get("last_trade_time")
            if hasattr(at, "tzinfo") and at.tzinfo is None:
                at = at.replace(tzinfo=IST)
            out[k] = {"price": last, "prev_close": prev, "open": ohlc.get("open"), "high": ohlc.get("high"), "low": ohlc.get("low"),
                      "at": at.isoformat() if hasattr(at, "isoformat") else None, "token": v.get("instrument_token"),
                      "change": (last - prev) if last is not None and prev else None,
                      "change_pct": ((last / prev - 1) * 100) if last is not None and prev else None}
        return out

    def index_token(self, key: str) -> int | None:
        """The instrument token of an index by its quote key, from a quote of it (kept for the day's process)."""
        tokens = self.__dict__.setdefault("_index_tokens", {})
        if key not in tokens:
            self.index_quotes([key])
        return tokens.get(key)

    # ---------- historical candles ----------
    @whole_candles
    def history(self, token: int, tf: str, days: int, continuous: bool | None = None, ttl: float | None = None,
                store: bool = True, max_wait: float | None = None) -> list[dict]:
        """_history's candles with a demerger set level (demergers.level): one of the two doors every price history comes in by."""
        bars = self._history(token, tf, days, continuous=continuous, ttl=ttl, store=store, max_wait=max_wait)
        return self._level(token, bars)

    def _level(self, token, bars: list[dict]) -> list[dict]:
        try:
            from . import demergers
            who = demergers.share_of(self._by_token.get(int(token)))
            return demergers.level(*who, bars) if who else bars
        except Exception as e:                       # the candles as they are rather than none
            print("demergers in candles:", token, type(e).__name__, str(e)[:120])
            return bars

    def _history(self, token: int, tf: str, days: int, continuous: bool | None = None, ttl: float | None = None,
                 store: bool = True, max_wait: float | None = None) -> list[dict]:
        """Candles for a token. Futures on daily candles use Kite's continuous series unless told otherwise;
        `ttl` overrides how long a cached answer is reused (live polling wants fresh candles). `store=False` leaves
        the answer out of the cache (a whole-market read would push everything else out of it). `max_wait`: KiteBusy
        when the next request turn is further off than that (see _slot), for a page's read that must not queue behind jobs."""
        self._require()
        interval, chunk, _ = INTERVALS[tf]
        now = datetime.now(IST)
        if ttl is None:
            ttl = 6 * 3600 if tf == "1d" else 300
        if continuous is None:
            inst = self._by_token.get(int(token)) or {}
            continuous = inst.get("type") == "FUT" and tf == "1d"
        key = (token, tf, days, continuous)
        hit = self._cache.get(key)
        if hit is None and tf == "1d":
            hit = self._wider_copy(token, tf, days, continuous, now)
        own = self.session_close.get(int(token))
        out_at = self._close_out(now) if not own else self._close_out_at(now, own)
        open_at = self._open_at(token, now) if tf == "1d" else None
        # today's daily bar stored before the close landed holds a partial day: reused for a minute at most, only once
        # the market has opened on a trading day (weekends, holidays and before the open have no forming bar)
        if open_at and open_at <= time.time() and hit and hit[0] < out_at and hit[1] \
                and str(hit[1][-1]["t"])[:10] == now.date().isoformat():
            ttl = min(ttl, 60)
        # candles that end before the market's latest completed session are a stale copy, never served as current: they
        # are read again once a minute has passed (R41A: after a restart at 00:01 IST the broker's history ended on
        # Thursday's candle, kept for six hours as if it were Friday's, so "last close" and its change disagreed)
        market = self._market_of(token)
        lagging = market is not None and last_session.behind(hit[1] if hit else None, market, now)
        if hit and time.time() - hit[0] < ttl and not (tf == "1d" and hit[0] < out_at <= time.time()) \
                and not (open_at and hit[0] < open_at <= time.time()) \
                and not (lagging and time.time() - hit[0] >= self.BEHIND_RETRY):      # read before today's open: no today bar
            return self._official_days(token, tf, self._with_tail(token, tf, list(hit[1]), continuous=continuous))
        start = now - timedelta(days=days)
        out, frm = [], start
        while frm < now:
            to = min(frm + timedelta(days=chunk), now)
            self._slot(max_wait)
            rows = self.kite.historical_data(token, frm.replace(tzinfo=None), to.replace(tzinfo=None),
                                             interval, continuous=continuous)
            for r in rows:
                d = r["date"]
                if d.tzinfo is None:
                    d = d.replace(tzinfo=IST)
                out.append({"t": d.isoformat(), "o": float(r["open"]), "h": float(r["high"]),
                            "l": float(r["low"]), "c": float(r["close"]), "v": float(r.get("volume") or 0)})
            frm = to + timedelta(seconds=1)
        seen, dedup = set(), []
        for b in out:
            if b["t"] not in seen:
                seen.add(b["t"]); dedup.append(b)
        dedup = self._with_tail(token, tf, dedup, note=True, continuous=continuous)
        if market is not None and tf == "1d":
            dedup = self._with_latest_session(token, dedup, now)
            self._note_sessions(dedup)
        if not store:
            return self._official_days(token, tf, dedup)
        self._cache[key] = (time.time(), Columns.of(dedup))
        if len(self._cache) > 300:
            self._cache.pop(next(iter(self._cache)))
        return self._official_days(token, tf, dedup)

    @staticmethod
    def _note_sessions(bars: list[dict]) -> None:
        """The exchange's own daily candles dated on a weekend are special sessions (Diwali's Muhurat trading): noted so a
        series of sessions counts them (LIVE6-011)."""
        try:
            from .data.calendar import note_session
            for b in bars[-300:]:
                d = date.fromisoformat(str(b["t"])[:10])
                if d.weekday() >= 5:
                    note_session("IN", d)
        except Exception:
            pass

    BEHIND_RETRY = 60.0       # seconds a copy of candles that lacks the market's latest completed session is reused

    # ---------- one-minute candles, read in blocks (MW-1) ----------
    BLOCK_DAYS = 5                       # calendar days in one cached block of minute candles: one request to the broker
    BLOCK_LIVE = 15.0                    # seconds a block that holds today is reused: the forming candle comes from the ticks
    BLOCK_KEEP = 12 * 3600               # a block of past days is final: kept this long
    BLOCK_BYTES = 16 * 1024 * 1024       # all blocks together (memory is Railway's bill), shared by every viewer of an instrument; the least recently used go first
    BLOCK_FIELDS = 6                     # a block is kept as flat numbers (time, open, high, low, close, volume): 48 bytes a candle, not a dict of ~800 (MWR1-009: 16 MB held ten blocks, so ten charts made every scroll a request)

    def _blocks(self):
        b = self.__dict__.get("_block_cache")
        if b is None:
            from .intel.net import TTLCache          # least recently used, with a time to live, bounded by bytes
            b = self.__dict__["_block_cache"] = TTLCache(max_items=400, max_bytes=self.BLOCK_BYTES)
        return b

    def _unpack(self, flat) -> list[dict]:
        """The candles of a cached block (flat numbers) as the chart's rows."""
        n = self.BLOCK_FIELDS
        return [{"t": datetime.fromtimestamp(flat[i], IST).isoformat(), "o": flat[i + 1], "h": flat[i + 2], "l": flat[i + 3], "c": flat[i + 4], "v": flat[i + 5]}
                for i in range(0, len(flat), n)]

    @whole_candles
    def history_range(self, token: int, tf: str, start: datetime, end: datetime) -> list[dict]:
        """_range's candles with a demerger set level, one after these candles too: a page of older minutes is drawn beside the newer ones, and
        the gap is measured from the minutes on both sides of the ex-date (blocks every viewer shares)."""
        bars = self._level(token, self._range(token, tf, start, end))
        if not bars:
            return bars
        from . import demergers
        who = demergers.share_of(self._by_token.get(int(token)))
        for a in demergers.since(*who, str(bars[-1]["t"])[:10], datetime.now(IST).date().isoformat()) if who else ():
            day = datetime.combine(date.fromisoformat(a["ex_date"]), dtime(0, 0), IST)
            _, g = demergers._gap(self._range(token, tf, day - timedelta(days=demergers.LATE_DAYS), day + timedelta(days=demergers.LATE_DAYS)), a["ex_date"])
            f = demergers.factor(g["prev"], g["first"], a, g["high"]) if g else None
            if f is None:                            # its first price can't be read: nothing to set these level with
                return []
            if f != 1.0:
                bars = [{**b, **{x: b[x] * f for x in ("o", "h", "l", "c")}} for b in bars]
        return bars

    def _range(self, token: int, tf: str, start: datetime, end: datetime) -> list[dict]:
        """Candles of a token from `start` up to `end` (aware times), read in blocks of BLOCK_DAYS calendar days that every
        viewer of the instrument shares: scrolling a minute chart back asks for one more block, never for the years in
        between, and two people on the same chart cost one request. Each block is one request, paced with the rest of the
        feed's reads (_throttle, about three a second). A block holding today is read again after BLOCK_LIVE seconds."""
        self._require()
        interval, chunk, _ = INTERVALS[tf]
        if self.BLOCK_DAYS > chunk:
            raise ValueError("a block is longer than one request can read")
        cache, now = self._blocks(), datetime.now(IST)
        day0 = start.astimezone(IST).date().toordinal()
        day1 = end.astimezone(IST).date().toordinal()
        out: list[dict] = []
        first = day0 - day0 % self.BLOCK_DAYS
        for lo in range(first, day1 + 1, self.BLOCK_DAYS):
            hi = lo + self.BLOCK_DAYS
            live = hi > now.date().toordinal()
            key = (int(token), tf, lo)
            bars = cache.get(key)
            if bars is None:
                frm = datetime.combine(date.fromordinal(lo), dtime(0, 0))
                to = datetime.combine(date.fromordinal(hi - 1), dtime(23, 59, 59))
                self._throttle()
                rows = self.kite.historical_data(token, frm, min(to, now.replace(tzinfo=None)), interval, continuous=False)
                flat = array("d")
                for r in rows:
                    d = r["date"] if r["date"].tzinfo else r["date"].replace(tzinfo=IST)
                    flat.extend((d.timestamp(), float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"]), float(r.get("volume") or 0)))
                cache.set(key, flat, self.BLOCK_LIVE if live else self.BLOCK_KEEP, size=len(flat) * flat.itemsize + 64)
                bars = self._unpack(flat)
            else:
                bars = self._unpack(bars)
            out.extend(bars)
        lo_t, hi_t = start.astimezone(IST).isoformat(), end.astimezone(IST).isoformat()
        seen: set[str] = set()
        got = []
        for b in out:
            if lo_t <= b["t"] < hi_t and b["t"] not in seen:
                seen.add(b["t"])
                got.append(b)
        return got

    @staticmethod
    def _prev(key: str, traded, prev, first):
        """A quote's previous close; on a demerger's own day, that day's first price (demergers.level_prev)."""
        try:
            from . import demergers
            who = demergers.share_of({"symbol": key.split(":", 1)[1]})
            day = traded.astimezone(IST).date() if hasattr(traded, "astimezone") else datetime.now(IST).date()
            return demergers.level_prev(*who, day.isoformat(), prev, first) if who else prev
        except Exception as e:                       # the quote as it is rather than none
            print("demergers in a quote:", key, type(e).__name__, str(e)[:120])
            return prev

    def _market_of(self, token) -> str | None:
        """"IN" for a token that trades on the stock exchanges (a stock, an ETF, an index: NSE or BSE), else None. The
        candles of futures and of commodity or currency contracts follow their own sessions."""
        try:
            inst = self._by_token.get(int(token))
            if inst is not None:
                return "IN" if inst.get("exchange") in ("NSE", "BSE") and inst.get("type") in ("EQ", "INDEX", None, "") else None
            return "IN" if any(int(t) == int(token) for t in self.__dict__.get("_index_tokens", {}).values()) else None
        except (TypeError, ValueError):
            return None

    def _quote_key(self, token) -> str | None:
        inst = self._by_token.get(int(token))
        if inst is not None:
            return f"{inst['exchange']}:{inst['symbol']}"
        return next((k for k, t in self.__dict__.get("_index_tokens", {}).items() if int(t) == int(token)), None)

    def _with_latest_session(self, token, bars: list[dict], now: datetime) -> list[dict]:
        """Daily candles that end before the market's latest completed session, with that session's candle from the
        broker's quote (its day's open, high, low and last price, which after the close is the close) when the quote is
        of that session; the answer given otherwise. The candles' own copy may be behind for a while after midnight."""
        if not last_session.behind(bars, "IN", now):
            return bars
        key = self._quote_key(token)
        if not key:
            return bars
        try:
            self._throttle()
            v = (self.kite.quote([key]) or {}).get(key) or {}
        except Exception as e:
            print("latest session from the quote:", key, str(e)[:120])
            return bars
        ohlc = v.get("ohlc") or {}
        at = v.get("last_trade_time") or v.get("timestamp")
        if hasattr(at, "tzinfo") and at.tzinfo is None:
            at = at.replace(tzinfo=IST)
        q = {"price": v.get("last_price"), "open": ohlc.get("open"), "high": ohlc.get("high"), "low": ohlc.get("low"),
             "volume": v.get("volume"), "at": at.isoformat() if hasattr(at, "isoformat") else None}
        return last_session.with_quote_close(bars, q, "IN", now)

    WIDER_DAYS = (370, 400)      # a company page's year of daily candles (broker / its fallback source)

    def _wider_copy(self, token, tf: str, days: int, continuous: bool, now: datetime) -> tuple | None:
        """A stored answer for a longer window of the same candles, cut to this one's start, as (stored at, candles); None
        when there is none. A company page reads 370 days and its chart 365: the chart takes the page's copy instead of
        asking the broker again. The cut is the one the broker makes (a daily candle is dated at midnight, so the one
        dated on the start day is before the start)."""
        best = None
        for d in self.WIDER_DAYS:                      # the windows pages read, widest first of the ones that cover this
            v = self._cache.get((token, tf, d, continuous)) if d > days else None
            if v is not None and (best is None or v[0] > best[0]):
                best = v
        if best is None:
            return None
        cut = (now - timedelta(days=days)).date().isoformat()
        return best[0], [b for b in best[1] if str(b["t"])[:10] > cut]

    TAIL = 200        # candles kept per token and timeframe: a day and more of 5-minute candles...
    TAIL_DAYS = 30    # ...and of daily ones, six weeks: a tail counts for half a day
    TAIL_FOR = 12 * 3600   # ...and for how long they count

    def _with_tail(self, token, tf: str, bars: list[dict], note: bool = False, continuous: bool = False) -> list[dict]:
        """Candles that end no earlier than the newest ones already seen for this token and timeframe. For a while around
        midnight India time the broker's history service answered some ranges from an older copy: TCS's 5-year, all-time
        and intraday candles ended on 8 Oct while the 1-year range, read earlier, had 9 Oct (R11C-012). An answer that ends
        before candles already seen keeps those newer candles, so every range and candle size ends on the same day; with
        `note`, the answer (a fresh one) also becomes the newest seen when it is. The list given is never changed."""
        key = (str(token), tf, bool(continuous))
        kept = self._tails.get(key)
        tail = kept[1] if kept and time.time() - kept[0] < self.TAIL_FOR else None
        if bars and tail and str(tail[-1]["t"]) > str(bars[-1]["t"]):
            last = str(bars[-1]["t"])
            bars = [*bars, *(b for b in tail if str(b["t"]) > last)]
        if note and bars and (not tail or str(bars[-1]["t"]) >= str(tail[-1]["t"])):
            newest = bars[-(self.TAIL_DAYS if tf == "1d" else self.TAIL):]
            self._tails.set(key, (time.time(), Columns.of([dict(b) for b in newest], least=8)), self.TAIL_FOR)
        return bars

    @staticmethod
    def _close_out(now: datetime) -> float:
        """When today's official closes are all out (a couple of minutes after the closing auction matches), as a
        timestamp: a daily candle read before it is read again after it (R8B-001)."""
        from .data import sessions as S
        local = now.astimezone(IST)
        return (S.at(local.date(), S.close_known("cas", local.date())) + timedelta(minutes=2)).timestamp()

    def _open_at(self, token, now: datetime) -> float | None:
        """When the token's market opens today, as a timestamp; None on a day it doesn't trade."""
        from .data import sessions as S
        from .data.calendar import is_trading_day
        local = now.astimezone(IST)
        exch = (self._by_token.get(int(token)) or {}).get("exchange")
        market = exch if exch in ("MCX", "CDS") else "IN"
        if not is_trading_day(market, local.date()):
            return None
        if market != "IN":                           # commodities and currencies open at 09:00
            return local.replace(hour=9, minute=0, second=0, microsecond=0).timestamp()
        return S.at(local.date(), S.continuous("cash", local.date())[0]).timestamp()

    @staticmethod
    def _close_out_at(now: datetime, hhmm: str) -> float:
        """Today's close of a segment that closes at `hhmm` IST, plus two minutes, as a timestamp."""
        local = now.astimezone(IST)
        h, m = (int(x) for x in hhmm.split(":"))
        return (local.replace(hour=h, minute=m, second=0, microsecond=0) + timedelta(minutes=2)).timestamp()

    def _official_days(self, token, tf: str, bars: list[dict]) -> list[dict]:
        """A stock's daily candles with each recent day's close the exchange's official close (R8B-001: the broker's
        candle kept the last trade before the closing auction, TCS 2,171.50 against the official 2,156.00)."""
        # the exchange's official close of a stock's day (official_close.history_close), set on the app's broker by main:
        # (candles, symbol, kind, exchange) -> candles; none set, the broker's candles as they are
        fn = self.__dict__.get("day_close")
        if tf != "1d" or not fn or not bars:
            return bars
        inst = self._by_token.get(int(token)) if str(token).isdigit() else None
        if not inst or inst.get("type") != "EQ" or inst.get("exchange") not in ("NSE", "BSE"):
            return bars
        try:
            from .data import sessions as S
            kind = S.kind_of(inst, self.derivative_names())
            return fn(bars, inst["symbol"], kind, inst["exchange"])
        except Exception as e:                       # the broker's candles rather than none
            print("official close for candles:", inst.get("symbol"), str(e)[:120])
            return bars

    def day_quotes(self) -> dict[str, dict]:
        """Every NSE stock's quote ({symbol: {"price", "at"}}), in batches of 500: read once after the close for the
        day's official closes until the exchange's file is out."""
        self._require()
        rows = [r for r in self.equities() if r["exchange"] == "NSE"]
        out: dict[str, dict] = {}
        error = None
        for i in range(0, len(rows), 500):
            part = {f"NSE:{r['symbol']}": r["symbol"] for r in rows[i:i + 500]}
            self._throttle()
            try:
                got = self.kite.quote(list(part)) or {}
            except Exception as e:         # one batch refused: the others' quotes are kept (R29A-001), not all thrown away
                error = e
                continue
            for k, v in got.items():
                traded = v.get("last_trade_time")
                if hasattr(traded, "tzinfo") and traded.tzinfo is None:
                    traded = traded.replace(tzinfo=IST)
                out[part.get(k, k.split(":", 1)[-1])] = {"price": v.get("last_price"),
                                                         "at": traded.isoformat() if hasattr(traded, "isoformat") else None}
        if error is not None and not out:
            raise error
        return out

    @staticmethod
    def warmup_days(tf: str, candles: int = 210) -> int:
        per_day = INTERVALS[tf][2]
        return math.ceil(candles / per_day * 7 / 5) + 10


class TickHub:
    """One KiteTicker connection shared by every live session.
    KiteTicker runs on Twisted, which cannot be restarted inside the same process,
    so after the daily Kite login the server must be restarted if the ticker was already running."""

    def __init__(self, kite: KiteService):
        self.kite = kite
        self.ws: KiteTicker | None = None
        self.started = False
        self.connected = False
        self.listeners: dict[str, tuple[int, callable]] = {}
        self._full: set[str] = set()      # listeners that need the order book (bid and ask) in each tick
        self._lock = threading.Lock()

    def start(self):
        if self.started or not self.kite.ready():
            return
        self.ws = KiteTicker(settings.KITE_API_KEY, self.kite.access_token)
        self.ws.on_ticks = self._on_ticks
        self.ws.on_connect = self._on_connect
        self.ws.on_close = lambda ws, code, reason: setattr(self, "connected", False)
        self.ws.on_error = lambda ws, code, reason: setattr(self, "connected", False)
        self.ws.connect(threaded=True)
        self.started = True

    def _tokens(self) -> list[int]:
        with self._lock:
            return sorted({tok for tok, _ in self.listeners.values()})

    def _on_connect(self, ws, response):
        self.connected = True
        toks = self._tokens()
        if toks:
            ws.subscribe(toks)
            full = self._full_tokens()
            if [t for t in toks if t not in full]:
                ws.set_mode(ws.MODE_QUOTE, [t for t in toks if t not in full])
            if full:
                ws.set_mode(ws.MODE_FULL, sorted(full))

    def _full_tokens(self) -> set[int]:
        with self._lock:
            return {tok for lid, (tok, _) in self.listeners.items() if lid in self._full}

    def _on_ticks(self, ws, ticks):
        with self._lock:
            items = list(self.listeners.values())
        for tick in ticks:
            tok = tick.get("instrument_token")
            for ltok, cb in items:
                if ltok == tok:
                    try:
                        cb(tick)
                    except Exception as e:  # never let one session break the feed
                        print("tick handler error:", e)

    def add(self, lid: str, token: int, cb, full: bool = False):
        with self._lock:
            self.listeners[lid] = (token, cb)
            if full:
                self._full.add(lid)
        if not self.started:
            self.start()
        elif self.connected and self.ws:
            self.ws.subscribe([token])
            full_tok = token in self._full_tokens()
            self.ws.set_mode(self.ws.MODE_FULL if full_tok else self.ws.MODE_QUOTE, [token])

    def remove(self, lid: str):
        with self._lock:
            item = self.listeners.pop(lid, None)
            self._full.discard(lid)
            still = item and any(t == item[0] for t, _ in self.listeners.values())
        if item and not still and self.connected and self.ws:
            self.ws.unsubscribe([item[0]])
