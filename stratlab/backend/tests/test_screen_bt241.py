"""Release 241, picture 73: a screen's backtest over any typed dates, any gap between rebalances, any number held and any cost, and the
figures its page draws (each rebalance's account value and costs, the companies held, the months, what owning every company made)."""
import datetime as dt
from types import SimpleNamespace

import pytest

from app import main  # noqa: F401,I001  (first: the app wires the modules)
from app import screen_backtest as SB
from tests.test_feat118 import _go, deps, w  # noqa: F401  (the same made-up world and routes)
from tests.fake_db import headers

LIM, FREE = {"quarterly": True, "years": None}, {"quarterly": False, "years": 5}
F = "Close > SMA(100)"


def spec(d, lim=LIM, **kw):
    return SB.clean({"region": "IN", "formula": F, **kw}, lim, d.today())


def refused(d, lim=LIM, **kw) -> str:
    with pytest.raises(SB.BacktestError) as e:
        spec(d, lim, **kw)
    return str(e.value)


def test_a_test_runs_on_exactly_the_typed_dates(deps):                       # noqa: F811
    d, _ = deps
    out = SB.run(spec(d, from_day="2021-03-10", to_day="2023-08-18"), d)
    assert out["range"]["from"] == "2021-03-10" and out["range"]["to"] == "2023-08-18" == out["series"]["t"][-1] == out["data"]["as_of"]
    assert out["spec"]["from"] == "2021-03-10" and out["spec"]["to"] == "2023-08-18" and out["stats"]["years"] == pytest.approx(2.44, abs=0.01)
    # the figures are the exact days', not the nearest step's: the benchmark's own change between them
    idx = {b["t"]: b for b in d.bench("IN", 0)}
    assert out["stats"]["bench_ret"] == pytest.approx((idx["2023-08-18"]["c"] / idx["2021-03-10"]["o"] - 1) * 100, abs=0.02)


def test_a_short_period_is_tested_too_and_says_too_few_trades(deps):          # noqa: F811
    d, _ = deps
    out = SB.run(spec(d, from_day="2023-02-01", to_day="2023-03-10"), d)
    assert out["stats"]["rebalances"] == 2 and out["verdict"]["verdict"] == "not_enough" and out["stats"]["cagr"] is None


def test_a_typed_period_that_cant_be_tested_is_said_plainly_never_changed(deps):   # noqa: F811
    d, _ = deps
    end = d.today()
    assert "put the earlier day first" in refused(d, from_day="2023-01-05", to_day="2022-01-05")
    assert "The newest day held is" in refused(d, from_day="2023-01-05", to_day=(end + dt.timedelta(days=1)).isoformat())
    assert "at least 30 days" in refused(d, from_day="2023-01-05", to_day="2023-01-20")
    assert "The days held start on" in refused(d, from_day="2001-01-05", to_day="2003-01-05")
    assert "first and last day" in refused(d, to_day="2003-01-05")
    with pytest.raises(SB.PlanError):                                       # Free goes five years back, however the period is given
        spec(d, FREE, from_day=(end - dt.timedelta(days=6 * 366)).isoformat(), to_day=end.isoformat())
    assert spec(d, FREE, from_day=(end - dt.timedelta(days=4 * 365)).isoformat(), to_day=end.isoformat())["from"]
    # days the plan's rule allows and the index's own prices don't reach
    late = SimpleNamespace(**{**d.__dict__, "bench": lambda r, n: d.bench(r, n)[-600:]})
    with pytest.raises(SB.BacktestError) as e:
        SB.run(spec(d, from_day=(end - dt.timedelta(days=2000)).isoformat(), to_day=end.isoformat()), late)
    assert "The days held start on" in str(e.value)


def test_any_gap_between_rebalances(deps):                                   # noqa: F811
    d, _ = deps
    days = [b["t"] for b in d.bench("IN", 0)]
    def at(every, gap=None):
        return [days[i] for i in SB.month_starts(days, 700, every, gap)]
    every45 = [dt.date.fromisoformat(x) for x in at("days", 45)]
    assert all(45 <= (b - a).days <= 48 for a, b in zip(every45, every45[1:]))     # the first trading day at least 45 days on
    weeks = [dt.date.fromisoformat(x).isocalendar()[:2] for x in at("week")]
    assert len(weeks) == len(set(weeks)) and len(weeks) > 400
    for every, months in (("quarter", {1, 4, 7, 10}), ("half", {1, 7}), ("year", {1})):
        got = at(every)
        assert got[0] == days[700] and {int(x[5:7]) for x in got[1:]} == months     # it starts on the first day of the test, then keeps its months
    out = SB.run(spec(d, every="days", gap=45, years=3), d)
    assert out["stats"]["rebalances"] in (24, 25) and out["spec"]["gap"] == 45
    with pytest.raises(SB.PlanError):
        spec(d, FREE, every="days", gap=45)
    assert "1 to 3,650" in refused(d, every="days") and "1 to 3,650" in refused(d, every="days", gap=0)


def test_a_rebalance_some_days_into_the_month(deps):                         # noqa: F811
    d, _ = deps
    a, b = SB.run(spec(d, years=2), d), SB.run(spec(d, years=2, shift=4), d)
    days = [x["t"] for x in d.bench("IN", 0)]
    assert [days.index(h["date"]) for h in b["holdings"][1:-1]] == [days.index(h["date"]) + 4 for h in a["holdings"][1:len(b["holdings"]) - 1]]
    assert "15 trading days" in refused(d, shift=16)


def test_any_number_held_and_any_cost(deps):                                 # noqa: F811
    d, _ = deps
    out = SB.run(spec(d, years=3, cap=37), d)
    assert max(len(h["holdings"]) for h in out["holdings"]) > 30 and out["spec"]["cap"] == 37
    none, dear = SB.run(spec(d, years=3, slip=0, brokerage=0), d), SB.run(spec(d, years=3, slip=1.35, brokerage=75.5), d)
    assert none["stats"]["end"] > dear["stats"]["end"] and dear["spec"]["slip"] == 1.35 and dear["spec"]["brokerage"] == 75.5
    assert spec(d, cap=150)["cap"] == 150 == SB.MAX_CAP
    with pytest.raises(SB.BacktestError) as e:                              # an answer that would list too much is refused, not cut
        SB.run(spec(d, years=10, every="days", gap=1, cap=50), d)
    assert "more than one test lists" in str(e.value)


def test_what_the_page_draws_adds_up(deps):                                  # noqa: F811
    d, _ = deps
    out = SB.run(spec(d, years=3, cap=10), d)
    s, line, hold = out["stats"], out["series"], out["holdings"]
    assert all(len(line[k]) == len(line["t"]) for k in ("equity", "bench", "gross", "all", "equity_low", "bench_low", "gross_low", "all_low"))
    # each rebalance: what the account was worth and what that day cost; the costs are the whole test's
    assert hold[0]["value"] == s["capital"] and sum(h["cost"] for h in hold) == pytest.approx(s["costs"], abs=1)
    # the lines are the figures: the lowest day is among the days drawn, and the line before costs ends above the one after them
    assert min(line["equity_low"]) == pytest.approx(-s["mdd"], abs=0.02) and min(line["bench_low"]) == pytest.approx(-s["bench_mdd"], abs=0.02)
    assert line["gross"][-1] > line["equity"][-1] and s["gross_ret"] > s["ret"]
    # owning every company, equal amounts, from the first day's open
    alone = [(b[-1]["c"] / next(x["o"] for x in b if x["t"] == out["range"]["from"])) for b in deps[1].values()]
    assert s["all_n"] == 40 and s["all_ret"] == pytest.approx((sum(alone) / 40 - 1) * 100, abs=0.05)
    # the companies held add up to the account's gain, and the months to its return
    assert sum(c["pnl"] for c in out["companies"]) == pytest.approx(s["end"] - s["capital"], abs=1)
    assert {c["symbol"] for c in out["companies"]} == {x for h in hold for x, _w in h["holdings"]}
    assert all(c["times"] == sum(1 for h in hold if any(x == c["symbol"] for x, _w in h["holdings"])) for c in out["companies"])
    grown = 1.0
    for _m, a, _b in out["months"]:
        grown *= 1 + a / 100
    assert (grown - 1) * 100 == pytest.approx(s["ret"], abs=0.6) and len(out["months"]) in (36, 37)


def test_the_companies_with_no_price_at_the_start_are_named(deps):            # noqa: F811
    d, bars = deps
    part = {**bars, "S001": bars["S001"][-400:], "S002": []}
    out = SB.run(spec(d, years=3), SimpleNamespace(**{**d.__dict__, "load": lambda r, s, n: part[s]}))
    assert out["no_price"]["unread"] == ["Co S002"] and [x[:2] for x in out["no_price"]["later"]] == [["S001", "Co S001"]]
    assert out["no_price"]["later"][0][2] == bars["S001"][-400]["t"] and out["stats"]["all_n"] == 38


def test_the_route_takes_typed_dates_and_the_plan_says_what_is_held(w):       # noqa: F811
    c = w["client"]
    plan = c.get("/research/formula/backtest/plan", headers=headers("basic-token")).json()
    assert plan["max_cap"] == 150 and plan["max_gap"] == 3650 and plan["days"]["IN"]["from"] < plan["days"]["IN"]["to"] and plan["days"]["US"]["from"] < plan["days"]["IN"]["from"]
    end = dt.date.fromisoformat(plan["days"]["IN"]["to"])
    body = {"region": "IN", "formula": F, "every": "days", "gap": 21, "cap": 12, "from_day": (end - dt.timedelta(days=900)).isoformat(), "to_day": (end - dt.timedelta(days=100)).isoformat()}
    r = _go(c, "basic-token", body)
    assert r.json()["state"] == "done", r.text
    got = r.json()["result"]
    assert got["spec"]["gap"] == 21 and got["spec"]["from"] == body["from_day"] and got["range"]["to"] <= body["to_day"]
    again = c.post("/research/formula/backtest", json=body, headers=headers("basic-token")).json()
    assert again["cached"] is True
    other = c.post("/research/formula/backtest", json={**body, "gap": 22}, headers=headers("basic-token")).json()
    assert "job" in other                                                   # another gap is another test, never the kept answer
    assert c.post("/research/formula/backtest", json={**body, "every": "days"}, headers=headers("free-token")).status_code == 402
    assert c.post("/research/formula/backtest", json={**body, "from_day": "5 Mar"}, headers=headers("basic-token")).status_code == 422
