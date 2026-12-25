"""place187 (17 Dec 2026): four wrong placements in the golden decks, each fixed by a global rule (no company names, no theme cases):
a. Non-bank lenders counted Union Bank of India, a public sector bank, as the leader of "Diversified consumer and SME lending": the theme's
   name ("Non-bank lenders") was read as the banks family, and a bank's licence is never a non-bank lender's however the lens families
   relate them (classify.other_regulated, verify rule 10);
b. Real estate counted Harig Crankshafts, whose own words say its operations have been discontinued since FY11, as a residential developer
   (classify.idle, verify rule 9);
c. Real estate counted Coromandel Engineering, a builder, in "Rent-yielding commercial property trusts": a layer named for investment
   trusts holds only trusts (classify.not_of_form, form_layer);
d. Software counted Broadcom, Cisco, Trade Desk, Axon and NerdWallet in "Makers of their own products", a layer named for no work, only
   for a way of earning that is not the theme's (vet rule 2, verify rule 11)."""
from __future__ import annotations

import functools

from app.theme_engine.contracts import LayerDef
from app.theme_engine.universe import classify as CL
from app.theme_engine.universe import verify as VE
from app.theme_engine.universe import vet as VT
from app.theme_engine.universe.candidates import Cand
from app.theme_engine.universe.layers import family_of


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


def _ctx(theme, industries=(), layers=(), earns=None):
    return CL.Ctx(region="IN", theme=theme, theme_id=theme.lower(), layers=list(layers), phrases=[],
                  home=CL.home_families(theme, industries), earns=dict(earns or {}))


def _core(sym, layer):
    return CL.Verdict(symbol=sym, role="core", layer=layer, confidence="medium", reasons=["the map places it there"])


# ---------- a. a bank among non-bank lenders ----------
def test_a_union_bank_is_no_non_bank_lender_in_the_golden_deck():
    d = _d("nbfcs")["UNIONBANK"]
    assert d.role == "adjacent" and not d.counted()
    assert any("another regulated lender" in r for r in d.reasons)
    # no company filed as a bank is counted among the non-bank lenders
    from app.company_engine import family as FA
    cands = _gold("nbfcs").candidates
    banks = [x.symbol for x in _gold("nbfcs").membership.decisions
             if x.counted() and (FA.by_industry(cands[x.symbol].industry) or ("",))[0] == "banks"]
    assert banks == []


def test_a_a_non_bank_theme_name_is_no_bank_family():
    assert family_of("Non-bank lenders (NBFCs and housing finance companies)") == "nbfc"
    assert family_of("Non bank finance companies") != "banks"
    assert family_of("Private sector banks") == "banks"
    assert "banks" not in CL.home_families("Non-bank lenders (NBFCs and housing finance companies)",
                                           ["Non Banking Financial Company (NBFC)", "Housing Finance Company"])


def test_a_other_regulated_is_another_lender_licence_in_a_lender_theme_only():
    nbfc = _ctx("Non-bank lenders", ["Non Banking Financial Company (NBFC)"])
    bank = Cand(symbol="ABANK", name="A Bank Ltd", industry=["Banks", "Public Sector Bank"], about="A Bank Ltd is engaged in banking.")
    lender = Cand(symbol="ALEND", name="A Lend Ltd", industry=["Finance", "Non Banking Financial Company (NBFC)"], about="A Lend lends.")
    got = CL.other_regulated(bank, nbfc)
    assert got and got["family"] == "banks"
    assert CL.other_regulated(lender, nbfc) is None                                     # the theme's own licence
    banks = _ctx("Private sector banks", ["Private Sector Bank"])
    assert CL.other_regulated(lender, banks)["family"] == "nbfc"                         # the rule is every lender theme's
    assert CL.other_regulated(bank, banks) is None
    assert CL.other_regulated(bank, _ctx("Capital goods", ["Heavy Electrical Equipment"])) is None   # a theme of no lender family
    assert CL.other_regulated(Cand(symbol="X", name="X"), nbfc) is None                  # no industry: never moved


def test_a_verify_never_counts_another_regulated_lender():
    x = LayerDef(id="consumer-lending", name="Consumer lending", role="core")
    ctx = _ctx("Non-bank lenders", ["Non Banking Financial Company (NBFC)"], [x])
    c = Cand(symbol="ABANK", name="A Bank Ltd", industry=["Banks", "Public Sector Bank"], about="A Bank Ltd offers consumer lending.")
    f = {"other_regulated": CL.other_regulated(c, ctx), "industry_theme": False}
    v0 = _core("ABANK", x.id)
    v0.quote = "A Bank Ltd offers consumer lending."
    assert VE.verify(v0, c, {**f, "other_regulated": None}, ctx).role == "core"      # the rule alone moves it
    v = VE.verify(v0, c, f, ctx)
    assert v.role == "adjacent" and v.layer == x.id


# ---------- b. a business that has stopped ----------
def test_b_harig_crankshafts_is_no_residential_developer():
    d = _d("real-estate")["HARCR"]
    assert d.role == "excluded" and any("business has stopped" in r for r in d.reasons)


def test_b_idle_reads_the_opening_only():
    stopped = Cand(symbol="S", name="Stop Ltd", about="Incorporated in 1990, Stop Ltd used to make gears, but operations have been "
                                                         "discontinued since FY12. It plans to diversify into real estate.")
    assert "discontinued" in CL.idle(stopped)
    assert CL.idle(Cand(symbol="L", name="Liq Ltd", about="Liq Ltd is under liquidation pursuant to the Insolvency and Bankruptcy Code."))
    running = Cand(symbol="R", name="Run Ltd", about="Run Ltd develops residential projects in Pune. In 2005 it stopped manufacturing "
                                                     "textiles. Its projects span 2 million square feet.")
    assert CL.idle(running) == ""                       # a past business said past its opening is history, not its business now
    assert CL.idle(Cand(symbol="N", name="N Ltd")) == ""   # no words: never removed


def test_b_verify_excludes_a_stopped_business_whatever_placed_it():
    x = LayerDef(id="residential", name="Residential developers", role="core")
    ctx = _ctx("Real estate", ["Residential, Commercial Projects"], [x])
    c = Cand(symbol="S", name="Stop Ltd", industry=["Realty", "Residential, Commercial Projects"],
             about="Stop Ltd used to make gears, but operations have been discontinued since FY12.")
    f = {"idle": CL.idle(c), "industry_theme": True, "v1_placed": True}
    v = VE.verify(_core("S", x.id), c, f, ctx)
    assert v.role == "excluded" and v.layer is None


# ---------- c. a layer of investment trusts holds trusts ----------
def test_c_coromandel_is_out_of_the_trusts_layer_and_phoenix_with_the_malls():
    d = _d("real-estate")
    assert d["COROENGG"].role == "core" and "trust" not in (_layer("real-estate", d["COROENGG"]) or "").lower()
    assert any("a layer of investment trusts" in r for r in d["COROENGG"].reasons)
    assert _layer("real-estate", d["PHOENIXLTD"]) == "Mall owners"
    for s in ("EMBASSY-RR", "MINDSPACE-RR", "BIRET-RR", "PSPLATINA"):          # the trusts stay
        assert _layer("real-estate", d[s]) == "Rent-yielding commercial property trusts"


def test_c_not_of_form_and_form_layer():
    trusts = LayerDef(id="trusts", name="Rent-yielding commercial property trusts", role="core")
    malls = LayerDef(id="malls", name="Mall owners", role="core")
    homes = LayerDef(id="homes", name="Residential developers", role="core")
    ctx = _ctx("Real estate", ["Residential, Commercial Projects"], [trusts, malls, homes],
               earns={"trusts": "property", "malls": "property", "homes": "development"})
    ctx.industry_layer = {CL.T.norm("Residential, Commercial Projects"): "homes"}
    builder = Cand(symbol="B", name="Build Co Ltd", industry=["Realty", "Residential, Commercial Projects"],
                   about="Build Co Ltd executes civil construction and property-development work.")
    mall = Cand(symbol="M", name="Fenix Co Ltd", industry=["Realty", "Residential, Commercial Projects"],
                about="Fenix Co Ltd is engaged in the operation and management of malls.")
    reit = Cand(symbol="R", name="Office Parks REIT", industry=["Realty"], about="Office Parks REIT owns office parks.")
    said = Cand(symbol="T", name="Prop Share", industry=["Realty"], about="Prop Share is a small and medium real estate investment trust.")
    assert CL.not_of_form(builder, trusts) and CL.not_of_form(mall, trusts)
    assert not CL.not_of_form(reit, trusts) and not CL.not_of_form(said, trusts)
    assert not CL.not_of_form(builder, homes)                                   # only a layer named for trusts
    assert not CL.not_of_form(Cand(symbol="N", name="N Ltd"), trusts)          # no words: never moved
    assert CL.form_layer(mall, ctx, trusts) == "malls"                         # the same way of earning, by its own words
    assert CL.form_layer(builder, ctx, trusts) == "homes"                      # else its official industry's layer
    builder.map_layer = trusts.name
    assert CL.mapped_layer(builder, ctx) == "homes" and "investment trusts" in CL.layer_moved_why(builder, ctx)
    reit.map_layer = trusts.name
    assert CL.mapped_layer(reit, ctx) == "trusts" and CL.layer_moved_why(reit, ctx) == ""


# ---------- d. a layer named for no work, of another way of earning ----------
def test_d_softwares_makers_layer_counts_none_of_them():
    d = _d("us-software")
    layers = {x.name: x for x in _gold("us-software").membership.layers}
    # rel236 (changed on purpose): the part is shown under a plain name; its companies are of different industries, so it says no one kind of goods
    assert layers["Makers of other products"].role == "adjacent"
    for s in ("AVGO", "CSCO", "TTD", "AXON", "NRDS"):
        assert not (d[s].role == "core" and _layer("us-software", d[s]) == "Makers of other products"), s
    for s in ("TTD", "AXON", "NRDS"):
        assert not d[s].counted(), s
    # truth: Broadcom's and Cisco's software is a segment of theirs, in a software layer
    for s in ("AVGO", "CSCO"):
        assert d[s].role == "conglomerate_segment" and _layer("us-software", d[s]) == "Data and developer infrastructure software", s


def test_d_it_services_own_industry_member_keeps_its_count():
    d = _d("it-services")
    assert d["ASMS"].role == "core"                                            # truth: core (its official industry is the theme's)
    assert d["GRINDWELL"].role == "adjacent"                                   # an abrasives maker, IT services a line of its own


def test_d_no_work_rule_is_the_layers_name_and_way_of_earning():
    m = {"value_chain": [{"layer": "Makers of their own products", "companies": [{}],
                          "model": {"family": "making", "line": "They earn mainly from selling products of their own. Shown, never ranked."}},
                         {"layer": "Cloud applications", "companies": [{}] * 5, "model": {"family": "software"}},
                         {"layer": "Chip design tools", "companies": [{}], "model": {"family": "making"}}]}
    fam = VT.map_families(m)
    home = VT.home_family(m, fam)
    assert home == "software"
    makers = LayerDef(id="makers-of-their-own-products", name="Makers of their own products", role="core")
    tools_ = LayerDef(id="chip-design-tools", name="Chip design tools", role="core")
    cloud = LayerDef(id="cloud-applications", name="Cloud applications", role="core")
    assert "no work of its own" in VT._no_work(m, makers, fam, home)
    assert "selling products of their own" in VT._no_work(m, makers, fam, home)
    assert VT._no_work(m, tools_, fam, home) == ""              # a layer named for work of its own is judged by its work
    assert VT._no_work(m, cloud, fam, home) == ""               # the theme's own way of earning
    assert VT._no_work(m, makers, fam, "making") == ""          # a makers' theme: its own way
    got = VT.vet(m, "Software", [makers, cloud, tools_], {}, [])
    assert set(got) == {"makers-of-their-own-products"} and got["makers-of-their-own-products"].kind == VT.NO_WORK


def test_d_also_theme_way_reads_the_maps_model_tags():
    ctx = _ctx("Software")
    ctx.home_earns = "software"
    chips = Cand(symbol="C", name="Chips Inc", map_model="fabless", map_model_tags=["software"])
    plain = Cand(symbol="P", name="Plain Inc", map_model="manufacturing", map_model_tags=[])
    own = Cand(symbol="O", name="Own Inc", map_model="software", map_model_tags=["manufacturing"])
    assert VE.also_theme_way(chips, ctx) and not VE.also_theme_way(plain, ctx) and not VE.also_theme_way(own, ctx)
