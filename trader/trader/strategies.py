"""The strategies. Index, stock, currency and commodity derivatives only (no cash equity).

Credit spreads (sell premium; the volatility risk premium is the edge):
  nifty_spread / banknifty_spread: a trend-aligned credit spread 30-50 days out, short strike ~0.8 expected moves
    away, only when India VIX is not low in its 1-year range. Exits at 50% profit, a loss of 2 x the credit, or
    21 days before expiry (never held into the expiry week). Sized by its maximum loss (config.MAX_LOSS_PER_SPREAD),
    and skipped when the round-trip costs would eat more than 15% of the credit.
Trend futures (time-series momentum):
Intraday, several timeframes:
  nifty_intraday: buys a weekly at-the-money Nifty call (put) when the daily trend doesn't disagree, the 60-minute
    trend agrees and the 15-minute chart breaks out the same way. Stop 25% of the premium (capped by the per-trade
    limit), target 2x the stop, stop to breakeven at 1x; out on a 15-minute trend flip or at 15:10. Up to 3 a day.
Expiry day, accumulation zones (shadow until proven; D-10 "Big Money" idea from the channel's course):
  expiry_zone: on Nifty's weekly expiry day, finds OTM options whose own 15-minute chart shows a base (lowest low in
    the past sessions) that a later bar took to 3x or more. When the option falls back into that base (within 10%),
    it buys 1 lot: stop 30% under the entry, target 2x the stop, out by 15:15. At most 2 a day. Daily option bars
    couldn't settle whether this works (the stop and the target are both touched the same day), so it is logged
    in shadow mode to build its own record first.
  value_adjust: D-13 "value adjustments". On Nifty expiry day (10:00-15:00), once the index has moved 50+ points from
    its open, an OTM option on that side is compared with its mirror (the opposite option the same distance from spot,
    the cheaper of the two nearest strikes). Buys 1 lot when it is 40%+ under the mirror AND 25 points of that above
    the day's own call/put skew so far (puts are normally richer, so a raw comparison flags calls all day). Stop 20%
    under the entry, moved to the entry at +20%; target the mirror price (capped at 2x after 14:30); out by 15:15;
    at most 2 a day. Shadow mode: it needs live minute quotes, which no history covers.
  gold_petal (MCX Gold Petal), crude_mini (MCX Crude Oil Mini), usdinr (NSE currency futures). Trend = close vs
    SMA20/SMA50; stop 1.5 x ATR(14), kept with Zerodha as a GTT where it can be (else watched every minute), trailed
    daily; exit when the trend breaks or the contract nears expiry. Each sized so the loss at the stop is at most
    config.MAX_RISK_PER_TRADE.
"""
import math
import time
from datetime import date, datetime, time as dtime, timedelta

from . import config, indicators, risk
from .broker import Broker, OrderFailed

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


ALL_NAMES = ("nifty_spread", "banknifty_spread", "nifty_intraday", "expiry_zone", "value_adjust", "gold_petal", "silver_micro", "crude_mini", "usdinr",
             "crude_breakout")


def budget(store, strategy: str, base: float) -> float:
    """The strategy's risk budget. Research (Bailey & Lopez de Prado; equity-curve trading studies) says: size by a
    fixed risk, not by recent wins; change nothing on small samples. So: base risk, halved while the account is in a
    drawdown of more than 20% from its peak (store 'dd_mult', set by the main loop; back to full at a new high).
    A strategy is benched only after 50+ trades when even the upper one-sided 95% bound of its mean R is below 0."""
    s = ((store.get("stats") or {}).get(strategy) or {})
    if s.get("benched"):
        return 0.0
    return base * float(store.get("dd_mult") or 1.0) * grow(store)


def grow(store) -> float:
    """How much the account is above its starting size (1.0 to config.MAX_GROW; store 'size_mult', set every 15 min)."""
    return float(store.get("size_mult") or 1.0)


def bench_check(rs: list[float]) -> bool:
    """True when 50+ results show a negative edge with 95% confidence (one-sided)."""
    if len(rs) < 50:
        return False
    n = len(rs)
    m = sum(rs) / n
    sd = math.sqrt(sum((r - m) ** 2 for r in rs) / (n - 1))
    return m + 1.645 * sd / math.sqrt(n) < 0


def against_3day(candles: list[dict], direction: str) -> bool:
    """True when the last close broke the previous 3 days' range against the trend (a close below the 3-day low in an
    up trend, or above the 3-day high in a down trend): the trend is in question, so no new spread on that side."""
    if len(candles) < 4:
        return False
    prior, last = candles[-4:-1], candles[-1]["close"]
    if direction == "up":
        return last < min(c["low"] for c in prior)
    return last > max(c["high"] for c in prior)


def gtt_status(kite, gid) -> str | None:
    """'active', 'triggered', or another state: Zerodha removed it (28 Dec 2026: it closed Gold Petal and deleted the
    stop). None when unknown (no GTT, paper, or the lookup failed)."""
    if not gid or gid == "paper":
        return None
    try:
        return str((kite.get_gtt(gid) or {}).get("status") or "").lower() or None
    except Exception:
        return None


def gtt_fired(kite, gid) -> bool | None:
    """True when the GTT triggered, False while active, None when it can't say (unknown, or removed without firing)."""
    return {"triggered": True, "active": False}.get(gtt_status(kite, gid))


def position_gone(kite, st: dict, direction: str) -> bool:
    """True when the account no longer holds this trade although its stop hasn't fired: the owner or Zerodha closed it
    (28 Dec 2026, Gold Petal two days before expiry). Exiting it then would open the opposite trade."""
    sym = st["inst"]["tradingsymbol"]
    for i in range(2):              # two readings: one bad one must not drop the stop of a live trade
        if i:
            time.sleep(3)
        net = kite.positions().get("net") or []
        qty = sum(int(p["quantity"]) for p in net if p["tradingsymbol"] == sym)
        if (qty > 0) if direction == "up" else (qty < 0):
            return False
        if not net and any(float(((s or {}).get("utilised") or {}).get("span") or 0) for s in kite.margins().values()
                           if isinstance(s, dict)):
            raise RuntimeError("Zerodha shows no positions but margin is in use: nothing changed")
    return True


def exit_price(kite, inst: dict, side: str) -> float:
    """The price of today's last filled order on the exit side (whoever placed it), else the last traded price."""
    try:
        done = [o for o in kite.orders() or [] if o.get("tradingsymbol") == inst["tradingsymbol"]
                and o.get("transaction_type") == side and o.get("status") == "COMPLETE" and o.get("average_price")]
        if done:
            return float(done[-1]["average_price"])
    except Exception:
        pass
    key = f"{inst['exchange']}:{inst['tradingsymbol']}"
    return float(kite.quote([key])[key]["last_price"])


def replace_stop(kite, broker, store, name: str, st: dict, up: bool) -> None:
    """A held trade whose GTT was removed: place the stop again, or drop the id so that the loop watches it."""
    inst, old = st["inst"], st.get("gtt")
    key = f"{inst['exchange']}:{inst['tradingsymbol']}"
    try:
        ltp = float(kite.quote([key])[key]["last_price"])
        st["gtt"] = broker.stop_gtt(inst, "SELL" if up else "BUY", int(st["qty"]), st["stop"], ltp, "NRML", name)
    except Exception as e:
        st["gtt"] = None
        store.log("stop_watched", name, reason=f"the stop was removed and a new one was refused: {e}")
    store.log("ALERT_stop_missing", name, old=old, new=st["gtt"], stop=st["stop"])


AGAIN = "again"


def slot_of(now: datetime, minutes: int) -> str:
    """The period `now` is in. Checks run once per period, at the first loop inside it: a loop takes over a minute, so
    asking for an exact minute skips some of them (30 Dec 2026, 15:30 and 15:45)."""
    return now.replace(minute=now.minute - now.minute % minutes).strftime("%Y-%m-%d %H:%M")


log_once = risk.log_once


def spread_frac(quote: dict) -> float:
    bid, ask = _best(quote, "buy"), _best(quote, "sell")
    return (ask - bid) / ask if bid and ask else 1.0


def open_risk(store) -> float:
    names = list(ALL_NAMES) + [f"forecast_{c['id']}" for c in FORECAST_CALLS]
    return sum(float((store.get(n) or {}).get("risk") or 0) for n in names
               if n not in config.SHADOW and (store.get(n) or {}).get("open"))


# Strategies that trade the same commodity: MAX_RISK_PER_TRADE is meant for one idea, so while one of them still has
# money at risk the others don't open (a position whose stop has passed its entry no longer counts).
SAME_MARKET = {"gold_petal": ("forecast_gold_jan",), "forecast_gold_jan": ("gold_petal",),
               "crude_mini": ("crude_breakout",), "crude_breakout": ("crude_mini",)}


def market_taken(store, name: str, today: str) -> str | None:
    """Why this strategy must not open now, or None. A trend trade also leaves the market to a forecast call that is
    in its entry window and still undecided."""
    for other in SAME_MARKET.get(name, ()):
        st = store.get(other) or {}
        if st.get("open") and float(st.get("risk") or 0) > 0:
            return f"{other} already has a position at risk in this market"
        call = next((c for c in FORECAST_CALLS if f"forecast_{c['id']}" == other), None)
        if call and "forecast" in config.STRATEGIES and not st.get("done") \
                and call["start"] <= today <= call.get("entry_until", call["end"]):
            return f"{other} is waiting for its entry in this market"
    return None


# ----------------------------------------------------------------------------------------------------------------
class NiftyCredit:
    """Trend-aligned credit spread on Nifty monthly options (sell premium; the volatility risk premium is the edge).

    Up trend: bull put spread (sell a put ~0.8 x expected move below spot, buy one WIDTH lower).
    Down trend: bear call spread, mirrored. No trend: a bull put spread further out (EM_MULT_NEUTRAL; a flat market
    still pays the volatility risk premium, and puts are the richer side). India VIX low in its 1-year range: no trade.
    Exits: 50% of the credit kept, loss of 2 x the credit, or 21 days before expiry. Sized by the maximum loss."""
    name = "nifty_spread"
    UNDERLYING = "NIFTY"
    INDEX_TOKEN, INDEX_KEY = NIFTY_INDEX_TOKEN, "NSE:NIFTY 50"
    VIX_TOKEN = 264969              # NSE:INDIA VIX
    DTE_MIN, DTE_MAX, DTE_EXIT = 30, 50, 21     # exit at 21 days: tastytrade studies; avoids the expiry-week gamma
    EM_MULT = 0.8                   # short strike distance in expected moves (put spreads)
    EM_MULT_CALL = 1.0              # call spreads sit further out: with VIX-based moves, Nifty reached a 0.8 EM call
                                    # strike within 10 days 16% of the time vs 10% for puts (2012-2026, research notes)
    WIDTHS = (50, 100)              # the widest that fits the max-loss cap (after the credit) wins
    COST_PER_SPREAD = 160.0         # 4 legs: brokerage, STT 0.15% on premium sold, exchange fees, GST (estimate)
    MAX_COST_FRAC = 0.15            # skip if costs exceed 15% of the credit
    MAX_LEG_SPREAD = 0.05           # skip a leg whose bid-ask is over 5% of its ask (slippage eats the edge)
    MIN_CREDIT_FRAC = 0.20          # credit at least 20% of the width
    TAKE = 0.50                     # close when 50% of the credit is earned
    STOP_MULT = 2.0                 # close when the loss is 2 x the credit
    MIN_IV_RANK = 0.25
    EM_MULT_NEUTRAL = 1.0           # no trend: the put strike a full expected move away
    MAX_LOTS = 4

    def __init__(self, kite, broker, store):
        self.kite, self.broker, self.store = kite, broker, store

    def step(self, now: datetime, nfo: list[dict]) -> None:
        st = self.store.get(self.name) or {}
        t = now.time()
        if st.get("open"):
            if dtime(9, 20) <= t <= dtime(15, 25):
                self.manage(st, now)
        elif dtime(9, 45) <= t <= dtime(14, 30) and now.isoformat() >= str(st.get("next_look") or "") \
                and str(st.get("closed") or "")[:10] != now.date().isoformat():
            st["next_look"] = (now + timedelta(minutes=15)).isoformat()
            self.store.put(self.name, st)
            self.enter(now, nfo)

    # -- pure helpers (tested) --
    @classmethod
    def pick_expiry(cls, nfo: list[dict], today: date) -> date | None:
        exps = sorted({_day(i["expiry"]) for i in nfo if i.get("name") == cls.UNDERLYING and i.get("segment") == "NFO-OPT"})
        ok = [e for e in exps if cls.DTE_MIN <= (e - today).days <= cls.DTE_MAX]
        return ok[-1] if ok else None            # the furthest one in the window: usually the monthly

    @staticmethod
    def expected_move(spot: float, vix: float, dte: int) -> float:
        return spot * vix / 100 * math.sqrt(dte / 365)

    @staticmethod
    def iv_rank(vix_closes: list[float]) -> float | None:
        if len(vix_closes) < 100:
            return None
        lo, hi = min(vix_closes), max(vix_closes)
        return (vix_closes[-1] - lo) / (hi - lo) if hi > lo else None

    @classmethod
    def candidates(cls, nfo: list[dict], expiry: date, spot: float, em: float, direction: str, mult: float | None = None):
        """(short, long, width) pairs, nearest-width first, short strike ~EM_MULT expected moves out of the money."""
        opt = "PE" if direction == "up" else "CE"
        chain = {float(i["strike"]): i for i in nfo if i.get("name") == cls.UNDERLYING and i.get("instrument_type") == opt
                 and _day(i["expiry"]) == expiry}
        if not chain:
            return []
        if mult is None:
            mult = cls.EM_MULT if direction == "up" else cls.EM_MULT_CALL
        target = spot - mult * em if direction == "up" else spot + mult * em
        short = min(chain, key=lambda k: abs(k - target))
        out = []
        for w in cls.WIDTHS:
            far = short - w if direction == "up" else short + w
            if far in chain:
                out.append((chain[short], chain[far], w))
        return out

    def enter(self, now: datetime, nfo: list[dict]) -> None:
        if now.date().isoformat() in config.SKIP_DAYS:
            log_once(self.store, now, "no_signal", self.name, reason="event day: no new spreads")
            return
        candles = _candles(self.kite, self.INDEX_TOKEN, 120, now)
        direction = indicators.trend(candles)
        mult = None
        if direction is None:       # no trend: a put spread a full expected move out
            direction, mult = "up", self.EM_MULT_NEUTRAL
        elif against_3day(candles, direction):
            log_once(self.store, now, "no_signal", self.name, reason="last close broke the 3-day range against the trend")
            return
        vix_rows = _candles(self.kite, self.VIX_TOKEN, 370, now)
        rank = self.iv_rank([r["close"] for r in vix_rows])
        vix = float(self.kite.ltp(["NSE:INDIA VIX"])["NSE:INDIA VIX"]["last_price"])
        if rank is None or rank < self.MIN_IV_RANK:
            log_once(self.store, now, "no_signal", self.name, reason="volatility too low to sell", vix=vix, iv_rank=rank)
            return
        spot = float(self.kite.ltp([self.INDEX_KEY])[self.INDEX_KEY]["last_price"])
        expiry = self.pick_expiry(nfo, now.date())
        if not expiry:
            log_once(self.store, now, "no_contracts", self.name, reason=f"no expiry {self.DTE_MIN}-{self.DTE_MAX} days out")
            return
        dte = (expiry - now.date()).days
        em = self.expected_move(spot, vix, dte)
        chosen = None
        cap = budget(self.store, self.name, config.MAX_LOSS_PER_SPREAD)
        if cap <= 0:
            log_once(self.store, now, "benched", self.name)
            return
        for short_i, long_i, width in reversed(self.candidates(nfo, expiry, spot, em, direction, mult)):
            short_i, long_i = _slim(short_i), _slim(long_i)
            S, L = f"NFO:{short_i['tradingsymbol']}", f"NFO:{long_i['tradingsymbol']}"
            q = self.kite.quote([S, L])
            bid_short, ask_long = _best(q[S], "buy"), _best(q[L], "sell")
            if not bid_short or not ask_long:
                continue
            if max(spread_frac(q[S]), spread_frac(q[L])) > self.MAX_LEG_SPREAD:
                log_once(self.store, now, "skip_width", self.name, width=width, reason="bid-ask too wide")
                continue
            credit, lot = bid_short - ask_long, int(short_i["lot_size"])
            max_loss = (width - credit) * lot
            cheap = self.COST_PER_SPREAD <= self.MAX_COST_FRAC * credit * lot
            if credit >= self.MIN_CREDIT_FRAC * width and max_loss <= cap and cheap:
                n = max(1, min(self.MAX_LOTS, int(cap // max_loss)))      # as many lots as the cap allows
                chosen = (short_i, long_i, width, bid_short, ask_long, credit, lot * n, max_loss * n)
                break
            log_once(self.store, now, "skip_width", self.name, width=width, credit=round(credit, 2), max_loss=round(max_loss))
        if not chosen:
            return
        short_i, long_i, width, bid_short, ask_long, credit, lot, max_loss = chosen
        if not risk.can_open(self.kite, self.store, self.name, max_loss, open_risk(self.store), cap=cap):
            return
        legs = [{"exchange": "NFO", "tradingsymbol": long_i["tradingsymbol"], "transaction_type": "BUY", "quantity": lot,
                 "price": ask_long, "product": "NRML"},
                {"exchange": "NFO", "tradingsymbol": short_i["tradingsymbol"], "transaction_type": "SELL", "quantity": lot,
                 "price": bid_short, "product": "NRML"}]
        if self.broker.live and not risk.margin_ok(self.kite, self.store, self.name, legs):
            return
        # one attempt a day once an order goes out, filled or not
        st = self.store.get(self.name) or {}
        st["next_look"] = (now + timedelta(days=1)).replace(hour=9, minute=0).isoformat()
        self.store.put(self.name, st)
        try:     # the bought leg first: the account never holds a naked short option, and margin is lower
            paid = self.broker.buy(long_i, lot, ask_long, "NRML", self.name)
        except OrderFailed as e:
            self.store.log("entry_failed", self.name, leg="long", error=str(e))
            return
        try:
            got = self.broker.sell(short_i, lot, bid_short, "NRML", self.name)
        except OrderFailed as e:
            self.store.log("entry_failed", self.name, leg="short", error=str(e))
            self._sell_back(long_i, lot)
            return
        credit = round(got - paid, 2)
        st = self.store.get(self.name) or {}
        st.update({"open": True, "direction": "neutral" if mult else direction, "short": short_i, "long": long_i,
                   "qty": lot, "width": width,
                   "credit": credit, "risk": round((width - credit) * lot, 2), "opened": now.isoformat(),
                   "vix": vix, "iv_rank": round(rank, 3), "spot": spot})
        self.store.put(self.name, st)
        self.store.log("opened", self.name, direction=direction, short=short_i["tradingsymbol"],
                       long=long_i["tradingsymbol"], qty=lot, credit=credit, max_loss=st["risk"], dte=dte)

    def _sell_back(self, long_i: dict, qty: int) -> None:
        k = f"NFO:{long_i['tradingsymbol']}"
        q = self.kite.quote([k])[k]
        try:
            self.broker.sell(long_i, qty, _best(q, "buy") or float(q["last_price"]), "NRML", self.name)
        except OrderFailed as e:
            self.store.log("ALERT_unwind_failed", self.name, error=str(e), symbol=long_i["tradingsymbol"])

    def manage(self, st: dict, now: datetime) -> None:
        S, L = f"NFO:{st['short']['tradingsymbol']}", f"NFO:{st['long']['tradingsymbol']}"
        q = self.kite.quote([S, L])
        ask_short, bid_long = _best(q[S], "sell"), _best(q[L], "buy")
        if not ask_short or bid_long is None:
            return
        cost, credit = ask_short - bid_long, float(st["credit"])     # what closing costs now
        expiry = _day(st["short"]["expiry"])
        why = None
        if cost <= credit * (1 - self.TAKE):
            why = "take_profit"
        elif cost >= credit * (1 + self.STOP_MULT):
            why = "stop"
        elif (expiry - now.date()).days <= self.DTE_EXIT:
            why = "time"
        if not why:
            return
        qty = int(st["qty"])
        try:     # buy the short back first, then sell the long
            paid = self.broker.buy(st["short"], qty, ask_short, "NRML", self.name)
            got = self.broker.sell(st["long"], qty, bid_long, "NRML", self.name) if bid_long > 0 else 0.0
        except OrderFailed as e:
            self.store.log("ALERT_exit_failed", self.name, reason=why, error=str(e))
            return
        pnl = round((credit - (paid - got)) * qty, 2)
        risk0 = float(st.get("risk") or 0)
        st.update({"open": False, "closed": now.isoformat(), "last_pnl": pnl, "risk": 0})
        self.store.put(self.name, st)
        record_result(self.store, self.name, pnl, risk0)
        self.store.log("closed", self.name, reason=why, pnl=pnl)


class BankNiftyCredit(NiftyCredit):
    """The same rules on Bank Nifty (monthly options only since Nov 2024; strikes every 100)."""
    name = "banknifty_spread"
    UNDERLYING = "BANKNIFTY"
    INDEX_TOKEN, INDEX_KEY = 260105, "NSE:NIFTY BANK"
    WIDTHS = (100, 200)


def _intraday(kite, token: int, interval: str, days: int, now: datetime) -> list[dict]:
    """Completed intraday candles only (the forming one is dropped). interval like '15minute', '60minute'."""
    mins = int(interval.replace("minute", "") or 1)
    rows = kite.historical_data(token, now - timedelta(days=days), now, interval)
    return [r for r in rows if r["date"].replace(tzinfo=None) + timedelta(minutes=mins) <= now]


class NiftyIntraday:
    name = "nifty_intraday"
    UNDERLYING, INDEX_TOKEN, STRIKE_STEP = "NIFTY", NIFTY_INDEX_TOKEN, 50
    MAX_TRADES = 3
    STOP_FRAC, MIN_STOP_FRAC, TARGET_R = 0.25, 0.10, 2.0
    ENTRY = (dtime(9, 30), dtime(14, 30))
    FLAT = dtime(15, 10)

    def __init__(self, kite, broker, store):
        self.kite, self.broker, self.store = kite, broker, store

    @classmethod
    def pick_expiry(cls, nfo: list[dict], today: date) -> date | None:
        exps = sorted({_day(i["expiry"]) for i in nfo if i.get("name") == cls.UNDERLYING and i.get("segment") == "NFO-OPT"})
        return next((e for e in exps if (e - today).days >= 2), None)     # never expiry day or the day before

    @classmethod
    def atm(cls, nfo: list[dict], expiry: date, spot: float, direction: str) -> dict | None:
        opt = "CE" if direction == "up" else "PE"
        chain = {float(i["strike"]): i for i in nfo if i.get("name") == cls.UNDERLYING and i.get("instrument_type") == opt
                 and _day(i["expiry"]) == expiry}
        return chain[min(chain, key=lambda k: abs(k - spot))] if chain else None

    def signal(self, now: datetime) -> tuple[str | None, str | None]:
        """(direction, bar time of the last completed 15-minute candle)."""
        m15 = _intraday(self.kite, self.INDEX_TOKEN, "15minute", 6, now)
        if not m15:
            return None, None
        bar = str(m15[-1]["date"])
        h1 = _intraday(self.kite, self.INDEX_TOKEN, "60minute", 20, now)
        daily = indicators.trend(_candles(self.kite, self.INDEX_TOKEN, 120, now))
        d15, b15, d60 = indicators.ema_trend(m15), indicators.breakout(m15), indicators.ema_trend(h1)
        if d15 and d15 == b15 == d60 and daily in (None, d15):
            return d15, bar
        return None, bar

    def step(self, now: datetime, nfo: list[dict]) -> None:
        st = self.store.get(self.name) or {}
        today = now.date().isoformat()
        if st.get("day") != today:
            st.update({"day": today, "trades": 0})
            self.store.put(self.name, st)
        if st.get("open"):
            self.manage(st, now)
        elif self.ENTRY[0] <= now.time() <= self.ENTRY[1] and st["trades"] < self.MAX_TRADES:
            self.enter(st, now, nfo)

    def enter(self, st: dict, now: datetime, nfo: list[dict]) -> None:
        exps = sorted({_day(i["expiry"]) for i in nfo if i.get("name") == self.UNDERLYING and i.get("segment") == "NFO-OPT"})
        if exps and exps[0] == now.date():
            return                     # expiry day: mid-session decay and late spikes; no intraday buys
        direction, bar = self.signal(now)
        if not bar or bar == st.get("last_bar"):
            return                     # act once per completed 15-minute candle
        st["last_bar"] = bar
        self.store.put(self.name, st)
        if not direction:
            return
        if self.vix_falling():
            self.store.log("no_signal", self.name, reason="VIX down on the day: premiums shrink even when right")
            return
        spot = float(self.kite.ltp(["NSE:NIFTY 50"])["NSE:NIFTY 50"]["last_price"])
        expiry = self.pick_expiry(nfo, now.date())
        inst = self.atm(nfo, expiry, spot, direction) if expiry else None
        if not inst:
            self.store.log("no_contracts", self.name)
            return
        inst = _slim(inst)
        key = f"NFO:{inst['tradingsymbol']}"
        ask = _best(self.kite.quote([key])[key], "sell")
        lot = int(inst["lot_size"])
        if not ask:
            return
        cap = budget(self.store, self.name, config.MAX_RISK_PER_TRADE)
        if cap <= 0:
            self.store.log("benched", self.name)
            return
        stop_pts = min(self.STOP_FRAC * ask, cap / lot)
        if stop_pts < self.MIN_STOP_FRAC * ask:
            self.store.log("skip", self.name, reason="premium too high for the risk limit", ask=ask)
            return
        if not risk.can_open(self.kite, self.store, self.name, stop_pts * lot, open_risk(self.store), cap=cap + 0.01):
            return
        try:
            fill = self.broker.buy(inst, lot, ask, "MIS", self.name)
        except OrderFailed as e:
            self.store.log("entry_failed", self.name, error=str(e))
            return
        st.update({"open": True, "direction": direction, "inst": inst, "qty": lot, "entry": fill,
                   "stop": round(fill - stop_pts, 2), "target": round(fill + self.TARGET_R * stop_pts, 2),
                   "r": round(stop_pts, 2), "risk": round(stop_pts * lot, 2), "opened": now.isoformat(),
                   "trades": st["trades"] + 1})
        self.store.put(self.name, st)
        self.store.log("opened", self.name, direction=direction, symbol=inst["tradingsymbol"], qty=lot, entry=fill,
                       stop=st["stop"], target=st["target"], spot=spot)

    def vix_falling(self) -> bool:
        try:
            q = self.kite.quote(["NSE:INDIA VIX"])["NSE:INDIA VIX"]
            prev = float((q.get("ohlc") or {}).get("close") or 0)
            return bool(prev) and float(q["last_price"]) < prev
        except Exception:
            return False

    def manage(self, st: dict, now: datetime) -> None:
        key = f"NFO:{st['inst']['tradingsymbol']}"
        q = self.kite.quote([key])[key]
        bid = _best(q, "buy") or float(q["last_price"])
        why = None
        if now.time() >= self.FLAT:
            why = "time"
        elif bid <= st["stop"]:
            why = "stop"
        elif bid >= st["target"]:
            why = "target"
        elif bar_changed(st, now):
            d15 = indicators.ema_trend(_intraday(self.kite, self.INDEX_TOKEN, "15minute", 6, now))
            if d15 != st["direction"]:
                why = "trend_flip"
        if not why:
            if bid >= st["entry"] + st["r"] and st["stop"] < st["entry"]:
                st["stop"] = st["entry"]           # 1R in profit: the trade can no longer lose
                self.store.log("stop_to_breakeven", self.name)
            self.store.put(self.name, st)
            return
        try:
            got = self.broker.sell(st["inst"], int(st["qty"]), bid, "MIS", self.name)
        except OrderFailed as e:
            self.store.log("ALERT_exit_failed", self.name, reason=why, error=str(e))
            return
        pnl = round((got - st["entry"]) * int(st["qty"]), 2)
        st.update({"open": False, "closed": now.isoformat(), "last_pnl": pnl, "risk": 0})
        self.store.put(self.name, st)
        record_result(self.store, self.name, pnl, float(st["r"]) * int(st["qty"]))
        self.store.log("closed", self.name, reason=why, pnl=pnl)


class ExpiryZone:
    name = "expiry_zone"
    UNDERLYING, INDEX_KEY = "NIFTY", "NSE:NIFTY 50"
    SCAN_AT, ENTRY_END, FLAT = dtime(9, 20), dtime(14, 30), dtime(15, 15)
    OTM_RANGE = 0.03                 # look at strikes up to 3% out of the money
    MULT, BAND, MIN_PX = 3.0, 0.10, 3.0
    STOP_FRAC, TARGET_R, MAX_TRADES = 0.30, 2.0, 2

    def __init__(self, kite, broker, store):
        self.kite, self.broker, self.store = kite, broker, store

    @classmethod
    def zone(cls, bars: list[dict], today: date) -> float | None:
        """Lowest low of the earlier sessions' bars that a later bar took to MULT x; None if there is no such base."""
        prior = [b for b in bars if b["date"].date() < today]
        best = None
        for i, b in enumerate(prior):
            if b["low"] >= cls.MIN_PX and any(x["high"] >= cls.MULT * b["low"] for x in prior[i + 1:]):
                best = b["low"] if best is None else min(best, b["low"])
        return best

    def step(self, now: datetime, nfo: list[dict]) -> None:
        exps = sorted({_day(i["expiry"]) for i in nfo if i.get("name") == self.UNDERLYING and i.get("segment") == "NFO-OPT"})
        if not exps or exps[0] != now.date():
            return                                   # expiry days only
        st = self.store.get(self.name) or {}
        today = now.date().isoformat()
        if st.get("day") != today:
            st = {"day": today, "trades": 0, "zones": None, "open": False}
            self.store.put(self.name, st)
        if st.get("open"):
            self.manage(st, now)
            return
        if now.time() < self.SCAN_AT or now.time() > self.ENTRY_END or st["trades"] >= self.MAX_TRADES:
            return
        if st.get("zones") is None:
            self.scan(st, now, nfo)
        if st.get("zones"):
            self.enter(st, now)

    def scan(self, st: dict, now: datetime, nfo: list[dict]) -> None:
        spot = float(self.kite.ltp([self.INDEX_KEY])[self.INDEX_KEY]["last_price"])
        zones = []
        for i in nfo:
            if i.get("name") != self.UNDERLYING or _day(i["expiry"]) != now.date():
                continue
            k, t = float(i["strike"]), i.get("instrument_type")
            otm = (t == "CE" and spot < k <= spot * (1 + self.OTM_RANGE)) or (t == "PE" and spot * (1 - self.OTM_RANGE) <= k < spot)
            if not otm:
                continue
            try:
                bars = _intraday(self.kite, int(i["instrument_token"]), "15minute", 7, now)
            except Exception:
                continue
            z = self.zone(bars, now.date())
            if z:
                zones.append({"inst": _slim(i), "zone": z})
        st["zones"] = zones
        self.store.put(self.name, st)
        self.store.log("zones", self.name, count=len(zones),
                       zones=[(z["inst"]["tradingsymbol"], z["zone"]) for z in zones][:20])

    def enter(self, st: dict, now: datetime) -> None:
        keys = [f"NFO:{z['inst']['tradingsymbol']}" for z in st["zones"]]
        q = self.kite.quote(keys)
        for z, key in zip(st["zones"], keys):
            if z.get("used") or key not in q:
                continue
            ask = _best(q[key], "sell")
            top = z["zone"] * (1 + self.BAND)
            if not z.get("armed"):
                if ask and ask > top:
                    z["armed"] = True              # only a return INTO the zone counts, not a contract already inside it
                continue
            if not ask or ask > top or ask < z["zone"] * (1 - self.STOP_FRAC):
                continue
            stop_pts = round(self.STOP_FRAC * ask, 2)
            lot = int(z["inst"]["lot_size"])
            try:
                fill = self.broker.buy(z["inst"], lot, ask, "MIS", self.name)
            except OrderFailed as e:
                self.store.log("entry_failed", self.name, error=str(e))
                return
            z["used"] = True
            st.update({"open": True, "inst": z["inst"], "qty": lot, "entry": fill, "stop": round(fill - stop_pts, 2),
                       "target": round(fill + self.TARGET_R * stop_pts, 2), "r": stop_pts,
                       "risk": round(stop_pts * lot, 2), "trades": st["trades"] + 1, "zone": z["zone"]})
            self.store.put(self.name, st)
            self.store.log("opened", self.name, symbol=z["inst"]["tradingsymbol"], zone=z["zone"], entry=fill,
                           stop=st["stop"], target=st["target"], qty=lot)
            return
        self.store.put(self.name, st)

    def manage(self, st: dict, now: datetime) -> None:
        key = f"NFO:{st['inst']['tradingsymbol']}"
        q = self.kite.quote([key])[key]
        bid = _best(q, "buy") or float(q["last_price"])
        why = "time" if now.time() >= self.FLAT else "stop" if bid <= st["stop"] else "target" if bid >= st["target"] else None
        if not why:
            return
        try:
            got = self.broker.sell(st["inst"], int(st["qty"]), bid, "MIS", self.name)
        except OrderFailed as e:
            self.store.log("ALERT_exit_failed", self.name, reason=why, error=str(e))
            return
        pnl = round((got - st["entry"]) * int(st["qty"]), 2)
        st.update({"open": False, "last_pnl": pnl, "risk": 0})
        self.store.put(self.name, st)
        record_result(self.store, self.name, pnl, float(st["r"]) * int(st["qty"]))
        self.store.log("closed", self.name, reason=why, pnl=pnl)


class ValueAdjust:
    name = "value_adjust"
    UNDERLYING, INDEX_KEY = "NIFTY", "NSE:NIFTY 50"
    START, ENTRY_END, LATE, FLAT = dtime(10, 0), dtime(15, 0), dtime(14, 30), dtime(15, 15)
    MIN_MOVE, MIN_DIST, MAX_DIST, MIN_PX = 50, 50, 400, 3.0
    MIN_U, MIN_EXCESS, MIN_ROOM = 0.40, 0.25, 0.25
    STOP_FRAC, TRAIL_AT, MAX_TRADES = 0.20, 0.20, 2

    def __init__(self, kite, broker, store):
        self.kite, self.broker, self.store = kite, broker, store

    @staticmethod
    def mid(q: dict) -> float | None:
        b, a = _best(q, "buy"), _best(q, "sell")
        return (a + b) / 2 if a and b else None

    @classmethod
    def mirror_strike(cls, strikes: list[float], spot: float, k: float, opt: str) -> list[float]:
        """The two listed strikes nearest the mirror point (same distance from spot, other side)."""
        m = 2 * spot - k
        return sorted(strikes, key=lambda x: abs(x - m))[:2]

    def step(self, now: datetime, nfo: list[dict]) -> None:
        exps = sorted({_day(i["expiry"]) for i in nfo if i.get("name") == self.UNDERLYING and i.get("segment") == "NFO-OPT"})
        if not exps or exps[0] != now.date():
            return
        st = self.store.get(self.name) or {}
        today = now.date().isoformat()
        if st.get("day") != today:
            st = {"day": today, "trades": 0, "open": False, "base": {"CE": [], "PE": []}, "slot": None}
            self.store.put(self.name, st)
        if st.get("open"):
            self.manage(st, now)
            return
        slot = now.strftime("%H:%M")
        if not (self.START <= now.time() <= self.ENTRY_END) or st["trades"] >= self.MAX_TRADES or st.get("slot") == slot:
            return
        st["slot"] = slot                     # one scan a minute
        self.scan(st, now, nfo)

    def scan(self, st: dict, now: datetime, nfo: list[dict]) -> None:
        iq = self.kite.quote([self.INDEX_KEY])[self.INDEX_KEY]
        spot = float(iq["last_price"])
        day_open = float((iq.get("ohlc") or {}).get("open") or spot)
        chain = {(float(i["strike"]), i["instrument_type"]): i for i in nfo if i.get("name") == self.UNDERLYING
                 and _day(i["expiry"]) == now.date() and abs(float(i["strike"]) - spot) <= self.MAX_DIST + 100}
        if not chain:
            return
        keys = {k: f"NFO:{i['tradingsymbol']}" for k, i in chain.items()}
        q = self.kite.quote(list(keys.values()))
        strikes = sorted({k for k, _ in chain})
        best, us = None, {"CE": [], "PE": []}
        for (k, t), inst in chain.items():
            d = (k - spot) if t == "CE" else (spot - k)
            if not (self.MIN_DIST <= d <= self.MAX_DIST):
                continue
            other = "PE" if t == "CE" else "CE"
            mirrors = [self.mid(q.get(keys.get((m, other)), {})) for m in self.mirror_strike(strikes, spot, k, t)]
            mirrors = [m for m in mirrors if m]
            ask = _best(q.get(keys[(k, t)], {}), "sell")
            if not mirrors or not ask or ask < self.MIN_PX:
                continue
            fair = min(mirrors)
            u = (fair - ask) / ask
            us[t].append(u)
            moved = spot - day_open
            with_move = (t == "CE" and moved >= self.MIN_MOVE) or (t == "PE" and moved <= -self.MIN_MOVE)
            if with_move and (best is None or u > best[0]):
                best = (u, inst, ask, fair, t)
        base = {}
        for t in ("CE", "PE"):
            prev = st["base"].get(t, [])
            base[t] = sorted(prev)[len(prev) // 2] if prev else None
            if us[t]:
                st["base"][t] = (prev + [sorted(us[t])[len(us[t]) // 2]])[-60:]
        self.store.put(self.name, st)
        if not best:
            return
        u, inst, ask, fair, t = best
        if base[t] is None or u < self.MIN_U or u - base[t] < self.MIN_EXCESS:
            return                                 # not cheap enough, or only as cheap as this side has been all day
        target = min(fair, 2 * ask) if now.time() >= self.LATE else fair
        if target < ask * (1 + self.MIN_ROOM):
            return
        inst, lot = _slim(inst), int(inst["lot_size"])
        try:
            fill = self.broker.buy(inst, lot, ask, "MIS", self.name)
        except OrderFailed as e:
            self.store.log("entry_failed", self.name, error=str(e))
            return
        stop_pts = round(self.STOP_FRAC * fill, 2)
        st.update({"open": True, "inst": inst, "qty": lot, "entry": fill, "stop": round(fill - stop_pts, 2),
                   "target": round(target, 2), "r": stop_pts, "risk": round(stop_pts * lot, 2),
                   "trades": st["trades"] + 1})
        self.store.put(self.name, st)
        self.store.log("opened", self.name, symbol=inst["tradingsymbol"], entry=fill, fair=round(fair, 2),
                       undervalued=round(u, 2), skew_baseline=round(base[t], 2), stop=st["stop"], target=st["target"],
                       spot=spot, qty=lot)

    def manage(self, st: dict, now: datetime) -> None:
        key = f"NFO:{st['inst']['tradingsymbol']}"
        q = self.kite.quote([key])[key]
        bid = _best(q, "buy") or float(q["last_price"])
        why = "time" if now.time() >= self.FLAT else "stop" if bid <= st["stop"] else "target" if bid >= st["target"] else None
        if not why:
            if bid >= st["entry"] * (1 + self.TRAIL_AT) and st["stop"] < st["entry"]:
                st["stop"] = st["entry"]
                self.store.put(self.name, st)
                self.store.log("stop_to_breakeven", self.name)
            return
        try:
            got = self.broker.sell(st["inst"], int(st["qty"]), bid, "MIS", self.name)
        except OrderFailed as e:
            self.store.log("ALERT_exit_failed", self.name, reason=why, error=str(e))
            return
        pnl = round((got - st["entry"]) * int(st["qty"]), 2)
        st.update({"open": False, "last_pnl": pnl, "risk": 0})
        self.store.put(self.name, st)
        record_result(self.store, self.name, pnl, float(st["r"]) * int(st["qty"]))
        self.store.log("closed", self.name, reason=why, pnl=pnl)


def bar_changed(st: dict, now: datetime) -> bool:
    """True once per new 15-minute candle (cheap check before fetching candles)."""
    slot = now.replace(minute=now.minute - now.minute % 15, second=0, microsecond=0).isoformat()
    if st.get("slot") == slot:
        return False
    st["slot"] = slot
    return True


def record_result(store, strategy: str, pnl: float, risk0: float = 0.0) -> None:
    """Running win rate and average win/loss per strategy, as the guide asks: the edge is unproven until n is large."""
    stats = store.get("stats") or {}
    s = stats.get(strategy) or {"n": 0, "wins": 0, "win_sum": 0.0, "loss_sum": 0.0}
    s["n"] += 1
    if risk0 > 0:
        s["recent_r"] = ((s.get("recent_r") or []) + [round(pnl / risk0, 3)])[-200:]
        if not s.get("benched") and bench_check(s["recent_r"]):
            s["benched"] = True
            store.log("strategy_benched", strategy, trades=len(s["recent_r"]),
                      mean_r=round(sum(s["recent_r"]) / len(s["recent_r"]), 3))
    if pnl > 0:
        s["wins"] += 1
        s["win_sum"] += pnl
    else:
        s["loss_sum"] += -pnl
    stats[strategy] = s
    store.put("stats", stats)
    p = s["wins"] / s["n"]
    se = math.sqrt(p * (1 - p) / s["n"])
    store.log("stats", strategy, trades=s["n"], win_rate=round(p, 3), win_rate_95=[round(max(0, p - 1.96 * se), 3),
              round(min(1, p + 1.96 * se), 3)], avg_win=round(s["win_sum"] / max(1, s["wins"]), 2),
              avg_loss=round(s["loss_sum"] / max(1, s["n"] - s["wins"]), 2))


def correct_result(store, strategy: str, was: float, now: float) -> None:
    """Replace one recorded result that was wrong (control row 'correct')."""
    stats = store.get("stats") or {}
    s = stats.get(strategy)
    if not s:
        return
    for pnl, sign in ((was, -1), (now, 1)):
        s["wins"] += sign * (pnl > 0)
        k = "win_sum" if pnl > 0 else "loss_sum"
        s[k] = round(s[k] + sign * abs(pnl), 2)
    store.put("stats", stats)
    store.log("result_corrected", strategy, was=was, now=now)


# ----------------------------------------------------------------------------------------------------------------
class TrendFuture:
    """Trend trade on one futures contract (the nearest with MIN_DAYS left). Quantity is in lots; MULT is the rupee
    value of a 1-point move for one lot."""
    name = "gold_petal"
    SYMBOL, SEGMENT = "GOLDPETAL", "MCX-FUT"
    HOURS = (dtime(10, 0), dtime(23, 0))      # an open trade is reviewed once, from the start; entries are looked for all day
    LOOK_EVERY = 15      # minutes between two looks for an entry
    LIVE_SIGNAL = True   # the entry trend counts today's price as today's close (see README for the test)
    WATCH = (dtime(9, 5), dtime(23, 20))      # when a stop without a GTT is watched
    STOP_ATR = 1.5
    TRAIL_ATR = None     # distance of the trailing stop; None: the same as STOP_ATR
    MULT = 1             # Gold Petal: price is per gram and one lot is one gram
    MIN_DAYS = 14
    # Gold and silver are settled by delivery: Zerodha closes them at 22:30 on the day before the tender period, a few
    # trading days before expiry (28 Dec 2026: Gold Petal, three days before). Out before that.
    EXIT_DAYS = 7
    MAX_LOTS = 10
    PAPER = False        # simulated fills only, whatever the account's mode

    def __init__(self, kite, broker, store):
        if self.PAPER and broker.live:       # whatever main passes: a paper strategy never holds the real broker
            broker = Broker(kite, store, live=False)
        self.kite, self.broker, self.store = kite, broker, store
        self.sent = False       # an order went out in this step: a failure after it must not lead to a second one

    @property
    def live(self) -> bool:
        return config.LIVE and not self.PAPER

    def twin(self):
        """The paper copy that takes a signal the real strategy had no margin or room for (state '<name>_paper')."""
        cls = type(self)
        return type(cls.__name__ + "Paper", (cls,), {"name": self.name + "_paper", "PAPER": True})(
            self.kite, Broker(self.kite, self.store, live=False), self.store)

    def paper_instead(self, now: datetime, mcx: list[dict]) -> None:
        if not self.live:
            return
        try:
            t = self.twin()
            st = self.store.get(t.name) or {}
            if not st.get("open") and str(st.get("closed") or "")[:10] != now.date().isoformat():
                t.enter(now, mcx)
        except Exception as e:      # testing never stops the real strategy
            self.store.log("paper_failed", self.name, error=str(e))

    @classmethod
    def pick_contract(cls, mcx: list[dict], today: date) -> dict | None:
        futs = sorted((i for i in mcx if i.get("name") == cls.SYMBOL and i.get("segment") == cls.SEGMENT),
                      key=lambda i: _day(i["expiry"]))
        return next((i for i in futs if (_day(i["expiry"]) - today).days >= cls.MIN_DAYS), None)

    @classmethod
    def size(cls, atr: float, cap: float | None = None) -> int:
        per_lot = cls.STOP_ATR * atr * cls.MULT
        cap = config.MAX_RISK_PER_TRADE if cap is None else cap
        return min(cls.MAX_LOTS, math.floor(cap / per_lot)) if per_lot > 0 else 0

    def step(self, now: datetime, mcx: list[dict]) -> None:
        if self.live:
            try:
                t = self.twin()
                if (self.store.get(t.name) or {}).get("open"):
                    TrendFuture.step(t, now, mcx)
            except Exception as e:
                self.store.log("paper_failed", self.name, error=str(e))
        st = self.store.get(self.name) or {}
        today = now.date().isoformat()
        slot = slot_of(now, 30)
        if self.live and st.get("open") and self.WATCH[0] <= now.time() <= self.WATCH[1] and st.get("guarded") != slot:
            st["guarded"] = slot
            self.store.put(self.name, st)
            if self.guard(st, now):
                return
        if st.get("open") and not st.get("gtt") and self.WATCH[0] <= now.time() <= self.WATCH[1]:
            if self.watch_stop(st, now):
                return
        if not (self.HOURS[0] <= now.time() <= self.HOURS[1]) or st.get("last_day") == today:
            return
        if st.get("retry_at") and now.isoformat() < st["retry_at"]:
            return
        if not st.get("open") and not st.get("roll") and str(st.get("closed") or "")[:10] == today:
            return                      # no new entry on the day a trade closed
        was_open = bool(st.get("open"))
        st["last_day"] = today          # once a day: the signal is on daily candles
        st.pop("retry_at", None)
        self.store.put(self.name, st)
        try:
            if st.get("open"):
                self.manage(st, now)
            elif self.enter(now, mcx) == AGAIN:
                st = self.store.get(self.name) or {}
                st["last_day"] = None
                st["retry_at"] = (now + timedelta(minutes=self.LOOK_EVERY)).isoformat()
                self.store.put(self.name, st)
        except Exception as e:
            # nothing was placed (no order sent yet, or refused for the IP): look again in 15 minutes, not tomorrow
            if "not allowed to place orders" not in str(e) and (was_open or self.sent):
                raise
            st = self.store.get(self.name) or {}
            st["last_day"] = None
            st["retry_at"] = (now + timedelta(minutes=15)).isoformat()
            self.store.put(self.name, st)
            raise

    def _signal(self, inst: dict, now: datetime):
        candles = _candles(self.kite, int(inst["instrument_token"]), 120, now, continuous=True)
        return indicators.trend(candles), indicators.atr(candles), candles

    def enter(self, now: datetime, mcx: list[dict]) -> str | None:
        """AGAIN when nothing was opened but a later look today may: a price, a margin or a limit can change."""
        inst = self.pick_contract(mcx, now.date())
        if not inst:
            self.store.log("no_contracts", self.name)
            return
        inst = _slim(inst)
        direction, atr, done = self._signal(inst, now)
        key = f"{inst['exchange']}:{inst['tradingsymbol']}"
        if self.LIVE_SIGNAL and done:
            direction = indicators.trend(done + [{"close": float(self.kite.quote([key])[key]["last_price"])}])
        if direction is None or not atr:
            log_once(self.store, now, "no_signal", self.name)
            return AGAIN
        taken = None if self.PAPER else market_taken(self.store, self.name, now.date().isoformat())
        if taken:
            self.paper_instead(now, mcx)
            log_once(self.store, now, "blocked", self.name, reason=taken, direction=direction)
            return AGAIN
        cap = budget(self.store, self.name, config.MAX_RISK_PER_TRADE)
        if cap <= 0:
            self.store.log("benched", self.name)
            return
        lots = self.size(atr, cap)
        if self.PAPER:
            lots = max(1, lots)      # a market whose single lot is over the limit is tested all the same
        if lots < 1:
            self.paper_instead(now, mcx)
            log_once(self.store, now, "too_volatile", self.name, atr=atr)
            return AGAIN
        q = self.kite.quote([key])[key]
        ltp = float(q["last_price"])
        side_px = _best(q, "sell" if direction == "up" else "buy") or ltp
        stop_dist = self.STOP_ATR * atr
        trade_risk = stop_dist * self.MULT * lots
        if not self.PAPER and not risk.can_open(self.kite, self.store, self.name, trade_risk, open_risk(self.store), cap=cap + 0.01):
            self.paper_instead(now, mcx)
            return AGAIN
        leg = {"exchange": inst["exchange"], "tradingsymbol": inst["tradingsymbol"], "quantity": lots, "price": side_px,
               "transaction_type": "BUY" if direction == "up" else "SELL", "product": "NRML"}
        if self.broker.live and not risk.margin_ok(self.kite, self.store, self.name, [leg]):
            self.paper_instead(now, mcx)
            return AGAIN
        self.sent = True
        try:
            if direction == "up":
                fill = self.broker.buy(inst, lots, side_px, "NRML", self.name)
            else:
                fill = self.broker.sell(inst, lots, side_px, "NRML", self.name)
        except OrderFailed as e:
            self.store.log("entry_failed", self.name, error=str(e))
            return
        stop = fill - stop_dist if direction == "up" else fill + stop_dist
        try:
            gtt = None if self.PAPER else self.broker.stop_gtt(inst, "SELL" if direction == "up" else "BUY", lots, stop, ltp, "NRML", self.name)
        except Exception as e:      # no GTT (e.g. currency): the loop watches the stop every minute instead
            self.store.log("stop_watched", self.name, reason=f"GTT refused: {e}")
            gtt = None
        st = self.store.get(self.name) or {}
        st.update({"open": True, "direction": direction, "inst": inst, "qty": lots, "entry": fill, "stop": stop,
                   "gtt": gtt, "risk": round(trade_risk, 2), "risk0": round(trade_risk, 2), "opened": now.isoformat(), "last_day": now.date().isoformat()})
        self.store.put(self.name, st)
        self.store.log("opened", self.name, direction=direction, symbol=inst["tradingsymbol"], lots=lots, entry=fill,
                       stop=round(stop, 2), risk=round(trade_risk, 2))

    def _still_held(self, st: dict) -> bool:
        if not self.live:
            return True
        fired = gtt_fired(self.kite, st.get("gtt"))
        if fired is not None:       # the GTT says it: right even when another strategy holds the same contract
            return not fired
        sym = st["inst"]["tradingsymbol"]
        net = [p for p in (self.kite.positions().get("net") or []) if p["tradingsymbol"] == sym]
        return bool(net and int(net[0]["quantity"]) != 0)

    def closed_outside(self, st: dict, now: datetime, why: str = "closed_outside_the_bot") -> None:
        """Someone else closed the position: drop its stop, which would otherwise open a new trade, and forget it."""
        inst = st["inst"]
        if gtt_status(self.kite, st.get("gtt")) in (None, "active"):
            self.broker.cancel_gtt(st.get("gtt"), self.name)
        px = exit_price(self.kite, inst, "SELL" if st["direction"] == "up" else "BUY")
        pnl = round((px - st["entry"]) * (1 if st["direction"] == "up" else -1) * int(st["qty"]) * self.MULT, 2)
        st.update({"open": False, "closed": now.isoformat(), "last_pnl": pnl, "risk": 0})
        self.store.put(self.name, st)
        record_result(self.store, self.name, pnl, float(st.get("risk0") or 0))
        self.store.log("closed", self.name, reason=why, pnl=pnl, estimated=True)

    def guard(self, st: dict, now: datetime) -> bool:
        """True when the trade was closed outside the bot. A trade that is still held but lost its stop gets a new one."""
        if not self.live:
            return False
        status = gtt_status(self.kite, st.get("gtt"))
        gone = position_gone(self.kite, st, st["direction"])
        if status == "triggered":
            if gone:
                self.closed_outside(st, now, "stop_filled")
            else:
                # its order hasn't filled, or another strategy holds the same contract (the daily review books it)
                log_once(self.store, now, "ALERT_stop_unfilled", self.name, stop=st["stop"], gtt=st.get("gtt"))
            return gone
        if gone:
            self.closed_outside(st, now)
            return True
        if status not in (None, "active"):
            replace_stop(self.kite, self.broker, self.store, self.name, st, st["direction"] == "up")
            self.store.put(self.name, st)
        return False

    def manage(self, st: dict, now: datetime) -> None:
        inst, up = st["inst"], st["direction"] == "up"
        if self.guard(st, now):
            return
        if not self._still_held(st):        # the GTT stop filled
            st.update({"open": False, "closed": now.isoformat(), "risk": 0})
            self.store.put(self.name, st)
            # the GTT's own fill isn't read back: the P&L is taken at the stop price
            pnl = round((st["stop"] - st["entry"]) * (1 if up else -1) * int(st["qty"]) * self.MULT, 2)
            record_result(self.store, self.name, pnl, float(st.get("risk0") or 0))
            self.store.log("closed", self.name, reason="stop_filled", pnl=pnl, estimated=True)
            return
        direction, atr, candles = self._signal(inst, now)
        close = candles[-1]["close"]
        key = f"{inst['exchange']}:{inst['tradingsymbol']}"
        q = self.kite.quote([key])[key]
        ltp = float(q["last_price"])
        paper_stopped = not self.live and ((up and ltp <= st["stop"]) or (not up and ltp >= st["stop"]))
        near_expiry = (_day(inst["expiry"]) - now.date()).days < self.EXIT_DAYS
        broken = direction != st["direction"]
        if paper_stopped or near_expiry or broken:
            why = "stop" if paper_stopped else "expiry" if near_expiry else "trend_broken"
            px = st["stop"] if paper_stopped else (_best(q, "buy" if up else "sell") or ltp)
            self._exit(st, now, why, px)
            return
        if atr:     # trail the stop, only ever towards profit
            trail = (self.TRAIL_ATR or self.STOP_ATR) * atr
            new = close - trail if up else close + trail
            if (up and new > st["stop"]) or (not up and new < st["stop"]):
                if st.get("gtt"):
                    st["gtt"] = self.broker.stop_gtt(inst, "SELL" if up else "BUY", int(st["qty"]), new, ltp, "NRML",
                                                     self.name, replace_id=st.get("gtt"))
                st["stop"] = new
                st["risk"] = round(max(0.0, (st["entry"] - new) if up else (new - st["entry"])) * int(st["qty"]) * self.MULT, 2)
                self.store.put(self.name, st)
                self.store.log("stop_trailed", self.name, stop=round(new, 2))

    def _exit(self, st: dict, now: datetime, why: str, px: float) -> bool:
        inst, up = st["inst"], st["direction"] == "up"
        try:
            fill = (self.broker.sell if up else self.broker.buy)(inst, int(st["qty"]), px, "NRML", self.name)
        except OrderFailed as e:
            self.store.log("ALERT_exit_failed", self.name, reason=why, error=str(e))
            return False
        self.broker.cancel_gtt(st.get("gtt"), self.name)
        pnl = round((fill - st["entry"]) * (1 if up else -1) * int(st["qty"]) * self.MULT, 2)
        st.update({"open": False, "closed": now.isoformat(), "last_pnl": pnl, "risk": 0})
        self.store.put(self.name, st)
        record_result(self.store, self.name, pnl, float(st.get("risk0") or 0))
        self.store.log("closed", self.name, reason=why, pnl=pnl)
        return True

    def watch_stop(self, st: dict, now: datetime) -> bool:
        """For a position whose stop has no GTT: exit at the touch (the bid/ask, as a limit order)."""
        inst, up = st["inst"], st["direction"] == "up"
        key = f"{inst['exchange']}:{inst['tradingsymbol']}"
        q = self.kite.quote([key])[key]
        ltp = float(q["last_price"])
        if (up and ltp <= st["stop"]) or (not up and ltp >= st["stop"]):
            px = _best(q, "buy" if up else "sell") or ltp
            return self._exit(st, now, "stop", px)
        return False


GoldPetal = TrendFuture


class SilverMicro(TrendFuture):
    """MCX Silver Micro: price per kg, one lot is 1 kg. One lot risks 7-8k at Dec 2026's volatility, so MAX_LOTS is 1.
    Same rules on the continuous contract, 2015 to Dec 2026: 318 trades, 33% won, profit factor 1.77 (shorts 1.05),
    but one trade made over half the profit and the worst fall was 53.7k for one lot."""
    name = "silver_micro"
    SYMBOL = "SILVERMIC"
    MULT = 1
    MAX_LOTS = 1


class CrudeMini(TrendFuture):
    """MCX Crude Oil Mini: price per barrel, one lot is 10 barrels."""
    name = "crude_mini"
    SYMBOL = "CRUDEOILM"
    MULT = 10
    MAX_LOTS = 3
    MIN_DAYS, EXIT_DAYS = 7, 3      # settled in cash
    LIVE_SIGNAL = False             # tested worse with today's price in the signal (see README)


# Markets on paper only, to learn which ones the trend rules suit before any money goes in (the owner, 30 Dec 2026).
class NatGasMini(TrendFuture):
    """MCX Natural Gas Mini: price per mmBtu, one lot is 250."""
    name, SYMBOL, MULT, MAX_LOTS, PAPER = "natgas_mini", "NATGASMINI", 250, 1, True
    MIN_DAYS, EXIT_DAYS = 7, 3


class ZincMini(TrendFuture):
    """MCX Zinc Mini: price per kg, one lot is 1,000 kg."""
    name, SYMBOL, MULT, MAX_LOTS, PAPER = "zinc_mini", "ZINCMINI", 1000, 1, True


class AluminiumMini(TrendFuture):
    """MCX Aluminium Mini: price per kg, one lot is 1,000 kg."""
    name, SYMBOL, MULT, MAX_LOTS, PAPER = "aluminium_mini", "ALUMINI", 1000, 1, True


class LeadMini(TrendFuture):
    """MCX Lead Mini: price per kg, one lot is 1,000 kg."""
    name, SYMBOL, MULT, MAX_LOTS, PAPER = "lead_mini", "LEADMINI", 1000, 1, True


class CrudeBreakout(CrudeMini):
    """TradeLikeBerlin's call #6 (whiteboard of 18 Dec 2026): after 27 Dec crude makes a sharp move of 33% or more
    over about 100 days. The call gives no direction, so the price does: a daily close outside the range of the 20
    days before it, with the price still outside it, is traded that way. A first stop of 1.5 ATR, then a wide 3 ATR
    trail so that a long move can run. At a contract's expiry the position moves to the next contract. At most
    MAX_TRIES entries (false breakouts), and out for good after END."""
    name = "crude_breakout"
    START, ENTRY_UNTIL, END = "2026-12-28", "2027-02-26", "2027-04-06"
    RANGE, FRESH = 20, 3        # range length; a breakout counts for this many days
    TRAIL_ATR = 3.0
    MAX_TRIES = 3
    LIVE_SIGNAL = False

    def step(self, now: datetime, mcx: list[dict]) -> None:
        st = self.store.get(self.name) or {}
        if st.get("open") or self.START <= now.date().isoformat() <= self.END:
            super().step(now, mcx)

    @classmethod
    def broke(cls, done: list[dict]) -> tuple[str | None, float | None]:
        """(direction, broken level) of the latest close outside its previous RANGE days, if at most FRESH days old."""
        for i in range(len(done) - 1, max(cls.RANGE, len(done) - cls.FRESH) - 1, -1):
            prior, close = done[i - cls.RANGE:i], done[i]["close"]
            hi, lo = max(c["high"] for c in prior), min(c["low"] for c in prior)
            if close > hi:
                return "up", hi
            if close < lo:
                return "down", lo
        return None, None

    def _signal(self, inst: dict, now: datetime):
        _, atr, done = super()._signal(inst, now)
        st, today = self.store.get(self.name) or {}, now.date().isoformat()
        if today > self.END:
            return None, atr, done
        broke, level = self.broke(done)
        if st.get("open"):              # held until its stop, unless the price breaks out the other way
            return broke or st["direction"], atr, done
        if st.get("roll"):
            return st["roll"], atr, done
        if today > self.ENTRY_UNTIL or int(st.get("tries") or 0) >= self.MAX_TRIES:
            return None, atr, done
        key = f"{inst['exchange']}:{inst['tradingsymbol']}"
        ltp = float(self.kite.quote([key])[key]["last_price"])
        ok = (broke == "up" and ltp > level) or (broke == "down" and ltp < level)
        if not ok:
            last = done[-self.RANGE:]
            log_once(self.store, now, "forecast_waiting", self.name, call="TLB 18/12 #6", price=ltp,
                           reason="no confirmed breakout yet", buy_above=max((c["high"] for c in last), default=None),
                           sell_below=min((c["low"] for c in last), default=None))
        return (broke if ok else None), atr, done

    def enter(self, now: datetime, mcx: list[dict]) -> str | None:
        again = super().enter(now, mcx)
        st = self.store.get(self.name) or {}
        if st.get("open"):
            if not st.pop("roll", None):
                st["tries"] = int(st.get("tries") or 0) + 1
            self.store.put(self.name, st)
        return again

    def _exit(self, st: dict, now: datetime, why: str, px: float) -> bool:
        done = super()._exit(st, now, why, px)
        if done and why == "expiry" and now.date().isoformat() < self.END:
            st.update({"roll": st["direction"], "last_day": None})      # next loop: the same side, next contract
            self.store.put(self.name, st)
        return done


class UsdInr(TrendFuture):
    """NSE USD/INR futures (CDS): one lot is 1,000 dollars. Exchange hours 9:00-17:00."""
    name = "usdinr"
    SYMBOL, SEGMENT = "USDINR", "CDS-FUT"
    HOURS = (dtime(10, 0), dtime(16, 30))
    WATCH = (dtime(9, 5), dtime(16, 55))
    MULT = 1000
    MAX_LOTS = 8
    MIN_DAYS, EXIT_DAYS = 7, 3      # settled in cash
    LIVE_SIGNAL = False             # not tested with today's price in the signal


# ----------------------------------------------------------------------------------------------------------------
# Dated calls from the owner's source (TradeLikeBerlin, "time cycles & behavioural analysis", whiteboard of 18 Dec
# 2026). Unverified forecasts, so a call is never followed blindly: it is traded only when the price confirms it
# (a break below the previous day's low, the daily trend not up, and at least 2:1 room to the call's target), as a
# small defined-risk bet with a hard stop that says "the call was wrong", a target from the call and a deadline.
# Until confirmed it waits, checked every 15 minutes; a price through the stop first cancels the call. Hits and
# misses are logged ("forecast_result") to judge the source. Call #6 (crude: a sharp 33%+ move after 27 Dec, no direction) is the
# CrudeBreakout strategy above; #1 (24 Dec "trend reversal" in gold, no level) is left to the trend strategy.
FORECAST_CALLS = (
    # #5: by 25 Dec crude falls at least 6.5% from Friday 18 Dec's high. Wrong if it trades above that high.
    {"id": "crude_dec25", "symbol": "CRUDEOILM", "mult": 10, "max_lots": 4, "direction": "down",
     "start": "2026-12-21", "entry_until": "2026-12-24", "end": "2026-12-25", "ref_day": "2026-12-18",
     "target_pct": 0.065,
     "stop": "ref_high", "note": "TLB 18/12 #5"},
    # #2/#3/#4: gold flat to 30 Dec, a 3%+ one-day fall on 31 Dec or 1 Jan, 6-7% within 9-10 days after 1 Jan.
    # From 30 Dec once the fall shows; stop 1.5 ATR above; target 6.5% down; out by 13 Jan.
    {"id": "gold_jan", "symbol": "GOLDPETAL", "mult": 1, "max_lots": 40, "direction": "down",
     "start": "2026-12-30", "entry_until": "2027-01-05", "end": "2027-01-13", "target_pct": 0.065, "stop": "atr", "enter_after": "15:00",
     "note": "TLB 18/12 #2-#4"},
)


class Forecast:
    """Runs FORECAST_CALLS on MCX futures (state per call: 'forecast_<id>')."""
    name = "forecast"
    HOURS = (dtime(9, 15), dtime(23, 0))
    STOP_ATR = 1.5
    REF_BUFFER_ATR = 0.15       # a stop just above the reference high, not on it
    MIN_DAYS = 5
    MIN_RR = 2.0                # reward to the target at least twice the risk to the stop

    def __init__(self, kite, broker, store, calls=FORECAST_CALLS):
        self.kite, self.broker, self.store, self.calls = kite, broker, store, calls

    def step(self, now: datetime, mcx: list[dict]) -> None:
        if not (self.HOURS[0] <= now.time() <= self.HOURS[1]):
            return
        for c in self.calls:
            key = f"forecast_{c['id']}"
            st = self.store.get(key) or {}
            if st.get("open"):
                if st.get("checked") != slot_of(now, 2):
                    st["checked"] = slot_of(now, 2)
                    self.manage(c, key, st, now)
            elif not st.get("done") and c["start"] <= now.date().isoformat() <= c.get("entry_until", c["end"]) \
                    and now.strftime("%H:%M") >= self.opens(c, now.date()) \
                    and st.get("tried") != slot_of(now, 15):
                st["tried"] = slot_of(now, 15)
                self.store.put(key, st)
                self.enter(c, key, now, mcx)

    @staticmethod
    def opens(c: dict, today: date) -> str:
        """'enter_after' holds on the call's first day only (gold is called flat until 30 Dec): on the days it is
        called to fall, a price that confirms in the morning is not left until the afternoon."""
        return c.get("enter_after", "09:20") if today.isoformat() == c["start"] else "09:20"

    def _contract(self, c: dict, mcx: list[dict], today: date) -> dict | None:
        futs = sorted((i for i in mcx if i.get("name") == c["symbol"] and i.get("segment") == "MCX-FUT"),
                      key=lambda i: _day(i["expiry"]))
        return next((i for i in futs if (_day(i["expiry"]) - today).days >= self.MIN_DAYS), None)

    @staticmethod
    def levels(c: dict, entry: float, atr: float, ref_high: float | None) -> tuple[float, float]:
        """(stop, target) for a 'down' call."""
        if c["stop"] == "ref_high" and ref_high:
            stop = ref_high + Forecast.REF_BUFFER_ATR * atr
            target = ref_high * (1 - c["target_pct"])
        else:
            stop = entry + Forecast.STOP_ATR * atr
            target = entry * (1 - c["target_pct"])
        return stop, target

    @staticmethod
    def confirmed(done: list[dict], px: float) -> bool:
        """The price agrees with a 'down' call: under the previous day's low, and the daily trend not up."""
        return bool(done) and px < done[-1]["low"] and indicators.trend(done) != "up"

    def _finish(self, key: str, **info) -> None:
        st = self.store.get(key) or {}
        st["done"] = True
        self.store.put(key, st)
        self.store.log("forecast_skipped", key, **info)

    def enter(self, c: dict, key: str, now: datetime, mcx: list[dict]) -> None:
        name = key
        inst = self._contract(c, mcx, now.date())
        if not inst:
            self.store.log("no_contracts", name)
            return
        inst = _slim(inst)
        rows = self.kite.historical_data(int(inst["instrument_token"]), now - timedelta(days=120), now, "day")
        done = [r for r in rows if r["date"].date() < now.date()]
        atr = indicators.atr(done)
        ref = next((r for r in done if r["date"].date().isoformat() == c.get("ref_day")), None)
        if not atr or (c["stop"] == "ref_high" and not ref):
            self.store.log("no_signal", name, reason="no ATR or no reference day", call=c["note"])
            return
        k = f"{inst['exchange']}:{inst['tradingsymbol']}"
        q = self.kite.quote([k])[k]
        ltp = float(q["last_price"])
        px = _best(q, "buy") or ltp                     # selling: the bid
        stop, target = self.levels(c, px, atr, ref["high"] if ref else None)
        if px >= stop:
            self._finish(key, reason="price went through the stop first: the call is wrong", price=px,
                         stop=round(stop, 2), call=c["note"])
            return
        if px <= target:
            self._finish(key, reason="the target was reached before the price confirmed", price=px, call=c["note"])
            return
        if not self.confirmed(done, px):
            st = self.store.get(key) or {}
            if st.get("waiting") != now.date().isoformat():
                st["waiting"] = now.date().isoformat()
                self.store.put(key, st)
                self.store.log("forecast_waiting", name, reason="price doesn't confirm the call yet", price=px,
                               prev_low=done[-1]["low"], call=c["note"])
            return
        if (px - target) < self.MIN_RR * (stop - px):
            st = self.store.get(key) or {}
            if st.get("waiting_rr") != now.date().isoformat():
                st["waiting_rr"] = now.date().isoformat()
                self.store.put(key, st)
                self.store.log("forecast_waiting", name, reason="too little room to the target for the risk",
                               price=px, stop=round(stop, 2), target=round(target, 2), call=c["note"])
            return
        taken = market_taken(self.store, name, now.date().isoformat())
        if taken:
            st = self.store.get(key) or {}
            if st.get("waiting_market") != now.date().isoformat():
                st["waiting_market"] = now.date().isoformat()
                self.store.put(key, st)
                self.store.log("blocked", name, reason=taken, call=c["note"])
            return
        per_lot = (stop - px) * c["mult"]
        cap = budget(self.store, "forecast", config.MAX_RISK_PER_TRADE)
        lots = min(c["max_lots"], math.floor(cap / per_lot)) if per_lot > 0 else 0
        if lots < 1:
            self.store.log("too_volatile", name, per_lot=round(per_lot), cap=round(cap))
            return
        trade_risk = per_lot * lots
        if not risk.can_open(self.kite, self.store, name, trade_risk, open_risk(self.store), cap=cap + 0.01):
            return
        while self.broker.live and lots >= 1:      # fewer lots if the margin for all of them isn't free
            leg = {"exchange": inst["exchange"], "tradingsymbol": inst["tradingsymbol"], "quantity": lots, "price": px,
                   "transaction_type": "SELL", "product": "NRML"}
            if risk.margin_ok(self.kite, self.store, name, [leg]):
                break
            lots -= 1
        if lots < 1:
            return
        trade_risk = per_lot * lots
        try:
            fill = self.broker.sell(inst, lots, px, "NRML", name)
        except OrderFailed as e:
            self.store.log("entry_failed", name, error=str(e))
            return
        try:
            gtt = self.broker.stop_gtt(inst, "BUY", lots, stop, ltp, "NRML", name)
        except Exception as e:
            self.store.log("stop_watched", name, reason=f"GTT refused: {e}")
            gtt = None
        risk0 = round((stop - fill) * c["mult"] * lots, 2)
        st = self.store.get(key) or {}
        st.update({"open": True, "done": True, "inst": inst, "qty": lots, "entry": fill, "stop": stop,
                   "target": target, "gtt": gtt, "risk": risk0, "risk0": risk0, "opened": now.isoformat()})
        self.store.put(key, st)
        self.store.log("opened", name, direction="down", symbol=inst["tradingsymbol"], lots=lots, entry=fill,
                       stop=round(stop, 2), target=round(target, 2), risk=risk0, call=c["note"])

    def manage(self, c: dict, key: str, st: dict, now: datetime) -> None:
        inst = st["inst"]
        if config.LIVE and gtt_fired(self.kite, st.get("gtt")):      # the GTT stop filled
                pnl = round((st["entry"] - st["stop"]) * c["mult"] * int(st["qty"]), 2)
                self._close(c, key, st, now, "stop_filled", pnl)
                return
        if config.LIVE and position_gone(self.kite, st, "down"):
            status = gtt_status(self.kite, st.get("gtt"))
            if status in (None, "active"):
                self.broker.cancel_gtt(st.get("gtt"), key)
            pnl = round((st["entry"] - exit_price(self.kite, inst, "BUY")) * c["mult"] * int(st["qty"]), 2)
            self._close(c, key, st, now, "closed_outside_the_bot", pnl)
            return
        if config.LIVE and gtt_status(self.kite, st.get("gtt")) not in (None, "active", "triggered"):
            replace_stop(self.kite, self.broker, self.store, key, st, False)
            self.store.put(key, st)
        k = f"{inst['exchange']}:{inst['tradingsymbol']}"
        q = self.kite.quote([k])[k]
        ltp = float(q["last_price"])
        why = None
        if ltp <= st["target"]:
            why = "target"
        elif ltp >= st["stop"] and (not st.get("gtt") or not config.LIVE):
            why = "stop"
        elif now.date().isoformat() > c["end"] or (now.date().isoformat() == c["end"] and now.time() >= dtime(22, 45)):
            why = "deadline"
        if not why:
            return
        px = _best(q, "sell") or ltp
        try:
            fill = self.broker.buy(inst, int(st["qty"]), px, "NRML", key)
        except OrderFailed as e:
            self.store.log("ALERT_exit_failed", key, reason=why, error=str(e))
            return
        self.broker.cancel_gtt(st.get("gtt"), key)
        self._close(c, key, st, now, why, round((st["entry"] - fill) * c["mult"] * int(st["qty"]), 2))

    def trim(self, key: str, to: int) -> None:
        """Buy back a part of an open call, down to `to` lots (control row 'trim')."""
        st = self.store.get(key) or {}
        n = int(st.get("qty") or 0) - to
        if not st.get("open") or to < 1 or n < 1 or (config.LIVE and position_gone(self.kite, st, "down")):
            return
        mult = next(c["mult"] for c in self.calls if f"forecast_{c['id']}" == key)
        inst = st["inst"]
        k = f"{inst['exchange']}:{inst['tradingsymbol']}"
        q = self.kite.quote([k])[k]
        fill = self.broker.buy(inst, n, _best(q, "sell") or float(q["last_price"]), "NRML", key)
        pnl = round((st["entry"] - fill) * mult * n, 2)
        share = to / int(st["qty"])
        st.update({"qty": to, "booked": round(float(st.get("booked") or 0) + pnl, 2), "risk": round(st["risk"] * share, 2)})
        self.store.put(key, st)
        try:
            st["gtt"] = self.broker.stop_gtt(inst, "BUY", to, st["stop"], float(q["last_price"]), "NRML", key, replace_id=st.get("gtt"))
        except Exception as e:
            st["gtt"] = None
            self.store.log("stop_watched", key, reason=f"GTT refused: {e}")
        self.store.put(key, st)
        self.store.log("trimmed", key, bought=n, left=to, price=fill, pnl=pnl, risk=st["risk"])

    def free_margin(self) -> None:
        """Buy back lots of an open call when little margin is left: a shortfall lets Zerodha choose what it closes."""
        acc = self.store.get("account_now") or {}
        value, free = float(acc.get("value") or 0), float(acc.get("free") or 0)
        if not config.LIVE or value <= 0 or free >= 0.02 * value:
            return
        for c in self.calls:
            key = f"forecast_{c['id']}"
            st = self.store.get(key) or {}
            row = next((r for r in acc.get("positions") or [] if r.get("symbol") == (st.get("inst") or {}).get("tradingsymbol")), None)
            if not st.get("open") or not row or int(st["qty"]) < 2:
                continue
            per_lot = 0.10 * float(row["ltp"]) * c["mult"]          # Gold Petal, 30 Dec 2026: 1,278 for a price of 12,446
            to = max(1, int(st["qty"]) - math.ceil((0.07 * value - free) / per_lot))
            self.store.log("ALERT_margin_low", key, free=free, account=value, lots=st["qty"], cut_to=to)
            self.trim(key, to)
            return

    def _close(self, c, key, st, now, why, pnl) -> None:
        pnl = round(pnl + float(st.get("booked") or 0), 2)
        st.update({"open": False, "closed": now.isoformat(), "last_pnl": pnl, "risk": 0})
        self.store.put(key, st)
        record_result(self.store, "forecast", pnl, float(st.get("risk0") or 0))
        self.store.log("closed", key, reason=why, pnl=pnl)
        self.store.log("forecast_result", key, call=c["note"], hit=why == "target", reason=why, pnl=pnl)
