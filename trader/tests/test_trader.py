from datetime import date, datetime, timedelta

import pytest

from trader import config, indicators
from trader.broker import Broker
from trader.store import Store
from trader.strategies import GoldPetal, NiftySpread


def candles(closes):
    start = datetime(2026, 9, 1)
    return [{"date": start + timedelta(days=i), "open": c, "high": c + 10, "low": c - 10, "close": c}
            for i, c in enumerate(closes)]


def test_trend_and_atr():
    assert indicators.trend(candles([100 + i for i in range(60)])) == "up"
    assert indicators.trend(candles([200 - i for i in range(60)])) == "down"
    assert indicators.trend(candles([100] * 60)) is None
    assert indicators.trend(candles([100] * 10)) is None
    assert indicators.atr(candles([100] * 30)) == pytest.approx(20)


EXP1, EXP2 = date(2026, 12, 22), date(2026, 12, 29)


def chain():
    out = []
    for exp in (EXP1, EXP2):
        for k in range(25000, 26600, 50):
            for t in ("CE", "PE"):
                out.append({"name": "NIFTY", "segment": "NFO-OPT", "instrument_type": t, "strike": float(k),
                            "expiry": exp, "tradingsymbol": f"NIFTY{exp:%d%m}{k}{t}", "exchange": "NFO",
                            "lot_size": 65, "tick_size": 0.05, "instrument_token": k})
    return out


def test_pick_expiry_skips_near_ones():
    assert NiftySpread.pick_expiry(chain(), date(2026, 12, 16)) == EXP1      # 6 days left
    assert NiftySpread.pick_expiry(chain(), date(2026, 12, 18)) == EXP2      # 4 days: too close


def test_pick_legs():
    lng, sht = NiftySpread.pick_legs(chain(), EXP1, 25751, "up")
    assert (lng["strike"], sht["strike"], lng["instrument_type"]) == (25750, 25950, "CE")
    lng, sht = NiftySpread.pick_legs(chain(), EXP1, 25751, "down")
    assert (lng["strike"], sht["strike"], lng["instrument_type"]) == (25750, 25550, "PE")


def test_gold_size_respects_risk():
    lots = GoldPetal.size(280)                         # 1.5 x 280 = 420 a lot
    assert lots == 4 and lots * 420 <= config.MAX_RISK_PER_TRADE
    assert GoldPetal.size(5000) == 0                   # too volatile for the limit


class FakeKite:
    def __init__(self):
        self.prices = {}            # symbol -> (bid, ask)
        self.closes = [25000 + 10 * i for i in range(80)]

    def historical_data(self, token, frm, to, interval, continuous=False):
        return candles(self.closes)

    def ltp(self, keys):
        return {k: {"last_price": 25751.0} for k in keys}

    def quote(self, keys):
        out = {}
        for k in keys:
            bid, ask = self.prices[k.split(":", 1)[1]]
            out[k] = {"last_price": (bid + ask) / 2, "depth": {"buy": [{"price": bid}], "sell": [{"price": ask}]}}
        return out

    def margins(self):
        return {"equity": {"net": 100000}, "commodity": {"net": 0}}

    def positions(self):
        return {"day": [], "net": []}


def test_nifty_spread_paper_round_trip():
    kite, store = FakeKite(), Store(None, "paper")
    nfo = chain()
    L, S = f"NIFTY{EXP1:%d%m}25750CE", f"NIFTY{EXP1:%d%m}25950CE"
    kite.prices = {L: (119, 120), S: (60, 61)}          # debit 120 - 60 = 60; risk 0.4 x 60 x 65 = 1560
    strat = NiftySpread(kite, Broker(kite, store, live=False), store)
    strat.step(datetime(2026, 12, 16, 10, 0), nfo)
    st = store.get("nifty_spread")
    assert st["open"] and st["debit"] == 60 and st["risk"] == pytest.approx(1560)
    # nothing happens while the spread is between stop and target
    kite.prices = {L: (130, 131), S: (65, 66)}
    strat.step(datetime(2026, 12, 16, 11, 0), nfo)
    assert store.get("nifty_spread")["open"]
    # the spread falls to 30 (< 60% of 60): stop
    kite.prices = {L: (90, 91), S: (59, 60)}
    strat.step(datetime(2026, 12, 16, 12, 0), nfo)
    st = store.get("nifty_spread")
    assert not st["open"] and st["last_pnl"] == pytest.approx((90 - 60 - 60) * 65)
    # no second entry the same day
    kite.prices = {L: (119, 120), S: (60, 61)}
    strat.step(datetime(2026, 12, 16, 10, 30), nfo)
    assert not store.get("nifty_spread")["open"]


def test_nifty_spread_blocked_when_too_risky():
    kite, store = FakeKite(), Store(None, "paper")
    L, S = f"NIFTY{EXP1:%d%m}25750CE", f"NIFTY{EXP1:%d%m}25950CE"
    kite.prices = {L: (199, 200), S: (79, 80)}          # debit 121: risk 0.4 x 121 x 65 = 3146 > 2000
    NiftySpread(kite, Broker(kite, store, live=False), store).step(datetime(2026, 12, 16, 10, 0), chain())
    assert not (store.get("nifty_spread") or {}).get("open")
    assert any(e["kind"] == "blocked" for e in store.events)


def test_gold_petal_paper_entry_and_stop():
    kite, store = FakeKite(), Store(None, "paper")
    kite.closes = [13000 - 5 * i for i in range(80)]    # a downtrend
    mcx = [{"name": "GOLDPETAL", "segment": "MCX-FUT", "expiry": date(2027, 1, 30), "tradingsymbol": "GOLDPETAL27JANFUT",
            "exchange": "MCX", "lot_size": 1, "tick_size": 1.0, "instrument_token": 1}]
    kite.prices = {"GOLDPETAL27JANFUT": (12600, 12601)}
    g = GoldPetal(kite, Broker(kite, store, live=False), store)
    g.step(datetime(2026, 12, 16, 10, 5), mcx)
    st = store.get("gold_petal")
    assert st["open"] and st["direction"] == "down" and st["qty"] >= 1
    assert st["stop"] > st["entry"] and st["risk"] <= config.MAX_RISK_PER_TRADE
    kite.prices = {"GOLDPETAL27JANFUT": (st["stop"] + 5, st["stop"] + 6)}
    g.step(datetime(2026, 12, 17, 10, 5), mcx)
    st2 = store.get("gold_petal")
    assert not st2["open"] and st2["last_pnl"] < 0
