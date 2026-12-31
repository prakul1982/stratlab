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
    # (changed on purpose, Release 236: capital spending is the filed one or none, so nothing says "estimated"; a year without says why)
    assert "capex_estimated" not in got and got["unit"] == "₹ crore"
    assert D.inputs(P, _view(numbers={**_view()["numbers"], "capex_note": "Why."}))["capex_note"] == "Why."
    assert "value" not in got and "growth" not in got                      # no assumption and no value of a share comes from the server


def test_where_it_cannot_start_it_says_why():
    v = _view()
    # (changed on purpose, Release 226: a lender starts from its book value; only one with none stored has nothing to start from)
    assert D.inputs(P, _view(numbers={**v["numbers"], "bank": True}))["why"] == D.NO_BOOK
    assert "EUR" in D.inputs(P, _view(reporting_currency="EUR"))["why"]
    # (changed on purpose, rel217, the owner 24 Dec: "all sheets in it are empty") no free cash flow stored is no longer a refusal: the page starts
    # from a round share of sales and says so; only a company with no sales has nothing to start from
    none = [{**y, "fcf": None} for y in v["numbers"]["years"]]
    got = D.inputs(P, _view(numbers={**v["numbers"], "years": none}))
    assert got["ok"] and all(y["fcf"] is None for y in got["years"])
    none = [{**y, "sales": None} for y in v["numbers"]["years"]]
    assert D.inputs(P, _view(numbers={**v["numbers"], "years": none}))["why"] == D.NO_SALES
    assert D.inputs(P, _view(numbers={**v["numbers"], "years": []}))["ok"] is False
    assert D.inputs(P, _view(snapshot={"price": None, "market_cap_cr": 1.0}))["why"] == D.NO_PRICE.format(what="price")
    assert D.inputs(P, _view(snapshot={"price": 5.0, "market_cap_cr": None, "cap_note": "Under check"}))["why"] == "Under check"


def test_cash_not_read_is_said_as_not_read_never_nil():
    assert D.cash_of({}) is None and D.cash_of({"balance": {"rows": {"Cash": [1.0, None]}}}) is None
    assert D.cash_of({"balance": {"rows": {"Cash": [1.0, 7.0]}}}) == 7.0
    assert D.inputs({}, _view())["cash"] is None


def test_the_full_views_lines_are_the_filed_ones_a_year():
    v = _view()
    ys = [{**y, "op": 150.0, "opm": 13.0, "dep": 30.0, "tax_pct": 25.0, "capex": 60.0, "interest": 9.0} for y in v["numbers"]["years"]]
    ys[-2]["op"] = None                                             # EBITDA not filed: sales times the stated margin
    p = {**P, "ratios_table": {"cols": ["Mar 2025", "Mar 2026"], "rows": {"Working Capital Days": [40.0, -12.0], "ROCE %": [20.0, 21.0]}}}
    got = D.inputs(p, _view(numbers={**v["numbers"], "years": ys}))["years"]
    assert got[-1] == {"year": "Mar 2026", "sales": 1700.0, "fcf": 57.0, "op": 150.0, "dep": 30.0, "tax_pct": 25.0, "capex": 60.0, "interest": 9.0,
                       "debt": 300.0, "wc_days": -12.0}
    assert got[-2]["op"] == 208.0 and got[-2]["wc_days"] == 40.0 and got[0]["wc_days"] is None
    assert D.wc_days({}) == {}


def test_a_bank_starts_from_its_book_value_and_return_on_equity():
    """Release 226: "Value it yourself" was two lines and a dead end on every bank, lender and insurer."""
    n = {"unit": "₹ crore", "bank": True, "years": [{"year": f"Mar {y}", "sales": 100.0, "worth": 1000.0 * (y - 2018), "roe": 14.0 + i} for i, y in enumerate(range(2019, 2027))]}
    got = D.inputs(P, _view(numbers=n))
    assert got["ok"] and got["basis"] == "book" and got["shares"] == 200.0 and got["price"] == 200.0
    assert [y["year"] for y in got["years"]] == ["Mar 2022", "Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026"]
    assert got["years"][-1] == {"year": "Mar 2026", "worth": 8000.0, "roe": 21.0}
    assert "sales" not in got["years"][-1] and "value" not in got
    assert "EUR" in D.inputs(P, _view(numbers=n, reporting_currency="EUR"))["why"]
    assert D.inputs(P, _view(numbers=n, snapshot={"price": None, "market_cap_cr": None}))["why"] == D.NO_PRICE.format(what="price or market value")
