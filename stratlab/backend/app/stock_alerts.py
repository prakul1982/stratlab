"""Stock alerts people set for themselves: a price crossing a level, a big move in a day, an ETF's price this far
from its NAV (etf_nav.py), the price crossing a moving average, RSI crossing a level, a Stage change, a new 52-week
high or low.

Each user's alerts live in one app_settings row (stockalerts:<uid>). The checker runs inside the scan-alert job's
loop: every minute while India or the US is open, it reads every active alert for that market, fetches each symbol's
quote once (in batches), and daily candles only for the alerts that need them. Alerts on Indian companies' insider
trades and bulk or block deals are checked instead once every evening, against that day's exchange disclosures
(fire_events, called by the deals job).

An alert fires once and is then marked triggered, unless it repeats (then at most once a day). Messages are
factual ("RELIANCE crossed above ₹3,000 (now ₹3,012)"), never advice. One user gets at most a few messages an hour:
alerts that fire while they're over the limit wait and go out together in the next message."""
import json
import math
import secrets
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from . import db
from .data.markets import BY_ID
from .engine.indicators import rsi, stage

KEY = "stockalerts:"                 # app_settings: stockalerts:<uid> = {"uid", "items": [...], "sent": [...], "pending": [...]}
REGIONS = ("IN", "US")
KINDS = ("price", "move", "ma", "rsi", "stage", "high52", "low52", "insider", "deal", "surveillance", "etfgap", "bizupdate", "mwpl", "mtf")
RULE = "rule"                        # an alert on a person's own rules, set from a notebook and checked after the close (rule_alerts.py)
NEEDS_BARS = {"ma", "rsi", "stage", "high52", "low52"}
EVENTS = {"insider": ("insider", "sast"), "deal": ("bulk", "block"),   # alerts on exchange disclosures, not on the price
          "surveillance": ("surveillance",),                   # and on the exchange's surveillance lists
          "bizupdate": ("bizupdate",),                         # and on monthly or quarterly business updates (biz_updates.py)
          "mwpl": ("mwpl",),                                   # a stock's MWPL use crossing 80% (stock_futures.py)
          "mtf": ("mtf",)}                                     # its margin-funded share crossing a level (mtf.py)
MAX_SEEN = 300                       # disclosure ids an event alert remembers, so none is sent twice
MA_PERIODS = (20, 50, 100, 150, 200)
RSI_PERIOD = 14
YEAR = 252                           # trading days in 52 weeks
AFTER_CLOSE = 10                     # minutes after the close to keep checking, so the closing price is seen (India's
                                     # closing auction ends at 15:35 for F&O stocks: data/sessions.py)

PER_HOUR = 5                         # messages one user can get in an hour
PER_DAY = 20                         # and in a day
MAX_PENDING = 50                     # fired alerts waiting for the next message
PENDING_FOR = timedelta(hours=24)    # a waiting text older than this is dropped: it would read as news when it isn't
CLAIM_FOR = timedelta(minutes=10)    # texts handed to a send are not handed out again for this long (a send that crashed is retried after)
KEEP_TRIGGERED = 50                  # triggered alerts kept on the Alerts page
QUOTE_BATCH = 24


class AlertError(ValueError):
    """An alert that can't be saved; the message says why in plain words."""


# ---------- formatting ----------
def _group_in(whole: str) -> str:
    """Indian digit grouping: 1,23,45,678."""
    if len(whole) <= 3:
        return whole
    head, tail = whole[:-3], whole[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


def money(v: float, region: str, like: float | None = None) -> str:
    """₹3,000 or $187.25: whole numbers without decimals, others to two places. `like`: a figure written beside this
    one, so both have the same places (R7T-014: "crossed above ₹258.90 (now ₹259)" is "(now ₹259.00)")."""
    sym = "₹" if region == "IN" else "$"
    dp = 0 if abs(v - round(v)) < 0.005 and (like is None or abs(like - round(like)) < 0.005) else 2
    s = f"{abs(v):,.{dp}f}"
    if region == "IN":
        whole, _, frac = s.replace(",", "").partition(".")
        s = _group_in(whole) + ("." + frac if frac else "")
    return ("-" if v < 0 else "") + sym + s


def _num(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".") if abs(v - round(v)) >= 0.05 else str(int(round(v)))


def describe(a: dict) -> str:
    """The condition in words, for the Alerts page and the email: "Price crosses above ₹3,000"."""
    k, op, v, region = a["kind"], a.get("op"), a.get("value"), a["region"]
    if k == RULE:
        from .rule_alerts import describe as say
        return say(a)
    if k == "price":
        return f"Price crosses {op} {money(v, region)}"
    if k == "move":
        return {"up": f"Rises {_num(v)}% or more in a day", "down": f"Falls {_num(v)}% or more in a day"}.get(
            op, f"Moves {_num(v)}% or more either way in a day")
    if k == "ma":
        return f"Price crosses {op} its {a['period']}-day average"
    if k == "rsi":
        return f"{RSI_PERIOD}-day RSI crosses {op} {_num(v)}"
    if k == "stage":
        return f"Enters Stage {int(v)}" if v else "Stage changes"
    if k == "insider":
        return "A promoter or insider trade is disclosed"
    if k == "deal":
        return "A bulk or block deal is reported"
    if k == "etfgap":                   # an ETF's price against its NAV (etf_nav.py)
        return {"above": f"Trades {_num(v)}% or more above its last NAV", "below": f"Trades {_num(v)}% or more below its last NAV"}.get(
            op, f"Trades {_num(v)}% or more away from its last NAV, either way")
    if k == "mwpl":
        return "MWPL use crosses 80%, either way"
    if k == "mtf":
        return f"Margin-funded shares cross {op} {v:g}% of shares issued"
    if k == "surveillance":
        return "Enters or leaves an exchange surveillance list (ASM, GSM, ESM, trade-to-trade, F&O ban, price band)"
    if k == "bizupdate":
        return "Files a monthly or quarterly business update"
    return "Makes a new 52-week high" if k == "high52" else "Makes a new 52-week low"


def fits(region: str, symbol: str) -> dict:
    """Which instrument-bound alerts fit a symbol, for the form's list (DD-024: a plain stock offered an ETF's NAV gap and
    MWPL use): `etf` whether it is on the exchange's ETF list (an ETF has no insider trades or business updates), `fo`
    whether it has stock futures (MWPL). None where that list hasn't been read yet: the form then leaves the choice in."""
    if str(region).upper() != "IN":
        return {"etf": False, "fo": False}
    sym = str(symbol or "").strip().upper()
    etf = fo = None
    try:
        from . import etf_nav
        rows = etf_nav.load_live()["rows"]
        etf = (sym in rows) if rows else None
    except Exception:
        pass
    try:
        from . import stock_futures
        got = stock_futures.DESK.store.latest()
        fo = (sym in (got[1].get("rows") or {})) if got and (got[1].get("rows") or {}) else None
    except Exception:
        pass
    return {"etf": etf, "fo": fo}


# ---------- checking and cleaning what people send ----------
def _finite(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def clean(req: dict) -> dict:
    """The alert's condition, checked: raises AlertError with a plain reason when it doesn't make sense."""
    region = str(req.get("region") or "").upper()
    if region not in REGIONS:
        raise AlertError("Alerts cover India (IN) and US stocks.")
    from .us_ticker import canon
    sym = canon(region, req.get("symbol"))         # a US share class with a dash: BRK.B is BRK-B's alert (R13-001)
    if not sym or len(sym) > 20 or not all(ch.isalnum() or ch in "&-._" for ch in sym):
        raise AlertError("That doesn't look like a ticker.")
    kind = req.get("kind")
    if kind not in KINDS:
        raise AlertError("Pick what the alert should watch for.")
    if kind in EVENTS and region != "IN":
        raise AlertError("Alerts on exchange disclosures and surveillance lists cover Indian stocks.")
    if kind == "etfgap" and region != "IN":
        raise AlertError("Alerts on an ETF's price against its NAV cover Indian ETFs.")
    op, v, period = req.get("op"), req.get("value"), req.get("period")
    out = {"region": region, "symbol": sym, "kind": kind, "op": None, "value": None, "period": None,
           "repeat": bool(req.get("repeat")), "note": str(req.get("note") or "").strip()[:120] or None}
    if kind in ("price", "ma", "rsi"):
        if op not in ("above", "below"):
            raise AlertError("Pick above or below.")
        out["op"] = op
    if kind == "price":
        if not _finite(v) or not 0 < v < 1e8:
            raise AlertError("Enter the price level, a number above zero.")
        out["value"] = round(float(v), 4)
    elif kind == "move":
        if op not in ("up", "down", "either"):
            raise AlertError("Pick up, down or either way.")
        if not _finite(v) or not 0.1 <= v <= 50:
            raise AlertError("Enter the day's move as a percent between 0.1 and 50.")
        out.update(op=op, value=round(float(v), 2))
    elif kind == "etfgap":
        if op not in ("above", "below", "either"):
            raise AlertError("Pick above its NAV, below it, or either way.")
        if not _finite(v) or not 0.1 <= v <= 50:
            raise AlertError("Enter the gap as a percent between 0.1 and 50.")
        out.update(op=op, value=round(float(v), 2))
    elif kind == "mtf":
        if op not in ("above", "below"):
            raise AlertError("Pick above or below.")
        if not _finite(v) or not 0.01 <= v <= 50:
            raise AlertError("Enter the level as a percent of shares issued, between 0.01 and 50.")
        out.update(op=op, value=round(float(v), 3))
    elif kind == "ma":
        if period not in MA_PERIODS:
            raise AlertError(f"Pick a moving average of {', '.join(map(str, MA_PERIODS))} days.")
        out["period"] = int(period)
    elif kind == "rsi":
        if not _finite(v) or not 1 <= v <= 99:
            raise AlertError("Enter an RSI level between 1 and 99.")
        out.update(value=round(float(v), 1), period=RSI_PERIOD)
    elif kind == "stage":
        if v in (None, 0):
            out["value"] = 0
        elif _finite(v) and int(v) == v and 1 <= v <= 4:
            out["value"] = int(v)
        else:
            raise AlertError("Pick Stage 1, 2, 3 or 4, or any change.")
    return out


# ---------- storage ----------
def _read(uid: str, raw: str | None = None) -> dict:
    try:
        row = json.loads((db.get_setting(KEY + uid) if raw is None else raw) or "{}")
    except (ValueError, TypeError):
        row = {}
    if not isinstance(row, dict):
        row = {}
    items = row.get("items")
    row["items"] = [a for a in items if isinstance(a, dict) and a.get("id")] if isinstance(items, list) else []
    for k in ("sent", "pending"):
        row[k] = row.get(k) if isinstance(row.get(k), list) else []
    row["uid"] = uid
    return row


def _trim(row: dict) -> str:
    triggered = [a for a in row["items"] if a.get("status") == "triggered"]
    if len(triggered) > KEEP_TRIGGERED:             # the oldest triggered ones go
        old = {a["id"] for a in sorted(triggered, key=lambda a: a.get("triggered_at") or "")[:len(triggered) - KEEP_TRIGGERED]}
        row["items"] = [a for a in row["items"] if a["id"] not in old]
    return json.dumps(row)


def _change(uid: str, fn):
    """Change a user's row atomically (db.update_setting): fn(row) edits it and returns False to leave it as it was.
    It runs again on the new row when another writer got in first, so it keeps its results in the return value."""
    out = []

    def go(raw):
        row = _read(uid, raw or "")
        out[:] = [fn(row)]
        return _trim(row) if out[0][0] else None
    db.update_setting(KEY + uid, go)
    return out[0][1]


def items(uid: str) -> list[dict]:
    return _read(uid)["items"]


def _seen(a: dict) -> tuple:
    """What an alert looked like when a check read it: if it differs when the check is applied, someone applied first."""
    return a.get("state") or {}, int(a.get("fired") or 0)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return secrets.token_hex(6)


def create(uid: str, req: dict, limit: int, seed: dict | None = None) -> dict:
    """Add an alert. `seed` is the stock's quote now, so a price alert knows which side of its level it starts on."""
    a = clean(req)
    def add(row):
        if sum(1 for x in row["items"] if x.get("status") == "active") >= limit:
            raise LimitReached(limit)
        _no_twin(row, a)
        a.update(id=new_id(), status="active", created_at=_now(), triggered_at=None, fired=0,
                 last_text=None, rev=1, state=_seed(a, seed))
        row["items"].append(a)
        return True, a
    return _change(uid, add)


def _same(a: dict, b: dict) -> bool:
    return all(a.get(k) == b.get(k) for k in ("region", "symbol", "kind", "op", "value", "period", "repeat"))


def _no_twin(row: dict, a: dict, aid: str | None = None) -> None:
    """One trigger, one alert: refuse an alert the same as one the user already has set (note aside)."""
    if any(x["id"] != aid and x.get("status") == "active" and _same(a, x) for x in row["items"]):
        raise AlertError("You already have this alert. Change its level or settings, or edit the one you have.")


def update(uid: str, aid: str, req: dict, limit: int, seed: dict | None = None) -> dict | None:
    """Change an alert's condition; it starts afresh (active again, its crossing state reset). None if not found."""
    a = clean(req)
    def edit(row):
        old = next((x for x in row["items"] if x["id"] == aid), None)
        if not old:
            return False, None
        if old.get("kind") == RULE:
            raise AlertError("This alert watches a notebook's rules. Change it in the notebook.")
        others = sum(1 for x in row["items"] if x.get("status") == "active" and x["id"] != aid)
        if others >= limit:
            raise LimitReached(limit)
        _no_twin(row, a, aid)
        # a disclosure alert keeps what it already sent when only its settings changed, so the last days' deals the
        # evening feed still holds aren't sent again; any other change starts from now
        same = old.get("kind") == a["kind"] and old.get("symbol") == a["symbol"] and old.get("region") == a["region"]
        state = _seed(a, seed)
        if same and a["kind"] in EVENTS:
            state = {k: v for k, v in (old.get("state") or {}).items() if k in ("seen", "day", "side")}
        old.update(a, status="active", triggered_at=None, rev=int(old.get("rev") or 0) + 1, state=state)
        if not same:
            old["created_at"] = _now()
        return True, old
    return _change(uid, edit)


def delete(uid: str, aid: str | None = None, triggered: bool = False) -> int:
    """Remove one alert, or every triggered one. Returns how many went."""
    def drop(row):
        keep = [a for a in row["items"] if not (a["id"] == aid or (triggered and a.get("status") == "triggered"))]
        gone = len(row["items"]) - len(keep)
        row["items"] = keep
        return bool(gone), gone
    return _change(uid, drop)


class LimitReached(Exception):
    def __init__(self, limit: int):
        super().__init__(limit)
        self.limit = limit


def _seed(a: dict, quote: dict | None) -> dict:
    """Where a price alert starts: on which side of its level the price is now."""
    p = (quote or {}).get("price")
    if a["kind"] == "price" and _finite(p):
        at = (quote or {}).get("at")
        return {"side": _side(p, a["value"]), **({"at": at} if _time(at) else {})}
    return {}


# ---------- a price's own time (Release 242) ----------
# India's live feed can be down while a delayed price answers. An alert goes on from it, says so, and never takes it for news: a crossing is
# judged in the order of the trades, so a delayed price older than the last one judged is passed over (it fired "crossed above" on a price
# from before the fall that had just been seen live).
def _time(at) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(at).replace("Z", "+00:00")) if at else None
    except ValueError:
        return None
    return t.replace(tzinfo=timezone.utc) if t and t.tzinfo is None else t


def as_of(q: dict | None, region: str, today: str | None = None) -> str | None:
    """"price delayed, as of 10:32 am" for a quote that isn't live (with its day when that isn't today), else None."""
    if not (q or {}).get("delayed"):
        return None
    t = _time(q.get("at"))
    if not t:
        return "price delayed"
    t = t.astimezone(ZoneInfo(BY_ID[region]["tz"]))
    today = today or datetime.now(t.tzinfo).date().isoformat()
    day = "" if t.date().isoformat() == today else f" on {t.day} {t:%b}"
    return f"price delayed, as of {t.strftime('%I:%M').lstrip('0')} {t.strftime('%p').lower()}{day}"


def judgeable(snap: dict, *seen) -> bool:
    """Whether an alert may be judged on this price: never one kept from before, never a delayed one of an earlier session or of no known
    time, and never one that traded before the last price already judged (`seen`: times of those, live or delayed)."""
    if snap.get("kept"):
        return False
    t = _time(snap.get("at"))
    if snap.get("delayed") and (not t or _day(snap["at"], snap.get("tz") or "UTC") != snap["today"]):
        return False
    return not any(t and s and t < s for s in map(_time, seen))


# ---------- the conditions ----------
def _side(x: float, level: float) -> str | None:
    return "above" if x > level else "below" if x < level else None


def series_with(bars: list[dict], price: float, today: str, tz: str) -> pd.Series:
    """Daily closes with today's live price as the last close (replacing today's candle when there is one)."""
    closes = [float(b["c"]) for b in bars]
    if bars and _day(bars[-1].get("t"), tz) == today:
        closes[-1] = price
    else:
        closes.append(price)
    return pd.Series(closes, dtype=float)


def _day(t, tz: str) -> str | None:
    try:
        if isinstance(t, (int, float)):
            d = datetime.fromtimestamp(t / 1000 if t > 1e11 else t, timezone.utc)
        else:
            d = datetime.fromisoformat(str(t).replace("Z", "+00:00"))
        return (d.astimezone(ZoneInfo(tz)) if d.tzinfo else d).date().isoformat()
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def _prior_year(bars: list[dict], today: str, tz: str) -> list[dict]:
    """The candles of the 365 days before today: the one 1-year window every page's range uses (R12-003; the last 252
    candles could reach 368 days back)."""
    done = bars[:-1] if bars and _day(bars[-1].get("t"), tz) == today else bars
    try:
        start = (datetime.fromisoformat(today) - timedelta(days=365)).date().isoformat()
    except (TypeError, ValueError):
        return done[-YEAR:]
    return [b for b in done if (_day(b.get("t"), tz) or "") > start]


def _cross(a: dict, state: dict, x: float, level: float) -> tuple[bool, dict]:
    """A crossing: x moved from one side of the level to the side the alert watches. The first look only arms it."""
    now = _side(x, level)
    before = state.get("side")
    if now is None:                     # exactly on the level: wait to see which way it goes
        return False, state
    state = {**state, "side": now}
    return (before is not None and before != now and now == a["op"]), state


def evaluate(a: dict, snap: dict) -> tuple[str | None, dict]:
    """Check one alert against a stock's numbers now. Returns the message when it fires (else None) and the alert's
    new state. `snap` has price, change_pct, and for the alerts that need them, daily bars; plus today (the market's
    date) and tz."""
    st = dict(a.get("state") or {})
    p, region, sym = snap.get("price"), a["region"], a["symbol"]
    if not _finite(p) or p <= 0 or not judgeable(snap, st.get("at")):
        return None, st
    today = snap["today"]
    now = money(p, region)
    k, op, v = a["kind"], a.get("op"), a.get("value")
    text = None
    if k == "price":
        fired, st = _cross(a, st, p, v)
        if fired:
            text = f"{sym} crossed {op} {money(v, region, p)} (now {money(p, region, v)})"
    elif k == "move":
        chg = snap.get("change_pct")
        if _finite(chg) and ((op == "up" and chg >= v) or (op == "down" and chg <= -v) or (op == "either" and abs(chg) >= v)):
            text = f"{sym} is {'up' if chg > 0 else 'down'} {abs(chg):.1f}% today (now {now})"
    elif k == "etfgap":
        g = snap.get("gap") or {}
        x = g.get("gap")
        if _finite(x) and ((op == "above" and x >= v) or (op == "below" and x <= -v) or (op == "either" and abs(x) >= v)):
            text = g.get("text") or f"{sym} is {abs(x):.2f}% {'above' if x > 0 else 'below'} its NAV (now {now})"
    else:
        bars = snap.get("bars") or []
        tz = snap.get("tz") or "UTC"
        if k in ("ma", "rsi", "stage"):
            c = series_with(bars, p, today, tz)
            if k == "ma":
                if len(c) < a["period"]:
                    return None, st
                avg = float(c.tail(a["period"]).mean())
                fired, st = _cross(a, st, p, avg)
                if fired:
                    text = f"{sym} crossed {op} its {a['period']}-day average of {money(round(avg, 2), region, p)} (now {money(p, region, round(avg, 2))})"
            elif k == "rsi":
                r = rsi(c, RSI_PERIOD).iloc[-1]
                if pd.isna(r):
                    return None, st
                fired, st = _cross(a, st, float(r), v)
                if fired:
                    text = f"{sym}'s {RSI_PERIOD}-day RSI crossed {op} {_num(v)} (now {float(r):.1f}; price {now})"
            else:
                s = stage(c, 150, 20).iloc[-1]
                if pd.isna(s):
                    return None, st
                s, before = int(s), st.get("stage")
                st["stage"] = s
                if before is not None and s != before and (not v or s == v):
                    text = f"{sym} moved from Stage {before} to Stage {s} (now {now})"
        else:
            year = _prior_year(bars, today, tz)
            if len(year) < 20:
                return None, st
            if k == "high52":
                hi = max(float(b["h"]) for b in year)
                if p > hi:
                    text = f"{sym} traded above its 52-week high of {money(hi, region, p)} (now {money(p, region, hi)})"
            else:
                lo = min(float(b["l"]) for b in year)
                if p < lo:
                    text = f"{sym} traded below its 52-week low of {money(lo, region, p)} (now {money(p, region, lo)})"
    if text and a.get("repeat") and (a.get("state") or {}).get("day") == today:
        text = None                     # a repeating alert fires at most once a day (its crossings still count)
    if text:
        st["day"] = today
        if late := as_of(snap, region, today):
            text = f"{text.replace('(now ', '(')}, {late}"
    if st != (a.get("state") or {}) and _time(snap.get("at")):
        st["at"] = snap["at"]           # the trade this state was judged on (written only with a change, not each minute)
    return text, st


# ---------- market hours ----------
def market_open(region: str, now: datetime) -> str | None:
    """The market's date when it's open now (plus a few minutes after the close), else None."""
    from .data.calendar import is_trading_day
    m = BY_ID[region]
    local = now.astimezone(ZoneInfo(m["tz"]))
    hhmm = local.strftime("%H:%M")
    close = (datetime.strptime(m["hours"]["close"], "%H:%M") + timedelta(minutes=AFTER_CLOSE)).strftime("%H:%M")
    if not (m["hours"]["open"] <= hhmm <= close) or not is_trading_day(region, local.date()):
        return None
    return local.date().isoformat()


# ---------- throttling and delivery ----------
def _recent(sent: list, now: datetime, within: timedelta) -> int:
    n = 0
    for t in sent:
        try:
            if now - datetime.fromisoformat(t) < within:
                n += 1
        except (ValueError, TypeError):
            continue
    return n


def may_send(sent: list, now: datetime) -> bool:
    """Under the per-user limits: PER_HOUR messages an hour and PER_DAY a day."""
    return _recent(sent, now, timedelta(hours=1)) < PER_HOUR and _recent(sent, now, timedelta(days=1)) < PER_DAY


def message(texts: list[str]) -> tuple[str, str]:
    """(subject, text) for one or more fired alerts."""
    if len(texts) == 1:
        subject = "StratLab alert: " + texts[0]
    else:
        subject = f"StratLab: {len(texts)} of your alerts fired"
    shown = texts[:10] + ([f"and {len(texts) - 10} more on your Alerts page"] if len(texts) > 10 else [])
    body = "\n".join(shown) + "\n\nFrom the alerts you set on StratLab. Facts, not advice."
    return subject[:150], body


def bulleted(text: str) -> str:
    """The alert lines as rows for the email: each fired alert on its own line, the closing line kept as small print."""
    out = []
    for line in text.split("\n"):
        keep = not line.strip() or line.startswith("- ") or "advice" in line.lower() or line.startswith("and ") and "more" in line
        out.append(line if keep else "- " + line)
    return "\n".join(out)


def deliver(profile: dict, subject: str, text: str) -> list[str]:
    """Phone and Telegram as set up in Account, and email only to an address the user confirmed."""
    from . import alerts
    sent = []
    for channel, job in alerts.jobs_for(profile, subject, text, "/alerts"):
        if channel == "email":
            continue
        try:
            if alerts.reached(channel, job()):
                sent.append(channel)
        except Exception as e:
            print("stock alert failed:", channel, str(e)[:120])
    to = alerts.newsletter_email(profile)
    if to and alerts.email_ready() and alerts.email_confirmed(profile) and alerts.alert_emails_on(profile.get("id")):
        try:
            alerts.send_message(to, subject, bulleted(text), "/alerts", "Price and stock alerts",
                                "You get this because you set these alerts on StratLab.", uid=profile.get("id"))
            sent.append("email")
        except Exception as e:
            print("stock alert failed: email", str(e)[:120])
    return sent


def channels(profile: dict) -> list[str]:
    """Where this user's alerts would go now."""
    from . import alerts
    out = [c for c, _ in alerts.jobs_for(profile, "", "", "/alerts") if c != "email"]
    if alerts.newsletter_email(profile) and alerts.email_ready() and alerts.email_confirmed(profile) and alerts.alert_emails_on(profile.get("id")):
        out.append("email")
    return out


# ---------- the checker ----------
def _on_price(a: dict) -> bool:
    """Checked against the price through the day, not in the evening (exchange disclosures) or after the close (own rules)."""
    return a.get("kind") not in EVENTS and a.get("kind") != RULE


class Checker:
    """Checks every active alert for the markets open now. Plugged into the scan-alert job's loop.

    quotes(region, symbols) -> {symbol: {"price", "change_pct", ...} | None}, in batches;
    bars(region, symbol) -> daily candles; limit(profile) -> active alerts the user's plan checks;
    send(profile, subject, text) -> channels reached; gaps(symbol, price) -> an ETF's gap to its NAV (etf_nav.gap_now);
    kind_ok(profile, kind) -> the user's plan checks that kind of alert."""

    def __init__(self, quotes, bars, limit, send=deliver, profile=None, gaps=None, kind_ok=None):
        self.quotes, self.bars, self.limit, self.send = quotes, bars, limit, send
        self.gaps, self.kind_ok = gaps or (lambda s, p: None), kind_ok or (lambda p, k: True)
        self.profile = profile or db.cached_profile
        self.judged: dict[tuple, str] = {}           # (market, stock) -> the time of the last price judged, for the stocks checked last
        self.status = {"last_run": None, "checked": 0, "fired": 0, "sent": 0, "last_error": None}

    def _quotes(self, region: str, syms: list[str]) -> dict:
        out = {}
        for i in range(0, len(syms), QUOTE_BATCH):
            try:
                out.update(self.quotes(region, syms[i:i + QUOTE_BATCH]) or {})
            except Exception as e:          # one batch failing mustn't stop the rest
                self.status["last_error"] = str(e)[:200]
        return out

    def tick(self, now: datetime) -> None:
        days = {r: d for r in REGIONS if (d := market_open(r, now))}
        if not days:
            return
        users: dict[str, list[dict]] = {}
        waiting: set[str] = set()                    # users with texts waiting to go out
        for key, raw in db.all_settings_with_prefix(KEY):
            uid = key[len(KEY):]
            try:
                row = json.loads(raw)
            except (ValueError, TypeError):
                continue
            mine = [a for a in (row.get("items") or []) if isinstance(a, dict) and a.get("status") == "active"]
            if mine or (isinstance(row, dict) and row.get("pending")):
                users[uid] = sorted(mine, key=lambda a: a.get("created_at") or "")
            if isinstance(row, dict) and row.get("pending"):
                waiting.add(uid)
        # a plan's limit: alerts beyond it (after a downgrade) wait, the oldest are checked
        todo: dict[str, list[dict]] = {}
        profiles: dict[str, dict] = {}
        for uid, mine in users.items():
            if uid not in waiting and not any(a.get("region") in days and _on_price(a) for a in mine):
                continue                    # nothing to check now and nothing to send: no profile read
            try:
                profiles[uid] = self.profile(uid)
            except Exception:
                continue
            todo[uid] = [a for a in mine[:self.limit(profiles[uid])] if a.get("region") in days and _on_price(a)
                         and self.kind_ok(profiles[uid], a.get("kind"))]
        fired: dict[str, dict[str, tuple]] = {}      # uid -> alert id -> (text, new state, rev, _seen)
        checked = 0
        for region, today in days.items():
            mine = [(uid, a) for uid, xs in todo.items() for a in xs if a["region"] == region]
            syms = sorted({a["symbol"] for _, a in mine})
            if not syms:
                continue
            quotes = self._quotes(region, syms)
            before = self.judged
            for sym, q in quotes.items():
                # an older trade than the one judged a minute ago (the live feed dropped, a delayed price came): no news in it
                if q and not judgeable({**q, "today": today, "tz": BY_ID[region]["tz"]}, before.get((region, sym))):
                    quotes[sym] = None
            self.judged = {**{k: v for k, v in before.items() if k[0] != region or k[1] in syms},
                           **{(region, s): q["at"] for s, q in quotes.items() if q and _time(q.get("at"))}}
            bars: dict[str, list] = {}
            for sym in sorted({a["symbol"] for _, a in mine if a["kind"] in NEEDS_BARS}):
                if (quotes.get(sym) or {}).get("price") is None:
                    continue
                try:
                    bars[sym] = self.bars(region, sym)
                except Exception:
                    bars[sym] = []
            tz = BY_ID[region]["tz"]
            for uid, a in mine:
                q = quotes.get(a["symbol"]) or {}
                snap = {"price": q.get("price"), "change_pct": q.get("change_pct"), "bars": bars.get(a["symbol"]),
                        "today": today, "tz": tz, "at": q.get("at"), "delayed": q.get("delayed")}
                if a["kind"] == "etfgap":
                    snap["gap"] = self.gaps(a["symbol"], q.get("price"))
                try:
                    text, st = evaluate(a, snap)
                except Exception as e:      # odd data for one stock mustn't stop the others
                    self.status["last_error"] = f"{a['symbol']}: {str(e)[:150]}"
                    continue
                checked += 1
                if text or st != (a.get("state") or {}):
                    fired.setdefault(uid, {})[a["id"]] = (text, st, a.get("rev"), _seen(a))
        n_fired = n_sent = 0
        for uid in users:
            if uid not in profiles or not (uid in fired or uid in waiting):
                continue                    # no profile (its texts stay waiting), or nothing fired and nothing waiting
            changes = fired.get(uid, {})
            try:                            # one user's failed write mustn't skip the users after them
                texts = apply(uid, changes, now)
                n_fired += sum(1 for t, *_ in changes.values() if t)
                if texts and flush(uid, profiles[uid], texts, now, self.send):
                    n_sent += 1
            except Exception as e:
                self.status["last_error"] = f"{uid}: {str(e)[:150]}"
                print("stock alerts: one user failed:", type(e).__name__, str(e)[:120])
        self.status.update(last_run=now.isoformat(), checked=checked, fired=n_fired, sent=n_sent)


RETRY_AFTER = timedelta(hours=1)    # a message nobody could be reached with waits this long before the next try


def _waiting(row: dict, now: datetime) -> bool:
    """Whether the user's last message reached no channel less than RETRY_AFTER ago."""
    try:
        return datetime.fromisoformat(row["retry_at"]) > now
    except (KeyError, ValueError, TypeError):
        return False


def _entry(p, now: datetime) -> list | None:
    """A waiting text as [text, when it fired]: a plain string stored before the time was kept is taken as fired now."""
    if isinstance(p, str):
        return [p, now.isoformat()]
    if isinstance(p, (list, tuple)) and len(p) in (2, 3) and isinstance(p[0], str):
        return [p[0], p[1], *p[2:]]       # a third item, when there is one, is the id of the alert that fired it
    return None


def _fresh(pending: list, now: datetime) -> list[list]:
    """The waiting texts that are under PENDING_FOR old."""
    out = []
    for p in pending:
        e = _entry(p, now)
        if not e:
            continue
        try:
            if now - datetime.fromisoformat(e[1]) >= PENDING_FOR:
                continue
        except (ValueError, TypeError):
            e[1] = now.isoformat()        # no readable time: counted from now
        out.append(e)
    return out


def flush(uid: str, profile: dict, texts: list[str], now: datetime, send=deliver) -> bool:
    """Send the texts apply handed out for one user in one message, and count it against their limits. apply took them
    off the waiting list as it handed them out (at most once, as results and filings: a kill between the send and this
    write drops a message, never doubles one). When no channel got the message, they go back on the waiting list (tried
    again after RETRY_AFTER, so a user with no channel isn't retried every check) and nothing is counted."""
    subject, body = message(texts)
    try:
        reached = bool(send(profile, subject, body))
    except Exception as e:
        print("stock alert failed:", uid, str(e)[:120])
        reached = False
    def done(row):
        flying = row.pop("sending", None)
        row.pop("claim", None)
        if not isinstance(flying, list):    # handed out before texts left the list on hand-out: they are still on it
            left = list(row["pending"])
            for t in texts:
                at = next((i for i, p in enumerate(left) if (_entry(p, now) or [None])[0] == t), None)
                if at is not None:
                    left.pop(at)
            row["pending"], flying = left, []
        pool = [e for e in (_entry(p, now) for p in flying) if e]
        back = []
        for t in texts:                 # each with the time it fired; one that came from elsewhere is dated now
            at = next((i for i, e in enumerate(pool) if e[0] == t), None)
            back.append(pool.pop(at) if at is not None else [t, now.isoformat()])
        if reached:
            row["sent"] = [t for t in row["sent"] if _recent([t], now, timedelta(days=1))] + [now.isoformat()]
            row.pop("retry_at", None)
        else:
            row["pending"] = (back + row["pending"])[-MAX_PENDING:]
            row["retry_at"] = (now + RETRY_AFTER).isoformat()
        return True, None
    _change(uid, done)
    return reached


def hold(uid: str, texts: list[str], now: datetime) -> None:
    """Put texts on the user's waiting list, for the next check to send (a message the limits don't allow yet)."""
    def go(row):
        row["pending"] = (_fresh(row["pending"], now) + [[t, now.isoformat()] for t in texts])[-MAX_PENDING:]
        return True, None
    _change(uid, go)


def _claimed(row: dict, now: datetime) -> bool:
    """Whether texts were handed out for sending less than CLAIM_FOR ago and not yet reported on by flush."""
    try:
        return datetime.fromisoformat(row["claim"]) > now - CLAIM_FOR
    except (KeyError, ValueError, TypeError):
        return False


def apply(uid: str, changes: dict, now: datetime) -> list[str]:
    """Save each alert's new state, mark the fired ones triggered (or keep repeating ones on), and return the texts
    to send now: everything waiting, when the user is under the message limits. The texts leave the waiting list as they
    are handed out, recorded as being sent, so a send whose write after it failed (or a process that stopped in between)
    is never sent again; a hand-out older than CLAIM_FOR that flush never reported on is dropped."""
    def go(row):
        dirty = False
        if "sending" in row and not _claimed(row, now):     # handed out and never reported on: dropped, not sent again
            row.pop("sending", None)
            row.pop("claim", None)
            dirty = True
        ids = {a["id"] for a in row["items"]}
        kept = [e for e in _fresh(row["pending"], now) if len(e) < 3 or e[2] in ids]     # a deleted alert's text isn't sent
        if kept != row["pending"]:
            row["pending"], dirty = kept, True
        for a in row["items"]:
            hit = changes.get(a["id"])
            if not hit or hit[2] != a.get("rev") or a.get("status") != "active":
                continue                # edited or deleted while this check ran: leave it
            if len(hit) > 3 and hit[3] != _seen(a):
                continue                # moved on since this check read it (another check applied first)
            text, st = hit[0], hit[1]
            a["state"] = st
            dirty = True
            if text:
                a.update(last_text=text, triggered_at=now.isoformat(), fired=int(a.get("fired") or 0) + 1)
                if not a.get("repeat"):
                    a["status"] = "triggered"
                row["pending"] = (row["pending"] + [[text, now.isoformat(), a["id"]]])[-MAX_PENDING:]
        texts = []
        if row["pending"] and may_send(row["sent"], now) and not _waiting(row, now) and not _claimed(row, now):
            texts, row["claim"] = [e[0] for e in row["pending"]], now.isoformat()
            row["sending"], row["pending"] = row["pending"], []
            dirty = True
        return dirty, texts
    return _change(uid, go)


# ---------- alerts on exchange disclosures (insider trades, bulk and block deals) ----------
IST = ZoneInfo("Asia/Kolkata")


def _after(d: dict, created) -> bool:
    """Whether a disclosure was filed after the alert was set. With a time, it is compared with the moment the alert
    was created; with only a date, a day before the alert's creation day is out and the creation day itself is too (the
    time isn't known), so only later days count."""
    when = str(d.get("filed") or d.get("at") or d.get("date") or d.get("day") or "").strip()
    try:
        made = datetime.fromisoformat(str(created).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return when[:10] >= str(created or "")[:10]       # no readable creation time: the old date comparison
    if made.tzinfo is None:
        made = made.replace(tzinfo=timezone.utc)
    if len(when) > 10:
        try:
            t = datetime.fromisoformat(when.replace("Z", "+00:00").replace(" ", "T"))
        except ValueError:
            return when[:10] > made.astimezone(IST).date().isoformat()
        return (t if t.tzinfo else t.replace(tzinfo=IST)) > made           # filing times are India's
    return when > made.astimezone(IST).date().isoformat()


def evaluate_event(a: dict, rows: list[dict]) -> tuple[str | None, dict]:
    """An alert on disclosures: the deals of its kind on its stock that it hasn't sent yet, filed since it was set.
    Returns the message (else None) and the alert's new state."""
    st = dict(a.get("state") or {})
    if a["kind"] == "mtf":
        return _evaluate_mtf(a, rows, st)
    seen = [x for x in st.get("seen") or [] if isinstance(x, str)]
    new = [d for d in rows if isinstance(d, dict) and d.get("kind") in EVENTS.get(a["kind"], ()) and d.get("symbol") == a["symbol"]
           and d.get("id") not in seen and _after(d, a.get("created_at"))]
    if not new:
        return None, st
    st["seen"] = (seen + [d["id"] for d in new])[-MAX_SEEN:]
    if a["kind"] == "mwpl":
        return f"{a['symbol']}: {new[-1].get('text') or 'MWPL use crossed 80%.'} From the exchange's open interest files", st
    if a["kind"] == "surveillance":
        from .surveillance import change_text
        return f"{a['symbol']} {'; '.join(change_text(d) for d in new[:4])}. From exchange surveillance lists", st
    if a["kind"] == "bizupdate":
        d = new[0]
        said = d.get("text") or "a new business update"
        return f"{a['symbol']} filed a business update: {said}. From the company's exchange filing", st
    from .deals import describe as say
    more = f"; and {len(new) - 1} more" if len(new) > 1 else ""
    return f"{a['symbol']}: {say(new[0])}{more}. From exchange disclosures", st


def _short(day) -> str:
    """"14 Oct": the date as the other alert texts write it."""
    try:
        d = datetime.fromisoformat(str(day)[:10])
        return f"{d.day} {d:%b}"
    except ValueError:
        return str(day)


def _evaluate_mtf(a: dict, rows: list[dict], st: dict) -> tuple[str | None, dict]:
    """A level on a stock's margin-funded shares as a percent of shares issued: fires when the newest day crosses to
    the alert's side of it from the other side (the first day seen only sets the side)."""
    mine = sorted((d for d in rows if isinstance(d, dict) and d.get("kind") == "mtf" and d.get("symbol") == a["symbol"]
                   and _finite(d.get("pct"))), key=lambda d: str(d.get("day") or ""))
    if not mine:
        return None, st
    d = mine[-1]
    if str(d.get("day") or "") <= str(st.get("day") or ""):
        return None, st
    side = "above" if d["pct"] > a["value"] else "below"
    was = st.get("side")
    if was is None and _finite(d.get("was")):
        was = "above" if d["was"] > a["value"] else "below"
    st.update(side=side, day=d.get("day"))
    if was is None or was == side or side != a["op"]:
        return None, st
    return (f"{a['symbol']}: margin-funded shares were {d['pct']:.2f}% of shares issued on {_short(d.get('day'))} "
            f"({money(float(d.get('crore') or 0), 'IN')} crore funded), {side} your {a['value']:g}% level. "
            "From the exchange's margin trading disclosure"), st


def fire_events(*a, **kw) -> int:
    """fire_events_counted's messages sent (the jobs that only count them)."""
    return fire_events_counted(*a, **kw)[0]


def fire_events_counted(rows: list[dict], now: datetime, limit, send=deliver, profile=None, kind_ok=None) -> tuple[int, int]:
    """Check every active alert on insider trades and deals against the disclosures in `rows` (the evening's read of
    the whole market) and send what fired, within each user's plan and message limits. Returns (messages sent, users it
    failed for)."""
    profile = profile or db.cached_profile
    by_sym: dict[str, list[dict]] = {}
    for d in rows:
        by_sym.setdefault(d.get("symbol"), []).append(d)
    sent, failed = 0, 0
    for key, raw in db.all_settings_with_prefix(KEY):
        uid = key[len(KEY):]
        row = db.json_value(raw, {})
        active = sorted((a for a in row.get("items") or [] if isinstance(a, dict) and a.get("status") == "active"),
                        key=lambda a: a.get("created_at") or "")
        if not any(a.get("kind") in EVENTS for a in active):
            continue
        try:
            p = profile(uid)
            mine = active[:limit(p)]                 # over the plan's limit (after a downgrade): the oldest count
        except Exception:
            failed += 1
            continue
        try:                                         # one user's malformed alert or a conflict never stops the rest
            changes = {}
            for a in mine:
                if a.get("kind") not in EVENTS or a.get("region") != "IN" or not a.get("id"):
                    continue
                if kind_ok and not kind_ok(p, a["kind"]):     # a paid kind after a downgrade waits
                    continue
                text, st = evaluate_event(a, by_sym.get(a.get("symbol"), []))
                if text or st != (a.get("state") or {}):
                    changes[a["id"]] = (text, st, a.get("rev"), _seen(a))
            texts = apply(uid, changes, now)
            if texts and flush(uid, p, texts, now, send):
                sent += 1
        except Exception as e:
            failed += 1
            print("stock alerts: events for one user failed:", type(e).__name__, str(e)[:120])
    return sent, failed
