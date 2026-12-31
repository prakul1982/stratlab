"""Release 260, found by setting 300 US companies' pages against the income statements they filed. Every case is a filer's own figures, in millions."""
import pytest

from app.company_engine.figures import us_long
from app.intel import sec

CONTRACTS, PBT, PARENT = "RevenueFromContractWithCustomerExcludingAssessedTax", sec.PRETAX[0], "IncomeLossAttributableToParent"
EPS, SHARES, BASIC = "EarningsPerShareDiluted", *sec.SHARES_BEHIND


def said(start, end, *reports, form=None):
    """What reports said of one period: (day filed, value, form)."""
    year = end[:4] == start[:4] and start.endswith("01-01") and end.endswith("12-31")
    return [{"start": start, "end": end, "val": r[1], "filed": r[0], "accn": r[0], "form": r[2] if len(r) > 2 else "10-K" if year else "10-Q", "fp": "FY" if year else "Q"}
            for r in reports]


def y(v, year=2025, day="2026-02-20", form="10-K"):
    return said(f"{year}-01-01", f"{year}-12-31", (day, v, form))


def facts(**tags):
    unit = lambda c: "USD/shares" if c.startswith("Earnings") else "shares" if c.startswith("Weighted") else "USD"     # noqa: E731
    return {"us-gaap": {c: {"units": {unit(c): [{**r, "val": r["val"] * (1 if unit(c) == "USD/shares" else 1e6)} for r in rows]}} for c, rows in tags.items()}}


def annual(f, end="2025-12-31"):
    v = sec.revenue(f, "annual").get(end)
    return v and round(v / 1e6, 2)


def owners(f, kind="annual"):
    return {e: round(v / 1e6, 2) for e, v in sec.owners_profit(sec.reader(f, kind)).items()}


def years(f):
    return {e[:4]: round(v, 3) for e, v in sec.loss_per_share(f, "USD/shares", sec.flows(f, sec.EPS, "annual", "USD/shares")).items()}


def page(f):
    return sec.build({"facts": f}, {}, symbol="X")


# ---------- sales ----------
def test_a_total_that_the_profit_before_tax_and_its_other_gains_come_to_is_the_statements():
    """Ares' 2025, printed as $4,756 m, the "Revenues" of its segments: $1,286.9 m before tax, less $394.2 m of other income, plus $4,708.8 m of costs is $5,601.5 m."""
    assert annual(facts(Revenues=y(4755.618), **{CONTRACTS: y(5601.482), PBT: y(1286.893)}, OperatingExpenses=y(4708.766), NonoperatingIncomeExpense=y(394.177))) == 5601.48


def test_a_total_only_in_rounder_numbers_is_a_sentence_of_the_notes():
    """X4 Pharmaceuticals' "$2.8 million" beside the $2.879 m of its statement."""
    assert annual(facts(Revenues=y(2.8), **{CONTRACTS: y(2.879)})) == 2.88
    # one round by chance among others that are not is a total like any
    assert annual(facts(Revenues=y(2.8) + y(2.417, 2024), **{CONTRACTS: y(2.879)})) == 2.8


def test_a_total_like_the_years_beside_it_is_no_slip_of_a_thousand():
    """Zedge's $31.6 m of the year to Jul 2026 was printed as $0.03 m, for a cost line of $17,000 beside it."""
    assert annual(facts(Revenues=y(31.626) + y(29.4, 2024), CostOfRevenue=y(.017))) == 31.63
    assert annual(facts(Revenues=y(31.626), CostOfRevenue=y(.017))) == .03


def test_a_lenders_line_after_its_losses_too_is_not_its_revenue():
    """Atlanticus' 2025, printed as $557 m for $1,968 m, beside quarters before the interest."""
    lines = dict(Revenues=y(1968.4), InterestAndDividendIncomeOperating=y(1968.4), InterestExpense=y(301.9), NoninterestIncome=y(.02))
    assert annual(facts(RevenuesNetOfInterestExpense=y(557.2), **lines)) == 1968.4
    assert annual(facts(RevenuesNetOfInterestExpense=y(1666.5), **lines)) == 1666.5          # net of the interest alone, as every bank's


# ---------- the owners' profit ----------
def test_the_pay_table_of_an_amended_report_is_not_the_accounts():
    """Newmark's 2021: $978 m in the 10-K/As that only add the directors' pay, $751 m on its income statement."""
    f = facts(NetIncomeLoss=y(750.728, day="2026-03-01") + y(978.134, day="2027-04-26", form="10-K/A"), StockholdersEquity=y(900, day="2026-03-01"))
    assert owners(f) == {"2025-12-31": 750.73}
    # an amended report with its accounts in it is the newer word
    f["us-gaap"]["StockholdersEquity"]["units"]["USD"] += y(9e8, day="2027-04-26", form="10-K/A")
    assert owners(f) == {"2025-12-31": 978.13}


def test_a_profit_corrected_since_in_the_total_alone():
    """Quest Patent's 2023: $3.65 m under both names, then $2.28 m, given as the total only."""
    total = y(3.65, 2023, "2024-03-28") + y(2.278, 2023, "2025-03-28")
    assert owners(facts(NetIncomeLoss=y(3.65, 2023, "2024-03-28"), ProfitLoss=total)) == {"2023-12-31": 2.28}
    # ...but where other owners have a part of it, the total says nothing of the shareholders'
    other = y(.4, 2023, "2025-03-28")
    assert owners(facts(NetIncomeLoss=y(3.65, 2023, "2024-03-28"), ProfitLoss=total, NetIncomeLossAttributableToNoncontrollingInterest=other)) == {"2023-12-31": 3.65}


def test_a_second_line_for_the_shareholders_part_speaks_where_it_is_always_the_same_figure():
    q = ("2025-10-01", "2025-12-31")
    f = facts(**{PARENT: said(*q, ("2026-02-12", -.221)) + said("2025-07-01", "2025-09-30", ("2025-11-12", -.092))},
              NetIncomeLoss=said("2025-07-01", "2025-09-30", ("2025-11-12", -.092)), ProfitLoss=said(*q, ("2026-02-12", .221)))
    ni = sec._results(f, {}, "USD", False, "quarter").rows[1]
    assert ni["2025-12-31"] == -.221e6                 # Right on Brands: its total is filed without the minus sign
    # Flex gives a profit before its amortisation under that name: another figure
    f = facts(**{PARENT: said(*q, ("2026-02-12", 246)) + said("2025-07-01", "2025-09-30", ("2025-11-12", 262))},
              NetIncomeLoss=said("2025-07-01", "2025-09-30", ("2025-11-12", 199)) + said(*q, ("2026-01-28", 192)))
    assert owners(f, "quarter") == {"2025-09-30": 199, "2025-12-31": 192}


ANDERSEN = dict(Revenues=y(838.7) + said("2025-01-01", "2025-09-30", ("2026-11-12", 668)) + said("2026-01-01", "2026-09-30", ("2026-11-12", 796))
                + said("2025-07-01", "2025-09-30", ("2026-11-12", 284)) + said("2026-07-01", "2026-09-30", ("2026-11-12", 337)),
                NetIncomeLoss=y(-2.324) + said("2026-01-01", "2026-09-30", ("2026-11-12", -9.495)) + said("2026-07-01", "2026-09-30", ("2026-11-12", -8.981)),
                ProfitLoss=y(-130.169) + said("2025-01-01", "2025-09-30", ("2026-11-12", 65.704)) + said("2025-07-01", "2025-09-30", ("2026-11-12", 111.111))
                + said("2026-01-01", "2026-09-30", ("2026-11-12", 75.612)) + said("2026-07-01", "2026-09-30", ("2026-11-12", 67.968)))


def test_the_whole_firms_profit_is_not_its_shareholders():
    """Andersen Group's page: a year's loss of $2.3 m, its shareholders', beside twelve months of -$120 m and quarters of +$111 m, the firm's."""
    p = page(facts(**ANDERSEN))
    assert p["pl"]["cols"][-1] == "TTM" and p["pl"]["rows"]["Net Profit"] == [-2.32, None] and p["pl"]["rows"]["Sales"][-1] == 966.7
    assert dict(zip(p["quarters"]["cols"], p["quarters"]["rows"]["Net Profit"]))["Sep 2025"] is None
    assert "Sep 2025" in p["stated_apart"]["net profit"] and p["quarters"]["rows"]["Net Profit"][-1] == -8.98


# ---------- earnings a share ----------
def test_a_corrected_loss_is_not_a_split_when_the_share_count_stands():
    """Atlantic American's 2024: -$0.23 a share, then -$0.09, on 20.4 m shares both times. 2023's -$0.03 was printed as -$0.012."""
    eps = y(-.03, 2023, "2024-04-01") + y(-.03, 2023, "2025-03-25") + y(-.23, 2024, "2025-03-25") + y(-.09, 2024, "2026-10-16") + y(.28, 2025, "2026-10-16")
    n = y(20.404, 2023, "2024-04-01") + y(20.404, 2023, "2025-03-25") + y(20.4, 2024, "2025-03-25") + y(20.4, 2024, "2026-10-16")
    assert years(facts(**{EPS: eps, SHARES: n})) == {"2023": -.03, "2024": -.09, "2025": .28}


@pytest.mark.parametrize("counts, was", [
    # CIMG's 1-for-20: -$0.41 of 2024 given again as -$8.61 (21 times) over a twentieth of the shares
    ({SHARES: [(20.0, 1.0)]}, -239.0),
    # the basic and the diluted counts of one report are two lines, never one restated (Apple's 4-for-1 read as 3.96)
    ({SHARES: [(20.0, 1.0)], BASIC: [(19.8, .99)]}, -239.0)])
def test_the_share_counts_say_what_the_split_was(counts, was):
    eps = y(-11.95, 2023, "2024-12-20") + y(-.41, 2024, "2024-12-20") + y(-8.61, 2024, "2025-12-20")
    n = {c: y(a, 2024, "2024-12-20") + y(b, 2024, "2025-12-20") for c, ((a, b),) in counts.items()}
    assert years(facts(**{EPS: eps}, **n))["2023"] == was


def test_an_odd_split_is_read_off_the_exact_share_counts():
    """Ocean Power's 1-for-6.6 of Dec 2026, not 1-for-6.67."""
    assert sec._split_of(5.765639 / .873582, sec.COUNT_FIT) == pytest.approx(6.6) and sec._split_of(24.975, sec.COUNT_FIT) == 25


def test_a_loss_a_share_is_the_newest_reports_even_when_it_names_no_diluted_one():
    f = facts(**{EPS: y(-.17, 2023, "2024-04-01"), "EarningsPerShareBasic": y(-.17, 2023, "2024-04-01") + y(-.09, 2023, "2025-04-01")})
    assert years(f) == {"2023": -.09}


def test_a_last_quarter_a_share_is_over_its_own_share_count():
    """X4 Pharmaceuticals: a loss of $1.87 a share for 2025 less $2.87 for nine months made a profit of $1.00 a share, and earnings of $0.55 for the twelve
    months in which it lost $80 m: its share count had grown six times."""
    nine, last = ("2025-01-01", "2025-09-30"), "2026-11-04"
    f = facts(**{EPS: y(-1.87) + said(*nine, ("2025-11-05", -2.87), (last, -2.87)) + said("2025-07-01", "2025-09-30", (last, -.69))
                 + said("2026-01-01", "2026-03-31", ("2026-05-06", -.16)) + said("2026-04-01", "2026-06-30", ("2026-08-06", -.13))
                 + said("2026-07-01", "2026-09-30", (last, -.16)) + said("2026-01-01", "2026-09-30", (last, -.45)),
                 SHARES: y(42.293) + said(*nine, ("2025-11-05", 19.243), (last, 19.243)) + said("2026-01-01", "2026-09-30", (last, 126.33))})
    assert sec.quarterly(f, (EPS,), "USD/shares")["2025-12-31"] == pytest.approx(-.21, abs=.01)
    assert sec.eps_ttm(f, "USD", "2025-12-31", {"2025-12-31": -1.87})["value"] == pytest.approx(-.66, abs=.01)


def test_four_quarters_that_stop_at_the_year_are_the_years_figure():
    """Cardlytics gives no total a share since its 10-K: its -$1.95 is the year's, not the last twelve months'."""
    q = [said(f"2025-{a:02d}-01", f"2025-{b}", ("2026-02-20", -.5)) for a, b in ((1, "03-31"), (4, "06-30"), (7, "09-30"), (10, "12-31"))]
    f = facts(**{EPS: sum(q, y(-1.95))})
    of = {"2025-12-31": -1.95}
    assert sec.eps_ttm(f, "USD", "2025-12-31", of)["basis"] == "ttm" and sec.eps_ttm(f, "USD", "2025-12-31", of, "2026-09-30")["basis"] == "year"


def test_a_split_already_in_the_years_figures_is_not_taken_again():
    """The years' earnings a share are put on the count of the quarterly report that shows a split; the price history lists the same split."""
    split = [{"date": "2026-04-06", "numerator": 25, "denominator": 1}]
    assert us_long.split_factor({"annual_filed": "2026-02-18"}, split) == 25
    assert us_long.split_factor({"annual_filed": "2026-02-18", "eps_counts_to": "2026-04-28"}, split) == 1


# ---------- the last word: two totals ----------
def test_two_totals_with_nothing_to_choose_between_them_are_left_out_and_said():
    """A figure that is not the total filed for the same period, with no sum of the statement, excise duty or interest to say why, is not shown."""
    f = facts(Revenues=y(80.0) + y(70.0, 2024), **{CONTRACTS: y(100.0, day="2026-11-04") + y(70.0, 2024)}, NetIncomeLoss=y(9.0) + y(8.0, 2024))
    two = set()
    got = sec.revenue(f, "annual", "USD", two)
    assert set(got) == {"2024-12-31"} and two == {"2025-12-31"}
    p = page(f)
    assert p["pl"]["rows"]["Sales"] == [70.0, None] and p["pl"]["rows"]["Net Profit"] == [8.0, 9.0] and p["sales_two_ways"] == ["Dec 2025"]
    assert "Dec 2025: the reports give two different totals" in p["sales_note"]


@pytest.mark.parametrize("more, want", [
    (dict(ExciseAndSalesTaxes=20.0), 80.0),                                      # the difference is the excise duty: the total net of it, as before
    (dict(CostsAndExpenses=88.0, OperatingIncomeLoss=12.0), 100.0),              # the statement's own sum is the larger one
    (dict(CostsAndExpenses=68.0, OperatingIncomeLoss=12.0), 80.0)])
def test_a_difference_the_statement_explains_is_no_doubt(more, want):
    f = facts(Revenues=y(80.0), **{CONTRACTS: y(100.0)}, **{c: y(v) for c, v in more.items()})
    assert annual(f) == want


def test_a_total_given_again_without_the_shareholders_part_leaves_the_period_in_doubt():
    """LifeMD's spring of 2026: -$8.87 m, its shareholders', then a total of -$8.49 m; in other periods the two are different figures."""
    q = ("2026-01-01", "2026-03-31")
    f = facts(NetIncomeLoss=y(14.354) + said(*q, ("2026-05-06", -8.873)), ProfitLoss=y(15.62) + said(*q, ("2026-05-06", -8.873), ("2026-11-12", -8.493)))
    f["us-gaap"]["Revenues"] = facts(Revenues=y(194.0) + said(*q, ("2026-05-06", 50.0)))["us-gaap"]["Revenues"]
    assert page(f)["quarters"]["rows"]["Net Profit"] == [None] and "Mar 2026" in page(f)["stated_apart"]["net profit"]
    # the same figure in rounder numbers is none either (Brown & Brown's $293 m of Mar 2024, once $294 m)
    f = facts(NetIncomeLoss=y(993.0) + said(*q, ("2026-05-06", 293.0)), ProfitLoss=y(1002.0) + said(*q, ("2026-05-06", 293.0), ("2026-11-12", 294.0)))
    assert sec._results(f, {}, "USD", False, "quarter").rows[1]["2026-03-31"] == 293e6
    # the same total as stood beside the newest of the shareholders' is no correction (Versus Systems)
    f = facts(NetIncomeLoss=y(-4.0) + said(*q, ("2026-05-06", -1.5), ("2026-11-12", -1.328)), ProfitLoss=y(-4.5) + said(*q, ("2026-05-06", -1.5), ("2026-11-12", -1.5), ("2026-11-14", -1.5)))
    assert sec._results(f, {}, "USD", False, "quarter").rows[1]["2026-03-31"] == -1.328e6


def test_of_two_starts_a_day_apart_the_newer_report_speaks():
    """Hyperliquid Strategies' quarter to Sep 2025: -$13.4 m, not the -$1.2 m its shell filed for a run that began a day later."""
    f = facts(NetIncomeLoss=said("2025-07-01", "2025-09-30", ("2026-11-05", -13.399)) + said("2025-07-02", "2025-09-30", ("2025-12-08", -1.213)))
    assert owners(f, "quarter") == {"2025-09-30": -13.4}


def test_the_years_of_the_company_whose_registration_was_taken_over_are_not_its_own():
    """Johnson Controls' year to Sep 2015: $1,563 m; the $551 m of five days before is Tyco's."""
    old, new = said("2014-09-27", "2015-09-25", ("2015-11-13", 551.0, "10-K")), said("2014-10-01", "2015-09-30", ("2017-11-21", 1563.0, "10-K"))
    f = facts(NetIncomeLoss=old + new + said("2015-10-01", "2016-09-30", ("2017-11-21", -868.0, "10-K")), Revenues=said("2014-09-27", "2015-09-25", ("2015-11-13", 9902.0, "10-K"))
              + said("2014-10-01", "2015-09-30", ("2017-11-21", 17100.0, "10-K")) + said("2015-10-01", "2016-09-30", ("2017-11-21", 20837.0, "10-K")))
    p = page(f)
    assert p["pl"]["cols"] == ["Sep 2015", "Sep 2016"] and p["pl"]["rows"]["Net Profit"] == [1563.0, -868.0] and p["pl"]["rows"]["Sales"] == [17100.0, 20837.0]


def test_a_total_the_filer_gave_up_is_not_beside_the_years_sales():
    """Intelligent Bio Solutions' $0.90 m of Mar 2025 was its sales and its grants; its newer reports, and the year, give the sales alone, $0.73 m."""
    q = ("2025-01-01", "2025-03-31")
    c = said(*q, ("2025-05-13", 0.728867), ("2026-05-13", 0.728867)) + said("2024-07-01", "2025-06-30", ("2025-08-15", 3.05, "10-K"))
    f = facts(RevenueFromContractWithCustomerExcludingAssessedTax=c, Revenues=said(*q, ("2025-05-13", 0.902138)))
    two: set = set()
    assert "2025-03-31" not in sec.revenue(f, "quarter", "USD", two=two) and two == {"2025-03-31"}
    g = facts(RevenueFromContractWithCustomerExcludingAssessedTax=c, Revenues=said(*q, ("2025-05-13", 0.902138), ("2026-05-13", 0.902138)))
    assert sec.revenue(g, "quarter", "USD")["2025-03-31"] == 0.902138e6          # still its total a year on


def test_a_gain_a_share_beside_a_basic_loss_is_a_slip():
    q = ("2024-07-01", "2024-09-30")
    f = facts(NetIncomeLoss=said(*q, ("2024-11-14", -9.63)) + y(-5.0), Revenues=said(*q, ("2024-11-14", 3.0)) + y(9.0))
    eps = lambda v: {"units": {"USD/shares": [{**x, "val": v} for x in said(*q, ("2024-11-14", 1.0))]}}          # noqa: E731
    f["us-gaap"] |= {"EarningsPerShareBasic": eps(-0.71), "EarningsPerShareDiluted": eps(0.7)}
    assert not page(f)["eps_q"]
    f["us-gaap"]["EarningsPerShareDiluted"] = eps(-0.71)
    assert list(page(f)["eps_q"].values()) == [-0.71]
