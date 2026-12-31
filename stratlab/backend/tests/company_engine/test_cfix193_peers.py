"""cfix193: the live shadow build of GENSOL (Gensol Engineering) graded B 91 on three P1s of its "Peers and valuation" page, all from one
fact: the company has no multiple of its own at the close (no P/E, P/B or EV/EBITDA stored), while its peers do.

- D5: the page's every headline wording needed the company's multiple, so it fell back to its title, "Peers and valuation";
- S4: with that headline went the only close date on the page, so the peers' market values and multiples printed undated;
- W3: the scatter of P/E against ROCE had no dot of GENSOL's and still said "The company is marked".

Each is fixed for every company: the headline falls back to the company's market value at the dated close with one of its returns or
margins against the peers' median; the scatter is drawn on another multiple the company has, else it says plainly the company is not
drawn and which measure it lacks. Its "Valuation over time" page (local build) printed month-end multiples with no close named (a company
paying no dividend has no dated yield tile): the share price at the dated close does.

GENSOL is built from its golden inputs (no multiple of its own) with production-shaped peers: each listed peer's stored page read through
model/peers' own reader path, MARUTI's page under the peer's name and GENSOL's industry, its figures moved apart (as cfix191's test)."""
from __future__ import annotations

import copy

import pytest

from app.company_engine import serve
from app.company_engine.docs import deck
from app.company_engine.docs import refs as RF
from app.company_engine.gates import advice as A
from app.company_engine.gates import reading as W
from app.company_engine.gates import run
from app.company_engine.model import build as MB
from app.company_engine.narrative import headlines as H
from app.theme_engine.contracts import to_json
from tests.company_engine import cdeck1a_fixtures as FX
from tests.company_engine import cdeck2a_fixtures as FX2
from tests.depth210_expect import but_for

BUILT_AT = "2026-12-16T00:00:00+00:00"


def _peer_reader(inp: dict):
    pf, members = inp["page_facts"], inp["peers"]["members"]
    base = FX.golden("maruti")["page_facts"]

    def read(sym):
        i = next((k for k, m in enumerate(members) if m["symbol"] == sym), None)
        if i is None:
            return None
        f = copy.deepcopy(base)
        f.update({"symbol": sym, "name": members[i]["name"], "industry": pf["industry"], "market_cap": base["market_cap"] * (0.6 + 0.1 * i),
                  "pe": round(base["pe"] * (0.7 + 0.08 * i), 1), "pb": round(base["pb"] * (1 + 0.2 * i), 2),
                  "roce": round(base["roce"] * (0.8 + 0.12 * i), 1), "roe": round(base["roe"] * (1 + 0.1 * i), 1)})
        return f
    return read


@pytest.fixture(scope="module")
def built():
    inp = FX.golden("gensoleng")
    c = FX.companies()["gensoleng"]
    return serve.build(c["region"], c["symbol"], built_at=BUILT_AT, inputs=inp, readers=MB.Readers(peer_facts=_peer_reader(inp)))


@pytest.fixture(scope="module")
def spec(built):
    return to_json(built.spec)


def sec(spec: dict, sid: str) -> dict:
    return next(s for s in spec["sections"] if s["id"] == sid)


def blk(s: dict, bid: str) -> dict:
    return next(b for b in s["blocks"] if b["id"] == bid)


def dated_title(s: dict) -> str:
    """The title that states the multiple at its close. (Changed on purpose, deck241: where the company has a circle, the picture's page says where
    it stands among its peers, and this title is the one of the table right behind it.)"""
    return "".join(x["text"] for x in blk(s, "peer_table")["meta"]["headline_spans"])


def test_gensol_has_no_multiple_of_its_own_while_its_peers_do(built):
    m, sym = built.model, built.model.header.symbol
    assert not any(RF.usable(m, f"co:{sym}:{k}") for k in ("pe", "pb", "ev_ebitda"))
    assert m.peers.enough and all(RF.usable(m, f"co:peers:{k}") for k in ("pe", "roce"))


def test_the_peers_page_states_a_dated_finding(built, spec):
    s = sec(spec, "peers")
    assert s["headline"] != s["title"] and "at the close of" in s["headline"] and "against a peer median of" in s["headline"], s["headline"]
    refs = [sp.get("ref") for sp in s["headline_spans"]]
    sym = built.model.header.symbol
    assert {f"co:{sym}:cap", "header:prices_as_of", f"co:{sym}:roce", "co:peers:roce"} <= set(refs), refs
    found = run.design_checks(spec, "company") + A.s4(spec)
    assert not [f for f in found if f.subject == "company:peers"], [(f.code, f.message) for f in found if f.subject == "company:peers"]


def test_the_scatter_says_plainly_the_company_is_not_drawn(built, spec):
    b = blk(sec(spec, "peers"), "peer_scatter")
    sym = built.model.header.symbol
    assert sym not in [p["symbol"] for p in b["meta"]["points"]]
    assert "company is marked" not in b["how_to_read"] and b["how_to_read"].endswith(
        f"{H.short_name(built.model, sym)} is not drawn: no P/E of its own is stored."), b["how_to_read"]
    assert W.w3(spec, built.model) == []
    bad = copy.deepcopy(spec)                   # the live deck's words put back: W3 still catches them
    blk(sec(bad, "peers"), "peer_scatter")["how_to_read"] = "A dot a company: across, its ROCE; up, its P/E. The company is marked."
    assert [f.code for f in W.w3(bad, built.model)] == ["W3"]


def test_the_whole_gensol_deck_grades_a(built):
    r = but_for(run.whole(built, built.spec))      # (changed on purpose, depth210: W8 lists the industry pages the captured inputs leave mostly without figures; all else as before)
    assert r.grade == "A" and not [f for f in r.findings if f.code in ("D5", "S4", "W3")], [(f.code, f.subject) for f in r.findings]


def test_the_scatter_moves_to_a_multiple_the_company_has(built):
    """A company with an EV/EBITDA but no P/E or P/B (the page's basis stays P/E): its scatter is EV/EBITDA against ROCE, its own dot
    drawn and marked; the headline still gives its market value at the dated close."""
    m = built.model
    ev = m.valuation.ev_ebitda.model_copy(update={"value": 9.5, "state": "ok"})
    m2 = m.model_copy(update={"valuation": m.valuation.model_copy(update={"ev_ebitda": ev})})
    s = sec(to_json(deck.build(m2)), "peers")
    b = blk(s, "peer_scatter")
    assert (b["meta"]["x_label"], b["meta"]["y_label"]) == ("ROCE (%)", "EV/EBITDA (x)")
    assert m.header.symbol in [p["symbol"] for p in b["meta"]["points"]] and b["how_to_read"].endswith("The company is marked.")
    assert "at the close of" in dated_title(s)
    assert s["headline"] == "Gensol Engineering earns the least on its capital, and every peer is priced higher on EV/EBITDA"       # (deck241; ov r27: by which multiple)


def test_a_company_with_its_multiple_keeps_its_wording_and_axes(built):
    """With a P/E of its own the page is as before: its P/E against the peers' median, P/E against ROCE, the company marked."""
    m = built.model
    pe = m.valuation.pe.model_copy(update={"value": 20.0, "state": "ok"})
    m2 = m.model_copy(update={"valuation": m.valuation.model_copy(update={"pe": pe})})
    s = sec(to_json(deck.build(m2)), "peers")
    assert "x earnings against a peer median of" in dated_title(s) and "at the close of" in dated_title(s)
    b = blk(s, "peer_scatter")
    assert b["meta"]["y_label"] == "P/E (x)" and b["how_to_read"].endswith("The company is marked.")


def test_too_few_peers_and_no_multiple_still_dates_the_page():
    """Fewer than four peers with figures (no median) and no multiple of its own: its market value at the dated close."""
    inp = FX.golden("gensoleng")
    c = FX.companies()["gensoleng"]
    full = _peer_reader(inp)
    keep = {m["symbol"] for m in inp["peers"]["members"][:2]}
    b = serve.build(c["region"], c["symbol"], built_at=BUILT_AT, inputs=inp,
                    readers=MB.Readers(peer_facts=lambda sym: full(sym) if sym in keep else None))
    sp = to_json(b.spec)
    s = sec(sp, "peers")
    assert s["headline"].endswith("; its peers are compared below") and "at the close of" in s["headline"], s["headline"]
    assert not [f for f in run.design_checks(sp, "company") + A.s4(sp) if f.subject == "company:peers"]


def test_a_valuation_page_with_no_dividend_names_its_close():
    inp = FX2.rich()
    inp["page_facts"]["div_yield"] = None
    m = MB.build(inp, "x")
    sp = to_json(deck.build(m))
    s = sec(sp, "valuation")
    tiles = blk(s, "multiple_tiles")["meta"]["tiles"]
    price = next(t for t in tiles if t["label"] == "Share price")
    assert price["value"]["ref"] == f"co:{m.header.symbol}:close" and any(x.get("ref") == "header:prices_as_of" for x in price["sub"])
    assert not [f for f in A.s4(sp) if f.subject == "company:valuation"]


def test_a_valuation_page_with_a_dividend_is_unchanged():
    m = MB.build(FX2.rich(), "x")
    tiles = blk(sec(to_json(deck.build(m)), "valuation"), "multiple_tiles")["meta"]["tiles"]
    assert [t["label"] for t in tiles][-1].startswith("Dividend yield") and "Share price" not in [t["label"] for t in tiles]
