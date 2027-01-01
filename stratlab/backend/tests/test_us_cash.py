"""Release 262: a US filer's cash flow statement, capital spending, dividends, interest and depreciation by year, against what its reports print."""
import pytest

from app.intel import sec, us_cash


def _f(start, end, val, filed, form="10-K", accn=None):
    return {"start": start, "end": end, "val": val * 1e6, "form": form, "filed": filed, "accn": accn or f"{form}-{filed}", "fy": int(end[:4]), "fp": "FY"}


def year(y, val, filed=None, **k):
    return _f(f"{y}-01-01", f"{y}-12-31", val, filed or f"{y + 1}-02-10", **k)


def so_far(y, val):
    """Nine months of a year, as a cash flow statement's line is filed in a quarterly report."""
    return _f(f"{y}-01-01", f"{y}-09-30", val, f"{y}-11-01", form="10-Q")


def facts(ns="us-gaap", **lines):
    return {ns: {c: {"units": {"USD": rows}} for c, rows in lines.items()}}


PPE, PRODUCTIVE, OTHER, WELLS, WELL_LAND = ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets", "PaymentsToAcquireOtherPropertyPlantAndEquipment",
                                            "PaymentsToExploreAndDevelopOilAndGasProperties", "PaymentsToAcquireOilAndGasPropertyAndEquipment")


def spent(**lines):
    return {e: round(v / 1e6, 2) for e, v in us_cash.capital_spending(facts(**lines)).items()}


def test_the_newest_report_states_the_year_whatever_it_calls_the_line():
    """General Electric's 2022: 1,371 under one name, 662 under another once its energy business had left."""
    assert spent(**{PPE: [year(2022, 1371)], PRODUCTIVE: [year(2022, 1174, "2024-02-02"), year(2022, 662, "2025-02-03"), year(2023, 862, "2025-02-03")]}) == {
        "2022-12-31": 662, "2023-12-31": 862}


def test_a_part_of_an_older_reports_line_does_not_take_its_place():
    assert spent(**{PPE: [year(2022, 1390)], "PaymentsToDevelopRealEstateAssets": [year(2022, 41, "2025-02-03")]}) == {"2022-12-31": 1390}


@pytest.mark.parametrize("lines,want", [
    ({WELL_LAND: 6115, OTHER: 479}, 6594),                                                            # EOG read 479
    ({WELLS: 1438, WELL_LAND: 34}, 1438),                                                             # SM Energy read 34: what it paid for others' wells
    ({"PaymentsToAcquireOilAndGasProperty": 5938, WELLS: 3523}, 3523),                                # Diamondback read its acquisitions
    ({PPE: 32, "PaymentsForFlightEquipment": 546}, 578),                                              # SkyWest read its buildings alone
    ({PPE: 157, "PaymentsToAcquireEquipmentOnLease": 1097}, 1254),                                    # Herc
    ({PPE: 1360, "PaymentsToAcquireEquipmentOnLease": 2868}, 1360),                                   # Deere leases what it makes
    ({PRODUCTIVE: 3453, "PaymentsForConstructionInProcess": 8453}, 8453),                             # AEP: power plants bought beside the lines it builds
    ({OTHER: 3.7, "PaymentsToAcquireOtherProductiveAssets": 3.7}, 3.7),                               # one line under two names
    ({PPE: 2, "PaymentsToDevelopSoftware": 36}, 2)])                                                  # software is a line of its own
def test_capital_spending_is_all_of_the_companys_own_assets(lines, want):
    assert spent(**{c: [year(2025, v), so_far(2025, v * 0.7)] for c, v in lines.items()}) == {"2025-12-31": want}


def test_a_notes_part_is_not_added():
    """The quarter is given too: a note's figure, not a line of the cash flow statement."""
    note = [year(2025, 900), so_far(2025, 600), _f("2025-07-01", "2025-09-30", 200, "2025-11-01", form="10-Q")]
    assert spent(**{PPE: [year(2025, 500), so_far(2025, 300)], "PaymentsForConstructionInProcess": note}) == {"2025-12-31": 500}


def test_a_year_without_the_line_is_nil_only_where_nothing_is_missing():
    """ConocoPhillips's 12,553 under a name of its own read as nothing spent, and so its free cash flow as all of its cash from operations."""
    buys = {"PaymentsToAcquireInvestments": [year(2025, 100)], "ProceedsFromSaleMaturityAndCollectionsOfInvestments": [year(2025, 40)]}
    f = facts(**buys)
    assert us_cash.nothing_spent(f, "2025-12-31", -60e6, 5e6, 9e6)                                    # every line of the section is known
    assert not us_cash.nothing_spent(f, "2025-12-31", -12613e6, 5e6, 9e6)
    assert not us_cash.nothing_spent(f, "2025-12-31", None, 5e6, 9e6)
    assert us_cash.nothing_spent(f, "2025-12-31", -12613e6, None, None) and us_cash.nothing_spent(f, "2025-12-31", 0.0, 5e6, 9e6)


def test_a_total_with_its_sign_turned_over_is_put_right_by_the_change_in_cash():
    """AMD's 2021: its third report gives both as received."""
    f = facts(NetCashProvidedByUsedInOperatingActivities=[year(2021, 3521), year(2021, 3521, "2024-01-31")],
              NetCashProvidedByUsedInInvestingActivities=[year(2021, -686), year(2021, 686, "2024-01-31")],
              NetCashProvidedByUsedInFinancingActivities=[year(2021, -1895), year(2021, 1895, "2024-01-31")],
              CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsPeriodIncreaseDecreaseIncludingExchangeRateEffect=[year(2021, 940)])
    assert [round(x["2021-12-31"] / 1e6) for x in us_cash.totals(f)] == [3521, -686, -1895]
    f["us-gaap"].popitem()
    assert [round(x["2021-12-31"] / 1e6) for x in us_cash.totals(f)] == [3521, 686, 1895]           # nothing to tell by: as filed


def test_dividends_are_those_paid_to_the_companys_own_shareholders():
    """Rio Tinto: 6,145 paid to its owners, 6,410 declared in the statement of changes in equity."""
    f = facts("ifrs-full", DividendsPaid=[year(2025, 6410)], DividendsPaidToEquityHoldersOfParentClassifiedAsFinancingActivities=[year(2025, 6145)])
    assert us_cash.dividends(f) == {"2025-12-31": 6145e6}


def test_interest_is_the_income_statements_line():
    f = facts(InterestExpenseDebt=[year(2025, 1176)], InterestAndDebtExpense=[year(2025, 855)])
    assert sec.interest_cost(f, "annual") == {"2025-12-31": 855e6}                                    # ConocoPhillips
    f = facts(InterestExpense=[year(2025, 0.02)], InterestExpenseNonoperating=[year(2025, 0.41)])
    assert sec.interest_cost(f, "annual") == {"2025-12-31": pytest.approx(0.41e6)}                    # Jones Soda: a note's loan, and all of it
    f = facts(InterestExpense=[year(2023, 312)], InterestExpenseNonoperating=[year(2023, 310, "2025-08-14")])
    assert sec.interest_cost(f, "annual") == {"2023-12-31": 310e6}                                    # Western Digital: stated again since


def test_a_notes_total_under_the_companys_own_depreciation_is_a_part_of_it():
    """Solstice's 2025: 191 of depreciation and 29 of amortisation in its cash flow statement, 24 in a note."""
    line = lambda v: [year(2025, v), so_far(2025, v * 0.75), so_far(2026, v * 0.8)]                      # noqa: E731
    f = facts(Depreciation=line(191), AdjustmentForAmortization=line(29), DepreciationDepletionAndAmortization=[year(2025, 24)])
    assert sec.da_lines(f)[0]["2025-12-31"][0] == 220e6


def test_a_total_under_the_amortisation_expected_of_the_year_does_not_hold_it():
    """Cisco's 2022: 800 tagged, 313 of amortisation in its operating expense, 1,037 expected of the year."""
    f = facts(DepreciationDepletionAndAmortization=[year(2022, 800)], AmortizationOfIntangibleAssets=[year(2022, 313), so_far(2022, 212)],
              FiniteLivedIntangibleAssetsAmortizationExpenseNextTwelveMonths=[{k: v for k, v in year(2021, 1037).items() if k != "start"},
                                                                             {k: v for k, v in year(2022, 900).items() if k != "start"}])
    made, why, _ = sec.da_lines(f)
    assert "2022-12-31" not in made and "a part of the company" in why["2022-12-31"]


def test_an_ifrs_filers_depreciation_without_its_amortisation_is_left_out():
    """Novartis: 1,227 of its plant's and leases' depreciation stood for all of it."""
    f = facts("ifrs-full", DepreciationPropertyPlantAndEquipment=[year(2025, 951)], DepreciationRightofuseAssets=[year(2025, 276)], Revenue=[year(2025, 54532)],
              IntangibleAssetsOtherThanGoodwill=[{k: v for k, v in year(2025, 27000).items() if k != "start"}])
    assert sec._depreciation(f, "annual") == {}
    f["ifrs-full"]["AmortisationIntangibleAssetsOtherThanGoodwill"] = {"units": {"USD": [year(2025, 3700)]}}
    assert sec._depreciation(f, "annual") == {"2025-12-31": 4927e6}
