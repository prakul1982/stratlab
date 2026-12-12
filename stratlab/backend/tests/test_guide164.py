"""guide164 (the owner, 10-11 Dec: "if someone who doesn't know anything about NBFC can get a brief about what it is and side by side learn
what the industry is and how it works ... make 2 separate decks, one of the analysis and one of how the industry works ... infographics"):
the theme's second deck, "How the industry works" (app/guide_deck.py). Built for an Indian lender theme, an Indian manufacturing theme, a US
theme, a tiny two-company theme and the shared fixture theme: every page passes the analysis deck's gates (no advice word, no ellipsis, no
headline figure the pages don't show, no median of fewer than three companies, nothing cut), the step flow is the kind of business's own,
every page carries a picture, the route sends a PDF counted as the theme's one deck of the month, and the analysis deck is unchanged."""
import io
import re

import pytest

from app import deck
from app import guide_deck as G
from tests.fake_theme_structures import _in, _theme, chemicals_in, retail_us
from tests.test_deck_look import full_view
from tests.test_research_api import api  # noqa: F401  (the research API on the fake sources)
from tests.test_export import texts
from tests.test_theme1 import facts


def view_of(region, m, f, metrics=None):
    from app.intel import theme_data as D
    from app.intel import theme_routes as T
    from tests.test_theme1 import TODAY
    dive = D.build(region, m["sector"], m, D.Sources(TODAY, facts=f.get, **({"metrics": metrics} if metrics else {})))
    return T.deck_view(region, m, dive)


def nbfc_in():
    """An Indian non-bank lender theme (NBFCs): two parts of lenders, each with its lender figures, and a tailwind naming a rule."""
    def fact(i, sym, name, ind):
        return {**facts(sym, name, [900 + i * 60, 1000 + i * 60, 1150 + i * 60, 1300 + i * 70], [None] * 4, [150 + i * 5, 170 + i * 5, 200 + i * 6, 230 + i * 7],
                        cap=90000 - i * 6000, pe=22.0 + i, roce=None, de=None, industry=("Financial Services", "Non Banking Financial Company (NBFC)")),
                "bank": True, "roe": 14.0 + i * 0.5, "pb": 3.0 + i * 0.1, "lender": {"gnpa": 2.0 + i * 0.2, "nnpa": 0.8 + i * 0.1, "nii_assets": 6.0 + i * 0.3,
                                                                               "roa": 2.5, "year": "Mar 2026"}}
    m, f = _theme("NBFCs", "IN", [("Vehicle and consumer lenders", "VL", "Non Banking Financial Company (NBFC)", 4, "lending"),
                                  ("Housing finance companies", "HF", "Housing Finance Company", 3, "lending")], fact,
                  summary="Non-bank lenders borrow from banks and bond markets and lend to households and small businesses that banks reach less. "
                          "They are regulated by the Reserve Bank of India.")
    m["tailwinds"] = [{"text": "Credit demand from small businesses keeps rising.", "status": "current", "policy": "",
                       "source": {"headline": "Small business credit grows", "at": "2026-11-20", "outlet": "A daily", "url": "https://example.com/n/1"}},
                      {"text": "Co-lending with banks lets lenders reach more borrowers.", "status": "general", "policy": "RBI co-lending framework", "source": None}]
    m["risks"] = [{"text": "Higher borrowing costs squeeze the interest spread.", "status": "general", "policy": "", "source": None},
                  {"text": "Stricter risk weights on consumer loans need more capital.", "status": "current", "policy": "RBI risk-weight rules for consumer credit",
                   "source": {"headline": "RBI raises risk weights", "at": "2026-11-16", "outlet": "A daily", "url": "https://example.com/n/2"}}]
    return view_of("IN", m, f)


def chemicals():
    region, m, f, _ = chemicals_in()
    return view_of(region, m, f)


def us_retail():
    region, m, f, kw = retail_us()
    return view_of(region, m, f, **kw)


def tiny():
    """Two companies in one part: no median anywhere (under three), no value chain to split."""
    m, f = _theme("Tiny theme", "IN", [("Pump makers", "PM", "Industrial Machinery", 2, "making")], _in)
    return view_of("IN", m, f)


FIXTURES = {"nbfc": nbfc_in, "chemicals": chemicals, "us-retail": us_retail, "tiny": tiny, "fixture": full_view}
ADVICE = re.compile(r"\b(?:buy|sell|hold|target|recommend|undervalued|overvalued|cheap|expensive|attractive|outperform|forecast|expect|likely|"
                    r"good stock|bad stock|should)\b", re.I)


@pytest.fixture(scope="module", params=list(FIXTURES))
def built(request):
    v = FIXTURES[request.param]()
    slides, footer = G.guide_plan(v)
    return request.param, v, slides, footer


def all_texts(slides):
    return [t for s in slides for _w, t in G.texts_of(s)]


def test_every_page_passes_the_gates(built):
    name, v, slides, _ = built
    gate = slides[0].gate
    assert gate["failed"] == [] and gate["passed"] == gate["of"], (name, gate)
    for t in all_texts(slides):
        assert "…" not in t, (name, t)                                      # never an ellipsis
        assert deck.prose_flag(t) is None or t.startswith(G.SHOWS), (name, t)       # no advice word, forecast or cause
        assert not ADVICE.search(t.replace("shareholders", "")), (name, t)
    for s in slides:
        assert not deck.probe(s), (name, s.title, deck.probe(s))            # nothing cut, trimmed, broken or left off
    assert gate["refit_n"] == 0 and gate["dropped_n"] == 0, (name, gate)      # the fixtures' words all fit and pass as written


def test_every_headline_figure_is_shown_on_the_pages(built):
    from app.intel.theme_data import claim_mismatches
    name, v, slides, _ = built
    shown = G._figures(slides)
    for s in slides[1:]:
        for part in deck.headline_parts(s.subtitle or ""):
            assert not claim_mismatches(deck._CHECK_SKIP.sub("", part), shown), (name, s.title, part)


def ratio_tiles(slides):
    s = next((s for s in slides if s.title == "The numbers that matter here"), None)
    return [it for b in (s.blocks if s else []) if b["kind"] == "stats" for it in b["items"]]


def test_no_median_of_fewer_than_three_companies(built):
    name, v, slides, _ = built
    tiles = ratio_tiles(slides)
    assert tiles, name
    for label, value, note in tiles:
        if note.startswith("Median of"):
            assert int(re.match(r"Median of (\d+)", note).group(1)) >= deck.MIN_BASE and value != "–", (name, label)
        else:
            assert value == "–" and int(re.match(r"Only (\d+)", note).group(1)) < deck.MIN_BASE, (name, label, note)
    if name == "tiny":
        assert all(value == "–" for _, value, _ in tiles)
        assert "no middle value is shown" in slides[[s.title for s in slides].index("The numbers that matter here")].subtitle


def test_every_page_has_a_picture_and_says_what_it_shows(built):
    name, v, slides, _ = built
    assert slides[0].kind == "cover" and slides[0].title.endswith(": how the industry works")
    pictures = {"steps", "split", "dots", "nodes", "stats", "cards", "columns", "lines", "hbars", "flow", "moneymap", "icons", "lanes",
                "flowmap", "trend"}          # (changed on purpose, guide183: the guide's own money-flow picture and line chart)
    for s in slides[1:]:
        assert any(b["kind"] in pictures | ({"table"} if s.title == "Glossary" else set()) for b in s.blocks), (name, s.title)
        assert any(str(p).startswith(G.SHOWS) for b in s.blocks for p in b.get("paras") or []), (name, s.title)
        for b in s.blocks:
            x, y, w, h = b["box"]
            assert x >= deck.M - 0.01 and x + w <= deck.W_IN - deck.M + 0.01 and y >= 1.6 and y + h <= deck.BOT + 0.01, (name, s.title, b["kind"])
            if b["kind"] == "text":
                assert b.get("floor", deck.BODY_MIN) >= deck.BODY_MIN
    assert 8 <= len(slides) <= 16, (name, len(slides))          # guide168: up to 16 with the industry primer's pages
    titles = [s.title for s in slides]
    assert "Glossary" in titles and titles[-1] == "Read next"
    assert "analysis deck" in texts([slides[-1]])


def test_the_step_flow_is_the_kind_of_business_own():
    def steps(v):          # guide168: a lane of steps a part (or a kind of business, with no primer), on "How each part earns"
        slides, _ = G.guide_plan(v)
        return [st["title"] for s in slides if s.title.startswith("How each part earns") for b in s.blocks if b["kind"] == "lanes"
                for ln in b["items"] for st in ln["steps"]]
    assert steps(nbfc_in())[:3] == ["Raise money", "Lend it out", "Earn the spread"]
    assert steps(chemicals())[:2] == ["Source inputs", "Make"]
    assert steps(us_retail())[:2] == ["Source goods", "Keep stock"]
    assert G.kind_of({"layer": "Gold loan companies", "companies": []}) == "lender"
    assert G.kind_of({"layer": "Private banks", "companies": [{"profile": "bank", "status": "core"}]}) == "bank"
    assert G.kind_of({"layer": "Software", "model": {"id": "software"}, "companies": [{"status": "core"}]}) == "software"
    assert G.kind_of({"layer": "Anything", "companies": []}) == "generic"
    # every template's words pass the gate, and each step's name shows whole in its arrow
    for kind, (name, short, flow, ratios) in G.KINDS.items():
        for t in [name, short] + [x for st in flow for x in st]:
            assert deck.prose_flag(t) is None and not ADVICE.search(t.replace("shareholders", "")), (kind, t)
        assert set(ratios) <= set(G.RATIOS)


def test_a_lender_guide_reads_lenders_ratios_and_names_the_rules_the_map_gives():
    v = nbfc_in()
    slides, _ = G.guide_plan(v)
    tiles = ratio_tiles(slides)
    assert [t[0] for t in tiles] == ["NII / assets", "Gross NPA", "Net NPA", "ROE", "P/B", "Net margin"]
    assert all(t[2] == "Median of 7 companies" for t in tiles)
    nums = next(s for s in slides if s.title == "The numbers that matter here")
    assert "Worked out as: gross non-performing assets over gross advances." in texts([nums])          # the registry's own definition
    rules = next(s for s in slides if s.title == "Rules and regulators")
    t = texts([rules])
    assert "RBI co-lending framework" in t and "RBI risk-weight rules for consumer credit" in t
    moves = next(s for s in slides if s.title == "What moves this industry")
    tags = [[t[0] for t in it["tags"]] for b in moves.blocks if b["kind"] == "flow" for it in b["items"]]
    assert ["Tailwind", "Dated source"] in tags and ["Risk", "General background (AI, no dated source)"] in tags      # as the analysis deck labels them
    assert "NPA" in texts([next(s for s in slides if s.title == "Glossary")])
    # no rules page where the map names none
    assert "Rules and regulators" not in [s.title for s in G.guide_plan(chemicals())[0]]


def test_the_guide_is_a_real_pdf_and_powerpoint():
    from pptx import Presentation
    v = chemicals()
    pdf = G.build_guide(v, pdf=True)
    assert pdf[:5] == b"%PDF-" and b"how the industry works" in pdf
    pp = G.build_guide(v)
    prs = Presentation(io.BytesIO(pp))
    assert len(prs.slides) == len(G.guide_plan(v)[0]) and prs.core_properties.title == "Specialty chemicals: how the industry works"


def test_the_analysis_deck_is_unchanged_by_the_guide():
    v = full_view()
    before = [(s.title, s.subtitle, len(s.blocks)) for s in deck.theme_plan(v)[0]]
    G.guide_plan(full_view())
    after = [(s.title, s.subtitle, len(s.blocks)) for s in deck.theme_plan(full_view())[0]]
    assert before == after
    assert not any(b["kind"] == "nodes" for s in deck.theme_plan(full_view())[0] for b in s.blocks)


def test_the_guide_route_sends_a_pdf_counted_with_the_analysis_deck_as_one(api):
    from app import main as _main
    from app.intel import routes
    from app.intel import theme_routes
    _main.app.dependency_overrides[_main.current_profile] = lambda: {"id": "u1", "_plan": "basic", "plan": "basic"}
    routes_pf = routes.public_facts
    try:
        routes.public_facts = lambda region, sym: None
        r = api.get("/research/theme-dive/guide?q=AI%20data%20centers&region=US&format=pdf")
        assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content[:5] == b"%PDF-"
        assert "industry guide (US)" in r.headers["content-disposition"] and r.headers["content-disposition"].endswith('.pdf"')
        assert api.usage.count("deck") == 1 and "deck:theme:US:ai-data-centers" in api.usage
        built = []
        real = G.build_guide_gated
        G.build_guide_gated = lambda v, pdf=False, marked=False: built.append(pdf) or real(v, pdf, marked)
        try:          # the same file again today: sent from the kept copy
            again = api.get("/research/theme-dive/guide?q=AI%20data%20centers&region=US&format=pdf")
        finally:
            G.build_guide_gated = real
        assert again.status_code == 200 and again.content == r.content and built == []
        d = api.get("/research/theme-dive/deck?q=AI%20data%20centers&region=US&format=pdf")      # the analysis deck of the same theme: no second count
        assert d.status_code == 200 and api.usage.count("deck") == 1
        p = api.get("/research/theme-dive/guide?q=AI%20data%20centers&region=US&format=pptx")
        assert p.status_code == 200 and p.content[:2] == b"PK" and api.usage.count("deck") == 1
        assert api.get("/research/theme-dive/guide?q=AI%20data%20centers&region=US&format=doc").status_code == 400
        assert len(theme_routes.DECK_CACHE._d) >= 1
    finally:
        routes.public_facts = routes_pf
        theme_routes.DECK_CACHE._d.clear()          # the files this test made stay in this test (the deck route's own tests start from none)




def test_the_cover_counts_the_companies_the_guide_shows_first_and_no_single_way_of_earning(built):
    """guide166 (the live NBFC guide, 11 Dec: "Companies in the theme 305 · 86 of them in the parts this guide shows", "Ways of earning 1"):
    the first tile counts the companies the pages show; a tile of ways of earning only when there are two or more."""
    name, v, slides, _ = built
    tiles = next(b for b in slides[0].blocks if b["kind"] == "stats")["items"]
    assert tiles[0][0] == "Companies in this guide", (name, tiles[0])
    for label, value, _note in tiles:
        assert not (label == "Ways of earning" and value == "1"), (name, tiles)
