"""ov r1, round 11: the engine's decks read as pictures (Pony AI, GAIL, Paos Industries, Capital goods (India), ...); a rule each."""
from types import SimpleNamespace as NS

import pytest


def test_the_pages_own_company_is_always_named_on_its_circles():
    """Pony AI: "Also drawn, with no clear room for a name: Pony AI, P/B 0.8x": its circle lay under three others."""
    from app.theme_engine.viz import bold_company as BC
    pts = [dict(zip(("name", "x", "y", "size", "me"), p), display_x=f"{p[1]:.1f}%", display_y=f"{p[2]:.1f}x") for p in [
        ("Our Own Company", -8.1, 0.8, 1253, True), ("Quantum Computing", -1.2, 0.8, 1298, False), ("Clarivate", -4.2, 0.3, 1357, False),
        ("Nextdoor Holdings", -12.6, 2.4, 1110, False), ("Innodata", 30.0, 10.4, 1109, False), ("PubMatic", -5.5, 4.2, 1108, False),
        ("RUM Group", -29.8, 5.1, 1415, False), ("Yalla Group", 18.3, 1.3, 1081, False)]]
    sc = BC.peer_circles(pts, w=12.133, h=4.4, y_word="P/B", unit="%")
    said = " ".join(str(getattr(i, "text", "")) for i in sc.items)
    assert "Our Own Company" in sc.meta["named"]
    assert "no clear room for a name" not in said or "Our Own Company" not in said.split("no clear room for a name")[1]


def test_the_appendix_speaks_no_store_words():
    from app.company_engine.docs.sections.closing import _plain
    assert _plain("the peers' stored page figures (not in this build's inputs)") == "the peers' stored page figures"
    assert _plain("the holding by category by quarter: kept with the long piece; the promoter share is from the shareholding filings") == \
        "the holding by category by quarter: the promoter share is from the shareholding filings"
    assert _plain("the holding by category by quarter: kept with the long piece") == "the holding by category by quarter"
    assert _plain("standalone statements, beside the consolidated ones") == "standalone statements, beside the consolidated ones"


@pytest.mark.parametrize("text,name,sym,want", [
    ("Incorporated in 1990, Paos Industries Ltd makes soap. PIL makes detergent.", "Paos Industries Ltd", "PAOS", "Incorporated in 1990, Paos Industries Ltd makes soap. The company makes detergent."),
    ("ASL is a producer of surfactants.", "Aarti Surfactants Ltd", "AARTISURF", "Aarti Surfactants is a producer of surfactants."),
    ("RPL’s plants make pumps.", "Roto Pumps Ltd", "ROTO", "Roto Pumps’ plants make pumps."),
    ("BHEL is an engineering company.", "Bharat Heavy Electricals Ltd", "BHEL", "BHEL is an engineering company."),          # its symbol, on every page
    ("The Amara Raja Company (ARC) makes batteries. ARC sells them.", "Amara Raja Company Ltd", "X", "The Amara Raja Company (ARC) makes batteries. ARC sells them."),
    ("It makes PVC pipes, and PVC is sold loose.", "Pearl Vinyl Coats Ltd", "PEARL", "It makes PVC pipes, and PVC is sold loose.")])
def test_letters_no_page_explains_give_way_to_the_name(text, name, sym, want):
    from app.theme_engine.narrative.blurbs import by_its_letters
    assert by_its_letters(text, name, sym) == want


def test_a_business_that_stopped_is_not_what_it_does():
    from app.theme_engine.narrative.blurbs import stopped
    assert stopped("The company was engaged in the business of manufacturing of Vanaspati Ghee and Refined Oils but later it stopped.", "Paos Industries Ltd")
    assert stopped("Duroply Industries used to be in the business of Tea Chest manufacturing.", "Duroply Industries Ltd")
    assert not stopped("Samtel India was earlier engaged in manufacturing picture tubes and presently undertakes trading in electronic goods.", "Samtel India Ltd")
    assert not stopped("Paos Industries makes soap.", "Paos Industries Ltd")


@pytest.mark.parametrize("line,name,want", [
    ("Premier Energies Limited specializes in solar cells.", "Premier Energies Ltd", "Premier Energies specializes in solar cells."),
    ("Byline Bancorp, Inc., headquartered in Chicago, Illinois, is a bank holding company.", "Byline Bancorp, Inc.", "Byline Bancorp, headquartered in Chicago, Illinois, is a bank holding company."),
    ("Jersey Mike’s Subs Inc., is an American sandwich chain.", "Jersey Mike’s Subs Inc.", "Jersey Mike’s Subs is an American sandwich chain.")])
def test_a_name_with_its_legal_form_is_its_name(line, name, want):
    from app.theme_engine.narrative.blurbs import rewrite
    assert rewrite(line, name) == want


def test_a_line_that_says_nothing_of_the_work_gives_way_to_one_that_does():
    """One measure of it on every page: what_it_does.worth."""
    from app.theme_engine.narrative.blurbs import said_first
    a, b = "ICICI Bank has an extensive network of branches, ATMs and other touch-points.", "ICICI Bank is the second-largest private sector bank in India offering financial products."
    assert said_first([a, b], "ICICI Bank Ltd") == [b, a]
    kept = "Dream Finders Homes designs, builds and sells homes using its asset-light strategy."
    assert said_first([kept, b], "Dream Finders Homes, Inc.")[0] == kept          # a line of its own work stays
    assert said_first([a], "ICICI Bank Ltd") == [a] and said_first([]) == []


def _about(text, name, sym, region="IN"):
    from app.company_engine.docs.sections import opening as O
    from app.theme_engine.narrative.text import short_name
    from unittest import mock
    ctx = NS(sym=sym, model=NS(business=NS(summary=NS(text=text)), header=NS(name=name, region=region)))
    with mock.patch.object(O.H, "short_name", lambda m, s: short_name(name)):
        return O.own_words(ctx)


def test_the_companys_page_says_the_work_wherever_it_stands_in_the_text():
    got = _about("Varun Beverages opened its 50th plant in 2025. Varun Beverages produces and distributes carbonated soft drinks and packaged water.", "Varun Beverages Ltd", "VBL")
    assert got == "Varun Beverages produces and distributes carbonated soft drinks and packaged water."
    twice = _about("Choksi Laboratories Ltd provides contract testing and analytical services. CLL provides contract testing and analytical services.", "Choksi Laboratories Ltd", "CHOKSILA")
    assert twice.count("contract testing") == 1
    assert _about("The manufacturing unit in Bengaluru makes 300 tools. The manufacturing unit is in Bengaluru.", "Kennametal India Ltd", "KENNAMET") == ""


def test_initials_stand_apart_from_the_word_after_them():
    from app.stock_pages import as_written
    from app.theme_engine.narrative.text import short_name
    assert short_name("A.K.Capital Services Ltd") == "A.K. Capital Services" and as_written("J.B. Hunt Transport") == "J.B. Hunt Transport"
    assert short_name("1 800 FLOWERS COM INC") == "1-800-Flowers.com" and short_name("Betterware De Mexico, S.a.p.i. De C.V") == "Betterware de Mexico, S.A.P.I. de C.V."


def test_a_part_placed_in_no_segment_is_drawn_by_its_own_name():
    """Capital goods (India): Cables, transformers and electrical equipment makers, the second-largest part, was "The other parts"."""
    from tests.theme_engine import r2b_fixtures as F
    from tests.test_ov_round9 import _ctx
    seen = 0
    for slug in F.golden_slugs():
        ctx = _ctx(slug)
        seg = ctx.model.lens.segments or {}
        if seg.get("basis") != "layers":
            continue
        names = {x.def_.name for x in ctx.model.layers}
        for x in seg["mix"]:
            assert x["id"] != "unmapped"
            if x["id"].startswith("part:"):
                seen += 1
                assert x["name"] in names and x["ref"] in ctx.model.aggregates
    assert seen


def test_the_halves_of_a_table_side_by_side_open_on_one_line():
    from dataclasses import replace
    from app.theme_engine.layout.table import TableSpec, measure_table
    t = TableSpec(["Company", "Revenue"], [["A", "1"]], [False, True])
    assert measure_table(replace(t, head_lines=2), 4.0).head_h > measure_table(t, 4.0).head_h == measure_table(replace(t, head_lines=1), 4.0).head_h


def test_a_mission_is_not_what_it_does():
    from app.theme_engine.narrative.blurbs import weak
    assert weak("The mission of Trump Media & Technology Group is to end Big Tech’s assault on free speech.", "Trump Media & Technology Group Corp.")
    assert weak("The Indian Hotels’ operations are spread.", "The Indian Hotels Company Ltd")


@pytest.mark.parametrize("quote,said", [
    ("we expect EBITDA to be maintained In the range of 22')(, to 2396.", False), ("we expect fir.st half of the year to be better than the second half", False),
    ("We expect to see restoration of growth next year i.e. FY27, led by top line expansion.", True), ("Going forward... we expect growth of 8% (as said).", True),
    ("Details are at www.company.com and on our pages.", True)])
def test_a_quote_the_scan_garbled_is_not_printed(quote, said):
    from app.company_engine.docs.sections.management import says_something
    assert says_something(quote) is said


def test_letters_joined_by_an_and_are_capitals():
    from app.deals import own_capitals
    assert own_capitals("Unilever UK&cn Holdings Limited") == "Unilever UK&CN Holdings Limited" and own_capitals("Bread & Butter Ltd") == "Bread & Butter Ltd"


def test_hindustan_unilevers_deck_says_what_each_page_holds():
    """Read as pictures: its coins hold a one-off gain, its page on the P/B spoke of the P/E, its Government's flat 0.1% climbed, three of its four insiders'
    sales had no value and the sum didn't say so."""
    from app.company_engine.docs import deck
    from tests.company_engine.compare_fixtures import golden
    spec = deck.build(golden("hindunilvr"), audience="pro")
    at = {s.kind: s for s in spec.sections}
    assert "far above its other years'" in (at["business"].blocks[0].excluded_note or "")
    assert "behind the P/E" not in at["valuation"].model_dump_json()
    assert "of the trades filed with a value" in at["trades"].model_dump_json()
    own = next(b for b in at["ownership"].blocks if b.id == "drawn_owners")
    assert len(set(next(r for r in own.meta["rows"] if r["name"] == "Government")["series"])) == 1


def test_a_comparison_has_no_page_of_names_alone(monkeypatch):
    """Phillips 66, Valero and Marathon Petroleum: Returns, Balance sheet strength and Cash flow were a list of the three names."""
    from app.company_engine.compare import doc as C
    cmp = NS(syms=["A", "B"], name=lambda s: {"text": s, "ref": f"co:{s}:name"}, shown=lambda s, got: {"text": "Not stored"}, omitted=[])
    assert C.table(cmp, "t", "T", [("x", "X", lambda s: "rs:x"), ("y", "Y", lambda s: None)]) is None
    cmp.shown = lambda s, got: {"text": "5.0%", "ref": got, "value": 5.0}
    assert [c["id"] if isinstance(c, dict) else c.id for c in C.table(cmp, "t", "T", [("x", "X", lambda s: "rs:x"), ("y", "Y", lambda s: None)]).columns] == ["co", "x"]
    said = []
    cmp.omit = lambda sid, why: said.append((sid, why))
    alone = NS(id="valuation", blocks=[NS(kind="table", visual=False, rows=[{"key": s, "cells": {"cap": {"text": "$1 bn", "ref": "r", "value": 1.0}}} for s in "AB"])])
    assert C.compared(cmp, alone) is None and said == [("valuation", "no multiple is stored for these companies")]
