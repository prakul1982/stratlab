"""int199: the polish on guide201's explainer and lens200's units, as global rules: the step flow's title reads as a sentence, a list in a
sentence is joined properly (items holding their own "and" kept whole), and a lens measure's money unit follows the market."""
from __future__ import annotations

from app.theme_engine import files
from app.theme_engine.docs import fmt
from app.theme_engine.lens import library as L
from app.theme_engine.narrative.text import join_and
from tests.theme_engine import guide201_fixtures as G
from tests.theme_engine import r2b_fixtures as F


def test_a_list_is_joined_with_commas_and_one_and_and_items_with_their_own_and_are_kept_whole():
    assert join_and(["a"]) == "a" and join_and([]) == ""
    assert join_and(["grey cement", "ready-mix concrete", "clinker"]) == "grey cement, ready-mix concrete and clinker"
    assert join_and(["households", "offices and shops", "builders and projects"]) == "households; offices and shops; and builders and projects"
    assert join_and(["patients and families", "insurers"]) == "patients and families, and insurers"
    assert " and builders and projects" not in join_and(["households", "offices and shops", "builders and projects"]).replace("; and", ";")


def _heads(slug: str) -> dict:
    model, about = F.golden(slug)
    spec = files.document(model, "guide", about, G.primer(slug))
    return {s["id"]: s.get("headline") or "" for s in spec["sections"]}


def test_the_step_flow_title_names_what_is_made_and_counts_its_steps_in_words():
    h = _heads("cement")
    assert h["making"] == "How grey cement is made and reaches its buyers, in seven steps"
    assert "starting with" not in h["making"] and "step by step" not in h["making"]
    assert "bought by home builders; builders and contractors; and government projects" in h["makes"]
    ac = _heads("air-conditioners")
    assert ac["making"] == "How room air conditioners are made and reach their buyers, in six steps"
    assert "households; offices and shops; and builders and projects" in ac["makes"]
    assert "shops and builders" not in ac["makes"]


def test_a_service_says_whom_it_serves():
    assert _heads("private-banks")["making"] == "How private banks serve households and small businesses, in five steps"


def test_a_lens_money_unit_follows_the_market():
    assert L.local_unit("₹", "US") == "$" and L.local_unit("₹ crore", "US") == "$ million" and L.local_unit("₹ a sq ft", "US") == "$ a sq ft"
    assert L.local_unit("₹ lakh a year", "US") == "$ thousand a year"
    for u in ("₹", "₹ crore", "₹ a sq ft", "%", "$ a barrel"):
        assert L.local_unit(u, "IN") == u
    for u in ("%", "days", "million", "$ million", "$ a barrel"):
        assert L.local_unit(u, "US") == u
    # a dollar form prints as the lens file's rupee form does (a rate a unit is a whole number, never "$… mn")
    for u in L.UNIT_KIND:
        assert fmt.kind_of("x_kpi", unit=L.local_unit(u, "US")) == fmt.kind_of("x_kpi", unit=u), u
    k = L.get("retail").kpi("aov") or next(k for k in L.get("retail").kpis if k.unit == "₹")
    assert L.local_kpi(k, "US").unit == "$" and L.local_kpi(k, "IN") is k


def test_a_us_company_deck_names_its_retail_measures_in_dollars():
    from app.company_engine.docs.sections import lens as CL
    from app.company_engine.figures import sector
    from app.theme_engine.contracts import CompanyFigures
    fig = CompanyFigures.model_validate({"symbol": "X", "region": "US"}) if hasattr(CompanyFigures, "model_validate") else None
    lz, _ = sector.company_lens(fig, "retail", False, False, "US", "X")
    units = {k.id: k.unit for k in lz.kpis}
    # (changed on purpose, R211: a US retailer has its US lens: comparable sales, shops, sales a square foot)
    assert "₹" not in "".join(units.values()) and "$ a square foot" in units.values() and "comps" in units
    lz_in, _ = sector.company_lens(fig, "retail", False, False, "IN", "X")
    assert "₹" in {k.unit for k in lz_in.kpis}
    assert CL.family_measures("retail")          # the lens file itself stays in rupees
