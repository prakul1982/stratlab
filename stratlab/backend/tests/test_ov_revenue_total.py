"""Release 260: the total of sales a US company filed is its sales, read against the income statement's own sums. Every case is a filer's own figures, in millions."""
import pytest

from app.intel import sec

CONTRACTS, WITH_TAX = "RevenueFromContractWithCustomerExcludingAssessedTax", "RevenueFromContractWithCustomerIncludingAssessedTax"
PBT = sec.PRETAX[0]


def year(y=2025, day="2026-02-20", **tags):
    """One report's figures of a year."""
    return {c: [{"start": f"{y}-01-01", "end": f"{y}-12-31", "val": v * 1e6, "filed": day, "form": "10-K", "accn": day, "fp": "FY"}] for c, v in tags.items()}


def sales(*reports, end="2025-12-31"):
    rows = {}
    for r in reports:
        for c, x in r.items():
            rows.setdefault(c, []).extend(x)
    v = sec.revenue({"us-gaap": {c: {"units": {"USD": x}} for c, x in rows.items()}}, "annual").get(end)
    return v and round(v / 1e6, 2)


def test_the_filed_total_stands_where_losses_on_hedges_come_off_the_contracts():
    """Williams' 2025, printed as $14,899 m: the contract revenue of a note."""
    assert sales(year(**{CONTRACTS: 14899, "Revenues": 11950, "OperatingIncomeLoss": 4346, "CostsAndExpenses": 7604})) == 11950
    # with no sum filed, the total of the same report, near the larger line
    assert sales(year(**{CONTRACTS: 14899, "Revenues": 11950})) == 11950


def test_excise_duty_is_no_part_of_sales():
    """Boston Beer's 2025, printed as $2,087 m, and Molson Coors, whose sum is of its gross profit alone."""
    assert sales(year(**{WITH_TAX: 2087, CONTRACTS: 1965, "GrossProfit": 950, "CostOfGoodsAndServicesSold": 1015})) == 1965
    assert sales(year(**{"Revenues": 13731, CONTRACTS: 11627, "ExciseAndSalesTaxes": 2104, "GrossProfit": 4535, "CostOfGoodsAndServicesSold": 7092})) == 11627


def test_a_year_stated_again_without_a_business_since_sold_is_the_newer_figure():
    old, new = year(2024, "2025-02-20", **{CONTRACTS: 8358}), year(2024, "2026-02-20", Revenues=6100)
    assert sales(old, new, end="2024-12-31") == 6100


def test_a_total_that_is_a_part_by_the_statements_own_sums_is_not_the_sales():
    """Triton's Revenues of $59.5 m are the containers it sold, beside its rents; General Mills names a small part so."""
    assert sales(year(**{"Revenues": 59.5, "OperatingLeaseLeaseIncome": 1221.5, "OperatingIncomeLoss": 700, "CostsAndExpenses": 581})) == 1281
    assert sales(year(**{CONTRACTS: 19487, "Revenues": 900})) == 19487


def test_a_billion_dollar_total_beside_a_small_cost_line_is_no_slip_of_a_thousand():
    """CenterPoint Energy's 2025, printed as $9.4 m for $9,357 m: a $4 m line of cost of sales beside it."""
    assert sales(year(**{"Revenues": 9357, "CostOfRevenue": 4, "OperatingIncomeLoss": 2100, "CostsAndExpenses": 7257})) == 9357
    assert sales(year(**{"Revenues": 57000, "CostOfRevenue": 45})) == 57                       # and a small company's still is


def test_a_lenders_line_far_under_its_total_is_not_its_revenue():
    """Oportun files revenue net of its interest and of its losses on loans too."""
    assert sales(year(**{"Revenues": 1000, "RevenuesNetOfInterestExpense": 300})) == 1000


def test_a_landlord_whose_result_is_filed_as_its_costs_keeps_its_sales():
    """VICI Properties' 2020: an operating result tagged the same as its costs, with a profit."""
    y = "2025-12-31"
    assert sec.no_sales_in_statement({y: 300e6}, {y: 300e6}, y, {y: 890e6}) is False and sec.no_sales_in_statement({y: -300e6}, {y: 300e6}, y, {y: -280e6}) is True


def test_interest_earned_by_a_company_with_no_sales_yet_is_not_sales():
    """Oklo's 2025: a loss of exactly its costs, $139.3 m, and $29.1 m of interest between that and its loss before tax. The page printed it as its sales."""
    assert sales(year(**{"OperatingIncomeLoss": -139.3, "OperatingExpenses": 139.3, PBT: -110.2, "NetIncomeLoss": -105.7, "InvestmentIncomeInterestAndDividend": 29.1})) is None


def test_a_note_in_tenths_of_a_billion_near_a_sum_by_chance_is_not_the_total():
    """NextEra's twelve months: $25.9 bn of contracts, a million from a sum with its tax, beside $27,866 m of operating revenue."""
    y = "2025-12-31"
    read = lambda cs: next(({y: v * 1e6} for c, v in {WITH_TAX: 25900, "Revenues": 27866, PBT: 5786, "OperatingExpenses": 20115}.items() if (c,) == tuple(cs)), {})          # noqa: E731
    out = {y: 27866e6}
    sec.whole_line({}, "USD", read, {y: [(25901e6, False), (28347e6, False)]}, out)
    assert out == {y: 27866e6}


@pytest.mark.parametrize("a,b,same", [(1500e6, 1600e6, True), (90e6, 101e6, False), (3e6, 4e6, True), (1234.567e6, 1234.9e6, True), (1000e6, 1020e6, False)])
def test_two_figures_are_one_within_what_they_are_rounded_to(a, b, same):
    assert sec._alike(a, b) is same
