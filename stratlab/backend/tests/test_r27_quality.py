"""Release 27, quality lane (the owner's outside review of the eight live R26 decks): every deck states four reconciled counts and every share
of value names its denominator; no cause is inferred from numbers (an anomaly is flagged, "the filing would show why"); a comparison
headlines only on enough companies, enough coverage, one business model and one period basis; peers are the company's own sector first,
never the whole market; and a publication gate runs before a deck is stored, its result kept with the deck and shown in Admin -> Library.
Generic: every synthetic theme (the earlier ones, the eight benchmark families and the R27 structures: chemicals, real estate, telecom in
India and the US, US retail, utilities, metals and mining). Synthetic data only."""
import logging
import re

import pytest

from app import computed, library_admin
from app.intel import theme_data as D
from tests.test_export import plain, table_of, texts
from tests.test_r19_library import lib, store  # noqa: F401  (the shared store in memory, and the research pages' fake world)
from tests.test_research_api import api  # noqa: F401
from app.deckkit import text as deckkit_text  # noqa: E402  (rm199: moved out of the v1 deck modules)


def engine_text(slides) -> str:
    """Every line the engine writes (the AI's tailwinds and risks, each with its own dated source, apart)."""
    return texts([s for s in slides if s.title != "Tailwinds and risks"])


def test_rounding_is_reconciled_a_sentence_never_states_more_precision_than_its_table():
    shown = D.shown_numbers(["19%", "12.4%"])
    assert D.claim_mismatches("a median of 19%", shown) == [] and D.claim_mismatches("a median of 12%", shown) == []
    assert D.claim_mismatches("a median of 19.4%", shown) == ["19.4%"]                # the table printed it whole
    assert D.claim_mismatches("a median of 12.6%", shown) == ["12.6%"]


def test_a_net_margin_above_the_ebitda_margin_is_flagged_as_an_anomaly_never_explained():
    assert deckkit_text.prose_flag("Net margin is above the EBITDA margin: a one-off gain is in it.") == "cause: one-off gain"
    assert deckkit_text.prose_flag("Margins rose, driven by lower costs.") == "cause: driven by"
    assert deckkit_text.prose_flag("Revenue fell due to weak demand.") == "cause: due to"
    assert deckkit_text.prose_flag("Prices will rise next year.").startswith("advice or forecast")
    assert deckkit_text.prose_flag("The company sells steel and buys back shares through buybacks.") is None      # a business that sells is a fact
    assert deckkit_text.prose_flag("Net margin is above EBITDA margin; the filing would show why.") is None
    assert deckkit_text.prose_flag("Power generators sell electricity to the plants and the grid.") is None
    assert deckkit_text.prose_flag("Investors should sell the shares.").startswith("advice") and deckkit_text.prose_flag("Buy now.").startswith("advice")


# ---------- 3. headline eligibility ----------
def test_a_comparison_headlines_only_on_sample_coverage_one_model_and_one_period_basis(monkeypatch):
    # R31: a test of the ranking rules on fixtures of 3 or 4 companies a layer, run at the marks' floor (COMPARE_MIN); the headline floor
    # of 5 (HEADLINE_MIN) on the same fixtures is tested in tests/test_r31_bound.py
    monkeypatch.setattr("app.intel.theme_data.HEADLINE_MIN", 3)
    assert D.COVERAGE_MIN == 0.5
    assert D.headline_ok(3, 6) and not D.headline_ok(2, 3) and not D.headline_ok(3, 7) and D.headline_ok(4, 7)
    assert not D.headline_ok(21, 53) and D.headline_ok(27, 53)                      # the live Semis deck's "RPO growth -3.9% (21 of 53)"
    assert not D.headline_ok(5, 5, {"sparse": True, "line": "x"}) and D.headline_ok(5, 5, {"family": "f", "line": "x"}) and D.headline_ok(5, 5, None)
    assert D.period_basis([{"year": "Mar 2026"}, {"year": "Mar 2025"}]) == "full" and D.period_basis([{"year": "Mar 2026 9m"}]) == "part"
    assert D.period_basis([{"year": "Mar 2026"}, {"year": "Mar 2026 9m"}]) == "mixed" and D.period_basis([]) == ""
    assert D.same_basis(["full", "full", ""]) and not D.same_basis(["full", "part"]) and not D.same_basis(["mixed"])
    rows = [("A", 30.0, 3, 4), ("B", 10.0, 3, 9), ("C", 20.0, 5, 6)]
    assert D.rank_pair(rows, lambda t: t[1], lambda t: t[2]) == (rows[0], rows[1])
    assert D.rank_pair(rows, lambda t: t[1], lambda t: t[2], of=lambda t: t[3]) == (rows[0], rows[2])     # B: 3 of 9 is under half
    assert D.rank_pair(rows, lambda t: t[1], lambda t: t[2], basis=lambda t: "part" if t[0] == "C" else "full") is None


def block(name, n, k, med, model=None, year="Mar 2026"):
    # gl50 (R50, updated on purpose): a layer given no model has its way of earning read (READ), else no layer is ranked
    from tests.gl50_read import READ
    return {"layer": name, "n": n, "revenue": 100.0, "official": False, "model": dict(READ) if model is None else model, "stats": {"ebitda": {"median": med, "n": k}},
            "companies": [{"symbol": f"{name}{i}", "year": year} for i in range(n)]}


def test_the_value_chain_names_no_layer_whose_figure_covers_under_half_or_mixes_models_or_periods(monkeypatch):
    # R31: a test of the ranking rules on fixtures of 3 or 4 companies a layer, run at the marks' floor (COMPARE_MIN); the headline floor
    # of 5 (HEADLINE_MIN) on the same fixtures is tested in tests/test_r31_bound.py
    monkeypatch.setattr("app.intel.theme_data.HEADLINE_MIN", 3)
    c = D.chain_table([block("A", 4, 4, 40.0), block("B", 10, 4, 5.0), block("C", 6, 6, 20.0)])
    assert (c["highest"], c["lowest"]) == ("A", "C") and "B" not in c["compared"]                 # B: 4 of 10
    c = D.chain_table([block("A", 4, 4, 40.0, {"sparse": True}), block("B", 5, 5, 5.0), block("C", 6, 6, 20.0)])
    assert (c["highest"], c["lowest"]) == ("C", "B")                                              # A's models mostly unknown
    c = D.chain_table([block("A", 4, 4, 40.0, year="Mar 2026 9m"), block("B", 5, 5, 5.0)])
    assert c["highest"] is None and c["line"] is None and [r["layer"] for r in c["rows"]] == ["A", "B"]     # shown, never ranked


# ---------- 4. peers ----------
def test_peers_are_judged_sector_first_then_size_then_market_and_accounts_and_never_the_whole_market():
    me = {"symbol": "A", "cap": 10000, "sector": "Chemicals", "region": "IN"}
    same = [{"symbol": f"S{i}", "market_cap": 9000 + i * 100, "sector": "Chemicals", "pe": 20.0} for i in range(12)]
    big = [{"symbol": f"B{i}", "market_cap": 90000, "sector": "Chemicals", "pe": 50.0} for i in range(12)]
    other = [{"symbol": f"O{i}", "market_cap": 10000, "sector": "Metals", "pe": 5.0} for i in range(40)]
    peers, basis = D.comparable_peers(me, same + big + other, {"A"})
    assert basis == "sector" and {p["symbol"] for p in peers} == {p["symbol"] for p in same}     # size within the sector; another sector never
    assert D.comparable_peers(me, big + other, {"A"}) == ([], "none")                             # 40 of similar size elsewhere: still none
    abroad = [{**p, "region": "US"} for p in same]
    assert D.comparable_peers(me, abroad, {"A"}) == ([], "none")                                  # another market is not comparable
    assert D.comparable_peers({**me, "sector": None}, same, {"A"}) == ([], "none")
    got = D.peers_section([{**me, "pe": 25.0}, {"symbol": "Z", "cap": 10000, "sector": "Metals", "pe": 9.0}], same)
    assert got["pe"]["sets"] == {"sector": 1, "none": 1} and got["pe"]["n"] == 1




def test_a_deck_made_through_the_route_carries_its_gate_into_admin_library(lib, monkeypatch):  # noqa: F811
    # (updated on purpose, FREE-TIER: Free has no decks of its own now; the deck's route is shown on Basic)
    from app import main as _m
    _m.app.dependency_overrides[_m.current_profile] = lambda: {"id": "u1", "_plan": "basic", "plan": "basic"}    # the api fixture clears it
    from app import admin, main
    from app.intel import routes, theme_routes
    real = routes.public_facts
    routes.public_facts = lambda region, sym: None
    from tests.engine_standin import engine_files
    engine_files(monkeypatch)                     # (changed on purpose, rm199: the deck is the engine's; its file stood in here)
    theme_routes.DECK_CACHE._d.clear()            # the process's kept files: never another test's deck (nor ours left for the next)
    try:
        r = lib.get("/research/theme-dive/deck?q=AI%20data%20centers&region=US&format=pdf")
    finally:
        routes.public_facts = real
        theme_routes.DECK_CACHE._d.clear()
    assert r.status_code == 200 and r.content[:5] == b"%PDF-"
    main.app.dependency_overrides[admin.admin_profile] = lambda: {"id": "ad", "_plan": "pro", "plan": "pro", "email": "owner@example.com"}
    try:
        decks = lib.get("/admin/stored").json()["decks"]
    finally:
        main.app.dependency_overrides.pop(admin.admin_profile, None)
    # (changed on purpose, rm199: the gate kept is the engine's (theme_routes.engine_gate): its grade and its known issues)
    assert len(decks) == 1 and decks[0]["gate"]["engine"] is True and decks[0]["gate"]["of"] == 2 and len(decks[0]["gate"]["items"]) == 2
    assert all({"id", "label", "ok"} <= set(x) for x in decks[0]["gate"]["items"])


# ---------- the R25 check's drops on new structures, fixed at their source (lane r27-metrics' report) ----------
def test_layers_that_tie_get_no_comparison_sentence_and_no_line_quotes_the_whole_maps_median(monkeypatch):
    # R31: a test of the ranking rules on fixtures of 3 or 4 companies a layer, run at the marks' floor (COMPARE_MIN); the headline floor
    # of 5 (HEADLINE_MIN) on the same fixtures is tested in tests/test_r31_bound.py
    monkeypatch.setattr("app.intel.theme_data.HEADLINE_MIN", 3)
    tie = D.chain_table([block("A", 4, 4, 20.0), block("B", 5, 5, 20.0)])
    assert tie["line"] is None and tie["highest"] is None                                       # never "within 0.0 points"
    near = D.chain_table([block("A", 4, 4, 20.0), block("B", 5, 5, 19.5)])
    assert "within 0.5 points" in near["line"]
    b = {"layer": "X", "stats": {"ebitda": {"median": 30.0, "n": 4}}, "left_out": 0, "stats_over": "own", "companies": [1]}
    assert D.margin_line(b, 20.0) is None

