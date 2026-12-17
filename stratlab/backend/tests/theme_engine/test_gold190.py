"""gold190 (17 Dec 2026, the live shadow builds of three golden themes graded B): US Software B 94 and US Semiconductors B 94 (D2 "a
continued page of 'Events'" on analysis page 22, M6), Air conditioners B 91 (D4 21 body pages, M4 the map's size split of one business
into "(larger)" and "(smaller)" parts, M6 94%, Vedanta listed as a conglomerate member). The rules, for every theme (no company or theme
names in them):
- the dated events line draws three or four cards to a row once it holds more than eight, so its sixteen fit one page (docs/sections/stories);
- a part over M6's share of revenue because one company is that large (a quarter of the theme or more, the part within M6's share of the
  rest without it) is read from the figures as justified (model/build.one_layer_justified, the lens's family_ratios that M6 reads);
- a size split of the map that leaves a half under its floor of companies counted is undone and the membership built again with that layer
  whole (universe/layers.thin_halves, joined_halves);
- a conglomerate whose own words name an input and never the theme's product is a supplier, never a member (universe/verify rule 6)."""
from __future__ import annotations

import functools

from app.theme_engine.contracts import Aggregate, LayerDef, ModelLayer, to_json
from app.theme_engine.docs import analysis
from app.theme_engine.gates import design as D
from app.theme_engine.gates import layout as GL
from app.theme_engine.gates import membership as GM
from app.theme_engine.model.build import ONE_COMPANY_MIN, one_layer_justified
from app.theme_engine.universe import classify as CL
from app.theme_engine.universe import layers as LA
from app.theme_engine.universe import verify as VE
from app.theme_engine.universe.candidates import Cand
from tests.theme_engine import r2b_fixtures as F


# ---------- D2: the dated events line fits one page ----------
@functools.lru_cache(maxsize=None)
def _model_with_events(n: int):
    _name, model = F.synthetic()[0]
    counted = [s for x in model.layers for s in x.members]
    kinds = ("results_filed", "results_due", "action", "red_flag")
    events: dict = {}
    for k in range(n):
        s = counted[k % len(counted)]
        events.setdefault(s, []).append({"kind": kinds[k % 4], "date": f"2026-12-{1 + k % 28:02d}", "text": "Quarterly results",
                                         "source": {"kind": "results", "ref": ""}})
    return model.model_copy(update={"events": events})


def _events_pages(model):
    spec = analysis.build(model)
    line = next(b for s in spec.sections if s.id == "events" for b in s.blocks if b.id == "event_line")
    pages, pg, _req, _apx = GL.laid_out(to_json(spec))
    ev = [(n, p) for n, p in enumerate(pg.pages, 1) if "events" in (p.sections or [p.section])]
    return line, ev, D.page_checks("analysis", pages, pg)


def test_sixteen_dated_events_draw_on_one_page():
    # live US Software and Semiconductors: from 11 events on, the line's cards two to a row ran past the page and its second half had a
    # page of its own, "a continued page of 'Events'" (D2)
    line, ev, found = _events_pages(_model_with_events(24))
    assert len(line.meta["items"]) == 16 and line.meta["cols"] == 4
    assert [p.kind for _n, p in ev] == ["section"]
    assert not [f for f in found if f.code == "D2"]


def test_a_few_dated_events_keep_two_cards_to_a_row():
    line, ev, found = _events_pages(_model_with_events(6))
    assert line.meta["cols"] == 2 and [p.kind for _n, p in ev] == ["section"]
    assert not [f for f in found if f.code == "D2"]


# ---------- M6: one company that large, read from the figures ----------
def _layers(revs: dict[str, dict[str, float]]):
    layers, aggs, rev = [], {}, {}
    for lid, cos in revs.items():
        layers.append(ModelLayer(**{"def": LayerDef(id=lid, name=lid.title())}, members=sorted(cos)))
        aggs[f"layer:{lid}:revenue:sum"] = Aggregate(id=f"layer:{lid}:revenue:sum", metric="revenue", method="sum", value=sum(cos.values()))
        rev.update(cos)
    aggs["theme:revenue:sum"] = Aggregate(id="theme:revenue:sum", metric="revenue", method="sum", value=sum(rev.values()))
    return layers, aggs, rev


def test_a_part_dominant_for_one_companys_size_is_justified():
    # live US Software: one company 40% of the theme, its part 60%; without it the part is 33% of the rest
    got = one_layer_justified(*_layers({"platforms": {"GIANT": 40.0, "B": 10.0, "C": 10.0}, "apps": {"D": 25.0, "E": 15.0}}))
    assert got == {"layer": "platforms", "company": "GIANT", "share": 0.6, "company_share": 0.4, "rest_share": 0.3333}
    assert got["company_share"] >= ONE_COMPANY_MIN and got["rest_share"] <= GM.ONE_LAYER_MAX


def test_a_part_dominant_for_its_breadth_is_not_justified():
    # its largest company a third of the theme, but the part most of the rest too: drawn too wide, M6 stands
    assert one_layer_justified(*_layers({"wide": {"A": 30.0, "B": 25.0, "C": 25.0}, "small": {"D": 20.0}})) is None
    # most of the rest without its largest, which is small: M6 stands
    assert one_layer_justified(*_layers({"wide": {"A": 12.0, "B": 20.0, "C": 20.0}, "small": {"D": 48.0}})) is None
    # no part over the limit, or a single part: nothing to justify
    assert one_layer_justified(*_layers({"a": {"A": 50.0}, "b": {"B": 50.0}})) is None
    assert one_layer_justified(*_layers({"only": {"A": 90.0, "B": 10.0}})) is None


def test_m6_reads_the_justification():
    from types import SimpleNamespace
    from app.theme_engine.contracts import Lens
    layers, aggs, rev = _layers({"platforms": {"GIANT": 40.0, "B": 10.0, "C": 10.0}, "apps": {"D": 25.0, "E": 15.0}})
    plain = SimpleNamespace(layers=layers, aggregates=aggs, lens=Lens())
    assert [f.code for f in GM.m6(None, plain)] == ["M6"]
    why = one_layer_justified(layers, aggs, rev)
    assert GM.m6(None, SimpleNamespace(layers=layers, aggregates=aggs, lens=Lens(family_ratios={"one_layer_justified": why}))) == []


# ---------- M4: the map's size split of one business ----------
def _map():
    return {"value_chain": [
        {"layer": "AC makers (larger)", "scale": "larger", "sibling": "AC makers (smaller)", "description": "They make room ACs.",
         "model": {"id": "manufacturing", "family": "making", "known": 3, "of": 3,
                   "line": "They earn from making. The larger half of one group by market value; the other half is “AC makers (smaller)”."},
         "companies": [{"ticker": "A"}, {"ticker": "B"}, {"ticker": "C"}]},
        {"layer": "AC makers (smaller)", "scale": "smaller", "sibling": "AC makers (larger)", "description": "", "by_model": True,
         "model": {"id": "manufacturing", "family": "making", "known": 2, "of": 3, "line": "They earn from making."},
         "companies": [{"ticker": "D"}, {"ticker": "E"}, {"ticker": "F"}]},
        {"layer": "Appliance retail", "description": "They sell ACs.", "companies": [{"ticker": "R"}]}]}


def test_a_half_under_its_floor_undoes_the_split():
    m = _map()
    assert LA.thin_halves(m, {"ac-makers-larger": 3, "ac-makers-smaller": 3}) == []
    assert LA.thin_halves(m, {"ac-makers-larger": 2, "ac-makers-smaller": 6}) == ["AC makers (larger)"]
    assert LA.thin_halves(m, {"ac-makers-larger": 5}) == ["AC makers (larger)"]
    j = LA.joined_halves(m, ["AC makers (larger)"])
    assert [v["layer"] for v in j["value_chain"]] == ["AC makers", "Appliance retail"]
    one = j["value_chain"][0]
    assert [c["ticker"] for c in one["companies"]] == ["A", "B", "C", "D", "E", "F"]
    assert "scale" not in one and "sibling" not in one and one["description"] == "They make room ACs."
    assert one["model"]["line"] == "They earn from making." and (one["model"]["known"], one["model"]["of"]) == (5, 6)
    # the map itself is unchanged, and a split not named is kept
    assert len(m["value_chain"]) == 3 and LA.joined_halves(m, []) is m
    # a whole layer from the map is one part: no two parts of the same business (M4)
    layers, expected = LA.from_map(j, "Air conditioners", {"A", "B", "C", "D", "E", "F", "R"})
    assert [x.id for x in layers] == ["ac-makers", "appliance-retail"] and expected["ac-makers"] == ["A", "B", "C", "D", "E", "F"]


# ---------- a conglomerate of an input, never of the theme's product ----------
def _metals(**kw):
    base = dict(symbol="METL", name="Metals Group Ltd", industry=["Metals & Mining", "Diversified Metals"],
                about="Metals Group Ltd is a diversified natural resource group. The group engages in the exploration, production and sale "
                      "of zinc, lead, silver, copper, aluminium and iron ore.",
                map_layer="Metal inputs and AC makers", sources={"map"})
    base.update(kw)
    return Cand(**base)


def test_a_conglomerate_naming_only_an_input_is_a_supplier():
    lay = LayerDef(id="metal-inputs-and-ac-makers", name="Metal inputs and AC makers", role="core")
    ctx = CL.Ctx(region="IN", theme="Air conditioners", theme_id="air-conditioners", layers=[lay], phrases=[])
    c = _metals()
    f = {"industry_theme": False, "v1_placed": True, "industry": " > ".join(c.industry), "hit": None, "principal": False, "term_only": False,
         "layer_work": "copper", "seg": None, "largest": None, "far": False, "map_placed": True, "mapped_layer": lay.id,
         "conglomerate": "its official industry is “Diversified Metals”", "material": "zinc",
         "material_quote": "The group engages in the exploration, production and sale of zinc, lead, silver, copper, aluminium and iron ore.",
         "opening": c.about}

    def v0():
        return CL.Verdict(symbol="METL", role="core", layer=lay.id, confidence="medium", quote=f["material_quote"],
                          reasons=["its own words say its map layer's work"])
    v = VE.verify(v0(), c, f, ctx)
    assert v.role == "supplier" and "an input" in v.reasons[-1]          # (the decision lists a supplier in no layer: roles.decide)
    # its own words naming the theme's product keep it the conglomerate member it is (counted by its segment once stored)
    assert VE.verify(v0(), c, {**f, "hit": "air conditioners", "principal": True}, ctx).role == "conglomerate_segment"
    # a company of no conglomerate's industry whose industry is near the theme's work is placed as before
    assert VE.verify(v0(), c, {**f, "conglomerate": ""}, ctx).role == "core"
