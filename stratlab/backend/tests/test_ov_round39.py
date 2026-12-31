"""Round 39 of reading the decks: a page titled by the figures it draws, and a pointer only to a deck that has what it says."""
import re

from app.company_engine.docs import deck
from app.theme_engine.contracts import to_json
from tests.company_engine import compare_fixtures as CF, fake_company as F


def _refs(spans):
    return {str(s.get("ref") or "") for s in spans or []}


def test_the_circles_are_titled_by_the_multiple_they_are_drawn_on(monkeypatch):
    """Infosys: "is valued at 14.9x earnings" over circles of price to book, neither figure on the page."""
    from app.company_engine.docs.sections import market
    from app.company_engine.narrative import headlines as H
    m = F.cement()
    sym = m.header.symbol
    # two of its six peers have a price to book: circles enough to draw, too few for a word on where it stands
    mem = [p if k > 1 else p.model_copy(update={"figures": {**p.figures, "pb": p.figures["roe"].model_copy(update={"key": "pb", "unit": "x", "value": 2.0 + k})}})
           for k, p in enumerate(m.peers.members)]
    m = m.model_copy(update={"peers": m.peers.model_copy(update={"members": mem})})
    monkeypatch.setattr(market, "_scatter_axes", lambda ctx, b, cols=None: ("roe", "pb"))

    def page():
        sec = next(s for s in to_json(deck.build(m))["sections"] if s["id"] == "peers")
        lead, table = sec["blocks"][0], next(b for b in sec["blocks"] if b["id"] == "peer_table")
        assert lead["id"] == "peer_scatter"
        return sec, lead, table
    sec, lead, table = page()
    assert f"co:{sym}:pb" in _refs(sec["headline_spans"]) and f"co:{sym}:ev_ebitda" not in _refs(sec["headline_spans"])
    assert "book value" in sec["headline"]
    assert f"co:{sym}:ev_ebitda" in _refs(table["meta"]["headline_spans"]) and f"co:{sym}:ev_ebitda" in _refs(lead["meta"]["web_headline"])
    # drawn on the title's own multiple: the page keeps its title
    monkeypatch.setattr(H, "peers_drawn", lambda *a: None)
    monkeypatch.setattr(market, "_scatter_axes", lambda ctx, b, cols=None: ("roce", "ev_ebitda"))
    sec, _lead, table = page()
    assert f"co:{sym}:ev_ebitda" in _refs(sec["headline_spans"]) and "figure by figure" in "".join(s["text"] for s in table["meta"]["headline_spans"])


def test_a_comparison_points_only_to_the_decks_that_name_their_holders():
    """Enbridge, Kinder Morgan and Williams: "each company's own deck names its largest holders", and the decks said their owners' filings aren't read yet."""
    from app.company_engine import contracts as K
    from app.company_engine.compare import doc, refs as R
    a = CF.golden("msft")
    b = a.model_copy(update={"header": a.header.model_copy(update={"symbol": "ACME", "name": "Acme Software"})})
    one = K.NamedHolder(holder="Vanguard Group", pct=8.9, quarter="Sep 2026")

    def said(*held):
        ms = [m.model_copy(update={"ownership": m.ownership.model_copy(update={"named": [one] if m.header.symbol in held else []})}) for m in (a, b)]
        cmp = doc.Cmp(R.CompareSet({m.header.symbol: m for m in ms}, [m.header.symbol for m in ms]))
        assert doc.ownership(cmp) is None
        return next(o["why"] for o in cmp.omitted if o["id"] == "ownership")
    assert said() == "a US company files no quarterly split of its owners"
    assert said("ACME").endswith("; the largest holders are named in the deck of Acme Software")
    assert said("MSFT", "ACME").endswith("; each company's own deck names its largest holders")
    assert not re.search(r"\d", said("ACME"))
