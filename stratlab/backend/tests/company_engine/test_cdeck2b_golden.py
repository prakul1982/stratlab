"""cdeck2b (company plan 11, phase 2, "done when"), on the 15 golden companies' frozen inputs through the whole engine:

- zero P0, grade B or better, every printed number reproducing its id (the phase 1 bar, kept);
- no page asks the reader to press a button, and every page left out is named on the method page with why;
- every deck at least as deep as phase 1 left it (its body pages), with phase 2's pages where the inputs carry their parts: the named
  holders, the results-day moves, the promises from the calls, the segments, the seasons;
- what the price assumes is in no deck drawn for no one in particular."""
import pytest

from app.company_engine import serve
from app.company_engine.docs import deck
from app.company_engine.docs import refs as R
from app.company_engine.gates import run
from app.company_engine.model import build as MB
from app.theme_engine.docs import spec as S
from tests.company_engine import cdeck1a_fixtures as FX

BUILT_AT = "2026-12-16T00:00:00+00:00"
RANK = {"A": 5, "B": 4, "C": 3, "F": 1}
PHASE1_BODY = {"hdfcbank": 9, "bajfinance": 10, "hdfclife": 10, "apollohosp": 13, "ultracemco": 13, "maruti": 13, "tcs": 13, "sunpharma": 13,
               "hindunilvr": 13, "itc": 12, "tatapower": 13, "bhartiartl": 13, "voltas": 13, "gensoleng": 12, "msft": 11}


@pytest.fixture(scope="module")
def builds():
    return {s: serve.build(FX.companies()[s]["region"], FX.companies()[s]["symbol"], built_at=BUILT_AT, inputs=FX.golden(s),
                           readers=MB.Readers()) for s in FX.slugs()}


@pytest.mark.parametrize("slug", FX.slugs())
def test_each_golden_deck_passes_and_is_at_least_as_deep_as_phase_one_left_it(builds, slug):
    b = builds[slug]
    r = run.whole(b, b.spec)
    assert r.counts["P0"] == 0, [(f.code, f.subject, f.message) for f in r.findings if f.severity == "P0"]
    assert RANK.get(r.grade, 0) >= RANK["B"], (r.grade, r.score, [(f.code, f.subject) for f in r.findings])
    assert S.c1(b.spec, b.model, R) == []
    pages = [f for f in r.findings if f.code == "D4"]
    body = int(pages[0].message.split()[0]) if pages else 16
    assert body >= PHASE1_BODY[slug], (slug, body)


@pytest.mark.parametrize("slug", FX.slugs())
def test_no_golden_deck_asks_for_a_button_and_every_page_left_out_is_named(builds, slug):
    b = builds[slug]
    from app.company_engine.gates import advice
    from app.theme_engine.contracts import to_json
    ours = " ".join(t for s in to_json(b.spec)["sections"] for _w, t in advice.ours(s)).lower()      # our words, not a filing's title
    for asks in ("press ", "read the documents", "check past calls", "not in this deck yet"):
        assert asks not in ours, (slug, asks)
    assert "assumes" not in [s.kind for s in b.spec.sections]
    method = next(s for s in b.spec.sections if s.kind == "method")
    gaps = next(x for x in method.blocks if x.id == "gaps")
    # cfix191: pages left out for the same reason share a row, keyed "left:<id>+<id>..."
    named = {i for r in gaps.rows if r["key"].startswith(("left:", "gap:")) for i in r["key"].split(":", 1)[1].split(":")[0].split("+")}
    for o in b.spec.omitted:
        if not any(ch.isdigit() for ch in o["why"]):
            assert o["id"] in named, (slug, o)


def test_phase_two_pages_are_drawn_where_the_inputs_carry_their_parts(builds):
    kinds = {s: [x.kind for x in b.spec.sections] for s, b in builds.items()}
    assert "ownership" in kinds["hdfcbank"] and "management" in kinds["hdfcbank"]          # named holders; the promises from its calls
    assert {"lenders_quality", "lenders_funding", "lenders_capital"} <= set(kinds["hdfcbank"])
    assert "insurers_solvency" in kinds["hdfclife"]
    for s in ("maruti", "voltas", "tatapower", "sunpharma"):                               # the results-day moves
        assert "risks" in kinds[s], s
    assert "segments" in kinds["sunpharma"] and "segments" in kinds["msft"]
    assert "seasons" in kinds["voltas"] and "seasons" not in kinds["hdfcbank"]           # Voltas's summer; a bank's even quarters
    assert "trades" in kinds["bajfinance"]
    assert deck.body_pages(builds["sunpharma"].spec) >= 16
