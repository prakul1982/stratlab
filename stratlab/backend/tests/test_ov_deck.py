"""ov252: what the owner's review of December 2026 found in the finished decks, each a rule with its test: rows of dashes, one tiny table a section, a line on a
company's legal name, a share of a total that lacks a large company, a build with no documents offered as one that passed."""
import functools

import pytest

from app.theme_engine.contracts import to_json
from app.theme_engine.docs import refs, web
from app.theme_engine.gates import layout as GL
from app.theme_engine.narrative import blurbs as BL


@functools.lru_cache(maxsize=4)
def _golden(slug):
    from tests.theme_engine import r2b_fixtures as F
    return F.golden(slug)


def _bare(model, syms):
    """The model with every stored figure of some companies gone."""
    cos = dict(model.companies)
    for s in syms:
        c = cos[s]
        cos[s] = c.model_copy(update={"figures": c.figures.model_copy(update={"figures": {}, "history": {}})})
    return model.model_copy(update={"companies": cos})


def test_a_counted_company_with_no_figure_is_named_and_is_no_row_of_dashes():
    model, about = _golden("cement")
    part = max(model.layers, key=lambda x: len(x.members))
    gone = list(part.members)[-2:]
    d = to_json(web.all_three(_bare(model, gone), about)["analysis"])
    tables = {b["id"]: b for s in d["sections"] for b in s["blocks"] if b.get("rows")}
    assert not {r["key"] for r in tables["companies"]["rows"]} & set(gone)
    said = "".join(x["text"] for r in tables["companies_bare"]["rows"] for x in r["cells"]["names"])
    from app.theme_engine.docs import spec as S
    assert all(S.name_cell(model, s)["text"] in said for s in gone)


def test_a_part_whose_companies_have_no_figures_has_no_page():
    from app.theme_engine.docs.sections import chain
    from app.theme_engine.docs.sections.base import ctx_for
    model, about = _golden("cement")
    own = chain.own_page_layers(ctx_for(model, "analysis", about))
    x = own[-1]
    left = [y.def_.id for y in chain.own_page_layers(ctx_for(_bare(model, x.members), "analysis", about))]
    assert x.def_.id not in left and left


@pytest.mark.parametrize("slug", ["us-software", "us-reits", "nbfcs"])
def test_the_appendix_has_one_table_of_figures_to_read_with_care_and_no_line_without_its_page(slug):
    model, about = _golden(slug)
    d = to_json(web.all_three(model, about)["analysis"])
    _pages, pg, _r, _a = GL.laid_out(d)
    at_back = [pl.block for p in pg.pages if p.kind == "appendix" for pl in p.placements]
    assert len({b for b in at_back if b.startswith("marks:")}) <= 1
    assert not [b for b in at_back if pg.blocks[b].kind == "text" and not b.endswith(":note")]
    for b in set(at_back):
        if b.startswith("marks:"):
            rows = [tuple(r) for r in pg.tables.get(b, pg.blocks[b].table).rows]
            assert len(rows) == len(set(rows)) and rows


def test_no_share_is_stated_of_a_market_value_total_that_lacks_a_large_company():
    model, _ = _golden("us-software")
    assert not model.aggregates["theme:cap:sum"].complete
    assert not refs.usable(model, "theme:cap:top3") and refs.display(model, "theme:cap:top3") == "\u2013"
    whole, _ = _golden("cement")
    assert whole.aggregates["theme:cap:sum"].complete and refs.usable(whole, "theme:cap:top3")


def test_a_companys_line_is_of_its_business():
    for w in ("AngloGold Ashanti's legal and commercial name is AngloGold Ashanti plc.", "Franco Nevada is traded on the Toronto Stock Exchange and New York Stock Exchange.",
              "Agnico Eagle Mines has full exposure to higher gold prices consistent with its policy.", "Acme Mining is headquartered in Toronto."):
        name = w.split(" is ")[0].split("'s")[0].split(" has ")[0]
        assert BL.weak(w, name), w
    assert not BL.weak("Kinross Gold's mines are located in Brazil, Mauritania, and the United States.", "Kinross Gold")
    assert not BL.weak("Acme Homes is based in Pune and builds and sells flats.", "Acme Homes")
    also = BL.lines_of("Newmont Corporation is a gold producer with mines in 12 countries. Newmont is also engaged in the production of copper, silver, lead, and zinc.", "Newmont Corp")
    assert any(x.startswith("Newmont also produces copper") for x in also) and not any(x.startswith("Newmont produces copper") for x in also)
    sv = BL.lines_of("Silvercorp Metals Inc. (Silvercorp) is a Canadian-based, China-focused precious metals company engaged in the acquisition, exploration, "
                     "and development of silver-containing properties.", "Silvercorp Metals Inc")
    assert sv and all(x.startswith("Silvercorp Metals ") for x in sv)


def test_a_part_with_a_company_counted_is_not_said_to_be_listed_only():
    from app.theme_engine.narrative import layer_text as LT
    model, _ = _golden("cement")
    x = next(y for y in model.layers if y.members)
    m2 = model.model_copy(update={"layers": [y.model_copy(update={"def_": y.def_.model_copy(update={"role": "adjacent"})}) if y is x else y for y in model.layers]})
    assert "never counted" not in LT.role_line(m2, x.def_.id)


def test_a_build_with_no_documents_or_no_figures_is_refused():
    from app.theme_engine.contracts import GateReport
    from app.theme_engine.gates.run import refused
    for note in ("documents: not built (KeyError: 'x')", "figures: none of the 6 counted members has stored figures"):
        r = refused(GateReport(stage="combined", grade="incomplete", score=100, passed=True, incomplete=[note]))
        assert not r.passed and r.counts["P0"] == 1
    for note in ("revenue: 67 of the 122 counted members have no revenue figure", "must-lists: none"):
        assert refused(GateReport(stage="combined", grade="incomplete", score=100, passed=True, incomplete=[note])).passed


def test_a_margin_is_whole_only_where_the_source_states_whole_points():
    model, _ = _golden("us-software")
    x = next(y for y in model.layers if (a := model.aggregates.get(f"layer:{y.def_.id}:ebitda:median")) and a.value is not None)
    ref = f"layer:{x.def_.id}:ebitda:median"
    seven = model.model_copy(update={"aggregates": {**model.aggregates, ref: model.aggregates[ref].model_copy(update={"value": 7.0})}})
    assert refs.display(seven, ref) == "7.0%"
    assert refs._whole(_golden("cement")[0], [7.0, 12.0]) and not refs._whole(model, [7.0, 12.0])


@pytest.mark.parametrize("slug", ["cement", "us-software", "us-semiconductors", "nbfcs", "it-services"])
def test_the_page_and_the_deck_count_the_same_companies_and_print_the_same_totals(slug):
    """One model behind both: the page's members, parts, totals and medians are the deck's own ids, and a part's companies on the page are the ones its deck counts."""
    from app.theme_engine import compat
    model, about = _golden(slug)
    dive = compat.model_to_dive(model, model.header.region)
    deck = to_json(web.all_three(model, about)["analysis"])
    n = int(model.aggregates["theme:members:count"].value)
    assert dive["members"] == n == dive["membership"]["confirmed"] and deck["counts"]["members"]["text"] == str(n)
    assert dive["sections"]["size"]["companies"] == n
    counted = {}
    for b, ml in zip(dive["layers"], [x for x in model.layers if x.members or x.adjacent]):
        mine = {r["symbol"] for r in b["companies"] if r["status"] == "core"}
        assert mine == set(ml.members), ml.def_.name
        counted[ml.def_.name] = len(mine)
    assert len(set().union(*(set(x.members) for x in model.layers))) == n
    if "theme:cap:sum" in model.aggregates:
        assert dive["sections"]["size"]["total_cap"] == model.aggregates["theme:cap:sum"].value
    for k in ("pe", "pb", "ev_ebitda"):
        a = model.aggregates.get(f"theme:{k}:median")
        got = dive["sections"]["valuation"][k]
        if a is not None and got:
            assert got.get("median") == a.value and got.get("n", a.n) == a.n


def test_a_long_list_of_names_takes_rows_of_fifty_and_never_runs_off_its_page():
    from app.theme_engine.docs.sections import appendix as AP
    model, about = _golden("us-software")
    syms = sorted(model.companies)[:130]
    rows = AP.names_rows(model, "x", "Part", syms)
    assert [r["cells"]["group"]["text"] for r in rows] == ["Part", "Part (continued)", "Part (continued)"]
    assert [sum(1 for c in r["cells"]["names"] if c["text"] != ", ") for r in rows] == [50, 50, 30]
    big = max(model.layers, key=lambda x: len(x.members))
    d = to_json(web.all_three(_bare(model, big.members), about)["analysis"])
    assert not [f for f in GL.check_doc("analysis", d) if f.severity == "P0"]


@pytest.mark.parametrize("w", [12.133, 5.0, 3.9])
def test_the_largest_share_of_a_ranked_mix_stays_inside_its_picture(w):
    from app.theme_engine.layout.grid import Box
    from app.theme_engine.layout.scene import Scene
    from app.theme_engine.viz import multiples as V
    sc = Scene(w=w, h=2.4)
    V._ranked(sc, Box(0, 0, w, 2.4), [{"name": "Residential developers", "value": 95.9, "display": "95.9%"}, {"name": "Mall owners", "value": 4.0, "display": "4.0%"}], 11)
    d = sc.to_dict()
    assert all(i["x"] + i["w"] <= w + 1e-6 for i in d["items"])


def test_a_total_that_lacks_some_companies_says_how_many_it_is_from():
    """"Its 45 companies sell $80 m" was said of a part where 8 have a revenue figure."""
    def leads(o):
        for v in (o.values() if isinstance(o, dict) else o if isinstance(o, list) else ()):
            yield from leads(v)
        if isinstance(o, dict) and isinstance(o.get("lead"), list):
            yield "".join(x.get("text", "") for x in o["lead"])
    model, about = _golden("us-software")
    whole = list(leads(to_json(web.all_three(model, about)["analysis"])))
    big = max(model.layers, key=lambda x: len(x.members))
    short = list(leads(to_json(web.all_three(_bare(model, big.members[3:]), about)["analysis"])))
    assert whole and short
    n = len(big.members)
    assert not [x for x in short if x.startswith(f"Its {n} companies sell")]
    a = model.aggregates["theme:revenue:sum"]
    assert [x for x in whole if x.startswith("Together the ")]
    assert any(x.startswith("Together the companies ") for x in whole) == (a.n == a.of)
