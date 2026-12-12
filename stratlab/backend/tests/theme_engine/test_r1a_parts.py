"""Release 1 builder A: each part of stage A on its own (layers' contract and repair, verify's checks, the second pass, overrides and their
admin routes, re-validation reports, the word rules, recall's index and concept terms), and v1's synthetic themes through the engine."""
import json

import pytest
from fastapi.testclient import TestClient

from app.theme_engine import overrides as OV
from app.theme_engine import pipeline, store
from app.theme_engine import universe as U
from app.theme_engine.contracts import LayerDef
from app.theme_engine.gates import membership as GM
from app.theme_engine.universe import classify as CL
from app.theme_engine.universe import layers as LA
from app.theme_engine.universe import recall as RC
from app.theme_engine.universe import revalidate as RV
from app.theme_engine.universe import text as T
from app.theme_engine.universe import verify as VE
from app.theme_engine.universe.answers import Asker
from app.theme_engine.universe.candidates import Cand
from tests.theme_engine import r1a_fixtures as F


def _settings():
    kept = {}
    return kept, kept.get, kept.__setitem__


# ---------- the word rules ----------
def test_product_phrases_acronyms_and_lists():
    ph = T.product_phrases(F.AC, ["Branded consumer AC sellers"])
    assert {"words": ["air", "condition"], "said": "Air conditioners", "acronym": "", "of": "theme"} in ph
    assert any(p["acronym"] == "ACs" for p in ph)
    assert T.names_product("Voltas is engaged in the business of air conditioning, refrigeration", ph) == "Air conditioners"
    assert T.names_product("makes AC motors", ph) == ""                   # "AC" alone is a count of the product only ("ACs")
    assert T.name_acronyms("Room AC brands", F.AC) == {"AC": ["air", "conditioners"]}
    lg = "It holds the #1 offline share across washing machines, refrigerators, panel televisions, inverter air conditioners and microwaves."
    assert T.list_item(lg, lg.index("inverter air"))
    v = "Voltas is engaged in the business of air conditioning, refrigeration, electro - mechanical projects."
    assert not T.list_item(v, v.index("air conditioning"))
    s = "Chemx makes soda ash, salt and packaged foods."
    assert T.list_item(s, s.index("packaged"))
    q = T.quote_around(v, v.index("air"), v.index("air") + 16)
    assert T.quote_in(q, v) and q.startswith("Voltas")


def test_industry_far_is_depth184s_feature():
    assert T.industry_far(["Metals & Mining", "Aluminium"], F.AC, ["Room AC brands"], ["Household Appliances"])
    assert not T.industry_far(["Consumer Durables", "Household Appliances"], F.AC, [], ["Household Appliances"])
    assert not T.industry_far([], F.AC, [], [])                       # missing data removes no one


def test_the_index_finds_a_products_words_anywhere_and_ranks_by_weight():
    idx = RC.Index.build({"A": "Makes compressors. Its air business is conditioners for rooms.", "B": "Sells air coolers.",
                          "C": "A maker of air conditioners and chillers.", "D": "Mines bauxite."})
    got = [s for s, _w, _p in idx.search(T.product_phrases(F.AC))]
    assert set(got) == {"A", "C"} and "B" not in got
    assert RC.Index.from_json(json.loads(json.dumps(idx.to_json()))).search(T.product_phrases(F.AC)) == idx.search(T.product_phrases(F.AC))


def test_concept_terms_are_validated():
    ask = Asker(ask=lambda s, t: {"terms": ["split AC", "products", "India", "a", "VRF", "room air conditioners", "x" * 3 + " 9!",
                                            "one two three four five"]})
    assert RC.concept_terms(F.AC, {}, ask) == ["split AC", "VRF", "room air conditioners"]
    assert RC.concept_terms(F.AC, {}, Asker()) == []                 # no provider: none, and the theme's own words still recall


# ---------- the layer contract ----------
def _L(name, includes=(), role="core"):
    return LayerDef(id=LA.layer_id(name), name=name, role=role, includes=list(includes))


def test_the_layer_contract_names_each_problem():
    ls = [_L("Room ac brands"), _L("Makers and distributors of parts"), _L("Other AC companies"),
          _L("Very long layer name of seven words here"), _L("Compressor makers", ["compressors", "motors"]),
          _L("Motor makers", ["motors", "compressors"])]
    exp = {x.id: ["A", "B", "C"] for x in ls}
    exp[ls[2].id] = ["A"]
    probs = " | ".join(LA.problems(ls, exp, F.AC))
    for bit in ("acronyms in capitals", "joins two kinds", "grab-bag", "more than 6 words", "fewer than 3", "cover the same business"):
        assert bit in probs, bit


def test_rule_repair_meets_the_contract():
    ls = [_L("Room ac brands", ["room ACs"]), _L("Window AC brands", ["window ACs"]), _L("Other AC companies"),
          _L("Contract manufacturers and component makers", ["ODM"]), _L("Compressor importers", ["compressors"])]
    exp = {ls[0].id: ["A", "B", "C"], ls[1].id: ["D"], ls[2].id: ["E", "F", "G", "H"], ls[3].id: ["I", "J", "K"], ls[4].id: ["L"]}
    out, e2, done = LA.rule_repair(ls, exp, F.AC)
    names = [x.name for x in out]
    assert "Room AC brands" in names and not any("Other" in n for n in names) and "Contract manufacturers" in names
    assert "Window AC brands" not in names and set(e2[LA.layer_id("Room ac brands")]) == {"A", "B", "C", "D"}    # merged: shares "brand"
    assert "Compressor importers" in names                               # nothing near it: kept, shown as a list while small
    assert LA.problems(out, e2, F.AC) == ["“Compressor importers” has fewer than 3 expected companies"]
    assert any("merged into" in x for x in done) and any("kept with fewer" in x for x in done)


def test_without_an_answer_the_maps_own_layers_are_the_proposal():
    w = F.ac()
    ask = Asker()
    layers, exp, how = LA.design(F.AC, w.m, {s: Cand(symbol=s) for s in w.companies}, ask)
    assert how["by"] == "map" and [x.name for x in layers] == ["Contract manufacturers", "Branded consumer AC sellers"]
    assert exp[layers[0].id] == ["AMBER", "EPACK", "PGEL"] and layers[0].family == "durables"


# ---------- verify ----------
def _ctx(layers=None):
    layers = layers or [LayerDef(id="room-ac-brands", name="Room AC brands", includes=["room air conditioners"]),
                        LayerDef(id="hvac-projects", name="Central HVAC projects", includes=["chillers"])]
    return CL.Ctx(region="IN", theme=F.AC, theme_id="ac", layers=layers, phrases=T.product_phrases(F.AC, [x.name for x in layers]))


def _cand(sym, about, industry=("Consumer Durables", "Household Appliances"), segments=(), **kw):
    return Cand(symbol=sym, name=sym, about=about, industry=list(industry), segments=list(segments), facts={"name": sym}, **kw)


def test_a_quote_not_in_the_description_is_replaced_by_its_own_sentence_or_dropped():
    ctx = _ctx()
    c = _cand("X", "X Ltd makes room air conditioners for homes. It was founded in 1990.")
    f = CL.features(c, ctx)
    v = VE.verify(CL.Verdict("X", "core", "room-ac-brands", "high", "X Ltd is India's best AC maker", by="ai:quick"), c, f, ctx)
    assert v.role == "core" and v.quote == "X Ltd makes room air conditioners for homes." and "not in its stored description" in v.reasons[0]
    c2 = _cand("Y", "Y Ltd makes kitchen appliances.")
    v2 = VE.verify(CL.Verdict("Y", "core", "room-ac-brands", "high", "Y Ltd makes ACs", by="ai:quick"), c2, CL.features(c2, ctx), ctx)
    assert v2.role == "unconfirmed" and v2.confidence == "low" and not v2.quote


def test_vetoes_listing_page_and_the_conglomerate_rule():
    ctx = _ctx()
    comp = _cand("CMP", "CMP Ltd makes air compressors for factories and room air conditioners parts.")
    v = VE.verify(CL.Verdict("CMP", "core", "room-ac-brands", "high", "", by="ai:quick"), comp, CL.features(comp, ctx), ctx)
    assert v.role == "excluded" and "air-compressor" in v.vetoes[0]
    gone = _cand("OLD", "OLD Ltd makes room air conditioners.", listed=False)
    assert VE.verify(CL.Verdict("OLD", "core", "room-ac-brands", "high"), gone, CL.features(gone, ctx), ctx).role == "excluded"
    p404 = _cand("P4", "P4 Ltd makes room air conditioners.", page="404")
    v4 = VE.verify(CL.Verdict("P4", "core", "room-ac-brands", "high"), p404, CL.features(p404, ctx), ctx)
    assert v4.role == "unconfirmed" and "page_404" in v4.gaps
    grp = _cand("GRP", "GRP Ltd makes room air conditioners and runs hotels and paper mills.",
                segments=[{"name": "Paper", "share_pct": 55.0}, {"name": "Air conditioners", "share_pct": 30.0}])
    vg = VE.verify(CL.rule_verdict(grp, CL.features(grp, ctx), ctx), grp, CL.features(grp, ctx), ctx)
    assert vg.role == "conglomerate_segment" and any(k == "segment" for k, _t in vg.evidence)
    small = _cand("SML", "SML Ltd makes room air conditioners and runs hotels and paper mills.",
                  segments=[{"name": "Paper", "share_pct": 85.0}, {"name": "Air conditioners", "share_pct": 10.0}])
    vs = VE.verify(CL.Verdict("SML", "core", "room-ac-brands", "high", "SML Ltd makes room air conditioners and runs hotels and paper mills."),
                   small, CL.features(small, ctx), ctx)
    assert vs.role == "adjacent"


def test_an_input_maker_the_ai_took_for_core_is_a_supplier():
    ctx = _ctx()
    ctx.kin = ["Household Appliances"]
    alu = _cand("ALU", "ALU Ltd produces aluminium and copper rods.", industry=("Metals & Mining", "Aluminium"))
    v = VE.verify(CL.Verdict("ALU", "core", "room-ac-brands", "medium", "", by="ai:quick"), alu, CL.features(alu, ctx), ctx)
    assert v.role == "supplier" and "aluminium" in " ".join(v.reasons).lower()


def test_the_second_pass_replaces_on_a_quote_and_disputes_without_one():
    w = F.ac()
    fake = F.ac_ai(challenge={"PGEL": ("adjacent", "Electronic Manufacturing Service provider", "an EMS maker of many products"),
                               "AMBER": ("excluded", "", "not sure")})
    b = U.build("IN", F.AC, w.m, w.src(), ask=fake, **w.readers())
    d = {x.symbol: x for x in b.membership.decisions}
    assert d["PGEL"].role == "adjacent" and any("second pass" in r for r in d["PGEL"].reasons)
    assert d["AMBER"].role == "core" and d["AMBER"].confidence == "low" and not d["AMBER"].counted()
    # the second pass looked at the counted companies, largest by revenue first
    assert "adversarial" in fake.calls


def test_the_second_pass_picks_the_largest_and_the_conflicts():
    cands = {f"S{i}": Cand(symbol=f"S{i}", revenue=float(i)) for i in range(25)}
    v = {s: CL.Verdict(s, "core", "x", "high") for s in cands}
    v["S0"] = CL.Verdict("S0", "excluded", None, "medium")
    feats = {s: {} for s in cands}
    feats["S0"] = {"industry_theme": True}
    picks = VE.to_challenge(v, cands, feats)
    assert picks[:2] == ["S24", "S23"] and len(picks) == 21 and picks[-1] == "S0"


# ---------- overrides ----------
def test_an_override_needs_a_reason_and_wins_as_the_owners():
    kept, get, put = _settings()
    with pytest.raises(ValueError):
        OV.put("IN", "ac", "WHIRLPOOL", "core", "  ", get_setting=get, set_setting=put)
    with pytest.raises(ValueError):
        OV.put("IN", "ac", "WHIRLPOOL", "boss", "a good long reason", get_setting=get, set_setting=put)
    OV.put("IN", "ac", "whirlpool", "core", "sells room ACs under its own brand (annual report)", layer="room-ac-brands",
           get_setting=get, set_setting=put, now="2026-12-12T00:00:00+00:00")
    ovs = OV.for_theme("IN", "ac", get)
    assert ovs["WHIRLPOOL"]["reason"].startswith("sells room ACs")
    w = F.ac()
    b = U.build("IN", F.AC, w.m, w.src(), ask=F.ac_ai(), overrides=ovs, **w.readers())
    d = {x.symbol: x for x in b.membership.decisions}["WHIRLPOOL"]
    assert d.counted() and d.decided_by == "owner" and d.layer_id == "room-ac-brands" and any(e.kind == "owner" for e in d.evidence)
    assert OV.remove("IN", "ac", "WHIRLPOOL", get, put) and OV.for_theme("IN", "ac", get) == {}


def test_the_admin_routes_are_the_owners_only(monkeypatch):
    from app import admin, db, main
    kept = {}
    monkeypatch.setattr(db, "get_setting", kept.get)
    monkeypatch.setattr(db, "set_setting", kept.__setitem__)
    c = TestClient(main.app)
    assert c.get("/admin/theme-engine/overrides").status_code in (401, 403)
    main.app.dependency_overrides[admin.admin_profile] = lambda: {"id": "a", "role": "admin"}
    try:
        body = {"region": "IN", "theme_id": "ac", "symbol": "WHIRLPOOL", "role": "core", "reason": "x"}
        assert c.put("/admin/theme-engine/overrides", json=body).status_code == 400          # a reason is required
        body["reason"] = "sells room ACs under its own brand"
        assert c.put("/admin/theme-engine/overrides", json=body).json()["ok"] is True
        assert "WHIRLPOOL" in c.get("/admin/theme-engine/overrides", params={"region": "IN", "theme_id": "ac"}).json()["overrides"]
        assert c.delete("/admin/theme-engine/overrides", params={"region": "IN", "theme_id": "ac", "symbol": "WHIRLPOOL"}).json()["ok"]
        assert c.get("/admin/theme-engine/revalidate").json()["themes"] == {}
    finally:
        main.app.dependency_overrides.pop(admin.admin_profile, None)


# ---------- re-validation ----------
def test_revalidation_reports_the_diff_with_reasons_and_writes_no_theme():
    w = F.ac()
    kept, get, put = _settings()
    st = store.Store(store.MemoryBackend())
    entries = [{"region": "IN", "q": "air conditioners", "payload": w.m}]
    reps = RV.run("IN", entries=entries, src_of=lambda r, t: w.src(), store=st, ask=F.ac_ai(), get_setting=get, set_setting=put,
                  readers_of=lambda r, t: w.readers())
    assert len(reps) == 1
    rep = reps[0]
    d = rep["diff"]
    assert {x["symbol"] for x in d["joined"]} == {"LGEINDIA"} and {x["symbol"] for x in d["left"]} == {"HAVELLS"}
    assert d["left"][0]["role"] == "adjacent" and "Room AC brands" == d["joined"][0]["layer"] and d["joined"][0]["quote"]
    # v1's map left Hindalco (no words of its own, in "Other") unconfirmed after depth184; the engine states it a supplier
    assert {"symbol": "HINDALCO", "from": "unconfirmed", "to": "supplier"}.items() <= next(x for x in d["role_changes"]
                                                                                       if x["symbol"] == "HINDALCO").items()
    assert d["counted_before"] == 6 and d["churn"] == round(2 / 6, 3) and rep["review"] is True     # above 20%: the owner reviews
    assert rep["findings"] == [] and {"symbol": "JCHAC", "gap": "page_404"} in rep["data_gaps"]
    idx = json.loads(kept[RV.INDEX_SETTING])
    assert idx[f"IN:{rep['theme_id']}"]["joined"] == 1 and RV.kept("IN", rep["theme_id"], st)["diff"] == d
    assert w.m["value_chain"][2]["companies"][0]["ticker"] == "HINDALCO"     # the theme's own map untouched


# ---------- v1's synthetic themes through the engine ----------
def test_v1s_synthetic_themes_pass_the_membership_gates_on_the_rules():
    from app.intel import theme_data as D
    from tests.synthetic_themes_r27 import THEMES
    from tests.test_theme1 import TODAY
    for name, fn in THEMES:
        region, m, f, market = fn()
        src = D.Sources(TODAY, facts=f.get, index_rows=lambda mk=market: mk)
        mem, comps = U.build_membership(region, m["sector"], m, src=src)
        assert sum(d.counted() for d in mem.decisions) >= len(mem.decisions) - 1, name
        b = pipeline.run(region, m["sector"], m, None, src, f.get, None, store.Store(store.MemoryBackend()), built_at="2026-12-12T00:00:00+00:00",
                         membership=(mem, comps))
        assert [x for x in b.report.findings if x.code.startswith("M") and x.severity == "P0"] == [], name
        assert GM.m10(mem) == [] and GM.m4(mem) == [], name


def test_on_the_live_app_a_theme_is_built_once_a_day_and_read_from_the_store(monkeypatch):
    from app import db
    from app.theme_engine import store as S
    shared = S.MemoryBackend(500)
    monkeypatch.setattr(S, "ComputedBackend", lambda: shared)
    monkeypatch.setattr(db, "get_setting", {}.get)
    w = F.ac()
    monkeypatch.setattr(RC, "production_descriptions", lambda region, rows=None, limit=0: iter(w.descriptions()))
    monkeypatch.setattr(RC, "production_segments", lambda region, syms: iter([]))
    src = w.src()
    src.pieces = {}                       # theme_routes.sources marks the live app's readers so
    mem, comps = U.build_membership("IN", F.AC, w.m, src=src)
    assert {d.symbol for d in mem.decisions if d.counted()} >= {"VOLTAS", "AMBER"} and "LGEINDIA" in comps

    def no_build(*a, **k):
        raise AssertionError("built again")
    monkeypatch.setattr(U, "build", no_build)
    again, comps2 = U.build_membership("IN", F.AC, w.m, src=src)
    assert again == mem and comps2 == comps
    # the nightly index, once kept, narrows the live description pool to what it finds
    st = S.Store()
    RC.nightly("IN", st, rows=w.rows)
    idx = RC.kept_index("IN", st)
    pool = RC.live_descriptions("IN", w.rows, F.AC, w.m, idx, w.about)
    assert {"VOLTAS", "AMBER", "JCHAC", "LGEINDIA"} <= {s for s, *_ in pool} and "HINDALCO" not in {s for s, *_ in pool}


def test_a_retailer_of_the_product_is_a_customer_and_churn_is_explained():
    ctx = _ctx()
    shop = _cand("SHOP", "SHOP Ltd is a retailer of room air conditioners, televisions and phones through 400 stores.")
    v = CL.rule_verdict(shop, CL.features(shop, ctx), ctx)
    assert v.role == "customer" and not v.quote == ""
    w = F.ac()
    b = U.build("IN", F.AC, w.m, w.src(), ask=F.ac_ai(), **w.readers())
    assert GM.m9(b.membership, RV.v1_membership("IN", F.AC, w.m)) == []      # M9: every join and leave carries its reason


def test_a_quote_naming_what_its_layer_excludes_moves_or_is_not_counted():
    layers = [LayerDef(id="room-ac-brands", name="Room AC brands", includes=["room air conditioners"], excludes=["air coolers"]),
              LayerDef(id="cooling-makers", name="Cooling appliance makers", includes=["air conditioners", "air coolers"])]
    ctx = _ctx(layers)
    c = _cand("BS", "BS Ltd manufactures air coolers and room air conditioners.")
    v = VE.verify(CL.Verdict("BS", "core", "room-ac-brands", "high", "BS Ltd manufactures air coolers and room air conditioners.",
                             by="ai:quick"), c, CL.features(c, ctx), ctx)
    assert v.layer == "cooling-makers" and v.confidence == "high"
    ctx1 = _ctx(layers[:1])
    v1 = VE.verify(CL.Verdict("BS", "core", "room-ac-brands", "high", "BS Ltd manufactures air coolers and room air conditioners.",
                              by="ai:quick"), c, CL.features(c, ctx1), ctx1)
    assert v1.confidence == "low"
