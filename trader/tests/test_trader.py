from datetime import date, datetime, timedelta

import pytest

from trader import config, indicators
from trader.broker import Broker
from trader.store import Store
from trader.strategies import GoldPetal, NiftyCredit


def candles(closes):
    start = datetime(2026, 12, 15) - timedelta(days=len(closes) - 1)      # the last candle is yesterday
    return [{"date": start + timedelta(days=i), "open": c, "high": c + 10, "low": c - 10, "close": c}
            for i, c in enumerate(closes)]


def test_trend_and_atr():
    assert indicators.trend(candles([100 + i for i in range(60)])) == "up"
    assert indicators.trend(candles([200 - i for i in range(60)])) == "down"
    assert indicators.trend(candles([100] * 60)) is None
    assert indicators.trend(candles([100] * 10)) is None
    assert indicators.atr(candles([100] * 30)) == pytest.approx(20)


EXP_WEEK, EXP_MONTH = date(2026, 12, 22), date(2027, 1, 27)


def chain():
    out = []
    for exp in (EXP_WEEK, EXP_MONTH):
        for k in range(23000, 27000, 50):
            for t in ("CE", "PE"):
                out.append({"name": "NIFTY", "segment": "NFO-OPT", "instrument_type": t, "strike": float(k),
                            "expiry": exp, "tradingsymbol": f"NIFTY{exp:%y%m%d}{k}{t}", "exchange": "NFO",
                            "lot_size": 65, "tick_size": 0.05, "instrument_token": k})
    return out


def sym(k, t):
    return f"NIFTY{EXP_MONTH:%y%m%d}{k}{t}"


def test_pick_expiry_takes_the_month_out():
    assert NiftyCredit.pick_expiry(chain(), date(2026, 12, 16)) == EXP_MONTH      # 42 days
    assert NiftyCredit.pick_expiry(chain(), date(2027, 1, 10)) is None            # 17 days: too close


def test_expected_move_and_strikes():
    em = NiftyCredit.expected_move(25751, 14.5, 42)
    assert em == pytest.approx(1266.6, abs=1)
    c = NiftyCredit.candidates(chain(), EXP_MONTH, 25751, em, "up")
    assert [(s["strike"], l["strike"], w) for s, l, w in c] == [(24750, 24700, 50), (24750, 24650, 100)]
    c = NiftyCredit.candidates(chain(), EXP_MONTH, 25751, em, "down")
    assert c[0][0]["strike"] == 26750 and c[0][0]["instrument_type"] == "CE"


def test_fake_vix_rank_is_mid_range():
    rows = FakeKite().historical_data(NiftyCredit.VIX_TOKEN, None, None, "day")
    assert NiftyCredit.iv_rank([r["close"] for r in rows]) == pytest.approx(0.5625)


def test_iv_rank():
    assert NiftyCredit.iv_rank([10.0] * 50 + [20.0] * 49 + [15.0]) == pytest.approx(0.5)
    assert NiftyCredit.iv_rank([15.0] * 10) is None


def test_gold_size_respects_risk():
    lots = GoldPetal.size(280)                         # 1.5 x 280 = 420 a lot
    assert lots == 4 and lots * 420 <= config.MAX_RISK_PER_TRADE
    assert GoldPetal.size(5000) == 0                   # too volatile for the limit


class FakeKite:
    def __init__(self):
        self.prices = {}            # symbol -> (bid, ask)
        self.closes = [25000 + 10 * i for i in range(80)]
        self.vix = [10.0] * 100 + [18.0] * 100 + [14.5] * 50               # 14.5 in a 10-18 range: rank 0.56

    def historical_data(self, token, frm, to, interval, continuous=False):
        return candles(self.vix if token == NiftyCredit.VIX_TOKEN else self.closes)

    def ltp(self, keys):
        return {k: {"last_price": 14.5 if "VIX" in k else 25751.0} for k in keys}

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


def test_nifty_credit_paper_round_trip():
    kite, store = FakeKite(), Store(None, "paper")
    nfo = chain()
    S, L = sym(24750, "PE"), sym(24650, "PE")
    kite.prices = {S: (60, 61), L: (34, 35), sym(24700, "PE"): (47, 48)}   # w100 credit 25: max loss 75 x 65 = 4875
    strat = NiftyCredit(kite, Broker(kite, store, live=False), store)
    strat.step(datetime(2026, 12, 16, 10, 0), nfo)
    st = store.get("nifty_spread")
    assert st["open"] and st["width"] == 100 and st["credit"] == 25 and st["risk"] == pytest.approx(4875)
    assert st["short"]["tradingsymbol"] == S
    # in between: nothing happens
    kite.prices = {S: (50, 51), L: (30, 31)}
    strat.step(datetime(2026, 12, 18, 11, 0), nfo)
    assert store.get("nifty_spread")["open"]
    # cost to close 12 <= half the credit: take profit
    kite.prices = {S: (26, 27), L: (15, 16)}
    strat.step(datetime(2026, 12, 22, 11, 0), nfo)
    st = store.get("nifty_spread")
    assert not st["open"] and st["last_pnl"] == pytest.approx((25 - (27 - 15)) * 65)
    assert store.get("stats")["nifty_spread"]["wins"] == 1


def test_nifty_credit_stop_at_twice_the_credit():
    kite, store = FakeKite(), Store(None, "paper")
    S, L = sym(24750, "PE"), sym(24650, "PE")
    kite.prices = {S: (60, 61), L: (34, 35)}
    strat = NiftyCredit(kite, Broker(kite, store, live=False), store)
    strat.step(datetime(2026, 12, 16, 10, 0), chain())
    kite.prices = {S: (130, 131), L: (55, 56)}                         # cost 76 >= 3 x 25
    strat.step(datetime(2026, 12, 17, 10, 0), chain())
    st = store.get("nifty_spread")
    assert not st["open"] and st["last_pnl"] == pytest.approx((25 - 76) * 65)


def test_nifty_credit_skips_low_volatility_and_thin_credit():
    kite, store = FakeKite(), Store(None, "paper")
    kite.vix = [20.0] * 200 + [12.0] * 50                                # VIX at the bottom of its range
    kite.prices = {sym(24750, "PE"): (60, 61), sym(24650, "PE"): (34, 35)}
    NiftyCredit(kite, Broker(kite, store, live=False), store).step(datetime(2026, 12, 16, 10, 0), chain())
    assert not (store.get("nifty_spread") or {}).get("open")
    kite2, store2 = FakeKite(), Store(None, "paper")
    kite2.prices = {sym(24750, "PE"): (20, 21), sym(24650, "PE"): (9, 10), sym(24700, "PE"): (14, 15)}  # credits 10/5
    NiftyCredit(kite2, Broker(kite2, store2, live=False), store2).step(datetime(2026, 12, 16, 10, 0), chain())
    assert not (store2.get("nifty_spread") or {}).get("open")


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
