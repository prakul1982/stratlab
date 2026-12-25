"""strict188 (17 Dec 2026): official industry alone never makes a company core.

Software counted a robot maker, a 3D printer maker and a maker of building interiors, and IT services a maker of engineering products, as
core only because their official industry is the theme's ("Services-Prepackaged Software", "Computers - Software & Consulting"), while
their own words describe another product. The rule, for every theme (no company names, no theme cases): a company of the theme's own
official industry whose own words say it earns another way than the theme's companies (theme_check.stated_model, the map reading it the
same way) and name none of the theme's own work is no core member (classify.other_way, verify rule 12): an adjacent participant in its map
layer, or left out when the map placed it in no layer of its own. Words that are silent leave the official industry's support as before."""
from __future__ import annotations

import functools

from app.theme_engine.contracts import LayerDef
from app.theme_engine.universe import classify as CL
from app.theme_engine.universe import text as T
from app.theme_engine.universe import verify as VE
from app.theme_engine.universe.candidates import Cand

MAKERS = "Makers of their own products"           # the map's own key for the part
SHOWN = "Makers of other products"                 # rel236 (changed on purpose): the plain name it is shown under


@functools.lru_cache(maxsize=None)
def _gold(slug):
    from app.theme_engine import universe as U
    from tools import golden as G
    d = G.inputs(slug)
    return U.build(d["region"], d["theme"], d["map"], G.GoldenSource(d))


def _d(slug):
    return {x.symbol: x for x in _gold(slug).membership.decisions}


def _layer(slug, d):
    return next((x.name for x in _gold(slug).membership.layers if x.id == d.layer_id), None)


# ---------- the four known cases, on the golden builds ----------
def test_softwares_robot_printer_and_interiors_makers_are_not_core():
    d = _d("us-software")
    for s in ("AITX", "DDD", "DRTTF"):
        assert d[s].role == "adjacent" and not d[s].counted(), s
        assert _layer("us-software", d[s]) == SHOWN, s
        assert any("alone never makes it the theme's" in r for r in d[s].reasons), s
    # their industry's layer took them before: none of them is counted there now
    assert not any(d[s].layer_id and _layer("us-software", d[s]) == "Broad software platforms and cloud applications"
                   for s in ("AITX", "DDD", "DRTTF"))


def test_it_services_engineering_products_maker_is_not_core():
    d = _d("it-services")["AXISOL"]
    assert d.role == "adjacent" and not d.counted() and _layer("it-services", d) == SHOWN
    assert any(SHOWN in r and "alone never makes it" in r for r in d.reasons)


def test_own_words_naming_the_theme_or_silent_keep_the_count():
    # its own words name software and hardware as its business: stays core, as before
    assert _d("us-software")["SITS"].role == "core"
    # an opening that states no way of earning ("provides ... AIDC solutions"): its official industry still supports it (truth: core)
    assert _d("it-services")["ASMS"].role == "core"


# ---------- the rule, general ----------
def _ctx():
    cloud = LayerDef(id="cloud-applications", name="Cloud applications", role="core")
    makers = LayerDef(id="makers", name=MAKERS, role="adjacent")
    ctx = CL.Ctx(region="US", theme="Software", theme_id="software", layers=[cloud, makers], phrases=[],
                 theme_industries=["Services-Prepackaged Software"], home=CL.home_families("Software", ["Services-Prepackaged Software"]),
                 earns={"cloud-applications": "software", "makers": "making"})
    ctx.home_earns = "software"
    return ctx, cloud, makers


def _robots(**kw):
    base = dict(symbol="ROBO", name="Robo Works Inc", industry=["Services", "Services-Prepackaged Software"],
                about="Robo Works Inc designs and manufactures industrial robots and inspection drones for factories. It also sells "
                      "maintenance contracts.",
                map_layer="Cloud applications", map_model="manufacturing", map_model_confidence="medium", sources={"map"})
    base.update(kw)
    return Cand(**base)


def _f(c, **kw):
    f = {"industry_theme": True, "v1_placed": True, "industry": " > ".join(c.industry), "hit": None, "principal": False, "term_only": False, "layer_work": "", "seg": None,
         "map_placed": bool(c.map_layer), "mapped_layer": "cloud-applications" if c.map_layer else None, "opening": c.about or ""}
    f.update(kw)
    return f


def test_other_way_reads_another_way_of_earning_in_its_own_words():
    ctx, _cloud, _makers = _ctx()
    c = _robots()
    got = CL.other_way(c, ctx, _f(c))
    assert got and got["family"] == "making" and got["model"] == "manufacturing"
    assert "manufactures" in got["quote"] and "alone never makes it" in got["why"]
    # a trader of the theme's goods is another way too (its own words and the map's model both say so)
    t = _robots(about="Robo Works Inc is engaged in the trading of computer hardware and peripherals.", map_model="distribution")
    assert CL.other_way(t, ctx, _f(t))["family"] == "resale"


def test_other_way_needs_both_readings_and_no_work_of_the_theme():
    ctx, _cloud, _makers = _ctx()
    c = _robots()
    assert CL.other_way(_robots(map_model="software"), ctx, _f(c)) is None               # the map reads it the theme's way
    assert CL.other_way(_robots(map_model=""), ctx, _f(c)) is None                       # the map does not say
    assert CL.other_way(c, ctx, _f(c, hit="software", principal=True)) is None           # it names the theme's product as its business
    assert CL.other_way(c, ctx, _f(c, layer_work="applications")) is None               # its words say its layer's work
    assert CL.other_way(c, ctx, _f(c, seg={"name": "Software", "pct": 40.0})) is None    # a segment of the theme's business
    assert CL.other_way(c, ctx, _f(c, industry_theme=False)) is None                     # another industry: other_family's rule, not this
    # one item of a list, never its business, is no work of the theme's (a 3D printer maker's "materials, software, and services")
    assert CL.other_way(c, ctx, _f(c, hit="software", principal=False)) is not None
    # the way said only as one item of a list of what it offers is no way it earns
    listed = _robots(about="Robo Works Inc offers cloud hosting, analytics, consulting, payment networks and wallet apps.", map_model="payments")
    assert CL.other_way(listed, ctx, _f(listed)) is None
    # a theme whose companies make things: making is its own way
    ctx.home_earns = "making"
    ctx.earns = {"cloud-applications": "making"}
    assert CL.other_way(c, ctx, _f(c)) is None


def test_silent_words_keep_the_official_industrys_placement():
    ctx, cloud, _makers = _ctx()
    for about in (None, "", "Robo Works Inc is a technology company headquartered in Austin, Texas."):
        c = _robots(about=about)
        f = _f(c)
        assert CL.other_way(c, ctx, f) is None, about
        f["other_way"] = None
        v = VE.verify(CL.Verdict(symbol="ROBO", role="core", layer=cloud.id, confidence="medium", reasons=["of the theme's official industry"]),
                      c, f, ctx)
        assert v.role == "core" and v.layer == cloud.id, about


def test_verify_makes_it_adjacent_in_its_map_layer_or_leaves_it_out():
    ctx, cloud, makers = _ctx()
    c = _robots()
    f = _f(c)
    f["other_way"] = CL.other_way(c, ctx, f)
    v0 = CL.Verdict(symbol="ROBO", role="core", layer=cloud.id, confidence="medium", reasons=["of the theme's official industry"])
    assert VE.verify(v0, c, {**f, "other_way": None}, ctx).role == "core"                # the rule alone moves it
    v = VE.verify(v0, c, f, ctx)
    assert v.role == "adjacent" and v.layer == cloud.id and "manufactures" in v.quote
    # the map placed it in no layer of its own: left out
    lone = _robots(map_layer="")
    fl = _f(lone)
    fl["other_way"] = CL.other_way(lone, ctx, fl)
    assert fl["other_way"]
    vl = VE.verify(v0, lone, fl, ctx)
    assert vl.role == "excluded" and vl.layer is None


def test_verify_never_moves_it_out_of_a_layer_of_another_way_by_its_industry():
    ctx, cloud, makers = _ctx()
    ctx.vetted = {makers.id: VE.NO_WORK}
    ctx.industry_layer = {T.norm("Services-Prepackaged Software"): cloud.id}
    c = _robots(map_layer=MAKERS)
    f = _f(c, mapped_layer=makers.id)
    f["other_way"] = CL.other_way(c, ctx, f)
    v0 = CL.Verdict(symbol="ROBO", role="core", layer=makers.id, confidence="medium", reasons=["of the theme's official industry"])
    before = VE.verify(v0, c, {**f, "other_way": None}, ctx)
    assert before.role == "core" and before.layer == cloud.id                            # rule 11 alone: its industry's core layer
    v = VE.verify(v0, c, f, ctx)
    assert v.role == "adjacent" and v.layer == makers.id
