"""val154 (LIVE25 A: 32 of 54 ready-made scans "not backtestable yet: needs past ROCE / P/E"): ROE, ROCE, debt to equity, P/E, P/B and market
value as known on each past day, from the annual report filed by then and the day's close on today's share count."""
from app import deepdive, screen_backtest as SB, stock_pages


def facts():
    years = [{"year": "Mar 2024", "sales": 1000.0, "profit": 100.0, "opm": 20.0, "roe": 12.5, "worth": 800.0, "debt": 200.0, "pbt": 130.0, "interest": 20.0},
             {"year": "Mar 2025", "sales": 1200.0, "profit": 150.0, "opm": 21.0, "roe": 16.7, "worth": 900.0, "debt": 300.0, "pbt": 190.0, "interest": 25.0}]
    return {"years": years, "market_cap": 3000.0, "price": 300.0, "bank": False}          # today: 10 crore shares (3000 / 300)


def test_the_report_filed_by_the_day_and_the_days_close():
    rows, bank = SB.annual_rows(facts())
    assert rows[-1]["shares"] == 10.0 and rows[-1]["ebit"] == 215.0
    got = SB.fund_at(rows, bank, "2025-09-01", price=240.0)          # Mar 2025 filed (120 days after its year end); the close 240
    assert got["roe"] == 16.7 and got["debt_equity"] == round(300 / 900, 2) and got["roce"] == round(215 / 1200 * 100, 2)
    assert got["market_cap"] == 2400.0 and got["pe"] == 16.0 and got["pb"] == round(2400 / 900, 2)
    early = SB.fund_at(rows, bank, "2025-05-01", price=200.0)        # Mar 2025 not filed yet: Mar 2024's report
    assert early["roe"] == 12.5 and early["pe"] == 20.0 and early["pb"] == 2.5


def test_no_price_no_price_ratio_and_a_bank_has_no_leverage_ratios():
    rows, _ = SB.annual_rows(facts())
    assert "pe" not in SB.fund_at(rows, False, "2025-09-01") and "roe" in SB.fund_at(rows, False, "2025-09-01")
    got = SB.fund_at(rows, True, "2025-09-01", price=240.0)
    assert "debt_equity" not in got and "roce" not in got and "pe" in got
    loss = [{**r, "profit": -5.0} for r in rows]
    assert "pe" not in SB.fund_at(loss, False, "2025-09-01", price=240.0)


def test_value_scans_are_testable_and_dividend_yield_is_not():
    assert SB.unsupported(["pe", "pb", "roe", "roce", "debt_equity", "market_cap"]) == []
    assert SB.unsupported(["div_yield"]) == ["div_yield"]


def test_pages_keep_each_years_roe_and_equity_us_from_its_one_equity_line():
    assert "roe" in stock_pages.YEAR_KEYS and "worth" in stock_pages.YEAR_KEYS
    p = {"pl": {"cols": ["Dec 2024", "Dec 2025"], "rows": {"Sales": [100.0, 120.0], "Net Profit": [10.0, 12.0]}},
         "balance": {"cols": ["Dec 2024", "Dec 2025"], "rows": {"Equity": [80.0, 100.0], "Borrowings": [20.0, 25.0]}}}
    y = deepdive.numbers(p)["years"]
    assert y[-1]["worth"] == 100.0 and y[-1]["roe"] == round(12 / 90 * 100, 1)
