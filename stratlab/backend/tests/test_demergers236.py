"""Demergers in the prices of a test (demergers.py): one rule, used by every place that loads past prices to test or trade on."""
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from app import corp_actions as CA, demergers as D, library, public, research, screen_backtest, sip_test
from app.data import Registry
from app.models import Strategy
from tests import world
from tests.test_live_polling import corp_events, sbar, stock_world

APP = Path(D.__file__).parent
EX = "2023-07-20"
ACT = {"id": "RELIANCE|demerger|2023-07-20|", "region": "IN", "symbol": "RELIANCE", "kind": "demerger", "ex_date": EX, "label": "Demerger",
       "text": "Demerger"}
INST = {"id": "IN:RELIANCE", "market": "IN", "exchange": "NSE", "type": "EQ", "symbol": "RELIANCE", "name": "Reliance", "currency": "INR",
        "lot": 1, "step": 1}
HOLD = {"name": "Hold", "tf": "1d", "side": "long", "entryJoin": "all", "entry": [{"l": {"t": "price"}, "op": "gt", "r": {"t": "num", "v": 0}}],
        "exit": [], "risk": {"capital": 100000, "sl": 0, "slippage": 0, "brokerage": 0, "sizing": "capital", "maxAlloc": 100}}
# RELIANCE's real prices round its demerger, in the two forms the sources keep them: the exchange's own (bonus-adjusted since), and a history
# the source has already moved part of the way down
RAW = [("2023-07-18", 1411.0, 1409.675), ("2023-07-19", 1410.0, 1420.925), ("2023-07-20", 1290.0, 1309.925), ("2023-07-21", 1300.0, 1269.0)]
STEP = 1311.51 / 1420.925
STEPPED = [(d, o * (STEP if d < EX else 1), c * (STEP if d < EX else 1)) for d, o, c in RAW]


def bars_of(rows, v=1000):
    return [{"t": d, "o": o, "h": max(o, c), "l": min(o, c), "c": c, "v": v} for d, o, c in rows]


@pytest.fixture(autouse=True)
def clean():
    D.setup(None)
    yield
    D.setup(None)


@pytest.fixture()
def listed(monkeypatch):
    """RELIANCE's demerger, in the exchange's list."""
    monkeypatch.setattr(CA, "unadjusted", lambda region, sym, frm, to, src: [dict(ACT)] if sym == "RELIANCE" and frm <= EX <= to else [])


# ---------- the rule ----------
def test_every_source_ends_at_the_same_prices_and_twice_changes_nothing():
    a, ra = D.adjust(bars_of(RAW), [ACT])
    b, rb = D.adjust(bars_of(STEPPED), [ACT])
    assert ra[0]["factor"] == pytest.approx(1290 / 1420.925, abs=1e-5) and ra[0]["state"] == rb[0]["state"] == "adjusted"
    for x, y in zip(a, b):
        assert all(x[k] == pytest.approx(y[k]) for k in "ohlc")
    assert a[1]["c"] == pytest.approx(1290.0) and a[2:] == bars_of(RAW)[2:]                  # level with the first price; the days after untouched
    assert [x["v"] for x in a] == [1000] * 4                                                # no share was issued: volumes stay
    again, rows = D.adjust(a, [ACT])
    assert again == a and rows[0]["state"] == "level"


def test_a_scheme_that_may_be_a_merger_counts_only_with_the_drop_and_an_unreadable_day_is_said():
    scheme = {**ACT, "text": "Scheme Of Arrangement"}
    quiet = bars_of([("2023-07-19", 100, 100), ("2023-07-20", 99, 101)])
    assert D.adjust(quiet, [scheme]) == (quiet, [])
    fell = bars_of([("2023-07-19", 100, 100), ("2023-07-20", 60, 62)])
    assert D.adjust(fell, [scheme])[0][0]["c"] == 60
    for first in (0, None, 400.0):                                                          # no price, or one that can't be right
        bad = [{"t": "2023-07-19", "o": 100, "h": 100, "l": 100, "c": 100}, {"t": "2023-07-20", "o": first, "h": 100, "l": 90, "c": 95}]
        out, rows = D.adjust(bad, [ACT])
        assert out == bad and rows[0]["state"] == "unread"
        n = D.note(rows)
        assert n["tone"] == "warn" and "may count as a loss here or in buy and hold" in n["text"]
    late = bars_of([("2023-07-19", 100, 100), ("2023-09-20", 60, 62)])                      # the first candle two months on isn't the ex-date's
    assert D.adjust(late, [ACT])[1][0]["state"] == "unread"


def test_a_us_spin_off_is_scaled_only_when_the_source_has_not_done_it():
    ge = {"id": "g", "region": "US", "symbol": "GE", "kind": "demerger", "ex_date": "2024-04-02", "label": "Price adjustment", "text": "",
          "sub": "adj1253:1000"}
    done = bars_of([("2024-04-01", 140, 139.7), ("2024-04-02", 142, 137)])
    assert D.adjust(done, [ge])[0] == done
    raw = bars_of([("2024-04-01", 176, 175.0), ("2024-04-02", 142, 137)])
    assert D.adjust(raw, [ge])[0][0]["c"] == pytest.approx(175 / 1.253)


def test_intraday_candles_take_the_daily_factor():
    day = lambda d, p, q: [{"t": f"{d}T{h}:15:00+05:30", "o": p, "h": max(p, q), "l": min(p, q), "c": q, "v": 5} for h in ("09", "10")]     # noqa: E731
    intra = day("2023-07-19", 1410.0, 1419.0) + day("2023-07-20", 1290.0, 1300.0)
    got, rows = D.adjust(intra, [ACT], daily=lambda: bars_of(RAW))
    assert rows[0]["factor"] == pytest.approx(1290 / 1420.925, abs=1e-5) and got[0]["o"] == pytest.approx(1410 * 1290 / 1420.925)


def test_dividends_before_it_are_in_the_same_prices():
    rows = [{"ex_date": EX, "state": "adjusted", "factor": 0.5}]
    assert D.dividends([("2023-01-01", 10.0), (EX, 8.0), ("2024-01-01", 6.0)], rows) == [("2023-01-01", 5.0), (EX, 8.0), ("2024-01-01", 6.0)]


def test_whose_demergers_an_instrument_follows():
    assert D.share_of(INST) == ("IN", "RELIANCE")
    assert D.share_of({"market": "IN", "exchange": "NFO", "type": "FUT", "symbol": "RELIANCE26NOVFUT", "name": "RELIANCE", "fno": True}) == ("IN", "RELIANCE")
    assert D.share_of({"market": "US", "type": "EQ", "symbol": "GE"}) == ("US", "GE")
    for other in ({"market": "CRYPTO", "symbol": "BTC-USD"}, {"market": "IN", "type": "INDEX", "symbol": "NIFTY 50"},
                  {"market": "MCX", "type": "FUT", "exchange": "MCX", "name": "GOLD"}, None):
        assert D.share_of(other) is None


# ---------- the exchange's list ----------
def test_the_list_is_read_a_year_at_a_time_kept_and_serves_every_company(monkeypatch):
    kept, asked = {}, []
    monkeypatch.setattr(D.db, "get_setting", lambda k: kept.get(k))
    monkeypatch.setattr(D.db, "set_setting", lambda k, v: kept.__setitem__(k, v))
    monkeypatch.setattr(CA, "history", lambda *a, **k: [])
    monkeypatch.setattr(CA, "load_cached", lambda r: {"rows": []})

    class Feed:
        def demergers(self, year):
            asked.append(year)
            return [{"symbol": s, "subject": "Demerger", "exDate": d, "comp": s} for s, d in
                    (("RELIANCE", "20-Jul-2023"), ("ITC", "06-Jan-2025")) if d.endswith(str(year))]
    src = {"in": Feed()}
    today = date(2026, 10, 28)
    for sym in ("RELIANCE", "ITC", "TCS") * 20:                                             # a group of sixty: five reads in all
        CA.unadjusted("IN", sym, "2022-01-01", "2026-10-28", src)
    assert sorted(asked) == [2022, 2023, 2024, 2025, 2026]
    assert [r["ex_date"] for r in CA.unadjusted("IN", "ITC", "2022-01-01", "2026-10-28", src)] == ["2025-01-06"]
    D.forget()                                                                              # a restart: from the database, nothing asked
    assert D.read_years(2022, 2025, src, today) and len(asked) == 5
    assert len(next(iter(kept.values()))) < 2000


def test_the_list_down_leaves_the_prices_and_is_not_asked_for_every_company(monkeypatch):
    asked = []
    monkeypatch.setattr(D.db, "get_setting", lambda k: None)

    class Down:
        def demergers(self, year):
            asked.append(year)
            raise RuntimeError("down")
    D.setup(lambda: {"in": Down()}, force=True)
    monkeypatch.setattr(CA, "history", lambda *a, **k: [])
    monkeypatch.setattr(CA, "load_cached", lambda r: {"rows": []})
    for _ in range(30):
        assert D.apply(INST, bars_of(RAW)) == (bars_of(RAW), [])
    assert len(asked) == 1


# ---------- every surface ----------
def long_bars(rows=None):
    """Three hundred flat days before the ex-date at 1,000, two hundred after at 900: nothing lost but the split-off."""
    out, d = [], date(2022, 6, 1)
    while len(out) < 500:
        if d.weekday() < 5:
            p = 1000.0 if d.isoformat() < EX else 900.0
            out.append({"t": d.isoformat(), "o": p, "h": p, "l": p, "c": p, "v": 100})
        d += timedelta(days=1)
    return out


class Prov:
    market, max_days = "IN", {"1d": 3650}
    ready = staticmethod(lambda: True)
    warmup_days = staticmethod(lambda tf, candles=210: 10)

    def history(self, inst, tf, days, ttl=None):
        return long_bars()


@pytest.fixture()
def reg(monkeypatch, listed):
    monkeypatch.setattr(research, "closed_only", lambda bars, *a, **k: bars, raising=False)
    p = Prov()
    return NS(resolve=lambda iid: (p, {**INST, "id": iid, "symbol": iid.split(":")[1]}), provider=lambda m: p)


def loaded(reg, iid="IN:RELIANCE"):
    return research.load(reg, Strategy(**HOLD), NS(instrument=iid, days=3650, bars=None, upload=None, label="", start=None, end=None))


def test_a_test_and_its_buy_and_hold_lose_nothing_and_the_result_says_why(reg):
    d = loaded(reg)
    out = research.run(Strategy(**HOLD), d)
    assert out["stats"]["buy_hold_ret"] == pytest.approx(0, abs=0.01)
    assert out["demerger_note"]["tone"] == "info" and "RELIANCE (20 Jul 2023)" in out["demerger_note"]["text"]
    assert {b["c"] for b in d["bars"]} == {900.0}
    other = research.run(Strategy(**HOLD), loaded(reg, "IN:TCS"))                          # a company without one: its prices as they are
    assert other["stats"]["buy_hold_ret"] == pytest.approx(-10, abs=0.1) and other["demerger_note"] is None


def test_a_saved_result_keeps_its_figures_and_is_warned_of(monkeypatch):
    monkeypatch.setattr(D, "listed", lambda s: [dict(ACT)] if s == "RELIANCE" else [])
    exp = {"instrument": INST, "range": {"from": "2021-10-08", "to": "2026-10-08"}, "stats": {"ret": 1.0, "buy_hold": 8.7}}
    got = D.with_note(exp)
    assert got["stats"] == exp["stats"] and got["demerger_note"]["tone"] == "warn" and "Run it again" in got["demerger_note"]["text"]
    group = {"group": {"market": "IN", "members": [{"symbol": "TCS"}, {"symbol": "RELIANCE"}]}, "range": exp["range"]}
    assert "RELIANCE" in D.with_note(group)["demerger_note"]["text"]
    assert D.with_note({**exp, "range": {"from": "2024-01-01", "to": "2026-01-01"}})["demerger_note"] is None
    assert D.with_note({**exp, "demerger_note": None})["demerger_note"] is None             # a run since says so itself
    entry = {**exp, "id": "x", "owner": "u", "source": {}}
    assert library.public(entry)["demerger_note"]["tone"] == "warn"


def test_a_sip_test_uses_the_same_prices(reg, listed):
    bars, rows = D.apply(INST, long_bars())
    legs = [{"symbol": "RELIANCE", "demergers": rows}]
    assert {b["c"] for b in bars} == {900.0}
    assert sip_test.demerger_notes(legs, "2022-06-01", "2024-01-01")[0].startswith("Adjusted for a demerger: RELIANCE (20 Jul 2023)")


def test_a_screen_backtest_holds_over_it_without_a_loss(listed):
    screen_backtest.forget()
    px = screen_backtest.kept_prices("IN", "RELIANCE", 900, lambda r, s, d: long_bars())
    assert set(px["c"].tolist()) == {900.0} and px["demergers"][0]["ex_date"] == EX
    screen_backtest.forget()


@pytest.fixture()
def w(monkeypatch):
    built = world.build(monkeypatch)
    yield built
    built["close"]()


def test_a_replay_is_played_on_the_same_prices_and_says_it_only_at_the_end(w, monkeypatch):
    from app import main
    from tests.test_replay import PRO, start
    c = w["client"]
    prov = main.markets.provider("IN")
    real, ex, seen = prov.history, (date.today() - timedelta(days=450)).isoformat(), {}

    def dropped(inst, tf, days, ttl=None):
        bars = [dict(b) for b in real(inst, tf, days)]
        i = next(k for k, b in enumerate(bars) if b["t"][:10] >= ex)
        seen.setdefault("prev", bars[i - 1]["c"] * 2)
        seen.setdefault("first", bars[i]["o"])
        return [{**b, **{x: b[x] * 2 for x in "ohlc"}} if k < i else b for k, b in enumerate(bars)]
    monkeypatch.setattr(prov, "history", dropped)
    monkeypatch.setattr(CA, "unadjusted", lambda *a: [{**ACT, "ex_date": ex}])
    s = start(c).json()
    closes = [b["c"] for b in s["bars"]]
    assert max(a / b for a, b in zip(closes, closes[1:])) < 1.5, "no halving left in the replay"
    assert "demerger" not in str({k: v for k, v in s.items() if k != "bars"}).lower()
    out = c.post(f"/trade/replay/{s['id']}/finish", headers=PRO, json={"cursor": len(s["bars"]) - 1, "orders": []}).json()
    assert "in this replay" in out["demerger_note"]["text"]


# ---------- paper positions ----------
PAPER_ACT = {**ACT, "id": "ACME|demerger|2026-01-06|", "symbol": "ACME", "ex_date": "2026-01-06"}


@pytest.fixture()
def paper(monkeypatch):
    monkeypatch.setattr(CA, "unadjusted", lambda region, sym, frm, to, src: [dict(PAPER_ACT)] if sym == "ACME" and frm <= "2026-01-06" <= to else [])


def test_an_open_paper_position_is_the_same_money_at_the_first_price(monkeypatch, paper):
    from app import live
    mgr, row = stock_world(monkeypatch, [sbar(5, i, 1000.0) for i in range(40)], [])
    s = live.LiveSession(mgr, row)
    s._on_candle(sbar(5, 40, 1000.0))
    e = s.engine
    assert (e.qty, e.entry, e.sl) == (10, 1000.0, 990.0)
    s._on_candle(sbar(6, 0, 800.0, lo=796.0))                      # a fifth of the company split off; the 1% stop isn't hit by it
    assert not e.trades and e.entry == 800.0 and e.sl == 792.0 and e.qty == 12
    assert e.equity(800.0) == pytest.approx(100000, abs=5)         # the half share is paid in cash
    assert "so the business split off isn't a loss" in corp_events(e)[0]["why"]
    assert {b["c"] for b in s.bars} == {800.0}
    # a restart on either form of the history doesn't count it again
    for old in (1000.0, 800.0):
        mgr, row = stock_world(monkeypatch, [sbar(5, i, old) for i in range(41)] + [sbar(6, 0, 800.0)], [])
        s2 = live.LiveSession(mgr, {**row, "state": s.state()})
        assert s2.engine.entry == 800.0 and s2.engine.qty == 12 and len(corp_events(s2.engine)) == 1 and {b["c"] for b in s2.bars} == {800.0}


@pytest.mark.parametrize("old", [1000.0, 800.0])
def test_one_that_went_ex_while_the_server_was_down(monkeypatch, paper, old):
    from app import live
    mgr, row = stock_world(monkeypatch, [sbar(5, i, 1000.0) for i in range(40)], [])
    s = live.LiveSession(mgr, row)
    s._on_candle(sbar(5, 40, 1000.0))
    s.last_price = 1000.0
    mgr, row = stock_world(monkeypatch, [sbar(5, i, old) for i in range(41)] + [sbar(6, 0, 800.0, lo=796.0)], [])
    s2 = live.LiveSession(mgr, {**row, "state": s.state()})
    assert s2.engine.entry == pytest.approx(800.0) and s2.engine.qty == 12 and not s2.engine.trades


def test_a_member_of_a_group_is_counted_the_same_way(monkeypatch, paper):
    from app import group_live
    from app.options.signal import SignalFeed
    from tests.test_group_live import STRAT, row as grow
    mgr, srow = stock_world(monkeypatch, [sbar(5, i, 1000.0) for i in range(40)], [])
    prov = mgr.markets.provider("US")
    monkeypatch.setattr(mgr.markets, "resolve", lambda iid: (prov, {**srow["instrument"], "id": iid, "symbol": iid.split(":")[1]}))
    monkeypatch.setattr(mgr, "on_order", lambda s, ev: None)
    g = group_live.GroupLiveSession(mgr, {**grow(), "instrument": {"id": "GROUP:custom", "type": "GROUP", "market": "US", "maxOpen": 2,
                                                                  "members": ["US:ACME", "US:BETA"], "names": {}},
                                          "strategy": {**STRAT, "risk": {**STRAT["risk"], "sl": 1, "slippage": 0, "brokerage": 0}}})
    a = g.members[0]
    g._on_candle(a, sbar(5, 40, 1000.0))
    qty = a.engine.qty
    g._on_candle(a, sbar(6, 0, 800.0, lo=796.0))
    assert not a.engine.trades and a.engine.entry == 800.0 and a.engine.qty == int(qty * 1.25)


def test_an_options_strategys_rules_read_it_the_same_way(monkeypatch, paper):
    import app.live as live
    from app.models import Strategy as S
    from app.options.signal import SignalFeed
    monkeypatch.setattr(live, "drop_forming", lambda bars, tf: bars)
    # the rules: in while the price is above 900. The drop to 800 is the split-off, not the price falling below it... until the price does
    rules = S(name="x", tf="5m", side="long", entryJoin="all", entry=[{"l": {"t": "price"}, "op": "gt", "r": {"t": "num", "v": 0}}], exit=[],
              risk={"capital": 10000, "sl": 5})
    kite = NS(history=lambda token, tf, days: [sbar(5, i, 1000.0) for i in range(40)], _require=lambda: None, _throttle=lambda: None,
              kite=NS(ltp=lambda keys: {k: {"instrument_token": 1} for k in keys}))
    f = SignalFeed(kite, rules, "NSE:ACME")
    f.feed([sbar(5, 40, 1000.0)])
    since = f.want()
    f.feed([sbar(6, 0, 800.0, lo=796.0)])                          # a 5% stop would have gone at 950
    assert f.want() == since and not f.engine.trades and f.engine.entry == pytest.approx(800.0) and {b["c"] for b in f.bars} == {800.0}
    saved = f.dump()
    g = SignalFeed(NS(**{**vars(kite), "history": lambda *a: [sbar(5, i, 1000.0) for i in range(41)] + [sbar(6, 0, 800.0)]}), rules, "NSE:ACME", saved)
    assert g.want() == since and g.engine.entry == pytest.approx(800.0) and {b["c"] for b in g.bars} == {800.0}
    assert D.share_of(__import__("app.options.signal", fromlist=["x"]).spot_inst("NSE:NIFTY 50")) is None


def test_a_signals_position_counts_it_from_the_days_first_price(w, monkeypatch, paper):
    from app import signal_session as SS
    from tests.test_signals import session, send, url
    from app import main
    c = w["client"]
    path, s = url(c), session(c)
    assert send(c, path, {"session": s["id"], "action": "buy", "qty": 0.5}).status_code == 200
    ss = main.manager.sessions[s["id"]]
    ss.inst = {**ss.inst, "market": "US", "type": "EQ", "symbol": "ACME"}
    ss.corp.region = "US"
    avg = ss.avg
    ss.corp.pending = [dict(PAPER_ACT, ex_date=date.today().isoformat())]
    ss.entry_t = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    monkeypatch.setattr(SS, "market_open", lambda *a, **k: True)
    monkeypatch.setattr(ss.corp, "today", lambda now=None: date.today().isoformat())
    yday = (date.today() - timedelta(days=1)).isoformat()
    monkeypatch.setattr(ss, "prov", NS(history=lambda *a, **k: bars_of([(yday, 1000, 1000)])))
    ss._demerged()
    assert ss.avg == avg and ss.corp.pending                      # that day's price isn't in yet: asked again
    ss._next_demerger = 0
    monkeypatch.setattr(ss, "prov", NS(history=lambda *a, **k: bars_of([(yday, 1000, 1000), (date.today().isoformat(), 800, 810)])))
    ss._demerged()
    assert ss.avg == pytest.approx(avg * 0.8) and not ss.corp.pending


# ---------- nothing left out ----------
# every file that reads an instrument's past candles, and whether they test or trade on them
USES_THE_RULE = {"research.py": "demergers.apply(", "replay_routes.py": "demergers.apply(", "sip_test.py": "demergers.apply(",
                 "options_bt_routes.py": "demergers.apply(", "screen_backtest.py": "demergers.apply(", "live.py": "PaperActions(",
                 "group_live.py": "PaperActions(", "options/signal.py": "PaperActions(", "signal_session.py": "demergers.position_factor("}
SHOWS_OR_SCANS = {"main.py", "rotation.py", "scan.py", "chart_routes.py", "watch_quotes.py", "platform_check.py", "fixtures.py",
                  "intel/theme_routes.py", "intel/company.py", "data/__init__.py", "data/mcx.py", "data/yahoo_markets.py",
                  "market_board.py"}   # My space's market tiles: a month of a commodity's, a pair's or a coin's closes, drawn and never tested on


def test_every_file_that_reads_past_candles_uses_the_rule_or_is_known_not_to_test_on_them():
    reads = {str(p.relative_to(APP)) for p in APP.rglob("*.py")
             if re.search(r"(?:prov|kite|provider\(\w+\))\.history\(", p.read_text())}
    assert reads <= set(USES_THE_RULE) | SHOWS_OR_SCANS, "a new reader of past prices: does it test or trade on them? Then demergers.apply"
    for f, call in USES_THE_RULE.items():
        assert call in (APP / f).read_text(), f
    # everything else that tests goes through research.load: a test, a group, the try-out, several strategies together, the library's own
    for f, call in {"main.py": "research.load(", "universes.py": "load(registry, strategy, _Req(", "guest_try.py": "research.load(",
                    "basket.py": "load(registry, strategy, _Req("}.items():
        assert call in (APP / f).read_text(), f
    main = (APP / "main.py").read_text()
    assert "demergers.setup(corp_job.sources)" in main and "map(demergers.with_note," in main


def test_a_company_that_could_not_be_read_is_asked_again_after_a_restart():
    from app import corp_actions as CA

    class Down:
        def actions_of(self, sym):
            raise KeyError("down")

    class Up:
        def actions_of(self, sym):
            return "nse", [{"symbol": "RELIANCE", "subject": "Demerger", "exDate": "20-Jul-2023", "recDate": "20-Jul-2023", "comp": "Reliance Industries"}]
    assert CA._own_list("RELIANCE", Down()) == []
    assert CA._own_list("RELIANCE", Up()) == []            # a list that is down isn't asked for ten minutes
    CA.forget_all()
    assert [r["ex_date"] for r in CA._own_list("RELIANCE", Up())] == ["2023-07-20"]
