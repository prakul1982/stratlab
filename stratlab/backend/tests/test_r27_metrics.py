"""Release 27 (the owner's outside review of the eight R26 decks; Semiconductors fell to 8.0 because RPO and deferred revenue headlined for chip
makers): one registry of every operating and sector figure, whom each applies to and its four states (value, "–", "n/a", "n.c."), one legend
line; a figure headlines only where it applies to the main model and covers half the companies it applies to; makers' own figures (capex,
inventory days, R&D); insurers summarised by type; banks' NII / assets from the filings already read, never called NIM; an order book only where
a company's own update states it; unusual growth with its base; the notes page read from the registry. Generic: every synthetic theme, the new
structures (chemicals, real estate, telecom in India and the US, US retail, utilities, metals and mining) among them; synthetic data only."""
import re

import pytest

from app.intel import metric_registry as R
from app.intel import sector_metrics as S
from tests import fake_theme_structures as F
from tests.test_export import plain, texts
from tests import test_r25_deck as R25
from app.deckkit import versions as deckkit_versions  # noqa: E402  (rm199: moved out of the v1 deck modules)


# ---------- 1. one registry ----------
def test_every_figure_a_deck_shows_is_in_the_registry_with_its_definition_period_source_limit_and_whom_it_applies_to():
    for m in R.METRICS:
        # updated on purpose (m53, R53): a sector profile's count or per-unit price ("num", in the unit its label names: beds, MTPA, MW)
        assert m.label and m.definition and m.source and m.limit and m.applies and m.unit in ("pct", "chg", "x", "amt", "days", "num"), m.id
        assert m.period in R.STALE_MONTHS and set(m.regions) <= {"IN", "US"}
    assert len({R.MARK[s] for s in (R.UNAVAILABLE, R.NOT_APPLICABLE, R.NOT_COMPARABLE)}) == 3 and "0" not in R.MARK.values()
    assert R.LEGEND.count("–") == 1 and "n/a" in R.LEGEND and "n.c." in R.LEGEND
    # each family's own definitions are the registry's: sector_metrics reads them from there (one source of truth)
    assert all(S.BY_KEY[k][4].rstrip(".") == R.BY_ID[k].definition for k in S.KEYS)
    # every structure maps to a model family (theme_check.MODELS)
    from app.intel.theme_check import MODELS
    fams = {x[0] for x in MODELS.values()}
    assert {k for k, _ in R.STRUCTURES} == set(R.STRUCTURE_FAMILY) and set(R.STRUCTURE_FAMILY.values()) <= fams


def test_a_company_is_in_one_of_four_states_for_each_figure_and_medians_count_only_values_of_those_it_applies_to():
    rows = [{"symbol": "A", "rpo_growth": 10.0, "src": {"rpo_growth": {"period": "Dec 2025 on Dec 2024"}}},
            {"symbol": "B", "rpo_growth": None},
            {"symbol": "C", "rpo_growth": 900.0},                                          # a chip maker that files RPO
            {"symbol": "D", "rpo_growth": 5.0, "src": {"rpo_growth": {"period": "Mar 2024 on Mar 2023"}}},      # 21 months behind
            {"symbol": "E", "rpo_growth": 7.0, "nc": ["rpo_growth"]}]
    tg = [{"software", "us"}, {"software", "us"}, {"making", "semis", "us"}, {"royalties", "us"}, {"software", "us"}]
    st = R.states("rpo_growth", "US", rows, tg)
    assert st == [R.VALUE, R.UNAVAILABLE, R.NOT_APPLICABLE, R.NOT_COMPARABLE, R.NOT_COMPARABLE]
    from app.intel.theme_data import stat
    cov = R.coverage([r["rpo_growth"] for r in rows], st, stat)
    assert cov["n"] == 1 and cov["of"] == 4 and cov["median"] == 10.0                  # never the chip maker's, never a zero for B
    assert not R.applies("cet1", "IN", {"underwriting", "life"}) and R.applies("combined_ratio", "IN", {"health"})
    assert not R.applies("persistency_13", "IN", {"general"}) and not R.applies("rpo_growth", "US", {"making", "semis", "us"})
    assert R.applies("capex_share", "US", {"making", "us"}) and not R.applies("inventory_days", "US", {"capacity", "us"})
    assert not R.applies("sbc_share", "IN", {"us"})                                    # a US figure in an Indian theme: never


# ---------- 2. the headline rule ----------
def test_a_figure_headlines_only_where_it_applies_to_the_main_model_and_covers_half_the_companies_it_applies_to():
    assert R.HEADLINE_COVER == 0.5
    makers = [{"making", "semis", "us"}] * 6 + [{"royalties", "us"}] * 3
    assert R.main_family(makers) == "making"
    assert not R.fits_main("rpo_growth", "US", makers, "making") and R.fits_main("fcf_margin", "US", makers, "making")
    assert R.headline_ok("fcf_margin", {"n": 5, "of": 9}, True) and not R.headline_ok("fcf_margin", {"n": 4, "of": 9}, True)
    assert not R.headline_ok("fcf_margin", {"n": 2, "of": 2}, True)                    # under the base of 3
    assert not R.headline_ok("rpo_growth", {"n": 9, "of": 9}, False)                   # not the main model's figure
    assert not R.headline_ok("capex", {"n": 9, "of": 9}, True)                         # an amount never headlines
    assert not R.headline_ok("rpo_growth", {"n": 6, "of": 6}, True, extreme=2)         # unusual growth is a third of its values




# ---------- 3. profiles by sector ----------
def test_us_company_facts_give_capex_inventory_days_and_rd_only_where_filed():
    got = S.us_figures(F.companyfacts(capex=100e6, inv=150e6, cost=600e6, rd=180e6))
    v = {k: x["v"] for k, x in got.items() if k != "_end"}
    assert v["capex_share"] == 10.0 and v["capex"] == 100.0 and v["inventory_days"] == round(150 / 600 * 365) and v["rd_share"] == 18.0
    assert got["inventory_days"]["period"] == "Dec 2025, over the fiscal year to Dec 2025"
    bare = S.us_figures(F.companyfacts())
    assert "inventory_days" not in bare and "rd_share" not in bare                     # not filed: unavailable, never a proxy






def test_indian_themes_of_the_new_structures_show_generic_figures_only():
    assert R.NOT_READ["pharma"] and R.NOT_READ["defence"]




def test_the_deck_version_is_27():
    assert deckkit_versions.THEME_DECK_VERSION == 114 and S.VERSION == 3          # (changed on purpose, rel160 merging deck181, 12 Dec: deck 114); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: deck 113); (changed on purpose, deck180: deck 112); (changed on purpose, deck177: deck 111); (changed on purpose, fix175: rules 84, EARLIER_MAX 39, deck 110); (changed on purpose, deck127: rules 81, dive text 64, deck 103, 4 Dec); (changed on purpose, deck105: dive text 60, deck 100, 3 Dec); rel104 (changed on purpose, rel104 merging lane-deck101 and lane-data100 together, 2 Dec: dive text 59, deck 99, each above Release 103's 57/97); deck101 (changed on purpose, every live R99 deck read again 27 Nov: dive text 58, deck 98, Release 102 taking deck 97); data100 (changed on purpose, company data wrong at the source, 27 Nov: dive text 58, deck 97); conv101 (changed on purpose: deck 97, every page's footer names the site and the theme's public page); deck99 (changed on purpose, the deck96 audit's open items, 27 Nov: dive text 57, deck 96); rel98 (fix98 and map98 together, 27 Nov: dive text 56, deck 95, changed on purpose); map98 (a company of the map's own layers whose own first business sentence states another principal business listed as other work); fix98 (changed on purpose, members no longer listed: dive text 55, deck 94); deck96 (changed on purpose, every live theme deck checked 26 Nov: dive text 54, deck 93); deck89 (changed on purpose, owner 25 Nov: the theme deck remade as research): deck 92; e85 (LIVE21A, the R84 decks): deck 91, dive text 51 (updated on purpose); e84 (LIVE20A, the R82 decks): RULES 79, PLACE_CARRY[79] = 78, EARLIER_MAX 34, deck 90, dive text 50, blog GEN 12 (updated on purpose); e83 (LIVE19A, the R81 decks): RULES 78, PLACE_CARRY[78] = 77, EARLIER_MAX 33, deck 89, dive text 49, blog GEN 11 (updated on purpose); e82 (LIVE18A, the R80 decks): RULES 77, PLACE_CARRY[77] = 76, EARLIER_MAX 32, deck 88, dive text 48 (updated on purpose); e81 (LIVE17A, the R79 decks): RULES 76, PLACE_CARRY[76] = 75, EARLIER_MAX 31, deck 87, dive text 47 (updated on purpose); e80 (LIVE16A, the R78 decks): RULES 75, PLACE_CARRY[75] = 74, EARLIER_MAX 30, deck 86, dive text 46 (updated on purpose); e79 (the live R77 decks): RULES 74, PLACE_CARRY[74] = 73, EARLIER_MAX 29, deck 85, dive text 45 (updated on purpose); e78 (the live R76 decks): RULES 73, PLACE_CARRY[73] = 72, EARLIER_MAX 28, deck 84, dive text 44 (updated on purpose); e77 (the live R76 decks): RULES 72, PLACE_CARRY[72] = 71, EARLIER_MAX 27, deck 83, dive text 43 (updated on purpose); fix20 (the live R75 decks): RULES 71 kept, deck 82, dive text 42 (updated on purpose); r69e (R69): RULES 71, PLACE_CARRY[71] = 70, EARLIER_MAX 26, deck 81, dive text 41 (updated on purpose); r68e (R68): deck 80, dive text 40 (updated on purpose); r67e (R67): RULES 69, PLACE_CARRY[69] = 68, EARLIER_MAX 24, deck 79, dive text 39 (updated on purpose); r66e (R66): RULES 68, PLACE_CARRY[68] = 67, EARLIER_MAX 23, deck 78, dive text 38 (updated on purpose); r65e (R65): RULES 67, PLACE_CARRY[67] = 66, EARLIER_MAX 22, deck 77, dive text 37 (updated on purpose); r64e (R64): RULES 66, PLACE_CARRY[66] = 65, EARLIER_MAX 21, deck 76, dive text 36 (updated on purpose); r63e (R63): RULES 65, PLACE_CARRY[65] = 64, EARLIER_MAX 20, deck 75, dive text 35 (updated on purpose); r62 (R62): RULES 64, PLACE_CARRY[64] = 63, EARLIER_MAX 19, deck 74, dive text 34 (updated on purpose); r60 (R60): RULES 63, PLACE_CARRY[63] = 62, EARLIER_MAX 18, deck 73, dive text 33 (updated on purpose); r59 (R59): RULES 62, PLACE_CARRY[62] = 61, EARLIER_MAX 17, deck 72, dive text 32 (updated on purpose); r582 (R58.2): RULES 61, PLACE_CARRY[61] = 60, EARLIER_MAX 16, deck 71, dive text 31 (updated on purpose); r581 (R58.1): RULES 60, PLACE_CARRY[60] = 59, EARLIER_MAX 15, deck 70, dive text 30 (updated on purpose); r58 (R58): RULES 59, PLACE_CARRY[59] = 58, EARLIER_MAX 14, deck 69, dive text 29 (updated on purpose); r572 (R57.2): RULES 58, PLACE_CARRY[58] = 57, EARLIER_MAX 13, deck 68, dive text 28 (updated on purpose); dat57: sector figures VERSION 3 (updated on purpose); p57 (R56 review): RULES 56, PLACE_CARRY[56] = 55, deck 67, dive text 27 (updated on purpose); t56 (R55 review): RULES 55, PLACE_CARRY[55] = 54, deck 66, dive text 26 (updated on purpose); v55 (R55 review): RULES 54, PLACE_CARRY[54] = 53, deck 65, dive text 25 (updated on purpose); c54 (R53 review): RULES 53, PLACE_CARRY[53] = 52, deck 64, dive text 24 (updated on purpose); d53 (R53): RULES 52, PLACE_CARRY[52] = 51, deck 63, dive text 23 (updated on purpose); gl52 (R52): RULES 51, PLACE_CARRY[51] = 50, deck 62, dive text 22 (updated on purpose); rv51 (R51): RULES 50, PLACE_CARRY[50] = 49, deck 61, dive text 21 (updated on purpose); gl50 (R50): RULES 49, PLACE_CARRY[49] = 48, deck 60, dive text 20 (updated on purpose); ex49 (R49): RULES 48, PLACE_CARRY[48] = 47, deck 59, dive text 19, precise exclusion reasons, the business-model ranking rule (updated on purpose); vr48 (R48): figures reconciled with the year's lines before any is held, the comparison basis (updated on purpose); cl48 (R48): deck 58, dive text 18, the coverage flag row and who earns another way said in layer lines (updated on purpose); vf46 (R46): dive text 17, each checked figure's source record, net above EBITDA reconciled line by line (updated on purpose); tx2 (R45/R46): RULES 45, PLACE_CARRY[45] = 44, deck 57 (dive text 17 from vf46), the taxonomy regression guard and the screening populations (updated on purpose); c1 (R44): RULES 44, PLACE_CARRY[44] = 43, deck 56, dive text 16 (55 and 15 are R44.1's), classification coverage from evidence (updated on purpose); R44 (lane v1): deck 54, dive text 14, verification states (updated on purpose); lane d1: RULES 43, PLACE_CARRY[43] = 42, deck 53, dive text 12 (the outside review of the live R41 decks, updated on purpose); lane t1: deck 52, dive text 11 (LIVE7A, updated on purpose); R41: deck 51, coloured cells measured bold (updated on purpose); lane s3-r40: RULES 42, deck 50, dive text 10 (updated on purpose); R35 bumped the deck version (updated on purpose)  # (changed on purpose, deck119: dive text 62, deck 101, 3 Dec) # (changed on purpose, rel108 merging lane-acc123 and lane-deck119: dive text 63, deck 102) # (changed on purpose, deck171: deck 109, 11 Dec)


def test_an_insurers_type_comes_from_its_own_words_then_its_filings_format():
    assert R.insurer_type({"name": "General Insurance Corporation", "map_what": "provides reinsurance to Indian insurers"}, "GI") == "reinsurance"
    assert R.insurer_type({"name": "Star Cover Ltd", "industry": ["Financial Services", "Insurance", "General Insurance"],
                           "map_what": "sells health insurance policies"}, "GI") == "health"
    assert R.insurer_type({"name": "Max Life Ltd", "map_what": "sells life and health cover"}, "LI") == "life"
    assert R.insurer_type({"name": "Lombard Ltd"}, "GI") == "general" and R.insurer_type({"name": "X Life Ltd"}) == "life"
