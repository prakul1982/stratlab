"""A period the reader types (Release 241): the daily run keeps every stock's closes as it reads them, and the change between two days is worked out from
them by hand's own arithmetic: the last close on or before each day, never the nearest of the fixed steps."""
import pytest

from app import breadth, closes, heatmap
from tests import world as W
from tests.fake_db import headers
from tests.test_breadth import IST_OPEN, LAST, bars, market, mem, runner, weekdays  # noqa: F401  (mem is a fixture)


@pytest.fixture(autouse=True)
def fresh():
    closes.clear()
    heatmap.clear()
    yield
    closes.clear()
    heatmap.clear()


def keep(**stocks):
    k = closes.Keeper("2026-09-30")
    for s, by in stocks.items():
        k.add(s, [{"t": f"{d}T00:00:00+05:30", "c": c} for d, c in by.items()])
    return k


def test_the_change_between_two_days_is_from_the_last_close_on_or_before_each(mem):  # noqa: F811
    k = keep(A={"2026-03-02": 100.0, "2026-03-04": 110.0, "2026-09-18": 165.0, "2026-09-21": 330.0},
             PENNY={"2026-03-02": 0.0125, "2026-09-18": 0.0375}, LATER={"2026-03-04": 50.0, "2026-09-18": 60.0},
             GONE={"2026-03-02": 10.0, "2026-03-04": 12.0})
    k.add_index("nifty500", {"2026-03-02": 20000.0, "2026-03-04": 20100.0, "2026-09-18": 21000.0})
    assert closes.save("IN", k, "2026-09-21") == ["2026-03-02", "2026-09-21"]
    got = closes.moves("IN", "2026-03-03", "2026-09-20")          # a Tuesday with no session here, and a Sunday
    assert (got["from"], got["to"]) == ("2026-03-02", "2026-09-18")
    # A 100 to 165; the penny stock's fractions are whole; LATER had no close by the first day and GONE none for months before the last
    assert got["stocks"] == {"A": 65.0, "PENNY": 200.0} and got["index"] == {"nifty500": 5.0}
    assert closes.moves("IN", "2026-03-04", "2026-09-21")["stocks"]["A"] == 200.0


def test_days_not_held_are_said_in_plain_words(mem):  # noqa: F811
    with pytest.raises(closes.Unheld, match="after the next session"):
        closes.moves("IN", "2026-03-03", "2026-09-20")
    closes.save("IN", keep(A={"2026-03-02": 100.0, "2026-03-04": 110.0}), "2026-03-04")
    for a, b, why in (("2026-01-01", "2026-03-04", "start on 2 Mar 2026"), ("2026-03-02", "2026-09-01", "newest day held is 4 Mar 2026"), ("2026-03-02", "2026-03-03", "no trading day between")):
        with pytest.raises(closes.Unheld, match=why):
            closes.moves("IN", a, b)


def test_the_daily_run_keeps_them_and_they_agree_with_the_fixed_periods(mem):  # noqa: F811
    calls = []
    runner(market(), calls).run("IN", IST_OPEN)
    held, rows = heatmap.load("IN")["held"], heatmap.load("IN")["stocks"]
    assert held[1] == LAST and held[0] >= "2025-06-17"                                      # 470 days, though the first run reads three years
    reads = len(calls)
    for name, i in (("1w", 2), ("1m", 3), ("1y", 6)):
        from datetime import date, timedelta
        start = (date.fromisoformat(LAST) - timedelta(days=heatmap.PERIOD_DAYS[name])).isoformat()
        got = closes.moves("IN", start, LAST)["stocks"]
        assert {s: r[i] for s, r in rows.items()} == {s: got[s] for s in rows}, name
    assert len(calls) == reads                                                               # worked out from what is stored: no price is read


def test_a_years_closes_of_a_whole_market_stay_small(mem):  # noqa: F811
    import random
    rnd, k, days = random.Random(4), closes.Keeper(LAST), weekdays(LAST, 330)
    for n in range(300):
        c, b = rnd.uniform(20, 4000), []
        for d in days:
            c *= 1 + rnd.gauss(0, 0.02)
            b.append({"t": d, "c": round(c * 20) / 20})
        k.add(f"S{n}", b)
    closes.save("IN", k, LAST)
    assert len(mem["closes:IN"]) < 300 * 1000                                                # under 1,000 characters a stock


def test_the_route_answers_every_plan_and_checks_its_days(monkeypatch):
    world = W.build(monkeypatch)
    try:
        h, c = headers("free-token"), world["client"]
        closes.save("IN", keep(A={"2026-03-02": 100.0, "2026-09-18": 165.0}), "2026-09-18")
        r = c.get("/invest/moves?market=IN&start=2026-03-02&end=2026-09-18", headers=h)
        assert r.status_code == 200 and r.json()["stocks"] == {"A": 65.0}
        for q in ("market=XX&start=2026-03-02&end=2026-09-18", "market=IN&start=x&end=2026-09-18", "market=IN&start=2026-09-18&end=2026-03-02", "market=IN&start=2020-01-01&end=2026-09-18"):
            assert c.get(f"/invest/moves?{q}", headers=h).status_code == 400, q
        assert c.get("/invest/moves?market=IN&start=2026-03-02&end=2026-09-18").status_code == 401
    finally:
        world["close"]()


def test_a_problem_keeping_them_never_costs_the_run(mem, monkeypatch):  # noqa: F811
    monkeypatch.setattr(closes, "save", lambda *a: (_ for _ in ()).throw(RuntimeError("full")))
    assert runner(market()).run("IN", IST_OPEN)["ok"]
    assert heatmap.load("IN")["stocks"] and heatmap.load("IN")["held"] is None
    assert breadth.load_hist("nifty500")
