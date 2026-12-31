"""Load candles for a test, run the backtest and the verdict, and pack the result
into an experiment record small enough to keep in a notebook."""
import json
import re
from datetime import date, datetime, timedelta, timezone

from . import demergers
from .data.calendar import trading_bars
from .engine import costs as C
from .engine.core import backtest
from .engine.verdict import evaluate, with_notes

MAX_POINTS = 240       # chart points kept per experiment
MAX_TRADES = 200
KEEP_FULL = 10         # the newest experiments in a notebook keep every trade; older ones keep their last few
OLD_TRADES = 30
MIN_BARS = 30
WARMUP_MIN = 200       # candles of history before the test's first candle, at the least
WARMUP_CAP = 2000      # ...and at the most (a 500-candle rule on hour candles over 5-minute ones would ask 6,000)
WARMUP_DAYS_CAP = 520  # days of history for a rule on daily candles over intraday ones, at the most


class ResearchError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message

    def __reduce__(self):                  # sent back from a backtest worker process intact
        return (ResearchError, (self.status, self.code, self.message))


def parse_t(t: str) -> datetime:
    d = datetime.fromisoformat(str(t).strip().replace("Z", "+00:00").replace(" ", "T", 1))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def upload_instrument(meta) -> dict:
    return {"id": "CSV:upload", "token": None, "symbol": meta.name, "name": meta.name, "exchange": "Your data",
            "type": "CSV", "market": "CSV", "currency": meta.currency or "", "step": meta.step, "lot": 1,
            "fno": False, "expiry": None, "strike": None, "tz": "UTC"}


def clean_upload(raw) -> list[dict]:
    rows = {}
    for b in raw:
        try:
            t = parse_t(b.t)
        except ValueError:
            raise ResearchError(400, "bad_upload", f"Couldn't read the date '{b.t[:25]}'. Use a format like 2024-03-15 or 2024-03-15T09:15:00.")
        if min(b.o, b.h, b.l, b.c) <= 0 or b.h < b.l:
            continue
        rows[t] = {"t": t.isoformat(), "o": b.o, "h": b.h, "l": b.l, "c": b.c, "v": b.v}
    bars = [rows[k] for k in sorted(rows)]
    if len(bars) < MIN_BARS:
        raise ResearchError(400, "bad_upload", f"The file needs at least {MIN_BARS} valid candles; it had {len(bars)}.")
    return bars


def stored_offline(prov, inst_id: str, tf: str, hint: dict | None = None):
    """(the stored provider, the instrument) for a daily test while the market's live data is offline and it keeps stored daily
    closes (India's: data/stored_india.py, LIVE11B-013); None when it has none for this instrument. An intraday timeframe still
    needs the live data, said in words."""
    alt = getattr(prov, "stored", None)
    if alt is None:
        return None
    from .data import split_id
    inst = alt.resolve(split_id(inst_id)[1], hint)
    if inst is None:
        return None
    if tf != "1d":
        raise ResearchError(503, "data_offline", "Indian live data is offline right now, and intraday candles need it. A daily test runs now "
                            "on the stored daily closes: set the timeframe to Daily, or run this one once the data is back.")
    return alt, inst


def day_words(d) -> str:
    return f"{d.day} {d:%b %Y}"


def between(req, max_days: int, today: date | None = None) -> tuple[date, date | None, int] | None:
    """The two dates a test runs between, when it was asked for by date (Release 226: "I can't test only the 2020 fall"): (its first day, its
    last day or None for up to now, how many days back from today the first day is). None for a test of the last so many days."""
    first, last = getattr(req, "start", None), getattr(req, "end", None)
    if not first and not last:
        return None
    today = today or datetime.now(timezone.utc).date()
    if last and last >= today:
        last = None
    first = first or (last or today) - timedelta(days=req.days)
    if first > (last or today):
        raise ResearchError(400, "dates_order", "The end date is before the start date." if last else "The start date is in the future.")
    back = (today - first).days + 1
    if back > max_days:
        raise ResearchError(400, "dates_early", f"Prices for these candles go back to {day_words(today - timedelta(days=max_days - 1))}. Pick a start date from then on.")
    return first, last, back


def load(registry, strategy, req, hint: dict | None = None) -> dict:
    """Candles and settings for one test. Raises ResearchError for anything the user can fix. `hint`: the notebook's own record of
    its instrument, which names a broker's id while the broker's list can't be read (a stored daily test, LIVE11B-013)."""
    tf = strategy.tf
    need, need_days = warmup_need(strategy)
    if req.bars:
        bars = clean_upload(req.bars)
        inst = upload_instrument(req.upload or _default_meta())
        start = min(need, len(bars) // 5)
        days = max(1, (parse_t(bars[-1]["t"]) - parse_t(bars[start]["t"])).days)
        return {"inst": inst, "bars": bars, "start": start, "days": days, "max_days": days,
                "lot": inst["step"], "kind": "flat", "warmup": need, "warmup_days": need_days}
    if not req.instrument:
        raise ResearchError(400, "no_instrument", "Pick an instrument or upload candles first.")
    from .data import split_id
    prov = registry.provider(split_id(req.instrument)[0]) if hasattr(registry, "provider") else None
    stored = None
    if prov is not None and not prov.ready():
        # LIVE11B-013: offline, a daily test of an Indian stock, ETF or index runs on the stored daily closes
        stored = stored_offline(prov, req.instrument, tf, hint)
        if stored is None:
            raise ResearchError(503, "data_offline", "Market data for this market is offline right now. Try again soon.")
        prov, inst = stored
    else:
        prov, inst = registry.resolve(req.instrument)
    if prov is None:
        raise ResearchError(400, "market_unavailable", "That market isn't connected yet.")
    if not prov.ready():
        raise ResearchError(503, "data_offline", "Market data for this market is offline right now. Try again soon.")
    if inst is None:
        raise ResearchError(404, "instrument_not_found", "That instrument was not found. Search again.")
    max_days = prov.max_days[tf]
    dates = between(req, max_days)
    days = dates[2] if dates else min(req.days, max_days)      # how far back to read: to the test's first day
    # a weekday market is only ever tested on the days it trades, whatever the feed sent
    # history before the test for the longest rule: candles of the test's own timeframe, or days for a daily rule on
    # intraday candles (10 candles' margin, as the providers' default 210 for 200)
    extra = prov.warmup_days(tf, need + 10)
    if need_days:
        extra = max(extra, prov.warmup_days("1d", need_days + 10))
    bars = trading_bars(inst.get("market"), demergers.traded(prov.history, inst, tf, days + extra), tf)
    bars = closed_only(bars, tf, inst.get("market"))
    if dates:
        # between two dates: nothing after the last day is read at all, so no rule and no check sees it
        first, last, _ = dates
        bars = [b for b in bars if last is None or str(b["t"])[:10] <= last.isoformat()]
        start = next((i for i, b in enumerate(bars) if str(b["t"])[:10] >= first.isoformat()), len(bars))
        days = max(1, ((last or datetime.now(timezone.utc).date()) - first).days + 1)
    else:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        start = next((i for i, b in enumerate(bars) if parse_t(b["t"]) >= cutoff), len(bars))
    if len(bars) - start < 10:
        raise ResearchError(400, "not_enough_data", "Not enough price history for this period. Pick a longer period or another instrument.")
    lot = inst.get("step") or (inst["lot"] if inst.get("fno") else 1)
    # an Indian F&O stock's stored F&O facts, when a rule reads one: every run loads its candles here (one stock, each
    # member of a group, the walk-forward and the similar-instruments check)
    bars = _with_fo(strategy, inst, bars)
    # a demerger inside the candles: the one rule (demergers.py) for every test, whatever asked for it and wherever its prices came from.
    # An intraday test takes the daily candles' factor, so both timeframes agree
    span = (datetime.now(timezone.utc) - parse_t(bars[0]["t"])).days + 10
    bars, parted = demergers.apply(inst, bars, daily=(lambda: demergers.traded(prov.history, inst, "1d", span)) if tf != "1d" else None)
    return {"inst": inst, "bars": bars, "start": start, "demergers": parted, "days": days, "max_days": max_days,
            "lot": lot, "kind": C.kind_of(inst), "warmup": need, "warmup_days": need_days,
            # a test on stored daily closes says the last one it read (LIVE11B-013)
            **({"stored_through": str(bars[-1]["t"])[:10]} if stored and bars else {})}


def _ref_len(ref) -> int:
    """How many of its own candles a rule value needs before it has a value: its longest length (MACD's slow one and
    its 9-candle signal, Stage's average and slope, ADX's two averages), plus its "candles ago"."""
    from .engine.indicators import DEFAULTS, params
    t = ref.t
    p, m = params(ref)
    if t.startswith("macd"):
        n = max(p, int(m or 26)) + 9
    elif t == "stage":
        n = p + int(m or 20)
    elif t == "stoch_k":
        n = p + int(m or 3)
    elif t == "adx":
        n = 2 * p
    elif DEFAULTS.get(t, (None,))[0]:
        n = p
    else:
        n = 1
    return n + int(ref.ago or 0)


def warmup_need(strategy) -> tuple[int, int]:
    """Candles of history the rules need before the test's first candle, from the longest length in them (a rule on a
    higher timeframe counts that timeframe's candles: an hour is four 15-minute candles), at least that plus 20 and
    never under WARMUP_MIN; and, on intraday candles, the days a rule on daily candles needs (0 when none does)."""
    from .engine.core import TF_MIN
    base = TF_MIN[strategy.tf]
    own = days = 0
    for c in strategy.all_conds():
        for ref in (c.l, c.r):
            if ref.t == "num":
                continue
            n = _ref_len(ref)
            if ref.tf == "1d" and strategy.tf != "1d":
                days = max(days, n)
            else:
                own = max(own, n * max(1, TF_MIN.get(ref.tf or strategy.tf, base) // base))
    return min(max(WARMUP_MIN, own + 20), WARMUP_CAP), (min(days + 20, WARMUP_DAYS_CAP) if days else 0)


def run_notes(strategy, data: dict) -> list[str]:
    """Facts about how the test was run that bear on its result, each one line for the verdict."""
    notes = []
    bars, start, need_days = data["bars"], data["start"], data.get("warmup_days") or 0
    if need_days and strategy.tf != "1d":
        got = len({str(b["t"])[:10] for b in bars[:start + 1]}) - 1        # whole days before the test's first candle
        if got < need_days:
            notes.append(f"A rule on daily candles needs {need_days} days of history before the test starts; the "
                         f"{TF_MINUTES_NAME.get(strategy.tf, strategy.tf)} candles available reached back {max(got, 0)} days, so that rule "
                         f"had no value on the test's first {need_days - max(got, 0)} trading days.")
    if data.get("kind") in ("in_eq", "in_etf") and strategy.tf == "1d" and strategy.side in ("short", "both"):
        notes.append("Indian shares can be sold short only within the day (intraday); this test held its shorts on daily "
                     "candles, overnight, which the cash market does not allow.")
    return notes


TF_MINUTES_NAME = {"1h": "1-hour", "15m": "15-minute", "5m": "5-minute"}


TF_MINUTES = {"1h": 60, "15m": 15, "5m": 5}


def closed_only(bars: list[dict], tf: str, market: str | None = None, now: datetime | None = None) -> list[dict]:
    """Intraday candles without the one still forming: a backtest never decides on a candle that hasn't closed (R11C-011:
    a run at 13:37 opened a trade on the 13:37 candle, which the next run then saw differently). A candle has closed once
    its length has passed, or the market's close has, whichever comes first (an hour candle from 15:15 in India closes at
    15:30)."""
    if tf == "1d":
        return _closed_days(bars, market, now)
    mins = TF_MINUTES.get(tf)
    if not mins or not bars:
        return bars
    now = now or datetime.now(timezone.utc)
    try:
        start = parse_t(bars[-1]["t"])
    except (ValueError, KeyError):
        return bars
    end = start + timedelta(minutes=mins)
    try:
        from zoneinfo import ZoneInfo
        from .data.markets import BY_ID
        m = BY_ID.get(market or "") or {}
        close = (m.get("hours") or {}).get("close")
        if close:
            local = start.astimezone(ZoneInfo(m["tz"]))
            h, mi = (int(x) for x in close.split(":"))
            at_close = local.replace(hour=h, minute=mi, second=0, microsecond=0)
            if local < at_close < end:
                end = at_close
    except (KeyError, ValueError, TypeError):
        pass
    return bars[:-1] if end > now else bars


def _closed_days(bars: list[dict], market: str | None, now: datetime | None = None) -> list[dict]:
    """Daily candles without today's while its market is open (crypto: the current UTC day): the same bar reads
    differently on the next run. Live paper trading reads its own candles and is not cut here."""
    if not bars:
        return bars
    now = now or datetime.now(timezone.utc)
    from .data.markets import BY_ID
    m = BY_ID.get(market or "")
    day = str(bars[-1].get("t") or "")[:10]
    if not m or not m.get("hours"):         # crypto, or no hours known: the UTC day is never over before midnight
        return bars[:-1] if day == now.astimezone(timezone.utc).date().isoformat() else bars
    from . import stock_pages
    from zoneinfo import ZoneInfo
    local = now.astimezone(ZoneInfo(m["tz"]))
    close = stock_pages.close_of(market, local.date())
    shut = close and local.strftime("%H:%M") >= close
    return bars[:-1] if day == local.date().isoformat() and not shut else bars


def _default_meta():
    from .models import UploadMeta
    return UploadMeta()


def _with_fo(strategy, inst: dict | None, bars: list[dict]) -> list[dict]:
    """An Indian stock's daily candles with its stored F&O facts by day (stock_futures.enrich), when a rule uses one of
    the F&O values (OI change, rollover, basis); other candles as they are."""
    from .engine.indicators import FO_REFS
    try:
        text = json.dumps(strategy.model_dump()) if hasattr(strategy, "model_dump") else ""
    except (TypeError, ValueError):
        return bars
    if not inst or not any(f'"{t}"' in text for t in FO_REFS) or not str(inst.get("id") or "").startswith("IN:"):
        return bars
    from . import stock_futures
    return stock_futures.enrich(str(inst.get("symbol") or ""), bars)


def stored_dividends(inst: dict | None) -> list | None:
    """The cash dividends stored for a listed company, [(ex-date, per share)], from its Corporate actions card's stored rows (no read of
    any source), or None when nothing is stored for the instrument (an index, a coin, a currency, a company never read): buy and hold
    then counts the price alone, and the verdict says so (bt114, report 026)."""
    sid = str((inst or {}).get("id") or "")
    region, _, sym = sid.partition(":")
    if region not in ("IN", "US") or not sym:
        return None
    try:
        from . import corp_actions
        rows = corp_actions.actions_for(region, sym, None, fetch=False)
        if not corp_actions.hist_load(region, sym).get("at"):
            return None                      # its history was never read: nothing is stored, not "no dividends"
    except Exception as e:
        print("stored dividends for the backtest:", sid, str(e)[:120])
        return None
    return [(r["ex_date"], float(r["amount"])) for r in rows
            if r.get("kind") == "dividend" and isinstance(r.get("amount"), (int, float)) and r["amount"] > 0 and r.get("ex_date")]


def run(strategy, data: dict) -> dict:
    """Backtest plus verdict."""
    bars, start = data["bars"], data["start"]
    bars = _with_fo(strategy, data.get("inst"), bars)
    parted = data.get("demergers")
    out = backtest(bars, strategy, start, data["lot"], data["kind"], dividends=demergers.dividends(data.get("dividends"), parted))
    out["demerger_note"] = demergers.note(parted, str(bars[start]["t"])[:10])
    out["verdict"] = with_notes(evaluate(bars, strategy, start, out, data["lot"], data["kind"], data["days"], data["max_days"]),
                                run_notes(strategy, data))
    for k in ("_paths", "_split", "_hold_cum"):           # the checks' working, not part of the result
        out.pop(k, None)
    need = data.get("warmup") or warmup_need(strategy)[0]
    out.update({"instrument": data["inst"], "lot": data["lot"], "days": data["days"], "warmup_short": start < need})
    return out


def _pick(n: int) -> list[int]:
    if n <= MAX_POINTS:
        return list(range(n))
    step = (n - 1) / (MAX_POINTS - 1)
    return sorted({round(i * step) for i in range(MAX_POINTS)})


def omitted(closed: list[dict]) -> dict:
    """The closed trades an experiment keeps no row for (only the newest MAX_TRADES are kept): how many, and their P&L
    after costs, so the trade list says "newest 200 of 250" and its rows plus this line add up to the total (R11C-003:
    "Every trade" listed 200 of 250 with no word of the rest, and its rows didn't add up)."""
    left = closed[:-MAX_TRADES] if len(closed) > MAX_TRADES else []
    if not left:
        return {}
    return {"trades_omitted": len(left), "omitted_pnl": round(sum(t["pnl"] for t in left), 2)}


def record(result: dict, strategy, label: str, version: int, now: str) -> dict:
    """The compact, storable form of one experiment: everything the verdict page draws."""
    bars = result["bars"]
    idx = _pick(len(bars))
    ds = lambda xs: [xs[i] for i in idx]
    split = next((c["data"]["split_index"] for c in result["verdict"]["checks"]
                  if c["id"] == "unseen" and c.get("data")), None)
    split_ds = None if split is None else min(range(len(idx)), key=lambda k: abs(idx[k] - split))
    inst = result["instrument"]
    trades = list(result["trades"][-MAX_TRADES:])
    if result.get("open_trade"):
        trades.append(result["open_trade"])
    return {
        **omitted(result["trades"]),
        "v": version, "label": label or f"Experiment v{version}", "created_at": now,
        "strategy": strategy.model_dump(),
        "instrument": {k: inst.get(k) for k in ("id", "symbol", "name", "market", "currency", "exchange", "type", "lot", "step", "fno", "tz")},
        "days": result["days"], "tf": strategy.tf, "candles": len(bars),
        "range": {"from": bars[0]["t"], "to": bars[-1]["t"]},
        "stats": result["stats"], "costs": result["costs"], "verdict": result["verdict"], "demerger_note": result.get("demerger_note"),
        "series": {"t": ds([b["t"] for b in bars]), "close": ds([b["c"] for b in bars]),
                   "equity": ds(result["equity"]), "buy_hold": ds(result["buy_hold"]),
                   **({"buy_hold_matched": ds(result["buy_hold_matched"])} if result.get("buy_hold_matched") else {}),
                   "overlays": {k: ds(v) for k, v in list(result["overlays"].items())[:4]},
                   "split": split_ds},
        "trades": trades,
    }


def assumed_stop_note(gaps: dict | None, strategy) -> str | None:
    """A stop loss the notebook applied on its own: its idea never set one and no question about it was answered, so the
    default stands. Said on the verdict, as the stop decides many exits (DA-008). Nothing for a notebook with no open
    questions about its idea (rules written by hand or copied) or whose idea gave a stop."""
    r = strategy.risk
    if not gaps or not r.sl or r.sl <= 0:
        return None
    if "sl" in (gaps.get("mentioned") or []) or "sl" in (gaps.get("answered") or {}):
        return None
    unit = {"points": f"{r.sl:g}-point", "atr": f"{r.sl:g} × ATR", "swing": f"{r.sl:g}-candle swing"}.get(r.stopType or "pct", f"{r.sl:g}%")
    return (f"A {unit} stop loss was applied by default, because the idea didn't set one. It can decide many exits; "
            "change it or remove it under The rules to test another.")


def summary(experiments: list[dict]) -> dict:
    from .engine.verdict import legacy_emptied
    last = experiments[-1] if experiments else None
    # a last run whose figures contradict each other gives no verdict or return to summarise (never "Capital lost", R38-001)
    legacy = bool(last) and legacy_emptied(last)
    return {"experiments": len(experiments),
            "last_verdict": (last.get("verdict") or {}).get("verdict") if last and not legacy else None,
            "last_label": last.get("label") if last else None,
            "last_return": ((last.get("stats") or {}).get("ret")) if last and not legacy else None,
            "last_legacy": legacy}


def small_run(run: dict, most: int = 160) -> dict | None:
    """A stored run as a small picture: at most `most` points of the account and of buying and holding, each in percent of its own start, the point the unseen
    part begins at, the figures beside them and each check's result. None for a notebook with no run, or whose last run's figures contradict each other."""
    s, st, v = run.get("series") or {}, run.get("stats") or {}, run.get("verdict") or {}
    rows = [(t, a, b) for t, a, b in zip(s.get("t") or [], s.get("equity") or [], s.get("buy_hold") or []) if a is not None and b is not None]
    if len(rows) < 2 or not rows[0][1] or not rows[0][2]:
        return None
    if min(st.get("ret") or 0, st.get("mdd") or 0) < -100 or min(a for _, a, _ in rows) < 0:       # saved before accounts stopped at zero (restate_empty)
        return None
    n = min(most, len(rows))
    at = [round(i * (len(rows) - 1) / (n - 1)) for i in range(n)]
    split = s.get("split")
    pct = lambda x, start: round((x / start - 1) * 100, 2)      # noqa: E731
    return {"v": run.get("v"), "t": [str(rows[i][0])[:10] for i in at], "own": [pct(rows[i][1], rows[0][1]) for i in at], "hold": [pct(rows[i][2], rows[0][2]) for i in at],
            "split": None if split is None else min(range(n), key=lambda k: abs(at[k] - split)),
            **{k: round(st[k], 4) if isinstance(st.get(k), (int, float)) else None for k in ("ret", "buy_hold_ret", "n", "win", "mdd", "buy_hold_mdd")},
            "checks": [{"id": c.get("id"), "status": c.get("status")} for c in v.get("checks") or []]}


def run_group(datasets: list[dict], strategy, group: dict, days: int, max_days: int) -> dict:
    """A portfolio backtest over a group of instruments, with its verdict."""
    from .engine import portfolio
    from .engine.verdict import evaluate_portfolio
    max_open = max(1, int(group.get("maxOpen") or len(datasets)))
    go = lambda t_from=None, t_to=None: portfolio.run(datasets, strategy, max_open, t_from, t_to)  # noqa: E731
    base = go()
    # each member's notes once: the first member's line where they differ only in their figures
    notes: list[str] = []
    for d in datasets:
        notes += [n for n in run_notes(strategy, d) if n[:40] not in {x[:40] for x in notes}]
    from .universes import members_note
    notes.append(members_note(group))
    if base.get("crowded"):
        n = base["crowded"]
        notes.append(f"When more members signalled on the same candle than there were free slots, the members listed first "
                     f"in the group took them ({n} entr{'y' if n == 1 else 'ies'} found no free slot).")
    base["verdict"] = with_notes(evaluate_portfolio(go, base, strategy, days, max_days), notes)
    base.pop("_paths", None)
    base["days"], base["max_open"] = days, max_open
    base["demerger_note"] = demergers.note([r for d in datasets for r in d.get("demergers") or [] if r["ex_date"] > str(d["bars"][d["start"]]["t"])[:10]])
    return base


def record_group(result: dict, strategy, label: str, version: int, now: str, group: dict, datasets: list[dict], problems: list[str]) -> dict:
    """The storable form of a group experiment: equity rather than one price chart, plus each member's result."""
    times = result["times"]
    idx = _pick(len(times)) if times else []
    ds = lambda xs: [xs[i] for i in idx]
    split = next((c["data"]["split_index"] for c in result["verdict"]["checks"] if c["id"] == "unseen" and c.get("data")), None)
    split_ds = None if split is None or not idx else min(range(len(idx)), key=lambda k: abs(idx[k] - split))
    first = datasets[0]["inst"] if datasets else {}
    trades = list(result["trades"][-MAX_TRADES:]) + result["open_trades"]
    return {
        **omitted(result["trades"]),
        "v": version, "label": label or f"Experiment v{version}", "created_at": now,
        "strategy": strategy.model_dump(),
        "instrument": {"id": f"GROUP:{group.get('id') or 'custom'}", "symbol": group.get("name") or "My group", "name": group.get("name"),
                       "market": group.get("market") or first.get("market"), "currency": first.get("currency"), "tz": first.get("tz"),
                       "type": "GROUP"},
        "days": result["days"], "tf": strategy.tf, "candles": len(times),
        "range": {"from": times[0] if times else now, "to": times[-1] if times else now},
        "stats": result["stats"], "costs": result["costs"], "verdict": result["verdict"], "demerger_note": result.get("demerger_note"),
        "series": {"t": ds(times), "close": [], "equity": ds(result["equity"]), "buy_hold": ds(result["buy_hold"]),
                   **({"buy_hold_matched": ds(result["buy_hold_matched"])} if result.get("buy_hold_matched") else {}),
                   "overlays": {}, "split": split_ds},
        "trades": trades,
        "group": {"name": group.get("name"), "members": result["members"], "max_open": result["max_open"],
                  "most_open": result["most_open"], "skipped": problems},
    }


def slim(experiments: list[dict]) -> list[dict]:
    """Keep storage in check: experiments older than the newest KEEP_FULL keep their verdict, stats and chart but
    only their last OLD_TRADES trades (the count trimmed is noted, so the page can say so)."""
    out = []
    cut = len(experiments) - KEEP_FULL
    for i, e in enumerate(experiments):
        trades = e.get("trades") or []
        if i < cut and len(trades) > OLD_TRADES:
            gone = trades[:-OLD_TRADES]
            # the trades cleared are counted with their P&L, so the rows left still add up to the total (R11C-003)
            e = {**e, "trades": trades[-OLD_TRADES:], "trades_trimmed": e.get("trades_trimmed", 0) + len(trades) - OLD_TRADES,
                 "trimmed_pnl": round((e.get("trimmed_pnl") or 0) + sum(t.get("pnl") or 0 for t in gone), 2)}
        out.append(e)
    return out


# ---------- what changed between two experiments ----------
_SKIP_KEYS = ("name", "text")          # renaming the notebook or re-wording the idea changes nothing tested


def run_name(nb: dict, exp: dict) -> str:
    """The notebook's name as one of its runs is shared or published under it. A name the notebook was given follows its rules, so an older
    run keeps the one it ran with (stored with its rules); a name the person typed is the name of every run (Release 226). The page's twin is
    runName in lib/rules.ts."""
    name, own = str(nb.get("name") or "").strip(), str((nb.get("strategy") or {}).get("name") or "").strip()
    given = bool(own) and own != "Untitled notebook" and re.fullmatch(re.escape(own) + r"( \d+| \(copy\))?", name) is not None
    return (str((exp.get("strategy") or {}).get("name") or "").strip() if given else "") or name


def _setup(strategy: dict | None) -> dict:
    return {k: v for k, v in (strategy or {}).items() if k not in _SKIP_KEYS}


def asked_range(req) -> dict | None:
    """The dates a test was asked to run between, as kept with it; None for one of the last so many days."""
    a, b = getattr(req, "start", None), getattr(req, "end", None)
    return {"start": a.isoformat() if a else None, "end": b.isoformat() if b else None} if a or b else None


def range_dates(e: dict) -> dict:
    """A run's own dates as the checks run later on it ask for them ({} for one of the last so many days)."""
    r = e.get("req_range") or {}
    return {k: date.fromisoformat(r[k]) for k in ("start", "end") if r.get(k)}


def _range_words(e: dict) -> str:
    r = range_dates(e)
    if not r:
        return period_name(e["days"])
    return f"{day_words(r['start']) if 'start' in r else 'the start'} to {day_words(r['end']) if 'end' in r else 'now'}"


def unchanged(experiments: list[dict], strategy, inst_id: str | None, days: int, now: str, dates: dict | None = None) -> int | None:
    """The version of an experiment that running again would repeat exactly: the same rules, instrument and period (as
    asked for, not as capped to what the source holds), run today (on a later day there are newer candles, so that run is a
    new one) and, on intraday candles, with no candle closed since its last one (a 15-minute test rerun an hour later has
    four more). Any of today's runs counts, not only the last: going back to v6's set-up after v7 to v9 made v10, a copy
    of v6 that used a backtest (DP1-009). None when nothing matches."""
    setup = _setup(strategy.model_dump())
    for e in reversed(experiments):
        if str(e.get("created_at") or "")[:10] != now[:10]:
            continue
        if (e.get("req_range") or None) != (dates or None):
            continue
        ended = bool(dates and dates.get("end") and dates["end"] < now[:10])         # a test that ends on a past day has no newer candle to come
        if strategy.tf in TF_MINUTES and not ended and _newer_candle(e, strategy.tf, now):
            continue
        if _setup(e.get("strategy")) != setup:
            continue
        if (e.get("instrument") or {}).get("id") != inst_id or (not dates and e.get("req_days", e.get("days")) != days):
            continue
        return e.get("v")
    return None


def _newer_candle(last: dict, tf: str, now: str) -> bool:
    """Whether a candle after an intraday experiment's last one has closed by `now`: the next one starts before the
    market's close that day, and its length (or the close) has passed."""
    to = (last.get("range") or {}).get("to")
    try:
        nxt = parse_t(to) + timedelta(minutes=TF_MINUTES[tf])
        at = parse_t(now)
    except (TypeError, ValueError):
        return False
    end = nxt + timedelta(minutes=TF_MINUTES[tf])
    try:
        from zoneinfo import ZoneInfo
        from .data.markets import BY_ID
        m = BY_ID.get((last.get("instrument") or {}).get("market") or "") or {}
        close = (m.get("hours") or {}).get("close")
        if close:
            local = nxt.astimezone(ZoneInfo(m["tz"]))
            h, mi = (int(x) for x in close.split(":"))
            at_close = local.replace(hour=h, minute=mi, second=0, microsecond=0)
            if local >= at_close:
                return False                     # the last run's candle was the day's last
            end = min(end, at_close)
    except (KeyError, ValueError, TypeError):
        pass
    return end <= at


def period_name(days: int) -> str:
    """As the pages write a test period: "6 months", "1 year", "5 years", "45 days"."""
    if days >= 365 and days % 365 < 5:
        y = round(days / 365)
        return f"{y} year{'s' if days >= 730 else ''}"
    if days >= 28:
        m = round(days / 30.4)
        return f"{m} month{'' if m == 1 else 's'}"
    return f"{days} day{'' if days == 1 else 's'}"


TF_NAMES = {"1d": "daily", "1h": "1-hour", "15m": "15-minute", "5m": "5-minute"}
SIDES = {"long": "long only", "short": "short only", "both": "both ways"}
JOINS = {"all": "all rules", "any": "any rule", "score": "a score"}
RISK_LABELS = {"capital": "Capital", "riskPct": "Risk per trade", "maxAlloc": "Most in one trade", "sl": "Stop loss",
               "tgt": "Target", "brokerage": "Brokerage", "slippage": "Slippage", "trail": "Trailing stop",
               "maxBars": "Time exit", "sizing": "Sizing", "perTrade": "Per trade", "leverage": "Leverage"}
SYMBOLS = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥"}


def _amount(v, cur: str) -> str:
    from .email_kit import indian
    v = float(v or 0)
    dp = 0 if v.is_integer() else 2
    sym = SYMBOLS.get(cur or "INR", "")
    return f"{sym}{indian(v, dp)}" if (cur or "INR") == "INR" else f"{sym}{v:,.{dp}f}"


def _risk_text(key: str, v, cur: str, r: dict) -> str:
    if key in ("capital", "perTrade", "brokerage"):
        return _amount(v, cur)
    if key == "sl":
        kind = r.get("stopType")
        return ("off" if not v else f"{v:g} points" if kind == "points" else f"{v:g}× ATR" if kind == "atr"
                else f"{v:g}-candle swing" if kind == "swing" else f"{v:g}%")
    if key == "tgt":
        kind = r.get("tgtType")
        return "off" if not v else f"{v:g} points" if kind == "points" else f"{v:g}R" if kind == "r" else f"{v:g}%"
    if key == "trail":
        return "off" if not v else f"{v:g}%"
    if key == "maxBars":
        return "off" if not v else f"{v} candles"
    if key == "leverage":
        return f"{v:g}×"
    if key in ("riskPct", "maxAlloc", "slippage"):
        return f"{v:g}%"
    return str(v)


def _rule_changes(old: list | None, new: list | None, what: str) -> list[str]:
    from .engine.core import cond_text
    from .engine.indicators import ref_name
    from .models import Cond
    if (old or []) == (new or []):
        return []
    try:
        a, b = [Cond(**c) for c in old or []], [Cond(**c) for c in new or []]
    except Exception:
        return [f"{what} rules changed"]
    if len(a) != len(b):
        return [f"{what} rules: {len(a)} → {len(b)}"]
    out = []
    for x, y in zip(a, b):
        if x.model_dump() == y.model_dump():
            continue
        if x.op == y.op:
            out += [f"{ref_name(p)} → {ref_name(q)}" for p, q in ((x.l, y.l), (x.r, y.r)) if p.model_dump() != q.model_dump()]
        else:
            out.append(f"{cond_text(x)} → {cond_text(y)}")
    return out


def describe_change(prev: dict | None, rec: dict) -> str:
    """A short label for an experiment that says what differs from the one before: the instrument, the period, the
    candles, the rules and the money settings, in that order. The first experiment is "First run"."""
    if not prev:
        return "First run"
    bits: list[str] = []
    pi, ni = prev.get("instrument") or {}, rec.get("instrument") or {}
    if pi.get("id") != ni.get("id"):
        bits.append(f"{pi.get('symbol') or 'No market'} → {ni.get('symbol') or 'another market'}")
    if prev.get("days") and rec.get("days") and (prev["days"] != rec["days"] or prev.get("req_range") != rec.get("req_range")):
        bits.append(f"{_range_words(prev)} → {_range_words(rec)}")
    ps, ns = prev.get("strategy") or {}, rec.get("strategy") or {}
    if ps.get("tf") != ns.get("tf"):
        bits.append(f"{TF_NAMES.get(ps.get('tf'), ps.get('tf'))} → {TF_NAMES.get(ns.get('tf'), ns.get('tf'))} candles")
    if ps.get("side") != ns.get("side"):
        bits.append(f"{SIDES.get(ps.get('side'), ps.get('side'))} → {SIDES.get(ns.get('side'), ns.get('side'))}")
    if ps.get("entryJoin") != ns.get("entryJoin") or ps.get("minScore") != ns.get("minScore"):
        bits.append(f"enter on {JOINS.get(ps.get('entryJoin'), 'all rules')} → {JOINS.get(ns.get('entryJoin'), 'all rules')}")
    for key, what in (("entry", "Entry"), ("exit", "Exit"), ("shortEntry", "Short entry"), ("shortExit", "Short exit")):
        bits += _rule_changes(ps.get(key), ns.get(key), what)
    pr, nr = ps.get("risk") or {}, ns.get("risk") or {}
    cur = ni.get("currency") or "INR"
    for key, label in RISK_LABELS.items():
        if key in nr and pr.get(key) != nr.get(key):
            bits.append(f"{label} {_risk_text(key, pr.get(key), cur, pr)} → {_risk_text(key, nr.get(key), cur, nr)}")
    if pr.get("stopType") != nr.get("stopType") and pr.get("sl") == nr.get("sl"):
        bits.append("Stop type changed")
    if pr.get("tgtType") != nr.get("tgtType") and pr.get("tgt") == nr.get("tgt"):
        bits.append("Target type changed")
    if ps.get("session") != ns.get("session"):
        bits.append("Session limits changed")
    if ps.get("product") != ns.get("product"):
        bits.append(f"Product: {ps.get('product')} → {ns.get('product')}")
    if not bits:
        # "newer candles" only when the candles are newer: a rerun on the same candles says so (R11C-017)
        pr, nrg = prev.get("range") or {}, rec.get("range") or {}
        if pr.get("to") and nrg.get("to") and str(nrg["to"]) > str(pr["to"]):
            return "Same setup, newer candles"
        if pr.get("from") == nrg.get("from") and pr.get("to") == nrg.get("to") and prev.get("candles") == rec.get("candles"):
            return "Same setup, same candles"
        return "Same setup, candles revised"
    text = "; ".join(bits)
    return text if len(text) <= 120 else text[:117].rsplit("; ", 1)[0] + " …"
