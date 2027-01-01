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


# ---------- the shares a market value counts ----------
def cover(rows, more=()):
    """A report's instance: its cover page's counts [(class, value)], and its balance sheet's lines."""
    ctx, out = {}, []
    for i, (concept, member, v) in enumerate([("EntityCommonStockSharesOutstanding", m, v) for m, v in rows] + list(more)):
        ctx[f"c{i}"] = {"start": None, "end": "2026-10-26" if i < len(rows) else "2026-09-30", "dims": {"StatementClassOfStockAxis": m} if (m := member) else {}}
        out.append(("x", concept, f"c{i}", "shares", str(v * 1e6)))
    return sec.cover_shares({"contexts": ctx, "facts": out})


OURS = {"year_end": "2025-12-31", "shares": 884e6, "shares_at": "2026-09-30", "shares_from": None}


def test_every_class_on_the_newest_cover_page_is_the_count_also_where_it_is_the_smaller():
    """Mastercard's 871.2 million for a diluted average of 884; Newmark's 179.5 for 253.5 with its partners' units."""
    got = sec.of_every_class(OURS, cover([("CommonClassAMember", 865), ("CommonClassBMember", 6)]))
    assert (got["shares"], got["shares_from"], got["shares_at"]) == (871e6, "cover", "2026-10-26")
    assert sec.of_every_class(OURS, cover([("CommonClassAMember", 700)])) == OURS                     # one class alone: the accounts may count another
    assert sec.of_every_class(OURS, None) == OURS


def test_a_total_given_beside_its_classes_is_not_added_to_them():
    assert cover([("", 176), ("CommonClassAMember", 104), ("CommonClassBMember", 72)])["value"] == 176e6             # 111 Inc.
    assert cover([("CommonStockMember", 154), ("FullyDilutedSharesMember", 162), ("ExchangeableUnitsMember", 8)])["value"] == 154e6          # BlackRock
    assert cover([("", 268), ("SpecialVotingSharesMember", 155)])["value"] == 268e6                     # Zegna


def test_two_classes_that_are_one_shares_two_votes_count_once():
    """Petco: 250 Class A, and 38 each of Class B-1 and B-2."""
    got = sec.of_every_class({**OURS, "shares": 290e6}, cover([("CommonClassAMember", 250), ("B1Member", 38), ("B2Member", 38)]))
    assert got["shares"] == 288e6


def test_shares_the_company_holds_itself_are_not_counted():
    """Accenture's cover page counts the shares issued: 671, of which 81 are its own."""
    held = [("CommonStockSharesIssued", "CommonClassAMember", 671), ("TreasuryStockCommonShares", "CommonClassAMember", 81)]
    assert cover([("CommonClassAMember", 671), ("CommonClassXMember", 0.3)], held)["value"] == pytest.approx(590.3e6)
    assert cover([("CommonClassAMember", 592), ("CommonClassXMember", 0.3)], held)["value"] == pytest.approx(592.3e6)          # counted without them already


def test_two_counts_that_cannot_be_of_the_same_shares_leave_the_market_value_out():
    """Ostin: 149.8 million on its cover page, an average of 2.3 million in its accounts, split back 25 to 1."""
    got = sec.of_every_class({**OURS, "shares": 2.3e6}, cover([("CommonClassAMember", 149), ("CommonClassBMember", 0.7)]))
    assert got["shares"] == 2.3e6 and got["shares_apart"]


def test_a_cost_under_what_is_left_of_it_after_the_interest_received_is_a_part_of_it():
    """Quest Patent's 2022: 0.08 of interest on one loan in a note, its own line "interest expense" 0.413."""
    f = facts(InterestExpense=[year(2022, 0.08)], InterestIncomeExpenseNet=[year(2022, -0.413)])
    assert sec.interest_cost(f, "annual") == {"2022-12-31": pytest.approx(0.413e6)}
    f = facts(InterestExpense=[year(2022, 227)], InterestIncomeExpenseNet=[year(2022, -77)])          # Linde: what it paid, and what was left of it
    assert sec.interest_cost(f, "annual") == {"2022-12-31": 227e6}
    f = facts(InterestExpense=[year(2022, 0.3)], InterestIncomeExpenseNet=[year(2022, 75)])           # Shopify: more received than paid
    assert sec.interest_cost(f, "annual") == {"2022-12-31": pytest.approx(0.3e6)}


def test_the_quarters_capital_spending_is_of_the_lines_of_its_year():
    """EOG: its wells and its other property, in the quarters too; where a quarter lacks one of the two it is left out."""
    f = facts(**{WELL_LAND: [year(2025, 6115), so_far(2025, 4300)], OTHER: [year(2025, 479), so_far(2025, 300)]})
    held = {WELL_LAND: {"2026-03-31": 1400.0, "2026-06-30": 1500.0}, OTHER: {"2026-03-31": 100.0}}
    assert us_cash.quarterly_spending(f, lambda cs: next((held[c] for c in cs if c in held), {})) == {"2026-03-31": 1500.0}


def test_a_us_companys_kept_statements_are_read_again_and_an_indian_ones_are_not():
    from app.company_engine.figures import keep
    assert not keep.current({"region": "US", "reader": 4}) and keep.current({"region": "US", "reader": 5}) and keep.current({"region": "IN", "reader": 4})


def test_a_total_that_is_the_sum_of_the_two_lines_filed_holds_both():
    """VTEX's 2025, a yearly filer: 3.26, of 1.10 and 2.16; Alibaba's 34,963 beside 10,051 of amortisation says nothing of what it holds."""
    whole, part, amort = "DepreciationDepletionAndAmortization", "DepreciationAndAmortization", "AmortizationOfIntangibleAssets"
    three = lambda v: [year(2025, v, f"{y}-02-10") for y in (2026, 2027, 2028)]                            # noqa: E731
    assert sec.da_lines(facts(**{whole: three(3.26), part: three(1.10), amort: three(2.16)}))[0]["2025-12-31"][0] == pytest.approx(3.26e6)
    made, why, _ = sec.da_lines(facts(**{whole: three(34963), amort: three(10051)}))
    assert not made and "doesn't say whether it holds" in why["2025-12-31"]


def test_an_older_reports_line_stays_where_the_newest_gives_only_what_was_bought():
    """Asbury's 2023: 142.3 of capital spending, and the real estate it bought (none), which alone is in the two reports since."""
    bought = "PaymentsToAcquireRealEstate"
    assert spent(**{PRODUCTIVE: [year(2023, 142.3)], bought: [year(2023, 0.0), year(2023, 0.0, "2025-02-03")]}) == {"2023-12-31": 142.3}
    assert spent(**{PPE: [year(2022, 2696.9)], OTHER: [year(2022, 2314.9), year(2022, 2314.9, "2025-02-03")]}) == {"2022-12-31": 2314.9}          # WEC Energy's newest


def test_a_line_given_by_the_year_alone_and_larger_than_the_rest_is_not_dropped():
    assert spent(**{OTHER: [year(2025, 2277)], "PaymentsToAcquireOtherProductiveAssets": [year(2025, 206), so_far(2025, 150)]}) == {"2025-12-31": 2277}


def test_of_two_lines_of_interest_the_one_that_can_hold_what_is_left_is_read():
    """Ashland's 2026: 4 of "interest and debt expense" in a note, 61 of interest on its debt, 40 left after what it received."""
    f = facts(InterestAndDebtExpense=[year(2026, 4)], InterestExpenseDebt=[year(2026, 61)], InterestIncomeExpenseNet=[year(2026, -40)])
    assert sec.interest_cost(f, "annual") == {"2026-12-31": 61e6}


def test_a_total_under_a_name_of_its_own_is_not_added_to_its_classes():
    """KE Holdings' market value counted its ordinary shares twice: all of them, and each of the two classes."""
    assert cover([("OrdinarySharesMember", 3373), ("CommonClassAMember", 3233), ("CommonClassBMember", 140)])["value"] == 3373e6
    assert cover([("CommonClassAMember", 87), ("CommonClassCMember", 8), ("CommonClassDMember", 60)])["value"] == 155e6


def test_a_class_with_votes_and_no_share_of_the_profit_is_not_counted():
    """DraftKings: 498 million Class A, all its accounts count, and 393 million Class B that own nothing; Carvana's Class B stand for the units others hold."""
    cs = cover([("CommonClassAMember", 498), ("CommonClassBMember", 393)])
    ours = {**OURS, "shares": 495.8e6}
    votes = {**ours, "outside_owners": False, "profit_shares": [463e6, 483e6]}
    assert sec.of_every_class(votes, cs)["shares"] == 498e6
    for other in ({"profit_shares": []}, {"profit_shares": [891e6, 890e6]}, {"profit_shares": [150e6, 496e6]}, {"outside_owners": True}):          # (a class that earns; an unknown)
        assert sec.of_every_class({**votes, **other}, cs)["shares"] == 891e6
    assert sec.of_every_class({**ours, "outside_owners": True}, cs)["shares"] == 891e6


def test_a_count_typed_in_thousands_and_one_of_before_the_listing():
    cs = {"value": 1_071_859e6, "end": "2026-09-30", "classes": 2, "each": [1.0, 2.0]}
    assert sec.of_every_class({**OURS, "shares": 1109e6}, cs)["shares"] == pytest.approx(1071.859e6)          # JBS
    assert sec.of_every_class({**OURS, "shares": 1000.0}, {**cs, "value": 385.7e6})["shares"] == 385.7e6       # Galaxy Digital


def test_a_smaller_count_of_one_class_needs_the_reports_own_average():
    """Ferrari: 177.3 million ordinary shares on the cover, 178.1 on average, 242.4 in its accounts with the special voting shares."""
    cs = {"value": 177.3e6, "end": "2026-09-30", "classes": 1}
    assert sec.of_every_class({**OURS, "shares": 242.4e6}, {**cs, "avg": 178.1e6})["shares"] == 177.3e6
    assert sec.of_every_class({**OURS, "shares": 242.4e6}, cs)["shares"] == 242.4e6


def test_a_lenders_whole_interest_is_read_before_its_notes_own():
    """Hercules Capital's 2023: 77.5 as interest expense in that year's report, as operating interest since, beside 67.6 on its notes alone."""
    f = facts(InterestExpenseDebt=[year(2023, 67.6), year(2025, 92)], InterestExpenseOperating=[year(2023, 77.5), year(2025, 103)])
    assert sec.interest_cost(f, "annual") == {"2023-12-31": 77.5e6, "2025-12-31": 103e6}
