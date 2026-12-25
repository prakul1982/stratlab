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
