"""feat110: the Portfolio X-ray's arithmetic, worked by hand."""
from pathlib import Path
import math

from app import money_mf as mf, xray as X


def npv(flows, rate):
    t0 = min(d for d, _ in flows)
    from datetime import date
    return sum(a / (1 + rate) ** ((date.fromisoformat(d) - date.fromisoformat(t0)).days / 365) for d, a in flows)


def test_xirr_one_year_ten_percent():
    # 1,000 in on 1 Jan 2023, 1,100 out exactly 365 days later: 10.0% a year
    assert abs(mf.xirr([("2023-01-01", -1000), ("2024-01-01", 1100)]) - 0.10) < 1e-5


def test_xirr_two_flows_has_zero_value_at_its_rate():
    flows = [("2023-01-01", -1000), ("2023-07-02", -500), ("2024-01-01", 1700)]
    x = mf.xirr(flows)
    assert abs(npv(flows, x)) < 1e-3


def test_index_twin_single_buy_is_the_index_return():
    # the index goes 100 -> 120 in the year: the twin of one 1,000 buy is 20.0% a year
    series = [("2023-01-01", 100.0), ("2023-06-01", 90.0), ("2024-01-01", 120.0)]
    t = X.index_twin([("2023-01-01", -1000)], series, "2024-01-01")
    assert abs(t["xirr"] - 0.20) < 1e-5 and t["end_value"] == 1200.0


def test_index_twin_uses_the_next_close_for_a_holiday_and_sells_units():
    # buy on a Sunday (the Monday close, 100), buy 1,000 more at 125, sell 625 at 125: units 10 + 8 - 5 = 13, worth 13 x 150 = 1,950
    series = [("2023-01-02", 100.0), ("2023-07-03", 125.0), ("2024-01-01", 150.0)]
    flows = [("2023-01-01", -1000), ("2023-07-03", -1000), ("2023-07-03", 625)]
    t = X.index_twin(flows, series, "2024-01-01")
    assert t["end_value"] == 1950.0
    assert abs(npv(flows + [("2024-01-01", 1950.0)], t["xirr"])) < 1e-3


def test_index_twin_none_when_sales_exceed_what_the_twin_held():
    series = [("2023-01-01", 100.0), ("2024-01-01", 110.0)]
    assert X.index_twin([("2023-01-01", 1000), ("2023-02-01", -100)], series, "2024-01-01") is None
    assert X.index_twin([("2023-01-01", -1000)], [], "2024-01-01") is None


def test_xirr_block_gap_in_points_and_short_span():
    series = {"nifty50": [("2023-01-01", 100.0), ("2024-01-01", 108.0)]}
    names = [("nifty50", "NIFTY 50", "^NSEI")]
    b = X.xirr_block([("2023-01-01", -1000)], [("2024-01-01", 1200)], series, names, "Price index")
    assert abs(b["xirr"] - 0.20) < 1e-5 and abs(b["index"][0]["xirr"] - 0.08) < 1e-5
    assert b["index"][0]["gap_pp"] == 12.0 and b["from"] == "2023-01-01" and b["to"] == "2024-01-01"
    s = X.xirr_block([("2024-01-01", -1000)], [("2024-01-10", 1100)], series, names, "Price index")
    assert s["xirr"] is None and s["short"] is True
    assert X.xirr_block([], [], {}, names, "") is None


def test_look_through_adds_a_funds_stocks_to_the_same_company():
    stocks = [{"key": "A", "name": "Alpha", "value": 1000.0}]
    funds = [{"key": "f1", "name": "Fund One", "isin": "INF1", "value": 1000.0, "equity": True}]
    disc = {"INF1": {"as_of": "2026-10", "holdings": [{"key": "A", "name": "Alpha", "pct": 10}, {"key": "B", "name": "Beta", "pct": 40}]}}
    lines, n = X.look_through(stocks, funds, disc)
    by = {x["key"]: x for x in lines}
    assert by["A"]["value"] == 1100.0 and by["A"]["direct"] == 1000.0 and by["A"]["via"][0]["fund"] == "Fund One"
    assert by["B"]["value"] == 400.0 and by["rest:f1"]["value"] == 500.0 and by["rest:f1"]["kind"] == "rest"
    assert n == {"funds_looked_through": 1, "funds_single": 0}
    c = X.concentration(lines)
    # 2,000 in all: the two stocks are 1,500 of it, and the fund's cash and debt part is no holding
    assert c["total"] == 2000.0 and c["top5"]["pct"] == 75.0 and c["top5"]["n"] == 2 and c["top10"]["pct"] == 75.0


def test_a_fund_without_a_disclosure_stays_one_line():
    lines, n = X.look_through([], [{"key": "f", "name": "F", "isin": "INF9", "value": 500.0, "equity": True},
                                   {"key": "d", "name": "Debt", "isin": "INF8", "value": 100.0, "equity": False}], {})
    assert [x["kind"] for x in lines] == ["fund", "fund"] and n["funds_single"] == 2 and n["funds_looked_through"] == 0


def test_concentration_top5_and_top10_of_twelve():
    lines = [{"key": str(i), "name": f"S{i:02d}", "value": float(v), "direct": float(v), "via": [], "kind": "stock"}
             for i, v in enumerate([30, 20, 10, 8, 7, 6, 5, 4, 4, 3, 2, 1])]
    c = X.concentration(lines)
    assert c["total"] == 100.0
    assert c["top5"]["pct"] == 75.0           # 30 + 20 + 10 + 8 + 7
    assert c["top10"]["pct"] == 97.0          # + 6 + 5 + 4 + 4 + 3
    assert [h["rank"] for h in c["holdings"]] == list(range(1, 11)) and c["holdings"][0]["pct"] == 30.0
    assert X.concentration([])["top5"]["pct"] is None


def test_overlap_is_the_sum_of_the_smaller_weights():
    a = [{"key": "A", "pct": 10}, {"key": "B", "pct": 20}, {"key": "C", "pct": 5}]
    b = [{"key": "A", "pct": 4}, {"key": "B", "pct": 30}, {"key": "D", "pct": 7}]
    assert X.overlap(a, b) == 24.0 and X.overlap(b, a) == 24.0 and X.overlap(a, []) == 0
    funds = [{"name": "One", "isin": "I1", "equity": True}, {"name": "Two", "isin": "I2", "equity": True},
             {"name": "Three", "isin": "I3", "equity": True}, {"name": "Bond", "isin": "I4", "equity": False}]
    disc = {"I1": {"as_of": "2026-10", "holdings": a}, "I2": {"as_of": "2026-09", "holdings": b}}
    pairs = X.overlaps(funds, disc)
    assert len(pairs) == 3                                   # the debt fund is in no pair
    assert pairs[0] == {"a": "One", "b": "Two", "overlap_pct": 24.0, "as_of": "2026-09"}
    assert all(p["overlap_pct"] is None for p in pairs[1:])


def test_size_and_shares():
    lists = {"Large": {"TCS"}, "Mid": {"POLYCAB"}, "Small": {"CDSL"}}
    assert [X.size_of(s, lists) for s in ("tcs", "POLYCAB", "CDSL", "XYZ")] == ["Large", "Mid", "Small", "Not in these indices"]
    rows = X.shares([("IT", 300.0), ("Banks", 100.0), ("IT", 100.0)])
    assert rows == [{"name": "IT", "value": 400.0, "pct": 80.0}, {"name": "Banks", "value": 100.0, "pct": 20.0}]


def test_deepest_fall_with_dates_and_recovery():
    p = [("2024-01-01", 100.0), ("2024-01-02", 120.0), ("2024-01-03", 60.0), ("2024-01-04", 90.0), ("2024-01-05", 130.0)]
    f = X.deepest_fall([(2, p)], "2023-01-01")
    # 2 shares: 200, 240, 120, 180, 260: the worst fall is 240 -> 120, -50.0%, back above its peak on 5 Jan
    assert f["fall_pct"] == -50.0 and f["peak"] == "2024-01-02" and f["trough"] == "2024-01-03" and f["recovered"] == "2024-01-05"
    assert f["peak_value"] == 240.0 and f["trough_value"] == 120.0
    # a rise only: no fall
    up = X.deepest_fall([(1, [("2024-01-01", 1.0), ("2024-01-02", 2.0)])], "2023-01-01")
    assert up["fall_pct"] == 0.0
    assert X.deepest_fall([(1, [("2024-01-01", 1.0)])], "2023-01-01") is None


def test_deepest_fall_two_holdings_start_when_both_have_prices():
    a = [("2024-01-01", 10.0), ("2024-01-02", 10.0), ("2024-01-03", 5.0)]
    b = [("2024-01-02", 100.0), ("2024-01-03", 100.0)]          # starts a day later
    f = X.deepest_fall([(10, a), (1, b)], "2023-01-01")
    assert f["from"] == "2024-01-02" and f["peak_value"] == 200.0 and f["trough_value"] == 150.0 and f["fall_pct"] == -25.0


def test_stock_flows_trades_saved_cost_and_dividends():
    trades = [{"d": "2023-01-10", "side": "B", "qty": 10, "price": 100.0, "symbol": "AAA", "charges": 5.0},
              {"d": "2023-06-01", "side": "S", "qty": 4, "price": 150.0, "symbol": "AAA"},
              {"d": "2023-02-01", "side": "B", "qty": 5, "price": 10.0, "symbol": "BBB"},         # held 9: the files don't add up
              {"d": "2022-01-01", "side": "B", "qty": 3, "price": 50.0, "symbol": "OLD"},
              {"d": "2022-09-01", "side": "S", "qty": 3, "price": 60.0, "symbol": "OLD"},      # sold out: a round trip
              {"d": "2022-09-01", "side": "S", "qty": 3, "price": 60.0, "symbol": "ZZZ"}]      # sold, never bought in the files
    held = {"AAA": {"qty": 6, "avg": 100.0, "since": "2023-01-10"}, "BBB": {"qty": 9, "avg": 12.0, "since": "2023-03-03"},
            "NEW": {"qty": 2, "avg": 7.0, "since": "2024-02-02"}}
    divs = [{"sym": "AAA", "d": "2023-08-01", "amount": 30.0, "cur": "INR"}, {"sym": "AAA", "d": "2022-01-01", "amount": 99.0, "cur": "INR"},
            {"sym": "QQQ", "d": "2023-08-01", "amount": 77.0, "cur": "INR"}]
    got = X.stock_flows(trades, held, divs)
    assert got["trades"] == ["AAA", "OLD"] and got["saved"] == ["BBB", "NEW"] and got["skipped"] == ["ZZZ"]
    fl = sorted(got["flows"])
    assert ("2023-01-10", -1005.0) in fl and ("2023-06-01", 600.0) in fl      # 10 x 100 + 5 charges in; 4 x 150 out
    assert ("2023-03-03", -108.0) in fl and ("2024-02-02", -14.0) in fl       # saved cost: 9 x 12, 2 x 7
    assert ("2023-08-01", 30.0) in fl and not any(a in (99.0, 77.0) for _, a in fl)   # an old dividend and one of a stock not counted are left out


def test_a_holding_with_no_price_paid_is_not_blamed_on_files_that_dont_add_up():
    """31 Dec 2026: a stock added by hand without its average price read "Left out (the files don't add up)", with no file at all."""
    got = X.stock_flows([], {"INFY": {"qty": 8, "avg": None, "since": "2026-10-28"}, "TCS": {"qty": 4, "avg": 3100.0, "since": "2026-10-28"}}, [])
    assert got["no_cost"] == ["INFY"] and got["skipped"] == [] and got["saved"] == ["TCS"]
    page = (Path(__file__).parents[2] / "frontend/src/pages/XrayParts.tsx").read_text()
    assert "no average price saved" in page and "stocks_no_cost" in page


def test_build_with_a_fake_chart_and_no_funds():
    rows = [{"symbol": "AAA", "name": "Alpha Ltd", "market": "IN", "kind": "stock", "qty": 10.0, "avg": 100.0, "price": 150.0, "value": 1500.0,
             "invested": 1000.0, "sector": "Financial Services"},
            {"symbol": "BBB", "name": "Beta Inc", "market": "US", "kind": "stock", "qty": 2.0, "avg": 50.0, "price": 60.0, "value": 120.0,
             "invested": 100.0, "sector": "Information Technology"}]
    items = [{"symbol": "AAA", "qty": 10.0, "avg": 100.0, "since": "2023-01-02"}, {"symbol": "BBB", "qty": 2.0, "avg": 50.0, "since": "2023-01-02", "market": "US"}]

    def chart(region, sym, rng):
        base = {"^NSEI": 100.0, "^CRSLDX": 200.0, "^GSPC": 4000.0}.get(sym, 100.0)
        days = ["2023-01-02", "2023-06-01", "2024-01-02", "2024-06-03"]
        mult = [1.0, 0.8, 1.2, 1.1]
        return {"candles": [{"t": d + "T00:00:00+05:30", "c": base * m} for d, m in zip(days, mult)]}
    lists = {"Large": {"AAA"}, "Mid": set(), "Small": set()}
    free = X.build(False, {"rows": rows, "usd_inr": 83.0}, items, {}, [], [], chart, lists, now="2024-06-03")
    assert free["full"] is False and free["concentration"]["look_through"] is False and free["xirr"]["india"]["xirr"] is not None
    got = X.build(True, {"rows": rows, "usd_inr": 83.0}, items, {}, [], [], chart, lists, now="2024-06-03")
    ind = got["xirr"]["india"]
    assert ind["from"] == "2023-01-02" and ind["to"] == "2024-06-03" and [i["key"] for i in ind["index"]] == ["nifty50", "nifty500"]
    assert got["xirr"]["us"]["index"][0]["key"] == "sp500"
    top = got["concentration"]
    assert top["top5"]["n"] == 2 and top["total"] == 1500.0 + 120 * 83.0 and "single lines" not in (top["note"] or "")
    assert got["mix"]["size"][0]["name"] == "Large" and got["mix"]["size"][0]["pct"] == 100.0
    assert got["overlap"]["pairs"] == [] and got["fall"]["result"]["fall_pct"] <= 0
    assert got["level"] == "pro" and got["concentration"]["largest"]["name"] == "Beta Inc"   # 120 dollars at 83 is 9,960 rupees, more than Alpha's 1,500
    # (changed on purpose, xray120) Free has the concentration of what is held; Basic adds the look-through; overlap and the fall are Pro's
    assert free["level"] == "free" and free["concentration"]["look_through"] is False and "overlap" not in free and "fall" not in free
    basic = X.build("basic", {"rows": rows, "usd_inr": 83.0}, items, {}, [], [], chart, lists, now="2024-06-03")
    assert basic["concentration"]["look_through"] is True and "overlap" not in basic and "fall" not in basic and "mix" in basic


def test_drawdown_episodes_with_dates_and_an_open_one():
    days = [f"2024-01-{d:02d}" for d in range(1, 11)]
    vals = [100, 90, 95, 100, 105, 99, 94, 96, 100, 102]
    ep = X.drawdown_episodes(days, vals)
    assert ep[0]["fall_pct"] == -10.5 and ep[0]["trough"] == "2024-01-07" and ep[0]["recovered"] is None
    assert ep[1]["fall_pct"] == -10.0 and ep[1]["recovered"] == "2024-01-04"
    assert X.drawdown_episodes(days, [100, 99, 100, 101, 100, 102, 103, 104, 105, 106]) == []       # under 5%: no episode

