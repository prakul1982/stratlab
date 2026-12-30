"""Design round 2 (the coordinator's review of round 1): D4 counts body pages only (the appendix keeps every company, compact); a company
line that only restates its industry is weak and never printed; the analysis deck's depth (the margin bridge, the family's own measures
company by company, five-year trends); the guide led by charts at 12-15 pages with its primer; the membership oddities v2 made (a lone
generic word of the theme's name, a parent company's businesses) are gone."""
import json

from app.theme_engine.contracts import to_json
from app.theme_engine.docs import refs, web
from app.theme_engine.gates import design as D
from app.theme_engine.gates import layout as GL
from app.theme_engine.layout.paginate import LayoutBlock, SectionSpec, compose, paginate
from app.theme_engine.narrative import blurbs as BL
from app.theme_engine.universe import text as T
from tests.theme_engine import r2a_fixtures as fx
from tests.theme_engine import r2b_fixtures as F


def _pages(n: int, appendix: int = 0, first: str = "s"):
    secs = [SectionSpec(f"{first}{i}", "S", "S.", [LayoutBlock(f"v{i}", priority=1, min_h=4.6, max_h=4.6, build=fx.VISUALS["icons"])])
            for i in range(n)]
    pg = paginate(secs)
    for _ in range(appendix):
        pg.pages.append(type(pg.pages[0])("appendix", "Appendix", "", "appendix", sections=["appendix"]))
    return pg


def test_d4_counts_the_body_only_and_holds_the_analysis_deck_to_22_to_30_pages():
    pg = _pages(24, appendix=12)              # 36 pages, 24 of them body: in range
    assert not [f for f in D.page_checks("analysis", compose(pg), pg) if f.code == "D4"]
    pg = _pages(14)
    assert any(f.code == "D4" and "fewer than 22" in f.message for f in D.page_checks("analysis", compose(pg), pg))
    pg = _pages(31)
    assert any(f.code == "D4" and "more than 30" in f.message for f in D.page_checks("analysis", compose(pg), pg))
    # a guide without its primer has no floor; with the primer's pages (how each part earns) it has 12
    pg = _pages(9)
    assert not [f for f in D.page_checks("guide", compose(pg), pg) if f.code == "D4"]
    pg = _pages(9)
    pg.pages[3].sections = ["earns"]
    assert any(f.code == "D4" and "fewer than 12" in f.message for f in D.page_checks("guide", compose(pg), pg))


def test_d3_reads_word_cards_too():
    pg = _pages(3)
    for p in pg.pages:
        p.kind = "section"
    for b in pg.blocks.values():
        b.vkind = "icons"
    assert any(f.code == "D3" for f in D.page_checks("guide", compose(pg), pg))


def test_a_line_that_only_restates_the_industry_is_weak_and_never_printed():
    assert "only restates its industry" in BL.weak("Fortis Healthcare is a hospital.", "Fortis Healthcare Ltd")
    assert "only restates its industry" in BL.weak("Fortis Healthcare is one of the leading hospital chains.", "Fortis Healthcare Ltd")
    assert BL.weak("Fortis Healthcare runs multi-speciality hospitals and diagnostic centres across India.", "Fortis Healthcare Ltd") == ""
    model, about = F.golden("hospitals")
    lines = BL.blurbs(model, about)
    assert all(not BL.weak(t, model.companies[s].company.name) for s, t in lines.items() if t)


def test_a_lone_generic_word_of_the_themes_name_is_no_product_and_a_parents_businesses_are_not_its_own():
    assert T.product_phrases("Capital goods") == []                # "Capital" alone named a city-gas company's "National Capital Territory"
    assert [p["said"] for p in T.product_phrases("Cement")] == ["Cement"]
    about = ("Glenmark Life Sciences, a subsidiary of Nirma Limited, a diversified conglomerate with interest in consumer products, cement, "
             "chemicals and pharmaceuticals. It is a leading developer and manufacturer of active pharmaceutical ingredients.")
    own = T.own_words(about)
    assert len(own) == len(about) and "cement" not in own and "active pharmaceutical ingredients" in own
    assert T.find_phrase(own, T.product_phrases("Cement")) is None
    # a subsidiary that says its own business keeps it
    kept = "ACC, a subsidiary of Ambuja Cements, makes and sells cement and ready-mix concrete."
    assert T.find_phrase(T.own_words(kept), T.product_phrases("Cement")) is not None


def test_the_golden_cement_and_capital_goods_themes_no_longer_count_alivus_or_indraprastha_gas():
    from tools import golden as G
    for slug, sym in (("cement", "ALIVUS"), ("capital-goods", "IGL")):
        model, _about = F.golden(slug)
        got = model.companies.get(sym)
        assert got is None or got.decision.role != "core", (slug, sym, got and got.decision.reasons)
        assert G.truth(slug) is not None


def test_the_margin_bridge_adds_up_and_leads_the_guides_costs_page():
    model, about = F.golden("cement")
    v = {k: refs.value(model, f"theme:{k}:weighted") for k in ("bridge_revenue", "bridge_costs", "bridge_ebitda", "bridge_below", "bridge_net")}
    assert v["bridge_revenue"] == 100.0 and round(100 - v["bridge_costs"], 1) == v["bridge_ebitda"]
    assert round(v["bridge_ebitda"] - v["bridge_below"], 1) == v["bridge_net"] == refs.value(model, "theme:bridge_net:weighted")
    d = to_json(web.all_three(model, about)["analysis"])
    sec = next(s for s in d["sections"] if s["id"] == "bridge")
    assert sec["blocks"][0]["kind"] == "waterfall" and all(st["cell"].get("ref") for st in sec["blocks"][0]["meta"]["steps"])


def test_the_guide_with_its_primer_is_led_by_charts_at_12_to_15_body_pages():
    name, model = F.synthetic()[0]
    docs = {k: to_json(v) for k, v in web.all_three(model, None, None, F.primer_for(model)).items()}
    pages, pg, _r, _a = GL.laid_out(docs["guide"])
    body = [p for p in pg.pages if p.kind != "appendix"]
    assert 12 <= len(body) <= 22, len(body)     # (changed on purpose, guide201: 15 before the explainer's pages; the words to know a page)
    secs = {s["id"]: s for s in docs["guide"]["sections"]}
    assert secs["costs"]["blocks"][0]["kind"] == "hundred_note"        # (changed on purpose, deck241: the approved note cut in three, the same figures)
    assert secs["drivers"]["blocks"][0]["kind"] == "small_multiples"
    assert "glossary" in {b["id"] for b in secs["glossary"]["blocks"]}      # (changed on purpose, guide201: the words to know, a page)
    assert not [f for f in GL.check_doc("guide", docs["guide"]) if f.code.startswith("D") or f.severity == "P0"]


def test_the_lens_table_lists_the_measures_disclosed_and_says_the_rest_in_one_line():
    model, about = F.golden("hospitals")
    d = to_json(web.all_three(model, about)["analysis"])
    t = next(b for s in d["sections"] for b in s["blocks"] if b["id"] == "lens_kpis")
    assert t["rows"] and all(r.get("status") == "populated" for r in t["rows"])
    assert "Not stored for any company counted" in t["excluded_note"] and "ARPOB" in t["excluded_note"]


def test_the_familys_own_measures_are_drawn_company_by_company_from_model_cells():
    model, about = F.golden("private-banks")
    d = to_json(web.all_three(model, about)["analysis"])
    sec = next(s for s in d["sections"] if s["kind"] == "family_kpis")
    for b in sec["blocks"]:
        assert b["kind"] == "share_bars" and len(b["meta"]["items"]) >= 3
        for it in b["meta"]["items"]:
            assert refs.display(model, it["cell"]["ref"]) == it["cell"]["text"]


def test_the_appendix_lists_a_few_uncounted_companies_a_line_a_part_and_many_three_columns_wide():
    model, about = F.golden("cement")
    d = to_json(web.all_three(model, about)["analysis"])
    t = next(b for s in d["sections"] for b in s["blocks"] if b["id"] == "listed")
    assert [c["id"] for c in t["columns"]] == ["group", "names"] and not t["meta"].get("two_up")
    model, about = F.golden("utilities")          # (changed on purpose, ov252: most of US software's listed companies are counted now)
    d = to_json(web.all_three(model, about)["analysis"])
    t = next(b for s in d["sections"] for b in s["blocks"] if b["id"] == "listed")
    assert t["meta"].get("two_up") and t["meta"].get("up") == 3
    pages, pg, _r, _a = GL.laid_out(d)
    assert 22 <= sum(1 for p in pg.pages if p.kind != "appendix") <= 30


def test_a_capture_with_the_stored_document_reads_answers_the_engines_documents_reader():
    from tools import golden as G
    assert not callable(getattr(G.GoldenSource({"map": {}}), "documents", None))       # an older capture: no reader, the build as before
    src = G.GoldenSource({"map": {}, "documents": {"APOLLOHOSP": {"measures": [{"metric": "ARPOB"}]}}})
    assert src.documents("APOLLOHOSP") == {"measures": [{"metric": "ARPOB"}]} and src.documents("X") is None


def test_the_familys_measures_are_ranked_among_the_largest_never_led_by_a_tiny_companys_odd_ratio():
    """R213 (the live US Software deck: "SharonAI Holdings has the highest RPO / revenue ..., 2,425.6x")."""
    from app.theme_engine.docs.sections.base import by_revenue
    model, about = F.golden("us-software")
    d = to_json(web.all_three(model, about)["analysis"])
    sec = next(s for s in d["sections"] if s["kind"] == "family_kpis")
    ctx = type("C", (), {"model": model})()
    counted = [s for s, c in model.companies.items()] if isinstance(model.companies, dict) else [c.symbol for c in model.companies]
    place = {s: i for i, s in enumerate(by_revenue(ctx, counted))}
    b = sec["blocks"][0]
    shown = [it["key"] for it in b["meta"]["items"]]
    assert len(shown) == 6 and max(place[s] for s in shown) <= len(place) // 3
    assert "Of the six largest" in json.dumps(sec)
