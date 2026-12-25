"""feat118: backtest a screen (screen_backtest.py): the past results of a formula screen as a rebalanced equal-weight basket, after costs."""
import datetime as dt
import random
import re
import time
from types import SimpleNamespace

import numpy as np
import pytest

from app import main  # noqa: F401,I001  (first: the app wires the modules)
from app import formula_screen as FS, screen_backtest as SB
from app.plans import PLANS
from tests import world as W
from tests.fake_db import headers

BAD_WORDS = re.compile(r"\b(buy|sell|best|top picks?|you will get|guaranteed|undervalued|outperform)\b", re.I)
LIM = {"quarterly": True, "years": None}


def make_bars(n: int, drift: float, seed: int, start=dt.date(2014, 6, 1)) -> list[dict]:
    rnd = random.Random(seed)
    out, p, t = [], 100.0, start
    while len(out) < n:
        t += dt.timedelta(days=1)
        if t.weekday() >= 5:
            continue
        p *= 1 + rnd.gauss(drift, 0.015)
        out.append({"t": t.isoformat(), "o": p * (1 + rnd.gauss(0, 0.002)), "h": p * 1.01, "l": p * 0.99, "c": p, "v": 1e5 + 1e6 * rnd.random()})
    return out


def facts(growth: float = 0.15, filed: str = "2024-05-20", bank: bool = False) -> dict:
    return {"annual_filed": filed, "bank": bank, "years": [{"year": f"Mar {y}", "sales": 100 * (1 + growth) ** (y - 2018), "profit": 10 * (1 + growth) ** (y - 2018),
                                                              "opm": 18} for y in range(2018, 2025)]}


@pytest.fixture
def deps():
    SB.forget()
    bars = {f"S{i:03d}": make_bars(2800, 0.0003 + 0.0001 * (i % 5), i) for i in range(40)}
    idx = make_bars(2800, 0.0004, 999)
    return SimpleNamespace(load=lambda r, s, days: bars[s], bench=lambda r, days: idx, facts=lambda r, s: facts(0.2 if int(s[1:]) % 2 else 0.02),
                           rows=lambda r: [{"symbol": s, "name": f"Co {s}", "market_cap": 1000 - i} for i, s in enumerate(bars)],
                           today=lambda: dt.date.fromisoformat(idx[-1]["t"])), bars


def spec_of(formula: str, **kw) -> dict:
    return SB.clean({"region": "IN", "formula": formula, "years": 8, **kw}, LIM)


# ---------- point in time ----------
def test_indicator_series_match_the_daily_row_and_never_read_later_prices():
    bars = make_bars(300, 0.0004, 5)
    px = SB.compact(bars)
    keys = set(FS.IND_KEYS) - {"v"}
    cols = SB.columns(px, set(FS.IND_KEYS))
    row = dict(zip(FS.IND_KEYS, FS.indicator_row(bars)))
    for k in FS.IND_KEYS:
        assert cols[k][-1] == pytest.approx(row[k], rel=1e-3, abs=1e-3), k
    # a value on day i is the same whatever comes after it: cut the history at day 200 and every key at day 199 is unchanged
    short = SB.columns(SB.compact(bars[:200]), keys)
    for k in keys:
        a, b = short[k][-1], cols[k][199]
        assert (np.isnan(a) and np.isnan(b)) or a == pytest.approx(b, rel=1e-6, abs=1e-6), k


def test_annual_fields_count_from_their_filing_date_and_a_missing_date_gets_the_conservative_lag():
    rows, bank = SB.annual_rows(facts())
    # the newest report counts from its stored filing date; every other from its year's end plus 120 days
    assert rows[0]["filed"] == "2018-07-29" and rows[-1]["end"] == "2024-03-31" and rows[-1]["filed"] == "2024-05-20"
    no_date, _ = SB.annual_rows({**facts(), "annual_filed": None})
    assert no_date[-1]["filed"] == "2024-07-29"
    assert SB.fund_at(rows, bank, "2018-07-28") == {}                                  # nothing filed yet
    assert SB.fund_at(rows, bank, "2018-07-29")["net_margin"] == 10.0
    # the year to Mar 2024 is not known on 19 May 2024 (the newest known is Mar 2023's: its sales growth has one year less to look back)
    assert SB.fund_at(rows, bank, "2024-05-19")["sales_cagr_3y"] == pytest.approx(15.0, abs=0.01)
    assert SB.fund_at(no_date, bank, "2024-06-30") == SB.fund_at(rows, bank, "2024-05-19")     # no stored date: still the older report on 30 Jun
    assert SB.fund_at(no_date, bank, "2024-07-29") == SB.fund_at(rows, bank, "2024-05-20")
    assert SB.fund_at(rows, bank, "2025-08-01") == {}                                  # a report over 15 months old is not used
    assert SB.fund_at(rows, True, "2024-06-01").get("opm") is None                     # a bank has no operating margin


def test_sales_growth_needs_four_reports_and_uses_only_filed_ones():
    rows, bank = SB.annual_rows(facts(0.2))
    assert "sales_cagr_3y" not in SB.fund_at(rows, bank, "2020-12-31")                # three filed reports: no 3-year figure yet
    assert SB.fund_at(rows, bank, "2021-08-01")["sales_cagr_3y"] == pytest.approx(20.0, abs=0.01)


def test_the_screen_is_read_the_day_before_the_fill(deps):
    d, bars = deps
    spec = spec_of("Close > SMA(100)")
    out = SB.run(spec, d)
    assert all(h["signal"] < h["date"] for h in out["holdings"])
    # the screen's day is the one before the rebalance day, and the rebalance is the first trading day of a month
    assert all(a["date"][:7] != b["date"][:7] for a, b in zip(out["holdings"], out["holdings"][1:]))


# ---------- the run ----------
def test_a_run_adds_up_after_costs_and_tax_and_names_what_it_used(deps):
    d, _ = deps
    spec = spec_of("Close > SMA(100) AND RSI(14) < 75")
    out = SB.run(spec, d)
    s = out["stats"]
    assert s["rebalances"] > 80 and s["avg_held"] and s["avg_held"] <= SB.DEFAULT_CAP
    assert s["costs"] > 0 and {c["key"] for c in out["costs"]} >= {"brokerage", "stt", "stamp", "gst", "exchange", "dp"}
    assert s["tax"] is not None and s["kept"] == pytest.approx(s["end"] - s["tax"], abs=0.01)
    assert out["tax"]["steps"] and out["bench"] == {"name": "NIFTY 50", "kind": "price index"}
    assert out["series"]["t"][0] == out["range"]["from"] and len(out["series"]["equity"]) == len(out["series"]["bench"]) <= SB.SERIES_POINTS + 1
    assert out["series"]["equity"][0] == pytest.approx(s["capital"], rel=0.01)
    assert all(h["matches"] >= len(h["holdings"]) for h in out["holdings"])
    assert all(len(h["holdings"]) <= SB.DEFAULT_CAP for h in out["holdings"])
    assert {c["id"] for c in out["verdict"]["checks"]} == {"unseen", "nearby", "excess"}
    assert out["verdict"]["headline"] in {"Passed the checks.", "Mixed check results.", "Failed a robustness check.", "Too few trades.", "Lost money after costs."}


def test_changing_later_prices_never_changes_an_earlier_rebalance(deps):
    d, bars = deps
    spec = spec_of("Close > SMA(100) AND RSI(14) < 70")
    base = SB.run(spec, d)
    cut = "2021-01-01"
    changed = {s: [({**b, "c": b["c"] * 3, "o": b["o"] * 3, "h": b["h"] * 3, "l": b["l"] * 3} if b["t"] > cut else b) for b in v] for s, v in bars.items()}
    SB.forget()
    other = SB.run(spec, SimpleNamespace(**{**d.__dict__, "load": lambda r, s, days: changed[s]}))
    early = lambda out: [(h["date"], h["holdings"]) for h in out["holdings"] if h["date"] <= cut]       # noqa: E731
    assert early(base) and early(base)[:20] == early(other)[:20]


def test_lots_reconcile_exactly(deps):
    d, _ = deps
    spec = spec_of("Close > SMA(50)", cap=10)
    # build the world as run() does, then simulate directly
    captured = {}
    real = SB.finish
    SB.finish = lambda world, sp, start, read, asked, t0: captured.setdefault("w", (world, sp, start)) and real(world, sp, start, read, asked, t0)
    try:
        SB.run(spec, d)
    finally:
        SB.finish = real
    world, sp, start = captured["w"]
    run, _fills = SB.run_once(world, sp, "month", 10, start)
    gain = float(run["equity"][-1]) - sp["capital"]
    lots = sum(t["pnl"] for t in run["trades"]) + sum(t["pnl"] for t in run["open"])
    assert gain == pytest.approx(lots, rel=1e-6, abs=1e-3)
    assert sum(run["items"].values()) == pytest.approx(sum(t["costs"] for t in run["trades"]) + sum(t["costs"] for t in run["open"]), rel=1e-6)


def test_a_smaller_basket_and_a_quarterly_rebalance_trade_less(deps):
    d, _ = deps
    month = SB.run(spec_of("Close > SMA(100)"), d)
    quarter = SB.run(spec_of("Close > SMA(100)", every="quarter"), d)
    assert quarter["stats"]["rebalances"] < month["stats"]["rebalances"] / 2
    assert quarter["stats"]["costs"] < month["stats"]["costs"]
    small = SB.run(spec_of("Close > SMA(100)", cap=5), d)
    assert small["stats"]["avg_held"] <= 5


def test_the_basket_is_cut_to_the_top_n_by_the_chosen_field(deps):
    d, _ = deps
    for desc in (True, False):
        out = SB.run(spec_of("Close > SMA(100)", cap=5, rank_by="close", rank_desc=desc), d)
        assert out["spec"]["rank_by"] == "close" and out["spec"]["rank_desc"] is desc
        assert all(len(h["holdings"]) <= 5 for h in out["holdings"])


def test_annual_fields_screen_is_empty_until_reports_are_filed(deps):
    d, _ = deps
    out = SB.run(spec_of("Sales growth 3Y > 10 AND Net margin > 5"), d)
    first = next(h for h in out["holdings"] if h["holdings"])
    assert first["date"] >= "2021-07-01"                                        # not before four reports were filed (Mar 2018 .. Mar 2021, +120 days)
    assert out["stats"]["empty"] > 0 and out["data"]["fund_fields"] == ["sales_cagr_3y", "net_margin"]
    # a company with 2% growth is never in
    assert all(int(s[1:]) % 2 == 1 for h in out["holdings"] for s, _w in h["holdings"])


def test_us_uses_the_us_costs_and_no_tax_figure(deps):
    d, _ = deps
    spec = SB.clean({"region": "US", "formula": "Close > SMA(100)", "years": 8}, LIM)
    out = SB.run(spec, d)
    assert out["bench"]["name"] == "S&P 500" and out["stats"]["tax"] is None and out["stats"]["kept"] == out["stats"]["end"]
    assert "dp" not in {c["key"] for c in out["costs"]} and out["stats"]["costs"] > 0


# ---------- refusals and plans ----------
def test_a_field_with_no_past_value_is_refused_not_tested_on_todays(deps):
    # (changed on purpose, val154: ROCE, ROE, P/E, P/B, debt to equity and market cap are kept as of each day now)
    with pytest.raises(SB.BacktestError) as e:
        spec_of("Dividend yield > 2 AND Close > SMA(200)")
    assert "Dividend yield" in str(e.value) and "looking ahead" in str(e.value)
    for f in ("ROCE > 20", "P/E < 20", "Market cap > 1000", "Debt to equity < 1", "ROE > 10", "P/B < 3"):
        spec_of(f)
    for f in ("Dividend yield > 2", "Stage = 2", "Quarter sales growth > 5", "Red flags 3M = 0"):
        with pytest.raises(SB.BacktestError):
            spec_of(f)
    with pytest.raises(SB.BacktestError):
        spec_of("Close >")                                                       # a formula that doesn't read


def test_plan_limits_by_plan_in_plans_py():
    p = PLANS
    assert (p["free"]["screen_backtests_per_day"], p["basic"]["screen_backtests_per_day"], p["pro"]["screen_backtests_per_day"]) == (1, 10, None)
    assert (p["free"]["screen_backtest_years"], p["basic"]["screen_backtest_years"], p["pro"]["screen_backtest_years"]) == (5, 10, None)
    assert [p[k]["screen_backtest_quarterly"] for k in ("free", "basic", "pro")] == [False, True, True]


def test_free_is_monthly_only_and_five_years():
    free = {"quarterly": False, "years": 5}
    with pytest.raises(SB.PlanError):
        SB.clean({"formula": "Close > SMA(200)", "every": "quarter"}, free)
    with pytest.raises(SB.PlanError):
        SB.clean({"formula": "Close > SMA(200)", "years": 6}, free)
    assert SB.clean({"formula": "Close > SMA(200)", "years": 5}, free)["years"] == 5
    assert SB.clean({"formula": "Close > SMA(200)"}, free)["years"] == 5
    assert SB.clean({"formula": "Close > SMA(200)", "years": 15}, {"quarterly": True, "years": None})["years"] == 15


def test_wording_is_facts_only():
    for t in SB.CAVEATS:
        assert not BAD_WORDS.search(t), t
    assert any("not a recommendation" in t for t in SB.CAVEATS)
    v = SB.verdict_of([{"id": "unseen", "status": "fail"}, {"id": "nearby", "status": "pass"}, {"id": "excess", "status": "pass"}], 100, 20.0, 5)
    assert not BAD_WORDS.search(v["summary"]) and v["verdict"] == "luck"


def test_it_stays_small_prices_and_answers_are_kept_a_few_at_a_time(deps):
    d, bars = deps
    SB.forget()
    for k in range(SB.PRICE_KEEP + 30):
        SB.kept_prices("IN", f"X{k}", 3000, lambda r, s, days: bars["S000"][:300])
    assert len(SB._prices) == SB.PRICE_KEEP
    px = SB.compact(bars["S000"])
    assert sum(a.nbytes for a in px.values()) < 80_000                          # 2,800 candles in under 80 KB
    for k in range(SB.RESULT_KEEP + 5):
        with SB._lock:
            SB._results[str(k)] = (time.time(), {})
            while len(SB._results) > SB.RESULT_KEEP:
                SB._results.popitem(last=False)
    assert len(SB._results) == SB.RESULT_KEEP


def test_a_production_size_run_finishes_quickly(deps, monkeypatch):
    # (Release 236: the stored demergers are read too, so the run has a database to ask, as in production, and asks it once for the whole
    # group, not once a company)
    from app import corp_actions, db, demergers
    asked = []
    monkeypatch.setattr(db, "get_setting", lambda k: asked.append(k))
    monkeypatch.setattr(db, "get_settings", lambda keys: asked.append(tuple(keys)) or {})
    corp_actions.forget_cached()
    demergers.forget()
    d, bars = deps
    big = {f"B{i:03d}": bars[f"S{i % 40:03d}"] for i in range(SB.MAX_UNIVERSE)}
    d2 = SimpleNamespace(load=lambda r, s, days: big[s], bench=d.bench, facts=d.facts, today=d.today,
                         rows=lambda r: [{"symbol": s, "name": s, "market_cap": 1000 - i} for i, s in enumerate(big)])
    t = time.time()
    out = SB.run(spec_of("Close > SMA(200) AND RSI(14) < 70", years=10), d2)
    took = time.time() - t
    corp_actions.forget_cached()
    demergers.forget()
    assert out["data"]["read"] == SB.MAX_UNIVERSE and took < 20
    assert [len(k) for k in asked if isinstance(k, tuple)] == [SB.MAX_UNIVERSE] and len(asked) < 10, asked[:12]


# ---------- the routes ----------
@pytest.fixture
def w(monkeypatch, deps):
    world = W.build(monkeypatch)
    SB.forget()
    monkeypatch.setattr(main, "screen_bt_deps", lambda: deps[0])
    yield world
    world["close"]()
    SB.forget()


def _go(c, token, body, wait=60):
    r = c.post("/research/formula/backtest", json=body, headers=headers(token))
    if r.status_code != 200 or "job" not in r.json():
        return r
    t = time.time()
    while time.time() - t < wait:
        s = c.get(f"/research/formula/backtest/{r.json()['job']}", headers=headers(token))
        if s.json().get("state") != "running":
            return s
        time.sleep(0.2)
    raise AssertionError("still running")


def test_route_free_gets_one_a_day_monthly_five_years(w):
    c = w["client"]
    plan = c.get("/research/formula/backtest/plan", headers=headers("free-token")).json()
    assert plan["limits"] == {"per_day": 1, "years": 5, "quarterly": False} and plan["left"] == 1 and "roce" in plan["testable"] and "pe" in plan["testable"] and "div_yield" not in plan["testable"] and "sma200" in plan["testable"]
    body = {"region": "IN", "formula": "Close > SMA(100)", "years": 5}
    assert c.post("/research/formula/backtest", json={**body, "every": "quarter"}, headers=headers("free-token")).status_code == 402
    assert c.post("/research/formula/backtest", json={**body, "years": 8}, headers=headers("free-token")).status_code == 402
    assert c.post("/research/formula/backtest", json={**body, "formula": "Dividend yield > 2"}, headers=headers("free-token")).status_code == 400   # (changed on purpose, val154)
    r = _go(c, "free-token", body)
    assert r.status_code == 200 and r.json()["state"] == "done", r.text
    out = r.json()["result"]
    assert out["stats"]["years"] <= 5.1 and out["spec"]["every"] == "month"
    assert c.get("/research/formula/backtest/plan", headers=headers("free-token")).json()["left"] == 0
    # a second, different one the same day is stopped; the very same one is the kept answer
    r2 = c.post("/research/formula/backtest", json={**body, "formula": "Close > SMA(50)"}, headers=headers("free-token"))
    assert r2.status_code == 402 and "screen backtest" in r2.json()["detail"]["message"]
    r3 = c.post("/research/formula/backtest", json=body, headers=headers("free-token"))
    assert r3.status_code == 200 and r3.json()["cached"] is True


def test_route_basic_ten_a_day_and_quarterly_pro_unlimited_and_full_history(w):
    c = w["client"]
    plan = c.get("/research/formula/backtest/plan", headers=headers("basic-token")).json()
    assert plan["limits"] == {"per_day": 10, "years": 10, "quarterly": True}
    r = _go(c, "basic-token", {"region": "IN", "formula": "Close > SMA(100)", "years": 8, "every": "quarter"})
    assert r.json()["state"] == "done" and r.json()["result"]["spec"]["every"] == "quarter"
    assert c.post("/research/formula/backtest", json={"region": "IN", "formula": "Close > SMA(100)", "years": 12}, headers=headers("basic-token")).status_code == 402
    pro = c.get("/research/formula/backtest/plan", headers=headers("pro-token")).json()
    assert pro["limits"] == {"per_day": None, "years": None, "quarterly": True} and pro["left"] is None


def test_route_needs_sign_in_and_a_job_is_the_persons_own(w):
    c = w["client"]
    assert c.post("/research/formula/backtest", json={"region": "IN", "formula": "Close > SMA(100)"}).status_code in (401, 403)
    r = c.post("/research/formula/backtest", json={"region": "IN", "formula": "Close > SMA(100)", "years": 5}, headers=headers("free-token"))
    jid = r.json()["job"]
    assert c.get(f"/research/formula/backtest/{jid}", headers=headers("basic-token")).status_code == 404
    assert c.get("/research/formula/backtest/not-a-job", headers=headers("free-token")).status_code == 404


def test_plan_copy_lists_match_plans_py():
    import pathlib
    ts = (pathlib.Path(__file__).parents[2] / "frontend/src/lib/planFeatures.ts").read_text()
    m = re.search(r"SCREEN_BACKTESTS = \{ per_day: \{ free: (\d+), basic: (\d+), pro: null \}.*?years: \{ free: (\d+), basic: (\d+), pro: null \}", ts)
    assert m and [int(x) for x in m.groups()] == [PLANS["free"]["screen_backtests_per_day"], PLANS["basic"]["screen_backtests_per_day"],
                                                   PLANS["free"]["screen_backtest_years"], PLANS["basic"]["screen_backtest_years"]]
