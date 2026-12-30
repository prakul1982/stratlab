"""Lane site85: the LIVE21B site findings (live review after Release 84, Fri 20 Nov 2026)."""
from datetime import date, timedelta

from app import main  # noqa: F401, I001  (first: the app loads its jobs before the modules built on them)
from app import corp_actions, scan, scan_presets, stock_pages


# ---------- LIVE21B-013: "Near 52-week low" missed ONGC, 2.3% above its 52-week low ----------
# 20 Nov 2026: NIFTY 50, "Near 52-week low" (the close within 5% of the previous 252 sessions' lowest low) matched nothing, while ONGC closed at
# ₹223.46 with its 52-week low ₹218.53 of 8 Oct on its own page and on the exchange's. The broker scales every candle before an extraordinary
# dividend's ex-date: ONGC's ₹8 of 9 Nov (3.4% of its ₹234.60 close the day before) took the 8 Oct low to ₹211.08, and 223.46 is 5.9% above that.
EX, DIV = "2026-11-09", 8.0


def _sessions(n: int, end: str = "2026-11-20") -> list[str]:
    out, d = [], date.fromisoformat(end)
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d -= timedelta(days=1)
    return out[::-1]


def _ongc_traded() -> list[dict]:
    """ONGC-like daily candles as the exchange printed them: a slide to the 8 Oct low of 218.53, then up, ₹234.60 the day before the ex-date,
    then the dividend off and a drift to the 223.46 close."""
    days, out = _sessions(300), []
    for i, d in enumerate(days):
        if d < "2026-10-08":
            c = 260 - (260 - 222) * i / max(1, days.index("2026-10-08"))
        elif d == "2026-10-08":
            c = 220.0
        elif d < EX:
            c = 222 + 9.5 * (days.index(d) - days.index("2026-10-08")) / max(1, days.index(EX) - 1 - days.index("2026-10-08"))
        else:
            c = 225.0 - 1.54 * (days.index(d) - days.index(EX)) / max(1, len(days) - 1 - days.index(EX))
        lo = 218.53 if d == "2026-10-08" else c - 1.2
        out.append({"t": f"{d}T00:00:00+05:30", "o": c, "h": c + 1.0, "l": lo, "c": c, "v": 1e7})
    out[-1].update(c=223.46, o=224.0, h=224.9, l=221.95)
    out[days.index(EX) - 1]["c"] = 234.6
    return out


def _broker(bars: list[dict]) -> list[dict]:
    """The broker's copy: every candle before the ex-date scaled by (P - D) / P, rounded."""
    i = next(k for k, b in enumerate(bars) if b["t"][:10] >= EX)
    k = (bars[i - 1]["c"] - DIV) / bars[i - 1]["c"]
    return [{**b, **{x: round(b[x] * k, 2) for x in "ohlc"}} if j < i else dict(b) for j, b in enumerate(bars)]


def _stored_dividend(monkeypatch, sym="ONGC", amount=DIV):
    rows = [{"id": f"{sym}-div", "symbol": sym, "kind": "dividend", "ex_date": EX, "amount": amount}]
    monkeypatch.setattr(corp_actions, "actions_for", lambda region, s, sources=None, fetch=True, **k: rows if s == sym else [])


def test_live21b_013_the_broker_scaled_low_is_what_hid_the_match():
    traded = _ongc_traded()
    broker = _broker(traded)
    low = min(b["l"] for b in broker[-253:-1])
    assert round(low, 2) == 211.08 and 223.46 / low > 1.05            # what the scan was given: 5.9% above a low no session had
    assert scan_presets.evaluate(broker, only=["near_low52"])["matches"] == {}
    m = scan_presets.evaluate(traded, only=["near_low52"])["matches"]["near_low52"]
    assert m["detail"] == "Closed at 223.46, 2.3% above the previous 252-day low of 218.53"


def test_live21b_013_the_scan_reads_the_brokers_candles_as_traded(monkeypatch):
    _stored_dividend(monkeypatch)
    broker = _broker(_ongc_traded())
    back = stock_pages.broker_as_traded(broker, "ONGC")
    assert min(b["l"] for b in back[-253:-1]) == 218.53
    assert broker[0]["c"] != back[0]["c"] and back[-1] == broker[-1]       # the candles before the ex-date, undone; after it, as they are

    class Kite:
        pass

    class Prov:
        kite = Kite()

        def instrument(self, token):
            return {"symbol": "ONGC", "type": "EQ", "currency": "INR"}

        def history(self, inst, tf, days, ttl=None):
            return broker

    class Reg:
        def provider(self, market):
            return Prov()

        def resolve(self, iid):
            return Prov(), Prov().instrument(iid)

    import app.universes as U
    monkeypatch.setattr(U, "resolve", lambda reg, market, members: (["IN:633601"], []))
    monkeypatch.setattr(scan, "company_name", lambda market, inst, iid: "Oil and Natural Gas Corporation")
    scan._cache.clear()
    out = scan.run_preset(Reg(), "IN", [{"symbol": "ONGC"}], "near_low52", session="2026-11-20")
    assert [r["symbol"] for r in out["rows"]] == ["ONGC"] and out["checked"] == 1
    assert out["rows"][0]["detail"].endswith("2.3% above the previous 252-day low of 218.53")
    # the 52-week high breakout reads the same candles: a scaled year's high is no breakout bar to clear
    scan._cache.clear()
    assert scan.run_preset(Reg(), "IN", [{"symbol": "ONGC"}], "high52", session="2026-11-20")["rows"] == []
    scan._cache.clear()


def test_live21b_013_the_public_price_history_is_left_as_it_is(monkeypatch):
    """The nights' and weekends' source (scan.LastCloseIndia, the public price history) prints the candles as traded: nothing is undone on it."""
    _stored_dividend(monkeypatch)
    traded = _ongc_traded()

    class Yahoo:
        def chart(self, sym, tf, days):
            return {"candles": traded}

    reg = scan.LastCloseIndia(Yahoo())
    import app.universes as U
    monkeypatch.setattr(U, "resolve", lambda r, market, members: (["IN:close:ONGC"], []))
    monkeypatch.setattr(scan, "company_name", lambda market, inst, iid: None)
    scan._cache.clear()
    out = scan.run_preset(reg, "IN", [{"symbol": "ONGC"}], "near_low52", session="2026-11-20")
    assert out["rows"][0]["detail"].endswith("2.3% above the previous 252-day low of 218.53")
    scan._cache.clear()


def test_live21b_013_the_breadth_run_reads_the_year_as_traded(monkeypatch):
    """The breadth run's candles (its 52-week highs and lows, the movers' marks, the stored scans of the 500-stock groups) are undone the same way."""
    _stored_dividend(monkeypatch)
    broker = _broker(_ongc_traded())
    monkeypatch.setattr(main.kite, "equity", lambda s: {"token": 633601, "symbol": "ONGC", "type": "EQ"})
    monkeypatch.setattr(main.kite, "history", lambda token, tf, days, store=True, **k: broker)
    got = main.breadth_load("IN", "ONGC", 400)
    assert min(b["l"] for b in got[-253:-1]) == 218.53
    assert "near_low52" in scan_presets.evaluate(got)["matches"]


# ---------- LIVE21A-005: Mood India lost its India VIX and Brent crude rows ----------
def test_live21a_005_the_other_prices_are_read_on_their_own_pool_and_a_failed_one_is_asked_again(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from app.intel import mood
    asked = {}

    class Yahoo:
        def meta(self, sym):
            asked[sym] = asked.get(sym, 0) + 1
            if sym == "BZ=F" and asked[sym] == 1:
                raise RuntimeError("busy")
            return {"price": 1.0, "change_pct": 0.5}

    class Hub:
        yahoo = Yahoo()

    m = mood.Mood(hub=Hub())
    # _pool's workers all taken (the page's other reads): the quotes still come, on their own pool
    busy = ThreadPoolExecutor(max_workers=1)
    monkeypatch.setattr(mood, "_pool", busy)
    blocker = busy.submit(lambda: __import__("time").sleep(3))
    got = m._metas(mood.RISK["IN"])
    blocker.result()
    rows = mood.quote_rows(mood.RISK["IN"], got, "2026-11-20")
    assert [r["label"] for r in rows] == ["India VIX", "USD/INR", "Brent crude", "Gold", "US 10-year yield", "Dollar index"]
    assert asked["BZ=F"] == 2


# ---------- LIVE21A-007: no US holiday or early-close row ----------
def test_live21a_007_thanksgiving_and_the_early_close_are_market_events():
    from app import market_events
    got = market_events.holiday_events(date(2026, 11, 20), date(2026, 11, 20), date(2026, 11, 30))
    us = [(e["date"], e["title"]) for e in got if e.get("market") == "US"]
    assert ("2026-11-26", "US exchanges closed: Thanksgiving") in [(d, t.split(" Day")[0]) for d, t in us]
    assert ("2026-11-27", "US exchanges close early, at 13:00 ET") in us
    assert all(e["kind"] == "holiday" for e in got if e.get("market") == "US")


def test_ov252_a_high_already_brought_out_to_the_exchanges_is_not_scaled_a_second_time(monkeypatch):
    # INFY, December 2026: the broker's candle of 3 Feb was widened to the exchange's 1,728.00, and undoing a later dividend then drew 1,805.83
    # beside a 52-week high of 1,728.00
    from app import official_close
    _stored_dividend(monkeypatch)
    traded = _ongc_traded()
    k = max(range(len(traded) - 240, len(traded) - 60), key=lambda i: traded[i]["h"])
    day, high = traded[k]["t"][:10], traded[k]["h"]
    broker = _broker(traded)
    broker[k] = {**broker[k], "h": high}                                   # as official_close.widen_to_range leaves it
    last = traded[-1]["t"][:10]
    low = min((b["l"], b["t"][:10]) for b in traded[-250:])
    monkeypatch.setattr(official_close, "ranges", lambda: {"day": last, "rows": {"ONGC": [high, day, low[0], low[1]], "X": [1, last, 1, last]}})
    monkeypatch.setattr(official_close, "range_row", lambda s, rep, now=None: rep["rows"].get(s))
    assert stock_pages.as_traded(broker, [{"date": "2026-11-09", "amount": 8.0}])[k]["h"] > high * 1.02
    assert stock_pages.broker_as_traded(broker, "ONGC")[k]["h"] == high
