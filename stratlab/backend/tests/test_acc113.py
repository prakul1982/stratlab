"""acc113: company-data accuracy rules from the LIVE20 reviewer A report (each test fails on Release 103)."""
import pytest

from app import main  # noqa: F401, I001
from app import company_tables, stock_pages
from app.intel import sec


def _inst(eps_dims: bool):
    ctx = {"c": {"start": "2025-01-01", "end": "2025-12-31", "dims": {}},
           "a": {"start": None, "end": "2026-02-20", "dims": {"StatementClassOfStockAxis": "CommonStockMember"}},
           "b": {"start": None, "end": "2026-02-20", "dims": {"StatementClassOfStockAxis": "CommonClassAMember"}}}
    facts = [("dei", "TradingSymbol", "a", None, "HEI"), ("dei", "TradingSymbol", "b", None, "HEI.A"),
             ("dei", "EntityCommonStockSharesOutstanding", "a", "shares", "55,000,000"),
             ("dei", "EntityCommonStockSharesOutstanding", "b", "shares", "82,000,000"),
             ("us-gaap", "EarningsPerShareBasic", "c", "USD/shares", "3.5")]
    return {"contexts": ctx, "units": {}, "facts": facts}


def test_two_classes_with_one_eps_are_summed_equally():      # LIVE20-004: HEI's $19.4B was the common stock alone
    got = sec.class_shares(_inst(False))
    assert got["HEI"] == 137_000_000 and got["HEI-A"] == 137_000_000


def test_sec_state_marks_with_backslashes_and_capitals_are_tidied():      # LIVE20-033
    assert stock_pages.strip_registration("US BANCORP \\DE\\") == "US BANCORP"
    row = company_tables.peer_row({"symbol": "USB", "name": "US BANCORP \\DE\\"}, True)
    assert row["name"] == "US Bancorp"
    assert company_tables.peer_row({"symbol": "JPM", "name": "JPMORGAN CHASE & CO"}, True)["name"] == "JPMorgan Chase & Co"
