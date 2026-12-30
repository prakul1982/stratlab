"""rel236 (a customer's report on the live Paper and Paperboard, Airlines and travel, Semiconductors and Biotech themes, 25 Dec 2026): who is of a
theme, in which part and under which name, by one set of rules (intel/theme_kinds) that the map, the public pages and the deck engine all read."""
from __future__ import annotations

import functools
import json
from datetime import datetime, timedelta, timezone

import pytest

from app import public_themes as P
from app.intel import sec
from app.intel import theme_data as D
from app.intel import theme_kinds as K

PAPER, TRAVEL, CHIPS, BIO = "Paper and Paperboard", "Airlines and travel", "Semiconductors", "Biotech"
UFLEX = "Uflex Ltd is a leading Indian multinational company which is engaged in the manufacturing and sale of flexible packaging products."
CARTONS = "Incorporated in 1987, TCPL Packaging Ltd manufactures paperboard-based packaging materials and flexible packaging products"
ABROAD = "Western Overseas Study Abroad Limited is engaged in providing educational and immigration advisory services, and offering visa advice."
AGENT = ("Established in 1881, Thomas Cook (India) Limited is a leading integrated travel and financial services company in India, offering forex, MICE, "
         "leisure travel, insurance, and visa services.")
RAIL = ("IRCTC is the only company authorized by the Indian government to provide online railway tickets, catering services, and packaged drinking "
        "water at railway stations and trains in India")
CHARTER = ("Incorporated in 2013, TAAL Enterprises Ltd is in the business of providing Aircraft Charter Services Business Overview: Company was in the Air "
           "Charter business. However, after an aircraft accident, company is not operating aircrafts. It is merging its engineering subsidiary.")
SCANNERS = "OSI Systems, Inc. is a vertically integrated designer and manufacturer of specialized electronic systems and components for critical applications."
INTEL = "We are a global designer and manufacturer of semiconductor products. Our customers primarily include OEMs, ODMs, CSPs, and other manufacturers."
PFIZER = "Pfizer Inc. is a research-based, global biopharmaceutical company."
PREP, BIOL = "Pharmaceutical Preparations", "Biological Products, (No Diagnostic Substances)"


def _c(sym, ind="", cap=1000.0, name=""):
    return {"ticker": sym, "name": name or sym, "industry": ind, "cap": cap}


# ---------- 1. the main business must be the theme's ----------
@pytest.mark.parametrize("words,theme,ind,layer,said", [
    (UFLEX, PAPER, "Packaging", "Packaging", "flexible packaging"),
    ("Incorporated in 1994, Shree Rama Newsprint Ltd is engaged in production of packaged drinking water bottle.", PAPER, "Paper", "Mills", "bottled drinking water"),
    (ABROAD, TRAVEL, "Tour, Travel Related Services", "Hotels", "study-abroad"),
    (CHARTER, TRAVEL, "Airline", "Airlines", "no longer in this business"),
    (SCANNERS, CHIPS, "Semiconductors & Related Devices", "Makers of their own products", "name no chip"),
])
def test_a_company_whose_main_business_is_another_is_not_of_the_theme(words, theme, ind, layer, said):
    assert said in K.outside(_c("X", ind), words, theme, None, layer)


@pytest.mark.parametrize("words,theme,ind", [
    (CARTONS, PAPER, "Packaging"),                                  # paperboard first, flexible packaging one of its lines
    (AGENT, TRAVEL, "Tour, Travel Related Services"),               # visa services: the last of a list
    (RAIL, TRAVEL, "Tour, Travel Related Services"),
    (INTEL, CHIPS, "Semiconductors & Related Devices"),
    (UFLEX, "Packaging", "Packaging"),                              # in a theme of its own goods it stays
    (ABROAD, "Education", "Education"),
    ("", PAPER, "Packaging"),                                       # nothing said: nothing decided
])
def test_a_line_of_several_or_the_themes_own_goods_keep_it(words, theme, ind):
    assert K.outside(_c("X", ind), words, theme) == ""


def test_a_theme_of_biotech_alone_holds_no_large_pharma_consumer_health_or_laboratory_supplier():
    big, small = (lambda c: (63_000.0, 30.0)), (lambda c: (900.0, 20.0))
    assert "a large pharmaceutical company" in K.outside(_c("PFE", PREP, 150_000), PFIZER, BIO, big)
    assert K.outside(_c("MID", PREP, 9_000), PFIZER, BIO, small) == ""                       # the same words and code, not large
    assert K.outside(_c("AMGN", BIOL, 150_000), "Amgen operates in one operating segment: human therapeutics.", BIO, big) == ""      # filed as biologics
    assert K.outside(_c("ODD", PREP, 100), PFIZER, BIO, big) == ""                            # sales its market value doesn't bear out: a misread filing
    for name in ("Pharma and biotech", "Biotech and life sciences", "Drug makers"):
        assert K.outside(_c("PFE", PREP, 150_000), PFIZER, name, big) == "", name
    tools = "Alpha Teknova, Inc. is a leading producer of critical reagents for the discovery, development, and commercialization of novel therapies."
    assert "laboratories use" in K.outside(_c("TKNO", BIOL), tools, BIO)
    assert "consumer health" in K.outside(_c("PRGO", PREP), "Perrigo is a leading pure-play self-care company.", BIO)
    assert K.outside(_c("OWN", PREP), "We are a clinical-stage biotechnology company with reagents of our own.", BIO) == ""


# ---------- 2. one rule for companies based abroad ----------
def test_a_company_based_abroad_is_one_whichever_way_it_files(monkeypatch):
    monkeypatch.setattr(sec, "foreign_otc", lambda s: s == "IFNNY")
    assert "Form 20-F" in D.abroad_why("TSM", {"annual_form": "20-F"}) and "Form 40-F" in D.abroad_why("X", {"annual_form": "40-F"})
    assert "home regulator" in D.abroad_why("SKHY", {"no_numbers": sec.NO_RESULTS["home"]})
    assert "no annual report at the SEC" in D.abroad_why("IFNNY", {})
    assert D.abroad_why("INTC", {"annual_form": "10-K"}) == "" == D.abroad_why("NEW", {})
    assert D.abroad_why("IFNNY", {"annual_form": "10-K"}) == ""                               # it files a US annual report: its figures are here


# ---------- 3. a size word holds for every company ----------
def test_the_larger_half_is_larger_for_every_company():
    rows = [("A", 500, 10), ("B", 33, 900), ("C", 400, 1), ("D", 60, 1), ("E", 0, 999)]
    big, small, by = K.halves_of(rows)
    assert (big, small, by) == ({"A", "C"}, {"B", "D", "E"}, 1)                               # by revenue; one without it is never called larger
    assert K.halves_of([("A", 0, 10), ("B", 5, 90), ("C", 0, 40)])[2] == 2                    # too few revenues: by market value
    assert K.halves_of([("A", 0, 0), ("B", 0, 0)]) is None
    vc = [{"layer": "Mills (larger)", "scale": "larger", "sibling": "Mills (smaller)", "companies": [_c("B", cap=900), _c("C", cap=1)],
           "model": {"line": "They make. The larger half of one group by market value; the other is beside it."}},
          {"layer": "Mills (smaller)", "scale": "smaller", "sibling": "Mills (larger)", "companies": [_c("A", cap=10), _c("D", cap=1)], "model": {}}]
    K.recut_halves(vc, lambda c: ({"A": 500, "B": 33, "C": 400, "D": 60}[c["ticker"]], None))
    assert [{c["ticker"] for c in v["companies"]} for v in vc] == [{"A", "C"}, {"B", "D"}] and "by yearly revenue;" in vc[0]["model"]["line"]


# ---------- 4. a part's name says what its companies make ----------
def test_a_part_is_shown_by_what_its_companies_make():
    semi = ["Semiconductors & Related Devices"] * 3
    assert K.plain_part("Makers of their own products", CHIPS, semi) == "Makers of other semiconductor products" == K.plain_part("Makers of their own products", CHIPS)
    assert K.plain_part("Makers of their own products", "Software", ["Ordnance & Accessories", *semi[:1], "Aircraft Parts"]) == "Makers of other products"
    assert K.plain_part("Parts, component and ingredient makers (larger)", "Indian pharma", ["Pharmaceuticals"]) == "Suppliers of drug ingredients (larger)"
    assert K.plain_part("Fabless chip design", CHIPS, semi) == "Fabless chip design"
    m = {"sector": CHIPS, "value_chain": [{"layer": "Makers of their own products", "companies": [_c("INTC", semi[0])]}, {"layer": "Chip tools", "companies": []}],
         "note": "Intel is in “Makers of their own products”."}
    out = K.plain_map(m)
    assert "Makers of their own products" not in json.dumps(out) and "Makers of their own products" in json.dumps(m)       # the stored map keeps its key
    from app.intel import routes, theme_routes
    assert "Makers of their own products" not in json.dumps(routes.sector_served("US", m))
    csv = theme_routes.companies_csv(m, {"layers": []}, "US").decode()
    assert "INTC" in csv and "Makers of their own products" not in csv


def test_no_way_of_earning_is_a_parts_shown_name_on_any_stored_theme():
    from tools import golden as G
    for t in G.themes():
        s = json.loads((G.GOLDEN / t["slug"] / "approved.json").read_text())
        assert not {n for n in K._HOW_NAMES if n in json.dumps([s["layers"], s["decisions"]], ensure_ascii=False)}, t["slug"]


# ---------- 5. the map, the public page and the engine agree ----------
def test_the_public_page_reads_the_same_rules(monkeypatch):
    monkeypatch.setattr(P, "_index_industries", lambda r: {})
    monkeypatch.setattr(P, "_stored_words", lambda r, p: {"UFLEX": UFLEX, "TCPLPACK": CARTONS})
    monkeypatch.setattr(P, "_index_money", lambda r: lambda c: ({"A": 500, "B": 33, "C": 400, "D": 60}.get(c["ticker"], 0), None))
    rows = lambda *ss: [{**_c(s, "Paper"), "verified": True} for s in ss]      # noqa: E731
    p = P.settled("IN", PAPER, {"sector": PAPER, "value_chain": [
        {"layer": "Packaging", "companies": rows("UFLEX", "TCPLPACK", "P3")},
        {"layer": "Mills (larger)", "scale": "larger", "sibling": "Mills (smaller)", "companies": rows("B", "C"), "model": {}},
        {"layer": "Mills (smaller)", "scale": "smaller", "sibling": "Mills (larger)", "companies": rows("A", "D"), "model": {}}]})
    shown = {v["name"]: {c["ticker"] for c in v["companies"]} for v in P.public_layers(p)}
    assert shown["Packaging"] == {"TCPLPACK", "P3"} and shown["Mills (larger)"] == {"A", "C"} and "UFLEX" in p["kinds_out"]


@functools.lru_cache(maxsize=1)
def _semis():
    from tools import golden as G
    mem, cos = G.membership_of(G.inputs("us-semiconductors"))
    return mem, {x.symbol: x for x in mem.decisions}


def test_the_engine_reads_the_same_rules():
    mem, d = _semis()
    for s in ("OSIS", "PENG", "AAOI", "KOPN", "VIAV"):
        assert d[s].role == "excluded" and any("name no chip" in r for r in d[s].reasons), s
    for s in ("TSM", "ASML"):                                  # (changed on purpose, ov252, the owner's yes: one that files at the SEC is counted)
        assert d[s].counted() and any("based abroad" in r for r in d[s].reasons), s
    for s in ("SKHY", "IFNNY"):                                # one with no annual report at the SEC: listed beside the theme, in no total
        assert d[s].role == "adjacent" and not d[s].counted() and any("based abroad" in r for r in d[s].reasons), s
    names = {x.id: x.name for x in mem.layers}
    assert d["INTC"].counted() and "own products" not in " ".join(names.values())


@pytest.mark.parametrize("slug", ["textiles", "fmcg", "real-estate"])
def test_the_engines_halves_hold_for_every_company(slug, monkeypatch):
    """Every company counted in a "(larger)" half has at least the yearly revenue (else the market value) of every one in the "(smaller)" half."""
    from app.theme_engine.universe import classify as CL
    from tools import golden as G
    seen, real = {}, CL.size_halves
    monkeypatch.setattr(CL, "size_halves", lambda v, cands, ctx: (seen.update(cands), real(v, cands, ctx))[1])
    data = G.inputs(slug)
    mem, _ = G.membership_of(data)
    pairs = [(x, y) for x in mem.layers for y in mem.layers if x.name.endswith("(larger)") and y.name == x.name.replace("(larger)", "(smaller)")]
    assert pairs and seen
    for pair in pairs:
        big, small = ([d.symbol for d in mem.decisions if d.counted() and d.layer_id == x.id] for x in pair)
        by = [lambda s: CL.own_money(seen[s], data["region"])[0] or 0, lambda s: seen[s].cap or 0]
        assert any(min(map(f, big)) >= max(map(f, small)) and min(map(f, big)) > 0 for f in by), pair[0].name


# ---------- 6. a company's line is of its main business ----------
AMD = ("For data centers, we offer AI accelerators, microprocessors (CPUs), graphic processing units (GPUs), data processing units (DPUs), AI Network Interface "
       "Cards (AI NICs) and field programmable gate arrays (FPGAs). We offer ultra-low latency networking solutions. We also offer data center rack-scale "
       "platform designs that incorporate AMD data center products.")


def test_a_companys_line_is_of_what_its_description_opens_on():
    from app.theme_engine.docs.sections import chain
    from app.theme_engine.narrative import blurbs as BL
    name = "Advanced Micro Devices, Inc."
    lines = BL.lines_of(AMD, name)
    assert "microprocessors" in lines[0] and "networking" not in lines[0]
    co = type("Co", (), {"company": type("N", (), {"name": name, "industry_path": [], "segments": []})()})()
    ctx = type("Ctx", (), {"model": type("M", (), {"companies": {"AMD": co}})(), "lines": {"AMD": lines}, "blurbs": {}})()
    said = chain.does_line(ctx, "AMD")
    assert said.startswith("Advanced Micro Devices offers AI accelerators, microprocessors") and len(said) <= chain.DOES_CHARS and "latency" not in said
    # a sentence with no list of goods is left as it was: never cut to half a list
    assert BL.fewer("X makes cartons at Pune, Nashik, Hosur and Haridwar for its customers in many countries.", 40, "X Ltd") == ""


# ---------- 7. a quarter is said by its months ----------
def test_a_busiest_quarter_is_said_by_its_months_on_every_document():
    import re

    from app.theme_engine.docs import web
    from tests.theme_engine import r2b_fixtures as F
    model, about = F.golden("cement")
    assert model.lens.seasonality
    docs = web.all_three(model, about)
    for doc in docs.values():
        text = json.dumps(doc.model_dump(mode="json"), default=str)
        assert "busiest quarter" in text
        for sec_ in doc.sections:
            head = json.dumps(sec_.model_dump(mode="json"), default=str)
            if "busiest quarter" in head:
                assert re.search(r"busiest quarter is (?:January to March|April to June|July to September|October to December),", head), head
        assert not re.search(r"quarter is Q\d", text)
        for b in (b for s in doc.sections for b in s.blocks if b.kind == "seasonality"):
            assert {q["label"] for q in b.meta["quarters"]} <= {"Jan-Mar", "Apr-Jun", "Jul-Sep", "Oct-Dec"}


# ---------- 8. headlines are never of an earlier day ----------
def test_headlines_a_day_old_are_read_before_the_page_is_answered(monkeypatch):
    from app import computed
    from app.intel import theme_routes as T
    m = {"sector": BIO, "generated_at": 1, "value_chain": []}
    now = datetime.now(timezone.utc)
    store, waits = {}, []

    class R:
        theme_map = staticmethod(lambda profile, region, q: ("US", BIO, m, None))
        ok = staticmethod(lambda x: x)

    monkeypatch.setattr(T, "_routes", lambda: R)
    monkeypatch.setattr(T, "checked", lambda r, t, x: x)
    monkeypatch.setattr(T.theme_data, "headline_kept", lambda i, r: True)
    monkeypatch.setattr(computed, "get", lambda kind, key, count=True: {"value": store["hit"]})
    monkeypatch.setattr(T, "_news_read", lambda *a: store.update(hit={"items": [{"headline": "Today's"}], "as_of": now.isoformat()}))
    monkeypatch.setattr(T, "later", lambda key, work, wait=None: waits.append(wait) or (work() if wait else None))
    old = lambda h: {"items": [{"headline": "Old"}], "as_of": (now - timedelta(hours=h)).isoformat()}      # noqa: E731
    store["hit"] = old(36 * 24)
    assert T.theme_dive_news(BIO, "US", profile=None)["items"][0]["headline"] == "Today's" and waits == [T.NEWS_WAIT]
    store["hit"] = old(10)                                                  # hours old: answered at once, read again behind
    assert T.theme_dive_news(BIO, "US", profile=None)["items"][0]["headline"] == "Old" and waits[-1] == 0
    store["hit"] = old(1)
    T.theme_dive_news(BIO, "US", profile=None)
    assert len(waits) == 2
    # a read that takes longer never holds the page: the list there was is served, marked, and the page asks once more
    assert T.NEWS_WAIT <= 3
    monkeypatch.setattr(T, "later", lambda key, work, wait=None: None)
    store["hit"] = old(36 * 24)
    late = T.theme_dive_news(BIO, "US", profile=None)
    assert late["updating"] is True and late["items"][0]["headline"] == "Old"
