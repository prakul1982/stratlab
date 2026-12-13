"""rel164: the layout defect two of the six new golden themes found on real live data, as a test on the shape that failed.

- Capital goods (India) (13 parts) and Software (US) (16): the value chain's numbered cards needed 5.31 and 5.23 in of a full page's 4.53
  even down columns (int163), so the chain ran off the cover and its own page (L1 P0) and into its how-to-read line (L5 P0); at the web's
  narrow class the stages read down the page needed 15.6 and 16.0 in, and the web's height search stopped at 3x the ideal (13.6 in).
  A chain taller than a page is now drawn in parts like the lanes (bridge.split_tall), each later part numbering on from the parts before
  it, and the web's picture grows with its words (up to 6x)."""
from app.theme_engine import bridge
from app.theme_engine.layout import blocks as bl
from app.theme_engine.layout import checks
from app.theme_engine.layout import tokens as tk
from app.theme_engine.layout.paginate import CONTENT
from app.theme_engine.layout.scene import Text

from .test_int163_layout import AUTO

LONG = ("These firms make bearings, abrasives, welding consumables and small electrical goods such as switches and motors, sold to "
        "factories, contractors and dealers across the country, with exports a growing share.")
MID = "These companies build and commission power plants, substations and transmission lines for utilities under fixed-price contracts."
# the live Capital goods map's thirteen layers as the analysis deck draws them: words for some, none for others, a count each
CAPG = [{"name": n, "text": t, "sub": s} for n, t, s in [
    ("Bearings, abrasives and small electrical makers", LONG, "21 companies counted"),
    ("Cables, transformers and electrical equipment makers", MID, "58 companies counted"),
    ("Industrial machinery and engines makers (larger)", LONG[:145], "79 companies counted"),
    ("Industrial machinery and engines makers (smaller)", "", "96 companies counted"),
    ("Power and transmission project contractors", "", "19 companies counted"),
    ("Defence makers", LONG + " Orders come from the forces.", "4 companies counted"),
    ("Rail wagon, solar and industrial equipment", MID, "21 companies counted"),
    ("Banks and lending finance companies", LONG[:166], "0 companies counted, 12 listed"),
    ("Capital markets and asset management", LONG[:174], "0 companies counted, 6 listed"),
    ("Parts, component and ingredient makers", "", "4 companies counted"),
    ("Project and consulting services", "", "4 companies counted"),
    ("Contract manufacturing", "", "3 companies counted"),
    ("Engineering and construction contracts", "", "7 companies counted")]]


def _chain_block(stages, bid="chain"):
    return {"kind": "value_chain", "id": bid, "visual": True, "title": "The parts, in the order goods and services move",
            "how_to_read": "Each box is one part of the theme; under it, its companies counted and those only listed.",
            "meta": {"stages": stages, "members": [f"l{k}" for k in range(len(stages))]}}


def _numbers(sc):
    return [t.lines[0] for t, *_ in sc.walk() if isinstance(t, Text) and t.role == "number"]


def _names(sc):
    return " ".join(" ".join(t.lines) for t, *_ in sc.walk() if isinstance(t, Text) and t.role == "name")


def test_a_chain_taller_than_a_page_is_drawn_in_parts_that_each_fit_numbered_on():
    whole = bridge.any_block(_chain_block(CAPG))
    assert bl.to_layout_block(whole).need(CONTENT.w) > CONTENT.h * bridge.PAGE_ROOM          # the shape that failed: one picture
    parts = bridge.split_tall(whole)
    assert len(parts) >= 2 and parts[0].id == "chain" and all(p.id.startswith("chain:more") for p in parts[1:])
    assert all(p.title == "" and not p.how_to_read for p in parts[1:])        # (changed on purpose, design, 13 Dec: never "continued")
    numbers = []
    for p in parts:
        lb = bl.to_layout_block(p)
        need = lb.need(CONTENT.w)
        assert need <= CONTENT.h * bridge.PAGE_ROOM + 1e-6, (p.id, need)
        sc = lb.build(w=CONTENT.w, h=need)
        assert [f for f in checks.check_scene(sc) if f.code in ("L1", "L5")] == [], p.id
        numbers += _numbers(sc)
        assert all(s["name"] in _names(sc) for s in p.rows)                                # names whole
    assert numbers == [str(k + 1) for k in range(len(CAPG))]                               # every stage once, numbered on across parts
    assert sum(len(p.rows) for p in parts) == len(CAPG)


def test_a_chain_that_fits_a_page_stays_one_picture():
    for stages in (AUTO, CAPG[:6]):
        parts = bridge.split_tall(bridge.any_block(_chain_block(stages)))
        assert len(parts) == 1 and not parts[0].meta.get("start")


def test_the_web_draws_a_long_chain_whole_at_both_widths():
    stages = CAPG + CAPG[:3]
    ab = bridge.a_block(_chain_block(stages))
    for cls in tk.WIDTH_CLASSES:
        sc = bl.scene_for(ab, cls)
        assert [f for f in checks.check_scene(sc) if f.code in ("L1", "L5")] == [], cls
        assert all(s["name"] in _names(sc) for s in stages), cls                          # every stage, names whole
        assert _numbers(sc) in ([], [str(k + 1) for k in range(16)]), cls                  # numbered in order where numbered


def test_a_matrix_head_takes_at_most_two_lines_else_the_columns_go_in_a_key():
    """Live Telecom (re-captured for rel164): the lens's who-sells-what at the wide web width put "Towers and passive infrastructure" over
    its column in three lines, which the matrix allowed and L3 (a name takes at most two lines) found as a P0."""
    from app.theme_engine.viz import matrix
    cols = ["Mobile services", "Enterprise and fixed-line", "Towers and passive infrastructure", "Fibre and cables", "Network equipment",
            "Satellite services", "Data centres", "Digital services"]
    rows = [{"name": f"Company {k}", "cells": {c: (i + k) % 3 == 0 for i, c in enumerate(cols)}} for k in range(6)]
    for cls, w in tk.WIDTH_CLASSES.items():
        sc = matrix.who_sells_what(rows, cols, w=w, h=3.5)
        assert [f for f in checks.check_scene(sc) if f.code == "L3"] == [], cls
        heads = [t for t, *_ in sc.walk() if isinstance(t, Text) and t.role == "name" and t.size == tk.SMALL and t.align == "center"]
        assert all(len(t.lines) <= 2 for t in heads), cls
