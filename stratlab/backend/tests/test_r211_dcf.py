"""R211: the filed figures the company page's DCF calculator starts from (app/dcf_inputs.py)."""
from app import dcf_inputs as D


def _view(**over):
    v = {"symbol": "ACME", "region": "IN", "name": "Acme Ltd", "currency": "INR", "reporting_currency": "INR", "price_at": "2026-12-23",
         "snapshot": {"price": 200.0, "market_cap_cr": 40000.0, "cap_note": None},
         "numbers": {"unit": "₹ crore", "bank": False, "capex_reported": False, "years": [
             {"year": f"Mar {y}", "sales": 1000.0 + 100 * i, "fcf": 50.0 + i, "debt": 300.0} for i, y in enumerate(range(2019, 2027))]}}
    return {**v, **over}


P = {"balance": {"cols": ["Mar 2025", "Mar 2026"], "rows": {"Cash Equivalents": [90.0, 120.0], "Borrowings": [310.0, 300.0]}}}


def test_the_filed_figures_as_filed():
    got = D.inputs(P, _view())
    assert got["ok"] and got["shares"] == 200.0 and got["cash"] == 120.0 and got["debt"] == 300.0 and got["price"] == 200.0
    assert [y["year"] for y in got["years"]] == ["Mar 2022", "Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026"] and got["years"][-1]["fcf"] == 57.0
    assert got["capex_estimated"] and got["unit"] == "₹ crore"
    assert "value" not in got and "growth" not in got                      # no assumption and no value of a share comes from the server


def test_where_it_cannot_start_it_says_why():
    v = _view()
    assert D.inputs(P, _view(numbers={**v["numbers"], "bank": True}))["why"] == D.LENDER
    assert "EUR" in D.inputs(P, _view(reporting_currency="EUR"))["why"]
    none = [{**y, "fcf": None} for y in v["numbers"]["years"]]
    assert D.inputs(P, _view(numbers={**v["numbers"], "years": none}))["why"] == D.NO_CASH
    assert D.inputs(P, _view(numbers={**v["numbers"], "years": []}))["ok"] is False
    assert D.inputs(P, _view(snapshot={"price": None, "market_cap_cr": 1.0}))["why"] == D.NO_PRICE
    assert D.inputs(P, _view(snapshot={"price": 5.0, "market_cap_cr": None, "cap_note": "Under check"}))["why"] == "Under check"


def test_cash_not_read_is_said_as_not_read_never_nil():
    assert D.cash_of({}) is None and D.cash_of({"balance": {"rows": {"Cash": [1.0, None]}}}) is None
    assert D.cash_of({"balance": {"rows": {"Cash": [1.0, 7.0]}}}) == 7.0
    assert D.inputs({}, _view())["cash"] is None
