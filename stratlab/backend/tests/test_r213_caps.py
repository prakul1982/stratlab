"""R213: large US companies with no market value on any page, screener or theme (the live US Software, Semiconductors and Medical devices decks)."""
import copy

import pytest

from app import stock_pages
from app.intel import sec
from tests.test_acc113 import _page
from tests.test_data100 import oneg_facts


@pytest.mark.parametrize("cap, pb, sales", [(32_000.0, 30.9, 6_572.0), (60_000.0, 142.0, 4_891.0), (15_000.0, 37.3, 523.0)])     # Atlassian, Roblox, Lattice
def test_a_small_book_is_borne_out_by_revenue_on_an_agreed_share_count(cap, pb, sales):
    f = _page(market_cap=cap, pb=pb, pe=None, years=[{"year": "Dec 2025", "sales": sales, "profit": -50.0}], shares_agree=True)
    assert stock_pages.cap_problem(f) is None and stock_pages.shown_cap(f) == cap
    assert stock_pages.cap_problem({**f, "shares_agree": None}) == "price to book out of range"          # no count of its accounts agrees
    assert stock_pages.cap_problem({**f, "bank": True}) == "price to book out of range"
    assert stock_pages.cap_problem({**f, "region": "IN", "unit": "\u20b9 crore"}) is not None           # India keeps its own test (pb_backed)


def test_a_value_far_above_its_revenue_or_with_little_revenue_is_still_left_out():
    small = _page(market_cap=900.0, pb=45.0, pe=None, years=[{"year": "Dec 2025", "sales": 40.0, "profit": -9.0}], shares_agree=True)
    assert stock_pages.cap_problem(small) == "price to book out of range"
    dear = _page(market_cap=50_000.0, pb=45.0, pe=None, years=[{"year": "Dec 2025", "sales": 500.0, "profit": -9.0}], shares_agree=True)
    assert stock_pages.cap_problem(dear) == "price to book out of range"


def _in_thousands(facts):
    """The same filings with every average and year-end count tagged in thousands, as Nutanix's are."""
    f = copy.deepcopy(facts)
    for c, d in f["facts"]["us-gaap"].items():
        if "Shares" in c and "shares" in (d.get("units") or {}):
            for x in d["units"]["shares"]:
                x["val"] = round(x["val"] / 1000)
    return f


def test_counts_filed_in_thousands_agree_with_a_cover_count_in_full():
    sub = {"name": "X", "sic": "7372"}
    plain = sec.build(oneg_facts(), sub, symbol="X")
    f = _in_thousands(oneg_facts())
    # its earnings per share as they should be: a year's loss over the average count
    for c in ("EarningsPerShareBasic", "EarningsPerShareDiluted"):
        for unit in (f["facts"]["us-gaap"].get(c) or {}).get("units", {}).values():
            for x in unit:
                if abs(x["val"]) > 50:
                    x["val"] = x["val"] / 100
    got = sec.build(f, sub, symbol="X")
    assert got["shares"] == plain["shares"] and not got.get("shares_apart") and got["shares_agree"] is True
