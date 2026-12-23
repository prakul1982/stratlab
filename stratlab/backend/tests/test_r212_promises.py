"""R212: what the live cards of 23 Dec got wrong, by the shape of the words, never by the company."""
from datetime import date

import pytest

from app import report_card as R

TODAY = date(2026, 12, 23)
YEARS = [{"year": f"Dec {y}", "sales": s, "profit": p, "opm": 20.0, "capex": c, "roe": 15.0} for y, s, p, c in
         ((2023, 40000.0, 5000.0, 20000.0), (2024, 42000.0, 6000.0, 22000.0), (2025, 44000.0, 6835.0, 23925.0))]
NUMS = {"years": YEARS, "quarters": [{"quarter": "Sep 2025", "sales": 1e4, "profit": 756.0, "opm": 10.5}], "fye": 12, "unit": "$ million",
        "names": ["ACME", "Acme Energy Inc"]}


def g(what, metric, low, high=None, unit="million", quote=None, period="FY25", **kw):
    return {"what": what, "metric": metric, "low": low, "high": high, "unit": unit, "period": period, "quote": quote or f"we expect {what}",
            "said_at": "2025-01-20", "source": {"title": "Release", "at": "2025-01-20", "url": "https://example.com/r"}, **kw}


def dc(actual, met, quote="result"):
    return {"doc_check": {"actual": actual, "met": met, "quote": quote, "source": {"title": "Release", "at": "2026-01-20", "url": "https://example.com/n"}}}


@pytest.mark.parametrize("target, why", [
    (g("Net earnings outlook per share for 2025", "profit", 24.65, 25.15), "each share"),
    (g("Comparable currency neutral EPS growth for 2025", "profit_growth", 8, 10, "%"), "each share"),
    (g("Organic revenue (non-GAAP) growth for full year 2025", "revenue_growth", 5, 6, "%"), "adjusted"),
    (g("Constant currency revenue growth for the year", "revenue_growth", 5, 6, "%"), "adjusted"),
    (g("FPL full-year capital investments expected", "capex", 8000, 8800), "(FPL)"),
    (g("Production & Precision Ag net sales change for fiscal 2025", "revenue_growth", -20, -15, "%"), "(Production & Precision Ag)"),
    (g("AUM (top line) growth for full year", "revenue_growth", 22, 23, "%"), "AUM"),
])
def test_a_filed_total_never_settles_what_it_cannot_show(target, why):
    r = R.check(target, NUMS, TODAY)
    assert (r["result"], r["actual"]) == ("unchecked", None) and why in r["why"]


@pytest.mark.parametrize("target", [
    g("2025 revenue outlook of $43 billion to $45 billion", "revenue", 43000, 45000),
    g("Full-year 2025 worldwide revenue guidance", "revenue", 43000, 45000),
    g("Acme Energy total revenue for the year", "revenue", 43000, 45000),
    g("Strong revenue growth of 4% in fiscal 2025", "revenue_growth", 4, None, "%"),
    g("Capital expenditures of about $24 billion", "capex", 24000),
    g("Net income attributable to Acme for fiscal 2025", "profit", 6500, 7000),
])
def test_a_target_for_the_whole_company_is_still_settled(target):
    assert R.check(target, NUMS, TODAY)["result"] == "met"


def test_the_companys_own_words_settle_it_and_a_beaten_range_is_met():
    r = R.check(g("Adjusted earnings per share expected range for 2025", "profit", 3.45, 3.7, **dc(3.71, False)), NUMS, TODAY)
    assert (r["result"], r["actual"], r["each"]) == ("met", 3.71, True)
    assert R.check(g("Earnings per share of $2.00 to $2.50", "profit", 2.0, 2.5, **dc(1.72, False)), NUMS, TODAY)["result"] == "missed"
    r = R.check(g("Comparable EPS growth for 2025 versus $2.88", "other", 2, 3, quote="expects EPS growth of 2% to 3%, versus $2.88 in 2024", **dc(4.0, False)), NUMS, TODAY)
    assert (r["result"], r["unit"]) == ("met", "%") and "each" not in r
    m = R.check(g("September quarter operating margin", "margin", 11, 13, "%", period="Q3 FY25", **dc(9.4, False)), NUMS, TODAY)
    assert (m["result"], m["actual"]) == ("missed", 9.4)
    assert R.check(g("Capex of $20 billion", "other", 20000, **dc(26000, False)), NUMS, TODAY)["result"] == "missed"      # overspending is no beat


@pytest.mark.parametrize("quote, low, kept", [
    ("FPL's capital expenditures were approximately $2.4 billion for the third quarter, and full-year investments are expected to be $12 billion", 2400, False),
    ("we delivered 56% revenue growth in the first quarter and raised our full-year revenue guidance by $2 billion", 56, False),
    ("Domestic unit revenue grew 2 percent over prior year during the quarter and is expected to remain positive", 2, False),
    ("our outlook was increased to 56% for the year", 56, True),
    ("we expect to spend $2.4 billion, after capital expenditures were lower last year", 2400, True),
    ("including revenues of $450 billion to $455 billion", 450000, True),
])
def test_a_result_already_told_is_no_promise(quote, low, kept):
    assert R.is_target(g("x", "revenue", low, quote=quote)) is kept


def test_the_same_line_in_two_releases_counts_once():
    a = g("Comparable EPS growth for 2025", "other", 2, 3, "%", **dc(4.0, False))
    v = R.view({"guidance": [a, {**a, "said_at": "2025-04-20"}], "read": []}, NUMS, TODAY)
    assert (len(v["rows"]), v["met"], v["missed"]) == (1, 1, 0)


def test_the_deck_prints_a_share_as_a_share():
    from app.company_engine.figures import business as BU
    card = {"guidance": [g("Adjusted earnings per share expected range for 2025", "profit", 3.45, 3.7, **dc(3.71, False))], "read": []}
    p = BU.promises({"region": "US", "as_of": "2026-12-23", "report_card": card, "page_facts": {"currency": "USD", "unit": "$ million"}}, None, False, 12)[0][0]
    assert (p.target, p.actual, p.result) == ("$3.45 to $3.70 a share", "$3.71 a share", "met")
