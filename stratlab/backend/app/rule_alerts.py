"""An alert on a person's own rules: a notebook's buy or sell rules are met at the close of a day (Release 240).

It lives beside the other stock alerts (stock_alerts.py: the same row, the same count on the plan, the same message
limits and channels) and keeps its own copy of the notebook's rules, so an edit that hasn't been tested yet doesn't
change what it watches. Once a day, after each market's close, the rules are read on the same daily candles a backtest
of them would use (research.load), and the alert fires on the day they go from not met to met. Rules on daily candles
only, on one Indian or US share, ETF or index.

What it can't know is a position: a stop loss, a target or a time limit closes a trade, not a rule, so none of them is
watched and the page says so."""
import json
import math
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import db, stock_alerts as sa
from .engine.core import Ctx, Engine, cond_text, eval_cond
from .models import Strategy

ON = ("entry", "exit", "either")
KEEP = ("tf", "entry", "exit", "entryJoin", "minScore", "side", "shortEntry", "shortExit")   # the rules, nothing about money
MAX_BYTES = 6000                # one alert's copy of its rules
DAYS = 40                       # days read beyond the rules' own warm-up: enough for the last sessions to be compared
CATCH_UP = 5                    # sessions looked back over when a day's check was missed
TRY_FOR = timedelta(hours=8)    # how long after the close a day is tried for
TRY_EVERY = 600.0               # seconds before a day's candles that weren't in yet are asked for again
BUDGET = 40.0                   # seconds of reading in one pass, so the job's other checks aren't held up
SHOWN = 3                       # conditions written out in a message


# ---------- the rules an alert keeps ----------
def slim(strategy: Strategy | dict) -> dict:
    """The rules alone, as an alert keeps them: no capital, stop, costs or name."""
    d = strategy.model_dump(exclude_none=True) if isinstance(strategy, Strategy) else dict(strategy or {})
    return {k: d[k] for k in KEEP if d.get(k) not in (None, [], "")}


def rules_of(a: dict) -> Strategy:
    return Strategy(**((a.get("rule") or {}).get("strategy") or {}))


def _sides(s: Strategy, on: str) -> list[tuple[int, bool, str]]:
    """The lists of rules an alert watches: (direction, exit rules?, the word for them)."""
    both = s.side == "both"
    out = []
    for d in ([1, -1] if both else [-1] if s.side == "short" else [1]):
        entry, exit_ = (s.shortEntry, s.shortExit) if both and d == -1 else (s.entry, s.exit)
        if on != "exit" and entry:
            out.append((d, False, "buy" if d == 1 else "short"))
        if on != "entry" and exit_:
            out.append((d, True, "sell" if d == 1 else "cover"))
    return out


def words(s: Strategy, on: str) -> str:
    """"buy or sell": the rules an alert watches, in words."""
    w = [x[2] for x in _sides(s, on)]
    return w[0] if len(w) == 1 else ", ".join(w[:-1]) + " or " + w[-1] if w else "buy"


def describe(a: dict) -> str:
    r = a.get("rule") or {}
    try:
        w = words(rules_of(a), a.get("op") or "entry")
    except Exception:
        w = "buy"
    return f"The {w} rule of \"{r.get('name') or 'your notebook'}\" is met at a day's close"


def view(a: dict) -> dict:
    """What a page shows of the alert's rules: its notebook, and each rule as it reads."""
    r = a.get("rule") or {}
    try:
        s = rules_of(a)
        lines = [{"side": w, "rules": [cond_text(c) for c in Engine(s)._rules(d, ex)], "join": "any" if ex else s.entryJoin}
                 for d, ex, w in _sides(s, a.get("op") or "entry")]
    except Exception:                    # rules this version can't read: the alert is listed without them
        lines = []
    return {"notebook": r.get("notebook"), "name": r.get("name"), "lines": lines}


# ---------- setting one ----------
def build(nb: dict, on: str, repeat: bool) -> dict:
    """The alert for a notebook, checked: AlertError with a plain reason when it can't be watched."""
    if on not in ON:
        raise sa.AlertError("Pick the buy rules, the sell rules or both.")
    inst = nb.get("instrument") or {}
    if (nb.get("group") or {}).get("members"):
        raise sa.AlertError("An alert watches one share, ETF or index, and this notebook tests on a group.")
    if not inst.get("id") or not inst.get("symbol"):
        raise sa.AlertError("Choose what the notebook tests on first.")
    if inst.get("market") not in sa.REGIONS or inst.get("fno"):
        raise sa.AlertError("Alerts on your rules cover Indian and US shares, ETFs and indices.")
    s = Strategy(**(nb.get("strategy") or {}))
    if s.tf != "1d":
        raise sa.AlertError("Alerts on your rules are checked once a day, after the close. Set the rules to daily candles to use one.")
    if not _sides(s, on):
        raise sa.AlertError("There are no sell rules to watch yet. Add one under The rules." if on == "exit" else "Add at least one buy rule first.")
    if on == "either" and not any(x[1] for x in _sides(s, on)):
        on = "entry"
    rules = slim(s)
    if len(json.dumps(rules)) > MAX_BYTES:
        raise sa.AlertError("These rules are too long for an alert. Use fewer conditions.")
    return {"region": inst["market"], "symbol": str(inst["symbol"])[:40], "kind": sa.RULE, "op": on, "value": None, "period": None,
            "repeat": bool(repeat), "note": None,
            "rule": {"notebook": nb.get("id"), "name": str(nb.get("name") or "Untitled notebook")[:80], "instrument": inst["id"],
                     "type": inst.get("type"), "strategy": rules}}


def _same(a: dict, b: dict) -> bool:
    x, y = a.get("rule") or {}, b.get("rule") or {}
    return a.get("kind") == b.get("kind") == sa.RULE and x.get("notebook") == y.get("notebook") and x.get("instrument") == y.get("instrument")


def save(uid: str, a: dict, limit: int, day: str) -> dict:
    """Set the alert, or change the one this notebook already has on the same instrument. `day`: the last session closed
    now, which it doesn't look back at."""
    def go(row):
        old = next((x for x in row["items"] if _same(x, a)), None)
        if sum(1 for x in row["items"] if x.get("status") == "active" and x is not old) >= limit:
            raise sa.LimitReached(limit)
        fresh = dict(status="active", triggered_at=None, state={"day": day})
        if old:
            old.update(a, rev=int(old.get("rev") or 0) + 1, **fresh)
            return True, dict(old)
        new = {**a, "id": sa.new_id(), "created_at": sa._now(), "fired": 0, "last_text": None, "rev": 1, **fresh}
        row["items"].append(new)
        return True, dict(new)
    return sa._change(uid, go)


def for_notebook(uid: str, nb: dict) -> dict | None:
    """The alert this notebook has on what it tests now."""
    iid = (nb.get("instrument") or {}).get("id")
    return next((a for a in sa.items(uid) if a.get("kind") == sa.RULE and (a.get("rule") or {}).get("notebook") == nb.get("id")
                 and (a.get("rule") or {}).get("instrument") == iid), None)


def changed(a: dict, nb: dict) -> bool:
    """Whether the notebook's rules are no longer the ones the alert watches."""
    try:
        return slim(Strategy(**(nb.get("strategy") or {}))) != (a.get("rule") or {}).get("strategy")
    except Exception:
        return True


# ---------- reading the rules ----------
class NotYet(Exception):
    """The day's candle, or a figure a rule reads, isn't in yet."""


def _day(b: dict) -> str:
    return str(b.get("t") or "")[:10]


def _met(eng: Engine, ctx: Ctx, d: int, is_exit: bool, i: int) -> bool:
    if i < 0:
        return False
    conds = eng._rules(d, is_exit)
    return any(eval_cond(ctx, c, i) for c in conds) if is_exit else eng._hit(conds, ctx, i)


def _ready(ctx: Ctx, s: Strategy, i: int) -> bool:
    """Every value the rules read that had a figure the day before has one on the last day too: the evening's F&O file
    comes hours after the close, and a rule on it isn't "not met" before then."""
    return not any(ctx.val(r, i) is None and ctx.val(r, i - 1) is not None for c in s.all_conds() for r in (c.l, c.r))


def _money(v: float, a: dict) -> str:
    t = sa.money(round(v, 2), a["region"])
    return t.lstrip("₹$") if (a.get("rule") or {}).get("type") == "INDEX" else t       # an index is in points


def met_on(a: dict, bars: list[dict], after: str, upto: str) -> list[dict]:
    """The days after `after`, up to `upto`, on which a watched list of rules went from not met to met, oldest first:
    [{"day", "side", "close", "rules"}]. NotYet while `upto`'s candle, or a value on it, isn't in."""
    s = rules_of(a)
    bars = [b for b in bars if _day(b) <= upto]
    if not bars or _day(bars[-1]) < upto:
        raise NotYet("the day's candle isn't in")
    eng, ctx = Engine(s), Ctx(bars, False)
    if not _ready(ctx, s, len(bars) - 1):
        raise NotYet("a figure for the day isn't in")
    out = []
    for i in [i for i in range(len(bars)) if _day(bars[i]) > after][-CATCH_UP:]:
        for d, ex, w in _sides(s, a.get("op") or "entry"):
            if _met(eng, ctx, d, ex, i) and not _met(eng, ctx, d, ex, i - 1):
                out.append({"day": _day(bars[i]), "side": w, "close": float(bars[i]["c"]),
                            "rules": [cond_text(c) for c in eng._rules(d, ex) if eval_cond(ctx, c, i)]})
    return out


def text_of(a: dict, hits: list[dict]) -> str:
    """"RELIANCE: the buy rule of "Golden cross" was met at the close of 24 Dec, ₹1,250.50 (SMA 50 crosses above SMA 200)"."""
    parts = []
    for h in hits:
        r = h["rules"]
        why = "; ".join(r[:SHOWN]) + (f"; and {len(r) - SHOWN} more" if len(r) > SHOWN else "")
        parts.append(f"the {h['side']} rule of \"{(a.get('rule') or {}).get('name')}\" was met at the close of {sa._short(h['day'])}, "
                     f"{_money(h['close'], a)}" + (f" ({why})" if why else ""))
    return f"{a['symbol']}: " + "; ".join(parts)


def evaluate(a: dict, bars: list[dict], upto: str) -> tuple[str | None, dict]:
    """One alert against its candles: the message when it fires (else None) and its new state."""
    st = dict(a.get("state") or {})
    hits = met_on(a, bars, str(st.get("day") or upto), upto)
    st["day"] = upto
    if not a.get("repeat"):
        hits = hits[:1]                 # it goes off once: the first day it was met
    return (text_of(a, hits) if hits else None), st


def now_line(a: dict, bars: list[dict]) -> str:
    """How the rules stand at the last close, said when the alert is set."""
    s = rules_of(a)
    eng, ctx, i = Engine(s), Ctx(bars, False), len(bars) - 1
    met = [w for d, ex, w in _sides(s, a.get("op") or "entry") if _met(eng, ctx, d, ex, i)]
    day = sa._short(_day(bars[-1]))
    if met:
        return (f"The {' and '.join(met)} rule {'was' if len(met) == 1 else 'were'} already met at the last close, {day}. "
                "The alert goes off the next time it stops being met and is met again.")
    return f"The {words(s, a.get('op') or 'entry')} rule wasn't met at the last close, {day}."


# ---------- the daily check ----------
class Job:
    """After each market's close, every alert on a person's own rules, once for the day. Plugged into the scan-alert
    job's loop (each minute); a day whose candles aren't in yet is asked for again every TRY_EVERY seconds.

    load(strategy, instrument id) -> the daily candles a test of those rules would read; limit(profile) -> active alerts
    the plan checks; allowed(profile, strategy) -> whether the plan runs those rules."""

    def __init__(self, load, limit, allowed=None, send=sa.deliver, profile=None, clock=time.monotonic):
        self.load, self.limit, self.send, self.clock = load, limit, send, clock
        self.allowed = allowed or (lambda p, s: True)
        self.profile = profile or db.cached_profile
        self.done: dict[str, str] = {}               # market -> the session checked for everyone
        self.wait: dict[tuple, float] = {}           # (user, alert, day) -> not again before
        self.status = {"last_run": None, "checked": 0, "fired": 0, "sent": 0, "waiting": 0, "last_error": None}

    def due(self, region: str, now: datetime) -> str | None:
        """The session to check now, or None: its official close is in (India's comes in the evening,
        last_session.latest_day), it isn't done, and it isn't long past."""
        from .data.calendar import shifted
        from .last_session import latest_day
        from .scan import SEND_AT
        day = latest_day(region, now)
        if self.done.get(region) == day:
            return None
        tz, at = SEND_AT[region]
        d = datetime.fromisoformat(day).date()
        hh, mm = shifted(region, d, at).split(":")
        start = datetime(d.year, d.month, d.day, int(hh), int(mm), tzinfo=ZoneInfo(tz))
        return day if start <= now < start + TRY_FOR else None

    def tick(self, now: datetime) -> None:
        days = {r: d for r in sa.REGIONS if (d := self.due(r, now))}
        if not days:
            return
        t0, late = self.clock(), set()               # markets with an alert still to check
        self.wait = {k: v for k, v in self.wait.items() if k[2] in days.values()}
        checked = fired = sent = 0
        for key, raw in db.all_settings_with_prefix(sa.KEY):
            uid, row = key[len(sa.KEY):], db.json_value(raw, {})
            active = sorted((a for a in row.get("items") or [] if isinstance(a, dict) and a.get("status") == "active"),
                            key=lambda a: a.get("created_at") or "")
            if not any(self._todo(a, days) for a in active):
                continue
            try:
                p = self.profile(uid)
                mine = [a for a in active[:self.limit(p)] if self._todo(a, days)]     # beyond the plan's limit: it waits
            except Exception as e:
                self.status["last_error"] = f"{uid}: {str(e)[:150]}"
                continue
            changes = {}
            for a in mine:
                day, k = days[a["region"]], (uid, a["id"], days[a["region"]])
                if self.wait.get(k, -math.inf) > self.clock():
                    late.add(a["region"])
                    continue
                if self.clock() - t0 > BUDGET:
                    late.add(a["region"])
                    continue
                try:
                    s = rules_of(a)
                    if not self.allowed(p, s):       # rules above the plan (after a downgrade) wait
                        continue
                    text, st = evaluate(a, self.load(s, a["rule"]["instrument"]), day)
                except Exception as e:               # no candle yet, a source down, or one stock's odd data: asked again later
                    self.wait[k] = self.clock() + TRY_EVERY
                    late.add(a["region"])
                    if not isinstance(e, NotYet):
                        self.status["last_error"] = f"{a.get('symbol')}: {str(e)[:150]}"
                    continue
                checked += 1
                changes[a["id"]] = (text, st, a.get("rev"), sa._seen(a))
            if not changes:
                continue
            try:
                texts = sa.apply(uid, changes, now)
                fired += sum(1 for t, *_ in changes.values() if t)
                if texts and sa.flush(uid, p, texts, now, self.send):
                    sent += 1
            except Exception as e:                   # one person's failed write never stops the rest
                late.update(a["region"] for a in mine)
                self.status["last_error"] = f"{uid}: {str(e)[:150]}"
                print("rule alerts: one user failed:", type(e).__name__, str(e)[:120])
        for r, d in days.items():
            if r not in late:
                self.done[r] = d
        self.status.update(last_run=now.isoformat(), checked=checked, fired=fired, sent=sent, waiting=len(self.wait))

    @staticmethod
    def _todo(a: dict, days: dict) -> bool:
        day = days.get(a.get("region"))
        return bool(day and a.get("kind") == sa.RULE and a.get("id") and a.get("rule") and str((a.get("state") or {}).get("day") or "") < day)


def next_check(region: str, now: datetime | None = None) -> str:
    """The next session whose close the alert is checked at (ISO date)."""
    from .data.calendar import is_trading_day
    from .last_session import latest_day
    now = now or datetime.now(timezone.utc)
    d = datetime.fromisoformat(latest_day(region, now)).date() + timedelta(days=1)
    for _ in range(15):
        if is_trading_day(region, d):
            break
        d += timedelta(days=1)
    return d.isoformat()
