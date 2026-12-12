"""f4 (lanes20): the golden fixture reads each member's figures from the admin capture's page facts when v1's dive has no row for it; the
who-sells-what matrix gives a name on two lines a row of two lines (us-reits, once every member has figures: L5)."""
from app.theme_engine.gates.run import incomplete
from app.theme_engine.layout import checks
from app.theme_engine.viz import matrix
from tests.theme_engine import r2b_fixtures as F


# ---------- the golden fixture reads the admin capture's page facts ----------
def test_the_golden_model_has_figures_for_the_members_v1s_dive_did_not_read():
    from tools import golden as G
    d = G.inputs("it-services")
    mem, _ = G.membership_of(d)
    rows_ = {r.get("symbol") for b in d["dive"]["layers"] for r in b.get("companies") or []}
    model, _about = F.golden("it-services")
    figs = {s: mc.figures for s, mc in model.companies.items() if mc.figures is not None}
    counted = [x.symbol for x in mem.decisions if x.counted()]
    extra = [s for s in counted if s not in rows_]
    assert extra and all(s in figs for s in extra)
    assert all(figs[s].piece_hash != "golden:it-services" for s in extra)        # read as production reads a piece (facts.read_piece)
    assert not [n for n in incomplete(mem, figs) if n.startswith("revenue:")]
    # a public capture keeps no page facts: its model is as before
    assert F.page_figures({"region": "IN"}, mem, {}, None) == {}


# ---------- the matrix's rows hold their names ----------
def test_a_name_on_two_lines_gets_a_row_of_two_lines():
    names = ["WELLTOWER", "Prologis", "Blackstone Real Estate Income Trust", "WEYERHAEUSER"] + [f"Co {i}" for i in range(8)]
    rs = [{"name": n, "cells": {"Industrial": True, "Retail": i % 2 == 0}} for i, n in enumerate(names)]
    def codes(h):
        return {f.code for f in checks.check_scene(matrix.who_sells_what(rs, ["Industrial", "Retail"], w=4.0, h=h))}
    # at 4.0 in the twelve rows shared evenly gave the two-line name a row of one and a half lines: it ran into its neighbours (L5) and
    # nothing asked for more height; now the rows that do not fit are said (L1), so the block is given more, and at 4.5 in all fit
    assert codes(4.0) == {"L1"}
    assert codes(4.5) == set()
