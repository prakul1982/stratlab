"""r1m (release 1 follow-up, M11): v2 membership made to match truth, as rules, on the golden captures and on small built themes.

1. the map's adjacent layers (equipment and cable makers in Utilities, device makers in Hospitals, distribution in Insurance) and US-listed
   companies based abroad are adjacent, never counted, unless strong words of their own say core;
2. a conglomerate with no stored segments is listed as one (conglomerate_segment, its reason, no_segments gap), never "unconfirmed" for lack
   of data, and in no total until its segment is stored; a "Diversified <the theme's own business>" industry is no conglomerate by itself;
3. without an AI answer the map's placement stands (a small layer of the map kept, never merged into another business) unless the official
   industry and the company's own words clearly say another layer's work; a vetoed placement is re-placed where its words fit;
4. a company of the theme's official industry that v1 never placed enters only on its own words (else unconfirmed, listed);
5. a gate report with nothing to test for figures, revenue, must-lists or segments says "incomplete", never A."""
from __future__ import annotations

from functools import lru_cache

import pytest

from app.theme_engine import pipeline, store
from app.theme_engine.contracts import Finding, Membership, MembershipDecision, RecallItem
from app.theme_engine.gates import run as GR
from app.theme_engine.universe import build as U
from app.theme_engine.universe import layers as LA
from tests.theme_engine import r1a_fixtures as F
from tools import golden


@lru_cache(maxsize=None)
def _gold(slug: str):
    data = golden.inputs(slug)
    return data, U(data["region"], data["theme"], data["map"], golden.GoldenSource(data))


def _d(slug: str) -> dict:
    return {d.symbol: d for d in _gold(slug)[1].membership.decisions}


def _layer(slug: str, sym: str) -> str | None:
    b = _gold(slug)[1]
    d = _d(slug)[sym]
    return next((x.name for x in b.membership.layers if x.id == d.layer_id), None)


# ---------- 1. adjacent layers and companies based abroad ----------
@pytest.mark.parametrize("slug", ["utilities", "hospitals", "insurance", "indian-pharma", "textiles"])
def test_the_maps_adjacent_layers_are_the_ones_v1_marks(slug):
    data, _b = _gold(slug)
    src = golden.GoldenSource(data)
    got = set(LA.map_roles(data["map"], data["theme"], src.about, src.segments))
    want = {LA.layer_id(b["layer"]) for b in data["dive"]["layers"] if b.get("adjacent")}
    # (changed on purpose, golden-admin, 12 Dec: the captures re-taken from production through the admin route) every layer v1 marks;
    # a layer only v2 marks is one v1 also leaves out of every total (no layer in its dive, or none of its companies counted), so the
    # totals agree: hospitals' and textiles' "Distribution and trading" (hospitals' truth places Health X Platform there, adjacent)
    assert got >= want
    counted = {LA.layer_id(b["layer"]): b.get("n") or 0 for b in data["dive"]["layers"]}
    assert all(counted.get(k, 0) == 0 for k in got - want), (got - want, counted)


def test_equipment_and_cable_makers_in_utilities_are_adjacent_and_the_power_companies_core():
    d = _d("utilities")
    for s in ("ABB", "BHEL", "POLYCAB", "KEI", "CGPOWER", "SUZLON"):
        assert d[s].role == "adjacent" and not d[s].counted(), s
        assert any("marks its layer" in r for r in d[s].reasons), s
    for s in ("NTPC", "POWERGRID", "TATAPOWER", "TORNTPOWER"):
        assert d[s].counted(), s
    # distribution of electricity is a core layer's own work here, never a customer's
    assert not any("customer" in r for r in d["TATAPOWER"].reasons)


def test_pb_fintech_and_a_claims_administrator_are_adjacent_in_insurance():
    d = _d("insurance")
    assert d["POLICYBZR"].role == "adjacent" and _layer("insurance", "POLICYBZR") == "Distribution and aggregation"
    assert d["MEDIASSIST"].role == "adjacent" and _layer("insurance", "MEDIASSIST") == "Distribution and aggregation"


def test_us_listed_companies_based_abroad_are_counted_and_said_to_be_so():
    """(changed on purpose, ov252: the owner's yes of 26 to 29 December 2026, they were adjacent until then)"""
    d = _d("us-semiconductors")
    for s in ("TSM", "ASML", "ARM", "ASX", "STM"):
        assert d[s].counted() and any(r.startswith("based abroad and listed in the US") for r in d[s].reasons), s
    assert d["NVDA"].counted() and d["AVGO"].counted()


# ---------- 2. conglomerates ----------
def test_a_well_quoted_conglomerate_with_no_segments_is_listed_as_one():
    d = _d("fmcg")
    itc = d["ITC"]
    assert itc.role == "conglomerate_segment" and itc.confidence == "medium" and not itc.counted()
    assert _layer("fmcg", "ITC") == "Cigarette and tobacco manufacturers"
    assert any("counted by its segment of the theme's business once its segments are stored" in r for r in itc.reasons)
    assert any(g.symbol == "ITC" and g.gap == "no_segments" for g in _gold("fmcg")[1].membership.data_gaps)
    assert d["HINDUNILVR"].counted()          # "Diversified FMCG" in an FMCG theme is the theme's own business, no conglomerate
    assert _d("chemicals-india")["DCMSHRIRAM"].role == "conglomerate_segment"


def test_a_conglomerate_with_no_segment_is_in_no_total():
    w = F.fmcg()
    w.companies["CONGL"]["segments"] = []
    b = U("IN", F.FMCG, w.m, w.src(), **w.readers())
    d = {x.symbol: x for x in b.membership.decisions}
    assert d["CONGL"].role == "conglomerate_segment" and d["CONGL"].role != "unconfirmed"
    built = pipeline.run("IN", F.FMCG, w.m, None, w.src(), w.pages.get, None, store.Store(store.MemoryBackend()), built_at="2026-12-12T00:00:00+00:00",
                         membership=(b.membership, b.companies))
    rev = built.model.aggregates["theme:revenue:sum"]
    assert "CONGL" not in rev.members and "CONGL" not in (rev.extra.get("attributed") or {})
    assert any("segments:" in x for x in built.report.incomplete)


# ---------- 3. the map's placement first ----------
def test_the_maps_placement_stands_without_clear_evidence():
    # (changed on purpose, golden-admin, 12 Dec: production's map no longer splits the layer by size) the map's own layer
    assert _layer("private-banks", "KTKBANK") == "Regional and mid-sized banks"
    assert _layer("hospitals", "MEDANTA") == "Regional hospital groups"           # "multi-specialty" words alone never move it
    assert _layer("us-reits", "CCI") == "Towers, data centres and niche property"  # the map's layer, renamed to six words
    assert _layer("insurance", "STARHEALTH") == "Health insurance underwriting"     # a small map layer kept, not merged into Life


def test_official_industry_and_own_words_together_move_a_company_off_its_map_layer():
    d = _d("chemicals-india")
    # (changed on purpose, golden-admin, 12 Dec: production's map now places UPL in that layer itself, so it stays there; the move is
    # Kothari Petrochemicals', mapped to "Specialty and performance chemicals (larger)", its official industry and own words petrochemical)
    assert _layer("chemicals-india", "UPL") == "Custom synthesis and agrochemicals"
    assert _layer("chemicals-india", "KOTHARIPET") == "Organic intermediates and petrochemical derivatives"
    assert any("its official industry" in r and "so do its own words" in r and "placed there" in r for r in d["KOTHARIPET"].reasons)


def test_a_vetoed_placement_is_replaced_where_its_words_fit():
    d = _d("utilities")
    assert d["GAIL"].counted() and _layer("utilities", "GAIL") == "City gas distribution"
    assert d["GAIL"].vetoes and any("vetoed from" in r for r in d["GAIL"].reasons)


# ---------- 4. official-industry companies v1 never placed ----------
@pytest.mark.parametrize("slug", ["it-services", "indian-pharma", "nbfcs"])
def test_an_industry_company_v1_never_placed_counts_only_on_its_own_words(slug):
    b = _gold(slug)[1]
    for x in b.membership.decisions:
        c = b.candidates[x.symbol]
        if "map" in c.sources or c.sources & {"must_list", "index_list"}:
            continue
        if x.counted():
            assert any(e.kind in ("description_quote", "segment") for e in x.evidence), x.symbol
        elif x.role == "unconfirmed" and any("never placed it" in r for r in x.reasons):
            assert x.confidence == "low"


def test_a_bank_of_the_theme_industry_the_map_never_named_needs_its_own_words():
    w = F.banks()
    quiet = F._co("PBQ", "Quiet Bank Ltd", "Private Sector Bank", "Quiet Bank Ltd was incorporated in 1994 at Pune.", 5000, 25000)
    said = F._co("PBS", "Said Bank Ltd", "Private Sector Bank", "Said Bank Ltd is a private bank with 90 branches.", 5000, 26000)
    w2 = F.World(list(w.companies.values()) + [quiet, said], w.m, listed={"symbols": set(w.companies) | {"PBQ", "PBS"} - {"OLDB"},
                                                                          "day": "2026-12-10"})
    w2.pages["OLDB"]["price_at"] = "2025-01-10"
    b = U("IN", F.BANKS, w2.m, w2.src(), **w2.readers())
    d = {x.symbol: x for x in b.membership.decisions}
    assert "industry" in b.candidates["PBQ"].sources and "map" not in b.candidates["PBQ"].sources
    assert d["PBQ"].role == "unconfirmed" and d["PBQ"].confidence == "low" and any("never placed it" in r for r in d["PBQ"].reasons)
    assert d["PBS"].counted() and any(e.kind == "description_quote" for e in d["PBS"].evidence)
    assert d["PB0"].counted()                  # the map's own placement of the theme's industry still counts


# ---------- 5. incomplete gate reports ----------
def test_a_gate_report_with_nothing_to_test_is_incomplete_never_a():
    mem = Membership(theme_id="t", region="IN", name="T", decisions=[MembershipDecision(symbol="A", role="core", confidence="high")])
    why = GR.incomplete(mem, {})
    assert [x.split(":")[0] for x in why] == ["figures", "must-lists"]
    assert GR.grade([], why).grade == "incomplete" and GR.grade([], why).passed
    assert GR.grade([Finding(code="M1", severity="P0")], why).grade == "F"
    listed = mem.model_copy(update={"recall_report": [RecallItem(symbol="A", source="must_list", outcome="in", why="named")]})
    assert [x.split(":")[0] for x in GR.incomplete(listed, {})] == ["figures"]
    assert GR.grade([], []).grade == "A"


# ---------- the golden harness ----------
def test_the_golden_harness_reads_truth_and_descriptions_as_ci_does():
    t = golden.truth("us-semiconductors")
    assert "ON" in {c["symbol"] for c in t["companies"]}            # never YAML's true
    src = golden.GoldenSource(golden.inputs("fmcg"))
    assert all(not str(a).startswith("{") for a in src._about.values())


def test_a_bank_of_the_theme_s_own_industry_is_counted_whole(monkeypatch):
    """Release 247: Kotak Mahindra Bank was listed in Private banks and in no total ("its theme segment is not attributed"): its segments (retail,
    corporate, treasury, insurance, broking) are how a bank reports, not other businesses."""
    from app.intel import theme_data as D
    _gold.cache_clear()
    monkeypatch.setattr(D, "is_diversified", lambda *a, **k: True)
    try:
        d = _d("private-banks")
    finally:
        _gold.cache_clear()
    banks = [s for s in ("KOTAKBANK", "HDFCBANK", "ICICIBANK", "AXISBANK") if s in d]
    assert "KOTAKBANK" in banks and all(d[s].role == "core" and d[s].counted() for s in banks), {s: d[s].role for s in banks}
