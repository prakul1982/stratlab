"""Options backtests on the exchange's end-of-day prices (positional): the Options builder's structure, opened on a weekday,
a number of trading days before the expiry or on a notebook's signal, and closed on a target or stop on the combined
premium, after a number of days, or at expiry.

How a run works, day by day over the kept days (eod.py), which are the exchange's own trading days:
- An entry picks the expiry (the nearest after the day, the one after it, or the month's last), the at-the-money strike
  (the one nearest the expiry's forward, from put-call parity on the day's closes), then each leg's strike by its rule:
  so many strikes from the money, the premium nearest an amount, or the model delta nearest a number (options/strikes.py's
  rules, on the day's closes; delta is Black's formula on the forward with the IV backed out of each close: a model
  estimate).
- Every fill is the day's close, worse by the slippage set (a share of the premium) on each leg: end-of-day prices, so
  entries and exits fill at the day's close, not intraday.
- Each later close values the position; a target or stop on the combined premium (in rupees, or as a share of the premium
  collected or paid) is checked on it, then the days held. A position still open on its expiry day is settled the way the
  clearing corporation settles it: each leg at its value against the underlying's final settlement price.
- Charges are the Options builder's (options/charges.py: brokerage per order, STT, exchange charges, SEBI fee, stamp duty and
  GST, at today's rates), plus STT on exercise for a bought option settled in the money (engine/costs.py IN_OPTIONS_EXERCISE).
- Size: each leg's lots times the lot of its expiry as the day's file states it (read off open interest where the file
  doesn't state it). The P&L is in rupees and margin-free; returns are a share of the capital set.

Then the four checks (engine/verdict.py), on the options trades: nearby settings (strikes and days to expiry near yours),
a reshuffle of the trades, the unseen part of the period, and enough trades. Facts and arithmetic only."""
from __future__ import annotations

import math
from datetime import date, timedelta
from types import SimpleNamespace

import numpy as np

from ..engine import costs as C
from ..engine import verdict as V
from . import charges as CH
from . import eod
from . import greeks as G
from . import strikes as SR
from .engine import Contracts

EOD_NOTE = "End-of-day prices: entries and exits fill at the day's close. Not intraday."
DELTA_NOTE = "Delta is a model estimate: Black's formula on the forward, with the IV backed out of each day's close."
SHIFTS = (-2, -1, 0, 1, 2)            # the nearby check's steps: strikes out of the money, and entry days
MIN_PRICE = 0.05                      # a premium below one tick is no price


# ---------- the kept days, as the run reads them ----------
class Day:
    """One underlying's kept chains on one day."""

    def __init__(self, day: str, exps: dict[str, dict], name: str, exchange: str):
        self.day, self.exps, self.name, self.exchange = day, exps, name, exchange
        self._fwd: dict[str, float | None] = {}
        self._con: dict[str, Contracts] = {}
        self._model: dict[str, dict | None] = {}
        self._opt: dict = {}
        self._q: dict[str, dict] = {}

    def expiries(self) -> list[str]:
        return sorted(e for e in self.exps if e >= self.day)

    def forward(self, expiry: str) -> float | None:
        if expiry not in self._fwd:
            e = self.exps.get(expiry)
            self._fwd[expiry] = eod.forward_of(self.day, expiry, e) if e else None
        return self._fwd[expiry]

    def price(self, expiry: str, opt: str, k: float) -> float | None:
        """A contract's close on the day (its settlement price when the file has no close)."""
        e = self.exps.get(expiry)
        v = ((e or {}).get("rows", {}).get(float(k)) or {}).get(opt) if e else None
        if not v:
            return None
        px = v[0] if v[0] else v[1]
        return px if px and px >= MIN_PRICE else None

    def traded(self, expiry: str, opt: str, k: float) -> bool:
        e = self.exps.get(expiry)
        v = ((e or {}).get("rows", {}).get(float(k)) or {}).get(opt) if e else None
        return bool(v and v[3])

    def contracts(self, expiry: str) -> Contracts | None:
        if expiry not in self._con:
            e = self.exps.get(expiry)
            if not e or not e["rows"]:
                self._con[expiry] = None
            else:
                rows = [{"opt": o, "strike": k, "symbol": f"{self.name}{expiry}{k:g}{o}"} for k, s in e["rows"].items() for o in s]
                self._con[expiry] = Contracts(rows, e.get("lot") or 1, expiry, self.exchange)
        return self._con[expiry]

    def quotes(self, expiry: str) -> dict:
        """The expiry's closes as the strike rules read quotes ({key: {"ltp": close}}), worked out once a day."""
        if expiry not in self._q:
            c = self.contracts(expiry)
            out = {}
            for (o, k) in (c.by if c else {}):
                px = self.price(expiry, o, k)
                if px:
                    out[c.key(o, k)] = {"ltp": px}
            self._q[expiry] = out
        return self._q[expiry]

    def atm(self, expiry: str) -> float | None:
        c, f = self.contracts(expiry), self.forward(expiry)
        return c.atm(f) if c and f else None

    def model(self, expiry: str) -> dict | None:
        """The pricing model of the day's close for an expiry (greeks.model, on the forward)."""
        if expiry not in self._model:
            atm, f, c = self.atm(expiry), self.forward(expiry), self.contracts(expiry)
            m = None
            if atm and f and c:
                q = self.quotes(expiry)
                m = G.model(f, expiry, atm, q.get(c.key("CE", atm)), q.get(c.key("PE", atm)), eod.close_time(self.day),
                            exchange=self.exchange)
            self._model[expiry] = m
        return self._model[expiry]

    def option_fn(self, expiry: str):
        """greeks.option that remembers each contract's figures for the day (the nearby check picks on them many times)."""
        def fn(q, k, opt, m):
            key = (expiry, opt, float(k))
            if key not in self._opt:
                self._opt[key] = G.option(q, k, opt, m)
            return self._opt[key]
        return fn


def monthly_expiries(expiries: list[str]) -> set[str]:
    """Each month's last listed expiry: the monthly contract."""
    last: dict[str, str] = {}
    for e in expiries:
        last[e[:7]] = max(last.get(e[:7], e), e)
    return set(last.values())


MOVED_DAYS = 4          # an expiry listed under a day that isn't a trading day, with another this close that is: the same one, moved


def expiries_of(days: list[Day]) -> list[str]:
    """The expiries the files list over the period, without the ones the exchange moved: a contract whose expiry day became a
    holiday is listed under the new day from then on (NIFTY's June 2023 monthly, 29 Jun listed until 28 Jun was set), so a
    listed day that isn't a trading day, with another listed expiry within MOVED_DAYS that is, is the same expiry."""
    listed = sorted({e for d in days for e in d.exps})
    traded = {d.day for d in days}
    last = days[-1].day if days else ""
    out = []
    for e in listed:
        if e <= last and e not in traded:
            de = date.fromisoformat(e)
            if any(x in traded and abs((date.fromisoformat(x) - de).days) <= MOVED_DAYS for x in listed if x != e):
                continue
        out.append(e)
    return out


def follow(expiry: str, day: Day) -> str:
    """The expiry a position's contracts are listed under on `day`: its own, or the day the exchange moved it to."""
    if expiry in day.exps or day.day > expiry:
        return expiry
    de = date.fromisoformat(expiry)
    near = [e for e in day.exps if e >= day.day and abs((date.fromisoformat(e) - de).days) <= MOVED_DAYS]
    return min(near, key=lambda e: abs((date.fromisoformat(e) - de).days)) if near else expiry


def pick_expiry(day: Day, choice: str) -> str | None:
    """The expiry an entry on `day` trades: the nearest after the day ("current"), the one after it ("next"), or the
    month's expiry, the last one the day's file lists in the nearest month ("month"). An expiry on the entry day itself
    settles at that close, so it is never picked."""
    exps = [e for e in day.expiries() if e > day.day]
    if not exps:
        return None
    if choice == "next":
        return exps[1] if len(exps) > 1 else None
    if choice == "month":
        return max(e for e in exps if e[:7] == exps[0][:7])
    return exps[0]


# ---------- entry days ----------
def entry_days(days: list[str], mode: str, weekday: int = 3, dte: int = 3, anchors: list[str] | None = None,
               signal: list[str] | None = None) -> dict[str, str | None]:
    """{entry day: the expiry it is anchored to (days-before-expiry mode) or None}."""
    if mode == "signal":
        have = set(days)
        return {d: None for d in (signal or []) if d in have}
    if mode == "weekday":
        out = {}
        seen = set(days)
        weeks: dict[tuple, list[str]] = {}
        for d in days:
            weeks.setdefault(date.fromisoformat(d).isocalendar()[:2], []).append(d)
        for wk, ds in weeks.items():
            monday = date.fromisoformat(ds[0]) - timedelta(days=date.fromisoformat(ds[0]).weekday())
            target = monday + timedelta(days=weekday)
            # on a holiday, the trading day before it in the same week
            cands = [x for x in ds if x <= target.isoformat()]
            if target.isoformat() in seen:
                out[target.isoformat()] = None
            elif cands:
                out[cands[-1]] = None
        return out
    idx = {d: i for i, d in enumerate(days)}
    out = {}
    for e in anchors or []:
        i = idx.get(e)
        if i is None or i - dte < 0:
            continue
        out[days[i - dte]] = e
    return out


# ---------- one run ----------
def _sign(side: str) -> int:
    return 1 if side == "buy" else -1


def _shift_leg(leg, shift: int, step_pts: float | None, unit: str):
    """A leg `shift` steps further out of the money (negative: nearer), for the nearby-settings check: one strike for a
    distance, 0.05 of delta, a fifth of the premium, five points of a straddle share."""
    if not shift:
        return leg
    rule = getattr(leg, "pick", "offset")
    if rule == "offset":
        d = shift * (step_pts or 1) if unit == "points" else shift
        return leg.model_copy(update={"offset": leg.offset + d})
    if rule == "delta":
        return leg.model_copy(update={"delta": min(0.95, max(0.02, leg.delta - 0.05 * shift))})
    if rule == "delta_range":
        lo, hi = max(0.01, leg.delta - 0.05 * shift), min(0.98, leg.deltaTo - 0.05 * shift)
        return leg.model_copy(update={"delta": lo, "deltaTo": max(hi, lo + 0.02)})
    if rule == "premium":
        return leg.model_copy(update={"premium": max(0.5, leg.premium * (1 - 0.2 * shift))})
    if rule == "straddle_pct":
        return leg.model_copy(update={"pct": max(1.0, leg.pct - 5 * shift)})
    return leg


def _move(was: float | None, now: float | None) -> float | None:
    """How far the underlying went while a trade was held, in percent: its forward at the entry to what the trade ended at."""
    return round((now / was - 1) * 100, 2) if was and now else None


class Run:
    """One pass over the days with one set of settings. `days`: [Day] in order; `vix`: {day: India VIX close} or None."""

    def __init__(self, days: list[Day], s, entry, exit_hold: int, slip_pct: float, vix: dict | None = None,
                 signal: list[tuple[str, str | None]] | None = None, strike_shift: int = 0, entry_shift: int = 0):
        self.days, self.s, self.entry, self.hold, self.slip = days, s, entry, exit_hold, slip_pct / 100
        self.vix, self.signal = vix, signal or []
        self.kind = CH.kind_for(s.exchange)
        self.brokerage = s.costs.brokerage
        self.cap = float(s.sizing.capital)
        self.mult = int(s.sizing.lots)
        self.strike_shift, self.entry_shift = strike_shift, entry_shift
        self.skips: dict[str, int] = {}
        self.untraded = 0
        self.stale = 0

    def _skip(self, why: str):
        self.skips[why] = self.skips.get(why, 0) + 1

    def _fill(self, close: float, side: str) -> float:
        """The day's close, worse by the slippage: lower when selling, higher when buying; in whole ticks."""
        px = close * (1 - self.slip) if side == "sell" else close * (1 + self.slip)
        return max(MIN_PRICE, round(round(px / 0.05) * 0.05, 2))

    def _legs(self, day: Day, expiry: str) -> tuple[list[dict] | None, str]:
        c, atm = day.contracts(expiry), day.atm(expiry)
        if not c or not atm:
            return None, "no prices for the expiry"
        q = day.quotes(expiry)
        m = day.model(expiry) if SR.needs_model(self.s.legs) else None
        step = c.step(atm)
        e = day.exps[expiry]
        lot = int(e.get("lot") or 0)
        if lot <= 0:
            return None, "no lot size for the expiry"
        out = []
        for leg in self.s.legs:
            lg = _shift_leg(leg, self.strike_shift, step, self.s.offsetUnit)
            if getattr(lg, "pick", "offset") == "offset":
                k = c.strike_for(atm, lg.opt, lg.offset, self.s.offsetUnit)
                why = ""
            else:
                k, why = SR.pick(c, atm, lg, q, m, option=day.option_fn(expiry))
            if k is None:
                return None, "a leg's strike couldn't be picked"
            px = day.price(expiry, lg.opt, k)
            if not px:
                return None, "a leg had no price"
            if not day.traded(expiry, lg.opt, k):
                self.untraded += 1
            out.append({"side": lg.side, "opt": lg.opt, "strike": float(k), "qty": lg.lots * self.mult * lot, "lots": lg.lots * self.mult,
                        "close_in": px, "entry": self._fill(px, lg.side), "why": why, "last": px})
        return out, ""

    def _vix_ok(self, day: str) -> bool:
        f = self.s.vix
        if not f or self.vix is None:
            return True
        v = self.vix.get(day)
        if v is None:
            self._skip("no India VIX close for the day")
            return False
        if (f.min and v < f.min) or (f.max and v > f.max):
            self._skip("India VIX outside the band")
            return False
        return True

    def entries(self) -> dict[str, str | None]:
        names = [d.day for d in self.days]
        if self.entry.mode == "signal":
            ent = {}
            for a, _ in self.signal:
                i = names.index(a) if a in names else None
                if i is not None and 0 <= i + self.entry_shift < len(names):
                    ent[names[i + self.entry_shift]] = None
            return ent
        if self.entry.mode == "weekday":
            base = entry_days(names, "weekday", weekday=self.entry.weekday)
            if not self.entry_shift:
                return base
            idx = {d: i for i, d in enumerate(names)}
            return {names[idx[d] + self.entry_shift]: None for d in base if 0 <= idx[d] + self.entry_shift < len(names)}
        exps = expiries_of(self.days)
        monthly = monthly_expiries(exps)
        anchors = [e for e in exps if (e in monthly if self.s.expiry == "month" else True)]
        return entry_days(names, "dte", dte=max(1, self.entry.dte + self.entry_shift), anchors=anchors)

    def go(self) -> dict:
        """The run: {"equity": the account's value at each day's close, "trades": closed trades, "open": the trade still
        open at the end (valued at the last close) or None, "paths": each trade's day-by-day changes in account value}."""
        s = self.s
        ent = self.entries()
        exits_signal = {b for _, b in self.signal if b}
        eq, realized, trades, paths, pos = [], 0.0, [], [], None
        for i, day in enumerate(self.days):
            if pos is not None and day.day > pos["entry_t"]:
                pos["held"] += 1
                done, why, settle = self._check_exit(pos, day, exits_signal)
                if done:
                    t = self._close(pos, day, why, settle)
                    realized += t["gross"] - t.pop("_exit_costs")      # the entry's charges came off on the entry day
                    end = self.cap + realized
                    paths.append(np.diff(np.asarray([pos["_base"], *eq[pos["_i0"]:i], end], dtype=float)))
                    trades.append(t)
                    pos = None
            if pos is None and day.day in ent and i < len(self.days) - 1:
                anchor = ent[day.day]
                if self.entry.mode == "dte" and anchor:
                    expiry = anchor if s.expiry != "next" else next((e for e in day.expiries() if e > anchor), None)
                else:
                    expiry = pick_expiry(day, s.expiry)
                if not expiry:
                    self._skip("no expiry to trade")
                elif self._vix_ok(day.day):
                    legs, why = self._legs(day, expiry)
                    if legs is None:
                        self._skip(why)
                    else:
                        orders = [{"side": lg["side"], "qty": lg["qty"], "fill": lg["entry"]} for lg in legs]
                        cost = CH.orders_cost(orders, self.kind, self.brokerage, self._freeze(day.day))
                        e = day.exps[expiry]
                        pos = {"entry_t": day.day, "expiry": expiry, "legs": legs, "held": 0, "cost_in": cost,
                               "lot": int(e.get("lot") or 0), "lot_from": e.get("lot_from"), "atm": day.atm(expiry),
                               "fwd": day.forward(expiry), "_base": self.cap + realized, "_i0": i,
                               "premium": sum(-_sign(lg["side"]) * lg["entry"] * lg["qty"] for lg in legs)}
                        realized -= cost["total"]
            eq.append(self.cap + realized + (self._mtm(pos) if pos else 0.0))
        open_trade = None
        if pos is not None:
            open_trade = self._open_view(pos)
            paths.append(np.diff(np.asarray([pos["_base"], *eq[pos["_i0"]:]], dtype=float)))
        return {"equity": eq, "trades": trades, "open": open_trade, "paths": paths}

    def _freeze(self, day: str) -> int:
        from .data import freeze
        return freeze(self.s.underlying, day)

    def _mark(self, pos: dict, day: Day) -> None:
        for lg in pos["legs"]:
            px = day.price(pos["expiry"], lg["opt"], lg["strike"])
            if px:
                lg["last"] = px
            else:
                self.stale += 1

    def _mtm(self, pos: dict) -> float:
        """The open position's value at its last marks against what it was opened at (before charges, already paid)."""
        return sum(_sign(lg["side"]) * (lg["last"] - lg["entry"]) * lg["qty"] for lg in pos["legs"])

    def _check_exit(self, pos: dict, day: Day, exits_signal: set) -> tuple[bool, str, float | None]:
        moved = follow(pos["expiry"], day)
        if moved != pos["expiry"]:
            pos["moved_from"], pos["expiry"] = pos.get("moved_from") or pos["expiry"], moved
        if day.day >= pos["expiry"]:
            e = day.exps.get(pos["expiry"]) if day.day == pos["expiry"] else None
            settle = (e or {}).get("settle_under") or (e or {}).get("spot")
            if not settle:
                # no file kept for the expiry day itself: the underlying's close on the first day after it
                settle = next((x.get("spot") or eod.reference(x) for x in day.exps.values() if x.get("spot") or eod.reference(x)), None)
            return True, "Held to expiry: settled at the final settlement price", settle
        self._mark(pos, day)
        pnl = self._mtm(pos)
        r = self.s.risk
        prem = abs(pos["premium"])
        if r.stopType == "amount" and r.stop and pnl <= -r.stop:
            return True, f"Stop: down ₹{-pnl:,.0f} at the close (stop ₹{r.stop:,.0f})", None
        if r.stopType == "credit_pct" and r.stop and prem and pnl <= -prem * r.stop / 100:
            return True, f"Stop: down {(-pnl / prem * 100):.0f}% of the premium at the close (stop {r.stop:g}%)", None
        if r.tgtType == "amount" and r.tgt and pnl >= r.tgt:
            return True, f"Target: up ₹{pnl:,.0f} at the close (target ₹{r.tgt:,.0f})", None
        if r.tgtType == "credit_pct" and r.tgt and prem and pnl >= prem * r.tgt / 100:
            return True, f"Target: up {(pnl / prem * 100):.0f}% of the premium at the close (target {r.tgt:g}%)", None
        if self.hold and pos["held"] >= self.hold:
            return True, f"Held {self.hold} trading day{'s' if self.hold != 1 else ''}", None
        if day.day in exits_signal:
            return True, "Your rules closed their trade", None
        return False, "", None

    def _close(self, pos: dict, day: Day, why: str, settle: float | None) -> dict:
        orders, stt_ex = [], 0.0
        for lg in pos["legs"]:
            if settle is not None:
                k = lg["strike"]
                intrinsic = max(0.0, settle - k) if lg["opt"] == "CE" else max(0.0, k - settle)
                lg["exit"] = round(intrinsic, 2)
                if lg["side"] == "buy" and intrinsic > 0:
                    stt_ex += C.IN_OPTIONS_EXERCISE * intrinsic * lg["qty"]       # paid by the holder of an exercised option
            else:
                side = "buy" if lg["side"] == "sell" else "sell"
                lg["exit"] = self._fill(lg["last"], side)
                orders.append({"side": side, "qty": lg["qty"], "fill": lg["exit"]})
        cost_out = CH.orders_cost(orders, self.kind, self.brokerage, self._freeze(day.day)) if orders else \
            {"items": {"brokerage": 0.0, "stt": 0.0, "exchange": 0.0, "sebi": 0.0, "stamp": 0.0, "gst": 0.0}, "total": 0.0, "orders": 0}
        items = {k: pos["cost_in"]["items"][k] + cost_out["items"][k] for k in pos["cost_in"]["items"]}
        items["stt_exercise"] = stt_ex
        gross = sum(_sign(lg["side"]) * (lg["exit"] - lg["entry"]) * lg["qty"] for lg in pos["legs"])
        costs = pos["cost_in"]["total"] + cost_out["total"] + stt_ex
        # the exit's own charges come off the account on the exit day (the entry's were paid on the entry day)
        return {"entry_t": pos["entry_t"], "exit_t": day.day, "expiry": pos["expiry"], "held": pos["held"],
                "legs": [{k: lg[k] for k in ("side", "opt", "strike", "qty", "lots", "entry", "exit", "why")} for lg in pos["legs"]],
                "lot": pos["lot"], "lot_from": pos["lot_from"], "atm": pos["atm"], "forward": round(pos["fwd"], 2) if pos["fwd"] else None,
                "premium": round(pos["premium"], 2), "gross": round(gross, 2), "costs": round(costs, 2),
                "cost_items": {k: round(v, 2) for k, v in items.items()}, "pnl": gross - costs, "why": why,
                "settle": settle, "moved_from": pos.get("moved_from"), "move": _move(pos["fwd"], settle or day.forward(pos["expiry"])),
                "_exit_costs": cost_out["total"] + stt_ex}

    def _open_view(self, pos: dict) -> dict:
        pnl = self._mtm(pos)
        return {"entry_t": pos["entry_t"], "exit_t": None, "expiry": pos["expiry"], "held": pos["held"],
                "legs": [{k: lg[k] for k in ("side", "opt", "strike", "qty", "lots", "entry", "why")} | {"exit": lg["last"]} for lg in pos["legs"]],
                "lot": pos["lot"], "lot_from": pos["lot_from"], "atm": pos["atm"], "forward": round(pos["fwd"], 2) if pos["fwd"] else None,
                "move": _move(pos["fwd"], self.days[-1].forward(pos["expiry"])), "premium": round(pos["premium"], 2), "gross": round(pnl, 2),
                "costs": round(pos["cost_in"]["total"], 2), "pnl": pnl - pos["cost_in"]["total"],
                "why": "Still open: valued at the last close"}


# ---------- the backtest and its checks ----------
def load(name: str, start: str, end: str, trading_days: list[str]) -> list[Day]:
    """The kept days of the period as Days, in order (the exchange's own days: a day without a file is left out)."""
    kept = eod.kept_days(name, trading_days)
    ex = eod.exchange_of(name)
    return [Day(d, kept[d], name, ex) for d in sorted(kept) if start <= d <= end and kept[d]]


def _ret(eq: list[float], cap: float) -> float:
    return (eq[-1] / cap - 1) * 100 if eq and cap else 0.0


def _worst_fall(eq: list[float]) -> float:
    peak, worst = -math.inf, 0.0
    for v in eq:
        peak = max(peak, v)
        if peak > 0:
            worst = max(worst, (peak - v) / peak * 100)
    return worst


def _nearby(days, req, vix, signal, base_ret: float, traded: bool) -> dict:
    """Nearby settings: the same structure with every leg's strike up to two steps nearer or further out of the money
    (columns), entered up to two trading days earlier or later (rows; a notebook's signal has one row)."""
    s, e = req.strategy, req.entry
    if e.mode == "dte":
        rows = [d for d in (e.dte + x for x in (2, 1, 0, -1, -2)) if d >= 1]
        shifts = [r - e.dte for r in rows]
        row_label = "Trading days before expiry"
    elif e.mode == "weekday":
        rows, shifts, row_label = list(SHIFTS), list(SHIFTS), "Entry days from yours (− earlier)"
    else:
        rows, shifts, row_label = [0], [0], None
    cols = list(SHIFTS)
    grid, profitable, total, yours = [], 0, 0, [0, 0]
    for ri, sh in enumerate(shifts):
        row = []
        for ci, ks in enumerate(cols):
            if ks == 0 and sh == 0:
                r = base_ret
                yours = [ri, ci]
            else:
                r = _ret(Run(days, s, e, req.exit.hold, req.slip, vix, signal, strike_shift=ks, entry_shift=sh).go()["equity"],
                         float(s.sizing.capital))
            row.append(round(r, 2))
            profitable += r > 0
            total += 1
        grid.append(row)
    share = profitable / total if total else 0
    status = "pass" if share >= 0.6 else "warn" if share >= 0.4 else "fail"
    detail = {"pass": f"{profitable} of {total} settings near yours made money too.",
              "warn": f"{profitable} of {total} settings near yours made money: the result changes a lot with the exact strikes and days.",
              "fail": f"{profitable} of {total} settings near yours made money; most lost money."}[status]
    if not traded:
        status = "skip"
        detail = (f"Your settings made no trades in this period, so there is no result of yours to compare. "
                  f"{profitable} of {total} settings near yours made money.")
    return {"id": "nearby", "title": "Nearby settings", "status": status, "detail": detail,
            "data": {"grid": grid, "cols": cols, "rows": rows if row_label else [], "col_label": "Strikes further out of the money",
                     "row_label": row_label, "yours": yours, "profitable": profitable, "total": total}}


SUGGEST = {
    "longer": {"action": "longer_period", "text": "Test a longer period for more trades"},
    "strikes": {"action": "other_strikes", "text": "Try strikes further from the money"},
    "exit": {"action": "add_stop", "text": "Add a stop or a target on the combined premium"},
    "other": {"action": "other_instrument", "text": "Test the same structure on another underlying"},
    "note": {"action": "note", "text": "Write a lab note about what you learned"},
}


def suggestions(verdict: str, req) -> list[dict]:
    """What to try next, as plain options: never a recommendation to trade."""
    out = []
    r = req.strategy.risk
    if verdict in ("not_enough", "mixed"):
        out.append(SUGGEST["longer"])
    if verdict in ("luck", "mixed", "no_edge"):
        out.append(SUGGEST["strikes"])
        if r.stopType == "none" and r.tgtType == "none":
            out.append(SUGGEST["exit"])
    out.append(SUGGEST["other"])
    out.append(SUGGEST["note"])
    return out[:4]


COST_LABELS = {"brokerage": "Brokerage", "stt": "STT", "stt_exercise": "STT on exercise", "exchange": "Exchange charges",
               "sebi": "SEBI fee", "stamp": "Stamp duty", "gst": "GST"}


def lots_note(trades: list[dict], name: str) -> str | None:
    """Which lot each trade was sized on: its own contract's, so a test across a change of lot (an exchange revises them at a series
    boundary) says from which entry the new one counts."""
    runs: list[tuple[str, int]] = []
    for t in sorted(trades, key=lambda t: t["entry_t"]):
        if t.get("lot") and (not runs or runs[-1][1] != t["lot"]):
            runs.append((t["entry_t"], t["lot"]))
    if not runs:
        return None
    say = lambda d: f"{date.fromisoformat(d[:10]):%-d %b %Y}"      # noqa: E731
    first, rest = runs[0], runs[1:4]
    more = "".join(f", then {n:,} from the trade of {say(d)}" for d, n in rest)
    return f"Each trade uses its own contract's lot from the exchange's file: {first[1]:,} {name}{more or ' in every trade'}."


def builder_note(s) -> str:
    """What the Options builder holds that this test leaves out, said with the result (Release 226: a 09:30 to 15:15 spread was tested from a
    day's close to expiry, and nothing said so). The builder's paper trades live inside one day; this test holds for days."""
    t, r = s.timing, s.risk
    more = [w for on, w in ((r.trailAfter and r.trailBy, "the trailing exit"), (r.legStopPct and any(x.side == "sell" for x in s.legs), "the sold-leg stop"),
                            (r.dailyLoss, "the daily loss cap"), (s.recenter.enabled, "re-centring")) if on]
    return (f"The builder's times ({t.entry} to {t.squareoff} IST) aren't used: each trade enters at a day's close and is held until its expiry, "
            "or an earlier exit you set." + (f" Not used either: {', '.join(more)}." if more else ""))


def summarize(req, days: list[Day], out: dict, vix=None, signal=None, run: Run | None = None, checks: bool = True) -> dict:
    """The page's result from a run: the numbers, the curve, each trade and expiry cycle, the charges and the verdict."""
    s = req.strategy
    cap = float(s.sizing.capital)
    eq, trades, open_t = out["equity"], out["trades"], out["open"]
    every = [*trades, *([open_t] if open_t else [])]
    ret = _ret(eq, cap)
    pnls = [t["pnl"] for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    names = [d.day for d in days]
    split = int(len(days) * 0.7) if days else 0
    split_day = names[split] if days and split < len(names) else (names[-1] if names else None)
    stats = {"n": len(trades), "open": 1 if open_t else 0, "ret": round(ret, 4), "net": round(eq[-1] - cap, 2) if eq else 0.0,
             "gross": round(sum(t["gross"] for t in every), 2), "costs": round(sum(t["costs"] for t in every), 2),
             "win": round(len(wins) / len(pnls) * 100, 2) if pnls else 0.0,
             "pf": round(sum(wins) / -sum(losses), 4) if losses and sum(losses) < 0 else None,
             "avg": round(sum(pnls) / len(pnls), 2) if pnls else 0.0,
             "best": round(max(pnls), 2) if pnls else None, "worst": round(min(pnls), 2) if pnls else None,
             "mdd": round(_worst_fall(eq), 4), "avg_held": round(sum(t["held"] for t in trades) / len(trades), 2) if trades else None,
             "untraded_fills": run.untraded if run else 0, "stale_marks": run.stale if run else 0}
    cost_items: dict[str, float] = {}
    for t in trades:
        for k, v in (t.get("cost_items") or {}).items():
            cost_items[k] = cost_items.get(k, 0.0) + v
    costs = [{"key": k, "label": COST_LABELS.get(k, k), "amount": round(v, 2)} for k, v in cost_items.items() if v > 0.0049]
    cycles: dict[str, dict] = {}
    for t in every:
        c = cycles.setdefault(t["expiry"], {"expiry": t["expiry"], "trades": 0, "premium": 0.0, "gross": 0.0, "costs": 0.0,
                                             "pnl": 0.0, "open": False, "first": t["entry_t"], "last": t["exit_t"]})
        c["trades"] += 1
        for k in ("premium", "gross", "costs", "pnl"):
            c[k] = round(c[k] + t[k], 2)
        c["open"] = c["open"] or t["exit_t"] is None
        c["last"] = t["exit_t"] or c["last"]
    result = {"underlying": s.underlying, "exchange": s.exchange, "capital": cap,
              "range": {"from": names[0] if names else req.start, "to": names[-1] if names else req.end, "days": len(days)},
              "stats": stats, "series": {"t": names, "equity": [round(v, 2) for v in eq], "split": split},
              "trades": [{k: v for k, v in t.items() if not k.startswith("_")} | {"pnl": round(t["pnl"], 2),
                          "part": "built" if split_day and t["entry_t"] < split_day else "unseen"} for t in every],
              "cycles": sorted(cycles.values(), key=lambda c: c["expiry"]), "costs": costs,
              "skips": dict(run.skips) if run else {}, "eod": EOD_NOTE, "source": eod.SOURCE_NAME}
    notes = [EOD_NOTE, "Charges are the Options builder's at today's rates, with STT on exercise for bought options settled in "
             "the money. Margin isn't modelled: the P&L is in rupees and returns are a share of the capital set."]
    notes.insert(1, builder_note(s))
    if SR.needs_model(s.legs):
        notes.append(DELTA_NOTE)
    if lots := lots_note(every, s.underlying):
        notes.append(lots)
    if any(t.get("lot_from") == "oi" for t in every):
        notes.append("Before 8 Jul 2024 the exchange's file doesn't state lot sizes: they are read off open interest, which is "
                     "always a whole number of lots.")
    if stats["untraded_fills"]:
        notes.append(f"{stats['untraded_fills']} leg fill{'s were' if stats['untraded_fills'] != 1 else ' was'} at the close of a "
                     "contract that didn't trade that day: the exchange's close for it is its settlement price.")
    result["notes"] = notes
    if not checks:
        return result
    built = [bool(split_day and t["entry_t"] < split_day) for t in every]
    spans = [bool(split_day and t["entry_t"] < split_day and (t["exit_t"] or names[-1]) >= split_day) for t in every]
    yr = lambda d: d[:4] if d else ""      # noqa: E731
    check_list = [
        V.unseen_check(trades, [open_t] if open_t else [], cap, built, spans,
                       (yr(names[0] if names else None), yr(split_day), yr(split_day), yr(names[-1] if names else None)), split, "It"),
        _nearby(days, req, vix, signal, ret, bool(every)),
        V.check_shuffle(trades, cap, paths=out["paths"]),
        V.check_sample(len(trades)),
    ]
    years = (date.fromisoformat(names[-1]) - date.fromisoformat(names[0])).days / 365.25 if len(names) > 1 else None
    shim = SimpleNamespace(side="long", entry=[], tf="1d")
    v = V.decide(check_list, len(trades), ret, shim, len(days), eod.MAX_DAYS, None, open_n=stats["open"], years=years or None)
    v["suggestions"] = suggestions(v["verdict"], req)
    result["verdict"] = v
    return result


def run_backtest(req, days: list[Day], vix: dict | None = None, signal: list[tuple[str, str | None]] | None = None,
                 checks: bool = True) -> dict:
    """The whole backtest of a request on its kept days: the run, its numbers and its four checks."""
    r = Run(days, req.strategy, req.entry, req.exit.hold, req.slip, vix, signal)
    out = r.go()
    return summarize(req, days, out, vix, signal, r, checks)


def signal_days(bars: list[dict], rules, start: str) -> list[tuple[str, str | None]]:
    """When a notebook's rules, run on the underlying's daily candles, open and close their trades from `start` on:
    [(the day a trade opened, the day it closed or None)]. The rules engine fills at the next candle's open; the
    structure is opened at that day's close."""
    from ..engine.core import simulate
    i0 = next((i for i, b in enumerate(bars) if str(b["t"])[:10] >= start), None)
    if i0 is None or not rules.entry:
        return []
    eng, _ = simulate(bars, rules, max(0, i0 - 1))
    out = [(str(t["entry_t"])[:10], str(t["exit_t"])[:10] if t.get("exit_t") else None) for t in eng.trades]
    if eng.qty > 0 and eng.entry_t:
        out.append((str(eng.entry_t)[:10], None))
    return out
