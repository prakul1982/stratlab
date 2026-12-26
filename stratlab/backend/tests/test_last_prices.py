"""Release 242: a price source that doesn't answer never leaves a read-only page blank, and never passes an old price off as today's.
India: broker, then the delayed source, then the last price we read. Everywhere else: its one source, then the last price we read. Orders,
paper trades and option chains take none of it; an alert may go on from India's delayed price, saying so, and never from a kept one."""
import json
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
import time_machine

from app import db, last_prices as L, source_health as SH, watch_quotes as WQ
from app.intel.company import Research
from app.intel.net import SourceError
from tests import world
from tests.fake_db import headers

IST, NY = ZoneInfo("Asia/Kolkata"), ZoneInfo("America/New_York")
PRO = headers("pro-token")


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    L.forget()
    WQ.forget()
    yield built
    L.forget()
    built["close"]()


@pytest.fixture
def store(monkeypatch):
    kept = {}
    monkeypatch.setattr(db, "get_setting", lambda k: kept.get(k))
    monkeypatch.setattr(db, "update_setting", lambda k, fn: kept.__setitem__(k, fn(kept.get(k))))
    L.forget()
    yield kept
    L.forget()


class Yahoo:
    def __init__(self):
        self.down, self.asked = False, []

    def meta(self, sym):
        self.asked.append(sym)
        if self.down:
            raise SourceError("Yahoo Finance", "Yahoo Finance isn't answering right now.", busy=True)
        at = datetime.now(timezone.utc) - timedelta(minutes=2)
        return {"price": 110.0, "prev_close": 100.0, "change": 10.0, "change_pct": 10.0, "at": at.isoformat()}


class NoFinnhub:
    def ready(self):
        return False


class Kite:
    """A broker login that reads as on, whose every call is refused (a token turned down mid-day)."""
    def ready(self):
        return True

    def quote(self, syms, max_wait=None):
        raise RuntimeError("Incorrect `api_key` or `access_token`.")

    def index_quotes(self, keys, max_wait=None):
        raise RuntimeError("Incorrect `api_key` or `access_token`.")


# ---------- the last price kept ----------
@pytest.mark.parametrize("region,sym,first,later", [
    ("IN", "TCS", datetime(2026, 10, 14, 11, 0, tzinfo=IST), datetime(2026, 10, 15, 11, 0, tzinfo=IST)),
    ("US", "AAPL", datetime(2026, 10, 14, 11, 0, tzinfo=NY), datetime(2026, 10, 15, 11, 0, tzinfo=NY))])
def test_a_page_shows_the_last_price_with_its_day_and_an_alert_gets_none(store, region, sym, first, later):
    y = Yahoo()
    hub = Research(None, finnhub=NoFinnhub(), yahoo=y)
    with time_machine.travel(first, tick=False):
        assert hub.page_quotes(region, [sym])[sym]["price"] == 110.0
        y.down = True
        today = hub.page_quotes(region, [sym])[sym]                       # the same session: the day's change is still the day's
        assert today["kept"] and not today["stale"] and round(today["change_pct"], 2) == 10.0
    with time_machine.travel(later, tick=False):
        got, pending = hub.page_quotes_pending(region, [sym, "NEVER"])
        q = got[sym]
        assert q["price"] == 110.0 and q["kept"] and q["stale"] and q["at"][:10] == "2026-10-14"
        assert q["change"] is None and q["change_pct"] is None and q["prev_close"] is None          # never read as today's move
        assert got["NEVER"] is None and set(pending) == {sym, "NEVER"}                              # and still asked for again
        assert hub.quotes(region, [sym])[sym] is None                                              # an alert's or a paper trade's read
    with time_machine.travel(first + timedelta(days=15), tick=False):
        assert hub.page_quotes(region, [sym])[sym] is None                                          # too old to show at all


def test_a_restart_reads_the_kept_prices_back_and_the_store_stays_small(store, monkeypatch):
    now = datetime.now(timezone.utc).isoformat()
    monkeypatch.setattr(L, "WRITE_EVERY", 0)
    monkeypatch.setattr(L, "KEEP", 20)
    for i in range(50):
        L.keep("US", f"S{i}", {"price": 10.0 + i, "prev_close": 10.0, "at": now})
    assert len(json.loads(store["prices:last:US"])) == 20
    L.forget()
    assert L.last("US", "S49")["price"] == 59.0 and L.last("US", "S0") is None
    # another server's newer trade is kept over ours, and a broken row is passed over
    store["prices:last:US"] = json.dumps({"S49": [99.0, 90.0, (datetime.now(timezone.utc) + timedelta(minutes=1)).isoformat(), "USD"], "BAD": ["x"]})
    L.keep("US", "S49", {"price": 1.0, "at": now})
    assert json.loads(store["prices:last:US"])["S49"][0] == 99.0


def test_a_price_without_a_time_or_already_kept_is_not_noted(store):
    now = datetime.now(timezone.utc).isoformat()
    for q in (None, {"price": 5.0}, {"price": None, "at": now}, {"price": 5.0, "at": now, "kept": True}, {"price": 5.0, "at": now, "edge_stale": True}):
        L.keep("US", "X", q)
    L.keep("MCX", "GOLDM", {"price": 5.0, "at": now})
    assert L.last("US", "X") is None and L.last("MCX", "GOLDM") is None and not store


def test_a_minutes_reads_write_the_store_once(store, monkeypatch):
    writes = []
    real = db.update_setting
    monkeypatch.setattr(db, "update_setting", lambda k, fn: (writes.append(k), real(k, fn)))
    for i in range(30):
        L.keep("IN", f"S{i}", {"price": 1.0 + i, "at": datetime.now(timezone.utc).isoformat()})
    assert writes == ["prices:last:IN"]


# ---------- India: the broker refused ----------
def test_india_falls_to_the_delayed_price_when_the_broker_is_refused_and_says_so(store):
    y = Yahoo()
    hub = Research(Kite(), finnhub=NoFinnhub(), yahoo=y)
    with time_machine.travel(datetime(2026, 10, 14, 11, 0, tzinfo=IST), tick=False):
        q = hub.page_quotes("IN", ["TCS"])["TCS"]
        assert q["price"] == 110.0 and q["delayed"] and not q.get("kept") and q["at"]
        assert "delayed" not in Research(None, finnhub=NoFinnhub(), yahoo=y).page_quotes("US", ["AAPL"])["AAPL"]
        levels = {i["name"]: i for i in hub.indices("IN")}
        assert levels["NIFTY 50"]["price"] == 110.0 and levels["NIFTY 50"]["at"]
        assert hub._live_quote("IN", "^NSEI")["price"] == 110.0
        y.down = True
        again = {i["name"]: i for i in hub.indices("IN")}
        assert again["NIFTY 50"]["price"] == 110.0
    with time_machine.travel(datetime(2026, 10, 15, 11, 0, tzinfo=IST), tick=False):
        old = {i["name"]: i for i in hub.indices("IN")}["NIFTY 50"]
        assert old["stale"] and not old["live"] and old["day"] == "2026-10-14" and old["change_pct"] is None


def test_an_indian_company_page_keeps_a_dated_price_when_the_broker_is_refused(w, monkeypatch):
    from app import main
    hub = main.research_hub

    def refused(*a, **k):
        raise RuntimeError("Incorrect access_token")
    monkeypatch.setattr(hub, "_page_quote", refused)
    q = w["client"].get("/research/company/IN/RELIANCE", headers=PRO)
    assert q.status_code == 200, q.text
    q = q.json()["quote"]
    assert q["price"] and q["at"] and q["delayed"] is True


# ---------- never where a live price is needed ----------
def test_no_alert_order_or_chain_takes_a_kept_price():
    from app import main
    # nothing that trades or alerts names the kept prices or the pages' read of them
    import pathlib
    app = pathlib.Path(main.__file__).parent
    for name in ("stock_alerts.py", "scan_alerts.py", "live.py", "scan.py", *(f"options/{p.name}" for p in (app / "options").glob("*.py")),
                 *(f"engine/{p.name}" for p in (app / "engine").glob("*.py"))):
        f = app / name
        if f.exists():
            text = f.read_text()
            assert "last_prices" not in text and "page_quotes" not in text, name


def test_a_holdings_stamp_is_the_oldest_kept_price_beside_fresh_ones(w):
    from app import main
    fresh = {"price": 1.0, "at": datetime.now(timezone.utc).isoformat()}
    assert main._prices_at([fresh, {"price": 2.0, "kept": True, "at": "2026-10-14T19:59:00+00:00"}]).startswith("2026-10-14T19:59")
    assert not main._prices_at([fresh]).startswith("2026-10-14T19:59")


# ---------- alerts: on from a delayed price, said so, in the order of the trades ----------
def test_alert_quotes_fall_to_the_delayed_price_and_a_new_alert_starts_from_it(w, monkeypatch):
    from app import main
    at = "2026-10-14T05:02:00+00:00"
    delayed = {"price": 5.0, "at": at, "delayed": True}
    monkeypatch.setattr(main.research_hub, "quotes", lambda r, s: {x: dict(delayed) if x == "INFY" else None for x in s})

    def refused(*a, **k):
        raise RuntimeError("Incorrect access_token")
    for off in (lambda: monkeypatch.setattr(main.kite, "quote", refused), lambda: monkeypatch.setattr(main.kite, "ready", lambda: False)):
        off()
        assert main.alert_quotes("IN", ["INFY"]) == {"INFY": delayed}
    seed = main.alert_seed("IN", "INFY")
    a = {"kind": "price", "op": "above", "value": 4.0, "region": "IN", "symbol": "INFY"}
    a["state"] = main.stock_alerts._seed(a, seed)
    assert a["state"] == {"side": "above", "at": at}
    with time_machine.travel(datetime(2026, 10, 14, 11, 0, tzinfo=IST), tick=False):
        assert "(₹5, price delayed, as of 10:32 am)" in main.alert_note(a, seed)
    with pytest.raises(Exception) as e:
        main.alert_seed("IN", "NOSUCH")
    assert "no_price" in str(getattr(e.value, "detail", e.value))


# ---------- US and the other markets ----------
def test_a_us_company_page_has_a_price_when_its_first_source_does_not(store):
    at = datetime(2026, 10, 14, 15, 0, tzinfo=timezone.utc)
    with time_machine.travel(at, tick=False):
        q = Research._us_page_quote("AAPL", {"c": 200.0, "d": 2.0, "dp": 1.0, "pc": 198.0, "t": at.timestamp()}, None)
        assert q["price"] == 200.0 and q["at"].startswith("2026-10-14T15:00")
        q = Research._us_page_quote("MSFT", {}, {"price": 50.0, "prev_close": 49.0, "change": 1.0, "change_pct": 2.0, "at": at.isoformat()})
        assert q["price"] == 50.0 and q["change"] == 1.0
    with time_machine.travel(at + timedelta(days=1), tick=False):
        old = Research._us_page_quote("AAPL", {}, None)
        assert old["price"] == 200.0 and old["kept"] and old["change"] is None and old["at"].startswith("2026-10-14")
        assert Research._us_page_quote("NEVER", {}, None) is None


@pytest.mark.parametrize("id_", ["UK:SHEL.L", "EU:SAP.DE", "JP:7203.T", "FX:EURUSD=X", "CMDTY:GC=F"])
def test_the_market_watch_board_keeps_the_other_markets_last_prices(w, monkeypatch, id_):
    from app import main
    market, sym = id_.split(":")
    y, prov = Yahoo(), main.markets.provider(market)
    monkeypatch.setattr(prov, "yahoo", y)
    inst = {"id": id_, "token": sym, "market": market, "currency": "X"}
    monkeypatch.setattr(main.markets, "resolve", lambda i: (prov, inst))
    monkeypatch.setattr(prov, "_scale", lambda inst, meta: 1.0)
    now = datetime(2026, 10, 14, 12, 0, tzinfo=timezone.utc)
    with time_machine.travel(now, tick=False):
        first = WQ.registry_quote(id_)
        assert first["price"] == 110.0 and "kept" not in first
    y.down = True
    with time_machine.travel(now + timedelta(days=2), tick=False):
        old = WQ.registry_quote(id_)
        assert old["price"] == 110.0 and old["kept"] and old["stale"] and old["change_pct"] is None and old["at"].startswith("2026-10-14")


# ---------- the owner's one mail ----------
def test_a_price_source_down_for_hours_is_one_mail_and_a_short_one_none():
    from app import autofix
    SH.reset()
    try:
        sent, st, t0 = [], autofix._empty(), time.time()

        def sweep(at):
            autofix.sweep([c for c in SH.down_checks()], datetime.fromtimestamp(at, timezone.utc), st, send=lambda s, t: sent.append((s, t)) or True)
        SH.record("Yahoo Finance", True, now=t0)
        for m in range(10, 170, 10):
            SH.record("Yahoo Finance", False, f"HTTP {429 if m % 20 else 503}", now=t0 + m * 60)
            sweep(t0 + m * 60)
        assert sent == []
        for m in range(170, 600, 10):
            SH.record("Yahoo Finance", False, f"HTTP {429 if m % 20 else 503}", now=t0 + m * 60)
            sweep(t0 + m * 60)
        assert len(sent) == 1 and "over 3 hours" in sent[0][1] and "last price" in sent[0][1]
        SH.record("Yahoo Finance", True, now=t0 + 600 * 60)
        assert SH.down_checks()[0].problem is None
    finally:
        SH.reset()


def test_any_other_source_down_for_a_day_is_mailed_once_in_14_days_and_the_owners_own_never_twice():
    from app import autofix
    SH.reset()
    try:
        t0, sent, st = time.time() - 40 * 86400, [], autofix._empty()
        SH.record("The US market calendar", True, now=t0)
        SH.record("mail", False, "401", now=t0)
        SH.record("broker", False, "refused", now=t0)
        for h in range(1, 24 * 20, 6):
            at = t0 + h * 3600
            for s in ("The US market calendar", "mail", "broker"):
                SH.record(s, False, f"HTTP {500 + h % 4}", now=at)
            checks = SH.down_checks()
            assert not {c.id for c in checks} & {"source-down:mail", "source-down:broker"}         # each has an alarm of its own
            autofix.sweep(checks, datetime.fromtimestamp(at, timezone.utc), st, send=lambda s, t, at=at: sent.append(((at - t0) / 86400, s, t)) or True)
        assert len(sent) == 2 and 1 <= sent[0][0] < 1.6 and sent[1][0] - sent[0][0] >= 14 and "US market calendar" in sent[0][1] + sent[0][2]
    finally:
        SH.reset()


# ---------- crypto: a second source for reading only ----------
def test_a_coin_is_read_from_the_delayed_source_while_the_exchange_is_down(w, monkeypatch):
    from app import main
    from app.data.coinbase import DataError
    prov = main.markets.provider("CRYPTO")
    y = Yahoo()
    monkeypatch.setattr(main.research_hub, "yahoo", y)
    ok = WQ.registry_quote("CRYPTO:BTC-USD")
    assert ok["price"] and "delayed" not in ok and y.asked == []

    def down(inst):
        raise DataError("Couldn't reach Coinbase")
    monkeypatch.setattr(prov, "ltp", down)
    got = WQ.registry_quote("CRYPTO:BTC-USD")
    assert got["price"] == 110.0 and got["delayed"] and "kept" not in got
    y.down = True
    old = WQ.registry_quote("CRYPTO:BTC-USD")
    assert old["price"] == ok["price"] and old["kept"]
    y.down, y.asked = False, []
    assert WQ._crypto_fallback({"token": "PEPE-USD", "market": "CRYPTO", "currency": "USD"}) is None and y.asked == []      # another coin's symbol there
    with pytest.raises(DataError):
        prov.ltp({"token": "BTC-USD"})                         # a paper trade's read: no fallback
