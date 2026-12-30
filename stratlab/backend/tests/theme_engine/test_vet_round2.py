"""vet lane, round 2 (13 Dec 2026, the coordinator's decisions): commodity processors in a branded-goods theme, one way to count the parts,
no title repeated, an adjacent layer's own-word members counted in a core layer, the size floor for adjacent companies, and a conglomerate
with no stored segment never leading a part."""
from __future__ import annotations

import functools

from app.theme_engine.universe import vet as VT


@functools.lru_cache(maxsize=None)
def _gold(slug):
    from app.theme_engine import universe as U
    from tools import golden as G
    d = G.inputs(slug)
    return U.build(d["region"], d["theme"], d["map"], G.GoldenSource(d))


def _d(slug):
    return {x.symbol: x for x in _gold(slug).membership.decisions}


@functools.lru_cache(maxsize=None)
def _docs(slug):
    from app.theme_engine.contracts import to_json
    from app.theme_engine.docs import web
    from tests.theme_engine import r2b_fixtures as F
    model, about = F.golden(slug)
    return model, {k: to_json(v) for k, v in web.all_three(model, about).items()}


# ---------- a. commodity processors ----------
def test_a_commodity_processor_in_a_branded_goods_theme_is_adjacent():
    assert VT.commodity_processor("Gujarat Peanut & Agri Products Ltd", "Gujarat Peanut & Agri Products Ltd specializes in the processing "
                                  "and export of peanuts and other agricultural commodities")
    assert VT.commodity_processor("Kovilpatti Lakshmi Roller Flour Mills Ltd", "KLRFM has a flagship brand Kuthuvilakku. It does process of "
                                  "wheat into Maida, Sooji, Whole Wheat Atta")              # a brand of a commodity is no consumer brand
    assert not VT.commodity_processor("Bikaji Foods International Ltd", "Bikaji is one of India's largest ethnic snacks makers")
    assert not VT.commodity_processor("Marico Ltd", "Marico is one of India's leading consumer goods companies, operating in edible oils")
    d = _d("fmcg")
    for s in ("GPAPL", "TIRUSTA", "MEGASTAR", "JAYSREETEA"):        # truth.yaml: Jay Shree Tea adjacent
        assert d[s].role == "adjacent" and not d[s].counted(), s
        assert any("processes or trades a commodity" in r for r in d[s].reasons), s
    for s in ("NESTLEIND", "BRITANNIA", "HINDUNILVR", "BIKAJI"):
        assert d[s].counted(), s
    assert VT.branded_theme(_gold("fmcg").candidates and {"summary": "Large companies earn on brand strength"})
    assert not VT.branded_theme({"summary": "Spinners and weavers earn on spreads over volatile raw material"})


def test_a_conglomerate_with_no_stored_segment_leads_no_part():
    model, docs = _docs("fmcg")
    for x in model.layers:
        for p in model.lens.peer_shares.get(x.def_.id) or []:
            assert model.companies[p["symbol"]].decision.role == "core", (x.def_.name, p)
    cig = next(x for x in model.layers if x.def_.name == "Cigarette and tobacco manufacturers")
    assert "ITC" not in cig.members and "ITC" in cig.adjacent


# ---------- b. one way to count the parts ----------
def test_every_page_counts_the_parts_one_way():
    model, docs = _docs("fmcg")
    shown = sum(1 for x in model.layers if x.members or x.adjacent)
    counted = sum(1 for x in model.layers if x.members)
    assert shown > counted
    for kind in ("analysis", "web"):
        cover = next(s for s in docs[kind]["sections"] if s["id"] == "cover")
        chain = next(s for s in docs[kind]["sections"] if s["id"] == "value_chain")
        # (changed on purpose, deck241: the deck's first page says who holds the value; its chain's page counts the parts)
        for sec in ((cover, chain) if kind == "web" else (chain,)):
            assert f"{shown} parts make" in sec["headline"] and f"{counted} with companies counted" in sec["headline"], (kind, sec["headline"])
    _m, banks = _docs("private-banks")                              # every part counted: the clause is not printed
    assert "with companies counted" not in next(s for s in banks["web"]["sections"] if s["id"] == "cover")["headline"]


# ---------- c. no title repeated ----------
def test_d12_fires_on_two_titles_of_one_finding_and_not_on_the_golden_documents():
    from app.theme_engine.gates import design as D
    model, docs = _docs("it-services")
    spec = docs["analysis"]
    assert not D.repeat_findings("analysis", spec)
    # (changed on purpose, deck241: "How the parts earn" is titled with one figure now, the share of the profit its largest parts make, and a
    # title of one figure is never compared; the margin bridge's title cites three)
    bridge = next(s for s in spec["sections"] if s["id"] == "bridge")
    broken = {**spec, "sections": [dict(s, headline_spans=bridge["headline_spans"]) if s["id"] == "scorecard" else s for s in spec["sections"]]}
    got = D.repeat_findings("analysis", broken)
    assert got and got[0].code == "D12"
    # deck241: the map's title says who holds most of the market value, so the valuation's no longer does (one figure: the check is blind to it)
    # (changed on purpose, ov252: no share is stated of a total that lacks a large company's market value, as us-software's does)
    for slug, on in (("it-services", ["cover"]), ("us-software", [])):
        secs = _docs(slug)[1]["analysis"]["sections"]
        assert [s["id"] for s in secs if any(x.get("ref") == "theme:cap:top3" for x in s["headline_spans"])] == on


# ---------- d. an adjacent layer's own-word members ----------
def test_a_member_whose_own_words_make_it_the_themes_is_counted_in_a_core_layer():
    b = _gold("us-software")
    roles = {x.id: x.role for x in b.membership.layers}
    for x in b.membership.decisions:
        if x.counted() and x.layer_id:
            assert roles[x.layer_id] == "core", (x.symbol, x.layer_id)
    s = _d("us-software")["EPAM"]   # SAIC, read whole, is a government IT contractor (adjacent, as CACI in truth)
    assert s.counted() and any("counted in “" in r for r in s.reasons)


# ---------- e. the size floor for adjacent companies ----------
def test_an_adjacent_company_under_the_floor_is_named_in_one_compact_line():
    from app.theme_engine.universe.roles import FLOOR_SAYS
    d = _d("fmcg")
    small = [s for s, x in d.items() if x.role == "adjacent" and any(r.startswith(FLOOR_SAYS) for r in x.reasons)]
    assert small
    _m, docs = _docs("fmcg")
    ap = next(s for s in docs["analysis"]["sections"] if s["id"] == "appendix")
    floor = next(b for b in ap["blocks"] if b["id"] == "listed_floor")
    assert floor["rows"] and all(len([x for x in r["cells"]["names"] if x.get("name")]) >= 1 for r in floor["rows"])
    listed = next((b for b in ap["blocks"] if b["id"] == "listed"), None)
    assert listed is None or "under the size and quality floor" not in str(listed)     # never a row each in the dense list
