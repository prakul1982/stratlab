"""ov r1, round 15: the engine's decks read as pictures (Cipla, Coal India, Snail, Costco, KeyCorp, Welcure, Grindr, US Semiconductors, ...); a rule each."""
from types import SimpleNamespace as NS

import pytest


@pytest.mark.parametrize("text,want", [
    ("It makes branded formulations and APIs Cipla Limited is an Indian multinational.", "APIs. Cipla Limited is an"),
    ("The group's company Acme Pumps Ltd is a maker of pumps.", "company Acme Pumps Ltd is"),
    ("It is a subsidiary of Acme Pumps Ltd and is known as Acme Pumps Ltd is known.", "of Acme Pumps Ltd and")])
def test_a_whole_name_with_its_verb_begins_a_sentence(text, want):
    from app.theme_engine.narrative import blurbs as B
    assert want in B.unheaded(text)


def test_a_place_keeps_its_capitals():
    from app.theme_engine.narrative import blurbs as B
    assert B._lower_common("Sweden, Iceland, and New Zealand") == "Sweden, Iceland, and New Zealand"
    assert "new products" in B._lower_common("a range of New Products for homes")


@pytest.mark.parametrize("text,want", [
    ("KeyCorp is a BHC under the BHCA and one of the largest", "KeyCorp is a bank holding company and one of the largest"),
    ("is registered as a BHC under the BHC Act and an FHC under the GLB Act", "is registered as a bank holding company and a financial holding company"),
    ("is a bank holding company (BHC) and the BHC owns a bank", "is a bank holding company (BHC) and the BHC owns a bank"),
    ("is a bank holding company under the Bank Holding Company Act of 1956", "is a bank holding company under the Bank Holding Company Act of 1956")])
def test_a_bank_holding_company_is_said_in_words(text, want):
    from app.theme_engine.narrative import blurbs as B
    assert B.plain_form(text) == want


def test_how_a_board_is_made_up_is_no_business():
    from app.theme_engine.narrative import blurbs as B
    assert B._NOT_BUSINESS.search("has a two-tier board structure consisting of a Board of Management and a Supervisory Board")
    assert not B._NOT_BUSINESS.search("makes circuit boards and board games")


def _snail(monkeypatch):
    from app.company_engine.docs import per100 as P
    lines = {"sales": 81.23, "profit": -27.24, "expenses": 98.2071, "dep": 0.25, "after_ebitda": 10.0129}
    monkeypatch.setattr(P, "_line", lambda m, k, y: lines.get(k))
    monkeypatch.setattr(P, "_fin", lambda m: False)
    return P, NS(header=NS(region="US", family=""), lens=NS(family=""))


def test_the_printed_parts_of_a_loss_add_up_to_what_is_spent(monkeypatch):
    from app.theme_engine.docs.fmt import _half_up as h
    P, m = _snail(monkeypatch)
    parts = P.spent(m, "Dec 2025")
    assert len(parts) == 3 and sum(h(p["value"], 2) for p in parts) == h(P.value(m, "spent", "Dec 2025"), 2) == h(133.53, 2)


def test_two_parts_of_a_hundred_make_a_hundred(monkeypatch):
    from app.company_engine.docs import per100 as P
    from app.theme_engine.docs.fmt import _half_up as h
    monkeypatch.setattr(P, "_line", lambda m, k, y: {"sales": 200.0, "profit": 10.01}.get(k))          # 5.005 and 94.995
    assert sum(h(p["value"], 2) for p in P._two(None, "Mar 2026", False)) == 100


@pytest.mark.parametrize("layer,industry,family", [
    ("Steel, coal and chemicals suppliers", ["Energy", "Coal"], "metals"),
    ("Steel, coal and chemicals suppliers", [], "chemicals"),
    ("Battery, tractor and engine-part makers", ["Auto Components"], "auto_components")])
def test_a_part_of_unlike_businesses_gives_way_to_the_filed_industry(layer, industry, family, monkeypatch):
    from app.company_engine import family as F
    monkeypatch.setattr(F, "industry_path", lambda i: industry)
    assert F.pick({"region": "IN", "symbol": "X", "themes": [{"theme": "Cement", "layer": layer}]}).family == family


def test_the_companys_own_circle_in_the_corner_has_its_name():
    from app.theme_engine.viz import bold_company as V
    rows = [("Welcure Drugs & Pharmaceuticals", -6.0, 0.2, 19.8), ("Samrat Pharmachem", -4.3, 0.9, 59.4), ("Parnax Lab", 13.5, 1.1, 106.5), ("Bal Pharma", 8.1, 1.5, 127.0),
            ("Balaxi Pharmaceuticals", 0.6, 0.7, 167.9), ("Gennex Laboratories", 10.3, 0.8, 193.0), ("Ambalal Sarabhai Enterprises", 12.0, 1.9, 307.2),
            ("Medicamen Biotech", 3.8, 1.1, 333.6), ("Kilitch Drugs (India)", 12.4, 2.3, 676.0), ("Amanta Healthcare", 9.5, 3.1, 709.2), ("Anuh Pharma", 12.1, 2.1, 772.2)]
    pts = [{"name": n, "x": x, "y": y, "size": s, "me": k == 0, "display_x": f"{x}%", "display_y": f"{y}x"} for k, (n, x, y, s) in enumerate(rows)]
    for h in (3.0, 3.8, 4.4, 4.8, 4.9):
        sc = V.peer_circles(pts, w=12.133, h=h, y_word="P/B", y_label="P/B", x_label="Return on equity", unit="%", how="A dot a company.",
                            sub="Higher up costs more for each rupee of book value. Further right earns more on its shareholders' money. A bigger circle is worth more.")
        assert rows[0][0] in sc.meta["named"] and not sc.overflow, h


def test_parts_past_the_palette_share_one_entry():
    from app.theme_engine.layout import tokens as tk
    from app.theme_engine.viz import points
    n = len(tk.CATEGORICAL) + 3
    pts = [{"name": f"Co {i}", "x": float(i), "y": float(i * 3 % 7), "group": f"Part {i}", "size": 1.0, "display_x": str(i), "display_y": str(i)} for i in range(n)]
    sc = points.margin_growth(pts, w=12.0, h=5.0)
    swatches = [i.role for i in sc.items if str(getattr(i, "role", "")).startswith("legend:")]
    assert len(swatches) == len(set(swatches)) < n


def test_a_parts_words_have_a_subject():
    from app.theme_engine.model import part_words as W
    assert W.with_subject("Make adhesives and resins. They sell to builders.") == "These companies make adhesives and resins. They sell to builders."
    for t in ("Makers of resins.", "Process know-how gives pricing power.", "Fund houses pool money.", ""):
        assert W.with_subject(t) == t


def test_a_loss_far_above_revenue_is_not_called_a_unit_gap():
    from app.intel.theme_data import CHECKS
    from app.theme_engine.contracts import FigureValue
    from app.theme_engine.figures import marks
    fv = FigureValue(key="net", value=-26450.0, unit="%", state="check", flags=["invalid", CHECKS["unit_gap"]], source={"kind": "page", "ref": "US:X"})
    assert marks.note_of(fv) == "invalid: net profit or loss 10 times its revenue or more"


def test_the_dots_caption_does_not_say_the_largest_are_all_named():
    import inspect
    from app.theme_engine.docs.sections import depth
    assert "drawn; the largest are named" not in inspect.getsource(depth) and "a name where there is room" in inspect.getsource(depth)


def test_the_method_page_leaves_room_for_its_terms():
    from app.company_engine.docs.sections import closing
    from app.theme_engine.layout import blocks
    import inspect
    assert blocks.VISUALS["nodes"][2] <= 1.6 and "min_h=1.6" in inspect.getsource(closing.method)
