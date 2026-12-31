"""Stage 2 + Supertrend ("ST S2") scans over a group of stocks, the ready-made ST S2 strategy, and the daily
watchlist alert.

A scan reads each member's daily candles and reports facts: its Weinstein stage, whether the price is above its
Supertrend and since when, and whether both line up. It never says "buy": the user's own rules decide."""
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

from . import db, job_status, leader, run_marks, scan_presets, universes
from .engine.indicators import stage, supertrend
from .intel.net import TTLCache

DAYS = 420                 # enough daily candles for the 150-day average plus its 20-day slope
FRESH = 5                  # a Supertrend flip up within this many candles counts as a fresh signal
MAX = 100                  # a watchlist holds up to 100 stocks: all of them are scanned
_cache = TTLCache(max_items=4000)
# Eight at a time (RC2A-023: four left a cold 50-stock list waiting on one price source's answer after another). The sources
# pace themselves (the broker's request turns in kite_service._slot, the public history's bucket in intel/net.RateLimit), so
# more readers never mean more requests a second, only that a slow answer doesn't hold up the next stock's.
_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="scan")

ST_S2 = {
    "name": "ST S2: Stage 2 + Supertrend", "tf": "1d", "side": "long", "entryJoin": "all",
    "text": "Buy when the stock is in Stage 2 and the price is above the Supertrend; sell when it crosses back below.",
    # "is above", not "crosses above": the Supertrend often turns up before Stage 2 is confirmed, so entry comes on the
    # first day both are true, and again whenever the price climbs back over the Supertrend while still in Stage 2
    "entry": [{"l": {"t": "stage", "p": 150, "m": 20}, "op": "eq", "r": {"t": "num", "v": 2}},
              {"l": {"t": "price"}, "op": "gt", "r": {"t": "supertrend", "p": 10, "m": 3}}],
    "exit": [{"l": {"t": "price"}, "op": "xb", "r": {"t": "supertrend", "p": 10, "m": 3}}],
    # the Supertrend flip is the stop; a wide % stop only guards against a gap through it
    "risk": {"capital": 500000, "riskPct": 1, "maxAlloc": 20, "sl": 12, "tgt": 0, "brokerage": 20, "slippage": 0.05},
}


def _price(v) -> bool:
    try:
        return float(v) > 0
    except (TypeError, ValueError):
        return False


def analyse(bars: list[dict]) -> dict | None:
    """Stage, Supertrend state and the ST S2 signal on the latest candle."""
    # a candle with no price (a missing close) is left out: one in the last 150 would blank the average and with it the
    # Stage (DE-009: TCS and INFY were listed with none)
    bars = [b for b in bars if all(_price(b.get(k)) for k in "ohlc")]
    if len(bars) < 30:
        return None
    df = pd.DataFrame(bars)
    for col in "ohlc":
        df[col] = df[col].astype(float)
    c = df["c"]
    st = supertrend(df, 10, 3)
    stg = stage(c, 150, 20)
    up = (c > st).fillna(False).to_numpy()
    last = len(df) - 1
    flip = 0
    while flip < last and up[last - flip - 1] == up[last]:
        flip += 1
    s = stg.iloc[-1]
    stage_now = None if pd.isna(s) else int(s)
    since = 0
    while stage_now is not None and since < last and stg.iloc[last - since - 1] == s:
        since += 1
    prev = float(c.iloc[-2]) if len(c) > 1 else None
    st_up = bool(up[last])
    in_s2 = stage_now == 2 and st_up
    return {
        "price": float(c.iloc[-1]), "chg": (float(c.iloc[-1]) / prev - 1) * 100 if prev else None,
        "stage": stage_now, "stage_days": since + 1 if stage_now else None,
        "stage_capped": stage_now is not None and (since >= last or pd.isna(stg.iloc[last - since - 1])),      # began at or before the first candle read: the true length is longer
        "st_up": st_up, "st_days": flip + 1, "st_level": None if pd.isna(st.iloc[-1]) else float(st.iloc[-1]),
        "signal": "fresh" if in_s2 and flip + 1 <= FRESH else "st_s2" if in_s2 else "stage2" if stage_now == 2 else None,
        "st_since": str(bars[last - flip]["t"])[:10], "stage_since": str(bars[last - since]["t"])[:10] if stage_now else None, "t": bars[-1]["t"], "recent": [float(x) for x in c.iloc[-5:]],
        "day_low": float(df["l"].iloc[-1]), "day_high": float(df["h"].iloc[-1]),    # the last session's range
    }


RANK = {"fresh": 0, "st_s2": 1, "stage2": 2, None: 3}


SETTLED_MARKETS = ("US",)  # India's daily candles take the official close in the broker's own cache (kite_service, R8B-001)


def settled_at(market: str, now: datetime | None = None) -> float | None:
    """When the market's latest close settled (its close plus the public pages' settle step), as a timestamp; None for a
    market whose candles aren't held to it here. Candles read before it may carry closing prints still settling."""
    if market not in SETTLED_MARKETS:
        return None
    try:
        from .stock_pages import last_close, settle
        _, at = last_close(market, now)
        return at.timestamp() + settle(market)
    except Exception:                     # no calendar: the cache's own lifetime decides
        return None


def _bars(registry, iid: str) -> list[dict]:
    """A stock's daily candles, kept for 15 minutes; a copy read before its market's close settled is read again once it
    has (R13-005: the US large-cap scan kept NVDA at the provisional $229.48 for half an hour after the 16:00 close, against
    the final $229.28), so the scans, the brief built from them and the company pages say the same close."""
    market = iid.split(":", 1)[0] if ":" in iid else "IN"
    settled = settled_at(market)
    hit = _cache.get(iid)
    if hit is not None:
        at, bars = hit if isinstance(hit, tuple) else (time.time(), hit)
        if settled is None or at >= settled or time.time() < settled:
            return bars
    prov, inst = registry.resolve(iid)
    if not prov or not inst:
        raise LookupError("not found")
    if settled is not None and time.time() >= settled:
        try:                              # the source's own copy too must be from after the settle point
            bars = prov.history(inst, "1d", DAYS, ttl=max(60.0, time.time() - settled))
        except TypeError:                 # a source without its own cache control
            bars = prov.history(inst, "1d", DAYS)
    else:
        bars = prov.history(inst, "1d", DAYS)
    if market == "IN" and getattr(prov, "kite", None) is not None and inst.get("symbol") and inst.get("type", "EQ") == "EQ":
        # LIVE21B-013: the broker's candles as the exchange printed them, its scaling for an extraordinary dividend undone, so a 52-week
        # rule reads the year's real low and high (the company page's), not a scaled one no session traded at
        from .stock_pages import broker_as_traded
        bars = broker_as_traded(bars, inst["symbol"])
    # candles that end before the market's latest completed session are a stale copy: kept a minute, not a quarter of an hour
    # (R41A: a restart's first scan kept Thursday's last candle as Friday's close for the whole 15 minutes)
    from . import last_session
    _cache.set(iid, (time.time(), bars), 60 if market in ("IN", "US") and last_session.behind(bars, market) else 900)
    return bars


class LastCloseIndia:
    """India's daily candles up to the last close from the public price history, for the hours the broker's data is
    offline (nights, weekends): a registry with one market, so scan.run and run_preset read it like the broker's
    (DE-001: on Saturday every Indian scan said "The scan didn't run" while the screener, breadth and rotation showed
    Friday's close). Instrument ids are "IN:close:<symbol>", apart from the broker's "IN:<token>"."""
    market = "IN"

    def __init__(self, yahoo):
        self.yahoo = yahoo

    def provider(self, market: str):
        return self if market == "IN" else None

    def ready(self) -> bool:
        return True

    def equity(self, symbol: str) -> dict:
        sym = str(symbol or "").upper()
        return {"id": f"IN:close:{sym}", "symbol": sym, "type": "EQ", "exchange": "BSE" if sym.isdigit() else "NSE", "currency": "INR"}

    def search(self, q: str, allow_fno: bool = False, limit: int = 8) -> list[dict]:
        return []

    def instrument(self, key: str) -> dict | None:
        sym = str(key or "").split(":", 1)[-1].upper()
        return {"symbol": sym, "currency": "INR", "exchange": "BSE" if sym.isdigit() else "NSE"} if sym else None

    def resolve(self, iid: str):
        return self, self.instrument(iid.split(":", 1)[-1])

    def history(self, inst: dict, tf: str, days: int, ttl: float | None = None) -> list[dict]:
        sym = inst["symbol"]
        return self.yahoo.chart(f"{sym}.BO" if sym.isdigit() else f"{sym}.NS", tf, days)["candles"]


def company_name(market: str, inst: dict | None, iid: str) -> str | None:
    """A stock's name as its company page shows it: the stored company lists' and the stored page facts' name first, then
    the instrument master's short exchange name ("ADANI PORT & SEZ") only as the fallback (R29D-001, R31-020)."""
    master = (inst or {}).get("name")
    master = master if master and str(master).strip() else None
    sym = str((inst or {}).get("symbol") or iid.split(":", 1)[-1]).upper()
    try:
        from . import stock_pages
        region = "US" if market == "US" else "IN"
        got = (stock_pages.companies(region).get(sym) or {}).get("name")
        if not got:
            got = ((stock_pages._setting(f"stocks:page:{region}:{sym}") or {}).get("facts") or {}).get("name")
        if got and str(got).strip():
            # a US company's name as its SEC filing writes it ("MICROSOFT CORP", "COSTCO WHOLESALE CORP /NEW"): the clean
            # name the company pages show (DE-005)
            return stock_pages.proper_name(got) if region == "US" else got
    except Exception:
        pass
    return master


def _label(prov, iid: str) -> str:
    """How a skipped stock is named: its symbol, never the broker's numeric instrument id ("195818241") (R5O-023)."""
    try:
        inst = prov.instrument(iid.split(":", 1)[1]) if prov else None
    except Exception:
        inst = None
    sym = (inst or {}).get("symbol")
    return str(sym) if sym else iid.split(":", 1)[-1]


def _why(e: Exception) -> str:
    text = str(e)[:80]
    return "not enough daily prices yet" if not text or "history" in text.lower() or isinstance(e, (IndexError, TypeError)) else text


BUSY_RETRIES, BUSY_PAUSE = 2, 3.0   # rounds of asking again for the stocks a busy price source turned away, and the pause before each


def _busy(e: Exception) -> bool:
    """The price source turned the read away for now (our own rate limit, a busy or unreachable source), not a real answer."""
    return bool(getattr(e, "busy", False))


def _again(done: list, one, busy: set, sleep=time.sleep) -> list:
    """The stocks the price source turned away as busy, asked for again after a pause (twice at most), each answer put in its place
    (LIVE11B-011: "7 skipped: the market data source is busy (our rate limit). Try again in a minute." on a first NIFTY 50 scan with the
    market shut, the headline counted over the 43 read). Only the busy ones are asked again; a stock with too few prices is not."""
    for _ in range(BUSY_RETRIES):
        if not busy:
            break
        ids = list(busy)
        busy.clear()
        sleep(BUSY_PAUSE)
        redo = {r[0]: r for r in _pool.map(one, ids)}
        done = [redo.get(r[0], r) for r in done]
    return done


def session_day(market: str, now: datetime | None = None) -> str | None:
    """The market's latest settled trading day (ISO), what a stock's last candle is measured against; None without a calendar."""
    try:
        from .stock_pages import last_close
        return last_close(market, now)[0].isoformat()
    except Exception:
        return None


def run(registry, market: str, members: list[dict], budget: float | None = None, session: str | None = None) -> dict:
    """Scan a group: members are {"symbol"} or {"id"}. Rows sorted with fresh ST S2 signals first. With `budget`
    (seconds), the stocks not read by then are left out and listed in "late" rather than waited for. `session`: the market's
    latest trading day, so a group's newest candle isn't the only yardstick (a one-stock group holding a suspended stock)."""
    t0 = time.monotonic()
    ids, missing = universes.resolve(registry, market, members[:MAX])
    over = [str(m.get("symbol") or m.get("id") or "") for m in members[MAX:]]
    prov = registry.provider(market)
    names = {}
    busy: set = set()

    def one(iid):
        try:
            res = analyse(_bars(registry, iid))
            inst = prov.instrument(iid.split(":", 1)[1]) if prov else None
            names[iid] = inst or {}
            if res is not None and budget is None:
                # the stored company name is a database read: here, in the stock's own turn, it waits behind the price source's
                # pacing instead of one read after another once all the prices are in (RC2A-023: 50 reads in a row was the
                # 4 s every scan took even with every price kept). With a budget the wait must end at it: the names are then
                # read together after it, below
                res["_name"] = company_name(market, inst, iid)
            return iid, res, None
        except Exception as e:     # one member's data problem mustn't sink the rest
            if _busy(e):
                busy.add(iid)
            return iid, None, f"{_label(prov, iid)}: {_why(e)}"

    rows, problems, late = [], [], []
    if budget is None:
        done = _again(list(_pool.map(one, ids)), one, busy)
    else:
        jobs = {iid: _pool.submit(one, iid) for iid in ids}
        wait(jobs.values(), timeout=max(0.0, budget - (time.monotonic() - t0)))
        done = [f.result() for f in jobs.values() if f.done()]
        late = [_label(prov, iid) for iid, f in jobs.items() if not f.done()]
        for f in jobs.values():
            f.cancel()                # not started yet: leave the pool to others
    newest = max([str(res["t"])[:10] for _, res, _ in done if res and res.get("t")] + [session or ""], default=None) or None
    pending = []
    for iid, res, problem in done:
        if res is None:
            problems.append(problem or f"{_label(prov, iid)}: not enough daily prices yet")
            continue
        if res.get("t") and scan_presets.is_stale(res["t"], newest):       # no candle for weeks: its "latest" stage and signal are old
            problems.append(f"{_label(prov, iid)}: no recent daily prices")
            continue
        inst = names.get(iid) or {}
        name = res.pop("_name", None)
        rows.append({"id": iid, "symbol": inst.get("symbol") or iid.split(":", 1)[-1], "name": name,
                     "currency": inst.get("currency"), **res})
        pending.append((len(rows) - 1, iid, inst))
    if budget is not None:            # read together, not one database round trip after another (RC2A-023)
        for (i, iid, inst), name in zip(pending, _pool.map(lambda p: company_name(market, p[2], p[1]), pending)):
            rows[i]["name"] = name
    problems += [f"{x}: past the {MAX} stocks a scan reads" for x in over if x]
    rows.sort(key=lambda r: (RANK.get(r["signal"], 3), -(r["chg"] or 0)))
    return {"rows": rows, "missing": missing, "problems": problems, "asked": len(ids) + len(missing) + len(over), **({"late": late} if budget is not None else {}),
            "counts": {k: sum(1 for r in rows if r["signal"] == k) for k in ("fresh", "st_s2", "stage2")}}


def run_preset(registry, market: str, members: list[dict], preset: str, session: str | None = None, live: bool = False,
               custom: tuple[list, int] | None = None) -> dict:
    """One scan preset (scan_presets) over a small group, read live from the daily candles: {"rows" (the stocks that
    match, most recent match first), "checked", "as_of", "missing", "problems"}. Facts only. `live`: the market is trading now, so the
    newest candle is today's, still forming. A volume rule compares a whole day's volume with an average, so it is judged on the last
    whole session then, and says so ("basis"); the others read the forming candle's last price (RC2A-022: "Volume surge" showed 0 matches
    at 09:43 because 20 minutes of volume was held to twice a whole day's average)."""
    # `custom`: a person's own rules (scan_presets.custom_conds) and the candles a match may be back; the group, the limits and the pacing are the presets'
    if preset not in scan_presets.BY_ID and not (custom and preset == scan_presets.CUSTOM):
        raise KeyError(preset)
    whole_day = live and preset in scan_presets.WHOLE_DAY
    through = None
    if whole_day:
        from .intel.company import market_today
        through = (date.fromisoformat(market_today(market)) - timedelta(days=1)).isoformat()
    ids, missing = universes.resolve(registry, market, members[:MAX])
    over = [str(m.get("symbol") or m.get("id") or "") for m in members[MAX:]]
    prov = registry.provider(market)
    busy: set = set()

    def one(iid):
        try:
            res = scan_presets.evaluate(_bars(registry, iid), through=through, only=[preset], live=not whole_day, custom=custom, market=market)
            inst = (prov.instrument(iid.split(":", 1)[1]) if prov else None) or {}
            return iid, res, inst, None
        except Exception as e:     # one member's data problem mustn't sink the rest
            if _busy(e):
                busy.add(iid)
            return iid, None, {}, f"{_label(prov, iid)}: {_why(e)}"

    rows, problems, checked, days, hits = [], [], 0, [], []
    done = _again(list(_pool.map(one, ids)), one, busy)
    newest = max([res["as_of"] for _, res, _, _ in done if res] + [session or ""], default=None) or None
    for iid, res, inst, problem in done:
        if res is None:
            problems.append(problem or f"{_label(prov, iid)}: not enough daily prices yet")
            continue
        if scan_presets.is_stale(res["as_of"], newest):   # no candle for weeks: its match would read as today's
            problems.append(f"{_label(prov, iid)}: no recent daily prices")
            continue
        checked += 1
        days.append(res["as_of"])
        m = scan_presets.lagged(res["matches"].get(preset), res["as_of"], newest, preset, custom[1] if custom else None)
        if m:
            hits.append((iid, inst))
            rows.append({"symbol": inst.get("symbol") or iid.split(":", 1)[-1], "name": None, "currency": inst.get("currency"),
                         "price": res["price"], "chg": res["chg"], "as_of": res["as_of"], "days_ago": m["days_ago"], "day": m["day"],
                         "detail": m["detail"]})
    # the matches' names, read together rather than one database round trip after another (RC2A-023)
    for row, name in zip(rows, _pool.map(lambda h: company_name(market, h[1], h[0]), hits)):
        row["name"] = name
    problems += [f"{x}: past the {MAX} stocks a scan reads" for x in over if x]
    rows.sort(key=lambda r: (r["days_ago"], r["symbol"]))
    return {"rows": rows, "checked": checked, "asked": len(ids) + len(missing) + len(over), "as_of": max(days, default=None), "missing": missing,
            "problems": problems, **({"basis": "whole_session"} if whole_day else {})}


def read_all(registry, market: str, members: list[dict], session: str | None = None, live: bool = False, through: str | None = None) -> dict:
    """Every rule's answer for each stock of a small group, from its daily candles: {"per": {symbol: scan_presets.whole's answer}, "names", "missing", "problems",
    "asked"}. `through`: up to that day only, so the answer stands beside the stored run's. While the market trades (`live`) the newest candle is still
    forming, and a rule on a whole day's volume is judged on the last whole session, as run_preset does."""
    ids, missing = universes.resolve(registry, market, members[:MAX])
    over = [str(m.get("symbol") or m.get("id") or "") for m in members[MAX:]]
    prov = registry.provider(market)
    busy: set = set()
    before = None
    if live:
        from .intel.company import market_today
        before = (date.fromisoformat(market_today(market)) - timedelta(days=1)).isoformat()

    def one(iid):
        try:
            bars = _bars(registry, iid)
            if live:
                res = scan_presets.whole(bars, live=True, only=[p["id"] for p in scan_presets.PRESETS if p["id"] not in scan_presets.WHOLE_DAY], market=market)
                day = scan_presets.evaluate(bars, through=before, only=list(scan_presets.WHOLE_DAY), market=market)
                if res and day:
                    res["matches"].update(day["matches"])
            else:
                res = scan_presets.whole(bars, through=through, market=market)
            return iid, res, (prov.instrument(iid.split(":", 1)[1]) if prov else None) or {}, None
        except Exception as e:             # one member's data problem mustn't sink the rest
            if _busy(e):
                busy.add(iid)
            return iid, None, {}, f"{_label(prov, iid)}: {_why(e)}"

    done = _again(list(_pool.map(one, ids)), one, busy)
    newest = max([res["as_of"] for _, res, _, _ in done if res] + [through or session or ""], default=None) or None
    per, problems, insts = {}, [], []
    for iid, res, inst, problem in done:
        if res is None:
            problems.append(problem or f"{_label(prov, iid)}: not enough daily prices yet")
            continue
        if scan_presets.is_stale(res["as_of"], newest):
            problems.append(f"{_label(prov, iid)}: no recent daily prices")
            continue
        sym = inst.get("symbol") or iid.split(":", 1)[-1]
        found = {pid: scan_presets.lagged(m, res["as_of"], newest, pid) for pid, m in res["matches"].items()}
        per[sym] = {**res, "matches": {pid: m for pid, m in found.items() if m}}
        insts.append((sym, iid, inst))
    names = dict(zip([s for s, _, _ in insts], _pool.map(lambda x: company_name(market, x[2], x[1]), insts)))
    problems += [f"{x}: past the {MAX} stocks a scan reads" for x in over if x]
    return {"per": per, "names": names, "missing": missing, "problems": problems, "asked": len(ids) + len(missing) + len(over)}


# ---------- the daily watchlist alert ----------
TOLD_KEY = "scantold:"            # app_settings: scantold:<uid>:<market> = {symbol: the Supertrend flip day already alerted}
ALERT_KEY = "scanalert:"          # app_settings: scanalert:<uid> = {"uid", "on", "rules"}: preset ids and the ids of scans the person kept (18 at the most: 8 and CUSTOM_SAVED)
SEND_AT = {"IN": ("Asia/Kolkata", "16:05"), "US": ("America/New_York", "16:50")}


def alert_rules(uid: str) -> list[str]:
    """The rules a person is told about, in the page's order (Release 249: any of the eight; an alert kept before that is the Stage 2 + Supertrend one),
    then the scans of their own they keep and asked about."""
    try:
        return rules_of({"uid": uid, **json.loads(db.get_setting(ALERT_KEY + uid) or "{}")})
    except (ValueError, TypeError):
        return []


def rules_of(sub: dict) -> list[str]:
    if not isinstance(sub, dict) or not sub.get("on"):
        return []
    want = sub.get("rules")
    want = want if isinstance(want, list) else ["st_s2"]
    # a scan of one's own counts only while it is kept: deleting it ends its alert, and nothing else is ever stored here
    own = [x["id"] for x in scan_presets.saved(sub["uid"])] if sub.get("uid") and any(r not in scan_presets.BY_ID for r in want) else []
    return [r for r in [*scan_presets.BY_ID, *(x for x in own if x not in scan_presets.BY_ID)] if r in want]


def alert_names(uid: str) -> list[dict]:
    """The scan alerts a person has on, by name: [{id, name}], for the page that lists alerts."""
    names = {**{x["id"]: x.get("name") or "Your own scan" for x in scan_presets.saved(uid)}, **{k: p["name"] for k, p in scan_presets.BY_ID.items()}}
    return [{"id": r, "name": names[r]} for r in alert_rules(uid) if r in names]


def alert_on(uid: str) -> bool:
    return "st_s2" in alert_rules(uid)


def set_alert(uid: str, on: bool, rule: str = "st_s2"):
    rules = [r for r in alert_rules(uid) if r != rule] + ([rule] if on else [])
    db.set_setting(ALERT_KEY + uid, json.dumps({"uid": uid, "on": bool(rules), "rules": rules}))


def watchlist_members(uid: str, region: str) -> list[dict]:
    try:
        items = json.loads(db.get_setting(f"watchlist:{uid}") or "{}").get("items") or []
    except (ValueError, TypeError):
        items = []
    from .intel.routes import current_items          # data100: a renamed US ticker as its page has it now
    return [{"symbol": i["symbol"]} for i in current_items(items) if isinstance(i, dict) and i.get("region") == region and i.get("symbol")]


def _told(uid: str, market: str) -> dict:
    try:
        got = json.loads(db.get_setting(f"{TOLD_KEY}{uid}:{market}") or "{}")
    except (ValueError, TypeError):
        return {}
    return got if isinstance(got, dict) else {}


def _remember(uid: str, market: str, told: dict):
    db.set_setting(f"{TOLD_KEY}{uid}:{market}", json.dumps(told))


def alert_text(market: str, fresh: list[dict]) -> str:
    names = ", ".join(r["symbol"] for r in fresh[:8]) + (f" and {len(fresh) - 8} more" if len(fresh) > 8 else "")
    return (f"Stage 2 + Supertrend on your {'India' if market == 'IN' else 'US'} watchlist: {names} "
            f"{'is' if len(fresh) == 1 else 'are'} in Stage 2 with the Supertrend turning up. Your rules, not advice.")


def newly(registry, market: str, members: list[dict], rules: list[str], session: str | None, own: list[dict] | None = None) -> dict[str, list[str]]:
    """`own`: the person's kept scans among the rules (scan_presets.own_rules). {rule: the watchlist stocks that match it on the latest close and didn't on the one before}: each is told about once, the day it starts to match."""
    ids, _ = universes.resolve(registry, market, members[:MAX])
    prov = registry.provider(market)

    def one(iid):
        try:
            bars = _bars(registry, iid)
            now, was = (scan_presets.evaluate(b, only=rules, market=market, own=own) for b in (bars, bars[:-1]))
            if not now or (session and now["as_of"] < session):
                return None
            held = {r for r, m in now["matches"].items() if m["days_ago"] == 0} - {r for r, m in ((was or {}).get("matches") or {}).items() if m["days_ago"] == 0}
            return ((prov.instrument(iid.split(":", 1)[1]) if prov else None) or {}).get("symbol") or iid.split(":", 1)[-1], held
        except Exception as e:             # one stock that can't be read is left out of today's message
            print("scan alert:", iid, str(e)[:100])
            return None
    out: dict[str, list[str]] = {}
    for got in _pool.map(one, ids):
        for r in rules if got else ():
            if r in got[1]:
                out.setdefault(r, []).append(got[0])
    return out


def rule_text(market: str, rule: str, symbols: list[str], own: list[dict] | None = None) -> str:
    names = ", ".join(symbols[:8]) + (f" and {len(symbols) - 8} more" if len(symbols) > 8 else "")
    p = scan_presets.BY_ID.get(rule) or next(x for x in own or [] if x["id"] == rule)
    return f"{p['name']} on your {'India' if market == 'IN' else 'US'} watchlist: {names}. {p['text']} A fact about the chart at the close, not advice."


def check_key(check) -> str:
    """The name a check run inside this loop is known by in Admin: the object whose tick it calls (`lambda now: stock_checker.tick(now)`
    is "tick:stock_checker"), as job_watch lists it."""
    names = getattr(getattr(check, "__code__", None), "co_names", ()) or ()
    return "tick:" + (names[0] if names else getattr(check, "__name__", "check"))


class Alerts:
    """Once a day after the close, tell each subscriber which watchlist stocks just gave an ST S2 signal. Each minute
    it also runs `checks` (each fn(now)): the stock alerts people set, checked while their market is open."""

    def __init__(self, registry, notify, can_alert, checks=()):
        self.registry, self.notify, self.can_alert, self.checks = registry, notify, can_alert, list(checks)
        self.last: dict[str, str] = {}
        self.status = {"last_run": None, "sent": 0, "last_error": None}

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="scan-alerts").start()

    def _loop(self):
        while True:
            if not leader.leading():      # another container leads: it runs this pass
                time.sleep(60)
                continue
            now = datetime.now(ZoneInfo("UTC"))
            for check in self.checks:       # each on its own: one failing never stops the others or the daily one, and Admin's row says it
                job_status.one_pass(check_key(check), lambda: check(now))
            job_status.one_pass("scan-alerts", lambda: self.tick(now), self.status, "scan alerts")
            time.sleep(60)

    def due(self, market: str, now: datetime) -> str | None:
        from .data.calendar import is_trading_day, shifted
        tz, at = SEND_AT[market]
        local = now.astimezone(ZoneInfo(tz))
        at = shifted(market, local.date(), at)
        day = local.date().isoformat()
        if local.strftime("%H:%M") < at or self.last.get(market) == day or not is_trading_day(market, local.date()):
            return None
        st = run_marks.status(f"scanalert-day:{market}", day)
        if st == "done":                   # another run already sent today's (after a restart)
            self.last[market] = day
        return None if st else day         # "running": another container is on it; a quiet one is resumed

    def tick(self, now: datetime):
        for market in SEND_AT:
            day = self.due(market, now)
            if not day:
                continue
            marks = run_marks.claim(f"scanalert-day:{market}", day)      # or the run a restart cut short
            if not marks:
                continue
            sent = 0
            for _, raw in db.all_settings_with_prefix(ALERT_KEY):
                try:
                    sub = json.loads(raw)
                except (ValueError, TypeError):
                    continue
                rules = rules_of(sub)
                if not rules or marks.seen(sub["uid"]):
                    continue
                marks.beat()
                try:
                    profile = db.get_profile(sub["uid"])
                    members = watchlist_members(sub["uid"], market)
                    if not members or not self.can_alert(profile):
                        continue
                    # the page's "fresh": the first day a stock is in Stage 2 with the Supertrend up within FRESH candles of its
                    # flip; one alert per flip, so the stocks told about already (same flip date) aren't told again
                    told, session = _told(sub["uid"], market), session_day(market, now)
                    fresh = [r for r in run(self.registry, market, members, session=session)["rows"]
                             if r["signal"] == "fresh" and told.get(r["symbol"]) != r["st_since"]] if "st_s2" in rules else []
                    own = scan_presets.own_rules(sub["uid"], market, rules)          # their kept scans of this market
                    others = [r for r in rules if r != "st_s2" and (r in scan_presets.BY_ID or any(x["id"] == r for x in own))]
                    more = newly(self.registry, market, members, others, session, own) if others else {}
                    if fresh or more:
                        marks.record(sub["uid"])         # before the send: a kill in between drops one, never doubles
                        if fresh:
                            _remember(sub["uid"], market, {**told, **{r["symbol"]: r["st_since"] for r in fresh}})
                        text = " ".join(([alert_text(market, fresh)] if fresh else []) + [rule_text(market, r, more[r], own) for r in others if more.get(r)])
                        self.notify(profile, "StratLab: Stage 2 + Supertrend signals" if fresh and not more else "StratLab: trend scan matches", text, url="/research/scan")
                        sent += 1
                except Exception as e:             # one user's trouble must not stop the others' alerts
                    print("scan alert failed:", sub.get("uid"), str(e)[:120])
            marks.done()
            self.last[market] = day
            self.status.update(last_run=now.isoformat(), sent=sent, last_error=None)
