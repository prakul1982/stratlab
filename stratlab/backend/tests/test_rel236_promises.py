"""Release 236: a promise is settled by the measure it names and no other, a count is never a percentage, and one settled promise is no score."""
from datetime import date

from app import deepdive, investor
from app import report_card as R
from app.company_engine.figures import business

TODAY = date(2026, 12, 20)
T = lambda rows, cols: {"cols": cols, "rows": rows}  # noqa: E731
YS = ["Mar 2025", "Mar 2026"]


def india(**pl):
    return deepdive.numbers({"name": "Any Ltd", "pl": T({"Sales": [900, 1000], "Operating Profit": [240, 271], "OPM %": [27, 27.1], "Depreciation": [20, 21],
                                                         "Profit before tax": [225, 255], "Net Profit": [170, 190], **pl}, YS),
                             "balance": T({"Fixed Assets": [50, 55]}, YS),
                             "cashflow": T({"Cash from Operating Activity": [200, 220], "Cash from Investing Activity": [-20, -30], "Capex": [-15, -16]}, YS)})


def said(what, metric="margin", low=26.0, high=None, unit="%", period="FY26", quote=None, **k):
    return {"metric": metric, "low": low, "high": high, "unit": unit, "period": period, "what": what, "quote": quote or f"We expect {what}", "said_at": "2025-05-01",
            "source": {"title": "Call", "at": "2025-05-01", "url": "u"}, **k}


def got(*a, nums=None, **k):
    return R.check(said(*a, **k), nums or india(), TODAY)


def test_each_margin_is_set_against_its_own_measure():
    """TCS: "operating margin near 26%" was "Met" on a 27.1% EBITDA margin while its operating margin was 25.0%."""
    r = got("operating margin of 26%")
    assert (r["metric"], r["actual"], r["result"]) == ("operating_margin", 25.0, "missed") and "after depreciation" in r["measured"]
    assert (got("EBITDA margin of 26%")["actual"], got("EBITDA margin of 26%")["result"]) == (27.1, "met")
    assert got("EBIT margin of 25%", low=25.0)["result"] == "met"
    assert got("operating EBITDA margin of 26%")["metric"] == "ebitda_margin"
    assert got("PAT margin of 19%", low=19.0)["actual"] == 19.0
    assert got("PBT margin of 25%", low=25.0)["actual"] == 25.5
    two = got("EBITDA margin of 30% and EBIT margin of 26%")          # the one its figure stands beside
    assert two["metric"] == "operating_margin"


def test_a_margin_not_named_or_not_held_is_not_scored_and_says_why():
    r = got("margins of 26%")
    assert r["result"] == "unchecked" and r["actual"] is None and r["why"] == R.WHY["which_margin"]
    no_dep = india(**{"Depreciation": [None, None]})
    r = got("operating margin of 26%", nums=no_dep)
    assert r["result"] == "unchecked" and "Operating margin for FY26 isn't in the reported numbers" in r["why"]
    assert got("EBITDA margin of 26%", nums=no_dep)["result"] == "met"
    assert got("gross margin of 26%")["why"] == R.WHY["gross_margin"]


def test_growth_and_amounts_follow_the_same_rule():
    assert got("operating profit growth of 10%", "ebitda_growth", 10.0)["actual"] == round((250 / 220 - 1) * 100, 1)
    assert got("EBITDA growth of 10%", "ebitda_growth", 10.0)["actual"] == round((271 / 240 - 1) * 100, 1)
    assert got("PBT growth of 10%", "profit_growth", 10.0)["metric"] == "pretax_profit_growth"
    r = got("operating profit of Rs 260 crore", "ebitda", 260.0, unit="crore")          # as a card stored before kept it
    assert (r["metric"], r["actual"], r["result"], r["unit"]) == ("operating_profit", 250.0, "missed", "crore")
    assert got("gross profit growth of 10%", "profit_growth", 10.0)["result"] == "unchecked"


def test_a_us_company_uses_its_filed_operating_income():
    n = deepdive.numbers({"region": "US", "unit": "$ million", "fiscal_year_end": "1231",
                          "pl": T({"Sales": [900, 1000], "Operating Profit": [300, 340], "OPM %": [33, 34], "Depreciation": [50, 60], "Operating Income": [240, 265],
                                   "Net Profit": [180, 200]}, ["Dec 2024", "Dec 2025"])})
    r = got("operating margin of 27%", low=27.0, nums=n, period="FY25")
    assert (r["actual"], r["result"], r["measured"]) == (26.5, "met", "From the filed operating income.")
    r = got("operating margin of 30%", low=30.0, nums=n, period="FY25")
    assert r["result"] == "missed"                                     # 34% before depreciation doesn't settle it


def test_a_count_is_never_a_percentage_and_the_unit_is_the_words_own():
    """Infosys: "hire over 20,000 freshers" was a target of "20,000%"."""
    r = R.fix(said("Plans to hire over 20,000 freshers", "other", 20000.0, quote="expect to hire over 20,000 freshers in FY'26, with attrition at 13%"))
    assert r["unit"] == "" and business._target(r) == "20,000"
    assert R.fix(r)["unit"] == ""                                      # the same answer applied twice
    unit = lambda what, low, **k: R.fix(said(what, "other", low, **k))["unit"]  # noqa: E731
    assert unit("open 50 to 60 stores", 50.0, high=60.0) == ""
    assert unit("effective tax rate of 29% to 30%", 29.0, high=30.0) == "%" and unit("tax rate of 29 to 30 per cent", 29.0, high=30.0) == "%"
    assert unit("order book of Rs 40,000–50,000 crore", 40000.0, high=50000.0) == "crore"
    bps = got("margin expansion of 100 basis points", low=100.0)
    assert bps["unit"] == "bps" and bps["result"] == "unchecked" and bps["why"] == R.WHY["change"]


def test_free_cash_flow_against_profit_is_checked():
    r = got("Free cash flow expected above 100% of net profit", "other", 100.0, quote="We expect FY26 free cash flows to be above 100% of net profit.")
    assert (r["metric"], r["actual"], r["result"]) == ("fcf_conversion", round(204 / 190 * 100, 1), "met") and r["measured"].startswith("Worked out")
    left_out = got("Free cash flow expected above 100% of net profit", "other", None, quote="We expect FY26 free cash flows to be above 100% of net profit.")
    assert left_out["low"] == 100.0 and left_out["result"] == "met"    # the figure its own words state, though the reader kept none
    none = india()
    for y in none["years"]:
        y["fcf"] = None
    r = got("Free cash flow above 100% of net profit", "other", 100.0, nums=none)
    assert r["result"] == "unchecked" and "isn't in the reported numbers we hold" in r["why"]
    assert got("cash conversion: free cash flow at 60% of EBITDA", "other", 60.0)["result"] == "unchecked"


def test_a_direction_is_no_level_and_an_exit_margin_is_the_last_quarters():
    r = got("Operating margin to inch closer to 26% over the rest of the year", quote="we would want to inch closer to 26%.")
    assert r["result"] == "unchecked" and r["actual"] == 25.0 and r["why"] == R.WHY["towards"]
    n = {**india(), "quarters": [{"quarter": "Mar 2026", "sales": 260.0, "profit": 50.0, "opm": 29.0, "op_income": 70.0}]}
    r = got("Exit operating margin of 26% for the year", nums=n)
    assert r["actual"] == 26.9 and r["result"] == "met"


def test_one_settled_promise_is_no_hundred_per_cent():
    rows = [said("EBITDA margin of 26%")]
    v = R.view({"guidance": rows, "read": []}, india(), TODAY)
    assert (v["met"], v["missed"], v["score"]) == (1, 0, None)
    assert investor.row("ANY", "Any", None, None, None, None, v, False, None, None)["card"] == {"met": 1, "missed": 0, "score": None}
    many = [said(f"{w} of 10%", m, 10.0) for w, m in (("EBITDA margin", "margin"), ("operating margin", "margin"), ("net margin", "margin"), ("revenue growth", "revenue_growth"),
                                                      ("profit growth", "profit_growth"))]
    assert R.view({"guidance": many, "read": []}, india(), TODAY)["score"] == 100


def test_every_page_settles_it_the_same_way():
    """The full analysis, the deck and the theme page read one rule: a year as a stored page keeps it gives the same operating margin."""
    kept = R.kept_year({"year": "Mar 2026", "sales": 1000, "profit": 190, "opm": 27.1, "op": 271, "dep": 21, "pbt": 255}, False)
    n = {"years": [kept], "quarters": [], "fye": 3, "unit": "₹ crore"}
    assert got("operating margin of 26%", nums=n)["actual"] == got("operating margin of 26%")["actual"] == 25.0
    import inspect

    from app.intel import theme_routes
    assert "report_card.kept_year(" in inspect.getsource(theme_routes) and "report_card.kept_year(" in inspect.getsource(business)
