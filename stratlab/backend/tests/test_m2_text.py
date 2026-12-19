"""Lane m2-text (11 Nov): the outside review of the 14 live R32 decks, its P1/P2 text items.
1. A highest/lowest headline says in its own sentence which layers it ranks (at least HEADLINE_MIN companies with the figure); the table's
   footnote uses the same floor (it said 3) and the chart marks each layer that is shown, not ranked.
2. A shown layer whose median is above the highest or below the lowest named says why it is not ranked, in one short clause.
3. "Worth a watch" is "Dated company updates": each event as a neutral fact with its day, its status (scheduled, announced, filed), its
   source and what the source adds; upcoming results read as scheduled.
4. The text itself is checked before a deck is stored: doubled words, doubled punctuation, a space before punctuation, a broken hyphen.
5. A description cell ends on a whole clause with no ellipsis; a compact table never cuts a name or a figure.
6. A theme with no comparable peers names the price date of its own P/E.
Generic: synthetic themes only, no real company's name or figure."""
import re
from datetime import date, datetime, timezone

import pytest

from app.intel import theme_data as D
from tests.test_export import table_of, texts
from tests.test_r31_bound import metals_layers, split
from app.deckkit import figures as deckkit_figures  # noqa: E402  (rm199: moved out of the v1 deck modules)
from app.deckkit import text as deckkit_text  # noqa: E402  (rm199: moved out of the v1 deck modules)
from app.deckkit import versions as deckkit_versions  # noqa: E402  (rm199: moved out of the v1 deck modules)

FLOOR = f"at least {D.HEADLINE_MIN} companies with the figure"


def lender_block(name, n, roe, k=None):
    # gl50 (R50, updated on purpose): the layers' way of earning read (lending), else no layer is ranked
    return {"layer": name, "n": n, "revenue": 100.0, "official": False, "stats": {"roe": {"median": roe, "n": k if k is not None else n}}, "companies": [],
            "model": {"id": "lending", "family": "lending"}}


def said(slides) -> list[str]:
    """Every sentence a reader sees in a headline, a card or a paragraph."""
    out = []
    for s in slides:
        out.append(s.subtitle or "")
        for b in s.blocks:
            out += [str(p) for p in b.get("paras") or []]
            out += [str(ln) for it in b.get("items") or [] if isinstance(it, dict) for ln in it.get("lines") or []]
            out += [str(r[1]) for r in b.get("rows") or [] if s.title == "Contents" and not isinstance(r, dict)]
    return [x for x in out if x]


def test_a_lenders_headline_names_the_layer_below_its_lowest_and_why():
    """Live R32 Private Banks: "lowest in ... (13.1%)" beside a three-company layer at 4.9%."""
    # lane d1 (updated on purpose): 13.1% against 13.5% is a gap under a point, no comparison (R43's headline rule); 12.1% keeps the case
    ch = D.chain_table([lender_block("Large universal banks", 7, 12.1), lender_block("Regional banks, larger", 5, 13.5),
                        lender_block("Regional banks, smaller", 5, 11.2, 4), lender_block("Microfinance lenders", 3, 4.9),
                        lender_block("Payments banks", 2, 1.0)])
    assert ch["measure"] == "roe" and (ch["highest"], ch["lowest"]) == ("Regional banks, larger", "Large universal banks")
    assert ch["line"] == ("Median return on equity is highest in Regional banks, larger (13.5%) and lowest in "  # r69e (LIVE13A-009, updated on purpose): the finding first, the layers it ranks after it
                          f"Large universal banks (12.1%), a gap of 1.4 points, among the 2 layers with {FLOOR}. Shown, not ranked: Regional banks, smaller (11.2%) and "
                          f"Microfinance lenders (4.9%), fewer than {D.HEADLINE_MIN} companies with the figure.")
    # a median of two companies is not shown in the table or the chart: nothing to explain
    assert [x["layer"] for x in ch["unranked"]] == ["Regional banks, smaller", "Microfinance lenders"]
    assert "one kind of business" not in ch["line"]


def test_a_ranking_of_every_shown_layer_adds_no_second_sentence_and_ties_say_no_reason():
    ch = D.chain_table([lender_block("A banks", 6, 15.0), lender_block("B banks", 5, 12.0)])
    assert ch["line"] == f"Median return on equity is highest in A banks (15%) and lowest in B banks (12%), a gap of 3 points, among the 2 layers with {FLOOR}."  # r69e (LIVE13A-009, updated on purpose): the finding first, the layers it ranks after it
    assert ch["unranked"] == []
    inside = D.chain_table([lender_block("A banks", 6, 15.0), lender_block("B banks", 5, 12.0), lender_block("C banks", 3, 13.0)])
    assert "Shown, not ranked" not in inside["line"]                                              # between the two named: the footnote says why
    assert inside["unranked"] == [{"layer": "C banks", "why": f"fewer than {D.HEADLINE_MIN} companies with the figure"}]
    assert deckkit_figures.unranked_words(inside) == f"Shown, not ranked: C banks, fewer than {D.HEADLINE_MIN} companies with the figure."


def test_the_filings_own_words_reach_the_update():
    rows = D.flagged_rows([{"symbol": "AUD", "at": "2026-10-31", "category": "auditor_resign", "label": "Auditor resigned",
                            "subject": "Resignation of Secretarial Auditor", "text": "The secretarial auditor has resigned."}], {})
    assert rows[0]["text"] == "The secretarial auditor has resigned."


# ---------- 5. the last cut lines ----------
@pytest.mark.parametrize("text,want", [
    ("Agrochem Exports is principally engaged in export of agrochemicals (technical grade and formulations) and non-agrochemical products "
     "such as conveyor belts, dyes and dye intermediates", "Agrochem Exports is principally engaged in export of agrochemicals (technical grade and formulations)"),
    ("designs, manufactures, upgrades and provides lifecycle MRO for aircraft, helicopters, aero-engines, avionics and accessories for the "
     "armed forces", "designs, manufactures, upgrades and provides lifecycle MRO for aircraft, helicopters, aero-engines"),
    ("develops and manufactures biosimilars and novel biologics for diabetes, oncology and immunology including insulins, monoclonal antibodies "
     "and recombinant proteins", "develops and manufactures biosimilars and novel biologics for diabetes, oncology and immunology"),
    ("is engaged in the business of Real Estate Development and Leasing of commercial properties and Management and Hospitality services "
     "across the major cities", "is engaged in the business of Real Estate Development and Leasing of commercial properties"),
    ("makes speciality chemicals (agro intermediates, pharma intermediates, dyes and pigments, and many other speciality products for its "
     "customers) in India", "makes speciality chemicals"),
])
def test_a_description_cell_ends_on_a_whole_clause_with_no_ellipsis(text, want):
    got = deckkit_text.whole_clause(text, 110)
    assert got == want and "…" not in got and got.count("(") == got.count(")") and len(got) <= 110
    assert deckkit_text.sentences(text, 110).endswith("…")                                                 # what the cell held before


def test_whole_sentences_are_still_kept_whole_and_a_short_text_as_it_is():
    assert deckkit_text.whole_clause("It makes forgings. " + "A very long second sentence that goes on about plants and products " * 4, 120) == "It makes forgings."
    assert deckkit_text.whole_clause("Mines iron ore.", 110) == "Mines iron ore."
    assert deckkit_text.whole_clause("", 110) == ""
    cut = deckkit_text.whole_clause("word " * 60, 100)
    assert not cut.endswith("…") and len(cut) <= 100


SECTOR_HEAD = ["Company", "SBC / revenue", "Capex / revenue", "Capex", "Inventory days", "R&D / revenue", "RPO / revenue", "RPO growth",
               "Deferred revenue growth", "FCF margin", "Period"]
SECTOR_ROWS = [["Chipdesign Semiconductor, Inc.", "29.9%", "6.6%", "$14 m", "136 days", "70.9%", "n/a", "n/a", "n/a", "−32.9%", "FY Dec 2025"],
               ["Median (companies)", "4.4% (83 of 98)", "4.4% (83 of 95)", "$34 m (82 of 95)", "127 days (79 of 95)", "18.8% (81 of 97)",
                "1.47x (5 of 6)", "+17.1% (5 of 6)", "+35.2% (4 of 5)", "7.6% (83 of 98)", ""]]


def test_the_versions_are_bumped_so_kept_dives_and_decks_are_made_again():
    assert D.DIVE_TEXT >= 7 and deckkit_versions.THEME_DECK_VERSION >= 45
