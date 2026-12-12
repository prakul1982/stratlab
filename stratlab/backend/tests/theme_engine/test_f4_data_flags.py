"""f4 (lanes20): the who-sells-what matrix gives a name on two lines a row of two lines (us-reits, once every member has figures: L5)."""
from app.theme_engine.layout import checks
from app.theme_engine.viz import matrix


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
