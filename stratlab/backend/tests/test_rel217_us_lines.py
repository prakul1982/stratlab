"""rel217: the lines of a US company's statements its page does not print, kept for its deck and Excel model out of the same filed figures."""
from app.company_engine.figures import us_long
from app.intel import sec


def _fact(tag, vals, instant=False):
    rows = [{"end": f"{y}-12-31", "val": v, "form": "10-K", "filed": f"{y + 1}-02-10", **({} if instant else {"start": f"{y}-01-01"})} for y, v in vals.items()]
    return {tag: {"units": {"USD": rows}}}


FACTS = {**_fact("Assets", {2024: 100e6, 2025: 120e6}, True), **_fact("NetCashProvidedByUsedInFinancingActivities", {2024: -5e6, 2025: -6e6}),
         **_fact("IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest", {2024: 20e6, 2025: 25e6}),
         **_fact("IncomeTaxExpenseBenefit", {2024: 4e6, 2025: 5e6}), **_fact("InterestExpense", {2024: 1e6, 2025: 2e6})}
ENDS = ["2024-12-31", "2025-12-31"]
ROWS = {"op": dict(zip(ENDS, (24e6, 30e6))), "dep": dict(zip(ENDS, (3e6, 4e6))), "ni": dict(zip(ENDS, (16e6, 20e6))), "div": dict(zip(ENDS, (4e6, 5e6))),
        "equity": dict(zip(ENDS, (50e6, 60e6))), "debt": dict(zip(ENDS, (30e6, 30e6))), "ppe": dict(zip(ENDS, (40e6, 45e6)))}


def test_the_statements_add_up():
    got = sec.more_lines({"us-gaap": FACTS}, ENDS, "USD", ROWS, False)
    assert got["balance"] == {"Other Liabilities": [20.0, 30.0], "Other Assets": [60.0, 75.0]}           # equity 60 + debt 30 + 30 = plant 45 + 75
    pl = got["pl"]
    for i, e in enumerate(ENDS):
        assert ROWS["op"][e] / 1e6 + pl["Other Income"][i] - pl["Interest"][i] - ROWS["dep"][e] / 1e6 == pl["Profit before tax"][i]
    assert pl["Tax %"] == [20.0, 20.0] and pl["Dividend Payout %"] == [25.0, 25.0] and got["cashflow"] == {"Cash from Financing Activity": [-5.0, -6.0]}


def test_a_lenders_interest_is_its_business_and_a_line_not_filed_is_left_out():
    got = sec.more_lines({"us-gaap": FACTS}, ENDS, "USD", ROWS, True)
    assert set(got["pl"]) == {"Dividend Payout %"}
    assert sec.more_lines({"us-gaap": {}}, ENDS, "USD", ROWS, False)["balance"] == {}


def test_they_are_kept_beside_the_pages_own_lines():
    p = {"pl": {"cols": ["Dec 2024", "Dec 2025", "TTM"], "rows": {"Sales": [90.0, 100.0, 101.0]}}, "balance": {"cols": ["Dec 2024", "Dec 2025"], "rows": {"Equity": [50.0, 60.0]}},
         "cashflow": {"cols": ["Dec 2024", "Dec 2025"], "rows": {"Capex": [3.0, 4.0]}}, "more": sec.more_lines({"us-gaap": FACTS}, ENDS, "USD", ROWS, False)}
    page = us_long.page_of(p)
    assert page["pl"]["rows"]["Interest"] == [1.0, 2.0, None] and page["balance"]["rows"]["Other Assets"] == [60.0, 75.0]
    assert set(page["cashflow"]["rows"]) == {"Capex", "Cash from Financing Activity"} and set(p["cashflow"]["rows"]) == {"Capex"}
