"""Runs a notebook's rules on the underlying's own candles, to tell an options session when to trade.

The candles come from Kite's history, fetched shortly after each one closes, so the rules see exactly
what a backtest of the notebook sees. Only the rules' decisions are used: their own position size and
costs don't matter, which is why they run on a notional account big enough never to round to zero."""
import time
from datetime import datetime

from ..engine.core import Ctx, Engine
from ..kite_service import KiteService
from ..models import Strategy

POLL_SECONDS = 20


def spot_inst(spot_key: str) -> dict:
    """The underlying as an instrument, for its corporate actions: "NSE:RELIANCE" is a share, "NSE:NIFTY 50" an index with none."""
    exchange, _, sym = str(spot_key or "").rpartition(":")
    index = " " in sym or sym in ("SENSEX", "BANKEX")
    return {"market": "IN", "exchange": exchange or "NSE", "symbol": sym, "type": "INDEX" if index else "EQ"}


class SignalFeed:
    def __init__(self, kite, rules: Strategy, spot_key: str, state: dict | None = None):
        self.kite, self.spot_key = kite, spot_key
        self.tf = rules.tf
        r = rules.model_copy(deep=True)
        rk = r.risk
        rk.capital, rk.maxAlloc, rk.brokerage, rk.slippage, rk.sizing, rk.perTrade, rk.leverage = 1e10, 100, 0, 0, "capital", 0, 1
        from ..live import drop_forming, split_missed      # live imports the options package, so import here
        self._drop = drop_forming
        st = state or {}
        self.engine = Engine(r, 1, state=st.get("engine") or None)
        self.engine.next_open = False        # live: a signal acts on the candle that just closed
        self.token = st.get("token") or self._token()
        from .. import demergers
        bars = self._drop(demergers.traded(kite.history, self.token, self.tf, KiteService.warmup_days(self.tf, 300)), self.tf)
        if len(bars) < 30:
            raise ValueError("Not enough price history of the underlying to run the rules.")
        # a share's bonuses, splits and demergers, as every other paper session has them: the candles in one set of prices, and the
        # rules' own position over an ex-date not stopped out by the step
        from ..corp_actions import PaperActions
        self.corp = PaperActions(spot_inst(spot_key), st)
        today = self.corp.today()
        todo = self.corp.resume(bars, today)
        self.corp.apply(self.engine, todo, today, todo=True)
        bars, missed = split_missed(bars, st.get("last_bar_t"))     # closed after the last save: run through the rules
        self.bars = bars[-400:]
        self.feed(missed)
        self.next_poll = 0.0
        self.ok = True

    def _token(self) -> int:
        self.kite._require()
        self.kite._throttle()
        q = self.kite.kite.ltp([self.spot_key]).get(self.spot_key)
        if not q or not q.get("instrument_token"):
            raise ValueError(f"Couldn't find {self.spot_key} to run the rules on.")
        return int(q["instrument_token"])

    def poll(self, now: datetime) -> list[dict]:
        """Feed any newly closed candles to the rules. Returns the rules' own events (for the log)."""
        if time.time() < self.next_poll:
            return []
        self.next_poll = time.time() + POLL_SECONDS
        try:
            fresh = self._drop(self.kite.history(self.token, self.tf, 4), self.tf)
            self.ok = True
        except Exception as e:
            self.ok = False
            print("signal candles failed:", self.spot_key, e)
            return []
        return self.feed([b for b in fresh if b["t"] > self.bars[-1]["t"]])

    def feed(self, new: list[dict]) -> list[dict]:
        out = []
        for c in new:
            day = str(c["t"])[:10]
            acts = self.corp.new_day(day)
            if acts:
                self.corp.bars(self.bars, acts)
                self.corp.apply(self.engine, acts, day)
            self.corp.opened(self.bars, self.engine, day, c["o"])
            self.bars.append(c)
            if self.corp.waiting:
                self.corp.on_bar(self.bars)
            if len(self.bars) > 600:
                self.bars = self.bars[-500:]
            out += self.engine.step(self.bars, Ctx(self.bars, intraday=True), len(self.bars) - 1)
        return out

    def want(self) -> dict | None:
        e = self.engine
        if e.qty <= 0:
            return None
        return {"dir": "short" if e.dir == -1 else "long", "key": str(e.entry_t)}

    def dump(self) -> dict:
        return {"engine": self.engine.dump(), "token": self.token, "last_bar_t": self.bars[-1]["t"] if self.bars else None,
                "last_price": self.bars[-1]["c"] if self.bars else None, **self.corp.dump()}

    def view(self) -> dict:
        w = self.want()
        return {"tf": self.tf, "position": w["dir"] if w else None, "since": w["key"] if w else None,
                "last_candle": self.bars[-1]["t"] if self.bars else None, "price": self.bars[-1]["c"] if self.bars else None,
                "ok": self.ok}
