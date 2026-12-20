"""deck180 (two problems in the live decks, 11 Dec): (1) the live Public sector banks deck said "P/E of 1 of the 12 companies" while the
banks' own pages showed their P/Es: each theme's figures are kept under its dive key (theme_routes.dive_key, with DIVE_TEXT), worked out
before Release 154 stopped a bank's fee and treasury income marking its P/E gain-driven, and reused; dive text 66 works every theme out
again, and a company the theme reads as a bank, lender or insurer keeps its P/E whatever flag its stored page has. (2) the live NBFC
deck's "Layers side by side" table split over two half-empty pages (4 and 3 rows): a table whose rows fit one page set close is never
split. Synthetic data only."""
import copy
import io

import pytest

from app.intel import theme_data as D
from tests import deck171_fixture as F
from tests.test_r18_deck import TODAY, bank_facts
from app.deckkit import versions as deckkit_versions  # noqa: E402  (rm199: moved out of the v1 deck modules)


# ---------- 1. a bank's P/E in the theme's figures ----------
def psb_theme(page_flag: bool = True, industry: str = "Public Sector Bank"):
    """Four state banks whose latest year's other income (fees, commissions, treasury) is above half the profit before tax, each P/E the
    market value over the year's profit, as on the live Public sector banks deck (SBI, PNB, Canara)."""
    m = {"sector": "Public sector banks", "summary": "State-owned banks take deposits and lend to households and firms.",
         "value_chain": [{"layer": "Large state banks", "description": "These banks take deposits and lend.", "companies": [
             {"ticker": f"PSB{i}", "name": f"State Lender {i} Ltd", "what": "takes deposits and lends", "industry": industry, "base": True,
              "basis": "industry", "verified": True} for i in range(4)]}],
         "sub_themes": [], "tailwinds": [], "risks": [], "generated_at": 1.0,
         "placements": {"checked": True, "pending": 0, "placed": 4, "total": 4, "base": 4}}
    f = {}
    for i in range(4):
        x = bank_facts(f"PSB{i}", f"State Lender {i} Ltd", [8000, 9000, 9500, 10000], [1200, 1500, 1800, 2000], 24000 + 1000 * i,
                       15.0, 1.1, 3.0, 0.8, 2.9, 1.0)
        x["industry"] = ["Financial Services", industry]
        x["pe"] = round(x["market_cap"] / 2000, 1)
        x["years"][-1].update(other_income=1500.0, pbt=2600.0)         # other income 58% of the profit before tax
        x["bank"] = page_flag
        f[x["symbol"]] = x
    return m, f


def built_dive(m, f):
    return D.build("IN", m["sector"], m, D.Sources(TODAY, facts=f.get))


def test_a_banks_pe_is_kept_in_the_theme_figures_with_other_income_above_half_its_pbt():
    """Fails before Release 154 (deck177's pe_problem): the four banks' P/Es were flagged gain-driven and the theme said no P/E for 4 with a
    profit; a theme's figures kept from then are worked out again under dive text 66 (below)."""
    dive = built_dive(*psb_theme())
    cos = dive["layers"][0]["companies"]
    assert [c["pe"] for c in cos] == [12.0, 12.5, 13.0, 13.5]
    assert not any(c.get("pe_flag") for c in cos) and all(c["bank"] for c in cos)
    val = dive["sections"]["valuation"]
    assert val["pe"]["n"] == 4 and val["no_pe_profit"] == 0


def test_a_company_of_another_kind_keeps_the_gain_driven_test():
    m, f = psb_theme(False, industry="Iron & Steel")
    for x in f.values():
        x["industry"] = ["Metals", "Iron & Steel"]
    cos = built_dive(m, f)["layers"][0]["companies"]
    assert all(c["pe"] is None and c["pe_flag"].startswith("gain-driven") for c in cos)


def test_every_theme_is_worked_out_again():
    """The kept figures are under the dive key, which carries the dive text: a bump misses every kept dive (worked out again, no AI)."""
    from app.intel import theme_routes as TR
    assert D.DIVE_TEXT == 70             # (changed on purpose, fix188, 12 Dec: dive text 70: companies recalled on a word of their description, layers of financiers or of the theme's suppliers and other-principal members out of the core figures); (changed on purpose, fix187, 12 Dec: dive text 69: a layer's line says no cause the figures don't show); (changed on purpose, depth184, 11 Dec: dive text 68); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: dive text 67); (changed on purpose, deck180: dive text 66)
    assert TR.dive_key("IN", "Public sector banks", {"generated_at": 1})[7] == "td70"             # (changed on purpose, fix188, 12 Dec: dive text 70: companies recalled on a word of their description, layers of financiers or of the theme's suppliers and other-principal members out of the core figures); (changed on purpose, fix187, 12 Dec: the key carries dive text 69); (changed on purpose, depth184, 11 Dec: the key carries dive text 68; rel158 had left it at td66)


# ---------- 2. "Layers side by side" on one page ----------
LONGER = {"Housing finance": "Housing finance companies, affordable-housing lenders and loans-against-property specialists",
          "Microfinance lenders": "Microfinance lenders, small finance companies and joint-liability group lenders in rural India"}


def test_the_versions_are_bumped():
    assert deckkit_versions.THEME_DECK_VERSION == 114 and D.DIVE_TEXT == 70        # (changed on purpose, fix188, 12 Dec: dive text 70: companies recalled on a word of their description, layers of financiers or of the theme's suppliers and other-principal members out of the core figures); (changed on purpose, fix187, 12 Dec: dive text 69: a layer's line says no cause the figures don't show); (changed on purpose, rel160 merging deck181, 12 Dec: deck 114); (changed on purpose, depth184, 11 Dec: dive text 68); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: dive text 67, deck 113); (changed on purpose, deck180: deck 112, dive text 66)


# ---------- 3. a headline its outlet cut, in the deck and the guide ----------
CUT = ("Hormuz disruption emerges as key risk for India; chemical sector faces feedstock, energy and export cost pre…")
WHOLE = "Hormuz disruption emerges as key risk for India; chemical sector faces feedstock, energy and export cost"

