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


def last_quarter(y, val, filed):
    return dict(year(y, val, filed=filed), start=f"{y}-10-01", accn=filed)


def test_a_years_figure_on_a_quarters_dates_is_never_that_quarters():
    """L3Harris' report of Feb 2026 gives 21,865, all of 2025, for October to December, and no year; 2024's 21,325 stands there as the year and as its last quarter."""
    nine = [dict(quarter(f"{y}-01-01", f"{y}-09-30", v, f"{y}-11-01")) for y, v in ((2024, 15802), (2025, 16217))]
    each = [quarter(f"{y}-{a}", f"{y}-{b}", v, f"{y}-11-01") for y, vs in ((2024, (5211, 5299, 5292)), (2025, (5132, 5426, 5659)))
            for (a, b), v in zip((("01-01", "03-31"), ("04-01", "06-30"), ("07-01", "09-30")), vs)]
    wrong = [last_quarter(2024, 21325, "2026-02-12"), last_quarter(2025, 21865, "2026-02-12")]
    profit = [dict(year(y, v, filed="2026-02-12"), accn="2026-02-12") for y, v in ((2024, 1502), (2025, 1606))]
    f = sec.mend_spans(facts(NetIncomeLoss=profit, Revenues=nine + each + [dict(year(2024, 21325, filed="2026-02-12"), accn="2026-02-12"), *wrong]))
    assert sec.flows(f, ("Revenues",), "annual", "USD") == {"2024-12-31": 21325e6, "2025-12-31": 21865e6}
    got = sec.flows(f, ("Revenues",), "quarter", "USD")
    assert 21865e6 not in got.values() and 21325e6 not in got.values()
    # nothing in the report says what it is: neither the quarter's nor the year's
    f = sec.mend_spans(facts(NetIncomeLoss=profit, Revenues=nine + each + [wrong[1]]))
    assert "2025-12-31" not in sec.flows(f, ("Revenues",), "annual", "USD") and 21865e6 not in sec.flows(f, ("Revenues",), "quarter", "USD").values()
    # a quarter that truly grew (a merger, a new product) is its own
    f = facts(NetIncomeLoss=profit, Revenues=nine + each + [last_quarter(2025, 9900, "2026-02-12")])
    assert sec.mend_spans(f) == f


def test_a_quarters_figure_on_a_years_dates_is_never_that_years():
    each = [quarter(f"2025-{a}", f"2025-{b}", v, "2025-11-01") for (a, b), v in zip((("01-01", "03-31"), ("04-01", "06-30"), ("07-01", "09-30")), (100, 104, 108))]
    nine = [quarter("2025-01-01", "2025-09-30", 312, "2025-11-01")]
    f = sec.mend_spans(facts(Revenues=each + nine + [dict(year(2025, 111, filed="2026-02-12"), accn="2026-02-12"), last_quarter(2025, 111, "2026-02-12")]))
    assert "2025-12-31" not in sec.flows(f, ("Revenues",), "annual", "USD") and sec.flows(f, ("Revenues",), "quarter", "USD")["2025-12-31"] == 111e6


def test_a_banks_total_is_its_four_lines_where_they_made_it_three_years_running():
    """NatWest's 2025: no total by a name of the standard; its four lines came to the filed total in each of the three years before."""
    lines = {"NII": (11049, 11275, 11500, 12829), "fees": (2330, 2467, 2400, 2514), "trading": (794, 825, 900, 1112), "rest": (579, 136, 150, 186)}
    def read(totals):
        by = {sec.IFRS_NII: "NII", sec.IFRS_FEES: "fees", ("TradingIncomeExpense",): "trading", ("OtherOperatingIncomeExpense",): "rest"}
        return lambda names: dict(totals) if tuple(names) == ("RevenueAndOperatingIncome",) else \
            {f"{y}-12-31": float(v) for y, v in zip(range(2022, 2026), lines[by[tuple(names)]])} if tuple(names) in by else {}
    sums = {f"{y}-12-31": float(sum(v[i] for v in lines.values())) for i, y in enumerate((2022, 2023, 2024))}
    assert sec.ifrs_lender_total(read(sums))["2025-12-31"] == 16641
    assert sec.ifrs_lender_total(read({**sums, "2024-12-31": 15100.0}))["2025-12-31"] is None


def test_a_claim_paid_to_a_mine_makes_no_insurer_of_it():
    few = facts(Revenues=[year(2024, 85.9), year(2025, 82.6)], PremiumsEarnedNet=[year(2024, 0.2)])
    assert sec.financial_filer(few) is None and sec.financial_filer(few, {"sic": "6311"}) == "insurer"
    assert sec.financial_filer(facts(Revenues=[year(2025, 82.6)], PremiumsEarnedNet=[year(2025, 40)])) == "insurer"


def test_an_insurers_revenue_that_its_lines_add_up_to_stays_beside_a_larger_profit():
    """Kestrel's 2025: 34.049 of revenue, 46.7 of profit with a gain on the business it bought."""
    lines = dict(PremiumsEarnedNet=[year(2025, 12.673)], FeeIncome=[year(2025, 6.076)], GainLossOnInvestments=[year(2025, 6.957)])
    rev, ni = {"2025-12-31": 34.049e6}, {"2025-12-31": 46.725e6}
    assert sec.reconcile_financial(facts(Revenues=[year(2025, 34.049)], InvestmentIncomeNet=[year(2025, 8.343)], **lines), None, "USD", dict(rev), ni, "annual") == []
    assert sec.reconcile_financial(facts(Revenues=[year(2025, 34.049)], InvestmentIncomeNet=[year(2025, 5)], **lines), None, "USD", dict(rev), ni, "annual")


def test_which_of_two_profits_lost_its_minus_is_asked_of_the_other_lines():
    end = "2017-12-31"
    def own(v, t, minority=None, **lines):
        got = {end: float(v)}
        sec.owner_sign(got, {end: float(t)}, {end: minority} if minority is not None else {}, *({end: float(lines[k])} if k in lines else {} for k in ("pretax", "each", "operating")),
                       {end} if lines.get("ever") else set())
        return got.get(end)
    assert own(-63.4, 63.4, operating=-61.9) == -63.4 and own(-40.3, 40.08, 0.228) == -40.3          # Ocular Therapeutix's 2017, NioCorp's: losses, whatever the total's sign
    assert own(-9.85, 9.85, operating=9.87) == -9.85          # Tenax: its operations' line lacks the minus as the total does
    assert own(-842.5, 852.4, 9.96, pretax=1010) == pytest.approx(842.44)          # Santander Chile's year of a profit
    assert own(-7.6, 7.6, operating=5.3) is None          # its operations made a profit: nothing says which
    assert own(5.9, -5.9, each=0.86, operating=-18.4) == -5.9          # PolyPid's loss, filed without a minus in the profit and a share
    assert own(4.4, -4.4, each=0.0135, operating=10.1, ever=True) == 4.4          # SOS' profit
    assert own(26.5, -51.2, each=0.29, pretax=-45) == 26.5          # HIVE's under US GAAP, beside the loss of its older statements
    assert own(11.1, -11.1, each=0.54) is None          # Kintara's: nothing else filed to ask
    assert own(-53, 28.7, 81.7, operating=158.3) == -53          # Surgery Partners': the other owners' part is the gap


def test_an_older_years_line_filed_plus_in_a_newer_report_doesnt_make_the_loss_a_profit():
    """Forrester's report of 2022 gives its 2019 loss of 9.57 as 9.57 in one line of two, with 0.52 a share; its loss before tax has the minus."""
    at = lambda v: dict(year(2019, v, filed="2022-03-10"), accn="a")          # noqa: E731
    f = facts(NetIncomeLoss=[at(-9.57)], ProfitLoss=[at(9.57)], OperatingIncomeLoss=[at(1.075)], WeightedAverageNumberOfSharesOutstandingBasic=[], **{sec.PRETAX[0]: [at(-9.599)]})
    f["us-gaap"]["EarningsPerShareDiluted"] = {"units": {"USD/shares": [{**at(0), "val": 0.52}]}}
    f["us-gaap"]["WeightedAverageNumberOfDilutedSharesOutstanding"] = {"units": {"shares": [{**at(0), "val": 18492000}]}}
    assert [r["val"] for r in sec.mend_per_share(f)["us-gaap"]["NetIncomeLoss"]["units"]["USD"]] == [-9.57e6]


def test_the_two_figures_a_growth_was_worked_out_from_are_a_year_apart():
    """"Deferred revenue $69.6 bn, against $61.5 bn a year before" (Microsoft), a true line left out of the live page: the two are named by their place alone."""
    from app import adds_up as A
    cell = lambda ref, text, v, kind="amt": {"text": text, "ref": ref, "value": v, "kind": kind, "state": "ok"}          # noqa: E731
    now, was = cell("kpi:deferred_revenue_growth:part:0", "$69.6 bn", 69600.0), cell("kpi:deferred_revenue_growth:part:1", "$61.5 bn", 61500.0)

    def told(a, b, growth=13.17):
        line = [{"text": "Deferred revenue "}, a, {"text": ", against "}, b, {"text": " a year before"}]
        table = {"id": "t", "type": "table", "title": "", "payload": {"rows": [{"cells": {"v": cell("kpi:deferred_revenue_growth@Sep 2026", f"{growth}%", growth, "pct")}}]}}
        return [f.what for f in A.faults("company", {"header": {"symbol": "ME", "region": "US"},
                                                     "sections": [{"id": "q", "title": "Measures", "headline_spans": line, "blocks": [table]}]}) if "against" in f.what or "beside a growth" in f.what]
    assert told(now, was) == []
    assert told(was, now) and told(now, now)          # the wrong way round, and two readings of one date
    assert told(now, cell("kpi:rpo_growth:part:1", "$61.5 bn", 61500.0))          # another measure's
    assert "beside a growth" in told(now, was, 25.0)[0]          # not the two its growth stands on
    assert told(cell("st:revenue@Sep 2026", "$69.6 bn", 69600.0), cell("st:revenue@Sep 2026", "$61.5 bn", 61500.0))          # the same months


def test_the_standing_check_asks_about_a_blank_newest_year_and_a_years_sales_in_a_quarter():
    from app.standing_check import asked
    def page(years, quarters, **more):
        return {"pl": {"cols": [f"Dec {2026 - len(years) + i}" for i in range(len(years))], "rows": {"Sales": years, "Net Profit": [5.0] * len(years)}},
                "quarters": {"cols": [f"q{i}" for i in range(len(quarters))], "rows": {"Sales": quarters}}, **more}
    lhx = asked(page([19419, 21325, None], [5292, 5523, 5132, 5426, 5659, 21865, 5744, 5881]))
    assert lhx == ["no sales for Dec 2025, 21,325 the year before", "q5 sales 21,865 beside 5,659 and 5,744"]
    assert asked(page([19419, 21325, 21865], [5132, 5426, 5659, 5648, 5744, 5881])) == []
    assert asked(page([100, 210, 420], [60, 80, 110, 170, 250, 380])) == []          # real growth, each quarter on the last
    assert asked(page([167, None], [], no_revenue=["Dec 2025"])) == []          # it said it had none


def test_after_a_reverse_purchase_the_years_of_the_company_bought_are_not_its_own():
    """Katapult's report of Nov 2026 gives the nine months to Sep 2025 with the sales and the net profit of the business it combined with; its annual reports are of the old one."""
    def reports(sales, profit, annual=291.8):
        nine = lambda v, day: quarter("2025-01-01", "2025-09-30", v, day)          # noqa: E731
        return facts(Revenues=[nine(217.9, "2025-11-12"), year(2025, annual, filed="2026-03-11"), nine(sales, "2026-11-13")],
                     NetIncomeLoss=[nine(-18.5, "2025-11-12"), year(2025, 1.4, filed="2026-03-11"), nine(profit, "2026-11-13")])
    assert sec.other_accounts_since(reports(1311.9, 45.9), "USD") == "2026-11-13"
    assert sec.other_accounts_since(reports(108, -18.5), "USD") is None          # a business sold: the net profit is the same
    assert sec.other_accounts_since(reports(226, 45.9), "USD") is None          # a correction of the profit
    assert sec.other_accounts_since(reports(1311.9, 45.9, annual=1750), "USD") is None          # the annual report is the new company's (Republic Airways)
    with pytest.raises(sec.NoNumbers, match="Since its report of 13 Nov 2026"):
        sec.build({"entityName": "Katapult", "facts": reports(1311.9, 45.9)}, None, symbol="KPLT")


def test_a_bought_companys_years_on_the_calendar_of_today_dont_stand_before_the_buyers():
    """Keurig Green Mountain's year to Sep 2017 (4,269), in the reports after it bought Dr Pepper Snapple, beside Dr Pepper's own to Dec 2014 to 2017 (6,690)."""
    old = [year(y, v, filed="2018-02-14") for y, v in ((2015, 6282), (2016, 6440), (2017, 6690))]
    new = [dict(year(2017, 4269, filed="2020-02-27"), start="2016-09-25", end="2017-09-30"), *(year(y, v, filed="2021-02-25") for y, v in ((2018, 7442), (2019, 11120)))]
    rev = {r["end"]: r["val"] for r in old + new}
    sec.one_calendar(facts(Revenues=old + new), "USD", rev, [dict(rev)])
    assert sorted(rev) == ["2017-09-30", "2018-12-31", "2019-12-31"]


def test_a_nil_total_over_the_depreciation_the_same_report_gives_is_not_the_total():
    """Rime's report of Apr 2026 gives 2024 a total of 0, with 0.03 of depreciation and amortisation under two other names; operations sold do leave a nil."""
    new = dict(filed="2026-04-02")
    lines = {"DepreciationAndAmortization": [year(2024, 0, **new)], "Depreciation": [year(2024, 0.03, **new)], "AmortizationOfIntangibleAssets": [year(2024, 0.03, **new)]}
    assert sec.da_lines(facts(**lines))[0]["2024-12-31"][0] == pytest.approx(30_000)
    lines["AmortizationOfIntangibleAssets"] = [year(2024, 0.05, **new)]
    assert sec.da_lines(facts(**lines))[0]["2024-12-31"][0] == pytest.approx(80_000)
    del lines["Depreciation"], lines["AmortizationOfIntangibleAssets"]
    assert sec.da_lines(facts(**lines))[0]["2024-12-31"][0] == 0
