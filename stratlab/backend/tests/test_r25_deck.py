"""Release 25 (the owner's outside review of the eight R23 decks): one minimum base for every comparison of layers, said in the footnote; counts
that read "N of M" wherever a figure is of fewer companies than its group; every headline and finding figure looked for again in the deck's
own tables before the deck is stored (dropped and logged when it isn't there); one page on how the figures shown are built; the deck version
bumped once. Generic: every synthetic theme, India and the US, and the sector-figure families (banks, insurers, US companies); synthetic data only."""
import logging
import re

import pytest

from app.intel import theme_data as D
from tests.test_export import plain, table_of, texts
from tests.test_r18_deck import bank_theme
from tests.test_r20_deck import us_map_theme
from tests import test_r23_metrics as R23
from app.deckkit import figures as deckkit_figures  # noqa: E402  (rm199: moved out of the v1 deck modules)
from app.deckkit import versions as deckkit_versions  # noqa: E402  (rm199: moved out of the v1 deck modules)

ADVICE = ("buy", "sell", "avoid", "attractive", "cheap", "expensive", "undervalued", "overvalued", "recommend", "healthy", "strong", "weak", "good", "bad")


# gl50 (R50, updated on purpose): a chain whose layers have no way of earning read is never ranked, so the fixture's layers carry one
READ = {"id": "manufacturing", "family": "making"}


def block(name, n, med, k=None, official=False, revenue=100.0):
    return {"layer": name, "n": n, "revenue": revenue, "official": official, "stats": {"ebitda": {"median": med, "n": k if k is not None else n}}, "companies": [],
            "model": dict(READ)}


def chain_of(v, *specs):
    """The fixture's chain from (layer, companies, median, companies with it), each layer's revenue its own (the same rows as its page)."""
    rev = {x["layer"]: x.get("revenue") for x in v["layers"]}
    return D.chain_table([block(nm, n, med, k, revenue=rev.get(nm)) for nm, n, med, k in specs])


# ---------- 1. one minimum base for every comparison of layers ----------
def test_a_layer_under_the_minimum_base_is_shown_but_never_ranked_and_fewer_than_two_over_it_says_nothing():
    assert D.COMPARE_MIN == D.MIN_BASE == deckkit_figures.MIN_BASE == 3
    two = D.chain_table([block("A", 2, 40.0), block("B", 6, 12.0), block("C", 5, 20.0)])
    assert (two["highest"], two["lowest"]) == ("C", "B") and "A" not in two["compared"]       # a 2-company layer is never the highest
    alone = D.chain_table([block("A", 2, 40.0), block("B", 6, 12.0)])
    assert alone["highest"] is None and alone["line"] is None                                # one layer over the base: no comparison sentence
    assert [r["layer"] for r in alone["rows"]] == ["A", "B"]                                 # both still shown
    assert D.rank_pair([("x", 5.0, 3), ("y", 5.0, 4)], lambda t: t[1], lambda t: t[2]) is None             # a tie names no layer
    assert D.rank_pair([("x", 9.0, 3), ("y", 5.0, 2)], lambda t: t[1], lambda t: t[2]) is None             # one over the base


# ---------- 2. counts that read "N of M" ----------
def test_a_median_of_fewer_companies_than_its_group_reads_n_of_m_in_tables_charts_and_headlines(monkeypatch):
    # R31: a test of the ranking rules on fixtures of 3 or 4 companies a layer, run at the marks' floor (COMPARE_MIN); the headline floor
    # of 5 (HEADLINE_MIN) on the same fixtures is tested in tests/test_r31_bound.py
    monkeypatch.setattr("app.intel.theme_data.HEADLINE_MIN", 3)
    assert deckkit_figures._medn({"n": 5, "median": 15.0}, 6) == "15.0% (5 of 6)" and deckkit_figures._medn({"n": 6, "median": 15.0}, 6) == "15.0%"
    assert deckkit_figures._medn({"n": 2, "median": 15.0}, 6) == "– (2 of 6)" and deckkit_figures._medn({"n": 2, "median": 15.0}) == "– (2)"
    assert D.few(3, 5) == ", 3 of 5 companies" and D.few(3, 3) == ", 3 companies" and D.few(9, 9) == ""
    assert D.of_words(4, 6) == "4 of 6 companies" and D.of_words(1, None) == "1 company"


def test_the_check_reads_percentages_gaps_counts_multiples_and_money_against_the_table_figures():
    shown = D.shown_numbers(["19%", "12.0%", "+5.5%", "1.90x", "₹8,855 cr", "6", "(5 of 6)", 14.04])
    ok = D.claim_mismatches
    assert ok("highest in A (19%, 5 of 6 companies) and lowest in B (12.0%), a gap of 7 points.", shown) == []
    assert ok("median revenue +5.5% (6 companies), solvency 1.90x, revenue ₹8,855 cr", shown) == []
    assert ok("a margin of 14.0%", shown) == []                                             # a chart's plotted value counts
    assert ok("a gap of 8 points between 19% and 12.0%", shown) == ["8 points"]               # a gap is the difference of its two figures
    assert ok("median 21.5%", shown) == ["21.5%"] and ok("2.10x", shown) == ["2.10x"] and ok("₹9,000 cr", shown) == ["₹9,000 cr"]
    assert ok("(7 companies)", shown) == ["7"] and "7 of 6" in ok("7 of 6 companies", shown)


def test_a_gap_said_beside_two_figures_is_the_difference_of_the_figures_as_printed(monkeypatch):
    # R31: a test of the ranking rules on fixtures of 3 or 4 companies a layer, run at the marks' floor (COMPARE_MIN); the headline floor
    # of 5 (HEADLINE_MIN) on the same fixtures is tested in tests/test_r31_bound.py
    monkeypatch.setattr("app.intel.theme_data.HEADLINE_MIN", 3)
    b = {"layer": "X", "stats": {"ebitda": {"median": 26.55, "n": 3}}, "left_out": 0, "stats_over": "own", "companies": []}
    assert D.margin_line(b, 24.94) is None                  # changed on purpose (R27): the whole map's median is in no table, so never quoted
    c = D.chain_table([block("A", 3, 26.55), block("B", 5, 24.94)])
    assert "a gap of 1.7 points, among the " in c["line"]  # r69e (LIVE13A-009, updated on purpose): the finding first, the layers it ranks after it


# ---------- 5. the version ----------
def test_the_deck_version_is_27_so_kept_deck_files_are_made_again_once():
    assert deckkit_versions.THEME_DECK_VERSION == 114                     # (changed on purpose, rel160 merging deck181, 12 Dec: deck 114); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: deck 113); (changed on purpose, deck180: deck 112); (changed on purpose, deck177: deck 111); (changed on purpose, fix175: rules 84, EARLIER_MAX 39, deck 110); (changed on purpose, deck127: rules 81, dive text 64, deck 103, 4 Dec); (changed on purpose, deck105: dive text 60, deck 100, 3 Dec); rel104 (changed on purpose, rel104 merging lane-deck101 and lane-data100 together, 2 Dec: dive text 59, deck 99, each above Release 103's 57/97); deck101 (changed on purpose, every live R99 deck read again 27 Nov: dive text 58, deck 98, Release 102 taking deck 97); data100 (changed on purpose, company data wrong at the source, 27 Nov: dive text 58, deck 97); conv101 (changed on purpose: deck 97, every page's footer names the site and the theme's public page); deck99 (changed on purpose, the deck96 audit's open items, 27 Nov: dive text 57, deck 96); rel98 (fix98 and map98 together, 27 Nov: dive text 56, deck 95, changed on purpose); map98 (a company of the map's own layers whose own first business sentence states another principal business listed as other work); fix98 (changed on purpose, members no longer listed: dive text 55, deck 94); deck96 (changed on purpose, every live theme deck checked 26 Nov: dive text 54, deck 93); deck89 (changed on purpose, owner 25 Nov: the theme deck remade as research): deck 92; e85 (LIVE21A, the R84 decks): deck 91 (updated on purpose); e84 (LIVE20A, the R82 decks): RULES 79, PLACE_CARRY[79] = 78, EARLIER_MAX 34, deck 90, dive text 50, blog GEN 12 (updated on purpose); e83 (LIVE19A, the R81 decks): RULES 78, PLACE_CARRY[78] = 77, EARLIER_MAX 33, deck 89, dive text 49, blog GEN 11 (updated on purpose); e82 (LIVE18A, the R80 decks): RULES 77, PLACE_CARRY[77] = 76, EARLIER_MAX 32, deck 88, dive text 48 (updated on purpose); e81 (LIVE17A, the R79 decks): RULES 76, PLACE_CARRY[76] = 75, EARLIER_MAX 31, deck 87, dive text 47 (updated on purpose); e80 (LIVE16A, the R78 decks): RULES 75, PLACE_CARRY[75] = 74, EARLIER_MAX 30, deck 86, dive text 46 (updated on purpose); e79 (the live R77 decks): RULES 74, PLACE_CARRY[74] = 73, EARLIER_MAX 29, deck 85, dive text 45 (updated on purpose); e78 (the live R76 decks): RULES 73, PLACE_CARRY[73] = 72, EARLIER_MAX 28, deck 84, dive text 44 (updated on purpose); e77 (the live R76 decks): RULES 72, PLACE_CARRY[72] = 71, EARLIER_MAX 27, deck 83, dive text 43 (updated on purpose); fix20 (the live R75 decks): RULES 71 kept, deck 82, dive text 42 (updated on purpose); r69e (R69): RULES 71, PLACE_CARRY[71] = 70, EARLIER_MAX 26, deck 81, dive text 41 (updated on purpose); r68e (R68): deck 80, dive text 40 (updated on purpose); r67e (R67): RULES 69, PLACE_CARRY[69] = 68, EARLIER_MAX 24, deck 79, dive text 39 (updated on purpose); r66e (R66): RULES 68, PLACE_CARRY[68] = 67, EARLIER_MAX 23, deck 78, dive text 38 (updated on purpose); r65e (R65): RULES 67, PLACE_CARRY[67] = 66, EARLIER_MAX 22, deck 77, dive text 37 (updated on purpose); r64e (R64): RULES 66, PLACE_CARRY[66] = 65, EARLIER_MAX 21, deck 76, dive text 36 (updated on purpose); r63e (R63): RULES 65, PLACE_CARRY[65] = 64, EARLIER_MAX 20, deck 75, dive text 35 (updated on purpose); r62 (R62): RULES 64, PLACE_CARRY[64] = 63, EARLIER_MAX 19, deck 74, dive text 34 (updated on purpose); r60 (R60): RULES 63, PLACE_CARRY[63] = 62, EARLIER_MAX 18, deck 73, dive text 33 (updated on purpose); r59 (R59): RULES 62, PLACE_CARRY[62] = 61, EARLIER_MAX 17, deck 72, dive text 32 (updated on purpose); r582 (R58.2): RULES 61, PLACE_CARRY[61] = 60, EARLIER_MAX 16, deck 71, dive text 31 (updated on purpose); r581 (R58.1): RULES 60, PLACE_CARRY[60] = 59, EARLIER_MAX 15, deck 70, dive text 30 (updated on purpose); r58 (R58): RULES 59, PLACE_CARRY[59] = 58, EARLIER_MAX 14, deck 69, dive text 29 (updated on purpose); r572 (R57.2): RULES 58, PLACE_CARRY[58] = 57, EARLIER_MAX 13, deck 68, dive text 28 (updated on purpose); p57 (R56 review): RULES 56, PLACE_CARRY[56] = 55, deck 67, dive text 27 (updated on purpose); t56 (R55 review): RULES 55, PLACE_CARRY[55] = 54, deck 66, dive text 26 (updated on purpose); v55 (R55 review): RULES 54, PLACE_CARRY[54] = 53, deck 65, dive text 25 (updated on purpose); c54 (R53 review): RULES 53, PLACE_CARRY[53] = 52, deck 64, dive text 24 (updated on purpose); d53 (R53): RULES 52, PLACE_CARRY[52] = 51, deck 63, dive text 23 (updated on purpose); gl52 (R52): RULES 51, PLACE_CARRY[51] = 50, deck 62, dive text 22 (updated on purpose); rv51 (R51): RULES 50, PLACE_CARRY[50] = 49, deck 61, dive text 21 (updated on purpose); gl50 (R50): RULES 49, PLACE_CARRY[49] = 48, deck 60, dive text 20 (updated on purpose); ex49 (R49): RULES 48, PLACE_CARRY[48] = 47, deck 59, dive text 19, precise exclusion reasons, the business-model ranking rule (updated on purpose); vr48 (R48): figures reconciled with the year's lines before any is held, the comparison basis (updated on purpose); cl48 (R48): deck 58, dive text 18, the coverage flag row and who earns another way said in layer lines (updated on purpose); vf46 (R46): dive text 17, each checked figure's source record, net above EBITDA reconciled line by line (updated on purpose); tx2 (R45/R46): RULES 45, PLACE_CARRY[45] = 44, deck 57 (dive text 17 from vf46), the taxonomy regression guard and the screening populations (updated on purpose); c1 (R44): RULES 44, PLACE_CARRY[44] = 43, deck 56, dive text 16 (55 and 15 are R44.1's), classification coverage from evidence (updated on purpose); R44 (lane v1): deck 54, dive text 14, verification states (updated on purpose); lane d1: RULES 43, PLACE_CARRY[43] = 42, deck 53, dive text 12 (the outside review of the live R41 decks, updated on purpose); lane t1: deck 52, dive text 11 (LIVE7A, updated on purpose); R41: deck 51, coloured cells measured bold (updated on purpose); lane s3-r40: RULES 42, deck 50, dive text 10 (updated on purpose); R35 bumped it (R25's test, updated: a new release makes kept files again)  # (changed on purpose, deck119: dive text 62, deck 101, 3 Dec) # (changed on purpose, rel108 merging lane-acc123 and lane-deck119: dive text 63, deck 102) # (changed on purpose, deck171: deck 109, 11 Dec)


# ---------- 6. the live R24 decks: a layer's columns follow its family; notes name only the families shown ----------
def chain_head(slides):
    return table_of(slides, "The value chain by layer")["head"]

