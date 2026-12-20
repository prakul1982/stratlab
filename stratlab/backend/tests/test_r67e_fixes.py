"""r67e (R67): the owner's GPT review of the live R65 decks.

P0-1 descriptions checked before use (Fertilizers: Tatva Chintan screened out as a batteries-and-torches maker), P0-2 evidence-backed
placement kept (REITs: Vornado out of "Office landlords" on its 10-K's sentences of how it is held), P0-3 every move between an informative
layer and "Other" with a company-level reason, P1/P2 deck items. Company names here are test data only."""
from app.intel import sec
from app.intel import theme_check as C
from app.intel import theme_routes as TR

FERT = "Fertilizers & agrochemicals Urea producers and mixed chemicals makers Crop protection chemicals"
FMCG = "FMCG Branded personal care Hair oils, soaps and razors"
TATVA = ("Tatva Chintan Pharma Chem Ltd was incorporated in 1996 and it is a manufacturer of a diverse portfolio of structure Directing "
         "Agents, Phase Transfer Catalysts, electrolyte salts for batteries, and Pharmaceutical and Agrochemical Intermediates.")


# ---------- P0-1: a company's printed words are about that company, and its exclusion quotes them ----------
def test_a_kind_named_as_what_its_product_is_for_is_not_its_principal_business():
    """Fails before: Tatva Chintan, a maker of catalysts and intermediates, screened out of Fertilizers as of "batteries, torches and
    electrical goods" for "electrolyte salts for batteries"."""
    assert C.off_scope(TATVA, FERT, "Tatva Chintan Pharma Chem Ltd") is None
    assert C.off_scope("Acme Ltd manufactures electrolytes used in batteries and fuel cells.", FMCG, "Acme Ltd") is None


def test_a_kind_named_after_another_product_of_its_list_is_not_its_principal_business():
    """Fails before: "a producer of carbon, cement and advanced materials" screened out as a cement maker."""
    assert C.off_scope("Rain Industries Ltd (RAIN) is a leading vertically integrated producer of carbon, cement and Advanced materials "
                       "products.", FERT, "Rain Industries Ltd") is None
    # guard: the kind its list names first still screens it out, and the words quoted are its own
    got = C.off_scope("Indo National Ltd is a maker of dry cell batteries, torches and electrical accessories.", FMCG, "Indo National Ltd")
    assert got and got["kind"] == "batteries, torches and electrical goods" and got["quote"] == "dry cell batteries"
    got = C.off_scope("Acme makes dry cell batteries and torches.", FMCG, "Acme Ltd")
    assert got and got["said"] == "dry cell" and got["quote"] == "makes dry cell batteries and torches"


def test_a_screening_reason_never_reads_another_companys_words():
    """Fails before: a stored description opening on another company sharing the first word of its name (an encyclopedia's article on
    "Tatva Batteries Corporation") screens the company out on that company's business."""
    about = ("Tatva Batteries Corporation is a maker of dry cell batteries and torches. It sells them across India. "
             "Tatva Chintan Pharma Chem Ltd manufactures phase transfer catalysts and agrochemical intermediates.")
    assert C.off_scope(about, FMCG, "Tatva Chintan Pharma Chem Ltd") is None


# ---------- P0-2: the words a placement reads are the company's words about its work ----------
VORNADO_10K = """<html><body><p>PART I</p><p>ITEM 1. BUSINESS</p>
<p>Acme Realty is a fully-integrated REIT and conducts its business through, and substantially all of its interests in properties are held
by, the Operating Partnership, a Delaware limited partnership. Accordingly, Acme Realty's cash flow and ability to pay dividends to its
shareholders are dependent upon the cash flow of the Operating Partnership and the ability of its direct and indirect subsidiaries to first
satisfy their obligations to creditors. Acme Realty is the sole general partner of and owned approximately 91.3% of the common limited
partnership interest in the Operating Partnership as of December 31, 2025.</p>
<p>We currently own all or portions of:</p><p>New York:</p>
<p>&#8226;51 Manhattan operating properties consisting of:</p>
<p>&#8226;19.2 million square feet of office space in 26 of the properties;</p>
<p>&#8226;2.3 million square feet of street retail space in 45 of the properties;</p>
<p>&#8226;1,331 units in two Manhattan residential properties;</p>
<p>OBJECTIVES AND STRATEGY</p>
<p>Our business objective is to maximize shareholder value. We intend to achieve this objective by continuing to pursue our investment
philosophy and to execute our operating strategies through a superior team of operating and investment professionals.</p>
""" + "<p>" + "Filler sentence about the portfolio and its tenants in the city. " * 30 + "</p><p>ITEM 1A. RISK FACTORS</p></body></html>"


def test_a_10k_opening_passes_over_how_the_company_is_held_and_reads_its_list_of_holdings():
    """Fails before: Vornado's stored words were its 10-K's three sentences on its Operating Partnership, none of its offices, so the
    placement found no office evidence and it went from "Office landlords" to "Other"."""
    got = sec.business_opening(sec.report_lines(VORNADO_10K))
    assert "office space" in got and "Operating Partnership" not in got
    assert got.startswith("We currently own all or portions of: 51 Manhattan operating properties consisting of: 19.2 million square feet")


def test_a_stored_description_that_only_says_how_the_company_is_held_is_read_again_once():
    """Fails before: such a stored description stood for EVIDENCE_DAYS and no reader read the annual report again."""
    held = ("Acme Realty is a fully-integrated REIT and conducts its business through, and substantially all of its interests in properties "
            "are held by, the Operating Partnership, a Delaware limited partnership. Acme Realty is the sole general partner of the "
            "Operating Partnership.")
    got = {"about": held, "at": "2026-11-01T00:00:00+00:00", "v": TR.ABOUT_V}
    assert sec.structure_only(held)
    assert TR.thin_about(got, "US")
    assert not TR.thin_about({**got, "bv": sec.BUSINESS_KEY[1]}, "US")           # read with today's reader: not again
    # guard: words that say what it owns stand
    owns = "We own and operate 26 Manhattan office properties and street retail space. Acme Realty is the general partner of its OP."
    assert not sec.structure_only(owns) and not TR.thin_about({**got, "about": owns}, "US")


# ---------- P0-3: every move between an informative layer and "Other" with a company-level reason ----------
from app.intel import theme_changes as CH          # noqa: E402
from app.deckkit import figures as deckkit_figures  # noqa: E402  (rm199: moved out of the v1 deck modules)


def _dive(cos):
    return {"layers": [{"layer": lay, "companies": [{"symbol": s, "name": s} for s in syms]} for lay, syms in cos.items()]}


def test_a_move_of_a_member_past_the_figures_carries_the_placements_reason():
    """Fails before: Biotech's 106 moves out of "Other" said only "still in the theme, outside the largest companies whose figures are
    worked out", no reason for the move."""
    was = CH.snapshot(_dive({"Clinical biotechs": ["X"]}), ["X"], 1, 68, everyone={"X": ["X", "Clinical biotechs"], "Y": ["Y", "Other biotech companies"],
                                                                         "Z": ["Z", "Other biotech companies"]})
    now = CH.snapshot(_dive({"Clinical biotechs": ["X"]}), ["X"], 1, 69,
                      everyone={"X": ["X", "Clinical biotechs"], "Z": ["Z", "Other biotech companies"],
                                "Y": ["Y", "Clinical biotechs", "", "its own words say “clinical-stage” of “Clinical biotechs”"]})
    d = CH.diff(was, now)
    assert d["moved"] == [{"symbol": "Y", "name": "Y", "from": "Other biotech companies", "to": "Clinical biotechs", "outside": True,
                           "why": "its own words say “clinical-stage” of “Clinical biotechs”"}]
    assert "rest_mwhy" not in CH.apply({"snap": was}, now)["snap"]                  # read for the entry's reasons, never stored


def test_every_move_in_the_log_says_why_even_with_no_words_stored():
    """Fails before: a kept log's moves with only OUTSIDE_FIGURES, or none, printed with no reason."""
    log = [{"cause": "rules", "moved": [
        {"symbol": "A", "name": "A", "from": "Other biotech companies", "to": "Clinical biotechs", "why": CH.OUTSIDE_FIGURES},
        {"symbol": "B", "name": "B", "from": "Clinical biotechs", "to": "Other biotech companies"},
        {"symbol": "C", "name": "C", "from": "Other biotech companies", "to": "Clinical biotechs"}]}]
    words = {"A": "Acme Bio Inc. is a clinical-stage biotechnology company developing antibodies for cancer."}.get
    got = CH.reasoned(log, words, lambda s: "")[0]["moved"]
    assert got[0]["why"].startswith("its own words say “Acme Bio Inc. is a clinical-stage biotechnology company") and got[0]["outside"]
    assert got[1]["why"] == "no words of its own are stored, so none says a named layer's work"
    assert got[2]["why"] == "no words of its own are stored; the theme's map places it in “Clinical biotechs”"
    assert all(r.get("why") for r in CH.reasoned(log)[0]["moved"])                  # with no reader of its words too


def test_a_layer_of_members_past_the_figures_renamed_is_no_move():
    """Fails before: a layer whose members are all past the figures, renamed, printed each member as moved between the two names."""
    was = CH.snapshot(_dive({"Big": ["X"]}), ["X"], 1, 68, everyone={"X": ["X", "Big"], "Y": ["Y", "Small tools"], "Z": ["Z", "Small tools"]})
    now = CH.snapshot(_dive({"Big": ["X"]}), ["X"], 1, 69, everyone={"X": ["X", "Big"], "Y": ["Y", "Small tool makers"], "Z": ["Z", "Small tool makers"]})
    d = CH.diff(was, now)
    assert d["moved"] == []
    assert [x["kind"] for x in d["layers"]] == ["renamed"]
    # the "Other" group past the figures renamed: no move either
    o1 = CH.snapshot(_dive({"Big": ["X"]}), ["X"], 1, 68, everyone={"X": ["X", "Big"], "Y": ["Y", "Other tool companies"]})
    o2 = CH.snapshot(_dive({"Big": ["X"]}), ["X"], 1, 69, everyone={"X": ["X", "Big"], "Y": ["Y", "Other tool makers"]})
    assert CH.diff(o1, o2)["moved"] == []


def test_deck_check_fails_a_move_into_or_out_of_other_with_no_reason():
    """Fails before: deck_check passed "from “Other ...” to “...”: still in the theme, outside the largest companies ..." and "moved into
    “Other ...” 1: X (from “...”)" with no reason (13 of the live R65 decks fail it now)."""
    import pathlib
    import sys
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
    import deck_check
    head = "On 18 Nov 2026, against the version stored before it, after a re-check under new placement rules: "
    out_ = head + ("moved between layers 1: Abpro Holdings, Inc. (from “Other biotech companies” to “Clinical biotechs”: still in the theme, "
                   "outside the largest companies whose figures are worked out).")
    assert deck_check.check_text(out_)["counts"]["move unexplained"] == 1
    into = head + "moved into “Other REITs” 1: Vornado Realty Trust (from “Office landlords”)."
    assert deck_check.check_text(into)["counts"]["move unexplained"] == 1
    said = head + ("moved into “Other REITs” 1: Vornado Realty Trust (from “Office landlords”: its own words say no word of “Office landlords”); "
                   "moved between layers 1: Abpro Holdings, Inc. (from “Other biotech companies” to “Clinical biotechs”: its own words say "
                   "“a clinical-stage company”).")
    assert not deck_check.check_text(said)["counts"]["move unexplained"]


# ---------- P1 / P2: sector figures, coverage said apart, reporting basis, empty columns, shorter explanations ----------
def _reits(ffo_for=()):
    cos = [{"symbol": s, "name": s, "revenue": 1000.0, "profit": 100.0, **({"ffo_share": 55.0, "p_ffo": 14.2} if s in ffo_for else {})}
           for s in ("BXP", "SLG", "VNO")]
    return {"region": "US", "layers": [{"layer": "Office landlords", "model": {"family": "property"}, "companies": cos}]}


def test_a_column_empty_for_every_row_or_of_another_sector_is_dropped():
    """Fails before: the P&C tables carried REIT FFO / P-FFO columns, "–" or "– (1 of 15)" in every row, and an insurer's P/FFO."""
    head, rows, widths, _ = deckkit_figures.drop_empty(["Layer", "Net margin", "P/FFO"], [["A", "8.4%", "– (1 of 15)"], ["B", "10.0%", "–"]], [2, 1, 1])
    assert head == ["Layer", "Net margin"]
    ins = {"symbol": "TIPT", "name": "Tiptree Inc.", "revenue": 2000.0, "profile": "insurer", "p_ffo": 18.0, "ffo_share": 5.0}
    reit = {"symbol": "BXP", "name": "BXP", "revenue": 3000.0, "profile": "other", "p_ffo": 12.0, "ffo_share": 40.0}

