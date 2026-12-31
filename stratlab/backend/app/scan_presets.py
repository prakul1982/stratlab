"""Trend scan presets: named rule sets over the indicators the rules engine already has, and the stored results of the
daily run.

A preset is a short list of the same conditions the strategy builder uses (every one must hold) plus, for the
Bollinger squeeze, one check on the width of the bands. A scan says only what was true of the chart: "matches <rule>
as of <date>", with the numbers. It never says to buy or sell.

Where the answers come from:
- Small groups (a watchlist, the 20 to 50 stocks of a ready-made group) are read live, from the daily candles the
  Stage 2 + Supertrend scan already caches (scan.run_preset).
- Large groups (NIFTY 500, S&P 500) are worked out once a day by the breadth run, which already reads every member's
  candles after the close; the matches of every preset are stored beside its counts (scanres:<group>), so a scan of
  500 stocks is one read, not 500 chart requests."""
import json
import math
from datetime import date, datetime
from zoneinfo import ZoneInfo

import numpy as np

from . import db
from pydantic import ValidationError

from .engine.core import OP_NAME, Ctx, eval_cond
from .engine.indicators import compute, ref_name
from .models import Cond, Ref

KEY = "scanres:"                   # scanres:<group> = {"as_of", "at", "checked", "counts", "rows"}
MIN_BARS = 60                      # fewer daily candles than this and nothing is worked out
MAX_BARS = 330                     # only the latest candles matter (the longest rule looks back 253): older ones are left out for speed
YEAR = 252                         # trading days in 52 weeks
SQUEEZE_DAYS, SQUEEZE_PCT = 120, 0.2
# groups whose results the daily run stores (the group ids of breadth.GROUPS)
STALE_DAYS = 10                    # a stock whose last candle is this much older than the group's newest is suspended or delisted: left out
STORED = {"IN": "nifty500", "US": "sp500"}
WHOLE_DAY = ("volume_surge",)      # rules that hold a whole day's volume against an average: not judged on a session still going on (RC2A-022)


def _c(l: dict, op: str, r: dict) -> dict:
    return {"l": l, "op": op, "r": r}


def _num(v: float) -> dict:
    return {"t": "num", "v": v}


PRICE = {"t": "price"}
PRESETS: list[dict] = [
    {"id": "st_s2", "name": "Stage 2 + Supertrend", "within": 1,
     "text": "The price is above a rising 150-day average (Stage 2) and above the Supertrend (10 days, 3 times the average daily range).",
     "rules": [_c({"t": "stage", "p": 150, "m": 20}, "eq", _num(2)), _c(PRICE, "gt", {"t": "supertrend", "p": 10, "m": 3})]},
    {"id": "high52", "name": "52-week high breakout", "within": 3,
     "text": "The close went above the highest high of the previous 252 trading days (about 52 weeks).",
     "rules": [_c(PRICE, "xa", {"t": "dc_upper", "p": YEAR})]},
    {"id": "golden_cross", "name": "Golden cross (50/200)", "within": 5,
     "text": "The 50-day average crossed above the 200-day average.",
     "rules": [_c({"t": "sma", "p": 50}, "xa", {"t": "sma", "p": 200})]},
    {"id": "rsi_bounce", "name": "RSI oversold bounce", "within": 3,
     "text": "The 14-day RSI crossed back above 30, after closing at or below it.",
     "rules": [_c({"t": "rsi", "p": 14}, "xa", _num(30))]},
    {"id": "volume_surge", "name": "Volume surge", "within": 1,
     "text": "Volume was more than 2 times its average of the 20 days before, and the close was above the previous close.",
     "rules": [_c({"t": "volume"}, "gt", {"t": "vol_sma", "p": 20, "ago": 1, "k": 2}), _c(PRICE, "gt", {"t": "price", "ago": 1})]},
    {"id": "bb_squeeze", "name": "Bollinger squeeze breakout", "within": 3,
     "text": f"The close went above the upper Bollinger band (20 days, 2 standard deviations) the day after the bands' width was in the narrowest {int(SQUEEZE_PCT * 100)}% of the last {SQUEEZE_DAYS} days.",
     "rules": [_c(PRICE, "xa", {"t": "bb_upper", "p": 20, "m": 2})], "squeeze": True},
    {"id": "near_low52", "name": "Near 52-week low", "within": 1,
     "text": "The close is within 5% of the lowest low of the previous 252 trading days, or below it.",
     "rules": [_c(PRICE, "lt", {"t": "dc_lower", "p": YEAR, "k": 1.05})]},
    {"id": "pullback", "name": "Pullback in an uptrend", "within": 1,
     # the rule reads the 20-day exponential average (EMA), so the words say so (DE-006: MSFT's match used the EMA's 524.78,
     # the plain 20-day average was 526.70)
     "text": "The 50-day average is above the 200-day average and the close is above the 50-day, but below the 20-day exponential average (EMA).",
     "rules": [_c({"t": "sma", "p": 50}, "gt", {"t": "sma", "p": 200}), _c(PRICE, "gt", {"t": "sma", "p": 50}),
               _c(PRICE, "lt", {"t": "ema", "p": 20})]},
]
for _p in PRESETS:
    _p["conds"] = [Cond.model_validate(r) for r in _p["rules"]]
BY_ID = {p["id"]: p for p in PRESETS}
DEFAULT = "high52"


# ---------- a person's own rules (UI-CO item 14: "Build your own") ----------
CUSTOM = "custom"                  # the scan id of a person's own rules
CUSTOM_RULES = 5                   # conditions a custom scan holds (every one must hold, as in a preset)
CUSTOM_WITHIN = 10                 # the furthest back a match may be: the last this many candles
CUSTOM_SAVED = 10                  # custom scans a person keeps on the account


class RuleError(ValueError):
    """A custom scan's rules that can't be run, in words the page puts under the rules' box."""


def custom_conds(raw) -> list[Cond]:
    """A person's rules as the same conditions the strategy builder and the presets use, checked before any chart is read: how many there
    are, that each is a valid condition (the builder's own model), daily candles only, and that the engine can work each one out
    (tried on made-up candles, so an indicator it can't compute is said here, not as an empty scan)."""
    if not isinstance(raw, list) or not raw:
        raise RuleError("Add at least one rule.")
    if len(raw) > CUSTOM_RULES:
        raise RuleError(f"A scan holds up to {CUSTOM_RULES} rules; this has {len(raw)}.")
    conds: list[Cond] = []
    for i, r in enumerate(raw, 1):
        try:
            c = Cond.model_validate(r)
        except ValidationError as e:
            first = e.errors()[0]
            raise RuleError(f"Rule {i}: {str(first.get('msg', 'not a valid rule')).removeprefix('Value error, ')}") from None
        if c.l.t == "num" and c.r.t == "num":
            raise RuleError(f"Rule {i} compares two plain numbers; put a price or an indicator on one side.")
        if c.l.tf or c.r.tf:
            raise RuleError(f"Rule {i} uses another timeframe; a scan reads daily candles.")
        conds.append(c)
    base = 100.0
    bars = [{"t": f"2024-{1 + (i // 28) % 12:02d}-{1 + i % 28:02d}", "o": base + i * 0.1, "h": base + i * 0.1 + 1.5, "l": base + i * 0.1 - 1.5,
             "c": base + i * 0.1 + (0.4 if i % 2 else -0.3), "v": 1000 + 10 * i} for i in range(MIN_BARS + 40)]
    try:
        ctx = Ctx(bars, False)
        for i, c in enumerate(conds, 1):
            try:
                eval_cond(ctx, c, len(bars) - 1)
            except Exception:
                raise RuleError(f"Rule {i} ({cond_words(c)}) can't be worked out on daily candles. Pick another indicator.") from None
    except RuleError:
        raise
    except Exception:
        raise RuleError("These rules couldn't be checked. Try simpler ones.") from None
    return conds


def cond_words(c) -> str:
    return f"{ref_name(c.l)} {OP_NAME[c.op]} {ref_name(c.r)}"


def custom_within(n) -> int:
    try:
        return max(1, min(CUSTOM_WITHIN, int(n)))
    except (TypeError, ValueError):
        return 1


def _custom_detail(ctx: Ctx, conds: list, i: int, live: bool) -> str:
    """The numbers behind a match of a person's own rules: each condition with the two values it compared on that candle."""
    px = ctx.val(Ref(t="price"), i)
    newest = i == len(ctx.df) - 1
    at = "Last price" if live and newest else "Closed at"
    parts = []
    for c in conds:
        left, right = ctx.val(c.l, i), ctx.val(c.r, i)
        if left is None or right is None:
            continue
        parts.append(f"{ref_name(c.l)} {_f(left)} {OP_NAME[c.op]} {ref_name(c.r)}" + ("" if c.r.t == "num" else f" {_f(right)}"))
    return f"{at} {_f(px)}: " + "; ".join(parts) if parts else ""


SAVED_KEY = "scancustom:"          # app_settings: scancustom:<uid> = [{id, name, region, rules, within}]


def _saved_key(uid: str) -> str:
    return SAVED_KEY + uid


def saved(uid: str) -> list[dict]:
    """The custom scans an account keeps: [{id, name, region, rules, within}], oldest first."""
    try:
        got = json.loads(db.get_setting(_saved_key(uid)) or "[]")
    except (ValueError, TypeError):
        return []
    return [x for x in got if isinstance(x, dict) and x.get("id")] if isinstance(got, list) else []


def save_custom(uid: str, name: str, region: str, rules: list, within: int, sid: str | None = None) -> list[dict]:
    """Keep a custom scan on the account (its rules checked first); with `sid` it replaces that one. Raises RuleError."""
    name = str(name or "").strip()[:60]
    if not name:
        raise RuleError("Give the scan a name first.")
    custom_conds(rules)
    items = saved(uid)
    item = {"id": sid or f"c{int(datetime.now().timestamp() * 1000):x}", "name": name, "region": "US" if region == "US" else "IN",
            "rules": [Cond.model_validate(r).model_dump(mode="json", exclude_none=True) for r in rules], "within": custom_within(within)}
    if sid and any(x["id"] == sid for x in items):
        items = [item if x["id"] == sid else x for x in items]
    elif len(items) >= CUSTOM_SAVED:
        raise RuleError(f"You keep up to {CUSTOM_SAVED} scans of your own. Delete one to save another.")
    else:
        items.append(item)
    db.set_setting(_saved_key(uid), json.dumps(items, separators=(",", ":")))
    return items


def remove_custom(uid: str, sid: str) -> list[dict]:
    items = [x for x in saved(uid) if x["id"] != sid]
    db.set_setting(_saved_key(uid), json.dumps(items, separators=(",", ":")))
    return items


def own_rules(uid: str, market: str, ids: list[str]) -> list[dict]:
    """The scans of this market a person kept, among `ids`, in the shape of a preset ({id, name, text, conds, within}): what the daily alert runs
    beside the ready-made rules. One whose rules can no longer be worked out is left out, never the others."""
    out = []
    for x in saved(uid) if any(i not in BY_ID for i in ids) else []:
        if x["id"] not in ids or x["id"] in BY_ID or x.get("region", "IN") != market:
            continue
        try:
            conds = custom_conds(x.get("rules"))
        except RuleError as e:
            print("scan alert: a kept scan's rules:", str(e)[:100])
            continue
        out.append({"id": x["id"], "name": str(x.get("name") or "Your own scan"), "text": "Your rules: " + "; ".join(cond_words(c) for c in conds) + ".",
                    "conds": conds, "within": custom_within(x.get("within")), "own": True})
    return out


def listing() -> list[dict]:
    """What the page shows for each preset: id, name, the rule in words, and how recent a match counts."""
    from .engine.core import cond_text
    out = []
    for p in PRESETS:
        words = [cond_text(c) for c in p["conds"]]
        if p.get("squeeze"):
            words.append(f"the bands' width the day before was in the narrowest {int(SQUEEZE_PCT * 100)}% of the last {SQUEEZE_DAYS} days")
        out.append({"id": p["id"], "name": p["name"], "text": p["text"], "rules": words, "within": p["within"]})
    return out


# ---------- working one stock out ----------
def _squeeze_flags(ctx: Ctx) -> np.ndarray:
    """True on a day when the day before had one of the narrowest band widths of the last SQUEEZE_DAYS."""
    df = ctx.df
    upper, lower, mid = (compute(Ref(t=t, p=20, m=2), df, False) for t in ("bb_upper", "bb_lower", "bb_mid"))
    width = ((upper - lower) / mid.where(mid > 0)).shift(1)
    narrow = width <= width.rolling(SQUEEZE_DAYS).quantile(SQUEEZE_PCT)
    return narrow.fillna(False).to_numpy(dtype=bool)


def _f(v: float) -> str:
    return f"{v:,.2f}"


def _day_words(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%b %Y}"


def special_sessions(days: list[str], market: str | None = None) -> list[str]:
    """The candles' days that are special sessions: a session dated on a weekend (Diwali's Muhurat trading, a Budget-day Sunday)
    or, for a market with a calendar, on a day it lists as shut. The exchange's own series counts them; some price histories
    leave them out, so an average over a window holding one differs from theirs (LIVE13B-010)."""
    out = []
    for iso in days:
        try:
            d = date.fromisoformat(str(iso)[:10])
        except ValueError:
            continue
        shut = d.weekday() >= 5
        if not shut and market:
            try:
                from .data.calendar import is_trading_day
                shut = not is_trading_day(market, d)
            except Exception:
                shut = False
        if shut:
            out.append(d.isoformat())
    return out


def _averages_note(ctx: Ctx, i: int, span: int, market: str | None = None) -> str:
    """Words for the special sessions inside the longest average's window that ends on candle i: '' when there are none."""
    try:
        days = [str(t)[:10] for t in ctx.df["t"].iloc[max(0, i - span + 1):i + 1]]
    except Exception:
        return ""
    found = special_sessions(days, market)
    if not found:
        return ""
    names = [_day_words(d) for d in found]
    listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return (f" (the averages count the exchange's special session{'s' if len(names) > 1 else ''} of {listed}, "
            "which some price histories leave out)")


def _detail(pid: str, ctx: Ctx, i: int, live: bool = False, market: str | None = None) -> str:
    """The numbers behind a match on one candle, as plain text. `live`: read just now, when the newest candle may be
    today's, still trading, so its price is the last price, not a close (R5O-023)."""
    px = ctx.val(Ref(t="price"), i)
    newest = i == len(ctx.df) - 1
    at, word = ("Last price", "last price") if live and newest else ("Closed at", "close")

    def val(t, **kw):
        return ctx.val(Ref(t=t, **kw), i)
    try:
        if pid == "high52":
            return f"{at} {_f(px)}, above the previous 252-day high of {_f(val('dc_upper', p=YEAR))}"
        if pid == "golden_cross":
            return (f"50-day average {_f(val('sma', p=50))} crossed above the 200-day average {_f(val('sma', p=200))}"
                    + _averages_note(ctx, i, 200, market))
        if pid == "rsi_bounce":
            return f"14-day RSI is {val('rsi', p=14):.1f}, back above 30 from {ctx.val(Ref(t='rsi', p=14), i - 1):.1f}"
        if pid == "volume_surge":
            v, avg = val("volume"), val("vol_sma", p=20, ago=1)
            return f"Volume {v:,.0f} is {v / avg:.1f} times the 20-day average of {avg:,.0f}; the {word} {_f(px)} is above the previous close"
        if pid == "bb_squeeze":
            return f"{at} {_f(px)}, above the upper band of {_f(val('bb_upper', p=20, m=2))}, after a squeeze"
        if pid == "near_low52":
            low = val("dc_lower", p=YEAR)
            return f"{at} {_f(px)}, {(px / low - 1) * 100:.1f}% above the previous 252-day low of {_f(low)}" if px >= low \
                else f"{at} {_f(px)}, below the previous 252-day low of {_f(low)}"
        if pid == "pullback":
            return (f"{at} {_f(px)}: above the 50-day average {_f(val('sma', p=50))}, below the 20-day EMA {_f(val('ema', p=20))}; 50-day above 200-day {_f(val('sma', p=200))}"
                    + _averages_note(ctx, i, 200, market))
        if pid == "st_s2":
            return f"Stage 2, and the {word} {_f(px)} is above the Supertrend {_f(val('supertrend', p=10, m=3))}"
    except (TypeError, ValueError, ZeroDivisionError):
        pass
    return ""


def _trend_days(ctx: Ctx, i: int) -> dict:
    """For a Stage 2 + Supertrend match: how many candles the price has been above the Supertrend and the stock in Stage
    2, counted as the scan of a small group counts them (scan.analyse), so the 500-stock groups can show the same
    fresh / already split and columns (DE-003). `stage_capped`: Stage 2 began at or before the first candle read."""
    df = ctx.df
    try:
        st = compute(Ref(t="supertrend", p=10, m=3), df, False).to_numpy()
        stg = compute(Ref(t="stage", p=150, m=20), df, False).to_numpy()
    except Exception:
        return {}
    c = df["c"].to_numpy()
    up = 0
    while up < i and c[i - up - 1] > st[i - up - 1]:
        up += 1
    since = 0
    while since < i and stg[i - since - 1] == 2:
        since += 1
    capped = since >= i or not math.isfinite(float(stg[i - since - 1]))
    return {"st_days": up + 1, "stage_days": since + 1, "stage_capped": bool(capped)}


def evaluate(bars: list[dict], through: str | None = None, only: list[str] | None = None, live: bool = False, custom: tuple[list, int] | None = None,
             market: str | None = None, own: list[dict] | None = None) -> dict | None:
    """Every preset's answer for one stock's daily candles (up to the day `through`, "YYYY-MM-DD"):
    {"as_of", "price", "chg", "matches": {id: {"days_ago", "day", "detail"}}}. None when there are too few candles.
    A preset matches when all its conditions held on one of its last `within` candles; the latest such candle counts."""
    rows = [b for b in bars or [] if isinstance(b, dict) and (through is None or str(b.get("t"))[:10] <= through)]
    if len(rows) < MIN_BARS:
        return None
    rows = rows[-MAX_BARS:]
    try:
        ctx = Ctx(rows, False)
    except (KeyError, ValueError, TypeError):
        return None
    df = ctx.df
    last = len(df) - 1
    close, prev = float(df["c"].iloc[-1]), float(df["c"].iloc[-2])
    if not (math.isfinite(close) and close > 0):
        return None
    out = {"as_of": str(rows[-1]["t"])[:10], "price": close, "chg": (close / prev - 1) * 100 if prev > 0 else None, "matches": {}}
    # a person's own rules (custom: the conditions and how many candles back a match may be) are one more "preset", worked out the same way
    # (`own`: the scans a person kept, own_rules(), beside the presets asked for, all from this one read of the candles)
    todo = [{"id": CUSTOM, "within": custom[1], "conds": custom[0], "own": True}] if custom else [*PRESETS, *(own or [])]
    for p in todo:
        if only is not None and p["id"] not in only:
            continue
        try:
            squeeze = _squeeze_flags(ctx) if p.get("squeeze") else None
            for back in range(min(p["within"], last)):
                i = last - back
                if squeeze is not None and not squeeze[i]:
                    continue
                if all(eval_cond(ctx, c, i) for c in p["conds"]):
                    detail = _custom_detail(ctx, p["conds"], i, live) if p.get("own") else _detail(p["id"], ctx, i, live, market)
                    out["matches"][p["id"]] = {"days_ago": back, "day": str(rows[i]["t"])[:10], "detail": detail,
                                               **(_trend_days(ctx, i) if p["id"] == "st_s2" else {})}
                    break
        except Exception as e:      # one preset's data problem leaves the others' answers standing
            print("scan preset:", p["id"], str(e)[:100])
    return out


def whole(bars: list[dict], through: str | None = None, live: bool = False, only: list[str] | None = None, market: str | None = None) -> dict | None:
    """Every rule's answer for one stock, with where its trend stands ("state": its Stage and Supertrend, and for how many days), as the scan of a small group
    counts them (scan.analyse): what the trend scan's page draws, one read of the stock's candles for all of it."""
    from . import scan
    out = evaluate(bars, through, only=only, live=live, market=market)
    if out is None:
        return None
    rows = [b for b in bars if isinstance(b, dict) and (through is None or str(b.get("t"))[:10] <= through)][-MAX_BARS:]
    try:
        a = scan.analyse(rows) or {}
    except Exception as e:             # the state left out, never the rules' answers
        print("scan state:", str(e)[:100])
        a = {}
    return {**out, "state": {k: a.get(k) for k in STATE}}


STATE = ("stage", "stage_days", "stage_capped", "st_up", "st_days", "signal")


def on_last_trade(detail: str, read_px: float, close: float) -> str:
    """A stored match's numbers when the day's official close differs from the price it was read on: the price named as the
    last trade it was, and the official close beside it, so the row's price and its numbers agree (R11C-008)."""
    f = _f(float(read_px))
    text = detail.replace(f"Closed at {f}", f"Last traded at {f}").replace(f"the close {f}", f"the last trade {f}")
    return (f"{text}. Read on the last trade; the official close, {_f(float(close))}, came after this list was read, "
            "and the list is read again once the day's official closes are in.")


# ---------- the daily results ----------
def is_stale(last: str, newest: str | None) -> bool:
    """A last candle ("YYYY-MM-DD..." ) more than STALE_DAYS before the newest one in the group."""
    try:
        return bool(newest) and (date.fromisoformat(newest[:10]) - date.fromisoformat(str(last)[:10])).days > STALE_DAYS
    except ValueError:
        return False


def lag_sessions(last: str, newest: str | None) -> int:
    """Weekdays between a stock's last candle and the group's newest one: how many sessions it is behind."""
    try:
        return int(np.busday_count(str(last)[:10], str(newest)[:10])) if newest and str(newest)[:10] > str(last)[:10] else 0
    except ValueError:
        return 0


def lagged(m: dict | None, last: str, newest: str | None, pid: str, within: int | None = None) -> dict | None:
    """A match counted from the group's newest session, not the stock's own last candle: a stock that stopped trading a
    few sessions ago matched that long ago, and one past the preset's window doesn't match now."""
    lag = lag_sessions(last, newest)
    if not m or not lag:
        return m
    days_ago = m["days_ago"] + lag
    return {**m, "days_ago": days_ago} if days_ago < (within if within is not None else BY_ID[pid]["within"]) else None


def build(per_stock: dict[str, dict], now: datetime | None = None) -> dict:
    """The stored shape for one group from {symbol: evaluate() answer}: only stocks that match something get a row."""
    rows, counts = [], {p["id"]: 0 for p in PRESETS}
    newest = max((r["as_of"] for r in per_stock.values() if r), default=None)
    per_stock = {k: r for k, r in per_stock.items() if r and not is_stale(r["as_of"], newest)}   # a suspended or delisted stock's last candle isn't the day's
    for sym in sorted(per_stock):
        r = per_stock[sym]
        found = {pid: m for pid, m in ((pid, lagged(m, r["as_of"], newest, pid)) for pid, m in r["matches"].items()) if m}
        for pid in found:
            counts[pid] += 1
        if found:
            rows.append({"s": sym, "p": round(r["price"], 4), "c": None if r["chg"] is None else round(r["chg"], 2), "d": r["as_of"],
                         "m": {pid: [m["days_ago"], m["day"], m["detail"]] + ([{k: m[k] for k in ("st_days", "stage_days", "stage_capped")}]
                                                                                 if "st_days" in m else []) for pid, m in found.items()}})
    checked = [r for r in per_stock.values() if r]
    # Release 249: every stock that was read, a match or not, with where its trend stands, so the page can show a whole group and a small group's
    # answer comes from this one read too
    return {"as_of": max((r["as_of"] for r in checked), default=None), "at": (now or datetime.now(ZoneInfo("UTC"))).isoformat(timespec="seconds"),
            "checked": len(checked), "counts": counts, "rows": rows,
            "all": {sym: [round(r["price"], 4), None if r["chg"] is None else round(r["chg"], 2), r["as_of"], *((r.get("state") or {}).get(k) for k in STATE)] for sym, r in per_stock.items()}}


def read_doc(doc: dict | None) -> dict[str, dict]:
    """The stored run as {symbol: {"price", "chg", "as_of", "matches", "state"}}: every stock it read, or its matches alone for one kept before Release 249."""
    out: dict[str, dict] = {}
    for sym, v in ((doc or {}).get("all") or {}).items():
        out[sym] = {"price": v[0], "chg": v[1], "as_of": v[2], "matches": {}, "state": dict(zip(STATE, v[3:]))}
    for r in (doc or {}).get("rows") or []:
        got = out.setdefault(r["s"], {"price": r.get("p"), "chg": r.get("c"), "as_of": r.get("d"), "matches": {}, "state": {}})
        for pid, m in (r.get("m") or {}).items():
            if pid not in BY_ID:
                continue
            got["matches"][pid] = {"days_ago": m[0], "day": m[1], "detail": m[2]}
            if len(m) > 3 and isinstance(m[3], dict) and got["state"].get("stage") is None:
                got["state"] = {"stage": 2, "stage_days": m[3].get("stage_days"), "stage_capped": bool(m[3].get("stage_capped")), "st_up": True, "st_days": m[3].get("st_days"), "signal": None}
    return out


def save(group: str, doc: dict):
    db.set_setting(KEY + group, json.dumps(doc, separators=(",", ":")))


def load(group: str) -> dict | None:
    try:
        raw = db.json_value(db.get_setting(KEY + group), {})
    except Exception:
        return None
    return raw if isinstance(raw, dict) and isinstance(raw.get("rows"), list) else None


def stored_view(group: str, preset: str) -> dict | None:
    """The stored matches of one preset in one group, most recent first: {"as_of", "at", "checked", "rows": [{symbol, price,
    chg, as_of, days_ago, day, detail}]}. None when the daily run hasn't stored this group yet."""
    doc = load(group)
    if doc is None or preset not in BY_ID:
        return None
    rows = []
    for r in doc["rows"]:
        m = (r.get("m") or {}).get(preset)
        if m:
            rows.append({"symbol": r["s"], "price": r.get("p"), "chg": r.get("c"), "as_of": r.get("d"),
                         "days_ago": m[0], "day": m[1], "detail": m[2], **(m[3] if len(m) > 3 and isinstance(m[3], dict) else {})})
    rows.sort(key=lambda x: (x["days_ago"], x["symbol"]))
    return {"as_of": doc.get("as_of"), "at": doc.get("at"), "checked": doc.get("checked", 0), "rows": rows,
            "counts": doc.get("counts") or {}}
