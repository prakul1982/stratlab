"""deck180 (two problems in the live decks, 11 Dec): (1) the live Public sector banks deck said "P/E of 1 of the 12 companies" while the
banks' own pages showed their P/Es: each theme's figures are kept under its dive key (theme_routes.dive_key, with DIVE_TEXT), worked out
before Release 154 stopped a bank's fee and treasury income marking its P/E gain-driven, and reused; dive text 66 works every theme out
again, and a company the theme reads as a bank, lender or insurer keeps its P/E whatever flag its stored page has. (2) the live NBFC
deck's "Layers side by side" table split over two half-empty pages (4 and 3 rows): a table whose rows fit one page set close is never
split. Synthetic data only."""
import copy
import io

import pytest

from app import deck
from app.intel import theme_data as D
from tests import deck171_fixture as F
from tests.test_deck163b import full_page
from tests.test_r18_deck import TODAY, bank_facts, deck_of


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


def nbfc(drop: int = 0):
    """The live NBFC shape: long layer names, a lender's columns, the "Other" group, a long note, and in each layer one company without a
    P/E, P/B or gross NPA, so the medians carry their counts ("1.6x (7 of 8)") as on the live deck. `drop`: the first layers left out."""
    r, m, f = F.live_lenders()
    m = copy.deepcopy(m)
    m["value_chain"] = m["value_chain"][drop:]
    for v in m["value_chain"]:
        if drop:              # seven rows, two of them with layer names of three lines (the live 4 and 3)
            v["layer"] = LONGER.get(v["layer"], v["layer"])
        for c in [c for c in v["companies"] if c["ticker"] != "GLX"][:1]:
            x = f[c["ticker"]]
            x["pe"] = x["pb"] = None
            x["lender"] = {**x["lender"], "gnpa": None, "nnpa": None}
    n = sum(len(v["companies"]) for v in m["value_chain"])
    m["placements"].update(placed=n, total=n, base=n)
    return deck_of(r, m, f)


@pytest.mark.parametrize("drop", [0, 1])
def test_the_layers_table_stays_on_one_page_when_it_fits(drop):
    """Fails before: 8 rows over "(1 of 2)" and "(2 of 2)" (4 and 4), 7 rows likewise (4 and 3), each page about half empty."""
    v, slides = nbfc(drop)
    pages = [s for s in slides if s.title.startswith("Layers side by side")]
    assert [s.title for s in pages] == ["Layers side by side"]
    s = pages[0]
    t = next(b for b in s.blocks if b["kind"] == "table")
    assert len(t["rows"]) == 8 - drop and any("(" in str(c) and " of " in str(c) for r in t["rows"] for c in r)
    assert "Infrastructure and power-sector financiers" in [r[0] for r in t["rows"]] or drop
    # the run the deck made before: rows at their natural size need two pages
    avail = deck.BOT - deck.TOP - deck.FOOT_H - 0.07
    assert len(deck.table_pages(t["head"], t["rows"], t["widths"], deck.CW, avail)) == 2
    # every row drawn whole, the table filling its page (no half-empty page), nothing cut
    lay = deck.table_layout(t, t["box"][2], t["box"][3])
    assert len(lay["rows"]) == len(t["rows"]) and t["box"][1] + t["box"][3] <= deck.BOT - deck.FOOT_H + 1e-6
    assert any(b["kind"] in ("columns", "hbars") for b in s.blocks) or full_page(s)
    assert not [x for x in deck.probe(s) if x["kind"] in ("cut", "broken", "rows", "overflow")]
    # the layers' medians charted: under the table with a readable plot, on the page after it, or on the value chain's page
    i = slides.index(s)
    cols = [b for b in s.blocks if b["kind"] == "columns"]
    assert all(deck.plot_height(b) >= deck.SIDE_PLOT_MIN - 1e-6 for b in cols)
    assert cols or slides[i + 1].title == "Median ROE and Net margin by layer" or \
        any(b["kind"] == "hbars" for x in slides if x.title.startswith(("The value chain by layer", "Median ")) for b in x.blocks)


def test_a_short_table_keeps_its_natural_layout():
    """A layers' table that fits one page at its natural size is drawn as before (no "dense")."""
    v, slides = deck_of(*F.live_lenders())
    s = next(s for s in slides if s.title.startswith("Layers side by side"))
    assert s.title == "Layers side by side"
    assert not next(b for b in s.blocks if b["kind"] == "table").get("dense")


def test_the_versions_are_bumped():
    assert deck.THEME_DECK_VERSION == 114 and D.DIVE_TEXT == 70        # (changed on purpose, fix188, 12 Dec: dive text 70: companies recalled on a word of their description, layers of financiers or of the theme's suppliers and other-principal members out of the core figures); (changed on purpose, fix187, 12 Dec: dive text 69: a layer's line says no cause the figures don't show); (changed on purpose, rel160 merging deck181, 12 Dec: deck 114); (changed on purpose, depth184, 11 Dec: dive text 68); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: dive text 67, deck 113); (changed on purpose, deck180: deck 112, dive text 66)


# ---------- 3. a headline its outlet cut, in the deck and the guide ----------
CUT = ("Hormuz disruption emerges as key risk for India; chemical sector faces feedstock, energy and export cost pre…")
WHOLE = "Hormuz disruption emerges as key risk for India; chemical sector faces feedstock, energy and export cost"


@pytest.mark.parametrize("given", [CUT, CUT.replace("…", "..."), CUT.replace("…", ". . ."), CUT.replace("…", "&#8230;"),
                                   CUT.replace("…", "&hellip;"), CUT + "​", CUT + " "])
def test_a_headline_cut_mid_word_ends_on_its_last_whole_word(given):
    """Fails before: "... export cost pre… · 09 Dec 2026 · ET Chemicals" on the live Chemicals deck (p.23) and guide (p.14)."""
    assert deck.whole_headline(given) == WHOLE
    assert not deck.ELLIPSIS.search(deck.whole_headline(given))


def test_a_cut_after_a_whole_word_keeps_it():
    assert deck.whole_headline("Excise fees planned from April...") == "Excise fees planned from April"      # deck177's case
    assert deck.whole_headline("Costs rise 5%…") == "Costs rise 5%"
    assert deck.whole_headline("Fees rise for…") == "Fees rise"            # never on a joining word
    assert deck.whole_headline("Plain headline") == "Plain headline"


def test_the_gate_catches_the_printed_cut_headline():
    gate = {"passed": 2, "of": 2, "items": [{"id": "prose", "ok": True}, {"id": "layout", "ok": True, "dropped": 0}]}
    got = deck.printed_ellipsis(gate, [f"{CUT} · 09 Dec 2026 · ET Chemicals"])
    assert not next(x for x in got["items"] if x["id"] == "layout")["ok"] and got["printed"]


def chem_view():
    v, _ = deck_of(*F.live_lenders())
    v = copy.deepcopy(v)
    v["risks"] = [{"text": "A disruption in the Strait of Hormuz raises feedstock, energy and freight costs for the companies.", "status": "current",
                   "source": {"headline": CUT, "at": "2026-12-09", "outlet": "ET Chemicals", "url": "https://example.com/hormuz"}}]
    return v


def test_the_deck_and_the_guide_print_the_headline_whole():
    from app import guide_deck as G
    v = chem_view()
    slides = deck.theme_plan(copy.deepcopy(v))[0]
    s = next(s for s in slides if s.title.startswith("Tailwinds and risks"))
    seen: list = []
    deck._render([s], "stratlab.studio · Test · 11 Dec 2026", "t", pdf=True, seen=seen)
    said = " ".join(seen)
    assert WHOLE in said and "cost pre" not in said and not deck.ELLIPSIS.search(said)
    gpdf, ggate = G.build_guide_gated(copy.deepcopy(v), pdf=True)
    assert "printed" not in ggate, ggate.get("printed")
    from pypdf import PdfReader
    text = " ".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(gpdf)).pages)
    assert "…" not in text and "cost pre" not in text
