"""The closing auction desk (Trade → Closing auction): India's closing auction session (CAS) as the exchange publishes
it, live through the auction and kept for 60 trading days.

Since 3 Aug 2026 stocks with derivatives stop continuous trading at 15:15 and close through an auction that ends at
15:35 (data/sessions.py has the timetable and the circulars). Through the auction the exchange publishes, per stock,
the reference price (VWAP of 15:00-15:15), the +/-3% band, the indicative equilibrium price (IEP) and quantity, the
best bid and ask, and the unmatched quantity; after it, the final price (the official close) and quantity. For indices
it publishes the index value on the constituents' last continuous prices and an indicative close on their IEPs.

The exchange's CAS page data is read every 30 seconds from a minute before the auction to its end on trading days (the
day's own timetable: 15:14 to 15:35 until 4 Dec 2026, 15:29 to 15:45 since 7 Dec), kept in one app_settings row, and after it the day is stored (each stock's reference and final price and quantity, each index's value as
the auction began and its close) for the 60-day history (Basic).

Facts and arithmetic only: "final price 0.42% above the reference price". The IEP is labelled indicative: it changes
until the auction ends. Nothing here forecasts a close or says what to do."""
import json
import re
import threading
import time
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query

from . import db, job_status, leader
from .auth import current_profile
from .data import sessions as S
from .data.calendar import is_trading_day
from .intel.net import TTLCache
from .plans import FEATURE_PLAN, PLANS, allows
from .responses import err, ok

LIVE_KEY = "closeauc:live"         # {"read", "phase", "as_of", "status", "stocks": {sym: [...]}, "indices": {...}, "start": {...}}
DAY_KEY = "closeauc:day:"          # closeauc:day:<YYYY-MM-DD> = {"stocks": {sym: [ref, final, qty, buy qty, sell qty]}, "indices": {name: [start, close]}} (the last two since Release 249)
KEEP_DAYS = 60
EVERY = 30                         # seconds between reads through the auction
SYMBOL = re.compile(r"^[A-Z0-9&\-]{1,20}$")
INDEX = re.compile(r"^[A-Z0-9 &\-]{2,40}$")
MAX_GAP = 25.0                     # a bigger gap is a broken number, not an auction (the band is +/-3%)


def read_hours(day: date) -> tuple[str, str] | None:
    """Release 225: when the day's auction is read (India time): a minute before it starts to five minutes past its last print, from that
    day's own timetable (it was typed as 15:14 to 15:40, so since 7 Dec 2026 the reads stopped before the 15:45 end)."""
    tt = S.timetable(day)
    if not tt.auction:
        return None
    move = lambda hm, n: (datetime.strptime(hm, "%H:%M") + timedelta(minutes=n)).strftime("%H:%M")          # noqa: E731
    return move(tt.auction[0], -1), move(tt.auction[1], 5)


def note_for(day=None) -> str:
    """mkt147: the page's note in the timetable of the day (the reference window and the auction's end moved on 7 Dec 2026)."""
    from datetime import date as _date
    tt = S.timetable(day or _date.today())
    ref = "15:15-15:30" if tt.cas_end == "15:30" else "15:00-15:15"
    end = tt.auction[1] if tt.auction else "the close"
    return ("From the exchange's closing auction data. The reference price is the volume-weighted average price of "
            f"{ref}; the auction's band is 3% either side of it. The indicative equilibrium price (IEP) is the price at "
            "which most quantity would match on the orders in the book at that moment: indicative, it changes until the "
            f"auction ends at {end}. The final price is the official close. Facts, not advice.")


NOTE = note_for()
IST = timezone(timedelta(hours=5, minutes=30))

_cache = TTLCache(max_items=50)
_feed = {"fn": None}


def setup(feed_fn):
    """Where the exchange's CAS data is read from (main.py's exchange client, or a test's fake)."""
    _feed["fn"] = feed_fn


def forget():
    _cache.clear()


# ---------- numbers ----------
def num(v) -> float | None:
    """A number from the exchange's JSON ("1,234.50", "-", "" and None are none)."""
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return x if abs(x) < 1e15 else None


def pos(v) -> float | None:
    x = num(v)
    return x if x is not None and x > 0 else None


def gap(price, ref) -> float | None:
    """How far a price is from a reference, as a percent of it (above is positive), to two places."""
    p, r = pos(price), pos(ref)
    if p is None or r is None:
        return None
    g = (p / r - 1) * 100
    return round(g, 2) if abs(g) <= MAX_GAP else None


def words(g: float | None, what: str = "the reference price") -> str:
    if g is None:
        return ""
    if abs(g) < 0.005:
        return f"at {what}"
    a = abs(g)
    return f"{a:.2f}% {'above' if g > 0 else 'below'} {what}"


# ---------- the exchange's data ----------
def _when(v) -> str | None:
    for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M", "%d-%m-%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(str(v).strip()[:20], fmt).replace(tzinfo=IST).isoformat(timespec="seconds")
        except (TypeError, ValueError):
            continue
    return None


# per stock, as stored: reference, lower band, upper band, IEP, IEQ, final price, final qty, unmatched at IEP,
# unmatched market orders, best bid qty, best bid, best ask, best ask qty, total buy qty, total sell qty
FIELDS = ("ref", "lower", "upper", "iep", "ieq", "final", "final_qty", "imb", "imb_mkt", "bid_qty", "bid", "ask", "ask_qty",
          "buy_qty", "sell_qty")
_SRC = ("refrencePrice", "lowerBand", "upperBand", "IEP", "totTradedQty", "finalPrice", "finalQuantity", "iiqAtEP",
        "iiqAtMO", "bestBidQty", "bestBidPrice", "bestAskPrice", "bestAskQty", "totalBuyQuantity", "totalSellQuantity")


def parse_stocks(data) -> dict:
    """The exchange's CAS list as {"as_of", "status", "eligible": [symbols], "rows": {symbol: {field: number}}}."""
    d = data if isinstance(data, dict) else {}
    rows = {}
    for it in d.get("data") if isinstance(d.get("data"), list) else []:
        if not isinstance(it, dict):
            continue
        sym = str(it.get("symbol") or "").strip().upper()
        if not SYMBOL.match(sym):
            continue
        r = {f: num(it.get(k)) for f, k in zip(FIELDS, _SRC)}
        if pos(r["ref"]) is None and pos(r["iep"]) is None and pos(r["final"]) is None:
            continue
        rows[sym] = r
    eligible = sorted({str(s).strip().upper() for s in d.get("symbols") or [] if SYMBOL.match(str(s).strip().upper())})
    return {"as_of": _when(d.get("timestamp")) if d.get("timestamp") else None, "status": d.get("status"),
            "message": d.get("statusMsg"), "eligible": eligible, "rows": rows}


def parse_indices(data) -> dict:
    """The exchange's F&O index list as {name: {"value", "prev_close", "indicative", "status"}}."""
    out = {}
    for it in data if isinstance(data, list) else []:
        if not isinstance(it, dict):
            continue
        name = " ".join(str(it.get("indexName") or "").upper().split())
        if not INDEX.match(name):
            continue
        out[name] = {"value": pos(it.get("currentPrice")), "prev_close": pos(it.get("closePrice")),
                     "indicative": pos(it.get("indicativeClose")), "status": str(it.get("icStatus") or "") or None}
    return out


# ---------- storage ----------
def load_live() -> dict:
    hit = _cache.get("live")
    if hit is not None:
        return hit
    try:
        got = db.json_value(db.get_setting(LIVE_KEY), {})
    except Exception:
        got = {}
    got = got if isinstance(got, dict) else {}
    stocks = {}
    for s, v in (got.get("stocks") or {}).items():
        if isinstance(v, list) and len(v) == len(FIELDS):
            stocks[s] = dict(zip(FIELDS, v))
    out = {"read": got.get("read"), "day": got.get("day"), "as_of": got.get("as_of"), "status": got.get("status"),
           "message": got.get("message"), "eligible": got.get("eligible") or [], "stocks": stocks,
           "indices": got.get("indices") or {}, "start": got.get("start") or {}}
    _cache.set("live", out, 20)
    return out


def save_live(day: str, stocks: dict, indices: dict, now: datetime):
    """Keep one read. The index values at the first read of the day (as the auction began) are kept beside it."""
    prev = load_live()
    start = prev["start"] if prev.get("day") == day else {}
    for name, r in indices.items():
        if name not in start and r.get("value"):
            start[name] = r["value"]
    row = {"read": now.isoformat(timespec="seconds"), "day": day, "as_of": stocks["as_of"], "status": stocks["status"],
           "message": stocks["message"], "eligible": stocks["eligible"] or prev.get("eligible") or [],
           "stocks": {s: [r[f] for f in FIELDS] for s, r in stocks["rows"].items()}, "indices": indices, "start": start}
    db.set_setting(LIVE_KEY, json.dumps(row, separators=(",", ":")))
    _cache.clear()


def refresh(feed=None, now: datetime | None = None) -> dict:
    """Read the exchange's CAS data now and keep it. Raises when it can't be read."""
    feed = feed if feed is not None else (_feed["fn"]() if _feed["fn"] else None)
    if feed is None:
        raise ValueError("no exchange client")
    now = now or datetime.now(timezone.utc)
    stocks = parse_stocks(feed.cas_stocks())
    try:
        indices = parse_indices(feed.cas_indices())
    except Exception as e:                    # the stocks still count
        print("CAS indices unavailable:", str(e)[:120])
        indices = {}
    day = (stocks["as_of"] or "")[:10] or now.astimezone(IST).date().isoformat()      # the day the exchange stamped, else today
    save_live(day, stocks, indices, now)
    return stocks


def _days() -> dict[str, dict]:
    hit = _cache.get("days")
    if hit is not None:
        return hit
    out = {}
    try:
        for k, raw in db.all_settings_with_prefix(DAY_KEY):
            day = k[len(DAY_KEY):]
            got = db.json_value(raw, {})
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) and isinstance(got, dict):
                out[day] = got
    except Exception:
        return {}
    _cache.set("days", out, 600)
    return out


def record_day(day: str, live: dict) -> int:
    """Store the day's auction: each stock's reference price, final price and final quantity, and each index's value
    as the auction began and its close. Only a read from that day counts. Returns how many stocks were stored."""
    if live.get("day") != day:
        return 0
    stocks = {s: [r["ref"], r["final"], r["final_qty"], r.get("buy_qty"), r.get("sell_qty")] for s, r in live["stocks"].items() if pos(r["final"])}
    indices = {n: [live["start"].get(n), r.get("value")] for n, r in live["indices"].items() if r.get("value")}
    if not stocks:
        return 0
    db.set_setting(DAY_KEY + day, json.dumps({"stocks": stocks, "indices": indices}, separators=(",", ":")))
    _cache.clear()
    for old in sorted(_days())[:-KEEP_DAYS]:
        db.delete_setting(DAY_KEY + old)
    _cache.clear()
    return len(stocks)


# ---------- what the page shows ----------
def stock_view(sym: str, r: dict, phase: str) -> dict:
    """One stock: its reference price and band, the IEP (or final price) and the gap to the reference, and the
    quantities."""
    # a final price is the official close: it is only called final once the auction is over (the phase "closed", or a read from an
    # earlier day, whose rows are passed as "closed"); before that the price is the indicative one, whatever the read carries
    final = pos(r.get("final")) if phase == "closed" else None
    price = final if final else pos(r.get("iep"))
    g = gap(price, r.get("ref"))
    imb = num(r.get("imb"))
    return {"symbol": sym, "ref": pos(r.get("ref")), "lower": pos(r.get("lower")), "upper": pos(r.get("upper")),
            "iep": pos(r.get("iep")), "ieq": num(r.get("ieq")), "final": final, "final_qty": num(r.get("final_qty")),
            "price": price, "final_out": bool(final), "gap": g,
            "imbalance": imb, "imbalance_market": num(r.get("imb_mkt")),
            "bid": pos(r.get("bid")), "bid_qty": num(r.get("bid_qty")), "ask": pos(r.get("ask")), "ask_qty": num(r.get("ask_qty")),
            "buy_qty": num(r.get("buy_qty")), "sell_qty": num(r.get("sell_qty")),
            "text": f"{sym}: {'final price' if final else 'IEP'} {words(g)}" if g is not None else None}


def index_view(name: str, r: dict, start: float | None, earlier: bool = False) -> dict:
    """`earlier`: the read is from an earlier day, so its indicative close is that day's finished auction, not a figure for now."""
    value, ind = pos(r.get("value")), None if earlier else pos(r.get("indicative"))
    return {"name": name, "value": value, "prev_close": pos(r.get("prev_close")), "indicative": ind,
            "status": None if earlier else r.get("status"), "start": pos(start), "gap": gap(ind, value) if ind else None,
            "close_gap": gap(value, start) if start and value else None}


def expiry_today(today: date) -> list[str]:
    """Index option series expiring today on NSE or BSE, from the day's contract list (empty when it can't be read)."""
    from . import main
    out = []
    for ex, name in (("NFO", "NIFTY"), ("NFO", "BANKNIFTY"), ("NFO", "FINNIFTY"), ("NFO", "MIDCPNIFTY"), ("BFO", "SENSEX"), ("BFO", "BANKEX")):
        try:
            if main.options_data.pick_expiry(ex, name, "current") == today.isoformat():
                out.append(name)
        except Exception:
            return out
    return out


SETTLEMENT = ("On expiry, index options settle at the index's close, worked out from its constituents' closing prices "
              "(auction prices for stocks with derivatives); stock options at the volume-weighted average of the NSE and "
              "BSE auction closes (NSE Clearing NCL/CMPT/73370). In force since 3 Aug 2026.")
def settlement_for(day: date) -> str:
    """How expiring contracts settle on a day, in that day's own rule (Release 225: the page gave the August rule after December's began)."""
    if S.timetable(day).since >= "2026-12-07":
        return ("On expiry, stock and index options settle at the volume-weighted average price of 15:00 to 15:30 (stocks across the exchanges, an index "
                "from its constituents' averages), no longer at the auction's close. In force since 7 Dec 2026.")
    return SETTLEMENT


PROPOSAL = ("SEBI's consultation paper of 12 Sep 2026 proposes settling at a blend of the last 30 minutes of continuous "
            "trading and the auction, or at the last 30 minutes' VWAP alone, and moving the auction to 15:31-15:40 or "
            "15:15-15:25. Proposals only; comments closed on 3 Oct 2026.")


def positions_at_settlement(profile: dict, indices: dict, stocks: dict, today: date) -> list[dict]:
    """The user's running paper option positions that expire today, each open leg at its intrinsic value against the
    indicative settlement (the index's indicative close, or the stock's IEP / final price). Model arithmetic on the
    indicative numbers, labelled so."""
    from . import main
    from .options.data import INDEX_SPOT
    out = []
    try:
        sessions = main.manager.user_running(profile["id"])
    except Exception:
        return out
    for s in sessions:
        e = getattr(s, "engine", None)
        p = getattr(e, "pos", None) if getattr(s, "kind", "") == "options" else None
        if not p or p.get("expiry") != today.isoformat():
            continue
        st = s.strategy
        spot = INDEX_SPOT.get((st.exchange, st.underlying))
        if spot:
            r = indices.get(spot.split(":", 1)[1].upper()) or {}
            under, basis = pos(r.get("indicative")) or pos(r.get("value")), "the index's indicative close"
        else:
            r = stocks.get(st.underlying.upper()) or {}
            under, basis = pos(r.get("final")) or pos(r.get("iep")), "the stock's auction price"
        legs, total = [], 0.0
        for leg in p["legs"]:
            if not leg.get("open"):
                continue
            k = float(leg["strike"])
            iv = None if under is None else max(0.0, under - k) if leg["opt"] == "CE" else max(0.0, k - under)
            pnl = None if iv is None else ((leg["entry"] - iv) if leg["side"] == "sell" else (iv - leg["entry"])) * leg["qty"]
            total += pnl or 0.0
            legs.append({"sym": leg["sym"], "side": leg["side"], "opt": leg["opt"], "strike": k, "qty": leg["qty"],
                         "entry": leg["entry"], "value": None if iv is None else round(iv, 2), "pnl": None if pnl is None else round(pnl, 2)})
        out.append({"session": s.id, "name": s.name, "underlying": st.underlying, "settle_on": under, "basis": basis,
                    "legs": legs, "open_pnl": round(total, 2) if under is not None else None,
                    "closed_pnl": round(p.get("closed_pnl", 0.0), 2)})
    return out


def next_window(local: datetime, trading: bool, phase: str) -> dict | None:
    """When the next closing auction runs: today while it has not ended, else the next trading day, with the window the
    timetable of that day gives (None when no timetable has an auction yet)."""
    day = local.date()
    if not (trading and phase in ("preopen", "before", "transition", "entry", "matching")):
        day += timedelta(days=1)
        for _ in range(14):
            if is_trading_day("IN", day):
                break
            day += timedelta(days=1)
        else:
            return None
    auction = S.describe(day).get("auction")
    if not auction:
        return None
    return {"day": day.isoformat(), "today": day == local.date(), "from": auction[0], "to": auction[1]}


def stored_stocks(day: str, got: dict) -> list[dict]:
    """A stored day's stocks as the page's rows (reference price, final price and quantity, the gap), widest gap first."""
    out = []
    for sym, v in (got.get("stocks") or {}).items():
        if not isinstance(v, list) or len(v) < 3:
            continue
        row = stock_view(sym, {"ref": v[0], "final": v[1], "final_qty": v[2], "buy_qty": v[3] if len(v) > 4 else None, "sell_qty": v[4] if len(v) > 4 else None}, "closed")
        out.append(row)
    out.sort(key=lambda r: (r["gap"] is None, -abs(r["gap"] or 0), r["symbol"]))
    return out


def stored_indices(got: dict) -> list[dict]:
    """A stored day's indices as the page's rows: the value as the auction began and the close."""
    return [{"name": n, "value": pos(v[1]), "prev_close": None, "indicative": None, "status": None, "start": pos(v[0]), "gap": None, "close_gap": gap(v[1], v[0])}
            for n, v in (got.get("indices") or {}).items() if isinstance(v, list) and len(v) >= 2]


def auction_start(day: str | None) -> str | None:
    """When the auction of a day began (it moved from 15:15 to 15:30 on 7 Dec 2026)."""
    try:
        return (S.describe(date.fromisoformat(str(day))).get("auction") or [None])[0]
    except ValueError:
        return None


def about(symbols: list[str]) -> dict:
    """{"about": {symbol: its name, sector, industry and market value}, "nifty50": its members}: what the picture places and filters the shares by, from what is
    already stored. A read that fails leaves it out, never the auction."""
    out, n50 = {}, []
    try:
        from . import breadth, screens
        want = set(symbols)
        out = {r["symbol"]: {k: r.get(k) for k in ("name", "sector", "industry", "market_cap")} for r in screens.load_index("IN").get("rows") or [] if r.get("symbol") in want}
        n50 = [s for s in breadth.members("nifty50") if s in want]
    except Exception as e:
        print("closing auction: the companies' sectors not read:", type(e).__name__, str(e)[:100])
    return {"about": out, "nifty50": n50}


def _later(a, b) -> bool:
    """Whether ISO moment `a` is after `b`, whatever offsets they are written in; False when either can't be read."""
    try:
        return datetime.fromisoformat(str(a)) > datetime.fromisoformat(str(b))
    except (TypeError, ValueError):
        return False


def view(profile: dict, now: datetime | None = None, day: str | None = None) -> dict:
    """`day`: a stored day whose auction is shown in place of the latest; the phase, the next window and the timetable stay today's."""
    now = now or datetime.now(timezone.utc)
    local = now.astimezone(IST)
    today = local.date()
    trading = is_trading_day("IN", today)
    phase = S.phase(local) if trading else "holiday"
    if phase == "before" and local.strftime("%H:%M") < S.describe(today)["open"]:
        phase = "preopen"            # a trading day, but the market has not opened yet: not "continuous trading"
    live = load_live()
    fresh = live.get("day") == today.isoformat()
    rows_phase = phase if fresh else "closed"          # a read from an earlier day is that day's finished auction
    stocks = [stock_view(s, r, rows_phase) for s, r in live["stocks"].items()] if live["stocks"] else []
    stocks.sort(key=lambda v: (v["gap"] is None, -abs(v["gap"] or 0), v["symbol"]))
    indices = [index_view(n, r, live["start"].get(n), not fresh) for n, r in live["indices"].items()]
    shown_day, from_stored = live.get("day"), False
    # nothing read lately (a holiday, a new server, the stored read cleared): the last stored auction is the page, not an empty one
    days = _days()
    if not stocks and days:
        shown_day = max(days)
        stocks = stored_stocks(shown_day, days[shown_day])
        indices = stored_indices(days[shown_day])
        from_stored = True
    latest = shown_day
    if day and day != shown_day and day in days:
        shown_day, fresh, from_stored, stocks, indices = day, False, True, stored_stocks(day, days[day]), stored_indices(days[day])
    expiring = expiry_today(today) if trading else []
    nxt = next_window(local, trading, phase)
    as_of = live.get("as_of") if not from_stored else None
    # final prices shown: the stamp is the time of the read that held them, not the list's last stamp from the auction (R28-010)
    # (compared as moments: the read is stored in UTC and the exchange's stamp in IST, and as text "…T10:05+00:00" sorts
    # before "…T15:28+05:30" though it is later; R35: the final prices showed "as of 15:28")
    if as_of and fresh and phase == "closed" and any(v.get("final_out") for v in stocks) and _later(live.get("read"), as_of):
        as_of = live["read"]
    return {"phase": phase, "today": today.isoformat(), "trading_day": trading, "timetable": S.describe(today),
            "day": shown_day, "latest": latest, "auction_start": auction_start(shown_day), **about([s["symbol"] for s in stocks]), "fresh": fresh, "read": live.get("read"), "as_of": as_of,
            "from_stored": from_stored, "next": nxt,
            "status": live.get("status"), "message": live.get("message"), "eligible": len(live.get("eligible") or []),
            "stocks": stocks, "indices": indices,
            "expiry": {"series": expiring, "settlement": settlement_for(today), "proposal": PROPOSAL if today.isoformat() < "2026-12-07" else None,
                       "positions": positions_at_settlement(profile, live["indices"], live["stocks"], today)
                       if expiring or fresh else []},
            "history": {"allowed": allows(profile["_plan"], "cas_history"), "plan": PLANS[FEATURE_PLAN["cas_history"]]["name"],
                        "days": len(days)},
            "sources": S.SOURCES, "note": note_for(date.fromisoformat(shown_day) if from_stored and shown_day else today)}


def history(symbol: str | None = None) -> dict:
    """The stored days, newest first: per day, how many stocks closed in the auction, the average and widest gap of
    the final price to the reference price, and each index's close against its value as the auction began. With a
    symbol, that stock's days."""
    days = []
    for day, got in sorted(_days().items(), reverse=True)[:KEEP_DAYS]:
        st = got.get("stocks") or {}
        gaps = {s: gap(v[1], v[0]) for s, v in st.items() if isinstance(v, list) and len(v) >= 3}
        gs = [g for g in gaps.values() if g is not None]
        idx = [{"name": n, "start": pos(v[0]), "close": pos(v[1]), "gap": gap(v[1], v[0])}
               for n, v in (got.get("indices") or {}).items() if isinstance(v, list) and len(v) >= 2]
        # `compared`: the stocks that have a gap (a reference price and a final price): "unchanged" is among those, not a stock with none
        row = {"day": day, "stocks": len(st), "compared": len(gs), "avg_abs_gap": round(sum(abs(g) for g in gs) / len(gs), 2) if gs else None,
               "start_at": auction_start(day),
               "value": round(sum((pos(v[1]) or 0) * (num(v[2]) or 0) for v in st.values() if isinstance(v, list) and len(v) >= 3)),
               "up": sum(1 for g in gs if g > 0), "down": sum(1 for g in gs if g < 0), "indices": idx}
        if gs:
            wide = max(gaps.items(), key=lambda kv: abs(kv[1]) if kv[1] is not None else -1)
            row["widest"] = {"symbol": wide[0], "gap": wide[1]}
        if symbol:
            v = st.get(symbol)
            row["stock"] = None if not isinstance(v, list) else {"ref": pos(v[0]), "final": pos(v[1]), "qty": num(v[2]),
                                                                 "gap": gaps.get(symbol)}
        days.append(row)
    return {"days": days, "symbol": symbol, "note": NOTE}


# ---------- the job ----------
class Job:
    """Through the auction on trading days (read_hours), read the exchange's CAS data every 30 seconds;
    after it, store the day once (run marker closeauc:recorded)."""

    def __init__(self, feed_fn):
        self.feed_fn = feed_fn
        from .job_status import Status        # stores itself on each read, so Admin has it after a restart (R6O-003)
        self.status = Status("closing-auction", {"read": None, "recorded": None, "last_error": None})
        self._next = 0.0

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="closing-auction").start()

    def _loop(self):
        while True:
            if leader.leading():      # another container leads: it runs this pass
                job_status.one_pass("closing-auction", lambda: self.tick(datetime.now(timezone.utc)), self.status, "closing auction")
            time.sleep(10)

    def tick(self, now: datetime) -> str | None:
        """One check: "read", "recorded" or None."""
        local = now.astimezone(IST)
        day = local.date()
        hours = read_hours(day) if is_trading_day("IN", day) else None
        if not hours:
            return None
        read_from, read_to = hours
        hm = local.strftime("%H:%M")
        if read_from <= hm < read_to:
            if time.time() < self._next:
                return None
            self._next = time.time() + EVERY
            try:
                refresh(self.feed_fn(), now)
            except Exception as e:
                self.status["last_error"] = str(e)[:200]
                return None
            self.status.update(read=now.isoformat(timespec="seconds"), last_error=None)
            return "read"
        if hm >= read_to and db.get_setting("closeauc:recorded") != day.isoformat():
            live = load_live()
            if live.get("day") != day.isoformat() or not any(pos(r["final"]) for r in live["stocks"].values()):
                if hm >= "16:30":          # nothing came: give up for the day
                    db.set_setting("closeauc:recorded", day.isoformat())
                    return None
                if time.time() >= self._next:
                    self._next = time.time() + 120
                    try:
                        refresh(self.feed_fn(), now)
                    except Exception as e:
                        self.status["last_error"] = str(e)[:200]
                return None
            n = record_day(day.isoformat(), live)
            db.set_setting("closeauc:recorded", day.isoformat())
            self.status.update(recorded=day.isoformat())
            from . import job_status
            job_status.keep("closing-auction", self)   # Admin shows the stored day after a restart too
            return "recorded" if n else None
        return None


# ---------- the routes ----------
router = APIRouter(prefix="/trade/closing-auction", tags=["trade"])


@router.get("")
def closing_auction(day: str | None = Query(None, max_length=10), profile=Depends(current_profile)):
    """Today's closing auction: the phase, each stock's reference price, IEP or final price and the gap, the
    indices, the expiry-day settlement and your paper option positions that expire today. Free. `day`: a stored day's auction instead (Basic and up)."""
    if day:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            err(422, "bad_day", "That isn't a date.")
        if not allows(profile["_plan"], "cas_history") and day != (load_live().get("day") or max(_days(), default=None)):
            err(402, "upgrade_required", f"An earlier day's closing auction is on the {PLANS[FEATURE_PLAN['cas_history']]['name']} plan.")
        if day not in _days() and day != load_live().get("day"):
            err(404, "no_auction", "No auction of that day is kept.")
    return ok(view(profile, day=day))


@router.get("/history")
def closing_auction_history(symbol: str | None = Query(None, max_length=20), profile=Depends(current_profile)):
    """The last 60 trading days of auctions (Basic and up)."""
    if not allows(profile["_plan"], "cas_history"):
        err(402, "upgrade_required", f"The closing auction history is on the {PLANS[FEATURE_PLAN['cas_history']]['name']} plan.")
    sym = (symbol or "").strip().upper() or None
    if sym and not SYMBOL.match(sym):
        err(422, "bad_symbol", "That isn't a stock symbol.")
    return ok(history(sym))
