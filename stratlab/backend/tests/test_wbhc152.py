"""wbhc152 (7 Dec, WBHC with the US market open): no quote at all, yet the source's P/B 4.1 and beta 5.3 were shown, made on the prints of a
share that hardly trades. A US page with no current price shows no ratio made on one; the reported figures stay; the read says nothing of a
price."""
from app import main  # noqa: F401, I001
from app.intel import ai as A, routes as R
from app.intel.company import without_thin_ratios


def page(quote):
    return {"region": "US", "symbol": "WBHC", "name": "Wilson Bank Holding", "quote": quote,
            "metrics": [{"title": "Valuation", "items": [{"label": "P/B", "value": 4.1448, "unit": "x"}]},
                        {"title": "Per share and returns", "items": [{"label": "EPS TTM", "value": 7.12, "unit": "money"},
                                                                     {"label": "Beta", "value": 5.32, "unit": "x"},
                                                                     {"label": "Payout ratio", "value": 25.95, "unit": "%"}]}]}


def values(c):
    return {i["label"]: i["value"] for g in c["metrics"] for i in g["items"]}


def test_no_current_price_no_ratio_on_one():
    got = without_thin_ratios(R.per_share_checked(page(None)))
    v = values(got)
    assert v["P/B"] is None and v["Beta"] is None and v["EPS TTM"] == 7.12 and v["Payout ratio"] == 25.95
    assert got["thin_kind"] == "no_price" and "no current price" in got["thin_why"]
    assert A.company_facts(got)["thin_trading"].startswith("There is no current price for this share.")


def test_a_page_with_a_price_keeps_its_ratios():
    got = without_thin_ratios(R.per_share_checked(page({"price": 210.0})))
    assert values(got)["P/B"] == 4.1448 and not got.get("thin_trading")


def test_an_indian_page_is_not_touched_by_this_rule():
    assert not R.per_share_checked({**page(None), "region": "IN"}).get("thin_trading")
