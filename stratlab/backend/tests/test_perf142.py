"""perf142 (LIVE24 B, 6 Dec): slow data calls answer at once from what is kept and finish behind the request."""
import threading
import time

from app import main


def test_a_price_past_its_minute_is_served_at_once_and_read_again_behind(monkeypatch):
    done = threading.Event()
    main._nw_prices.clear()
    main._nw_prices["k"] = (time.time() - main.NW_PRICE_TTL - 5, 1.0)          # a minute and more old

    def read():
        time.sleep(0.2)
        done.set()
        return 2.0
    began = time.monotonic()
    assert main._nw_cached("k", read) == 1.0 and time.monotonic() - began < 0.15    # the old price, no wait
    assert done.wait(3)
    for _ in range(40):
        if main._nw_prices["k"][1] == 2.0:
            break
        time.sleep(0.05)
    assert main._nw_cached("k", read) == 2.0
    main._nw_prices.clear()
    assert main._nw_cached("new", lambda: 3.0) == 3.0                            # never read: waited for
    main._nw_prices.clear()


def test_closed_quotes_past_the_budget_are_pending_and_worked_out_behind(monkeypatch):
    """Before: 24 small companies after the close took 6.9 s, each one's daily candles read in turn."""
    from app.intel import company as C
    C.forget_closed_quotes()

    class Kite:
        def ready(self):
            return True

    class Hub(C.Research):
        PAGE_BUDGET = 0.25

        def __init__(self):
            self.kite = Kite()

        def _last_session(self, sym, q, bars=None):
            time.sleep(0.1)                             # one broker read of daily candles
            return {**q, "change_pct": 0.5}
    monkeypatch.setattr(C, "market_open", lambda region, now=None: False)
    monkeypatch.setattr(C, "_settled_day", lambda region: "2026-12-04")
    monkeypatch.setattr(C.quote_share, "read", lambda kite, syms: {s: {"price": 10.0, "at": "2026-12-04T15:30:00+05:30"} for s in syms})
    syms = [f"S{i}" for i in range(10)]
    began = time.monotonic()
    got, pending = Hub().quotes_pending("IN", syms)
    assert time.monotonic() - began < 0.8                                   # not 10 reads in turn
    assert pending and set(pending) | {s for s in got if got[s]} == set(syms)
    for _ in range(40):                                                     # the rest worked out behind and kept
        if all(C._closed_quote("IN", s) for s in syms):
            break
        time.sleep(0.05)
    again, still = Hub().quotes_pending("IN", syms)
    assert not still and all(again[s]["change_pct"] == 0.5 for s in syms)
    C.forget_closed_quotes()


def test_the_ipo_list_is_parsed_once_per_change(monkeypatch):
    import json
    from app import db, ipo
    rows = {"as_of": "2026-12-06", "rows": [{"id": "a", "market": "US", "name": "A"}], "checked": {}}
    store = {"v": json.dumps(rows)}
    monkeypatch.setattr(db, "get_setting", lambda k: store["v"])
    parsed = []
    real = db.json_value
    monkeypatch.setattr(db, "json_value", lambda v, d: parsed.append(1) or real(v, d))
    ipo._loaded.clear()
    a = ipo.load("US")
    b = ipo.load("US")
    assert a == b and len(parsed) == 1                          # the second page: no parse
    a["rows"][0]["name"] = "changed"
    assert ipo.load("US")["rows"][0]["name"] == "A"            # a caller's change is not kept
    store["v"] = json.dumps({**rows, "as_of": "2026-12-07"})
    assert ipo.load("US")["as_of"] == "2026-12-07" and len(parsed) == 2
    ipo._loaded.clear()
