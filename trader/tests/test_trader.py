from datetime import date, datetime, timedelta

import pytest

from trader import config, indicators, risk
from trader.broker import Broker
from trader.store import Store
from trader.strategies import ExpiryZone, NiftyIntraday, BankNiftyCredit, CrudeMini, GoldPetal, NiftyCredit, UsdInr, ValueAdjust


def candles(closes, rng=10):
    start = datetime(2026, 12, 15) - timedelta(days=len(closes) - 1)      # the last candle is yesterday
    return [{"date": start + timedelta(days=i), "open": c, "high": c + rng, "low": c - rng, "close": c}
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
        for k in range(23000, 28000, 50):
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
    assert c[0][0]["strike"] == 27000 and c[0][0]["instrument_type"] == "CE"


def test_fake_vix_rank_is_mid_range():
    rows = FakeKite().historical_data(NiftyCredit.VIX_TOKEN, None, None, "day")
    assert NiftyCredit.iv_rank([r["close"] for r in rows]) == pytest.approx(0.5625)


def test_iv_rank():
    assert NiftyCredit.iv_rank([10.0] * 50 + [20.0] * 49 + [15.0]) == pytest.approx(0.5)
    assert NiftyCredit.iv_rank([15.0] * 10) is None


def test_gold_size_respects_risk():
    lots = GoldPetal.size(280)                         # 1.5 x 280 = 420 a lot; 8000 / 420 -> 19, at most 10
    assert lots == 10 and lots * 420 <= config.MAX_RISK_PER_TRADE
    assert GoldPetal.size(6000) == 0                   # too volatile for the limit


class FakeKite:
    def __init__(self):
        self.prices = {}            # symbol -> (bid, ask)
        self.closes = [25000 + 10 * i for i in range(80)]
        self.vix = [10.0] * 100 + [18.0] * 100 + [14.5] * 50               # 14.5 in a 10-18 range: rank 0.56

    def historical_data(self, token, frm, to, interval, continuous=False):
        return candles(self.vix if token == NiftyCredit.VIX_TOKEN else self.closes, getattr(self, "rng", 10))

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


def test_credit_time_exit_at_21_days_and_cost_filter():
    kite, store = FakeKite(), Store(None, "paper")
    S, L = sym(24750, "PE"), sym(24650, "PE")
    kite.prices = {S: (60, 61), L: (34, 35)}
    strat = NiftyCredit(kite, Broker(kite, store, live=False), store)
    strat.step(datetime(2026, 12, 16, 10, 0), chain())
    kite.prices = {S: (50, 51), L: (30, 31)}                           # no target hit
    strat.step(datetime(2027, 1, 5, 10, 0), chain())                   # 22 days left: hold
    assert store.get("nifty_spread")["open"]
    strat.step(datetime(2027, 1, 6, 10, 0), chain())                   # 21 days left: out
    assert store.get("nifty_spread")["last_pnl"] == pytest.approx((25 - 21) * 65)
    # a credit of 15 x 65 = 975: costs of 160 are 16% of it -> skipped
    kite2, store2 = FakeKite(), Store(None, "paper")
    kite2.prices = {S: (50, 51), L: (35, 36), sym(24700, "PE"): (42, 43)}   # w50 credit 7: too thin
    NiftyCredit(kite2, Broker(kite2, store2, live=False), store2).step(datetime(2026, 12, 16, 10, 0), chain())
    assert not (store2.get("nifty_spread") or {}).get("open")


def test_banknifty_uses_its_own_chain():
    bn = [{"name": "BANKNIFTY", "segment": "NFO-OPT", "instrument_type": "PE", "strike": float(k), "expiry": EXP_MONTH,
           "tradingsymbol": f"BN{k}PE", "exchange": "NFO", "lot_size": 30, "tick_size": 0.05, "instrument_token": k}
          for k in range(50000, 60000, 100)]
    assert BankNiftyCredit.pick_expiry(chain() + bn, date(2026, 12, 16)) == EXP_MONTH
    c = BankNiftyCredit.candidates(chain() + bn, EXP_MONTH, 57000, 2000, "up")
    assert [(s["strike"], l["strike"], w) for s, l, w in c] == [(55400, 55300, 100), (55400, 55200, 200)]


class NoGttBroker(Broker):
    def stop_gtt(self, *a, **k):
        raise RuntimeError("GTT not supported for CDS")


def test_usdinr_without_gtt_watches_its_stop():
    kite, store = FakeKite(), Store(None, "paper")
    kite.closes = [84 + 0.02 * i for i in range(80)]    # uptrend
    kite.rng = 0.1                                      # ATR 0.2: 1.5 x 0.2 x 1000 = 300 a lot
    cds = [{"name": "USDINR", "segment": "CDS-FUT", "expiry": date(2027, 1, 27), "tradingsymbol": "USDINR27JANFUT",
            "exchange": "CDS", "lot_size": 1, "tick_size": 0.0025, "instrument_token": 2}]
    kite.prices = {"USDINR27JANFUT": (85.6, 85.6025)}
    u = UsdInr(kite, NoGttBroker(kite, store, live=False), store)
    u.step(datetime(2026, 12, 16, 10, 5), cds)
    st = store.get("usdinr")
    assert st["open"] and st["gtt"] is None and 1 <= st["qty"] <= UsdInr.MAX_LOTS
    assert st["risk"] <= config.MAX_RISK_PER_TRADE
    kite.prices = {"USDINR27JANFUT": (st["stop"] - 0.01, st["stop"])}   # same day, at 11:00: the watch exits
    u.step(datetime(2026, 12, 16, 11, 0), cds)
    assert not store.get("usdinr")["open"] and store.get("usdinr")["last_pnl"] < 0


def test_crude_sizing_uses_barrels():
    assert CrudeMini.size(130) == 3                    # 1.5 x 130 x 10 = 1950 a lot; 8000 -> 4, at most 3
    assert CrudeMini.size(245) == 2                    # 3675 a lot (crude in Dec 2026): 2
    assert CrudeMini.size(600) == 0                    # 9000 a lot: over the limit


def test_silver_micro_is_one_lot_or_none():
    from trader.strategies import ALL_NAMES, SilverMicro
    assert SilverMicro.size(5267) == 1 and SilverMicro.size(2000) == 1     # 7900 a lot; never more than 1
    assert SilverMicro.size(5400) == 0                                     # 8100 a lot: over the limit
    assert "silver_micro" in ALL_NAMES and "silver_micro" in config.STRATEGIES
    mcx = [{"name": n, "segment": "MCX-FUT", "expiry": datetime(2027, 2, 26).date(), "tradingsymbol": n}
           for n in ("SILVER", "SILVERM", "SILVERMIC")]
    assert SilverMicro.pick_contract(mcx, datetime(2026, 12, 28).date())["name"] == "SILVERMIC"


def test_kite_calls_use_ipv4_only():
    import socket
    import urllib3.util.connection as c
    import trader.main  # noqa: F401  (sets the flag on import)
    assert c.allowed_gai_family() == socket.AF_INET


def test_intraday_multi_timeframe_round_trip():
    kite, store = FakeKite(), Store(None, "paper")
    kite.closes = [25000 + 25 * i for i in range(80)]           # every timeframe up, last bar a breakout
    nfo = chain()
    ce = f"NIFTY{EXP_WEEK:%y%m%d}25750CE"
    kite.prices = {ce: (139, 140)}
    s = NiftyIntraday(kite, Broker(kite, store, live=False), store)
    assert NiftyIntraday.pick_expiry(nfo, date(2026, 12, 16)) == EXP_WEEK
    assert NiftyIntraday.pick_expiry(nfo, date(2026, 12, 21)) == EXP_MONTH      # 1 day left: next one
    s.step(datetime(2026, 12, 16, 10, 0), nfo)
    st = store.get("nifty_intraday")
    assert st["open"] and st["inst"]["tradingsymbol"] == ce and st["entry"] == 140
    assert st["r"] == pytest.approx(35) and st["target"] == pytest.approx(210) and st["risk"] <= config.MAX_RISK_PER_TRADE
    s.step(datetime(2026, 12, 16, 10, 1), nfo)                   # same bar: nothing new
    kite.prices = {ce: (176, 177)}                               # +1R: stop to breakeven
    s.step(datetime(2026, 12, 16, 10, 2), nfo)
    assert store.get("nifty_intraday")["stop"] == 140
    kite.prices = {ce: (211, 212)}                               # target
    s.step(datetime(2026, 12, 16, 10, 3), nfo)
    st = store.get("nifty_intraday")
    assert not st["open"] and st["last_pnl"] == pytest.approx((211 - 140) * 65) and st["trades"] == 1


def test_intraday_needs_agreement_and_squares_off():
    kite, store = FakeKite(), Store(None, "paper")
    kite.closes = [25000] * 80                                   # flat: no signal
    s = NiftyIntraday(kite, Broker(kite, store, live=False), store)
    s.step(datetime(2026, 12, 16, 10, 0), chain())
    assert not (store.get("nifty_intraday") or {}).get("open")
    kite.closes = [25000 + 25 * i for i in range(80)]
    ce = f"NIFTY{EXP_WEEK:%y%m%d}25750CE"
    kite.prices = {ce: (139, 140)}
    store.put("nifty_intraday", {})
    s.step(datetime(2026, 12, 16, 11, 0), chain())
    kite.prices = {ce: (145, 146)}
    s.step(datetime(2026, 12, 16, 15, 10), chain())             # 15:10: flat
    st = store.get("nifty_intraday")
    assert not st["open"] and st["last_pnl"] == pytest.approx(5 * 65)


def test_mirror_is_off_without_supabase():
    from trader.store import Mirror
    assert Mirror(None, None).base is None
    assert Mirror("https://x.supabase.co/", "k").base == "https://x.supabase.co/rest/v1"


class FakeLiveKite(FakeKite):
    """Live order path: the order fills only after it is re-priced to the touch."""
    def __init__(self):
        super().__init__()
        self.orders, self.modified = {}, []

    def place_order(self, **o):
        self.orders["1"] = dict(o, status="OPEN")
        return "1"

    def modify_order(self, variety, order_id, price):
        self.modified.append(price)
        self.orders[order_id].update(price=price, status="COMPLETE")

    def order_history(self, oid):
        o = self.orders[oid]
        return [{"status": o["status"], "average_price": o["price"], "filled_quantity": 0}]


def test_live_order_chases_the_price(monkeypatch):
    import trader.broker as b
    monkeypatch.setattr(b.time, "sleep", lambda s: None)
    kite, store = FakeLiveKite(), Store(None, "live")
    ce = f"NIFTY{EXP_WEEK:%y%m%d}25750CE"
    kite.prices = {ce: (141, 142)}
    inst = {"tradingsymbol": ce, "exchange": "NFO", "tick_size": 0.05}
    fill = Broker(kite, store, live=True).buy(inst, 65, 140, "MIS", "t")
    assert fill == 142 and kite.modified == [142]


def test_sample_trade_paper():
    from trader.main import sample_trade
    kite, store = FakeKite(), Store(None, "paper")
    pe = f"NIFTY{EXP_WEEK:%y%m%d}25750PE"
    kite.prices = {pe: (120, 121)}
    sample_trade(kite, Broker(kite, store, live=False), store, chain(), datetime(2026, 12, 17, 9, 25))
    ev = [e for e in store.events if e["kind"] == "sample_trade"][0]["detail"]
    assert ev["ok"] and ev["symbol"] == pe and ev["pnl_before_costs"] == pytest.approx(-65)
    sample_trade(kite, Broker(kite, store, live=False), store, chain(), datetime(2026, 12, 17, 9, 30))
    assert len([e for e in store.events if e["kind"] == "sample_trade"]) == 1         # once a day


def test_budget_fixed_risk_and_bench_on_evidence():
    from trader.strategies import budget, record_result
    store = Store(None, "paper")
    for _ in range(30):
        record_result(store, "x", 1500, 2500)
    assert budget(store, "x", 2500) == 2500                      # no upsizing after a winning streak
    store.put("dd_mult", 0.5)
    assert budget(store, "x", 2500) == 1250                      # account drawdown halves it
    store.put("dd_mult", 1.0)
    for _ in range(49):
        record_result(store, "y", -1000, 2500)
    assert budget(store, "y", 2500) == 2500                      # 49 trades: not enough to judge
    record_result(store, "y", -1200, 2500)
    assert budget(store, "y", 2500) == 0                         # 50 trades, clearly negative: benched
    assert any(e["kind"] == "strategy_benched" for e in store.events)



def test_sample_trade_commodity():
    from trader.main import sample_trade
    kite, store = FakeKite(), Store(None, "paper")
    mcx = [{"name": "GOLDPETAL", "segment": "MCX-FUT", "expiry": date(2027, 1, 30), "tradingsymbol": "GOLDPETAL27JANFUT",
            "exchange": "MCX", "lot_size": 1, "tick_size": 1.0, "instrument_token": 1}]
    kite.prices = {"GOLDPETAL27JANFUT": (12672, 12674)}
    sample_trade(kite, Broker(kite, store, live=False), store, mcx, datetime(2026, 12, 16, 16, 0), commodity=True)
    ev = [e for e in store.events if e["kind"] == "sample_trade"][0]["detail"]
    assert ev["ok"] and ev["qty"] == 1 and ev["pnl_before_costs"] == -2


def test_main_loop_runs_one_full_pass_without_errors(monkeypatch):
    import trader.main as tm

    class Stop(Exception):
        pass

    class K(FakeKite):
        def __init__(self, api_key=None):
            super().__init__()
            self.prices = {}

        def set_access_token(self, t):
            pass

        def instruments(self, ex):
            return chain() if ex == "NFO" else []

        def quote(self, keys):
            return {k: {"last_price": 100.0, "depth": {"buy": [{"price": 99}], "sell": [{"price": 101}]}} for k in keys}

    events = []
    real_store = tm.Store

    def store_factory(*a, **k):
        s = real_store(None, "paper")
        events.append(s)
        return s

    monkeypatch.setattr(tm, "KiteConnect", K)
    monkeypatch.setattr(tm, "Store", store_factory)
    monkeypatch.setattr(tm, "todays_token", lambda *a: "tok123456")
    monkeypatch.setattr(tm, "outbound_ip", lambda: "1.2.3.4")
    monkeypatch.setattr(tm, "_connect", lambda: None)
    monkeypatch.setattr(tm.time, "sleep", lambda s: (_ for _ in ()).throw(Stop()))

    class FixedDT:
        @staticmethod
        def now(tz=None):
            return datetime(2026, 12, 16, 10, 5)
    monkeypatch.setattr(tm, "datetime", FixedDT)
    with pytest.raises(Stop):
        tm.main()
    errors = [e for e in events[0].events if e["kind"] == "error"]
    assert not errors, errors


def test_three_day_veto_and_wide_legs():
    from trader.strategies import against_3day, spread_frac
    up = candles([100 + i for i in range(10)])
    assert not against_3day(up, "up")
    broke = up + [{"date": up[-1]["date"], "open": 90, "high": 95, "low": 70, "close": 80}]
    assert against_3day(broke, "up") and not against_3day(broke, "down")
    assert spread_frac({"depth": {"buy": [{"price": 95}], "sell": [{"price": 100}]}}) == pytest.approx(0.05)
    kite, store = FakeKite(), Store(None, "paper")
    S, L = sym(24750, "PE"), sym(24650, "PE")
    kite.prices = {S: (55, 61), L: (34, 35), sym(24700, "PE"): (40, 48)}      # short leg 10% wide: skipped
    NiftyCredit(kite, Broker(kite, store, live=False), store).step(datetime(2026, 12, 16, 10, 0), chain())
    assert not (store.get("nifty_spread") or {}).get("open")


def test_intraday_skips_expiry_day():
    kite, store = FakeKite(), Store(None, "paper")
    kite.closes = [25000 + 25 * i for i in range(80)]
    kite.prices = {f"NIFTY{EXP_MONTH:%y%m%d}25750CE": (139, 140)}
    NiftyIntraday(kite, Broker(kite, store, live=False), store).step(datetime(2026, 12, 22, 10, 0), chain())
    assert not (store.get("nifty_intraday") or {}).get("open")


class ZoneKite(FakeKite):
    """One option (token 25900) with a base at 20 that a later bar took to 70 (3.5x) in the past sessions."""
    def historical_data(self, token, frm, to, interval, continuous=False):
        if interval != "15minute":
            return super().historical_data(token, frm, to, interval, continuous)
        if token != 25900:
            return []
        d = datetime(2026, 12, 18, 13, 0)
        return [{"date": d, "open": 25, "high": 26, "low": 20, "close": 22},
                {"date": d + timedelta(minutes=15), "open": 22, "high": 70, "low": 22, "close": 65},
                {"date": datetime(2026, 12, 22, 9, 15), "open": 40, "high": 41, "low": 5, "close": 40}]


def test_expiry_zone_buys_the_return_to_the_base():
    kite, store = ZoneKite(), Store(None, "paper")
    s = ExpiryZone(kite, Broker(kite, store, live=False), store)
    ce = f"NIFTY{EXP_WEEK:%y%m%d}25900CE"
    s.step(datetime(2026, 12, 16, 10, 0), chain())                   # not an expiry day: nothing
    assert store.get("expiry_zone") is None
    assert ExpiryZone.zone(kite.historical_data(25900, None, None, "15minute"), EXP_WEEK) == 20
    kite.prices = {ce: (40, 41)}
    s.step(datetime(2026, 12, 22, 9, 25), chain())                   # scan; above the zone: armed
    st = store.get("expiry_zone")
    assert [z["inst"]["tradingsymbol"] for z in st["zones"]] == [ce] and not st["open"]
    kite.prices = {ce: (20.5, 21)}                                   # back into 20-22: buy
    s.step(datetime(2026, 12, 22, 10, 0), chain())
    st = store.get("expiry_zone")
    assert st["open"] and st["entry"] == 21 and st["stop"] == pytest.approx(14.7) and st["target"] == pytest.approx(33.6)
    kite.prices = {ce: (34, 35)}
    s.step(datetime(2026, 12, 22, 11, 0), chain())
    st = store.get("expiry_zone")
    assert not st["open"] and st["last_pnl"] == pytest.approx(13 * 65) and st["trades"] == 1


def test_expiry_zone_needs_a_return_not_a_contract_already_inside():
    kite, store = ZoneKite(), Store(None, "paper")
    s = ExpiryZone(kite, Broker(kite, store, live=False), store)
    ce = f"NIFTY{EXP_WEEK:%y%m%d}25900CE"
    kite.prices = {ce: (20.5, 21)}                                   # inside the zone from the first look
    s.step(datetime(2026, 12, 22, 9, 25), chain())
    s.step(datetime(2026, 12, 22, 9, 30), chain())
    assert not store.get("expiry_zone")["open"]


class VAKite(FakeKite):
    """Nifty at 25751, opened at 25650 (up 101): only the call side is in play."""
    def quote(self, keys):
        out = {}
        for k in keys:
            if k == "NSE:NIFTY 50":
                out[k] = {"last_price": 25751.0, "ohlc": {"open": 25650.0}}
            elif k.split(":", 1)[1] in self.prices:
                bid, ask = self.prices[k.split(":", 1)[1]]
                out[k] = {"last_price": (bid + ask) / 2, "depth": {"buy": [{"price": bid}], "sell": [{"price": ask}]}}
        return out


def test_value_adjust_buys_a_call_cheap_against_its_mirror_and_the_days_skew():
    kite, store = VAKite(), Store(None, "paper")
    s = ValueAdjust(kite, Broker(kite, store, live=False), store)
    w = lambda k, t: f"NIFTY{EXP_WEEK:%y%m%d}{k}{t}"
    ce = w(25900, "CE")
    kite.prices = {ce: (19.5, 20), w(25600, "PE"): (21.5, 22.5), w(25650, "PE"): (23, 24)}
    s.step(datetime(2026, 12, 16, 10, 0), chain())                   # not expiry day
    assert store.get("value_adjust") is None
    s.step(datetime(2026, 12, 22, 10, 0), chain())                   # 10% under the mirror: the day's normal skew
    st = store.get("value_adjust")
    assert not st["open"] and st["base"]["CE"] == [pytest.approx(0.1)]
    s.step(datetime(2026, 12, 22, 10, 0, 30), chain())               # same minute: no second scan
    kite.prices.update({w(25600, "PE"): (29.5, 30.5), w(25650, "PE"): (31.5, 32.5)})
    s.step(datetime(2026, 12, 22, 10, 1), chain())                   # now 50% under, 40 points over the skew: buy
    st = store.get("value_adjust")
    assert st["open"] and st["entry"] == 20 and st["stop"] == 16 and st["target"] == 30
    kite.prices[ce] = (24.5, 25)
    s.step(datetime(2026, 12, 22, 10, 5), chain())
    assert store.get("value_adjust")["stop"] == 20                   # +20%: stop to the entry
    kite.prices[ce] = (30, 30.5)
    s.step(datetime(2026, 12, 22, 10, 9), chain())
    st = store.get("value_adjust")
    assert not st["open"] and st["last_pnl"] == pytest.approx(10 * 65) and st["trades"] == 1


def test_value_adjust_needs_the_market_to_move_its_way():
    kite, store = VAKite(), Store(None, "paper")
    s = ValueAdjust(kite, Broker(kite, store, live=False), store)
    w = lambda k, t: f"NIFTY{EXP_WEEK:%y%m%d}{k}{t}"
    kite.prices = {w(25600, "PE"): (5, 5.5), w(25850, "CE"): (39.5, 40), w(25900, "CE"): (39.5, 40)}
    for m in range(5):                                               # puts look very cheap, but Nifty is up: no put
        s.step(datetime(2026, 12, 22, 10, m), chain())
    assert not store.get("value_adjust")["open"]


class MarginKite:
    def __init__(self, net, span=0.0, exposure=0.0):
        self.net, self.span, self.exposure = net, span, exposure

    def margins(self):
        return {"equity": {"net": self.net, "available": {"live_balance": self.net},
                           "utilised": {"span": self.span, "exposure": self.exposure}},
                "commodity": {"net": 0, "available": {}, "utilised": {}}}

    def positions(self):
        return {"day": [], "net": []}


def test_equity_counts_blocked_margin():
    from trader import risk
    # a spread on: 60k blocked as span + exposure, so Zerodha's net shows only 40k; the account is still 1L
    assert risk.equity(MarginKite(40000, span=45000, exposure=15000)) == pytest.approx(100000)


def test_drawdown_ignores_a_suspect_read_and_floor_does_not_halt_on_it(monkeypatch):
    from trader import risk
    monkeypatch.setattr(config, "LIVE", True)
    store = Store(None, "paper")
    risk.update_drawdown(MarginKite(99897.5), store)
    assert store.get("equity_peak") == pytest.approx(99897.5) and float(store.get("dd_mult") or 1.0) == 1.0
    risk.update_drawdown(MarginKite(12862.5), store)            # the 16 Dec misread
    assert store.get("equity_peak") == pytest.approx(99897.5) and float(store.get("dd_mult") or 1.0) == 1.0
    assert not risk.can_open(MarginKite(12862.5), store, "nifty_spread", 1000, 0)
    assert not store.get("halted")
    # a real, gradual drawdown still halves the sizing and the floor still halts
    risk.update_drawdown(MarginKite(79000), store)
    assert float(store.get("dd_mult")) == 0.5
    assert not risk.can_open(MarginKite(54000), store, "nifty_spread", 1000, 0)
    assert store.get("halted")


def test_equity_counts_bought_option_premium():
    from trader import risk

    class K(MarginKite):
        def margins(self):
            m = super().margins()
            m["equity"]["utilised"]["option_premium"] = 87035.0
            return m

        def positions(self):
            return {"day": [], "net": [{"exchange": "NFO", "tradingsymbol": "NIFTY26DEC25000CE", "quantity": 650,
                                        "multiplier": 1, "average_price": 133.9}]}
    # 16 Dec: the owner's own option buys used 87,035; net showed 12,862.5. The account is still about 1L
    assert risk.equity(K(12862.5)) == pytest.approx(99897.5)


def test_limits_grow_with_profits():
    from trader import risk
    from trader.strategies import budget
    store = Store(None, "paper")
    risk.update_drawdown(MarginKite(130000), store)              # 30k of profit on the 1L start
    assert float(store.get("size_mult")) == pytest.approx(1.3)
    assert budget(store, "nifty_spread", 4000) == pytest.approx(5200)
    assert risk.can_open(MarginKite(130000), store, "x", 10300, 0)         # fits the grown 10,400 cap
    assert not risk.can_open(MarginKite(130000), store, "x", 10500, 0)
    risk.update_drawdown(MarginKite(500000), store)               # one odd reading changes nothing
    assert float(store.get("size_mult")) == pytest.approx(1.3) and store.get("equity_peak") == 130000
    risk.update_drawdown(MarginKite(131000), store)
    for _ in range(3):                                            # three in a row: it is real
        assert float(store.get("size_mult")) == pytest.approx(1.3)
        risk.update_drawdown(MarginKite(500000), store)
    assert float(store.get("size_mult")) == pytest.approx(config.MAX_GROW)
    assert [e["kind"] for e in store.events].count("equity_jump") == 2


def test_order_call_retries_an_ip_refusal_on_a_new_connection():
    store = Store(None, "paper")

    class K:
        reqsession = None
        n = 0

        def place_order(self, **kw):
            self.n += 1
            if self.n < 3:
                raise Exception("IP (208.77.246.242) is not allowed to place orders for this app.")
            return "oid1"
    k = K()
    assert Broker(k, store, live=True).call(k.place_order, tradingsymbol="X") == "oid1" and k.n == 3
    assert k.reqsession is not None


def test_day_loss_counts_only_the_traders_own_symbols():
    from trader import risk
    store = Store(None, "paper")

    class K:
        def positions(self):
            return {"day": [{"tradingsymbol": "OWNERS", "m2m": -14453}, {"tradingsymbol": "MINE", "m2m": -200}]}
    assert risk.day_pnl(K(), store) == 0
    store.put("my_symbols", ["MINE"])
    assert risk.day_pnl(K(), store) == -200


def test_equity_ignores_negative_premium_from_options_sold():
    from trader import risk

    class K(MarginKite):
        def margins(self):
            m = super().margins()
            m["equity"]["utilised"]["option_premium"] = -132645.25     # 17 Dec: the owner sold his options
            return m
    assert risk.equity(K(133791.35)) == pytest.approx(133791.35)


def test_flat_market_sells_a_put_spread_a_full_move_out():
    kite, store = FakeKite(), Store(None, "paper")
    kite.closes = [25000] * 80                                       # no trend
    em = NiftyCredit.expected_move(25751, 14.5, 42)                  # ~1267: 1.0 EM -> short 24500
    S, L = sym(24500, "PE"), sym(24400, "PE")
    kite.prices = {S: (45, 46), L: (24, 25), sym(24450, "PE"): (35, 36)}    # w100 credit 20: 80 x 65 = 5200 a lot
    NiftyCredit(kite, Broker(kite, store, live=False), store).step(datetime(2026, 12, 16, 10, 0), chain())
    st = store.get("nifty_spread")
    assert st["open"] and st["direction"] == "neutral" and st["short"]["tradingsymbol"] == S
    assert abs(24500 - (25751 - em)) < 50


def test_spread_takes_several_lots_when_the_cap_allows():
    kite, store = FakeKite(), Store(None, "paper")
    store.put("size_mult", 2.0)                                      # cap 7500 x 2 = 15000
    S, L = sym(24750, "PE"), sym(24650, "PE")
    kite.prices = {S: (60, 61), L: (34, 35), sym(24700, "PE"): (47, 48)}    # 4875 a lot -> 3 lots
    NiftyCredit(kite, Broker(kite, store, live=False), store).step(datetime(2026, 12, 16, 10, 0), chain())
    st = store.get("nifty_spread")
    assert st["qty"] == 3 * 65 and st["risk"] == pytest.approx(3 * 4875)


def _crude_mcx():
    return [{"name": "CRUDEOILM", "segment": "MCX-FUT", "expiry": date(2027, 1, 18), "tradingsymbol": "CRUDEOILM27JANFUT",
             "exchange": "MCX", "lot_size": 1, "tick_size": 1.0, "instrument_token": 9}]


class CrudeKite(FakeKite):
    def historical_data(self, token, frm, to, interval, continuous=False):
        days = [datetime(2026, 12, 18) - timedelta(days=29 - i) for i in range(30)]
        rows = [{"date": d, "open": 7500, "high": 7550, "low": 7450, "close": 7500} for d in days]   # ATR 100
        rows[-1]["high"] = 7580                                       # Friday 18 Dec's high
        return rows


def test_forecast_waits_for_the_price_then_trades():
    from trader.strategies import Forecast, FORECAST_CALLS
    calls = [c for c in FORECAST_CALLS if c["id"] == "crude_dec25"]
    kite, store = CrudeKite(), Store(None, "paper")
    kite.prices = {"CRUDEOILM27JANFUT": (7544, 7545)}
    f = Forecast(kite, Broker(kite, store, live=False), store, calls)
    f.step(datetime(2026, 12, 20, 10, 0), _crude_mcx())               # before the window: nothing
    assert not store.get("forecast_crude_dec25")
    f.step(datetime(2026, 12, 21, 9, 30), _crude_mcx())               # above the previous day's low: waits
    st = store.get("forecast_crude_dec25")
    assert not st.get("open") and not st.get("done")
    kite.prices = {"CRUDEOILM27JANFUT": (7440, 7441)}                  # breaks the 7450 low: confirmed
    f.step(datetime(2026, 12, 21, 11, 15), _crude_mcx())
    st = store.get("forecast_crude_dec25")
    # stop ~7595: ~155 points x 10 = ~1550 a lot -> 4 lots (its max) under 8000; room to 7087 is 353 >= 2 x 155
    assert st["open"] and st["stop"] == pytest.approx(7595, abs=1) and st["qty"] == 4
    assert st["target"] == pytest.approx(7580 * 0.935)
    kite.prices = {"CRUDEOILM27JANFUT": (7086, 7087)}                  # target reached
    f.step(datetime(2026, 12, 23, 14, 0), _crude_mcx())
    st = store.get("forecast_crude_dec25")
    assert not st["open"] and st["last_pnl"] == pytest.approx((7440 - 7087) * 10 * 4)
    assert store.get("stats")["forecast"]["wins"] == 1


def test_forecast_deadline_and_too_little_room():
    from trader.strategies import Forecast, FORECAST_CALLS
    calls = [c for c in FORECAST_CALLS if c["id"] == "crude_dec25"]
    kite, store = CrudeKite(), Store(None, "paper")
    kite.prices = {"CRUDEOILM27JANFUT": (7440, 7441)}
    f = Forecast(kite, Broker(kite, store, live=False), store, calls)
    f.step(datetime(2026, 12, 21, 9, 30), _crude_mcx())
    assert store.get("forecast_crude_dec25")["open"]
    f.step(datetime(2026, 12, 26, 10, 0), _crude_mcx())               # past the end day: out
    assert not store.get("forecast_crude_dec25")["open"]
    kite2, store2 = CrudeKite(), Store(None, "paper")
    kite2.prices = {"CRUDEOILM27JANFUT": (7200, 7201)}                  # 113 left to the target vs 395 of risk
    Forecast(kite2, Broker(kite2, store2, live=False), store2, calls).step(datetime(2026, 12, 21, 9, 30), _crude_mcx())
    st = store2.get("forecast_crude_dec25")
    assert not st.get("open") and not st.get("done")


def test_forecast_skips_when_already_wrong():
    from trader.strategies import Forecast, FORECAST_CALLS
    calls = [c for c in FORECAST_CALLS if c["id"] == "crude_dec25"]
    kite, store = CrudeKite(), Store(None, "paper")
    kite.prices = {"CRUDEOILM27JANFUT": (7620, 7621)}                  # above the 18 Dec high + buffer
    Forecast(kite, Broker(kite, store, live=False), store, calls).step(datetime(2026, 12, 21, 9, 30), _crude_mcx())
    st = store.get("forecast_crude_dec25")
    assert st["done"] and not st.get("open")


def test_gtt_fired_reads_the_status():
    from trader.strategies import gtt_fired

    class K:
        def get_gtt(self, gid):
            return {"status": {"1": "active", "2": "triggered"}[gid]}
    assert gtt_fired(K(), "1") is False and gtt_fired(K(), "2") is True
    assert gtt_fired(K(), None) is None and gtt_fired(K(), "paper") is None


def test_ip_alert_against_last_accepted_ip():
    from trader.main import check_ip
    store = Store(None, "paper")
    alerts = lambda: [e for e in store.events if e["kind"] == "ALERT_ip_changed"]
    check_ip(store, "106.219.123.30")              # the whitelisted one: quiet
    assert not alerts()
    check_ip(store, "106.219.120.57")              # moved after a restart: alert, once
    check_ip(store, "106.219.120.57")
    assert len(alerts()) == 1 and alerts()[0]["detail"]["new"] == "106.219.120.57"
    store.put("good_ip", "106.219.120.57")         # an order filled from it: it is now the reference
    check_ip(store, "106.219.120.57")
    assert len(alerts()) == 1


def test_trend_future_retries_after_an_ip_refusal():
    from datetime import datetime
    from trader.strategies import UsdInr
    store = Store(None, "paper")
    s = UsdInr.__new__(UsdInr)
    s.store, s.name = store, "usdinr"
    store.put("usdinr", {"open": True, "gtt": 1})
    calls = []
    def manage(st, now):
        calls.append(now)
        if len(calls) == 1:
            raise RuntimeError("IP (1.2.3.4) is not allowed to place orders for this app")
    s.manage = manage
    t = datetime(2026, 12, 23, 10, 0)
    with pytest.raises(RuntimeError):
        s.step(t, [])
    s.step(datetime(2026, 12, 23, 10, 5), [])      # too soon
    assert len(calls) == 1
    s.step(datetime(2026, 12, 23, 10, 16), [])     # retried
    s.step(datetime(2026, 12, 23, 10, 40), [])     # done for the day
    assert len(calls) == 2


def test_account_snapshot_splits_owner_and_bot():
    from trader.risk import account_snapshot
    class K:
        def positions(self):
            return {"net": [
                {"tradingsymbol": "GOLDPETAL26DECFUT", "quantity": -10, "average_price": 12566, "last_price": 12453, "pnl": 1130, "realised": 0},
                {"tradingsymbol": "NIFTY26DEC25300CE", "quantity": 0, "average_price": 100, "last_price": 180, "pnl": 52000, "realised": 52000}]}
    store = Store(None, "paper")
    store.put("my_symbols", ["GOLDPETAL26DECFUT"])
    account_snapshot(K(), store)
    account_snapshot(K(), store)            # unchanged: logged once
    ev = [e for e in store.events if e["kind"] == "account"]
    assert len(ev) == 1 and ev[0]["detail"]["owner_pnl"] == 52000 and ev[0]["detail"]["bot_pnl"] == 1130


class BreakoutKite(FakeKite):
    """60 flat days (7450-7550, ATR 100), then the closes in 'after'."""
    after: list = []

    def historical_data(self, token, frm, to, interval, continuous=False):
        closes = [7500] * 60 + list(self.after)
        end = to.date() - timedelta(days=1)
        return [{"date": datetime(end.year, end.month, end.day) - timedelta(days=len(closes) - 1 - i), "open": c,
                 "high": c + 50, "low": c - 50, "close": c} for i, c in enumerate(closes)]


def _breakout(after, px):
    from trader.strategies import CrudeBreakout
    kite, store = BreakoutKite(), Store(None, "paper")
    kite.after, kite.prices = after, {"CRUDEOILM27JANFUT": px, "CRUDEOILM27FEBFUT": px}
    mcx = _crude_mcx() + [dict(_crude_mcx()[0], expiry=date(2027, 2, 18), tradingsymbol="CRUDEOILM27FEBFUT")]
    return kite, store, CrudeBreakout(kite, Broker(kite, store, live=False), store), mcx


@pytest.mark.parametrize("close,direction", [(7650, "up"), (7350, "down")])
def test_crude_breakout_follows_the_side_that_breaks(close, direction):
    kite, store, s, mcx = _breakout([close], (close, close + 1))
    s.step(datetime(2026, 12, 24, 10, 0), mcx)                         # before 28 Dec: nothing at all
    assert not store.get("crude_breakout")
    s.step(datetime(2026, 12, 28, 10, 0), mcx)
    st = store.get("crude_breakout")
    assert st["open"] and st["direction"] == direction and st["tries"] == 1
    assert (st["stop"] < st["entry"]) == (direction == "up")


def test_crude_breakout_waits_inside_the_range_and_after_a_fake():
    for after, px in (([], (7500, 7501)), ([7650], (7500, 7501))):      # no break; broke, but back inside
        _, store, s, mcx = _breakout(after, px)
        s.step(datetime(2026, 12, 28, 10, 0), mcx)
        assert not store.get("crude_breakout").get("open")
        assert any(e["kind"] == "forecast_waiting" for e in store.events)


def test_crude_breakout_stops_after_three_tries():
    _, store, s, mcx = _breakout([7650], (7650, 7651))
    store.put("crude_breakout", {"tries": 3})
    s.step(datetime(2026, 12, 28, 10, 0), mcx)
    assert not store.get("crude_breakout").get("open")


def test_crude_breakout_rolls_to_the_next_contract():
    kite, store, s, mcx = _breakout([7650], (7650, 7651))
    s.step(datetime(2026, 12, 28, 10, 0), mcx)
    kite.after = [7650 + 20 * i for i in range(20)]
    kite.prices = {k: (8030, 8031) for k in kite.prices}
    s.step(datetime(2027, 1, 16, 10, 0), mcx)                          # 2 days to expiry: out, side remembered
    st = store.get("crude_breakout")
    assert not st["open"] and st["roll"] == "up"
    s.step(datetime(2027, 1, 16, 10, 1), mcx)
    st = store.get("crude_breakout")
    assert st["open"] and st["inst"]["tradingsymbol"] == "CRUDEOILM27FEBFUT" and st["tries"] == 1 and "roll" not in st
    s.step(datetime(2027, 4, 7, 10, 0), mcx)                           # past the call's 100 days: out for good
    assert not store.get("crude_breakout")["open"]


def test_gtt_stop_fill_counts_in_the_record(monkeypatch):
    from trader.strategies import CrudeMini
    store = Store(None, "paper")
    s = CrudeMini(FakeKite(), None, store)
    monkeypatch.setattr(s, "_still_held", lambda st: False)
    s.manage({"open": True, "direction": "down", "inst": {}, "qty": 1, "entry": 7542, "stop": 7912, "risk0": 3947},
             datetime(2026, 12, 23, 10, 0))
    rec = store.get("stats")["crude_mini"]
    assert (rec["n"], rec["wins"], rec["loss_sum"]) == (1, 0, 3700)
    assert store.events[-1]["detail"]["pnl"] == -3700


def test_equity_with_a_booked_option_profit_and_a_new_option():
    """23 Dec 2026: 73,118 booked on a Sensex call, then 4 crude calls bought for 102,708. Still a ~211.5k account."""
    from trader.risk import equity_of
    m = {"equity": {"net": 108805.0, "utilised": {"option_premium": 102708.0 - 73118.0}}, "commodity": {}}
    pos = [{"exchange": "MCX", "tradingsymbol": "CRUDEOIL27JAN7700CE", "quantity": 4, "multiplier": 100, "average_price": 256.77},
           {"exchange": "BFO", "tradingsymbol": "SENSEX26D2483000CE", "quantity": 0, "multiplier": 1, "average_price": 0},
           {"exchange": "NSE", "tradingsymbol": "RELIANCE", "quantity": 5, "multiplier": 1, "average_price": 1400},
           {"exchange": "MCX", "tradingsymbol": "GOLDPETAL26DECFUT", "quantity": -10, "multiplier": 1, "average_price": 12566}]
    assert equity_of(m) == pytest.approx(138395)              # what Zerodha's field alone says
    assert equity_of(m, pos) == pytest.approx(211513)
    # a sold spread: 60 net premium is in the cash, and is owed until it closes
    spread = [{"exchange": "NFO", "tradingsymbol": "NIFTY26DEC25000PE", "quantity": -65, "multiplier": 1, "average_price": 100},
              {"exchange": "NFO", "tradingsymbol": "NIFTY26DEC24900PE", "quantity": 65, "multiplier": 1, "average_price": 40}]
    assert equity_of({"equity": {"net": 100000 + 60 * 65}}, spread) == pytest.approx(100000)


def _load_relay(monkeypatch, allow, key):
    import hashlib
    import importlib.util
    import pathlib
    monkeypatch.setenv("RELAY_ALLOW", allow)
    monkeypatch.setenv("RELAY_KEY_SHA256", hashlib.sha256(key.encode()).hexdigest())
    p = pathlib.Path(__file__).parent.parent / "relay" / "relay.py"
    spec = importlib.util.spec_from_file_location("relay_server", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_relay_server_tunnels_only_with_the_key_and_to_allowed_hosts(monkeypatch):
    import asyncio
    import base64

    async def run():
        async def echo(r, w):
            w.write(b"echo:" + await r.read(100))
            await w.drain()
            w.close()
        up = await asyncio.start_server(echo, "127.0.0.1", 0)
        target = f"127.0.0.1:{up.sockets[0].getsockname()[1]}"
        m = _load_relay(monkeypatch, target, "s3cret")
        srv = await asyncio.start_server(m.handle, "127.0.0.1", 0, limit=8192)
        port = srv.sockets[0].getsockname()[1]

        async def ask(host, key):
            r, w = await asyncio.open_connection("127.0.0.1", port)
            auth = f"Proxy-Authorization: Basic {base64.b64encode(f'bot:{key}'.encode()).decode()}\r\n" if key else ""
            w.write(f"CONNECT {host} HTTP/1.1\r\n{auth}\r\n".encode())
            head = await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 5)
            body = b""
            if b" 200 " in head:
                w.write(b"hi")
                body = await asyncio.wait_for(r.read(), 5)
            w.close()
            return head.split(b" ")[1], body
        out = [await ask(target, "s3cret"), await ask(target, "wrong"), await ask(target, None),
               await ask("example.com:443", "s3cret")]
        srv.close()
        up.close()
        return out
    assert asyncio.run(run()) == [(b"200", b"echo:hi"), (b"407", b""), (b"407", b""), (b"403", b"")]


def test_relay_route_follows_control_and_falls_back(monkeypatch):
    from trader import relay
    monkeypatch.setattr(relay, "state", {"addr": None, "up": False, "fails": 0, "proxies": {}})
    up = [True]
    monkeypatch.setattr(relay, "_reachable", lambda a: up[0])
    kite, store = FakeKite(), Store(None, "paper")
    assert not relay.update(kite, store, {"pause": False}) and kite.proxies == {}
    assert relay.update(kite, store, {"relay": "1.2.3.4:18443"})
    assert kite.proxies["https"].endswith("@1.2.3.4:18443")
    assert not relay.update(kite, store, {}) and kite.proxies                # Supabase didn't answer: keep it
    up[0] = False
    assert not relay.update(kite, store, {"relay": "1.2.3.4:18443"}) and not relay.bypassed()      # one blip
    relay.update(kite, store, {"relay": "1.2.3.4:18443"})
    assert relay.update(kite, store, {"relay": "1.2.3.4:18443"}) and kite.proxies == {} and relay.bypassed()
    assert [e["kind"] for e in store.events].count("ALERT_relay_down") == 1
    up[0] = True
    assert relay.update(kite, store, {"relay": "1.2.3.4:18443"}) and kite.proxies
    key = store.get("relay_key")
    assert key and all(key not in str(e) for e in store.events)              # only its hash is ever logged


def test_relay_key_is_not_copied_to_supabase():
    from trader import relay
    from trader.store import Mirror
    sent = []

    class M(Mirror):
        def _post(self, table, body, upsert=False):
            sent.append(str(body))
    store = Store(None, "paper", M("https://x", "k"))
    key = relay.ensure_key(store)
    assert sent and all(key not in s for s in sent)


def test_one_idea_at_risk_per_market():
    from trader.strategies import market_taken
    store = Store(None, "paper")
    store.put("crude_mini", {"open": True, "risk": 7900})
    assert market_taken(store, "crude_breakout", "2026-12-28")
    store.put("crude_mini", {"open": True, "risk": 0})                     # stop past the entry: adding is allowed
    assert market_taken(store, "crude_breakout", "2026-12-28") is None
    assert market_taken(store, "gold_petal", "2026-12-28") is None
    assert "waiting" in market_taken(store, "gold_petal", "2026-12-30")    # gold_jan's entry window
    store.put("forecast_gold_jan", {"done": True})
    assert market_taken(store, "gold_petal", "2026-12-30") is None
    store.put("forecast_gold_jan", {"done": True, "open": True, "risk": 4000})
    assert market_taken(store, "gold_petal", "2027-01-08")
    assert market_taken(store, "usdinr", "2026-12-30") is None


def test_breakout_does_not_open_beside_a_crude_trade_at_risk():
    _, store, s, mcx = _breakout([7650], (7650, 7651))
    store.put("crude_mini", {"open": True, "risk": 4000})
    s.step(datetime(2026, 12, 28, 10, 0), mcx)
    assert not store.get("crude_breakout").get("open") and store.events[-1]["kind"] == "blocked"


def test_no_trade_that_could_break_the_floor(monkeypatch):
    from trader import risk
    monkeypatch.setattr(config, "LIVE", True)
    store = Store(None, "live")
    assert risk.can_open(MarginKite(100000), store, "x", 8000, 9000)
    assert risk.can_open(MarginKite(72000), store, "x", 8000, 9000)            # 55,000 left with every stop hit
    assert not risk.can_open(MarginKite(71000), store, "x", 8000, 9000)
    assert "floor" in store.events[-1]["detail"]["reason"] and not store.get("halted")


def test_a_position_closed_by_someone_else_is_not_closed_again(monkeypatch):
    from trader import strategies
    monkeypatch.setattr(config, "LIVE", True)
    monkeypatch.setattr(strategies.time, "sleep", lambda s: None)
    held, span = {"net": []}, [0]

    class K:
        def positions(self):
            return held

        def margins(self):
            return {"equity": {"utilised": {"span": span[0]}}}

        def quote(self, keys):
            return {k: {"last_price": 12422} for k in keys}

    class B:
        live, calls = True, []

        def cancel_gtt(self, gid, tag):
            self.calls.append(("cancel", gid))

        def buy(self, *a):
            self.calls.append("buy")
    monkeypatch.setattr(strategies, "gtt_fired", lambda kite, gid: False)
    store, b = Store(None, "live"), B()
    st = {"open": True, "direction": "down", "inst": {"exchange": "MCX", "tradingsymbol": "GOLDPETAL26DECFUT"}, "qty": 10,
          "entry": 12566, "stop": 12766, "gtt": 7, "risk0": 3957}
    GoldPetal(K(), b, store).manage(dict(st), datetime(2026, 12, 29, 10, 0))
    assert b.calls == [("cancel", 7)]                       # the stop is dropped and nothing is bought
    ev = store.events[-1]
    assert ev["kind"] == "closed" and ev["detail"]["pnl"] == 1440 and not store.get("gold_petal")["open"]
    held["net"] = [{"tradingsymbol": "GOLDPETAL26DECFUT", "quantity": -10}]
    assert not strategies.position_gone(K(), st, "down")
    held["net"] = [{"tradingsymbol": "GOLDPETAL26DECFUT", "quantity": 0}]
    assert strategies.position_gone(K(), st, "down")
    held["net"], span[0] = [], 68398                        # an empty list while margin is in use is a bad reading
    b.calls.clear()
    with pytest.raises(RuntimeError):
        GoldPetal(K(), b, store).manage(dict(st), datetime(2026, 12, 29, 10, 0))
    assert b.calls == []                                    # so the stop stays


def test_metals_are_out_before_the_delivery_period(monkeypatch):
    from trader.strategies import SilverMicro
    assert (GoldPetal.EXIT_DAYS, SilverMicro.EXIT_DAYS, CrudeMini.EXIT_DAYS, UsdInr.EXIT_DAYS) == (7, 7, 3, 3)
    assert all(c.MIN_DAYS > c.EXIT_DAYS for c in (GoldPetal, SilverMicro, CrudeMini, UsdInr))
    s, out = SilverMicro(FakeKite(), None, Store(None, "paper")), []
    monkeypatch.setattr(s, "_signal", lambda inst, now: ("down", None, candles([100] * 60)))
    monkeypatch.setattr(s, "_exit", lambda st, now, why, px: out.append(why))
    monkeypatch.setattr(s.kite, "quote", lambda keys: {k: {"last_price": 100} for k in keys})
    st = {"open": True, "direction": "down", "qty": 1, "entry": 100, "stop": 200,
          "inst": {"exchange": "MCX", "tradingsymbol": "SILVERMIC27FEBFUT", "instrument_token": 1, "expiry": "2027-02-26"}}
    s.manage(st, datetime(2027, 2, 19, 10, 0))
    assert out == []
    s.manage(st, datetime(2027, 2, 20, 10, 0))
    assert out == ["expiry"]


def test_orders_from_outside_the_bot_are_logged_once_with_who_placed_them():
    from trader import risk
    base = {"status": "COMPLETE", "tradingsymbol": "GOLDPETAL26DECFUT", "transaction_type": "BUY", "filled_quantity": 10,
            "average_price": 12422.4, "account_id": "AB1234"}

    class K:
        def orders(self):
            return [dict(base, order_id="1", tag="stratlabtrd", placed_by="AB1234"),
                    dict(base, order_id="2", tag=None, placed_by="ADMINSQF"),
                    dict(base, order_id="3", tag=None, placed_by="AB1234"),
                    dict(base, order_id="4", tag=None, placed_by="AB1234", status="REJECTED")]
    store = Store(None, "live")
    risk.outside_orders(K(), store)
    risk.outside_orders(K(), store)
    assert [e["detail"]["by"] for e in store.events if e["kind"] == "outside_order"] == ["ADMINSQF", "account login"]


def test_a_removed_stop_is_not_a_filled_stop(monkeypatch):
    """29 Dec 2026: Zerodha closed Gold Petal at 12,422 and deleted its stop; the bot booked a loss at the stop price."""
    from trader import strategies
    monkeypatch.setattr(config, "LIVE", True)
    monkeypatch.setattr(strategies.time, "sleep", lambda s: None)
    net, placed = [], []

    class K:
        def get_gtt(self, gid):
            return {"status": "deleted" if gid == 7 else "active"}

        def positions(self):
            return {"net": net}

        def margins(self):
            return {"equity": {"utilised": {"span": 0}}}

        def orders(self):
            return [{"tradingsymbol": "GOLDPETAL26DECFUT", "transaction_type": "BUY", "status": "COMPLETE", "average_price": 12422}]

        def quote(self, keys):
            return {k: {"last_price": 12450} for k in keys}

    class B:
        live = True

        def cancel_gtt(self, gid, tag):
            raise AssertionError("already gone")

        def stop_gtt(self, inst, side, qty, trigger, ltp, product, tag, replace_id=None):
            placed.append((side, qty, trigger))
            return 8
    store = Store(None, "live")
    st = {"open": True, "direction": "down", "inst": {"exchange": "MCX", "tradingsymbol": "GOLDPETAL26DECFUT"}, "qty": 10,
          "entry": 12566, "stop": 12766, "gtt": 7, "risk0": 3957, "last_day": "2026-12-29"}
    net[:] = [{"tradingsymbol": "GOLDPETAL26DECFUT", "quantity": -10}]        # still held: it gets a new stop, in the day too
    store.put("gold_petal", dict(st))
    g = GoldPetal(K(), B(), store)
    g.step(datetime(2026, 12, 29, 12, 30), [])
    assert placed == [("BUY", 10, 12766)] and store.get("gold_petal")["gtt"] == 8 and store.get("gold_petal")["open"]
    net.clear()                                                              # gone: closed at the real price
    store.put("gold_petal", dict(st))
    GoldPetal(K(), B(), store).step(datetime(2026, 12, 29, 13, 0), [])
    assert not store.get("gold_petal")["open"] and store.events[-1]["detail"]["pnl"] == 1440


def test_a_wrong_result_can_be_corrected():
    from trader.strategies import correct_result, record_result
    store = Store(None, "live")
    record_result(store, "gold_petal", -1998.21, 3956.79)
    correct_result(store, "gold_petal", -1998.21, 1436)
    s = store.get("stats")["gold_petal"]
    assert (s["n"], s["wins"], s["win_sum"], s["loss_sum"]) == (1, 1, 1436, 0)


def test_gold_call_waits_for_the_afternoon_on_its_first_day_only():
    from trader.strategies import Forecast, FORECAST_CALLS
    gold = next(c for c in FORECAST_CALLS if c["id"] == "gold_jan")
    assert Forecast.opens(gold, date(2026, 12, 30)) == "15:00"
    assert Forecast.opens(gold, date(2026, 12, 31)) == Forecast.opens(gold, date(2027, 1, 1)) == "09:20"


# ---- entries are looked for all day; what the money can't take runs on paper ----
class DayKite:
    """Gold in a downtrend; the margin and the price can change between two looks."""
    free, need, ltp = 0, 5000, 12000

    def __init__(self):
        self.orders_sent = []

    def basket_order_margins(self, orders, **k):
        return {"final": {"total": self.need}}

    def margins(self):
        return {"equity": {"net": 100000, "available": {"live_balance": self.free}, "utilised": {}}, "commodity": {}}

    def positions(self):
        return {"net": []}

    def quote(self, keys):
        return {k: {"last_price": self.ltp, "depth": {"buy": [{"price": self.ltp}], "sell": [{"price": self.ltp}]}} for k in keys}


class RealBroker:
    live = True

    def __init__(self):
        self.sold = []

    def sell(self, inst, qty, px, product, tag):
        self.sold.append((tag, qty))
        return px

    buy = sell

    def stop_gtt(self, *a, **k):
        return 1

    def cancel_gtt(self, *a):
        pass


GOLD = [{"name": "GOLDPETAL", "segment": "MCX-FUT", "exchange": "MCX", "tradingsymbol": "GOLDPETAL27JANFUT", "instrument_token": 1,
         "expiry": date(2027, 1, 29), "lot_size": 1, "tick_size": 1, "instrument_type": "FUT", "strike": 0}]


def _day_setup(monkeypatch, step=-20):
    monkeypatch.setattr(config, "LIVE", True)
    done = [{"open": 14000 + step * i, "high": 14050 + step * i, "low": 13950 + step * i, "close": 14000 + step * i} for i in range(90)]
    monkeypatch.setattr("trader.strategies._candles", lambda *a, **k: list(done))
    monkeypatch.setattr("trader.strategies.market_taken", lambda *a: None)
    monkeypatch.setattr("trader.risk.can_open", lambda *a, **k: True)
    return DayKite(), RealBroker(), Store(None, "live")


def test_a_signal_without_margin_runs_on_paper_and_is_taken_for_real_later_the_same_day(monkeypatch):
    k, b, store = _day_setup(monkeypatch)
    GoldPetal(k, b, store).step(datetime(2027, 1, 6, 10, 0), GOLD)
    assert not b.sold and not (store.get("gold_petal") or {}).get("open")
    assert store.get("gold_petal_paper")["open"] and store.get("gold_petal_paper")["gtt"] is None
    k.free = 100000
    GoldPetal(k, b, store).step(datetime(2027, 1, 6, 10, 5), GOLD)
    assert not b.sold                                   # the next look is 15 minutes later
    GoldPetal(k, b, store).step(datetime(2027, 1, 6, 10, 16), GOLD)
    assert len(b.sold) == 1 and store.get("gold_petal")["open"]
    from trader.strategies import open_risk
    assert open_risk(store) == store.get("gold_petal")["risk"]      # the paper trade takes no room


def test_the_paper_copy_closes_on_paper(monkeypatch):
    k, b, store = _day_setup(monkeypatch)
    GoldPetal(k, b, store).step(datetime(2027, 1, 6, 10, 0), GOLD)
    k.ltp = 13900
    GoldPetal(k, b, store).step(datetime(2027, 1, 6, 11, 1), GOLD)
    assert not store.get("gold_petal_paper")["open"] and not b.sold
    assert store.get("stats")["gold_petal_paper"]["n"] == 1 and "gold_petal" not in store.get("stats")


def test_no_new_entry_on_the_day_a_trade_closed(monkeypatch):
    k, b, store = _day_setup(monkeypatch)
    k.free = 100000
    store.put("gold_petal", {"open": False, "closed": "2027-01-06T09:30:00"})
    GoldPetal(k, b, store).step(datetime(2027, 1, 6, 10, 0), GOLD)
    assert not b.sold
    GoldPetal(k, b, store).step(datetime(2027, 1, 7, 10, 0), GOLD)
    assert len(b.sold) == 1


def test_an_error_before_the_order_is_retried_but_not_one_after_it(monkeypatch):
    k, b, store = _day_setup(monkeypatch)
    k.free = 100000
    good, k.quote = k.quote, lambda keys: (_ for _ in ()).throw(RuntimeError("connection"))
    with pytest.raises(RuntimeError):
        GoldPetal(k, b, store).step(datetime(2027, 1, 6, 10, 0), GOLD)
    k.quote = good
    b.sell = lambda *a: (_ for _ in ()).throw(RuntimeError("timed out after sending"))
    with pytest.raises(RuntimeError):
        GoldPetal(k, b, store).step(datetime(2027, 1, 6, 10, 16), GOLD)
    b.sell = lambda *a: b.sold.append(a) or 12000
    GoldPetal(k, b, store).step(datetime(2027, 1, 6, 10, 32), GOLD)
    assert not b.sold


def test_a_paper_market_never_gets_the_real_broker():
    from trader.strategies import AluminiumMini, LeadMini, NatGasMini, ZincMini
    for cls in (NatGasMini, ZincMini, AluminiumMini, LeadMini):
        assert not cls(None, RealBroker(), Store(None, "live")).broker.live
        assert cls.name in config.SHADOW


def test_an_entry_leaves_a_margin_buffer(monkeypatch):
    monkeypatch.setattr(config, "LIVE", True)
    k = DayKite()
    k.need, k.free = 5000, 14000                # account 1 lakh: 10,000 must stay free
    assert not risk.margin_ok(k, Store(None, "live"), "x", [])
    k.free = 16000
    assert risk.margin_ok(k, Store(None, "live"), "x", [])


def test_trim_buys_back_a_part_and_resizes_the_stop(monkeypatch):
    from trader.strategies import Forecast
    monkeypatch.setattr(config, "LIVE", True)
    calls = []

    class B(RealBroker):
        def buy(self, inst, qty, px, product, tag):
            calls.append(("buy", qty))
            return px

        def stop_gtt(self, inst, side, qty, trigger, ltp, product, tag, replace_id=None):
            calls.append((side, qty, trigger, replace_id))
            return 5
    k, store = DayKite(), Store(None, "live")
    k.ltp = 12440
    k.positions = lambda: {"net": [{"tradingsymbol": "GOLDPETAL27JANFUT", "quantity": -26}]}
    store.put("forecast_gold_jan", {"open": True, "inst": {"exchange": "MCX", "tradingsymbol": "GOLDPETAL27JANFUT"}, "qty": 26,
                                    "entry": 12446, "stop": 12746, "gtt": 5, "risk": 7800, "risk0": 7800})
    Forecast(k, B(), store).trim("forecast_gold_jan", 18)
    st = store.get("forecast_gold_jan")
    assert calls == [("buy", 8), ("BUY", 18, 12746, 5)]
    assert (st["qty"], st["risk"], st["booked"]) == (18, 5400, 48)


def test_margin_that_zerodha_does_not_name_is_logged():
    m = {"equity": {"net": 33256.39, "utilised": {"debits": 72472.61, "span": 67263.0, "exposure": 3720.45, "additional": 1489.16}}}
    assert risk.unnamed_block(m) == pytest.approx(0)
    m["equity"]["utilised"]["debits"] += 1000
    assert risk.unnamed_block(m) == pytest.approx(1000)
    assert risk.breakdown(m)["equity"]["used_additional"] == 1489.16


def test_checks_run_when_the_loop_misses_the_exact_minute(monkeypatch):
    from trader.strategies import slot_of
    assert slot_of(datetime(2026, 12, 30, 15, 31, 20), 15) == "2026-12-30 15:30" == slot_of(datetime(2026, 12, 30, 15, 44), 15)
    k, b, store = _day_setup(monkeypatch)
    seen = []
    monkeypatch.setattr(GoldPetal, "guard", lambda self, st, now: seen.append(now.minute) or False)
    store.put("gold_petal", {"open": True, "direction": "down", "gtt": 1, "stop": 1, "last_day": "2027-01-06"})
    for m in (1, 2, 29, 31, 32):
        GoldPetal(k, b, store).step(datetime(2027, 1, 6, 11, m), GOLD)
    assert seen == [1, 31]


def test_the_additional_margin_is_still_the_accounts_money():
    m = {"equity": {"net": 10242.04, "available": {"cash": 105729.0}, "utilised": {"debits": 95486.96, "span": 85227.0,
         "exposure": 6526.2, "delivery": 3733.76, "additional": 3733.76}}}      # Zerodha, 30 Dec 2026, 16:00
    assert risk.equity_of(m, []) == pytest.approx(105729.0)


@pytest.mark.parametrize("today,shown,net", [(2930, 0, 10242.04), (-3463, -3463, 6779.04)])
def test_the_live_account_value_counts_todays_profit_and_loss_once(today, shown, net):
    class K:
        def positions(self):
            return {"net": [{"tradingsymbol": "CRUDEOILM27JANFUT", "exchange": "MCX", "quantity": -2, "average_price": 7513.5,
                             "last_price": 7236, "pnl": 5550, "m2m": today}]}

        def margins(self):
            return {"equity": {"net": net, "utilised": {"span": 85227.0, "exposure": 6526.2, "additional": 3733.76,
                                                        "m2m_unrealised": shown}}}
    store = Store(None, "live")
    risk.account_snapshot(K(), store)
    now = store.get("account_now")
    assert (now["settled"], now["today"], now["value"]) == (105729, today, 105729 + today)


@pytest.mark.parametrize("free,to", [(7937, None), (1500, 13), (-9000, 5), (-60000, 1)])
def test_gold_is_cut_before_the_margin_runs_out(monkeypatch, free, to):
    from trader.strategies import Forecast
    monkeypatch.setattr(config, "LIVE", True)
    store, cut = Store(None, "live"), []
    monkeypatch.setattr(Forecast, "trim", lambda self, key, n: cut.append(n))
    store.put("forecast_gold_jan", {"open": True, "qty": 18, "inst": {"tradingsymbol": "GOLDPETAL27JANFUT"}})
    store.put("account_now", {"value": 101324, "free": free, "positions": [{"symbol": "GOLDPETAL27JANFUT", "ltp": 12539}]})
    Forecast(None, RealBroker(), store).free_margin()
    assert cut == ([] if to is None else [to])
