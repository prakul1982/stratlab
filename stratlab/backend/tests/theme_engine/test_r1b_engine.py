"""Release 1 builder B: figures, the model's aggregates, the gates, compat and serving (plan rev 2, sections 2, 3, 5, 6 and builder B's
release 1 items). Aggregates are checked against figures worked out by hand; compat by running today's deck and guide renderers on its
output; the leak test as plan section 6 states it."""
import os

import pytest

from app.intel import theme_data as D
from app.theme_engine import compat, hashing, pipeline, serve, store
from app.theme_engine.contracts import (Company, CompanyFigures, Evidence, FigureValue, LayerDef, Membership, MembershipDecision, Parent,
                                        Period, Quarter, Segment, SourceRef, to_json)
from app.theme_engine.figures import bounds, market_value, quarters, sector_kpis, working_capital
from app.theme_engine.figures.facts import read_piece
from app.theme_engine.gates import figures as GF
from app.theme_engine.gates import membership as GM
from app.theme_engine.gates.run import grade, run_gates
from app.theme_engine.model import aggregates as A
from app.theme_engine.model.build import build_model
from tests.test_theme1 import TODAY, facts

WHEN = "2026-12-11T00:00:00+00:00"


def fv(key, v, state="ok", unit="%", label="Mar 2026", **kw):
    return FigureValue(key=key, value=v, state=state, unit=unit, period=Period(label=label), source=SourceRef(kind="page"), **kw)


# ---------- aggregates against hand-computed figures ----------
def test_a_median_counts_only_ok_figures_and_names_every_one_left_out():
    vals = {"A": fv("ebitda", 10.0), "B": fv("ebitda", 20.0), "C": fv("ebitda", 40.0), "D": fv("ebitda", 300.0, "not_meaningful"),
            "E": fv("ebitda", None, "unavailable"), "F": None}
    a = A.median("layer:x", "ebitda", vals)
    assert (a.id, a.value, a.n, a.of, a.members) == ("layer:x:ebitda:median", 20.0, 3, 6, ["A", "B", "C"])
    assert {e.symbol: e.why.split(" ")[0] for e in a.excluded} == {"D": "not_meaningful", "E": "unavailable", "F": "no"}
    assert a.extra == {"min": 10.0, "max": 40.0}
    ten = A.median("theme", "pe", {f"S{i}": fv("pe", float(i + 1), unit="x") for i in range(10)})   # 1..10
    assert ten.value == 5.5 and ten.extra["p10"] == 1.9 and ten.extra["p90"] == 9.1


def test_a_weighted_margin_is_ebitda_over_revenue_of_the_members_with_both():
    a = A.weighted("theme", "ebitda", {"A": 100.0, "B": 300.0, "C": None}, {"A": fv("ebitda", 10.0), "B": fv("ebitda", 30.0), "C": fv("ebitda", 50.0)})
    assert a.value == 25.0 and a.members == ["A", "B"] and [e.symbol for e in a.excluded] == ["C"]     # (10 + 90) / 400


def test_growth_together_needs_consecutive_years_and_enough_of_the_revenue():
    h = {"A": [fv("sales", 100.0, unit="", label="Mar 2025"), fv("sales", 110.0, unit="", label="Mar 2026")],
         "B": [fv("sales", 300.0, unit="", label="Mar 2025"), fv("sales", 330.0, unit="", label="Mar 2026")],
         "C": [fv("sales", 50.0, unit="", label="Mar 2023"), fv("sales", 60.0, unit="", label="Mar 2026")]}
    g = A.growth("theme", "revenue", h, 1)
    assert g.value == 10.0 and g.members == ["A", "B"] and g.extra["cover"] == 88        # 440/400; 440 of 500
    h["B"] = h["B"][:1]
    assert A.growth("theme", "revenue", h, 1).value is None                             # 110 of 160: under 70%


def test_a_margin_series_is_of_the_same_companies_every_year():
    s = {"A": [fv("sales", 100.0, label=y) for y in ("Mar 2024", "Mar 2025", "Mar 2026")],
         "B": [fv("sales", 300.0, label=y) for y in ("Mar 2025", "Mar 2026")]}
    m = {"A": [fv("ebitda", v, label=y) for v, y in ((5.0, "Mar 2024"), (10.0, "Mar 2025"), (20.0, "Mar 2026"))],
         "B": [fv("ebitda", v, label=y) for v, y in ((30.0, "Mar 2025"), (40.0, "Mar 2026"))]}
    sr = A.margin_series("theme", "ebitda", s, m)
    assert [(p.label, p.value) for p in sr.points] == [("Mar 2025", 25.0), ("Mar 2026", 35.0)] and sr.members == ["A", "B"]


def test_quarter_series_seasonality_and_top_share():
    def qs(vals):
        ends = ["2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"]
        return [Quarter(period_end=e, label="", sales=v) for e, v in zip(ends, vals)]
    q = {"A": qs([10, 40, 30, 20]), "B": qs([20, 40, 20, 20])}
    sr = A.quarter_series("theme", "quarter_sales", q)
    assert [(p.label, p.value) for p in sr.points] == [("Dec 2025", 30), ("Mar 2026", 80), ("Jun 2026", 50), ("Sep 2026", 40)]
    assert A.seasonality(q) == {"Q1": 40.0, "Q2": 25.0, "Q3": 20.0, "Q4": 15.0, "n": 2}
    t = A.top_share("theme", "cap", {"A": 50.0, "B": 30.0, "C": 15.0, "D": 5.0, "E": None})
    assert t.value == 95.0 and t.members == ["A", "B", "C"]


# ---------- figures ----------
def test_quarters_are_labelled_from_their_period_end_and_only_the_last_eight_kept():
    f = {"quarters": [{"quarter": f"{m} {y}", "sales": 10.0 * i, "profit": 1.0, "sales_yoy": 5.0}
                      for i, (m, y) in enumerate([("Sep", 2024), ("Dec", 2024), ("Mar", 2025), ("Jun", 2025), ("Sep", 2025), ("Dec", 2025),
                                                  ("Mar", 2026), ("Jun", 2026), ("September", 2026)])] + [{"quarter": "Q2 FY27", "sales": 1.0}]}
    got = quarters.quarters_of(f, rate=2.0)
    assert len(got) == 8 and got[-1].period_end == "2026-09-30" and got[-1].label == "Sep 2026" and got[-1].sales == 160.0
    bad = quarters.quarters_of({"quarters": [{"quarter": "Q2 FY27", "sales": 1.0}]})
    assert bad[0].state == "check" and bad[0].period_end is None


def test_the_ops_profile_follows_the_lens_family_never_the_company_words():
    assert sector_kpis.profile_for("hospitals") == "hospital" and sector_kpis.profile_for("cement") == "cement"
    for fam in ("chemicals", "pharma", "textiles", ""):
        assert sector_kpis.profile_for(fam) is None
    assert sector_kpis.ops_for("chemicals", ["A"], "IN", lambda s, q: 1 / 0)["A"].profile is None      # nothing read


def test_working_capital_is_unavailable_until_the_ratios_table_is_kept():
    wc = working_capital.working_capital({"years": []}, SourceRef(kind="page"))
    assert set(wc) == {"inventory_days", "receivable_days", "payable_days", "ccc", "fixed_assets"} and all(v.state == "unavailable" for v in wc.values())


def test_family_bounds_make_a_figure_not_meaningful_and_flag_the_unusual():
    got = bounds.apply({"ebitda": fv("ebitda", 140.0), "roe": fv("roe", 120.0), "net": fv("net", 12.0)}, "", {})
    assert got["ebitda"].state == "not_meaningful" and got["roe"].state == "ok" and any("F4" in x for x in got["roe"].flags)
    assert bounds.apply({"roe": fv("roe", 70.0)}, "banks")["roe"].state == "not_meaningful"


def test_market_value_falls_back_to_the_index_and_a_total_missing_a_large_member_is_incomplete():
    miss = fv("cap", None, "unavailable", unit="₹ crore")
    got = market_value.with_fallback(miss, {"market_cap": 500.0, "price_at": "2026-12-10"}, "X", "IN")
    assert got.value == 500.0 and got.state == "ok" and got.source.kind == "index"
    assert market_value.completeness({"A": 1.0, "B": 2.0, "C": 3.0, "D": None}, {"A": 10, "B": 20, "C": 30, "D": 400}) == (False, ["D"])
    assert market_value.completeness({"A": 1.0, "B": 2.0, "C": 3.0, "D": 4.0, "E": None}, {"A": 100, "B": 200, "C": 300, "D": 400, "E": 1})[0]


def test_a_company_figures_carry_states_from_the_validated_row():
    from app.theme_engine.figures.company import company_figures
    f = {"FZ": facts("FZ", "Fert Ltd", [2000, 2100, 2200, 2300], [7, 7, 7, 7], [60, 70, 80, 300], cap=20000, pe=11.0)}
    cf = company_figures("IN", "FZ", read_piece("IN", "FZ", f.get), "")
    assert cf.figures["revenue"].value == 2300 and cf.figures["revenue"].state == "ok"
    assert cf.figures["net"].state in ("one_off", "check")          # 13% net on a 7% EBITDA margin: never counted
    assert cf.piece_hash.startswith("sha256:") and cf.figures["revenue"].source.hash == cf.piece_hash
    assert [h.period.label for h in cf.history["sales"]] == ["Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026"]
    none = company_figures("IN", "ZZ", read_piece("IN", "ZZ", lambda s: None), "")
    assert none.figures["revenue"].state == "unavailable" and none.legacy_row is None


# ---------- the model ----------
def theme(extra_decisions=(), extra_companies=None, layers=None):
    """A small theme: two layers of three makers each, figures from synthetic pages."""
    pages, decs, comps = {}, [], {}
    for li, lid in enumerate(("cells", "packs")):
        for i in range(3):
            s = f"{lid[:2].upper()}{i}"
            pages[s] = facts(s, f"{lid} co {i}", [1000 + 100 * i, 1100 + 100 * i, 1200 + 100 * i, 1300 + 100 * i], [10 + i, 11 + i, 12 + i, 13 + i + li],
                             [80, 90, 100, 110 + i], cap=10000 * (i + 1) + li * 1000, pe=20.0 + i)
            decs.append(MembershipDecision(symbol=s, role="core", layer_id=lid, confidence="high",
                                           evidence=[Evidence(kind="description_quote", text=f"makes {lid}")]))
            comps[s] = Company(symbol=s, region="IN", name=f"{lid} co {i}")
    for d, page, c in extra_decisions:
        decs.append(d)
        if page:
            pages[d.symbol] = page
        comps[d.symbol] = c or Company(symbol=d.symbol, region="IN", name=d.symbol)
    comps.update(extra_companies or {})
    mem = Membership(theme_id="batteries", region="IN", name="Batteries", decisions=decs,
                     layers=layers or [LayerDef(id="cells", name="Cell makers", order=0), LayerDef(id="packs", name="Pack makers", order=1)])
    return mem, comps, pages


def built(mem, comps, pages, st=None):
    src = D.Sources(TODAY, facts=pages.get)
    return pipeline.run("IN", mem.name, {"sector": mem.name}, None, src, pages.get, None, st or store.Store(store.MemoryBackend()),
                        built_at=WHEN, membership=(mem, comps))


def test_the_model_counts_core_members_and_its_sums_add_up_by_hand():
    mem, comps, pages = theme()
    b = built(mem, comps, pages)
    ag = b.model.aggregates
    assert ag["theme:members:count"].value == 6
    assert ag["layer:cells:revenue:sum"].value == 1300 + 1400 + 1500 and ag["theme:revenue:sum"].value == 4200 + 4200
    assert ag["layer:cells:cap:sum"].value == 60000 and ag["layer:cells:cap:sum"].complete
    assert ag["layer:cells:ebitda:median"].value == 14.0 and ag["layer:packs:ebitda:median"].value == 15.0
    assert ag["layer:cells:pe:median"].value == 21.0
    # (changed on purpose, r1m item 5: this hand-built theme reads no must-consider list, so M7 tests nothing and the grade says so)
    assert b.report.passed and b.report.grade == "incomplete" and b.report.score >= 85
    assert [x.split(":")[0] for x in b.report.incomplete] == ["must-lists"]


def test_low_confidence_adjacent_and_suppliers_are_listed_never_counted():
    p = facts("SUP", "Supplier", [9000] * 4, [30] * 4, [900] * 4, cap=90000)
    extra = [(MembershipDecision(symbol="SUP", role="supplier", layer_id="cells", confidence="high"), p, None),
             (MembershipDecision(symbol="LOW", role="core", layer_id="cells", confidence="low"), facts("LOW", "Low", [9000] * 4, [30] * 4, [900] * 4), None)]
    mem, comps, pages = theme(extra)
    b = built(mem, comps, pages)
    assert b.model.aggregates["layer:cells:revenue:sum"].value == 4200
    cells = next(x for x in b.model.layers if x.def_.id == "cells")
    assert sorted(cells.adjacent) == ["LOW", "SUP"] and "SUP" not in cells.members


def test_a_conglomerate_counts_by_its_segment_and_a_subsidiary_is_netted():
    big = facts("GRP", "Group", [10000] * 4, [20] * 4, [1000] * 4, cap=100000)
    sub = facts("SUBX", "Sub", [500, 500, 500, 600], [12] * 4, [50] * 4, cap=5000)
    extra = [(MembershipDecision(symbol="GRP", role="conglomerate_segment", layer_id="cells", confidence="high",
                                 evidence=[Evidence(kind="segment", text="Batteries")]), big,
              Company(symbol="GRP", region="IN", name="Group", segments=[Segment(name="Batteries", share_pct=20.0), Segment(name="Cement", share_pct=80.0)])),
             (MembershipDecision(symbol="SUBX", role="core", layer_id="cells", confidence="high", evidence=[Evidence(kind="description_quote", text="cells")]),
              sub, Company(symbol="SUBX", region="IN", name="Sub", parent=Parent(symbol="CE0", pct=60.0)))]
    mem, comps, pages = theme(extra)
    b = built(mem, comps, pages)
    rev = b.model.aggregates["layer:cells:revenue:sum"]
    assert rev.value == 4200 + 2000                         # the group's 20% segment; the subsidiary inside its parent's revenue
    assert rev.extra["attributed"] == {"GRP": "Batteries"} and rev.extra["netted"][0]["symbol"] == "SUBX"
    assert "GRP" not in b.model.aggregates["layer:cells:ebitda:median"].members      # never a whole-company margin
    cap = b.model.aggregates["layer:cells:cap:sum"]
    assert cap.value == 10000 + 20000 + 30000 - 0.6 * 5000 + 5000 + 20000
    assert not [f for f in b.report.findings if f.code in ("F5", "F6")]


def test_a_layer_under_its_floor_is_a_list_with_no_figures():
    mem, comps, pages = theme(layers=[LayerDef(id="cells", name="Cell makers", min_members=4), LayerDef(id="packs", name="Pack makers")])
    b = built(mem, comps, pages)
    cells = next(x for x in b.model.layers if x.def_.id == "cells")
    assert cells.aggregate_ids == ["layer:cells:members:count"] and b.model.aggregates["layer:cells:members:count"].extra["list_only"]
    assert b.model.aggregates["theme:revenue:sum"].value == 8400           # still in the theme's totals
    assert not GM.m5(mem, b.model)


# ---------- gates ----------
def test_membership_gates_block_a_bad_quote_a_counted_supplier_and_a_layer_with_figures_under_its_floor():
    mem, comps, pages = theme()
    b = built(mem, comps, pages)
    assert GM.m1(mem, {"CE0": "The company makes cells for phones."}) == []
    assert GM.m1(mem, {"CE0": "The company runs hotels."})[0].severity == "P0"
    sup = mem.model_copy(update={"decisions": mem.decisions + [MembershipDecision(symbol="X", role="supplier", layer_id="cells", confidence="high")]})
    assert GM.m8(sup) == []                                   # a supplier is never counted() at all
    model = b.model.model_copy(deep=True)
    model.layers[0].def_.min_members = 5
    assert GM.m5(mem, model)[0].code == "M5"
    other = mem.model_copy(update={"layers": mem.layers + [LayerDef(id="other", name="Other")],
                                   "decisions": [d.model_copy(update={"layer_id": "other"}) if d.symbol == "PA0" else d for d in mem.decisions]})
    assert {f.code for f in GM.m3(other, None)} == {"M3"}      # 1 of 6 in "Other", and with no reason
    acr = Membership(theme_id="ac", region="IN", name="Air conditioners (AC)", layers=[LayerDef(id="a", name="Conditioning consumer ac sellers")])
    assert GM.m10(acr)[0].code == "M10"


def test_figures_gates_block_an_old_piece_a_whole_conglomerate_an_unnetted_parent_and_a_filing_date_label():
    mem, comps, pages = theme()
    b = built(mem, comps, pages)
    assert GF.f1(b.figures, {**b.pieces, "CE0": "sha256:newer"})[0].code == "F1"
    model = b.model.model_copy(deep=True)
    model.companies["CE1"].decision.role = "conglomerate_segment"
    assert GF.f5(model)[0].code == "F5"
    model = b.model.model_copy(deep=True)
    model.companies["CE1"].company.parent = Parent(symbol="CE0", pct=55.0)
    assert GF.f6(model)[0].code == "F6"
    model = b.model.model_copy(deep=True)
    model.companies["CE0"].figures.quarters = [Quarter(period_end="2026-09-30", label="Nov 2026", sales=1.0)]
    assert GF.f8(model)[0].code == "F8"
    model = b.model.model_copy(deep=True)
    model.companies["CE2"].figures.figures["cap"] = fv("cap", None, "unavailable", unit="₹ crore")
    model.companies["CE2"].figures.figures["revenue"] = fv("revenue", 99999.0, unit="₹ crore")
    assert GF.f2(model)[0].code == "F2"                       # the cap total said complete, missing its largest member's value


def test_the_grade_follows_the_counts_and_any_p0_is_an_f():
    from app.theme_engine.contracts import Finding
    p1 = [Finding(code="F4", severity="P1")] * 2
    assert (grade(p1).score, grade(p1).grade) == (94, "B")
    assert grade(p1 + [Finding(code="F1", severity="P0")]).grade == "F" and not grade([Finding(code="F1", severity="P0")]).passed
    assert grade([]).grade == "A" and grade([Finding(code="M6", severity="P1")] * 11).grade == "F"


# ---------- no leak (plan 6): A, then B sharing a company, then A again ----------
def test_a_theme_built_again_after_another_sharing_its_company_is_byte_identical():
    st = store.Store(store.MemoryBackend())
    mem_a, comps_a, pages = theme()
    first = built(mem_a, comps_a, pages, st)
    shared = MembershipDecision(symbol="CE0", role="core", layer_id="x", confidence="high", evidence=[Evidence(kind="description_quote", text="cells")])
    mem_b = Membership(theme_id="phones", region="IN", name="Phones", layers=[LayerDef(id="x", name="Phone parts", family="hospitals", min_members=1)],
                       decisions=[shared])
    other = built(mem_b, {"CE0": comps_a["CE0"]}, pages, st)
    assert other.model.aggregates["theme:revenue:sum"].value == 1300
    again = built(mem_a, comps_a, pages, st)
    assert hashing.canonical(first.model) == hashing.canonical(again.model)
    assert hashing.model_hash(first.model) == hashing.model_hash(again.model)


# ---------- compat: every key the v1 renderers read ----------
def test_compat_fills_every_key_of_the_dive_without_a_v1_dive():
    mem, comps, pages = theme()
    b = built(mem, comps, pages)
    dive = compat.model_to_dive(b.model, "IN")
    assert set(compat.DIVE_KEYS + compat.ROUTE_KEYS) <= set(dive)
    assert dive["company_wide"] == [] and dive["members"] == 6 and dive["sections"]["size"]["total_cap"] == b.model.aggregates["theme:cap:sum"].value
    ids = {x.def_.name: x.def_.id for x in b.model.layers}
    for b_ in dive["layers"]:
        assert b_["revenue"] == b.model.aggregates[f"layer:{ids[b_['layer']]}:revenue:sum"].value


def test_the_v1_deck_and_guide_read_compats_view():
    # (split out, rm199: the dive above is the engine's and stays; this view is v1's deck's and goes with it)
    mem, comps, pages = theme()
    b = built(mem, comps, pages)
    from app import deck, guide_deck
    from tests.test_r18_deck import NOW
    v = compat.model_to_view(b.model, "IN", {"sector": "Batteries", "value_chain": []})
    assert deck.theme_plan(v, now=NOW)[0] and guide_deck.guide_plan(v, now=NOW)[0]


def test_the_v1_deck_and_guide_render_from_compat_on_every_synthetic_theme():
    from app import deck, guide_deck
    from tests.synthetic_themes_r27 import THEMES
    from tests.test_r18_deck import NOW
    for name, fn in THEMES:
        region, m, f, market = fn()
        src = D.Sources(TODAY, facts=f.get, index_rows=lambda mk=market: mk)
        v1 = D.build(region, m["sector"], m, src)
        b = pipeline.run(region, m["sector"], m, v1, src, f.get, None, store.Store(store.MemoryBackend()), built_at=WHEN)
        dive = compat.model_to_dive(b.model, region, v1)
        assert set(v1) <= set(dive), (name, set(v1) - set(dive))
        assert dive["sections"]["medians"]["ebitda"]["median"] == b.model.aggregates["theme:ebitda:median"].value, name
        v = compat.model_to_view(b.model, region, m, None, v1)
        assert len(deck.theme_plan(v, now=NOW)[0]) > 5, name
        assert len(guide_deck.guide_plan(v, now=NOW)[0]) > 5, name
        assert b.report.passed, (name, [(x.code, x.subject, x.message) for x in b.report.findings if x.severity == "P0"])


def test_the_v1_bridge_reads_the_map_and_dive_as_a_membership():
    from tests.synthetic_themes_r27 import chemicals_in
    region, m, f, market = chemicals_in()
    v1 = D.build(region, m["sector"], m, D.Sources(TODAY, facts=f.get))
    mem, comps = compat.membership_from_v1(region, m["sector"], m, v1)
    assert len(mem.layers) == 3 and sum(d.counted() for d in mem.decisions) == 12 and mem.hash.startswith("sha256:")
    assert compat.family_of_layer("Hospital chains") == "hospitals" and compat.family_of_layer("Specialty Chemicals") == ""


# ---------- serving ----------
def test_the_flag_is_v2_everywhere_by_default_and_per_theme_overrides_parse():
    # (changed on purpose, rm199: v1 was the default; v1, shadow and v2data are retired and read as v2)
    assert serve.mode("IN", "defence", {}) == "v2"
    env = {"THEME_ENGINE": "v1", "THEME_ENGINE_THEMES": "IN:air-conditioners=v2data, US:reits=last_good,IN:x=nonsense"}
    assert serve.mode("IN", "air-conditioners", env) == "v2" and serve.mode("US", "reits", env) == "last_good"
    assert serve.mode("IN", "x", env) == "v2" and serve.mode("IN", "y", {"THEME_ENGINE": "bogus"}) == "v2"


def test_the_hook_serves_the_engine_and_an_engine_error_never_breaks_the_page(monkeypatch):
    # (changed on purpose, rm199: under v1, the old default, the hook returned the same dive and ran nothing; the engine serves every theme
    # now, and with no version that passes the page keeps the theme's own dive, said "not ready")
    from app.intel import theme_routes as T
    from app.theme_engine import best
    monkeypatch.delenv("THEME_ENGINE", raising=False)
    monkeypatch.delenv("THEME_ENGINE_THEMES", raising=False)
    monkeypatch.setattr(serve, "served_mode", lambda r, tid, env=None: serve.mode(r, tid, env))      # no settings table here
    monkeypatch.setattr(best, "record", lambda *a, **k: None)
    monkeypatch.setattr(serve, "build", lambda *a, **k: 1 / 0)
    monkeypatch.setattr(serve, "_readers", lambda r, theme: (object(), None, None))
    dive = {"layers": [], "sector": "X"}
    got = T.engine_dive("IN", "Defence", {"sector": "Defence"}, dive, None)
    assert got["engine_fallback"] == "not_ready" and got["layers"] == [] and got["sector"] == "X"


def test_v2data_serves_the_engine_on_a_pass_the_last_known_good_on_a_fail_and_v1_with_neither(monkeypatch):
    mem, comps, pages = theme()
    st = store.Store(store.MemoryBackend())
    readers = (D.Sources(TODAY, facts=pages.get), pages.get, None)
    monkeypatch.setattr(pipeline, "membership_for", lambda *a, **k: (mem, comps))
    env = {"THEME_ENGINE_THEMES": "IN:batteries=v2data"}
    v1 = {"layers": [], "sector": "Batteries", "marker": "v1"}
    got = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, v1, st, readers, env)
    assert got.get("engine", {}).get("aggregates") and got["members"] == 6 and "engine_fallback" not in got
    assert st.published("IN", "batteries")["grade"] == "incomplete"      # (changed on purpose, r1m item 5: no must-consider list read)
    # the next build fails its gates (a counted supplier would be M8; here a counted member with no evidence, M1): the last good one is served
    bad = mem.model_copy(update={"decisions": [d.model_copy(update={"evidence": []}) if d.symbol == "CE0" else d for d in mem.decisions]})
    monkeypatch.setattr(pipeline, "membership_for", lambda *a, **k: (bad, comps))
    got = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, v1, st, readers, env)
    assert got["engine_fallback"] == "last_known_good" and got["members"] == 6
    # (changed on purpose, rm199: never v1's dive as the engine's; the theme's own dive, said "not ready", when no build passes)
    fresh = store.Store(store.MemoryBackend())
    got = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, v1, fresh, readers, env)
    assert got["engine_fallback"] == "not_ready" and got["marker"] == "v1" and fresh.published("IN", "batteries") is None
    monkeypatch.setattr(serve, "build", lambda *a, **k: 1 / 0)          # an engine error never breaks the page: the last passing build
    got = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, v1, st, readers, env)
    assert got["engine_fallback"] == "last_known_good" and got["members"] == 6
    got = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, v1, fresh, readers, env)
    assert got["engine_fallback"] == "not_ready" and got["marker"] == "v1" and "crashed" in got["engine_not_ready"]


def test_background_builds_run_within_their_hourly_budget(monkeypatch):
    # (changed on purpose, rm199: "shadow" is no longer a mode that serves v1; the background build behind a page, now only the engine's
    # own for the lens's AI asks, keeps its hourly budget)
    from app.intel import theme_routes as T
    ran = []
    monkeypatch.setattr(T, "later", lambda key, work, wait=None: ran.append(key) or {"state": "done"})
    monkeypatch.setattr(T, "job_of", lambda key: None)
    monkeypatch.setattr(serve, "_shadow_runs", [])
    v1 = {"layers": [], "marker": "v1"}
    for i in range(serve.SHADOW_PER_HOUR + 3):
        serve.shadow("IN", "Batteries", {"sector": "Batteries", "generated_at": i}, v1, store.Store(store.MemoryBackend()), None)
    assert len(ran) == serve.SHADOW_PER_HOUR
    assert serve.mode("IN", "batteries", {"THEME_ENGINE": "shadow"}) == "v2"
