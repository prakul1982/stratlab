"""Design round 4 (polish): the coordinator's review of the Cement deck, each defect fixed globally and checked.

- names: "Birla" for Birla Corporation (D10);
- company lines: "The Co is engaged in ...", boilerplate and garbled lines (blurbs.rewrite, D6);
- the scatter's dense centre: names only where clear, never over a dot or crossing a leader (L5);
- the treemap: every tile named, the smallest folded into "Other (n)" and named in a line (D11);
- and what the read-through of seven decks found: a quarter missing from the line, an amount wrapped from its unit, a lender's cover
  margin, who sells what read only from the parts, a stored bank measure that reached no page."""
from __future__ import annotations

import pytest

from app.theme_engine.gates import design as D
from app.theme_engine.layout import measure as ms
from app.theme_engine.layout.checks import check_scene
from app.theme_engine.layout.scene import Scene, mark_overlaps
from app.theme_engine.narrative import blurbs as B
from app.theme_engine.narrative import text as T
from app.theme_engine.viz import multiples, points


# ---------- 1. names ----------
@pytest.mark.parametrize("full,short", [
    ("Birla Corporation Ltd", "Birla Corporation"), ("Welspun Corp Ltd", "Welspun Corp"), ("Indian Oil Corporation Ltd", "Indian Oil"),
    ("K C P Ltd", "KCP"), ("MICROSOFT CORP", "Microsoft"), ("Crypto Co", "Crypto Co"), ("People Inc", "People Inc"),
    ("HDFC Bank Ltd", "HDFC Bank"), ("AUTOMATIC DATA PROCESSING INC", "Automatic Data Processing"), ("Elastic N.V.", "Elastic"),
])
def test_a_short_name_never_strips_to_a_bare_family_group_or_ordinary_word(full, short):
    assert T.short_name(full) == short
    assert T.name_problem(full, T.short_name(full)) == ""


def test_d10_fires_on_a_bare_name_and_on_two_companies_printed_alike():
    assert "bare name" in T.name_problem("Birla Corporation Ltd", "Birla")
    assert "ordinary word" in T.name_problem("People Inc", "People")
    assert "also how" in T.name_problem("Welspun Corp Ltd", "Welspun Corp", {"A": "Welspun Corp Ltd", "B": "Welspun Corp. Limited"})


def test_every_golden_theme_prints_its_companies_by_unambiguous_names():
    from tests.theme_engine import r2b_fixtures as F
    for slug in ("cement", "us-software", "fmcg"):
        model, _ = F.golden(slug)
        others = {s: mc.company.name or s for s, mc in model.companies.items()}
        bad = [(mc.company.name, T.short_name(mc.company.name or s)) for s, mc in model.companies.items()
               if T.name_problem(mc.company.name or s, T.short_name(mc.company.name or s), others)]
        assert bad == [], (slug, bad[:5])


# ---------- 2. company lines ----------
@pytest.mark.parametrize("line,name,want", [
    ("The Co is engaged in the manufacturing of cement of various kinds and also has a presence in the jute goods industry.",
     "Birla Corporation Ltd", "Birla Corporation makes cement of various kinds and also has a presence in the jute goods industry."),
    ("ACC Limited (incorporated in 1936), a member of the Adani Group, is principally engaged in the business of manufacturing and selling of "
     "Cement and Ready Mix Concrete", "ACC Ltd", "ACC, a member of the Adani Group, makes and sells cement and ready mix concrete."),
    ("Ramco Cements Ltd is engaged in manufacture of cement, Ready Mix Concrete (RMC) and Dry mortar products.", "The Ramco Cements Ltd",
     "The Ramco Cements makes cement, ready mix concrete and dry mortar products."),
    ("We design, develop and sell analog chips for our customers.", "Foo Semi Inc", "Foo Semi designs, develops and sells analog chips for "
     "its customers."),
    ("Jammu & Kashmir Bank (J&K Bank), incorporated in Jammu & Kashmir, India, is a publicly held banking company engaged in providing "
     "banking services.", "Jammu and Kashmir Bank Ltd", "Jammu and Kashmir Bank, incorporated in Jammu & Kashmir, India, is a publicly held "
     "banking company that provides banking services."),
])
def test_a_line_is_said_plainly_of_the_company_by_its_printed_name(line, name, want):
    got = B._sentences_ok(line, name, None, 240)
    assert got == want
    assert B.weak(got, name) == ""


@pytest.mark.parametrize("line,name", [
    ("UltraTech Cement is engaged in the manufacturing and sale of Cement and Cement related product primarily across globe", "UltraTech Cement Ltd"),
    ("Ambuja Cements Ltd. is among the leading cement companies in India. It is a member of the Adani Group.", "Ambuja Cements Ltd"),
    ("Margo Finance Ltd is engaged in Investment activities.", "Margo Finance Ltd"),
    ("South Indian Bank was the first scheduled bank amongst the private banks in Kerala.", "South Indian Bank Ltd"),
    ("Incorporated in 1999, Adani Wilmar Ltd deals in edible oil and food products.", "AWL Agri Business Ltd"),
    ("NVIDIA has a platform strategy that creates value for the markets we serve.", "NVIDIA Corp"),
])
def test_boilerplate_garbled_puffery_history_first_person_and_another_name_print_nothing(line, name):
    assert B._sentences_ok(line, name, None, 240) == ""


def test_d6_reads_the_new_weak_reasons():
    assert "garbled" in B.weak("UltraTech Cement makes cement primarily across globe.", "UltraTech Cement Ltd")
    assert "opener" in B.weak("The Co is engaged in making cement.", "X Ltd")
    assert "we" in B.weak("We make chips.", "X Inc")


# ---------- 3. the scatter ----------
def _dense():
    import random
    rnd = random.Random(4)
    pts = [{"name": f"Company number {i}", "x": rnd.gauss(5, 3), "y": rnd.gauss(12, 4), "size": 100 - i, "group": "A" if i % 2 else "B"}
           for i in range(40)]
    pts.append({"name": "Far grower", "x": 210.0, "y": 15.0, "size": 1, "group": "A"})
    return pts


def test_a_dense_scatter_names_only_where_clear_and_l5_finds_nothing():
    sc = points.margin_growth(_dense(), w=9.0, h=3.6)
    assert mark_overlaps(sc) == []
    assert [f for f in check_scene(sc) if f.code == "L5"] == []
    assert any("Far grower" in n for n in sc.meta["named"])                       # off the scale: on the edge, named with its figure


def test_l5_fires_on_a_label_over_a_dot_and_on_crossing_leaders():
    sc = Scene(4, 3, kind="margin_growth")
    sc.circle(1.0, 1.0, 0.05, "#000000")
    sc.text(0.9, 0.95, 1.0, "Over the dot", 11, role="label")
    sc.line(0.0, 0.0, 2.0, 2.0, "#999999", 0.5, role="leader")
    sc.line(0.0, 2.0, 2.0, 0.0, "#999999", 0.5, role="leader")
    msgs = mark_overlaps(sc)
    assert any("covers a dot" in m for m in msgs) and any("cross" in m for m in msgs)


# ---------- 4. the treemap ----------
def test_every_treemap_tile_is_named_or_folded_into_other_named_in_a_line():
    items = [{"name": n, "value": v} for n, v in (("Hospitals", 60.0), ("Diagnostics", 20.0), ("Pharmacy", 8.0), ("Insurance", 5.0),
                                                   ("Clinics", 3.0), ("Labs abroad", 2.0), ("Others", 2.0))]
    sc = multiples.treemap(items, w=3.6, h=3.0)
    assert D.treemap_unlabelled(sc) == ""
    assert not sc.meta.get("key")
    if sc.meta.get("other"):
        note = " ".join(" ".join(t.lines) for t in sc.items if getattr(t, "role", "") == "note")
        assert all(n in note for n in sc.meta["other"])


def test_d11_fires_on_a_numbered_treemap():
    sc = Scene(3, 3, kind="treemap")
    sc.meta["key"] = ["1. Diagnostics 8.4%"]
    assert "numbered" in D.treemap_unlabelled(sc)


# ---------- 5. what the read-through found ----------
def test_a_quarter_missing_from_the_series_breaks_the_line():
    from app.theme_engine.docs.sections.lens import _gaps
    assert _gaps(["Sep 2025", "Mar 2026", "Jun 2026"]) == ["Sep 2025", "Dec 2025", "Mar 2026", "Jun 2026"]


def test_an_amount_never_wraps_away_from_its_unit():
    assert "₹20,433 cr" in ms.words("23 companies counted, revenue ₹20,433 cr")
    assert all(not ln.endswith("₹1.04") for ln in ms.wrap("a market value of ₹1.04 lakh cr in all", 11, 1.6))


def test_a_lenders_cover_prints_return_on_assets_and_banks_show_nii_growth():
    from app.theme_engine.docs.sections.base import Ctx
    from app.theme_engine.docs.sections.overview import kpi_tiles
    from tests.theme_engine import r2b_fixtures as F
    model, about = F.golden("private-banks")
    labels = [t["label"] for t in kpi_tiles(Ctx(model=model, kind="analysis"))]
    assert "Median return on assets" in labels and "Median EBITDA margin" not in labels
    rows = {k["id"]: k for k in model.lens.kpi_status["banks"]}
    assert rows["nii_growth"]["status"] == "populated"
