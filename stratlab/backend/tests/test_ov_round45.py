"""Release 263 (round 45): figures of US filings read one by one against the statements."""
import pytest

from app.intel import sec, us_cash
from tests.test_us_cash import facts, so_far, year


def test_two_lines_of_capital_spending_are_added_where_the_section_needs_both():
    """Alliant Energy's 2025: 2,277 for its utility, named so by the year alone, and 206 for the rest; the investing section comes to its total with both."""
    lines = dict(PaymentsToAcquireOtherPropertyPlantAndEquipment=[year(2025, 2277)], PaymentsToAcquireOtherProductiveAssets=[year(2025, 206), so_far(2025, 161)],
                 PaymentsForProceedsFromOtherInvestingActivities=[year(2025, 41)], ProceedsFromCollectionOfRetainedInterestInSecuritizedReceivables=[year(2025, 628)])
    assert us_cash.capital_spending(facts(**lines, NetCashProvidedByUsedInInvestingActivities=[year(2025, -1896)])) == {"2025-12-31": 2483e6}
    assert us_cash.capital_spending(facts(**lines, NetCashProvidedByUsedInInvestingActivities=[year(2025, -1690)])) == {"2025-12-31": 2277e6}          # (one may hold the other)


def test_wells_bought_from_others_are_never_added_to_the_ones_drilled():
    """SM Energy's 2024: 1,311 on its own wells; the 2,104 it paid for others' is a purchase, also in the year it is the larger."""
    got = us_cash.capital_spending(facts(PaymentsToExploreAndDevelopOilAndGasProperties=[year(2024, 1311), year(2025, 1438)],
                                         PaymentsToAcquireOilAndGasPropertyAndEquipment=[year(2024, 2104), year(2025, 34)]))
    assert got == {"2024-12-31": 1311e6, "2025-12-31": 1438e6}


def test_a_note_in_another_unit_is_not_the_years_depreciation():
    """Borealis Foods' 2024: 2.3 of depreciation and amortisation under three names, 38.6 in a note."""
    got = sec.da_lines(facts(DepreciationDepletionAndAmortization=[year(2024, 2.3)], DepreciationAndAmortization=[year(2024, 2.3)], Depreciation=[year(2024, 38.6)]))[0]
    assert got["2024-12-31"][0] == pytest.approx(2.3e6)


def test_a_loss_before_tax_filed_without_its_sign_is_a_loss():
    """Mixed Martial Arts' 2025 report: 20.6 and 26.0 before tax beside losses of 20.6 and 26.0; the report before gave -20.6."""
    f = facts(ProfitLossBeforeTax=[year(2023, 20.6, filed="2025-10-01"), year(2023, -20.6, filed="2024-10-01"), year(2024, 26, filed="2025-10-01")],
              ProfitLoss=[year(2023, -20.6, filed="2025-10-01"), year(2023, -20.6, filed="2024-10-01"), year(2024, -26, filed="2025-10-01")])
    assert sec.before_tax(f, "annual") == {"2023-12-31": -20.6e6, "2024-12-31": -26e6}
    alone = facts(ProfitLossBeforeTax=[year(2024, 26)], ProfitLoss=[year(2024, -26)])          # one report's word against itself: left as filed
    assert sec.before_tax(alone, "annual") == {"2024-12-31": 26e6}
