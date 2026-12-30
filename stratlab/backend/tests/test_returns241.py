"""Release 241: the closes a company's returns are counted from (GET /research/returns), by the one rule the theme pages use (theme_prices.base), so
a company's card and the theme it is in never show two returns for the same period."""
from datetime import date, timedelta

import pytest

from app.intel import theme_prices as TP
from tests import world

PRO = world.headers("pro-token")


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    yield built
    built["close"]()


def test_a_period_counts_from_the_last_close_on_or_before_the_same_day():
    # Friday 24 July is the last close on or before Sunday 26 July; the close after it (Monday) is never used
    pairs = [(date(2026, 1, 23), 80.0), (date(2026, 7, 24), 100.0), (date(2026, 7, 27), 150.0), (date(2026, 10, 26), 120.0)]
    assert TP.base(pairs, 3) == (date(2026, 7, 24), 100.0)
    assert TP.change(pairs, 3) == 20.0
    assert TP.base(pairs, 9) == (date(2026, 1, 23), 80.0)
    assert TP.base(pairs, 12) is None and TP.change(pairs, 12) is None            # older than its first close: nothing, never its whole life as a year
    assert TP.base(pairs[:1], 1) is None and TP.base([], 1) is None


@pytest.mark.parametrize("region,sym", [("IN", "INFY"), ("US", "AAPL")])
def test_the_route_gives_the_chart_s_own_closes(w, region, sym):
    c = w["client"]
    r = c.get(f"/research/returns/{region}/{sym}", headers=PRO)
    assert r.status_code == 200, r.text[:200]
    got = r.json()
    bars = {b["t"][:10]: b["c"] for b in c.get(f"/research/chart/{region}/{sym}?range=5y&tf=1d", headers=PRO).json()["candles"]}
    assert set(got["base"]) == {"1M", "3M", "6M", "1Y", "3Y", "5Y"}
    assert got["base"]["1M"], "a month back is there in the test world"
    assert got["last"] == bars[got["as_of"]]
    for k, b in got["base"].items():
        if b:
            assert bars[b["day"]] == b["close"], k
            assert b["day"] >= got["from"], k
        else:
            months = {"1M": 1, "3M": 3, "6M": 6, "1Y": 12, "3Y": 36, "5Y": 60}[k]
            assert date.fromisoformat(got["from"]) > TP.months_back(date.fromisoformat(got["as_of"]), months), k
    days = [b["day"] for b in got["base"].values() if b]
    assert days == sorted(days, reverse=True)                                    # a longer period starts earlier


def test_a_symbol_that_is_not_one_is_refused_and_a_signed_out_visitor_too(w):
    c = w["client"]
    assert c.get("/research/returns/XX/INFY", headers=PRO).status_code == 400
    assert c.get("/research/returns/IN/INFY").status_code == 401


def test_the_newest_day_s_own_date_isn_t_ahead_of_today(w):
    got = w["client"].get("/research/returns/IN/INFY", headers=PRO).json()
    assert date.fromisoformat(got["as_of"]) <= date.today() + timedelta(days=1)


def test_a_theme_has_its_six_months_too():
    """30 Dec 2026: the theme page sets 1, 3 and 6 months, 1 and 3 years against the index, each counted by the one rule (base)."""
    from datetime import date, timedelta
    day0 = date(2023, 1, 2)
    bars = [{"t": (day0 + timedelta(days=i)).isoformat(), "c": 100 + i * 0.1} for i in range(1300)]
    red = TP.reduce_bars(bars)
    assert set(red["ret"]) == {"1M", "3M", "6M", "1Y", "3Y"} and red["ret"]["6M"] == TP.change(TP._pairs(bars), 6) and red["ret"]["3M"] < red["ret"]["6M"] < red["ret"]["1Y"]
    out = TP.compute([("A", "A"), ("B", "B")], {"A": red, "B": red}, red, "NIFTY 500")
    assert out["median"]["6M"] == {"median": red["ret"]["6M"], "n": 2} and out["returns"]["6M"] == {"theme": red["ret"]["6M"], "bench": red["ret"]["6M"]}
    # a company read from the day's stored row only has no six months yet: said as not there, never as another period's
    row = TP.from_daily_row([100.0, 1, 2, 3, 4, 5, 6, 0, 0], "2026-10-27")
    assert row["ret"]["6M"] is None and TP.compute([("A", "A")], {"A": row}, None, "NIFTY 500")["median"]["6M"] is None
