"""Release 241: the Screener's sliders (where every company sits on each filter), the picture's circles (every match, not one page of them), and
the four new number filters: market value as an amount, the month's, quarter's and year's price change, and volume against its average."""
import json

import pytest

from app import db, heatmap, screens
from tests.fake_db import headers
from tests.test_screens import facts, store_pages, syms, w  # noqa: F401


@pytest.fixture
def moved(w):  # noqa: F811
    store_pages()
    #                        close, 1d, 1w, 1m, 3m, ytd, 1y, volume, its 20-day average
    heatmap.save("IN", "2026-10-01", {"RELIANCE": [100.0, 1, 2, 3.5, -4.0, 9, 25.0, 3000, 1500], "TCS": [3000.0, 1, 2, -6.0, 8.0, 9, None, 10, None]})
    screens.build_index("IN")
    return w


def test_the_moves_come_from_the_stored_rows_and_a_blank_never_matches(moved):
    rows = {r["symbol"]: r for r in screens.load_index("IN")["rows"]}
    assert (rows["RELIANCE"]["chg_1m"], rows["RELIANCE"]["chg_3m"], rows["RELIANCE"]["chg_1y"], rows["RELIANCE"]["vol_x"]) == (3.5, -4.0, 25.0, 2.0)
    assert rows["TCS"]["chg_1y"] is None and rows["TCS"]["vol_x"] is None and rows["SMALLCO"]["chg_1m"] is None
    out = screens.run("IN", {"ranges": {"chg_1y": {"min": 20}}})
    assert syms(out) == ["RELIANCE"] and out["no_value"] == {"chg_1y": 3}
    assert syms(screens.run("IN", {"ranges": {"market_cap": {"min": 1000, "max": 30000}}}, "chg_3m", False)) == ["RELIANCE", "HDFCBANK"]


def test_market_value_reads_in_its_own_money(moved):
    f = screens.clean("IN", {"ranges": {"market_cap": {"min": 20000, "max": 300000}, "vol_x": {"min": 1.5}}})
    assert screens.describe("IN", f) == ["Market value between ₹20,000 crore and ₹300,000 crore", "Volume against its average at least 1.5"]
    assert screens.describe("US", screens.clean("US", {"ranges": {"market_cap": {"max": 5000}}})) == ["Market value at most $5,000 million"]


def test_the_spread_counts_every_company_with_a_figure(moved):
    s = screens.spread("IN")
    cap = s["measures"]["market_cap"]
    assert cap["log"] and sum(cap["bins"]) == cap["n"] == 4 and len(cap["bins"]) == screens.SPREAD_BINS and cap["lo"] <= 900 and cap["hi"] >= 1200000
    assert s["measures"]["roe"]["lo"] <= -4 and "chg_1y" not in s["measures"]          # one company alone is no spread
    assert screens.spread("IN") is s                                                   # worked out once for each state of the index
    db.set_setting(screens.INDEX_KEY + "IN", json.dumps({"rows": []}))
    screens._mem.clear()
    assert screens.spread("IN")["measures"] == {} and "promoters" not in screens.spread("US")["measures"]


def test_the_picture_has_every_match_and_only_the_first_page_carries_it(moved, monkeypatch):
    out = screens.run("IN", {}, limit=1, points=["market_cap", "chg_1y", "chg_1y"])
    assert len(out["rows"]) == 1 and out["points"]["of"] == 4 and out["points"]["columns"] == ["market_cap", "chg_1y"]
    assert out["points"]["rows"][0] == ["TCS", "Tata Consultancy", "Information Technology", 1200000.0, 1200000.0, None]
    assert "points" not in screens.run("IN", {}, offset=1, points=["roe"]) and "points" not in screens.run("IN", {})
    with pytest.raises(screens.ScreenError):
        screens.run("IN", {}, points=["symbol"])
    monkeypatch.setattr(screens, "MAX_POINTS", 2)
    assert [r[0] for r in screens.run("IN", {}, "name", False, points=["roe"])["points"]["rows"]] == ["TCS", "HDFCBANK"]          # the same value: by name


def test_the_endpoints(moved):
    c = moved["client"]
    assert c.get("/research/screens/spread?region=IN").status_code in (401, 403)
    h = headers("pro-token")
    got = c.get("/research/screens/spread?region=IN", headers=h).json()
    got = got.get("data", got)
    assert got["indexed"] == 4 and got["measures"]["roe"]["n"] == 4
    ran = c.post("/research/screens/run", headers=h, json={"region": "IN", "points": ["market_cap", "roe"]}).json()
    assert len(ran.get("data", ran)["points"]["rows"]) == 4
    assert c.post("/research/screens/run", headers=h, json={"region": "IN", "points": ["nope"]}).status_code == 400


def test_a_problem_with_the_stored_moves_never_costs_the_screen(w, monkeypatch):  # noqa: F811
    store_pages()
    monkeypatch.setattr(heatmap, "load", lambda region: 1 / 0)
    screens.build_index("IN")
    assert screens.run("IN", {})["total"] == 4 and screens.load_index("IN")["rows"][0]["chg_1y"] is None


# ---------- a price change over the reader's own period ("Custom…") ----------
@pytest.fixture
def held(moved):
    from app import closes
    closes.clear()
    k = closes.Keeper("2026-10-01")
    k.add("RELIANCE", [{"t": d, "c": c} for d, c in (("2026-03-02", 100.0), ("2026-07-03", 160.0), ("2026-09-30", 200.0), ("2026-10-01", 210.0))])
    k.add("TCS", [{"t": d, "c": c} for d, c in (("2026-03-02", 4000.0), ("2026-07-03", 3000.0), ("2026-10-01", 3300.0))])
    k.add("HDFCBANK", [{"t": d, "c": c} for d, c in (("2026-09-30", 500.0), ("2026-10-01", 505.0))])          # listed in September
    days = closes.save("IN", k, "2026-10-01")
    heatmap.save("IN", "2026-10-01", heatmap.load("IN")["stocks"], held=days)
    yield moved
    closes.clear()


OWN, LAST_N = "chg_20260303_20260930", "chg_d90"


def test_a_period_the_reader_types_is_a_filter_a_column_a_sort_and_a_measure_of_the_picture(held):
    out = screens.run("IN", {"ranges": {OWN: {"min": 50}}}, OWN, True, points=["market_cap", OWN])
    assert syms(out) == ["RELIANCE"] and out["rows"][0][OWN] == 100.0          # 200 on 30 Sep against 100 on 2 Mar, the last close by 3 Mar
    assert out["points"]["rows"][0][-1] == 100.0 and out["periods"] == {OWN: ["2026-03-02", "2026-09-30"]}
    assert out["no_value"] == {OWN: 3}                                         # HDFCBANK wasn't listed by then, TCS had no close near the end, SMALLCO has none
    # the last 90 days end at the newest close held: 1 Oct against 3 Jul
    rows = {r["symbol"]: r[LAST_N] for r in screens.run("IN", {}, periods=[LAST_N])["rows"]}
    assert rows == {"RELIANCE": 31.25, "TCS": 10.0, "HDFCBANK": None, "SMALLCO": None}
    assert LAST_N not in screens.load_index("IN")["rows"][0] and "periods" not in screens.run("IN", {})          # the shared list stays as it is
    assert syms(screens.run("IN", {}, LAST_N, False))[:2] == ["TCS", "RELIANCE"]


def test_a_period_in_words_and_what_is_said_of_one_that_is_not_held(held):
    f = screens.clean("IN", {"ranges": {OWN: {"min": 12, "max": 48}, LAST_N: {"max": 0}}})
    assert screens.describe("IN", f) == ["Price change, 3 Mar to 30 Sep 2026 between 12% and 48%", "Price change, last 90 days at most 0%"]
    assert screens.measure("chg_20251229_20260105")[0] == "Price change, 29 Dec 2025 to 5 Jan 2026" and screens.measure("chg_d1")[0] == "Price change, last 1 day"
    for bad in ("chg_d0", "chg_20260930_20260303", "chg_20261399_20261401", "chg_d9999", "chg_2m", "chg_d90x"):
        with pytest.raises(screens.ScreenError):
            screens.clean("IN", {"ranges": {bad: {"min": 1}}})
        with pytest.raises(screens.ScreenError):
            screens.run("IN", {}, bad)
    for early in ("chg_20250101_20260930", "chg_d400"):
        with pytest.raises(screens.ScreenError, match="days held start on 2 Mar 2026"):
            screens.run("IN", {"ranges": {early: {"min": 1}}})
    with pytest.raises(screens.ScreenError, match="newest day held is 1 Oct 2026"):
        screens.run("IN", {}, periods=["chg_20260303_20261231"])
    with pytest.raises(screens.ScreenError, match="up to 6 periods"):
        screens.run("IN", {}, periods=[f"chg_d{n}" for n in range(1, 8)])


def test_its_slider_and_what_the_page_may_offer(held):
    s = screens.spread("IN", [LAST_N, "roe"])
    assert s["measures"][LAST_N]["n"] == 2 and "roe" in s["measures"] and LAST_N not in screens.spread("IN")["measures"]
    assert screens.meta("IN")["periods"] == ["2026-03-02", "2026-10-01"] and screens.meta("US")["periods"] is None
    c = held["client"]
    got = c.get(f"/research/screens/spread?region=IN&periods={LAST_N}", headers=headers("pro-token")).json()
    assert LAST_N in got["measures"]
    r = c.get("/research/screens/spread?region=IN&periods=chg_d400", headers=headers("pro-token"))
    assert r.status_code == 400 and "days held start on" in r.text
    ran = c.post("/research/screens/run", json={"region": "IN", "filters": {"ranges": {OWN: {"min": 50}}}, "sort": OWN, "periods": [LAST_N]}, headers=headers("pro-token"))
    assert ran.status_code == 200 and ran.json()["rows"][0][LAST_N] == 31.25


def test_a_saved_screen_and_its_weekly_note_work_it_out_again(held, monkeypatch):
    from datetime import datetime, timezone
    from app import closes
    s = screens.save("u-1", {"name": "Risers", "region": "IN", "filters": {"ranges": {LAST_N: {"min": 20}}}, "sort": LAST_N, "notify": True}, 5)
    fixed = screens.save("u-1", {"name": "Two days", "region": "IN", "filters": {"ranges": {OWN: {"min": 50}}}, "notify": True}, 5)
    assert s["matched"] == ["RELIANCE"] == fixed["matched"] and screens.view(s)["conditions"] == ["Price change, last 90 days at least 20%"]
    # the next session: TCS has jumped, and the days held now start after the fixed screen's first day
    k = closes.Keeper("2026-10-02")
    for sym, a, b in (("RELIANCE", 160.0, 215.0), ("TCS", 3000.0, 4500.0)):
        k.add(sym, [{"t": "2026-07-03", "c": a}, {"t": "2026-10-02", "c": b}])
    closes.save("IN", k, "2026-10-02")
    sent = []
    n = screens.weekly(datetime(2026, 10, 3, 4, tzinfo=timezone.utc), lambda uid: {"id": uid}, lambda p: 5, send=lambda p, subject, text, html: sent.append((subject, text)) or ["email"])
    assert n == 1 and "Risers" in sent[0][0] and "TCS" in sent[0][1] and "last 90 days at least 20%" in sent[0][1]
    kept = {x["name"]: x["matched"] for x in screens.items("u-1")}
    assert kept == {"Risers": ["RELIANCE", "TCS"], "Two days": ["RELIANCE"]}          # its days are no longer held: left as it was, never emptied


def test_a_ready_screen_counts_what_running_it_finds_in_both_markets(moved):
    """The redesign (30 Dec 2026): the six boxes the page starts from say how many companies meet each; the same filters run from the page find as many."""
    c, h = moved["client"], headers("pro-token")
    screens.build_index("US")
    for region in ("IN", "US"):
        got = c.get(f"/research/screens/ready?region={region}", headers=h).json()
        assert [s["id"] for s in got["screens"]] == [sid for sid, _ in screens.READY] and got["indexed"] == len(screens.load_index(region)["rows"])
        for s in got["screens"]:
            assert s["count"] == c.post("/research/screens/run", headers=h, json={"region": region, "filters": s["filters"]}).json()["total"], (region, s["id"])
    assert any(s["count"] for s in screens.ready("IN")["screens"])
    # a new index is counted again
    was = {s["id"]: s["count"] for s in screens.ready("IN")["screens"]}
    screens._mem["IN"][1]["rows"].append({**screens.load_index("IN")["rows"][0], "symbol": "NEWCO", "pe": 3.0})
    assert {s["id"]: s["count"] for s in screens.ready("IN")["screens"]}["cheap"] == was["cheap"] + 1
    assert c.get("/research/screens/ready").status_code == 401
