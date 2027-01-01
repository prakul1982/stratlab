"""Release 261: a quarter or twelve months worked out of a year and a part of it only where the company's reports state the two alike; the owners' profit;
the figures left out and what a page says of them. Every case is a filer's own figures, in millions."""
import pytest

from app.intel import sec, statings

NI, EPS = "NetIncomeLoss", "EarningsPerShareDiluted"
_no = 0


def run(start, end, *said, form=None):
    """What reports said of one run: (day filed, value in millions); a report's day is its number, so one day is one report."""
    year = 340 <= statings.days(start, end) <= 380
    return [{"start": start, "end": end, "val": v * 1e6, "filed": d, "form": form or ("10-K" if year else "10-Q"), "accn": d, "fp": "FY" if year else "Q"} for d, v in said]


def facts(**tags):
    return {"us-gaap": {c: {"units": {("USD/shares" if c.startswith("Earnings") else "USD"): rows}} for c, rows in tags.items()}}


def quarter(rows, concept=NI, given=False):
    return {e: round(v / 1e6, 1) for e, v in sec.quarterly(facts(**{concept: rows}), (concept,), as_given=given).items()}


def trailing(rows, concept=NI, given=False):
    return {e: round(v / 1e6, 1) for e, v in sec.trailing(facts(**{concept: rows}), (concept,), as_given=given).items()}


# ---------- the last quarter of a year ----------
def test_the_last_quarter_is_the_year_less_its_nine_months_when_both_stand_unchanged():
    rows = run("2024-01-01", "2024-09-30", ("2024-11-01", 750), ("2025-11-01", 750)) + run("2024-01-01", "2024-12-31", ("2025-02-01", 1000), ("2026-02-01", 1000))
    assert quarter(rows)["2024-12-31"] == 250


def test_a_year_stated_again_later_leaves_its_last_quarter_in_doubt():
    """Bank of America's Dec 2024: the year given again in 2026 on another accounting rule, its nine months never. The page had the one less the other."""
    rows = run("2024-01-01", "2024-09-30", ("2024-10-29", 20474), ("2025-10-31", 20474)) \
        + run("2024-01-01", "2024-12-31", ("2025-02-25", 27132), ("2026-02-25", 26980)) + run("2023-01-01", "2023-12-31", ("2024-02-20", 26515), ("2026-02-25", 26305))
    assert "2024-12-31" not in quarter(rows) and quarter(rows, given=True)["2024-12-31"] == 6506


def test_nine_months_stated_again_after_the_year_leave_it_in_doubt_too():
    """Kimberly-Clark's sales of Dec 2023, printed as $1,685 m for $4,970 m: the nine months given again without a business since sold, then the year."""
    rows = run("2023-01-01", "2023-09-30", ("2023-10-24", 15461), ("2024-10-22", 15461)) + run("2023-01-01", "2023-12-31", ("2024-02-08", 20431), ("2026-02-12", 17146))
    assert "2023-12-31" not in quarter(rows, "Revenues")
    # Eastman's Dec 2025: the nine months given anew with the next year's, the year not yet
    rows = run("2025-01-01", "2025-09-30", ("2025-11-04", 369), ("2026-10-30", 391)) + run("2025-01-01", "2025-12-31", ("2026-02-13", 474))
    assert "2025-12-31" not in quarter(rows)


def test_both_stated_again_in_the_same_way_are_alike():
    """The year stated again in the 10-K, and its nine months in the 10-Qs of the year after, by the same change."""
    rows = run("2024-01-01", "2024-09-30", ("2024-11-01", 900), ("2025-11-01", 720)) + run("2024-01-01", "2024-12-31", ("2025-02-01", 960)) \
        + run("2023-01-01", "2023-12-31", ("2024-02-01", 1000), ("2025-02-01", 800))
    assert quarter(rows)["2024-12-31"] == 240


def test_a_quarter_filed_on_its_own_that_is_what_the_two_leave_settles_it():
    """Lennox's Dec 2025: $142.5 m in the 10-K itself, the year's $805.8 m less the nine months given again a year later ($663.4 m)."""
    rows = run("2025-01-01", "2025-09-30", ("2025-10-22", 643.7), ("2026-10-28", 663.4)) + run("2025-01-01", "2025-12-31", ("2026-02-17", 805.8)) \
        + run("2025-10-01", "2025-12-31", ("2026-02-17", 142.5)) + run("2026-01-01", "2026-09-30", ("2026-10-28", 607.4))
    assert quarter(rows)["2025-12-31"] == 142.5 and trailing(rows) == {"2026-09-30": pytest.approx(749.8)}


def test_a_quarter_tagged_with_the_whole_years_figure_is_not_that_figure():
    """Tractor Supply's 10-K of Feb 2026 gives its year's $1,096.1 m as the last quarter's too: the twelve months were printed as $1,846 m for $977 m."""
    rows = run("2024-12-29", "2025-09-27", ("2025-10-23", 868.7)) + run("2024-12-29", "2025-12-27", ("2026-02-19", 1096.1)) \
        + run("2025-09-28", "2025-12-27", ("2026-02-19", 1096.1), form="10-K") + run("2025-12-28", "2026-09-26", ("2026-11-05", 749.9))
    assert quarter(rows)["2025-12-27"] == pytest.approx(227.4) and trailing(rows) == {"2026-09-26": pytest.approx(977.3)}


def test_a_quarter_at_odds_with_its_year_and_no_other_periods_figure_is_in_doubt():
    rows = run("2025-01-01", "2025-06-30", ("2025-08-01", 200)) + run("2025-01-01", "2025-09-30", ("2025-11-01", 300)) + run("2025-07-01", "2025-09-30", ("2025-11-01", 150))
    assert "2025-09-30" not in quarter(rows)
    # but not for rounding: Microsoft's amortization in hundreds of millions
    rows = run("2025-07-01", "2025-09-30", ("2025-10-29", 1400)) + run("2025-07-01", "2025-12-31", ("2026-01-28", 3000)) + run("2025-10-01", "2025-12-31", ("2026-01-28", 1500))
    assert quarter(rows)["2025-12-31"] == 1500


def test_four_quarters_that_do_not_come_to_their_year_lose_the_last():
    year, q = {"2024-12-31": 1000e6}, {"2024-03-31": 240e6, "2024-06-30": 240e6, "2024-09-30": 240e6}
    assert sec.quarters_in_doubt(year, {**q, "2024-12-31": 280e6}, {**q, "2024-12-31": 280e6}) == set()
    assert sec.quarters_in_doubt(year, {**q, "2024-12-31": 180e6}, {**q, "2024-12-31": 180e6}) == {"2024-12-31"}


# ---------- the last twelve months ----------
def test_twelve_months_are_the_year_less_its_first_months_plus_this_years():
    """NiSource's sales to Sep 2026, printed as $11,434 m: a quarter that was the whole year's. A slight restatement (eBay's nine months of 2025, by a little)
    is no reason to leave a year's figure out; one that matters is."""
    base = run("2025-01-01", "2025-12-31", ("2026-02-01", 11100)) + run("2026-01-01", "2026-09-30", ("2026-10-30", 9420))
    assert trailing(base + run("2025-01-01", "2025-09-30", ("2025-10-30", 8135), ("2026-10-30", 8135))) == {"2026-09-30": 12385}
    assert trailing(base + run("2025-01-01", "2025-09-30", ("2025-10-30", 8135), ("2026-10-30", 8185))) == {"2026-09-30": 12385}
    assert trailing(base + run("2025-01-01", "2025-09-30", ("2025-10-30", 8135), ("2026-10-30", 7000))) == {}


def test_a_filer_that_gives_its_quarters_alone_has_its_first_months_added_up():
    """SiteOne's net profit: three quarters each year, and never the nine months."""
    q = lambda a, b, day, v: run(a, b, (day, v))          # noqa: E731
    rows = run("2024-12-30", "2025-12-28", ("2026-02-19", 151.8)) + run("2025-12-29", "2026-09-27", ("2026-10-28", 176.6)) \
        + run("2024-12-30", "2025-03-30", ("2025-04-30", -27.3), ("2026-04-29", -27.3)) + run("2025-03-31", "2025-06-29", ("2025-07-30", 129.0), ("2026-07-29", 129.0)) \
        + run("2025-06-30", "2025-09-28", ("2025-10-29", 59.1), ("2026-10-28", 59.1))
    assert trailing(rows) == {"2026-09-27": pytest.approx(151.8 - 160.8 + 176.6)} and quarter(rows)["2025-12-28"] == pytest.approx(-9.0)


def test_the_twelve_months_shown_agree_with_the_quarters_or_with_what_was_stated_again():
    t = "2026-09-30"
    q = {"2025-12-31": 25.0, "2026-03-31": 25.0, "2026-06-30": 25.0, t: 25.0}
    q = {e: v * 1e6 for e, v in q.items()}
    assert sec.twelve_months({t: 100e6}, {t: 100e6}, q, t, False) == 100e6
    assert sec.twelve_months({t: 92e6}, {t: 92e6}, q, t, True) == 92e6           # the quarters as first given, the twelve months as stated since
    assert sec.twelve_months({t: 92e6}, {t: 92e6}, q, t, False) is None          # and with nothing stated again, no telling which is right
    assert sec.twelve_months({}, {t: 92e6}, q, t, False) is None


def test_earnings_a_share_over_twelve_months_follow_the_profit():
    e = lambda *a: [{**r, "val": r["val"] / 1e6} for r in run(*a)]          # noqa: E731
    rows = e("2025-01-01", "2025-12-31", ("2026-02-01", 4.1)) + e("2025-01-01", "2025-09-30", ("2025-11-01", 3.2)) + e("2026-01-01", "2026-09-30", ("2026-11-01", 4.7))
    assert sec.eps_ttm(facts(**{EPS: rows}), "USD", "2025-12-31", {"2025-12-31": 4.1}) == {"value": 5.6, "basis": "ttm", "end": "2026-09-30"}
    rows += e("2025-01-01", "2025-09-30", ("2026-11-01", 3.4))
    assert sec.eps_ttm(facts(**{EPS: rows}), "USD", "2025-12-31", {"2025-12-31": 4.1}) == {"value": 4.1, "basis": "year", "end": "2025-12-31"}


# ---------- the owners' profit ----------
def test_a_proxy_statements_net_income_is_not_the_income_statements():
    """Verizon's proxy gives its total net income as the shareholders': $17,608 m for the $17,174 m of its 10-K, and the last quarter $2,776 m for $2,342 m."""
    rows = run("2025-01-01", "2025-12-31", ("2026-02-13", 17174)) + run("2025-01-01", "2025-12-31", ("2026-04-06", 17608), form="DEF 14A") \
        + run("2025-01-01", "2025-09-30", ("2025-10-29", 14832))
    assert sec.flows(facts(**{NI: rows}), (NI,), "annual") == {"2025-12-31": 17174e6} and quarter(rows)["2025-12-31"] == 2342


def owners(**tags):
    names = {"total": "ProfitLoss", "own": NI, "common": "NetIncomeLossAvailableToCommonStockholdersBasic", "others": "NetIncomeLossAttributableToNoncontrollingInterest",
             "redeemable": "NetIncomeLossAttributableToRedeemableNoncontrollingInterest", "units": "NoncontrollingInterestInNetIncomeLossOperatingPartnershipsRedeemable",
             "preferred": "PreferredStockDividendsIncomeStatementImpact"}
    have = {names[k]: {"y": v} for k, v in tags.items()}
    return sec.owners_profit(lambda cs: next((have[c] for c in cs if c in have), {}))["y"]


def test_the_profit_is_the_owners_part_whichever_lines_give_it():
    assert owners(total=5307e6, common=4974e6, preferred=333e6) == 5307e6                       # Truist: all of it theirs, before preferred dividends
    assert owners(total=402e6, own=402e6, common=386e6, units=16e6) == 386e6                    # Equity LifeStyle: its total filed as its owners' too
    assert owners(total=819.17e6, common=811.65e6, others=7.52e6, preferred=7.52e6) == 811.65e6         # Eversource: a subsidiary's preferred shares, once
    assert owners(total=914e6, redeemable=383e6) == 531e6                                       # Hamilton: nothing else filed
    assert owners(total=925e6, common=759e6, preferred=60e6) == 759e6                           # Edison's 2021: whose the other $106 m is isn't filed
    assert owners(total=16.9e9, own=16.4e9, common=16.4e9) == 16.4e9


# ---------- what a page says ----------
def test_a_page_says_which_figures_it_leaves_out_and_why():
    f = facts(Revenues=run("2024-01-01", "2024-12-31", ("2025-02-01", 400)) + run("2025-01-01", "2025-12-31", ("2026-02-01", 440)) + run("2025-01-01", "2025-09-30", ("2025-11-01", 320))
              + run("2026-01-01", "2026-09-30", ("2026-11-01", 360)) + run("2026-07-01", "2026-09-30", ("2026-11-01", 120)),
              NetIncomeLoss=run("2024-01-01", "2024-12-31", ("2025-02-01", 40)) + run("2025-01-01", "2025-12-31", ("2026-02-01", 44))
              + run("2025-01-01", "2025-09-30", ("2025-11-01", 32), ("2026-11-01", 25)) + run("2026-01-01", "2026-09-30", ("2026-11-01", 36)) + run("2026-07-01", "2026-09-30", ("2026-11-01", 12)))
    p = sec.build({"facts": f}, {}, symbol="X")
    assert p["pl"]["cols"][-1] == "TTM" and p["pl"]["rows"]["Sales"][-1] == 480 and p["pl"]["rows"]["Net Profit"][-1] is None
    assert p["stated_apart"]["net profit"] == ["Dec 2025", "the last twelve months"] and "sales" not in p["stated_apart"]
    assert p["restated_note"].startswith("Not shown: net profit for the Dec 2025 quarter, the last twelve months.") and p["rev_rule"] == sec.PRINCIPAL_RULE == 4
    assert sec.stated_apart_note({"sales": [], "net profit": []}) == ""


def test_a_page_a_deck_and_the_filed_lines_read_the_same_quarters():
    from app.company_engine.figures import us_lines
    f = facts(Revenues=run("2025-01-01", "2025-12-31", ("2026-02-01", 440)) + run("2025-01-01", "2025-09-30", ("2025-11-01", 320)) + run("2026-01-01", "2026-03-31", ("2026-05-01", 120)),
              NetIncomeLoss=run("2025-01-01", "2025-12-31", ("2026-02-01", 44)) + run("2025-01-01", "2025-09-30", ("2025-11-01", 32), ("2026-11-01", 25))
              + run("2026-01-01", "2026-03-31", ("2026-05-01", 12)))
    docs = us_lines.docs_from(f)
    assert docs["2025-12-31"]["q"] == {"revenue": 120.0} and docs["2026-03-31"]["q"] == {"revenue": 120.0, "net_income": 12.0}
