"""The twenty-seventh reading round (Indian exchanges, brokers and lenders, US banks and chip makers, US Payments, the non-bank lenders' guide)."""


def test_a_lender_is_one_whatever_theme_lists_it():
    """ISF lends money for consumer durables and is listed in the Consumer durables theme: "A company of the consumer durables family"."""
    from app.company_engine import family as F
    ind = ["Financial Services", "Finance", "Non Banking Financial Company (NBFC)"]
    in_ = lambda theme, bank=True, ind=ind: {"region": "IN", "symbol": "X", "page_facts": {"industry": ind, "bank": bank}, "themes": [{"theme": theme, "layer": ""}]}          # noqa: E731
    assert F.pick(in_("Consumer durables")).family == "nbfc"
    # a theme of a business related to lending still says which (an exchange, a broker, a fund house: their filed industry is often a lender's), and so does
    # any theme of a company whose accounts are not a lender's
    assert F.pick(in_("Capital markets")).family == "capital_markets"
    assert F.pick(in_("Consumer durables", bank=False)).family == "durables"


def test_the_title_of_the_peers_names_its_multiple():
    """First Capital: "every peer is priced lower" by the P/B, over a table where five of them have a higher P/E."""
    from app.company_engine.narrative import headlines as H
    from tests.company_engine.fake_company import cement
    m = cement()
    me, syms = m.header.symbol, [p.symbol for p in m.peers.members]
    seen = 0
    for y, word in (("pe", "P/E"), ("pb", "P/B"), ("ev_ebitda", "EV/EBITDA")):
        for x in ("roe", "roce"):
            if (got := H.peers_drawn(m, me, x, y, syms)) is None:
                continue
            t = "".join(s["text"] for s in got)
            assert word in t.split("priced")[1] or f"with a {word}" in t or f"with an {word}" in t, t
            seen += 1
    assert seen
    # and the last check reads the multiple the title names
    from tests.test_adds_up import _cell, _doc, _table, _why
    rows = {"ME": (12.0, 11.2, 1.6), "A": (9.0, 34.8, 0.8), "B": (7.0, 12.9, 1.0), "C": (4.0, 8.8, 1.1)}
    t = _table([(s, {"roe": _cell(f"co:{s}:roe", f"{r}%", r, "pct"), "pe": _cell(f"co:{s}:pe", f"{e}x", e, "x"), "pb": _cell(f"co:{s}:pb", f"{b}x", b, "x")}) for s, (r, e, b) in rows.items()])
    say = lambda by: [{"text": "Me", "name": "ME"}, {"text": f" earns the most on its equity, and every peer is priced lower on {by}"}]          # noqa: E731
    assert _why("company", _doc(t, title=say("P/B"))) == []
    assert "1 priced lower and 2 higher of 3" in _why("company", _doc(t, title=say("P/E")))[0]


def test_a_part_of_lenders_shows_the_net_margin_its_own_page_does():
    """US Payments: Card issuers' net margin "n.a." in the table of the parts, "the median net margin is 18.2%" on its page."""
    from types import SimpleNamespace as NS

    from app.theme_engine.docs.sections import figures as F
    layers = [NS(def_=NS(id=i, name=i), members=["A", "B", "C"]) for i in ("cards", "nets")]
    have = {"layer:cards:net:median": "18.2%", "layer:cards:roe:median": "9.0%", "layer:nets:ebitda:median": "61.1%", "layer:nets:net:median": "45.6%"}
    cell = lambda m, ref: {"text": have.get(ref, "–"), "ref": ref}          # noqa: E731
    was = {k: getattr(F, k) for k in ("counted_layers", "small_parts", "usable")}, F.S.safe_cell, F.S.layer_cell
    try:
        F.counted_layers, F.small_parts, F.usable = lambda ctx: layers, lambda ctx: [], lambda ctx, ref: ref in have
        F.S.safe_cell, F.S.layer_cell = cell, lambda m, lid: {"text": lid}
        rows, keys = F._layer_table(NS(model=None), lambda lid: [("roe", f"layer:{lid}:roe:median")] if lid == "cards" else [("ebitda", f"layer:{lid}:ebitda:median"), ("net", f"layer:{lid}:net:median")])
    finally:
        for k, v in was[0].items():
            setattr(F, k, v)
        F.S.safe_cell, F.S.layer_cell = was[1:]
    got = {r["cells"]["part"]["text"]: {k: r["cells"][k]["text"] for k in keys} for r in rows}
    assert got["cards"] == {"roe": "9.0%", "ebitda": "n.a.", "net": "18.2%"} and got["nets"]["net"] == "45.6%"
