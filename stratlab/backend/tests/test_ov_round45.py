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


def quarter(start, end, val, filed):
    return {"start": start, "end": end, "val": val * 1e6, "filed": filed, "form": "10-Q", "accn": filed}


def test_two_years_that_share_months_are_one_column_and_a_bought_companys_are_none():
    """Republic Airways bought Mesa and took over its reports: Mesa's years to Sep 2023 and 2024 (498, 476) stood beside Republic's to Dec (1,429, 1,474)."""
    old = [dict(year(y, v, filed="2025-05-14"), start=f"{y - 1}-10-01", end=f"{y}-09-30") for y, v in ((2022, 531), (2023, 498), (2024, 476))]
    new = [year(y, v, filed="2026-03-19") for y, v in ((2023, 1429), (2024, 1474), (2025, 1676))]
    f = facts(Revenues=old + new)
    rev, other = ({r["end"]: r["val"] for r in old + new} for _ in range(2))
    assert sec.one_calendar(f, "USD", rev, [other]) == "2026-03-19" and sorted(rev) == sorted(other) == ["2023-12-31", "2024-12-31", "2025-12-31"]
    # a company that only moved its year end keeps the years before (Greif)
    near = [dict(r, val=v * 1e6) for r, v in zip(old, (1300, 1400, 1450))]
    f, rev = facts(Revenues=near + new), {r["end"]: r["val"] for r in near + new}
    assert sec.one_calendar(f, "USD", rev, [dict(rev)]) == "" and sorted(rev) == ["2022-09-30", "2023-12-31", "2024-12-31", "2025-12-31"]


def test_a_quarter_on_the_old_calendar_gives_way_to_the_new_reports():
    rows = [quarter("2024-11-01", "2025-01-31", 1266, "2025-03-01"), quarter("2025-01-01", "2025-03-31", 1078, "2026-05-01"), quarter("2025-02-01", "2025-04-30", 1386, "2025-06-01"),
            quarter("2025-04-01", "2025-06-30", 1126, "2026-08-01")]
    f, q = facts(Revenues=rows, NetIncomeLoss=rows), {r["end"]: 1.0 for r in rows}
    assert sec.quarters_left_out(f, "USD", q, dict(q), set(), "", {}, ["2025-09-30"]) == {"2025-01-31", "2025-04-30"}


def test_a_growth_rate_is_over_whole_years_or_none():
    """Oshkosh moved its year end from September to December: 15 months stood as "one year", 51 as four."""
    from app import company_tables, deepdive, year_ends
    cols = ["Sep 2020", "Sep 2021", "Dec 2022", "Dec 2023", "Dec 2024"]
    assert deepdive._by_year(cols, [1, 2, 3, 4, 5]) == [3, 4, 5]
    assert deepdive._by_year(["Dec 2011", "Dec 2012", "Dec 2024", "Dec 2025"], [1, 2, 3, 4])[-3:] == [None, 3, 4]
    assert deepdive._by_year(["Jan 2024", "Jan 2025", "Dec 2025"], [1, 2, 3]) == [1, 2, 3]          # a 52/53-week year
    assert company_tables._growth([100.0, 110.0, 150.0, 165.0], ["Sep 2020", "Sep 2021", "Dec 2022", "Dec 2023"]) == [None, 10.0, None, 10.0]
    assert year_ends.apart("Mar 2026", "Sep 2026") is False and year_ends.apart("2024", "2025")


def test_the_next_years_figure_under_a_years_name_gives_way_to_the_years_own():
    """Burlington's report of Mar 2025 tagged its year to Jan 2022 with the next year's net profit: 230.1 stood for 408.8, beside an EPS of 6.00."""
    rows = [year(2021, 408.839, filed="2022-03-28"), year(2021, 408.839, filed="2024-03-18"), year(2022, 230.123, filed="2024-03-18"), year(2021, 230.123, filed="2025-03-17"), year(2022, 230.123, filed="2025-03-17")]
    got = sec.flows(sec.drop_scale_slips(facts(NetIncomeLoss=rows)), sec.NET_INCOME, "annual")
    assert got == {"2021-12-31": 408.839e6, "2022-12-31": 230.123e6}
    # two years that really were the same stay (Southwest's 465 and 465), and so does a year stated again
    same = [year(2023, 465.0, filed="2024-02-06"), year(2023, 465.0, filed="2025-02-07"), year(2024, 465.0, filed="2025-02-07")]
    assert len(sec.flows(sec.drop_scale_slips(facts(NetIncomeLoss=same)), sec.NET_INCOME, "annual")) == 2


def test_the_years_before_another_companys_accounts_are_taken_over_are_left_out():
    """Lionsgate Studios' year to Mar 2024: 2,986 and -94 of the studio alone, then 2,450 and -1,103 of the group; -0.3 the year before stood in the same row."""
    sales = [year(2022, 3083.8, filed="2025-05-30"), year(2023, 2986.4, filed="2025-05-30"), year(2023, 2450.2, filed="2026-05-27"), year(2024, 2584.7, filed="2026-05-27")]
    profit = [year(2022, -0.3, filed="2025-05-30"), year(2023, -93.5, filed="2025-05-30"), year(2023, -1102.9, filed="2026-05-27"), year(2024, -362.0, filed="2026-05-27")]
    top = "RevenueFromContractWithCustomerExcludingAssessedTax"
    assert sec.new_basis(facts(**{top: sales}, NetIncomeLoss=profit), "USD") == "2023-12-31"
    # a business sold changes the sales alone
    assert sec.new_basis(facts(**{top: sales}, NetIncomeLoss=[*profit[:2], year(2023, -93.5, filed="2026-05-27"), profit[3]]), "USD") is None


def per(rows, unit):
    return {"units": {unit: rows}}


def a_report(net, each, shares=4.055738, **more):
    f = facts(NetIncomeLoss=[year(2025, net)], **{k: [year(2025, v)] for k, v in more.items()})
    f["us-gaap"]["EarningsPerShareDiluted"] = per([{**year(2025, 1), "val": each}], "USD/shares")
    f["us-gaap"]["WeightedAverageNumberOfDilutedSharesOutstanding"] = per([year(2025, shares)], "shares")
    return f


def told(f):
    f = sec.drop_scale_slips(f)
    return (sec.flows(f, ("NetIncomeLoss",), "annual").get("2025-12-31"), sec.flows(f, ("ProfitLoss",), "annual").get("2025-12-31"),
            sec.flows(f, sec.EPS, "annual", "USD/shares").get("2025-12-31"))


def test_a_loss_is_a_loss_in_the_profit_and_a_share():
    """The net profit, the shares and the figure a share of one report are one sum."""
    assert told(a_report(-25.411, -6.27, ProfitLoss=25.411)) == (-25.411e6, -25.411e6, -6.27)                     # CEL-SCI: the total without its minus
    assert told(a_report(-199.4, 1.95, 102.2))[2] == -1.95                                                        # Ivanhoe Electric: the loss a share without its
    assert told(a_report(22.938, -0.12, 195.69, OperatingIncomeLoss=-12.9))[0] == -22.938e6                       # a net loss without its
    assert told(a_report(4.2, -0.08, 49.0, NetIncomeLossAvailableToCommonStockholdersBasic=-3.8))[2] == -0.08     # preferred dividends turned it
    assert told(a_report(230.4, -1.36, 171.0, OperatingIncomeLoss=900.0))[:1] == (230.4e6,)                       # nothing says the profit is a loss


def test_a_figure_a_share_in_cents_or_a_count_of_shares_is_not_one():
    assert told(a_report(6.31, 38.0, 16.6))[2] == pytest.approx(0.38)                 # Ultralife
    assert told(a_report(205.14, 3.5, 58629.58))[2] == 3.5                            # Freedom's: the shares are the slip, a thousand times over
    assert told(a_report(-171.5, 1315578.0, 0.405394))[2] is None                     # Nu: a count of shares


def test_the_owners_loss_stands_where_the_loss_a_share_agrees():
    ni, total = {"2025-12-31": -25.4}, {"2025-12-31": 25.4}
    sec.owner_sign(ni, total, {}, {}, {"2025-12-31": -6.27})
    assert ni == {"2025-12-31": -25.4}
    sec.owner_sign(ni, total, {}, {}, {"2025-12-31": 6.27})
    assert ni == {"2025-12-31": 25.4}
