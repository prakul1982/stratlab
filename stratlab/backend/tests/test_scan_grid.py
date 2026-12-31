"""web249, page 70: every ready-made rule for every company of a group in one answer (app/scan_grid.py, GET /research/scan/grid), and the daily alert on any of the eight.
On the made-up market of test_scan_presets: every US stock flat but AAPL, a breakout on its last day."""
import json
from datetime import datetime, timezone

import pytest

from app import closes, scan, scan_grid as G, scan_presets as P, screens
from tests.test_scan_presets import ADVICE, PROVIDERS, bars, client, noise  # noqa: F401  (client is a fixture)


@pytest.fixture(autouse=True)
def stored(monkeypatch):
    monkeypatch.setattr(screens, "load_index", lambda region: {"rows": [
        {"symbol": "AAPL", "name": "Apple", "sector": "Technology", "industry": "Phones", "market_cap": 3e6, "from_high": 0.0, "chg_1y": 12.5, "vol_x": 1.4}]})
    monkeypatch.setattr(closes, "lines", lambda region, symbols, groups=(): {"days": [], "s": {"AAPL": [None] + [100.0] * 199 + [110.0], "MSFT": [50.0] * 60}, "i": {}})


def keep(c, **more):
    P.save("sp500", P.build({"AAPL": P.whole(bars(c.flat + [c.top + 5])), "MSFT": P.whole(bars(c.flat)), **more}))


def test_the_daily_run_keeps_every_stock_it_read_with_where_its_trend_stands(client):
    keep(client)
    doc = P.load("sp500")
    assert set(doc["all"]) == {"AAPL", "MSFT"} and doc["checked"] == 2
    got = P.read_doc(doc)
    want = scan.analyse(bars(client.flat + [client.top + 5]))
    assert got["AAPL"]["state"] == {k: want[k] for k in P.STATE} and "high52" in got["AAPL"]["matches"] and got["MSFT"]["matches"].keys() <= {p["id"] for p in P.PRESETS}
    # a run stored before Release 249 holds its matches alone: read as they are, nothing made up about the rest
    old = {k: v for k, v in doc.items() if k != "all"}
    assert set(P.read_doc(old)) == {r["s"] for r in doc["rows"]} and P.read_doc(None) == {}


def test_a_large_group_is_one_read_of_the_daily_run(client, monkeypatch):
    keep(client)
    monkeypatch.setattr(scan, "_bars", lambda *a: pytest.fail("a stored group reads no chart"))
    r = client.get("/research/scan/grid?region=US&set=sp500")
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["name"] == "S&P 500" and b["stored"] and b["checked"] == 2 and b["as_of"] == "2026-09-30" and b["counts"]["high52"] == 1
    a = b["rows"][0]
    assert a["symbol"] == "AAPL" and a["name"] == "Apple" and a["sector"] == "Technology" and a["currency"] == "USD" and a["chg_1y"] == 12.5
    assert a["matches"]["high52"][:2] == [0, "2026-09-30"] and "previous 252-day high" in a["matches"]["high52"][2]
    assert a["over_200"] == pytest.approx((110 / ((199 * 100 + 110) / 200) - 1) * 100, abs=0.01) and len(a["line"]) == G.LINE and a["line"][-1] == 100
    m = next(x for x in b["rows"] if x["symbol"] == "MSFT")          # read and shown, a match or not
    assert m["price"] and m["name"] and "over_200" not in m
    assert not ADVICE.search(str(b)) and not PROVIDERS.search(str(b))
    assert client.get("/research/scan/grid?region=IN&set=nifty500").status_code == 404


def test_a_small_group_takes_what_the_daily_run_read_and_reads_the_rest_to_the_same_day(client, monkeypatch):
    keep(client)
    asked = []
    monkeypatch.setattr(scan, "_bars", lambda registry, iid: (asked.append(iid.split(":")[1]), bars(client.flat))[1])
    b = client.get("/research/scan/grid?region=US&set=us_mega").json()
    assert b["checked"] == b["asked"] == 20 and not b["stored"] and not b["live"]
    assert set(asked) == {r["symbol"] for r in b["rows"]} - {"AAPL", "MSFT"}
    assert [r["symbol"] for r in b["rows"]][0] == "AAPL" and b["counts"]["high52"] == 1
    asked.clear()
    client.get("/research/scan/grid?region=US&set=us_mega")
    assert asked == [], "the same group again within five minutes reads no chart"
    # "Read the charts now": every one of them, the stored answer aside
    b = client.get("/research/scan/grid?region=US&set=us_mega&now=true").json()
    assert len(set(asked)) == 20 and b["counts"]["high52"] == 0


def test_while_the_market_trades_a_volume_rule_is_judged_on_the_last_whole_session(client, monkeypatch):
    from app import main
    surge = bars([100.0] * 299 + [101.0])
    surge[-1]["v"] = surge[-2]["v"] * 9
    monkeypatch.setattr(scan, "_bars", lambda registry, iid: surge)
    monkeypatch.setattr(main.research_routes, "market_open", lambda region: True)
    monkeypatch.setattr("app.intel.company.market_today", lambda region: "2026-09-30")
    b = client.get("/research/scan/grid?region=US&set=us_mega&now=true").json()
    assert b["live"] and b["whole_session"] and b["counts"]["volume_surge"] == 0
    monkeypatch.setattr(main.research_routes, "market_open", lambda region: False)
    main._results.clear()
    assert client.get("/research/scan/grid?region=US&set=us_mega&now=true").json()["counts"]["volume_surge"] == 20


def test_an_empty_watchlist_and_a_plan_without_scans_are_said(client):
    r = client.get("/research/scan/grid?region=US")
    assert r.status_code == 400 and "watchlist has no stocks" in r.text
    client.who["p"] = {"id": "u1", "plan": "free", "_plan": "free"}
    assert client.get("/research/scan/grid?region=US&set=us_mega").status_code == 402


def test_the_small_line_runs_from_the_years_low_to_its_high():
    line = G.shape([None] + [float(x) for x in range(100)])
    assert len(line) == G.LINE and line[0] == 0 and line[-1] == 100 and line == sorted(line)
    assert G.shape([1.0] * 20) == [] and set(G.shape([5.0] * 60)) == {50}


# ---------- the daily alert, on any of the rules ----------
def test_an_alert_is_kept_for_each_rule_and_an_older_one_is_the_stage_2_rule(client):
    client.kv["scanalert:u1"] = json.dumps({"uid": "u1", "on": True})
    assert scan.alert_on("u1") and scan.alert_rules("u1") == ["st_s2"]
    r = client.put("/research/scan/alerts", json={"on": True, "rule": "golden_cross"}).json()
    assert r["alerts"] is True and r["alert_rules"] == ["st_s2", "golden_cross"]
    r = client.put("/research/scan/alerts", json={"on": False}).json()
    assert r["alerts"] is False and r["alert_rules"] == ["golden_cross"]
    assert client.get("/research/scan/sets?region=US").json()["alert_rules"] == ["golden_cross"]
    assert client.put("/research/scan/alerts", json={"on": True, "rule": "nope"}).status_code == 404
    client.put("/research/scan/alerts", json={"on": False, "rule": "golden_cross"})
    assert scan.alert_rules("u1") == [] and json.loads(client.kv["scanalert:u1"])["on"] is False


def test_a_rule_alert_tells_the_day_a_stock_starts_to_match_and_not_again(client, monkeypatch):
    from app import db, main
    base = [100.0] * 60 + [120.0] * 200
    series = {"AAA": bars(base + [102.0]), "BBB": bars(base + [102.0, 102.0]), "CCC": bars(base)}          # near its low today; since yesterday; not
    monkeypatch.setattr(scan, "_bars", lambda registry, iid: series[iid.split(":")[1]])
    got = scan.newly(main.markets, "US", [{"symbol": s} for s in series], ["near_low52", "high52"], None)
    assert got == {"near_low52": ["AAA"]}
    assert scan.newly(main.markets, "US", [{"symbol": "AAA"}], ["near_low52"], "2026-10-02") == {}, "a chart a day behind says nothing about today"
    text = scan.rule_text("US", "near_low52", ["AAA"])
    assert "Near 52-week low on your US watchlist: AAA." in text and "not advice" in text
    # the day's run sends one message for all of a person's rules
    client.kv["watchlist:u1"] = json.dumps({"items": [{"region": "US", "symbol": s} for s in series]})
    scan.set_alert("u1", True, "near_low52")
    monkeypatch.setattr(db, "all_settings_with_prefix", lambda p, page=1000: [(k, v) for k, v in client.kv.items() if k.startswith(p)])
    monkeypatch.setattr(db, "get_profile", lambda uid: {"id": uid})
    monkeypatch.setattr("app.data.calendar.is_trading_day", lambda m, d: True)
    sent = []
    job = scan.Alerts(main.markets, notify=lambda p, s, t, url: sent.append((s, t, url)), can_alert=lambda p: True)
    job.tick(datetime(2026, 10, 1, 20, 55, tzinfo=timezone.utc))
    assert len(sent) == 1 and sent[0][0] == "StratLab: trend scan matches" and "AAA" in sent[0][1] and "Stage 2 + Supertrend" not in sent[0][1] and sent[0][2] == "/research/scan"


CROSS = {"l": {"t": "price"}, "op": "xa", "r": {"t": "sma", "p": 20}}


def test_a_kept_scan_of_ones_own_alerts_as_a_ready_made_rule_does(client, monkeypatch):
    from datetime import datetime, timezone
    from app import db, main
    from app import scan_presets as P
    pro = {"id": "u1", "plan": "pro", "_plan": "pro"}
    main.app.dependency_overrides[main.current_profile] = lambda: pro
    keep = lambda name, region="US": client.put("/research/scan/custom", json={"name": name, "region": region, "rules": [CROSS], "within": 5}).json()["items"][-1]["id"]  # noqa: E731
    mine, india = keep("Back over its 20-day"), keep("India one", "IN")
    put = lambda rule, on=True: client.put("/research/scan/alerts", json={"on": on, "rule": rule})  # noqa: E731
    assert put("c-not-kept").status_code == 404, "only a scan the account keeps can be stored"
    assert put(mine).json()["alert_rules"] == [mine] and put("golden_cross").json()["alert_rules"] == ["golden_cross", mine]
    assert put(india).status_code == 200
    sets = client.get("/research/scan/sets?region=US").json()
    assert sets["own"] == [{"id": mine, "name": "Back over its 20-day"}], "the market's own scans only"
    assert client.get("/alerts").json()["scans"][:2] == [{"id": "golden_cross", "name": P.BY_ID["golden_cross"]["name"]}, {"id": mine, "name": "Back over its 20-day"}]
    # the day's run: crossed today; crossed the day before (told then); never
    base = [100.0] * 100
    series = {"AAA": bars(base + [90.0] * 5 + [110.0]), "BBB": bars(base + [90.0] * 4 + [110.0, 111.0]), "CCC": bars(base + [90.0] * 6)}
    monkeypatch.setattr(scan, "_bars", lambda registry, iid: series[iid.split(":")[1]])
    monkeypatch.setattr(scan, "session_day", lambda market, now=None: None)
    client.kv["watchlist:u1"] = json.dumps({"items": [{"region": "US", "symbol": s} for s in series]})
    monkeypatch.setattr(db, "all_settings_with_prefix", lambda p, page=1000: [(k, v) for k, v in client.kv.items() if k.startswith(p)])
    monkeypatch.setattr(db, "get_profile", lambda uid: {"id": uid})
    monkeypatch.setattr("app.data.calendar.is_trading_day", lambda m, d: True)
    sent, ok = [], [False]
    run = lambda day: scan.Alerts(main.markets, notify=lambda p, s, t, url: sent.append((s, t, url)), can_alert=lambda p: ok[0]).tick(datetime(2026, 10, day, 20, 55, tzinfo=timezone.utc))  # noqa: E731
    run(1)
    assert sent == [], "a plan without scans, or no way to reach the person: nothing goes"
    ok[0] = True
    run(2)
    assert len(sent) == 1 and sent[0][0] == "StratLab: trend scan matches" and sent[0][2] == "/research/scan"
    assert "Back over its 20-day on your US watchlist: AAA. Your rules: " in sent[0][1] and "not advice" in sent[0][1]
    assert "BBB" not in sent[0][1] and "India one" not in sent[0][1]
    # deleting the scan ends its alert, and turning one off leaves the others
    client.delete(f"/research/scan/custom/{mine}")
    assert scan.alert_rules("u1") == ["golden_cross", india] and mine not in client.kv["scanalert:u1"]
    assert put("golden_cross", False).json()["alert_rules"] == [india]


def test_one_kept_scan_that_cannot_be_worked_out_leaves_the_others(client):
    from app import scan_presets as P
    client.kv["scancustom:u1"] = json.dumps([{"id": "c1", "name": "Old", "region": "US", "rules": [{"l": {"t": "gone"}, "op": "gt", "r": {"t": "num", "n": 1}}], "within": 1},
                                             {"id": "c2", "name": "Good", "region": "US", "rules": [CROSS], "within": 1}])
    assert [x["id"] for x in P.own_rules("u1", "US", ["c1", "c2"])] == ["c2"] and P.own_rules("u1", "IN", ["c2"]) == []
