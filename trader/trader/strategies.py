"""The two strategies.

nifty_spread: a debit spread on Nifty weekly options in the direction of the daily trend
    (close vs SMA20 vs SMA50). Up: buy the ATM call, sell the call WIDTH higher. Down: the same with puts.
    Exit at 40% loss of the debit, at +60% gain, or the day before expiry. One spread at a time.
gold_petal: trend trade on MCX Gold Petal futures (1 gram contracts). Same trend rule; stop 1.5 x ATR(14),
    kept with Zerodha as a GTT and trailed daily; exit when the trend breaks or the contract nears expiry.

Both size every trade so the loss at the stop is at most config.MAX_RISK_PER_TRADE.
"""
import math
from datetime import date, datetime, time as dtime, timedelta

from . import config, indicators, risk
from .broker import OrderFailed

NIFTY_INDEX_TOKEN = 256265          # NSE:NIFTY 50


def _slim(inst: dict) -> dict:
    keep = ("tradingsymbol", "exchange", "lot_size", "tick_size", "instrument_token", "strike", "instrument_type", "name")
    out = {k: inst.get(k) for k in keep}
    out["expiry"] = str(inst.get("expiry"))[:10]
    return out


def _day(s: str) -> date:
    return date.fromisoformat(str(s)[:10])


def _best(quote: dict, side: str) -> float | None:
    """Best bid ('buy' side of the book) or ask ('sell')."""
    levels = ((quote.get("depth") or {}).get(side) or [])
    px = levels[0].get("price") if levels else None
    return float(px) if px else None


def _candles(kite, token: int, days: int, now: datetime, continuous: bool = False) -> list[dict]:
    """Completed daily candles only (today's forming candle is dropped)."""
    rows = kite.historical_data(token, now - timedelta(days=days), now, "day", continuous=continuous)
    return [r for r in rows if r["date"].date() < now.date()]


def open_risk(store) -> float:
    return sum(float((store.get(n) or {}).get("risk") or 0) for n in ("nifty_spread", "gold_petal")
               if (store.get(n) or {}).get("open"))


# ----------------------------------------------------------------------------------------------------------------
class NiftySpread:
    name = "nifty_spread"
    WIDTH = 200
    STOP = 0.60          # exit when the spread is worth 60% of the debit (a 40% loss)
    TARGET = 1.60        # exit at +60%
    MIN_DAYS = 5         # never open in an expiry closer than this

    def __init__(self, kite, broker, store):
        self.kite, self.broker, self.store = kite, broker, store

    def step(self, now: datetime, nfo: list[dict]) -> None:
        st = self.store.get(self.name) or {}
        t = now.time()
        if st.get("open"):
            if dtime(9, 20) <= t <= dtime(15, 25):
                self.manage(st, now)
        elif dtime(9, 45) <= t <= dtime(11, 0) and st.get("last_try") != now.date().isoformat():
            st["last_try"] = now.date().isoformat()
            self.store.put(self.name, st)
            self.enter(now, nfo)

    # -- choosing the contracts (pure, tested) --
    @classmethod
    def pick_expiry(cls, nfo: list[dict], today: date) -> date | None:
        exps = sorted({_day(i["expiry"]) for i in nfo if i.get("name") == "NIFTY" and i.get("segment") == "NFO-OPT"})
        return next((e for e in exps if (e - today).days >= cls.MIN_DAYS), None)

    @classmethod
    def pick_legs(cls, nfo: list[dict], expiry: date, spot: float, direction: str):
        opt = "CE" if direction == "up" else "PE"
        chain = {float(i["strike"]): i for i in nfo if i.get("name") == "NIFTY" and i.get("instrument_type") == opt
                 and _day(i["expiry"]) == expiry}
        if not chain:
            return None
        atm = min(chain, key=lambda k: abs(k - spot))
        far = atm + cls.WIDTH if direction == "up" else atm - cls.WIDTH
        if far not in chain:
            return None
        return chain[atm], chain[far]

    def enter(self, now: datetime, nfo: list[dict]) -> None:
        candles = _candles(self.kite, NIFTY_INDEX_TOKEN, 120, now)
        direction = indicators.trend(candles)
        if direction is None:
            self.store.log("no_signal", self.name, close=candles[-1]["close"] if candles else None)
            return
        spot = float(self.kite.ltp(["NSE:NIFTY 50"])["NSE:NIFTY 50"]["last_price"])
        expiry = self.pick_expiry(nfo, now.date())
        legs = self.pick_legs(nfo, expiry, spot, direction) if expiry else None
        if not legs:
            self.store.log("no_contracts", self.name, spot=spot, expiry=str(expiry))
            return
        long_i, short_i = (_slim(x) for x in legs)
        q = self.kite.quote([f"NFO:{long_i['tradingsymbol']}", f"NFO:{short_i['tradingsymbol']}"])
        ask_long, bid_short = _best(q[f"NFO:{long_i['tradingsymbol']}"], "sell"), _best(q[f"NFO:{short_i['tradingsymbol']}"], "buy")
        if not ask_long or not bid_short:
            self.store.log("no_quotes", self.name, long=long_i["tradingsymbol"], short=short_i["tradingsymbol"])
            return
        debit = ask_long - bid_short
        lot = int(long_i["lot_size"])
        if debit <= 0 or debit > 0.7 * self.WIDTH:
            self.store.log("bad_price", self.name, debit=debit)
            return
        trade_risk = debit * (1 - self.STOP) * lot
        if not risk.can_open(self.kite, self.store, self.name, trade_risk, open_risk(self.store)):
            return
        try:
            paid = self.broker.buy(long_i, lot, ask_long, "NRML", self.name)
        except OrderFailed as e:
            self.store.log("entry_failed", self.name, leg="long", error=str(e))
            return
        try:
            got = self.broker.sell(short_i, lot, bid_short, "NRML", self.name)
        except OrderFailed as e:
            self.store.log("entry_failed", self.name, leg="short", error=str(e))
            self._unwind_long(long_i, lot)
            return
        st = self.store.get(self.name) or {}
        st.update({"open": True, "direction": direction, "long": long_i, "short": short_i, "qty": lot,
                   "debit": round(paid - got, 2), "risk": round((paid - got) * (1 - self.STOP) * lot, 2),
                   "opened": now.isoformat()})
        self.store.put(self.name, st)
        self.store.log("opened", self.name, direction=direction, long=long_i["tradingsymbol"],
                       short=short_i["tradingsymbol"], qty=lot, debit=st["debit"], risk=st["risk"])

    def _unwind_long(self, long_i: dict, qty: int) -> None:
        q = self.kite.quote([f"NFO:{long_i['tradingsymbol']}"])[f"NFO:{long_i['tradingsymbol']}"]
        bid = _best(q, "buy") or float(q["last_price"])
        try:
            self.broker.sell(long_i, qty, bid, "NRML", self.name)
        except OrderFailed as e:
            self.store.log("ALERT_unwind_failed", self.name, error=str(e), symbol=long_i["tradingsymbol"])

    def manage(self, st: dict, now: datetime) -> None:
        L, S = f"NFO:{st['long']['tradingsymbol']}", f"NFO:{st['short']['tradingsymbol']}"
        q = self.kite.quote([L, S])
        bid_long, ask_short = _best(q[L], "buy"), _best(q[S], "sell")
        if not bid_long or not ask_short:
            return
        value, debit = bid_long - ask_short, float(st["debit"])
        expiry = _day(st["long"]["expiry"])
        why = None
        if value <= debit * self.STOP:
            why = "stop"
        elif value >= min(debit * self.TARGET, self.WIDTH * 0.9):
            why = "target"
        elif (expiry - now.date()).days <= 1 and now.time() >= dtime(14, 30):
            why = "expiry"
        if not why:
            return
        qty = int(st["qty"])
        try:   # buy the short leg back first, so the account never holds a naked short option
            paid = self.broker.buy(st["short"], qty, ask_short, "NRML", self.name)
            got = self.broker.sell(st["long"], qty, bid_long, "NRML", self.name)
        except OrderFailed as e:
            self.store.log("ALERT_exit_failed", self.name, reason=why, error=str(e))
            return
        pnl = round((got - paid - debit) * qty, 2)
        st.update({"open": False, "closed": now.isoformat(), "last_pnl": pnl, "risk": 0})
        self.store.put(self.name, st)
        self.store.log("closed", self.name, reason=why, pnl=pnl)


# ----------------------------------------------------------------------------------------------------------------
class GoldPetal:
    name = "gold_petal"
    STOP_ATR = 1.5
    MULT = 1             # Gold Petal: price is per gram and one lot is one gram
    MIN_DAYS = 7
    MAX_LOTS = 10

    def __init__(self, kite, broker, store):
        self.kite, self.broker, self.store = kite, broker, store

    @classmethod
    def pick_contract(cls, mcx: list[dict], today: date) -> dict | None:
        futs = sorted((i for i in mcx if i.get("name") == "GOLDPETAL" and i.get("segment") == "MCX-FUT"),
                      key=lambda i: _day(i["expiry"]))
        return next((i for i in futs if (_day(i["expiry"]) - today).days >= cls.MIN_DAYS), None)

    @classmethod
    def size(cls, atr: float) -> int:
        per_lot = cls.STOP_ATR * atr * cls.MULT
        return min(cls.MAX_LOTS, math.floor(config.MAX_RISK_PER_TRADE / per_lot)) if per_lot > 0 else 0

    def step(self, now: datetime, mcx: list[dict]) -> None:
        st = self.store.get(self.name) or {}
        today = now.date().isoformat()
        if not (dtime(10, 0) <= now.time() <= dtime(22, 0)) or st.get("last_day") == today:
            return
        st["last_day"] = today          # once a day: the signal is on daily candles
        self.store.put(self.name, st)
        if st.get("open"):
            self.manage(st, now)
        else:
            self.enter(now, mcx)

    def _signal(self, inst: dict, now: datetime):
        candles = _candles(self.kite, int(inst["instrument_token"]), 120, now, continuous=True)
        return indicators.trend(candles), indicators.atr(candles), candles

    def enter(self, now: datetime, mcx: list[dict]) -> None:
        inst = self.pick_contract(mcx, now.date())
        if not inst:
            self.store.log("no_contracts", self.name)
            return
        inst = _slim(inst)
        direction, atr, _ = self._signal(inst, now)
        if direction is None or not atr:
            self.store.log("no_signal", self.name)
            return
        lots = self.size(atr)
        if lots < 1:
            self.store.log("too_volatile", self.name, atr=atr)
            return
        key = f"MCX:{inst['tradingsymbol']}"
        q = self.kite.quote([key])[key]
        ltp = float(q["last_price"])
        side_px = _best(q, "sell" if direction == "up" else "buy") or ltp
        stop_dist = self.STOP_ATR * atr
        trade_risk = stop_dist * self.MULT * lots
        if not risk.can_open(self.kite, self.store, self.name, trade_risk, open_risk(self.store)):
            return
        try:
            if direction == "up":
                fill = self.broker.buy(inst, lots, side_px, "NRML", self.name)
            else:
                fill = self.broker.sell(inst, lots, side_px, "NRML", self.name)
        except OrderFailed as e:
            self.store.log("entry_failed", self.name, error=str(e))
            return
        stop = fill - stop_dist if direction == "up" else fill + stop_dist
        gtt = self.broker.stop_gtt(inst, "SELL" if direction == "up" else "BUY", lots, stop, ltp, "NRML", self.name)
        st = self.store.get(self.name) or {}
        st.update({"open": True, "direction": direction, "inst": inst, "qty": lots, "entry": fill, "stop": stop,
                   "gtt": gtt, "risk": round(trade_risk, 2), "opened": now.isoformat()})
        self.store.put(self.name, st)
        self.store.log("opened", self.name, direction=direction, symbol=inst["tradingsymbol"], lots=lots, entry=fill,
                       stop=round(stop, 2), risk=round(trade_risk, 2))

    def _still_held(self, st: dict) -> bool:
        if not config.LIVE:
            return True
        sym = st["inst"]["tradingsymbol"]
        net = [p for p in (self.kite.positions().get("net") or []) if p["tradingsymbol"] == sym]
        return bool(net and int(net[0]["quantity"]) != 0)

    def manage(self, st: dict, now: datetime) -> None:
        inst, up = st["inst"], st["direction"] == "up"
        if not self._still_held(st):        # the GTT stop filled
            st.update({"open": False, "closed": now.isoformat(), "risk": 0})
            self.store.put(self.name, st)
            self.store.log("closed", self.name, reason="stop_filled")
            return
        direction, atr, candles = self._signal(inst, now)
        close = candles[-1]["close"]
        key = f"MCX:{inst['tradingsymbol']}"
        q = self.kite.quote([key])[key]
        ltp = float(q["last_price"])
        paper_stopped = not config.LIVE and ((up and ltp <= st["stop"]) or (not up and ltp >= st["stop"]))
        near_expiry = (_day(inst["expiry"]) - now.date()).days < 3
        broken = direction != st["direction"]
        if paper_stopped or near_expiry or broken:
            why = "stop" if paper_stopped else "expiry" if near_expiry else "trend_broken"
            px = st["stop"] if paper_stopped else (_best(q, "buy" if up else "sell") or ltp)
            try:
                fill = (self.broker.sell if up else self.broker.buy)(inst, int(st["qty"]), px, "NRML", self.name)
            except OrderFailed as e:
                self.store.log("ALERT_exit_failed", self.name, reason=why, error=str(e))
                return
            self.broker.cancel_gtt(st.get("gtt"), self.name)
            pnl = round((fill - st["entry"]) * (1 if up else -1) * int(st["qty"]) * self.MULT, 2)
            st.update({"open": False, "closed": now.isoformat(), "last_pnl": pnl, "risk": 0})
            self.store.put(self.name, st)
            self.store.log("closed", self.name, reason=why, pnl=pnl)
            return
        if atr:     # trail the stop, only ever towards profit
            new = close - self.STOP_ATR * atr if up else close + self.STOP_ATR * atr
            if (up and new > st["stop"]) or (not up and new < st["stop"]):
                st["gtt"] = self.broker.stop_gtt(inst, "SELL" if up else "BUY", int(st["qty"]), new, ltp, "NRML",
                                                 self.name, replace_id=st.get("gtt"))
                st["stop"] = new
                st["risk"] = round(max(0.0, (st["entry"] - new) if up else (new - st["entry"])) * int(st["qty"]) * self.MULT, 2)
                self.store.put(self.name, st)
                self.store.log("stop_trailed", self.name, stop=round(new, 2))
