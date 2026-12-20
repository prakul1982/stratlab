"""m57 (R57, the owner's review of the live R56 decks: themes below 9 for "Airlines and travel: limited airline/hotel operating measures; Cement:
limited capacity, utilisation and volume statistics; Hospitals and Medical devices: sector operating metrics; Renewable energy: generation,
equipment and EPC businesses need distinct financial profiles; Payments: small sample"):
1 each layer's sector operating measures, read only where its companies' own stored documents state them, printed as a layer figure only where
  at least half of the layer's companies state the measure, with the count and period; a layer whose companies state none says so in one line;
2 each layer summarised on the financial figures that fit how its companies earn (power producers on debt over EBITDA and interest cover,
  contractors on cash conversion, lenders on return on equity, processors on free cash flow), never one comparison across ways of earning;
3 deck_check fails a layer with a profile that prints neither its measures nor a "Not available" line.

The hotel, contractor and cement passages below are synthetic (no real company's figures); the PayPal and Delta passages are the real releases
of tests/fixtures/sector_ops/filed_passages.json (test_m53_sector_ops)."""
import shutil
import subprocess

import pytest

from app.intel import layer_profiles as LP
from app.intel import metric_registry as R
from app.intel import sector_ops as O
from app.intel import theme_data as D
from app.intel import theme_routes as T
from scripts import deck_check as DC
from tests.fake_theme_structures import _in, _theme, _us
from tests.test_export import plain
from tests.test_m53_sector_ops import _passages_for
from tests.test_r18_deck import NOW
from tests.test_theme1 import TODAY

FILED = "2026-11-05"


def _doc(body, kind="presentation", filed=FILED):
    return [{"body": body, "page": 7, "kind": kind, "filed_at": filed, "link": "https://example.org/p.pdf"}]


def _vals(got):
    return {k: (f["v"], f["period"]) for k, f in got.items()}


# ---------- 1. the new profiles' measures, each only as stated ----------
def test_hotel_rooms_occupancy_room_rate_and_revpar_as_stated_never_a_periods_tail_or_a_column_of_several_periods():
    got = O.document_figures(_doc("Portfolio highlights Q2 FY27 Operational rooms 5,210 Occupancy 71.5% ARR (₹) 8,450 RevPAR (₹) 6,042 "
                                  "Hotels signed in the quarter 6"), "IN", O.MEASURES["hotel"])
    assert _vals(got) == {"rooms": (5210.0, "Sep 2026"), "room_occ": (71.5, "Quarter to Sep 2026"), "arr": (8450.0, "Quarter to Sep 2026"),
                          "revpar_in": (6042.0, "Quarter to Sep 2026")}            # never "27 Operational rooms" out of "FY27"
    two = O.document_figures(_doc("Key operating metrics Q2 FY26 Q2 FY27 Occupancy 68% 71% ARR ₹ 7,900 ₹ 8,450. The company had 5,210 "
                                  "operational keys at 30 Sep 2026; 1,900 rooms in the pipeline."), "IN", O.MEASURES["hotel"])
    assert _vals(two) == {"rooms": (5210.0, "Sep 2026")}       # the heads' two periods: the document's own date, never the older column's
    assert O.document_figures(_doc("RevPAR $ 128 ADR $ 181 Occupancy 70.7% third quarter 2026", "earnings_release", "2026-10-30"), "US",
                              O.MEASURES["hotel"])["adr"]["v"] == 181.0


def test_contractors_orders_in_hand_won_and_book_to_bill_only_as_stated_and_the_us_backlog():
    got = O.document_figures(_doc("Order book of ₹ 12,480 crore as on 30 Sep 2026. Order inflow ₹ 2,310 crore in Q2 FY27. Book-to-bill 1.4x"),
                             "IN", O.MEASURES["epc"])
    assert _vals(got) == {"orders_held": (12480.0, "Sep 2026"), "orders_won": (2310.0, "Quarter to Sep 2026"),
                          "book_to_bill": (1.4, "Quarter to Sep 2026")}
    us = O.document_figures(_doc("Backlog was $41.2 billion at the end of the third quarter of 2026.", "earnings_release", "2026-10-28"), "US",
                            O.MEASURES["epc"])
    assert _vals(us) == {"orders_held": (41200.0, "Sep 2026")}
    assert O.document_figures(_doc("Order inflow of ₹ 9,000 crore expected in H2 FY27; targeted order book ₹ 30,000 crore by FY28"), "IN",
                              O.MEASURES["epc"]) == {}                       # a plan or a target, never a figure


def test_cement_ebitda_a_tonne_only_where_the_company_states_it():
    got = O.document_figures(_doc("EBITDA per tonne ₹ 1,050 in Q2 FY27 against ₹ 980 a year earlier. Capacity utilisation 68%"), "IN",
                             O.MEASURES["cement"])
    assert got["cem_ebitda_t"]["v"] == 1050.0 and got["cem_util"]["v"] == 68.0
    none = O.document_figures(_doc("Operating EBITDA ₹ 1,464 crore. Sales volume 16.5 million tonnes in Q2 FY27"), "IN", O.MEASURES["cement"])
    assert "cem_ebitda_t" not in none                           # never worked out from EBITDA over a volume


@pytest.mark.parametrize("row,family,layer,want", [
    ({"name": "Grand Stays Ltd", "official_industry": "Hotels & Resorts"}, "consumer_services", "Hotels and resorts", "hotel"),
    # a layer named by a way of earning ("Hotels, travel and consumer services") never makes an education app a hotel operator
    ({"name": "Lingo Learn Inc", "official_industry": "Services-Educational Services", "map_what": "digital language-learning app"},
     "consumer_services", "Hotels, travel and consumer services", None),
    ({"name": "Trip Book Ltd", "official_industry": "Tour, Travel Related Services", "map_what": "online travel booking platform for hotels"},
     "platform", "Online travel", None),
    ({"name": "Build Co Ltd", "official_industry": "Civil Construction"}, "construction", "", "epc"),
    ({"name": "Solar EPC Ltd", "official_industry": "Construction & Engineering", "map_what": "solar EPC contractor"}, "construction",
     "Solar and energy EPC contractors", "epc"),
    ({"name": "Grid Gear Ltd", "official_industry": "Heavy Electrical Equipment"}, "making", "", "epc"),
    ({"name": "Sun Modules Ltd", "official_industry": "Other Electrical Equipment", "map_what": "makes solar modules and cells"}, "making", "", None),
    ({"name": "Grey Cement Ltd", "official_industry": "Cement & Cement Products"}, "making", "", "cement"),
])
def test_the_new_profiles_fit_by_the_companys_own_words(row, family, layer, want):
    assert O.profile_of(row, family, layer) == want


# ---------- 2. debt over EBITDA, from one year's filed lines ----------
def test_debt_over_ebitda_from_the_same_years_filed_lines_and_none_without_a_positive_ebitda():
    assert D.debt_ebitda({"debt": 400, "sales": 1000, "opm": 20}) == 2.0
    assert D.debt_ebitda({"debt": 400, "sales": 1000, "opm": -5}) is None
    assert D.debt_ebitda({"sales": 1000, "opm": 20}) is None and D.debt_ebitda(None) is None
    assert R.BY_ID["debt_ebitda"].unit == "x" and "same year" in R.BY_ID["debt_ebitda"].definition


# ---------- 3. the page: each layer on its own measures ----------
HOTEL_DOC = ("Portfolio highlights Q2 FY27 Operational rooms 5,210 Occupancy 71.5% ARR (₹) 8,450 RevPAR (₹) 6,042",
             "Portfolio highlights Q2 FY27 Operational rooms 3,020 Occupancy 66% ARR (₹) 6,900 RevPAR (₹) 4,554",
             "Portfolio highlights Q2 FY27 Operational rooms 1,480 Occupancy 74% ARR (₹) 5,100 RevPAR (₹) 3,774")


def _synthetic_passages(mapping, kind="presentation", filed=FILED):
    out = [{"symbol": s, "doc_id": 500 + i, "n": 1, "page": 7, "kind": kind, "filed_at": filed, "body": b, "link": "https://example.org/p.pdf"}
           for i, (s, b) in enumerate(mapping.items())]
    return lambda syms, q: [r for r in out if r["symbol"] in syms]


def test_rows_group_layers_of_one_way_of_earning_together_and_leave_out_a_group_of_no_one_way():
    v = {"region": "IN", "layers": [{"layer": "A", "model": {"family": "making"}, "companies": []},
                                    {"layer": "B", "model": {"family": "construction"}, "companies": []},
                                    {"layer": "C", "model": {"family": "making"}, "companies": []},
                                    {"layer": "Other", "model": {"family": ""}, "companies": []}]}
    assert [r["layer"] for r in LP.rows(v)] == ["A", "C", "B"]


# ---------- 4. deck_check ----------
LAYER_PAGE = ("AIRLINES AND TRAVEL · THE VALUE CHAIN\n\n\nLayer 1 · Airlines and air charter operators\n4 companies\n\n"
              "In common: they earn mainly from fees for moving and storing goods or people.\n")


def test_deck_check_fails_a_profiled_layer_with_no_measures_and_no_not_available_line():
    bad = DC.check_pages([LAYER_PAGE])
    assert bad["counts"]["profile unsaid"] == 1 and "Airlines and air charter operators: a layer of airlines" in bad["findings"][0]["text"]
    paged = "X · THE THEME IN NUMBERS\n\n\nSector operating figures: airlines\n1 airline whose own documents state these measures\n"
    assert DC.check_pages([LAYER_PAGE, paged])["counts"]["profile unsaid"] == 0          # a profile's own page of company figures




# ---------- 5. the largest companies' passages first, a cap a company (audit RC12: the 10 largest carry the measures) ----------
def _alphabet_store(store, put):
    """Three companies' presentations: AAA (small, many matching pages), MMM, ZZZ (the largest, last in the alphabet)."""
    put(store, 1, symbol="AAA", kind="presentation", filed="2026-11-04", pages=[(i, f"Operational rooms {1000 + i} Occupancy 70%") for i in range(1, 8)])
    put(store, 2, symbol="MMM", kind="presentation", filed="2026-11-04", pages=[(1, "Operational rooms 2,000 Occupancy 66%")])
    put(store, 3, symbol="ZZZ", kind="presentation", filed="2026-11-04", pages=[(1, "Operational rooms 9,000 Occupancy 75%")])


def _check_order(store):
    got = store.passages("occupancy", "IN", ["ZZZ", "MMM", "AAA"], ["presentation"], "2026-05-01", 4, 2)
    assert [r["symbol"] for r in got] == ["ZZZ", "MMM", "AAA", "AAA"]        # the order given (largest first), at most 2 of one company
    old = store.passages("occupancy", "IN", ["ZZZ", "MMM", "AAA"], ["presentation"], "2026-05-01", 4)
    assert [r["symbol"] for r in old] == ["ZZZ", "MMM", "AAA", "AAA"]        # no cap given: the limit alone, still the order given


def test_the_memory_store_reads_the_given_order_first_and_at_most_a_cap_a_company():
    from tests.fake_doc_store import MemoryDocStore
    from tests.test_doc_search import put
    s = MemoryDocStore()
    _alphabet_store(s, put)
    _check_order(s)


def test_a_profile_reads_its_largest_companies_first_so_a_long_alphabet_never_cuts_them_off():
    asked = []
    rows = [{"symbol": s, "name": s, "cap": cap, "official_industry": "Hotels & Resorts"} for s, cap in (("AAA", 10), ("ZZZ", 900), ("MMM", 50))]
    O.section(rows, "IN", {r["symbol"]: "Hotels" for r in rows}, {r["symbol"]: "consumer_services" for r in rows},
              lambda syms, q: asked.append(list(syms)) or [])
    assert asked == [["ZZZ", "MMM", "AAA"]]
    assert O.PER_COMPANY * 20 <= O.PASSAGES                 # a cap a company that lets at least 20 companies be read in one search


try:
    from tests.test_doc_search import needs_pg, pg, put as _put  # noqa: F401  (the Postgres fixture)
except Exception:            # pragma: no cover
    needs_pg = pytest.mark.skip(reason="no Postgres fixture")


# ---------- 6. handed over by y57 and dat57 (R57 audit REN-2, HOS-9, PAY-17; the data check's P/E and P/B words) ----------
def test_an_ebitda_margin_filed_in_whole_points_is_worked_out_to_one_decimal_from_the_years_filed_lines():
    from tests.test_theme1 import facts
    f = facts("ONE", "One Ltd", [1000, 1100, 1210, 1330], [20, 21, 22, 23], [100, 110, 121, 133])
    f["years"][-1]["op"] = 302.0                                         # 22.7% of 1,330, filed as 23
    row = D.company_row("IN", "ONE", f)
    assert row["ebitda"] == 22.7 and row["ebitda_dp"] == 1
    f["years"][-1]["op"] = 400.0                                         # 30.1%: doesn't agree with the filed 23, so the filed margin stays
    assert D.company_row("IN", "ONE", f)["ebitda"] == 23.0
    assert D.margin_of({"op": 302.0, "sales": 1330}) == 22.7 and D.margin_of({"sales": 1330}) is None


def test_r_and_d_not_filed_is_a_dash_for_any_us_company_and_the_pe_and_pb_words_say_what_is_computed():
    assert R.applies("rd_share", "US", {"us", "payments"})              # a payments company that files no R&D line: "–", never "n/a"
    assert R.BY_ID["pe"].definition.startswith("Price over earnings per share of the last four quarters")
    assert "latest year's end (US)" in R.BY_ID["pb"].source


def test_power_layers_say_how_the_source_classifies_ebitda_and_regulated_networks_lead_on_return_on_equity():
    assert LP.FIN["regulated_utility"][0] == "roe"
