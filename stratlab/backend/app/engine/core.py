"""Rule evaluation, the trading engine and backtest statistics.
The same Engine drives backtests and live paper trading."""
import math
from datetime import datetime
import numpy as np
import pandas as pd
from . import costs as C
from . import hold as hold_math
from .indicators import compute_full, ref_name, OSCILLATORS

OP_NAME = {"xa": "crosses above", "xb": "crosses below", "gt": "is above", "lt": "is below", "eq": "is"}


class Ctx:
    def __init__(self, bars: list[dict], intraday: bool, base_min: float | None = None):
        """`base_min`: the candles' length in minutes, for when the final candle closes a higher timeframe's candle
        (read from the candles when not given)."""
        df = pd.DataFrame(bars)
        try:
            df["t"] = pd.to_datetime(df["t"])
        except (ValueError, TypeError):
            # markets with daylight saving mix two UTC offsets; the engine only needs each
            # bar's local date and time (days for VWAP, months for period returns)
            df["t"] = pd.to_datetime(df["t"].astype(str).str.slice(0, 19))
        for col in "ohlcv":
            if col not in df:
                df[col] = 0.0
            df[col] = df[col].astype(float)
        self.df, self.intraday, self.base_min, self._cache = df, intraday, base_min, {}

    def series(self, ref) -> np.ndarray:
        key = (ref.t, ref.p, ref.m, getattr(ref, "ago", None), getattr(ref, "k", None), getattr(ref, "tf", None))
        if key not in self._cache:
            self._cache[key] = compute_full(ref, self.df, self.intraday, self.base_min).to_numpy(dtype=float)
        return self._cache[key]

    def val(self, ref, i: int):
        if ref.t == "num":
            return ref.v
        if i < 0:
            return None
        x = self.series(ref)[i]
        return None if math.isnan(x) else float(x)


def eval_cond(ctx: Ctx, c, i: int) -> bool:
    L, R = ctx.val(c.l, i), ctx.val(c.r, i)
    if L is None or R is None:
        return False
    if c.op == "gt":
        return L > R
    if c.op == "lt":
        return L < R
    if c.op == "eq":
        return abs(L - R) < 1e-9
    Lp, Rp = ctx.val(c.l, i - 1), ctx.val(c.r, i - 1)
    if Lp is None or Rp is None:
        return False
    return (Lp <= Rp and L > R) if c.op == "xa" else (Lp >= Rp and L < R)


def cond_text(c) -> str:
    return f"{ref_name(c.l)} {OP_NAME[c.op]} {ref_name(c.r)}"


TF_MIN = {"5m": 5, "15m": 15, "1h": 60, "1d": 1440}


def _minutes(hhmm: str) -> int | None:
    if not hhmm:
        return None
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def bar_clock(t: str, tf_min: int, close_min: int | None = None) -> tuple[str, int]:
    """The candle's trading date and the minute of the day it closes at, in the exchange's local time. A candle that runs
    past the session's close (`close_min`) closes with it: India's last hour candle, 15:15 to 15:30, closes at 15:30."""
    s = str(t)
    if len(s) < 16:
        return s[:10], 0
    start = int(s[11:13]) * 60 + int(s[14:16])
    end = start + tf_min
    return s[:10], close_min if close_min is not None and start < close_min < end else end


# the cash and F&O session's close in India (15:30), for the cost models of NSE and BSE stocks, futures and options
INDIA_CLOSE = 15 * 60 + 30
INDIA_SESSION = ("in_eq", "in_etf", "in_eq_mis", "in_fut", "in_opt", "in_bse_opt")


class Engine:
    """Trades one position at a time, long or short (or either, when a strategy trades both ways), with stops,
    targets, trailing stops, time exits and optional intraday session rules."""

    def __init__(self, strategy, lot: float = 1, state: dict | None = None, cost_kind: str = "flat"):
        # `lot` is the quantity step: 1 share, an F&O lot of 65, or 0.0001 of a coin
        self.s, self.r = strategy, strategy.risk
        side = getattr(strategy, "side", "long")
        self.sides = [1, -1] if side == "both" else [-1] if side == "short" else [1]
        self.dir = self.sides[0]
        self.qty_step = float(lot) if lot and lot > 0 else 1.0
        self.sess = getattr(strategy, "session", None)
        self.tf_min = TF_MIN.get(strategy.tf, 1440)
        self.intraday = self.tf_min < 1440 and self.sess is not None
        sess = self.sess
        self.t_start = _minutes(sess.start) if sess else None
        self.t_end = _minutes(sess.end) if sess else None
        self.t_sq = _minutes(sess.squareoff) if sess and self.intraday else None
        product = getattr(strategy, "product", "auto")
        if cost_kind == "in_eq" and (product == "intraday" or (product == "auto" and self.t_sq is not None)):
            cost_kind = "in_eq_mis"
        self.kind = cost_kind
        self.close_min = INDIA_CLOSE if cost_kind in INDIA_SESSION and self.tf_min < 1440 else None
        self.cash = self.r.capital
        self.emptied_on: str | None = None     # the day the account hit zero: nothing opens after it (R13S-001)
        self.dp_day: str | None = None         # the last day a delivery sale paid the depository charge (RC3T-002)
        self.qty, self.entry, self.sl, self.tg = 0, 0.0, 0.0, math.inf
        self.init_sl, self.best, self.held = 0.0, 0.0, 0
        self.entry_t = None
        self.entry_cost = 0.0
        self.trades: list[dict] = []
        # running totals over every closed trade: the saved list keeps only the last 500
        self.realised_total, self.trade_count, self.win_count = 0.0, 0, 0
        self.events: list[dict] = []
        self.cost_items: dict[str, float] = {}
        self.skipped_size = 0
        # the trading day, for session limits
        self.day, self.day_trades, self.day_pnl, self.cool, self.halted = None, 0, 0.0, 0, False
        # the open position's mark at the day's start (the previous close) when it was opened on an earlier day: the
        # daily loss cap counts the day's loss from there, not from the entry
        self.day_mark = None
        self.gate = None          # a portfolio can veto new trades (no free slot, daily cap hit)
        self.veto = None          # live only: checked once the entry rules hold (a wide spread, too cheap to trade)
        self.funds = None         # a group's shared pot: () -> (account value, cash free for a new position)
        self.slots = None         # a group's most positions at once: each is held to that share of the pot (R38-003)
        self.cash_short = False   # the open position was cut to the pot's free cash, below its planned size
        self.day_close = None     # live only: (date) -> the minute that day's session closes (an early close), or None
        self.sq = self.t_sq       # the current day's square-off minute
        # a backtest fills a rule's signal at the next candle's open; live sets this off and fills at the latest price
        self.next_open = True
        self.pend_entry, self.pend_exit = None, False
        self.early_t = None       # live only: the candle (its t) an early entry filled inside; its stop, target and trail wait for the next one
        if state:
            self.load(state)

    # --- persistence for live sessions ---
    def dump(self) -> dict:
        return {"cash": self.cash, "qty": self.qty, "entry": self.entry, "sl": self.sl,
                "tg": None if math.isinf(self.tg) else self.tg, "entry_t": self.entry_t,
                "entry_cost": self.entry_cost, "cost_items": self.cost_items,
                "init_sl": self.init_sl, "best": self.best, "held": self.held, "dir": self.dir,
                "day": self.day, "day_trades": self.day_trades, "day_pnl": self.day_pnl, "cool": self.cool,
                "halted": self.halted, "emptied_on": self.emptied_on, "trades": self.trades[-500:], "events": self.events[-1000:],
                "dp_day": self.dp_day,
                "totals": {"realised": self.realised_total, "count": self.trade_count, "wins": self.win_count},
                **({"early_t": self.early_t} if self.early_t else {}), **({"day_mark": self.day_mark} if self.day_mark is not None else {})}

    def load(self, st: dict):
        self.cash, self.qty, self.entry, self.sl = st["cash"], st["qty"], st["entry"], st["sl"]
        self.tg = math.inf if st.get("tg") is None else st["tg"]
        self.entry_t = st.get("entry_t")
        self.entry_cost = st.get("entry_cost", 0.0)
        self.cost_items = st.get("cost_items", {})
        self.init_sl = st.get("init_sl", self.sl)
        self.best = st.get("best", self.entry)
        self.held = st.get("held", 0)
        self.dir = st.get("dir", self.dir)
        self.day, self.day_trades = st.get("day"), st.get("day_trades", 0)
        self.day_pnl, self.cool, self.halted = st.get("day_pnl", 0.0), st.get("cool", 0), st.get("halted", False)
        self.trades, self.events = st.get("trades", []), st.get("events", [])
        self.realised_total, self.trade_count, self.win_count = saved_totals(st)
        self.emptied_on = st.get("emptied_on")
        self.dp_day = st.get("dp_day")
        self.early_t = st.get("early_t")
        self.day_mark = st.get("day_mark")

    def _pay(self, side: str, qty: float, px: float) -> float:
        items = C.order_costs(self.kind, side, qty, px, self.r.brokerage)
        for k, v in items.items():
            self.cost_items[k] = self.cost_items.get(k, 0.0) + v
        return C.total(items)

    def dp_for(self, day: str | None) -> float:
        """The depository charge a sale of a long position on `day` pays: Indian shares sold from a demat account pay it
        once for each stock a day, whatever the number of sales (journal.py already counts it); none on intraday, futures,
        options or a short sale (RC3T-002: a delivery backtest's sales paid STT and fees but not this one)."""
        return C.dp_charge() if self.kind in C.DP_KINDS and self.dir == 1 and not (day is not None and self.dp_day == day) else 0.0

    def _slip(self, q: float, fill: float, px: float):
        """Slippage is in the fill price, not a charge; it's counted here so the cost breakdown can show it."""
        if q and fill != px:
            self.cost_items["slippage"] = self.cost_items.get("slippage", 0.0) + abs(fill - px) * q

    def equity(self, px: float) -> float:
        return self.cash + self.dir * self.qty * px

    def _rules(self, d: int, exit: bool) -> list:
        """Entry or exit rules for a direction. A one-way strategy keeps its rules in entry/exit."""
        s = self.s
        if d == -1 and len(self.sides) == 2:
            return s.shortExit if exit else s.shortEntry
        return s.exit if exit else s.entry

    def _hit(self, conds: list, ctx: Ctx, i: int) -> bool:
        if not conds:
            return False
        join = self.s.entryJoin
        if join == "score":
            got = sum((c.w or 1) for c in conds if eval_cond(ctx, c, i))
            need = self.s.minScore or sum((c.w or 1) for c in conds)
            return got >= need
        checks = (eval_cond(ctx, c, i) for c in conds)
        return any(checks) if join == "any" else all(checks)

    def _stop_distance(self, bars: list[dict], ctx: Ctx, i: int, px: float, d: int) -> float:
        """How far the stop sits from the entry price, in price points (0 = no stop)."""
        r = self.r
        if r.sl <= 0:
            return px * r.trail / 100 if r.trail > 0 else 0.0
        if r.stopType == "points":
            return r.sl
        if r.stopType == "atr":
            from ..models import Ref
            a = ctx.val(Ref(t="atr", p=14), i)
            return r.sl * a if a else px * 0.01
        if r.stopType == "swing":
            n = max(1, int(r.sl))
            window = bars[max(0, i - n + 1): i + 1]
            level = min(b["l"] for b in window) if d == 1 else max(b["h"] for b in window)
            return max(d * (px - level), px * 0.0005)   # at least 0.05%, so a flat candle can't mean no risk
        return px * r.sl / 100

    def _exit_price(self, b: dict) -> tuple[float | None, str]:
        """Where an open trade closes on this candle, checked in order: stop, target, time."""
        r, long = self.r, self.dir == 1
        stop_on = r.sl > 0 or r.trail > 0
        trailed = r.trail > 0 and self.sl != self.init_sl
        if stop_on and self.sl > 0 and (b["l"] <= self.sl if long else b["h"] >= self.sl):
            px = min(b["o"], self.sl) if long else max(b["o"], self.sl)
            return px, "Trailing stop" if trailed else "Stop loss"
        if not math.isinf(self.tg) and (b["h"] >= self.tg if long else b["l"] <= self.tg):
            return (max(b["o"], self.tg) if long else min(b["o"], self.tg)), "Target"
        if r.maxBars and self.held >= r.maxBars:
            return b["c"], "Time exit"
        return None, ""

    def _close(self, b: dict, px: float, why: str, at_open: bool = False) -> dict:
        d = self.dir
        close_side = "sell" if d == 1 else "buy"
        fill = px * (1 - self.r.slippage / 100 * d)      # selling a long fills lower, buying back a short fills higher
        self._slip(self.qty, fill, px)
        px = fill
        exit_cost = self._pay(close_side, self.qty, px)
        dp = self.dp_for(self.day)
        if dp:
            self.dp_day = self.day
            self.cost_items["dp"] = self.cost_items.get("dp", 0.0) + dp
            exit_cost += dp
        trade_costs = self.entry_cost + exit_cost
        pnl = d * self.qty * (px - self.entry) - trade_costs
        # the day's part of it: from the previous close for a position carried in from an earlier day
        today = pnl if self.day_mark is None else d * self.qty * (px - self.day_mark) - exit_cost
        self.cash += d * self.qty * px - exit_cost
        self.trades.append({"entry_t": self.entry_t, "exit_t": b["t"], "entry": self.entry, "exit": px,
                            "qty": self.qty, "pnl": pnl, "costs": trade_costs, "side": "short" if d == -1 else "long",
                            "ret": pnl / (self.qty * self.entry) * 100 if self.qty and self.entry else 0.0, "why": why,
                            **({"cash_short": True} if self.cash_short else {}),
                            "at_open": at_open})
        self.realised_total += pnl
        self.trade_count += 1
        self.win_count += pnl > 0
        ev = {"t": b["t"], "side": close_side, "px": px, "qty": self.qty, "why": why, "pnl": pnl}
        self.events.append(ev)
        self.qty, self.pend_exit, self.day_mark = 0, False, None
        self.day_pnl += today
        self.cool = self.sess.cooldown if self.sess else 0
        if self._loss_cap() and self.day_pnl <= -self._loss_cap():
            self.halted = True
        return ev

    def check_empty(self, b: dict, new: list[dict]) -> None:
        """An account can't lose more than it has: when its value reaches zero (a leveraged or short position that moved
        too far), the position is closed at the candle's close, the loss is held to what the account had, and nothing
        opens afterwards (R13S-001: a long-only run showed -352.6%)."""
        if self.emptied_on:
            return
        if self.qty > 0 and self.equity(b["c"]) <= 0:
            new.append(self._close(b, b["c"], "Account emptied"))
        if self.qty == 0 and self.cash <= 0:
            self.emptied_on = str(b["t"])[:10]
            if self.cash < 0:
                back = write_off(self.trades, -self.cash)
                self.cash += back
                self.realised_total += back
            self.cash = max(self.cash, 0.0)

    def _loss_cap(self) -> float:
        return self.r.capital * self.sess.dailyLossPct / 100 if self.sess and self.sess.dailyLossPct else 0.0

    def day_open_pnl(self, px: float) -> float:
        """The open position's P&L today at `px`: from the previous close when it was opened on an earlier day, else from
        its entry, entry charges included (a loss carried in from yesterday is not today's loss)."""
        if self.qty <= 0:
            return 0.0
        if self.day_mark is not None:
            return self.dir * self.qty * (px - self.day_mark)
        return self.dir * self.qty * (px - self.entry) - self.entry_cost

    def open_exit(self, b: dict) -> bool:
        """Whether the open trade certainly closes at this candle's open (the checks step() makes before the candle trades)."""
        if self.qty <= 0 or self.emptied_on:
            return False
        if self.pend_exit:
            return True
        px, why = self._exit_price(b)
        if px is None:
            return self.t_sq is not None and str(self.entry_t)[:10] != bar_clock(b["t"], self.tf_min, self.close_min)[0]
        return px == b["o"] and why != "Time exit"

    def step(self, bars: list[dict], ctx: Ctx, i: int) -> list[dict]:
        b, r = bars[i], self.r
        if self.emptied_on:
            return []
        date, closes_at = bar_clock(b["t"], self.tf_min, self.close_min)
        if date != self.day:
            self.day, self.day_trades, self.day_pnl, self.halted = date, 0, 0.0, False
            self.day_mark = bars[i - 1]["c"] if self.qty > 0 and i > 0 else None
        self.sq = self._squareoff(date)
        new = []
        if self.pend_entry is not None:
            ev = self._fill_entry(bars, ctx, i, date, closes_at)
            if ev:
                new.append(ev)
        # an early entry filled inside this candle: its high and low are mostly from before the fill, so they
        # can't hit the stop or target or move the trail (all judged from the next candle)
        early = self.early_t is not None and self.early_t == b["t"]
        self.early_t = None
        if self.qty > 0:
            self.held += 1
            d = self.dir
            # an exit rule seen on the last candle's close fills at this candle's open
            at_open = self.pend_exit
            px, why = (b["o"], "Exit rule") if at_open else (None, "") if early else self._exit_price(b)
            now = bool(at_open) or (px is not None and px == b["o"] and why != "Time exit")      # filled at the open
            if px is None and self.t_sq is not None:
                if str(self.entry_t)[:10] != date:          # a gap in the data: close at this candle's open
                    px, why, now = b["o"], "Square-off", True
                elif closes_at >= self.sq:
                    px, why = b["c"], "Square-off"
            if px is None and self._hit_exit(ctx, i):
                if self.next_open:
                    self.pend_exit = True
                else:
                    px, why = b["c"], "Exit rule"
            cap = self._loss_cap()
            if px is None and cap and self.day_pnl + self.day_open_pnl(b["c"]) <= -cap:
                px, why = b["c"], "Daily loss cap"
            if px is None:
                if r.trail > 0 and not early:
                    # ratchet the trailing stop with the best price so far; it applies from the next candle
                    t = r.trail / 100
                    if d == 1:
                        self.best = max(self.best, b["h"])
                        self.sl = max(self.sl, self.best * (1 - t))
                    else:
                        self.best = min(self.best, b["l"])
                        self.sl = min(self.sl, self.best * (1 + t)) if self.sl > 0 else self.best * (1 + t)
                self.check_empty(b, new)
                return new
            new.append(self._close(b, px, why, at_open=now))
            self.check_empty(b, new)
            if not at_open or self.emptied_on:
                return new
            # closed at the open: this candle's close can signal the next entry
        if self.cool > 0:
            self.cool -= 1
            return new
        return self._try_enter(bars, ctx, i, closes_at)

    def _try_enter(self, bars: list[dict], ctx: Ctx, i: int, closes_at: int) -> list[dict]:
        if self.intraday and not self._may_enter(closes_at):
            return []
        if self.gate is not None and not self.gate():
            return []
        slip, brok = self.r.slippage / 100, self.r.brokerage
        for d in self.sides:
            if not self._hit(self._rules(d, exit=False), ctx, i):
                continue
            if self.veto is not None and self.veto():
                return []
            if self.next_open:
                self.pend_entry = (d, i, bar_clock(bars[i]["t"], self.tf_min)[0], closes_at)
                return []
            ev = self._open(bars, ctx, i, d, slip, brok)
            return [ev] if ev else []
        return []

    def _fill_entry(self, bars: list[dict], ctx: Ctx, i: int, date: str, closes_at: int) -> dict | None:
        """Fill the entry signalled on the last candle's close at this candle's open, the moment that candle closed, on the
        same day. The session's start and end are judged at the signal candle's close, as live trading enters then (a
        signal on the candle closing at the session's end still fills; R3I: the backtest's last entry was one candle
        early); a candle that closes at the square-off doesn't open a trade it would close at once."""
        d, sig, sig_day, sig_close = self.pend_entry
        self.pend_entry = None
        if self.intraday and (date != sig_day or not self._may_enter(sig_close) or (self.sq is not None and closes_at >= self.sq)):
            return None
        if self.gate is not None and not self.gate(at_open=True):
            return None
        return self._open(bars, ctx, sig, d, self.r.slippage / 100, self.r.brokerage, at=i)

    def enter_now(self, bars: list[dict], ctx: Ctx, i: int) -> list[dict]:
        """Live only: check the entry rules on the candle that is still forming (its close is the latest
        price) and enter at once if they hold. Exits still wait for the candle to close, as in a backtest."""
        if self.qty > 0 or self.cool > 0:
            return []
        date, closes_at = bar_clock(bars[i]["t"], self.tf_min, self.close_min)
        self.roll_day(date)
        self.sq = self._squareoff(date)
        new = self._try_enter(bars, ctx, i, closes_at)
        if new and self.qty > 0:
            self.early_t = bars[i]["t"]
        return new

    def roll_day(self, t: str, mark: float | None = None) -> None:
        """Start the trading day of `t` (a candle's or an order's stamp, in the market's zone) when it is a new one, as a
        candle of that day would. `mark` is the previous close, the day mark of a position carried in from an earlier day."""
        date = bar_clock(t, self.tf_min, self.close_min)[0]
        if date != self.day:
            self.day, self.day_trades, self.day_pnl, self.halted = date, 0, 0.0, False
            self.day_mark = mark if self.qty > 0 else None

    # --- paper orders placed by hand (the AI assistant's paper tools), live only ---
    def manual_cost(self, side: str, q: float, px: float) -> float:
        """What opening `q` at `px` takes from cash: the fill after slippage plus the order's charges."""
        d = 1 if side == "buy" else -1
        fill = px * (1 + self.r.slippage / 100 * d)
        return q * fill + C.total(C.order_costs(self.kind, side, q, fill, self.r.brokerage))

    def open_manual(self, t: str, px: float, d: int, q: float, why: str) -> dict:
        """Open a position of `q` at the latest price `px`, with the same slippage and charges as a rule's entry. No
        stop or target is set; the strategy's exit rules, time exit and square-off still apply from the next candle."""
        # a position opened by hand on a new day, before that day's first candle: the day starts now, so the day's P&L
        # counts from this entry and not from yesterday's close
        self.roll_day(t)
        open_side = "buy" if d == 1 else "sell"
        fill = px * (1 + self.r.slippage / 100 * d)
        self._slip(q, fill, px)
        px = fill
        self.dir = d
        self.entry_cost = self._pay(open_side, q, px)
        self.cash -= d * q * px + self.entry_cost
        self.qty, self.entry, self.entry_t, self.held, self.best, self.day_mark = q, px, t, 0, px, None
        self.sl = self.init_sl = 0.0
        self.tg = math.inf
        self.day_trades += 1
        ev = {"t": t, "side": open_side, "px": px, "qty": q, "why": why}
        self.events.append(ev)
        return ev

    def close_manual(self, t: str, px: float, why: str, mark: float | None = None) -> dict:
        """Close the open position at the latest price `px`, as an exit rule would. On a new day, before its first candle,
        the day starts first, so the close counts in today's P&L (from `mark`, the previous close, for a carried position)."""
        self.roll_day(t, mark)
        return self._close({"t": t}, px, why)

    def _hit_exit(self, ctx: Ctx, i: int) -> bool:
        return any(eval_cond(ctx, c, i) for c in self._rules(self.dir, exit=True))

    def _may_enter(self, closes_at: int) -> bool:
        s = self.sess
        if self.halted or (s.maxTradesDay and self.day_trades >= s.maxTradesDay):
            return False
        if self.t_start is not None and closes_at < self.t_start:
            return False
        if self.t_end is not None and closes_at > self.t_end:
            return False
        return not (self.sq is not None and closes_at >= self.sq)

    def _squareoff(self, date: str) -> int | None:
        """The strategy's square-off, or the day's close when the session ends earlier (a half day)."""
        close = self.day_close(date) if self.t_sq is not None and self.day_close is not None else None
        return self.t_sq if close is None else min(self.t_sq, close)

    def _open(self, bars: list[dict], ctx: Ctx, i: int, d: int, slip: float, brok: float, at: int | None = None) -> dict | None:
        """Open on the signal candle `i`: at its close, or at candle `at`'s open. The stop uses what was known at `i`."""
        r = self.r
        b = bars[i if at is None else at]
        base = b["c"] if at is None else b["o"]
        open_side = "buy" if d == 1 else "sell"
        px = base * (1 + slip * d)
        dist = self._stop_distance(bars, ctx, i, px, d)
        # flat, the engine's cash is the account's value; in a group it is the shared pot's
        pot = self.funds() if self.funds is not None else None
        worth = pot[0] if pot else self.equity(base)
        if r.sizing == "capital":
            per = r.perTrade or r.capital * r.maxAlloc / 100
            cap = min(per, max(worth, 0)) * r.leverage       # margin can't exceed what you have
        else:
            cap = max(worth, 0) * r.maxAlloc / 100 * r.leverage
        if pot and self.slots and not (r.sizing == "capital" and r.perTrade):
            # a group's position is at most its slot's share of the pot (Rs5,00,000 over 10 slots: Rs50,000), never the
            # whole pot: risk sizing at 1% over a 2% stop wanted Rs2,50,000 a trade, two filled the pot and the rest
            # opened with 1 share (R38-003). A stated amount per trade stands as stated
            cap = min(cap, max(worth, 0) / self.slots * r.leverage)
        planned = cap
        if pot:
            cap = min(cap, max(pot[1], 0) * r.leverage)     # the pot's other positions tie up part of its cash
        if r.sizing == "capital":
            q = cap / px
        else:
            # the stated risk is a share of the capital ("1% of Rs5,00,000, that is Rs5,000 if the stop loss is hit"): a
            # stop hit never costs more, however much the account has grown (11 units x 2% x Rs24,187 = Rs5,321 did,
            # from 1% of the grown account); after losses the smaller account's share is risked
            q = min(worth, r.capital) * r.riskPct / 100 / dist if dist > 0 else math.inf
            q = min(q, (cap - brok) / px)
        q = C.floor_to(q, self.qty_step)
        # percentage costs (STT, exchange fees) must fit in the budget too
        while q > 0 and q * px + C.total(C.order_costs(self.kind, open_side, q, px, brok)) > cap:
            q = C.floor_to(q - max(self.qty_step, q * 0.002), self.qty_step)
        if q <= 0:
            self.skipped_size += 1
            return None
        self.dir = d
        self.cash_short = cap < planned * 0.99          # sized to the cash the pot had left, so the list can say why
        self._slip(q, px, base)
        self.entry_cost = self._pay(open_side, q, px)
        self.cash -= d * q * px + self.entry_cost
        self.qty, self.entry, self.entry_t, self.held, self.best, self.day_mark = q, px, b["t"], 0, px, None
        self.sl = px - d * dist if dist > 0 else 0.0
        self.init_sl = self.sl
        if r.tgt > 0:
            reach = r.tgt if r.tgtType == "points" else r.tgt * dist if r.tgtType == "r" else px * r.tgt / 100
            self.tg = px + d * reach if reach > 0 else math.inf
        else:
            self.tg = math.inf
        self.day_trades += 1
        ev = {"t": b["t"], "side": open_side, "px": px, "qty": q, "why": "Entry rule" if d == 1 else "Short entry"}
        self.events.append(ev)
        return ev


def saved_totals(st: dict) -> tuple[float, int, int]:
    """A saved engine's realised P&L, closed-trade count and wins over every trade it closed. A state saved before these
    totals were kept has only its trade list (the last 500): what that list holds is the best figure there is."""
    trades = st.get("trades") or []
    tot = st.get("totals") or {}
    return (tot.get("realised", sum(t.get("pnl") or 0.0 for t in trades)), tot.get("count", len(trades)),
            tot.get("wins", sum(1 for t in trades if (t.get("pnl") or 0.0) > 0)))


def write_off(trades: list[dict], shortfall: float, owners: list | None = None) -> float:
    """The loss past an emptied account is nobody's to pay: take `shortfall` back off the losses of the newest trades
    (newest first), so the trades still add up to the account's change, which is then exactly -100%. Each trade
    touched notes how much (`capped_loss`). `owners[k]` is the engine of trades[k]: its cash and realised total are raised
    by the same amount, so its own books still add up. Returns what was taken back."""
    left = shortfall
    for k in range(len(trades) - 1, -1, -1):
        if left <= 1e-9:
            break
        t = trades[k]
        if t["pnl"] >= 0:
            continue
        back = min(left, -t["pnl"])
        t["pnl"] += back
        t["capped_loss"] = round(t.get("capped_loss", 0.0) + back, 2)
        if t.get("qty") and t.get("entry"):
            t["ret"] = t["pnl"] / (t["qty"] * t["entry"]) * 100
        if owners is not None:
            owners[k].cash += back
            owners[k].realised_total += back
        left -= back
    return shortfall - left


def span_years(t0, t1) -> float | None:
    """Calendar years from one bar's time to another's, or None when they can't be read or are under a day apart."""
    try:
        a, b = (datetime.fromisoformat(str(t)[:19]) for t in (t0, t1))
    except (TypeError, ValueError):
        return None
    days = (b - a).total_seconds() / 86400
    return days / 365.25 if days >= 1 else None


def stats(eq: list[float], trades: list[dict], capital: float, per_year: float, years: float | None = None) -> dict:
    """`years` is the test's span in calendar years; bars a year then come from the data (a coin trades 365 days, a
    stock 252). Without it, `per_year` from the timeframe stands in for both."""
    arr = np.asarray(eq, dtype=float)
    end = float(arr[-1])
    peak = np.maximum.accumulate(arr)
    dd = (arr / peak - 1) * 100
    # once the account is empty it stays at zero: no change, rather than 0 / 0
    rets = np.diff(arr) / np.where(arr[:-1] > 0, arr[:-1], 1.0) if len(arr) > 1 else np.array([0.0])
    sd = float(rets.std())
    if years:
        per_year = max(len(arr) - 1, 1) / years
    else:
        years = len(arr) / per_year
    wins = [t for t in trades if t["pnl"] > 0]
    gw = sum(t["pnl"] for t in wins)
    gl = -sum(t["pnl"] for t in trades if t["pnl"] <= 0)
    n = len(trades)
    return {
        "ret": (end / capital - 1) * 100, "pnl": end - capital,
        # under a year a compounded yearly figure says nothing (30 days at +1.45% read 19% a year): None, shown as "–" (a
        # year of trading days a few short of 365 still counts)
        "cagr": None if years < 350 / 365.25 else ((end / capital) ** (1 / years) - 1) * 100 if end > 0 else -100.0,
        "mdd": float(dd.min()), "dd": dd.tolist(),
        "sharpe": float(rets.mean() / sd * math.sqrt(per_year)) if sd > 0 else 0.0,
        "n": n, "win": len(wins) / n * 100 if n else 0.0,
        "pf": (gw / gl) if gl > 0 else (None if gw > 0 else 0.0),  # None = infinite
        "avg": sum(t["pnl"] for t in trades) / n if n else 0.0,
    }


PER_YEAR = {"1d": 252, "1h": 252 * 7, "15m": 252 * 25, "5m": 252 * 75}


def chart_series(strategy, ctx: Ctx, start: int) -> tuple[dict, dict]:
    overlays, osc = {}, {}
    for c in strategy.all_conds():
        for ref in (c.l, c.r):
            if ref.t in ("price", "num"):
                continue
            target = osc if ref.t in OSCILLATORS else overlays
            target[ref_name(ref)] = clean(ctx.series(ref)[start:])
    return overlays, osc


def clean(a) -> list:
    return [None if (x is None or (isinstance(x, float) and not math.isfinite(x))) else round(float(x), 4) for x in a]


def _never(ctx: Ctx, c, start: int) -> bool:
    """True if one side of the condition has no value at all in the test window (e.g. a missing number)."""
    for ref in (c.l, c.r):
        if ref.t == "num":
            if ref.v is None:
                return True
            continue
        vals = ctx.series(ref)[start:]
        if not any(math.isfinite(x) for x in vals):
            return True
    return False


def period_key(t: pd.Timestamp, tf: str) -> str:
    return t.strftime("%b %y") if tf == "1d" else t.strftime("%d %b")


def simulate(bars: list[dict], strategy, start: int, end: int | None = None, lot: float = 1,
             cost_kind: str = "flat", ctx: Ctx | None = None) -> tuple[Engine, list[float]]:
    """Trade bars start+1 .. end-1 with fresh capital. Indicators use all earlier bars, so there is no warm-up gap."""
    ctx = ctx or Ctx(bars, intraday=strategy.tf != "1d", base_min=TF_MIN[strategy.tf])
    end = len(bars) if end is None else end
    eng = Engine(strategy, lot, cost_kind=cost_kind)
    equity = [strategy.risk.capital]
    # where each trade sits in `equity`: [index before its entry, index of its exit (None while open), entry bar]
    eng.spans = []
    eng.held_value = []            # the position's value at each candle, for the exposure-matched buy and hold (bt114)
    for i in range(start + 1, end):
        was, closed = eng.qty > 0, len(eng.trades)
        eng.step(bars, ctx, i)
        equity.append(max(eng.equity(bars[i]["c"]), 0.0))
        eng.held_value.append(abs(eng.qty) * bars[i]["c"])
        j = len(equity) - 1
        if was and len(eng.trades) > closed:
            eng.spans[-1][1] = j
        elif not was and len(eng.trades) > closed:
            eng.spans.append([j - 1, j, i])         # filled at this candle's open and stopped out on it
        if eng.qty > 0 and (not was or len(eng.trades) > closed):
            eng.spans.append([j - 1, None, i])
    return eng, equity


def backtest(bars: list[dict], strategy, start: int, lot: float = 1, cost_kind: str = "flat", dividends: list | None = None) -> dict:
    """`dividends`: the instrument's stored cash dividends as [(ex-date, per share)], or None when none are stored: buy and hold
    then counts the price alone (bt114)."""
    tf = strategy.tf
    ctx = Ctx(bars, intraday=tf != "1d", base_min=TF_MIN[tf])
    eng, equity = simulate(bars, strategy, start, lot=lot, cost_kind=cost_kind, ctx=ctx)
    cap = strategy.risk.capital
    view = bars[start:]
    open_trade = None
    if eng.qty > 0:
        open_trade = open_position(eng, bars[-1]["c"])
    st = stats(equity, eng.trades, cap, PER_YEAR[tf], span_years(bars[start]["t"], bars[-1]["t"]))
    first = view[0]["c"]
    cum = hold_math.cumulative(view, dividends)
    bh = [cap * (b["c"] + c) / first for b, c in zip(view, cum)]            # with the dividends stored, as cash
    bh_ret = ((view[-1]["c"] + cum[-1]) / first - 1) * 100
    expo = hold_math.exposure(eng.held_value, equity[1:])
    matched = [cap * (1 + expo * (v / cap - 1)) for v in bh]               # the same average share of the account invested
    # period returns
    ts = ctx.df.t.iloc[start:].reset_index(drop=True)
    periods, cur, s_eq = [], None, equity[0]
    for j, t in enumerate(ts):
        k = period_key(t, tf)
        if k != cur:
            if cur is not None:
                periods.append({"k": cur, "ret": (equity[j - 1] / s_eq - 1) * 100 if s_eq > 0 else 0.0})
                s_eq = equity[j - 1]
            cur = k
    periods.append({"k": cur, "ret": (equity[-1] / s_eq - 1) * 100 if s_eq > 0 else 0.0})
    overlays, osc = chart_series(strategy, ctx, start)
    rng = range(start + 1, len(bars))
    entries = [*strategy.entry, *(strategy.shortEntry if strategy.side == "both" else [])]
    ent = [[eval_cond(ctx, c, i) for i in rng] for c in entries]
    comb = [eng._hit(entries if strategy.side != "both" else strategy.entry, ctx, i)
            or (strategy.side == "both" and eng._hit(strategy.shortEntry, ctx, i)) for i in rng] if ent else []
    diagnostics = {
        "entry": [{"text": cond_text(c), "true_on": sum(v), "never_computed": _never(ctx, c, start)} for c, v in zip(entries, ent)],
        "entry_join": strategy.entryJoin,
        "all_true_on": sum(comb),
        "exit": [{"text": cond_text(c), "true_on": sum(eval_cond(ctx, c, i) for i in rng)}
                 for c in [*strategy.exit, *(strategy.shortExit if strategy.side == "both" else [])]],
        "skipped_size": eng.skipped_size,
        "candles": len(rng),
    }
    split = split_at(start, len(bars))
    for t, (a, b, i) in zip([*eng.trades, *([open_trade] if open_trade else [])], eng.spans):
        t["part"] = "built" if i <= split else "unseen"
        if i <= split and (b is None or b + start > split):
            t["spans_split"] = True        # opened before the split and closed after it: it counts with the built part
    return {
        "diagnostics": diagnostics,
        "_split": split,
        # each trade's day-by-day changes in account value, for the bad-luck drawdown check
        "_paths": [np.diff(np.asarray(equity[a:(len(equity) - 1 if b is None else b) + 1], dtype=float)) for a, b, _ in eng.spans],
        "bars": [{"t": b["t"], "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"]} for b in view],
        "_hold_cum": cum,
        "equity": clean(equity), "buy_hold": clean(bh), "buy_hold_matched": clean(matched), "drawdown": clean(st.pop("dd")),
        "stats": {**st, "buy_hold_ret": bh_ret, "buy_hold_mdd": hold_math.worst_fall(bh), "buy_hold_price_ret": (view[-1]["c"] / first - 1) * 100,
                  "dividends_pct": cum[-1] / first * 100, "dividends": "not_stored" if dividends is None else "added" if cum[-1] > 0 else "none_in_window",
                  "exposure": expo * 100, "buy_hold_matched_ret": expo * bh_ret, "skipped_size": eng.skipped_size,
                  "emptied_on": eng.emptied_on},
        "trades": eng.trades, "open_trade": open_trade, "events": eng.events,
        "overlays": overlays, "oscillators": osc, "periods": periods[-60:],
        "costs": cost_summary(eng, eng.kind, equity[-1] - cap),       # intraday India equity: in_eq_mis
    }


def open_position(eng: Engine, last: float) -> dict:
    """The trade still open at the end, valued at the last close. Its P&L is after the entry's costs, already paid,
    so the trade list adds up to the account's change; closing it would cost the exit's charges too."""
    pnl = eng.dir * eng.qty * (last - eng.entry) - eng.entry_cost
    return {"entry_t": eng.entry_t, "exit_t": None, "entry": eng.entry, "exit": last, "qty": eng.qty, "pnl": pnl,
            "costs": eng.entry_cost, "ret": pnl / (eng.qty * eng.entry) * 100 if eng.entry else 0.0,
            "side": "short" if eng.dir == -1 else "long", "why": "Still open", **({"cash_short": True} if eng.cash_short else {})}


SPLIT = 0.7     # the unseen-data check: the first 70% of the test is "built on", the rest is unseen


def split_at(start: int, n: int) -> int:
    """The bar where the unseen part starts: trades entered after it are unseen."""
    return start + int((n - 1 - start) * SPLIT)


def cost_summary(eng: Engine, cost_kind: str, net_pnl: float) -> dict:
    """Profit before costs, each cost line, a tax estimate, and what is left."""
    paid = sum(eng.cost_items.values())
    tax = C.tax_estimate(cost_kind, eng.trades)
    kept = max(net_pnl - (tax["amount"] or 0.0), -eng.r.capital)      # what is left can't be less than the whole account
    return {"gross_pnl": round(net_pnl + paid, 2), "total": round(paid, 2), "items": C.breakdown(eng.cost_items),
            "net_pnl": round(net_pnl, 2), "tax": tax, "kept": round(kept, 2)}
