"""Release 261, found by the hand check of the 150 largest US companies against their filings: a bank's total income under IFRS, a net total of the segments,
a utility's total line, and a year's earnings a share before a split that only the quarterly reports restate. Every case is a filer's own figures, in millions."""
import pytest

from app.intel import sec

NII, FEES, ANY_FEE, GROSS, COST = "InterestRevenueExpense", "FeeAndCommissionIncomeExpense", "FeeAndCommissionIncome", "RevenueFromInterest", "InterestExpense"
EPS = "EarningsPerShareDiluted"


def filed(y=2025, taxonomy="ifrs-full", **tags):
    row = lambda v: {"start": f"{y}-01-01", "end": f"{y}-12-31", "val": v * 1e6, "filed": f"{y + 1}-02-26", "form": "20-F", "accn": str(y), "fp": "FY"}     # noqa: E731
    return {taxonomy: {c: {"units": {"USD": [row(v)]}} for c, v in tags.items()}}


def sales(facts, end="2025-12-31"):
    v = sec.revenue(facts, "annual").get(end)
    return v and round(v / 1e6, 1)


@pytest.mark.parametrize("name, tags, total", [
    ("HSBC", {"RevenueAndOperatingIncome": 68274, NII: 34794, FEES: 13343, GROSS: 97872, ANY_FEE: 17608}, 68274),
    ("Santander", {"GrossProfit": 58670, NII: 42348, FEES: 12976, GROSS: 101710, ANY_FEE: 17387, COST: 59362}, 58670),
    # trading and the rest were a loss
    ("ING", {"Revenue": 18121, NII: 16162, FEES: 3595}, 18121),
    # its fees filed before their cost alone
    ("Inter & Co", {"Revenue": 6400.2, NII: 4456.7, ANY_FEE: 1753.3, "InterestRevenueCalculatedUsingEffectiveInterestMethod": 5139.2, COST: 3311.6}, 6400.2),
    # a broker with some interest
    ("Marex", {"Revenue": 2024.1, NII: 152.6, FEES: 977.5, ANY_FEE: 1823, GROSS: 912.8, COST: 760.2, "OtherIncome": 7.4}, 2024.1),
    # no total by a name of the standard: the two parts are not the revenue
    ("Barclays", {NII: 14501, FEES: 7498, ANY_FEE: 11282, "InterestRevenueCalculatedUsingEffectiveInterestMethod": 36189, COST: 21688}, None),
    # "revenue" before the interest paid
    ("NatWest", {"Revenue": 30243, NII: 12829, FEES: 2514, ANY_FEE: 3247, "InterestRevenueCalculatedUsingEffectiveInterestMethod": 25698, COST: 12869}, None),
    ("ING's 2022", {"Revenue": 30418, NII: 14593, FEES: 3586}, None),
    # its net interest not a line of its own
    ("Santander Chile", {FEES: 595.8, ANY_FEE: 1040.6, "InterestRevenueCalculatedUsingEffectiveInterestMethod": 3795.6, COST: 1689.3}, None)])
def test_a_banks_revenue_under_ifrs_is_the_total_income_it_filed_or_none(name, tags, total):
    assert sales(filed(**tags)) == total, name


def test_a_page_says_why_a_bank_has_a_profit_and_no_revenue():
    f = filed(**{NII: 14501, FEES: 7498, ANY_FEE: 11282, GROSS: 36189, COST: 21688, "ProfitLossAttributableToOwnersOfParent": 6000, "ProfitLoss": 6100})
    page = sec.build({"facts": f}, {}, symbol="X")
    assert page["sales_in_part"] == ["Dec 2025"] and page["pl"]["rows"]["Sales"] == [None]
    assert page["sales_note"] == ("Revenue isn't shown for Dec 2025: the bank's total income isn't in the data its filings give, only its net interest income and fees, "
                                  "which are a part of it.")
    whole = sec.build({"facts": filed(**{"RevenueAndOperatingIncome": 68274, NII: 34794, FEES: 13343, "ProfitLossAttributableToOwnersOfParent": 21000})}, {}, symbol="X")
    assert "sales_in_part" not in whole and whole["pl"]["rows"]["Sales"] == [68274]


def test_a_net_total_of_the_segments_is_not_the_income_statements():
    """Mitsubishi UFJ's year to Mar 2026: its two parts and its own costs, provision and profit come to 6,938 bn; the net total filed, 5,991 bn, is its segments'."""
    parts = {"InterestIncomeExpenseNet": 3684254, "NoninterestIncome": 3253399, "NoninterestExpense": 4202046, sec.PROVISIONS[0]: 226112, sec.PRETAX[0]: 2509495}
    assert sales(filed(taxonomy="us-gaap", RevenuesNetOfInterestExpense=5991300, **parts)) == 6937653
    # one that only rounds the two parts, or is all there is to go by, stands
    assert sales(filed(taxonomy="us-gaap", RevenuesNetOfInterestExpense=6937000, **parts)) == 6937000


def test_a_line_called_revenue_under_half_of_the_total_income_filed_is_a_part():
    """Lufax's 2024: its platform's income beside its total income."""
    assert sales(filed(**{"Revenue": 8161, "RevenueAndOperatingIncome": 24513})) == 24513
    assert sales(filed(**{"Revenue": 20000, "RevenueAndOperatingIncome": 21000})) == 20000          # with some other income added: the sales stand


def test_a_utilitys_total_line_stands_over_its_contracts():
    """NextEra's 2022: $20,956 m on its income statement, $23,000 m of contract revenue in a note."""
    assert sales(filed(taxonomy="us-gaap", RegulatedAndUnregulatedOperatingRevenue=20956, RevenueFromContractWithCustomerExcludingAssessedTax=23000,
                       OperatingIncomeLoss=4081, CostsAndExpenses=16875)) == 20956


# ---------- a split after the newest annual report ----------
def per_share(*rows, counts=()):
    """A company's earnings a share, and the average share counts (in millions) behind its quarters."""
    def one(start, end, v, day):
        return {"start": start, "end": end, "val": v, "filed": day, "form": "10-K" if end.endswith("12-31") else "10-Q", "accn": day, "fp": "FY" if end.endswith("12-31") else "Q"}
    return {"us-gaap": {EPS: {"units": {"USD/shares": [one(*r) for r in rows]}}, sec.SHARES_BEHIND[0]: {"units": {"shares": [one(*r) for r in counts]}}}}


def years(f):
    return {e[:4]: round(v, 2) for e, v in sec.flows(f, (EPS,), "annual", "USD/shares").items()}


def test_a_years_earnings_a_share_take_a_split_only_the_quarterlies_restate():
    """Booking's 25-for-1 of 2026: its page set $165.57 of 2025 beside twelve months of $9.21."""
    f = per_share(("2024-01-01", "2024-12-31", 172.69, "2026-02-18"), ("2025-01-01", "2025-12-31", 165.57, "2026-02-18"),
                  ("2025-04-01", "2025-06-30", 27.43, "2025-07-29"), ("2025-04-01", "2025-06-30", 1.10, "2026-08-04"),
                  ("2025-07-01", "2025-09-30", 84.41, "2025-10-28"), ("2025-07-01", "2025-09-30", 3.38, "2026-11-03"),
                  counts=[("2024-01-01", "2024-12-31", 34.1, "2026-02-18"), ("2025-01-01", "2025-12-31", 32.7, "2026-02-18"),
                          ("2025-07-01", "2025-09-30", 32.6, "2025-10-28"), ("2025-07-01", "2025-09-30", 814.2, "2026-11-03"),
                          ("2026-07-01", "2026-09-30", 781.0, "2026-11-03")])
    assert years(f) == {"2024": 6.91, "2025": 6.62}


def test_a_report_that_repeats_a_figure_unchanged_does_not_count_the_split_yet():
    """Beyond Meat's 1-for-30: the 10-K of Apr 2026 gives 2024 as the one before did, and says no more of the share count."""
    behind = [("2025-07-01", "2025-09-30", 90, "2025-11-12"), ("2025-07-01", "2025-09-30", 3, "2026-11-10")]
    f = per_share(("2024-01-01", "2024-12-31", -2.43, "2025-03-05"), ("2024-01-01", "2024-12-31", -2.43, "2026-04-09"), ("2025-01-01", "2025-12-31", -1.83, "2026-04-09"),
                  ("2025-07-01", "2025-09-30", -1.20, "2025-11-12"), ("2025-07-01", "2025-09-30", -36.0, "2026-11-10"), counts=behind)
    assert years(f) == {"2024": -72.9, "2025": -54.9}
    # with nothing to tell which count a report is on, the year is left out
    f = per_share(("2025-01-01", "2025-12-31", -1.83, "2026-04-09"), ("2025-07-01", "2025-09-30", -1.20, "2025-11-12"), ("2025-07-01", "2025-09-30", -36.0, "2026-11-10"),
                  counts=behind)
    assert years(f) == {}


@pytest.mark.parametrize("seen, split", [(24.97, 25), (1 / 24.97, 1 / 25), (2.004, 2), (1.5, 1.5), (0.0334, 1 / 30), (1.03, 1.03)])
def test_a_ratio_of_rounded_figures_is_the_plain_split(seen, split):
    assert sec._split_of(seen) == pytest.approx(split)
