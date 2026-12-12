"""deck177 (the live decks of six themes checked, 11 Dec): no ellipsis printed anywhere (the Defence cover's market-value tile, the Defence
guide's "Precision aerospace components and drones" stop, the Real estate deck's "Property Share Investment Trust" bar), the gate's last look
at every text the file prints, a table that runs past its box fails the gate and the valuation table fits, a lone half of a size split said by
its plain name, no P/E median, range, headline or weekly line from fewer than 3 companies, a bank's other income never makes its P/E
gain-driven, and the layers' medians chart only with a readable plot. Synthetic data only (tests/deck171_fixture.py and the guide's fixtures)."""
import copy
import functools
import io
import re

import pytest

from app import deck
from app import guide_deck as G
from app import stock_pages
from app.intel import theme_data as TD
from tests.deck171_fixture import live_deck
from tests.test_export import texts

DEFENCE_PARTS = ["Specialty alloys and forged components", "Electronics and sub-systems", "Explosives and missile makers",
                 "Aircraft and helicopter manufacturing", "Naval shipbuilding", "Precision aerospace components and drones",
                 "Contract manufacturing", "Project and consulting services"]
BARS = ["Peninsula Land Ltd", "Consolidated Construction Consortium Ltd", "Modis Navnirman Ltd", "Omaxe Ltd", "Mahindra Lifespace Developers Ltd",
        "Nila Infrastructures Ltd", "Puravankara Ltd", "Property Share Investment Trust - PropShare Platina", "Nimbus Projects Ltd",
        "Eldeco Housing & Industries Ltd", "AMJ Land Holdings Ltd", "Pansari Developers Ltd", "Ravinder Heights Ltd", "National Standard (India) Ltd"]


def drawn(sl) -> list[str]:
    """Every text the PDF renderer prints for one slide (Canvas._saw)."""
    seen: list = []
    deck._render([sl], "stratlab.studio · Test · 11 Dec 2026", "t", pdf=True, seen=seen)
    return seen


def bad(findings, kinds=("cut", "source", "ellipsis", "rows", "overflow", "broken")):
    return [f for f in findings if f["kind"] in kinds]


@functools.lru_cache(maxsize=None)
def base_view():
    v, _ = live_deck()
    return v


def plan(v):
    return deck.theme_plan(copy.deepcopy(v))[0]


# ---------- 1. no ellipsis: the three live shapes, every label helper ----------
def test_the_cover_market_value_tile_note_prints_whole():
    s = deck.Slide("Defence (India)", "India (NSE and BSE) · Theme deep dive", dark=True)
    s.add("stats", (deck.M, 4.98, deck.CW, 1.45), dark=True, items=[
        ("Companies", "48", "in the theme"), ("Layers", "9"), ("With figures", "46", "100% of the market value of the 44 valued"),
        ("Their market value", "₹14.3 lakh cr", "44 companies with figures and a market value; 2 more have none"),
        ("Median EBITDA margin", "19.6%"), ("Prices as of", "10 Dec 2026")])
    assert not bad(deck.probe(s)) and deck.fit_slide(s)[1] == []
    seen = drawn(s)
    assert not [t for t in seen if deck.ELLIPSIS.search(t)], seen
    joined = " ".join(seen)
    assert "2 more have none" in joined and "44" in joined and "market value;" in joined      # the shorter whole form keeps every fact
    # the shorter forms, in order: as given, the count's noun left off, then whole clauses
    assert deck.tile_note("44 companies with figures and a market value; 2 more have none", 11, 1.51, 0.6) == \
        "44 with figures and a market value; 2 more have none"
    assert deck.tile_note("Short note", 11, 1.51, 0.6) == "Short note"


def test_a_part_name_under_its_stop_wraps_whole_never_cut():
    iw = deck.CW / 8 - 0.16
    ts, tl = G.node_title("Precision aerospace components and drones", iw)
    assert deck._holds("Precision aerospace components and drones", ts, iw, tl, True), (ts, tl)
    s = deck.Slide("What this industry is", "Defence (India) has 43 listed companies in 8 parts of its value chain")
    s.add("nodes", (deck.M, 3.2, deck.CW, 3.2), title="The parts, from first to last",
          items=G.nodes_fit([{"title": t, "text": "5 companies. They make parts for the armed forces."} for t in DEFENCE_PARTS], deck.CW, 3.2 - 0.36))
    assert not bad(deck.probe(s))
    seen = drawn(s)
    assert not [t for t in seen if "…" in t], seen
    assert "Precision aerospace components and drones" in " ".join(seen).replace("  ", " ")


def test_a_long_bar_name_is_a_shorter_whole_name_or_two_lines():
    s = deck.Slide("The latest quarter against a year earlier", "x")
    s.add("hbars", (7.2, 1.8, 5.5, 5.0), title="Revenue against the same quarter a year before, the 14 largest moves either way", cats=BARS,
          vals=[90 - i * 12 for i in range(14)], fmt="chg", how=deck.HOW["price_bars"])
    assert not bad(deck.probe(s))
    lw, labels, _ = deck.hbar_labels(BARS, 5.5, 4.0)
    assert " ".join(labels[7]) == "Property Share Investment Trust"                          # its whole first part, before the dash
    # a name with no shorter form takes a second line, whole
    odd = BARS[:7] + ["Property Share Investment Trust PropShare Platina Series One Holdings"] + BARS[8:]
    for w, h in ((5.5, 4.0), (4.0, 2.5)):
        got = deck.hbar_labels(odd, w, h)[1]
        assert not [ls for ls in got if ls[-1].endswith("…")], got
        assert " ".join(got[7]) in deck.label_forms(odd[7]) and " ".join(got[7]).startswith("Property Share Investment Trust PropShare")


def test_no_label_helper_cuts_a_label():
    long_ = "Precision aerospace components and drones for the armed forces of several countries"
    for size, width, lines in ((11, 1.2, 1), (12, 0.9, 2), (13, 1.5, 1)):
        got = deck.whole_label(long_, size, width, lines)
        assert not got.endswith("…") and got.split()[0] == "Precision", got
    s = deck.Slide("Labels", "x")
    s.add("cards", (deck.M, deck.TOP, 3.0, 3.0), cols=1, items=[{"title": long_, "lines": ["One line."]}])
    s.add("stack", (deck.M + 3.5, deck.TOP, 2.0, 3.0), items=[(long_, "12%")])
    s.add("steps", (deck.M + 6.0, deck.TOP, 6.0, 2.0), items=[{"title": long_, "text": "A step."}, {"title": "Lend", "text": "Another."}])
    seen = drawn(s)
    assert not [t for t in seen if "…" in t], seen
    assert not [f for f in deck.probe(s) if f["kind"] == "cut"]


def test_a_source_headline_cut_by_its_outlet_prints_without_its_dots():
    t = "Delhi's new excise policy to make liquor costlier, higher duties and licence fees planned from April..."
    assert deck.whole_headline(t) == "Delhi's new excise policy to make liquor costlier, higher duties and licence fees planned from April"
    assert deck.whole_headline("Fees rise for…") == "Fees rise"            # never on a joining word
    assert deck.whole_headline("Plain headline") == "Plain headline"


def test_the_gate_fails_on_any_ellipsis_the_file_prints():
    gate = {"passed": 2, "of": 2, "items": [{"id": "prose", "ok": True}, {"id": "layout", "ok": True, "dropped": 0}]}
    assert deck.printed_ellipsis(gate, ["Fine", "Whole words"]) == gate
    got = deck.printed_ellipsis(gate, ["Fine", "Precision aerospace components…", "planned from April..."])
    assert got["passed"] == 1 and not next(x for x in got["items"] if x["id"] == "layout")["ok"]
    assert got["printed"] == ["Precision aerospace components…", "planned from April..."]
    # through the real renderer: a text cut before it reached the page is printed, recorded and failed, wherever it sits
    s = deck.Slide("A page", "x")
    s.add("table", (deck.M, deck.TOP, 6.0, 2.0), head=["Company", "Revenue"], rows=[["Property Share Investment Trust…", "₹10 cr"]], widths=[4.0, 2.0])
    assert any("…" in t for t in drawn(s))
    assert not deck.printed_ellipsis(gate, drawn(s))["items"][1]["ok"]


def test_the_built_deck_and_guide_print_no_ellipsis_and_keep_the_gate():
    v = base_view()
    pdf, gate = deck.build_theme_gated(copy.deepcopy(v), pdf=True)
    assert gate["passed"] == gate["of"] and not gate.get("printed"), [x for x in gate["items"] if not x["ok"]]
    from pypdf import PdfReader
    for k, p in enumerate(PdfReader(io.BytesIO(pdf)).pages, 1):
        assert "…" not in (p.extract_text() or ""), k
    gpdf, ggate = G.build_guide_gated(copy.deepcopy(v), pdf=True)
    assert "printed" not in ggate, ggate.get("printed")
    for k, p in enumerate(PdfReader(io.BytesIO(gpdf)).pages, 1):
        assert "…" not in (p.extract_text() or ""), k


# ---------- 2. a table never runs past its box ----------
def test_a_table_past_the_page_foot_or_into_the_block_under_it_fails_the_gate():
    rows = [[f"Measure {i} with a long name that wraps onto a second line in a narrow column", "1.0x"] for i in range(14)]
    s = deck.Slide("Valuation", "x")
    s.add("table", (deck.M, deck.TOP, 4.0, deck.table_height(["Measure", "Median"], rows, [3.0, 1.0], 4.0)), head=["Measure", "Median"], rows=rows,
          widths=[3.0, 1.0], tight=True)
    assert [f for f in deck.probe(s) if f["kind"] == "overflow"]
    assert any(d["why"] == "a table's rows run past its box" for d in deck.fit_slide(s)[1])
    s = deck.Slide("Valuation", "x")
    s.add("table", (deck.M, deck.TOP, 6.0, 2.0), head=["Measure", "Median"], rows=rows[:4], widths=[4.5, 1.5], tight=True)
    s.add("cards", (deck.M, deck.TOP + 1.0, 6.0, 1.5), cols=1, items=[{"title": "What the figures are of", "lines": ["A note."]}])
    assert [f for f in deck.probe(s) if f["kind"] == "overflow"]
    ok = deck.Slide("Valuation", "x")
    ok.add("table", (deck.M, deck.TOP, 6.0, 2.0), head=["Measure", "Median"], rows=rows[:2], widths=[4.5, 1.5], tight=True)
    assert not [f for f in deck.probe(ok) if f["kind"] == "overflow"]


def realty_valuation(v):
    v = copy.deepcopy(v)
    val = v["sections"]["valuation"]
    wide = {"sector": 20, "sector_theme": 20}
    val["pe"] = {"n": 38, "median": 17.8, "min": 5.0, "max": 60.0, "p10": 9.1, "p90": 30.8}
    val.update(n=81, losses=14, no_pe_profit=29, pb={"n": 77, "median": 1.8, "min": 0.4, "max": 9.0, "p10": 0.8, "p90": 5.3},
               ev_ebitda={"n": 64, "median": 23.6, "min": 3.0, "max": 200.0, "p10": 9.2, "p90": 83.1},
               market_pe={"n": 2579, "median": 19.8}, market_pb={"n": 2500, "median": 1.7}, price_at="2026-12-10")
    val["peers"] = {"pe": {"n": 21, "theme": 17.0, "peers": 16.6, "sets": {"sector": 1, "sector_theme": 20}, "none": 17, "premium": 2.4, "like": True},
                    "sales_3y": {"n": 42, "theme": 10.9, "peers": 23.0, "sets": {"sector": 16, "sector_theme": 26}},
                    "roce": {"n": 69, "theme": 7.6, "peers": 7.9, "sets": wide}}
    return v


def test_the_valuation_table_fits_its_page_with_its_notes():
    slides = plan(realty_valuation(base_view()))
    vals = [s for s in slides if s.title.startswith("Valuation")]
    assert vals
    for s in vals:
        assert not [f for f in deck.probe(s) if f["kind"] in ("overflow", "rows", "cut")], s.title
        for b in s.blocks:
            if b["kind"] == "table":
                assert b["box"][1] + b["box"][3] <= deck.BOT + 0.03
    every = texts(vals)
    assert "ROCE, companies with comparable peers" in every                    # every row kept, its peer set said in the notes
    assert "outside this theme for 20, with this theme's other companies counted for 20" in every


# ---------- 3. a lone half of a size split ----------
def renamed(v, swap):
    def walk(o):
        if isinstance(o, str):
            for a, b in swap.items():
                o = o.replace(a, b)
            return o
        if isinstance(o, dict):
            return {walk(k): walk(x) for k, x in o.items()}
        if isinstance(o, list):
            return [walk(x) for x in o]
        return o
    return walk(copy.deepcopy(v))


def test_a_lone_half_is_said_by_its_plain_name_everywhere():
    v = renamed(base_view(), {"Housing finance": "Housing finance (larger)"})
    slides = plan(v)
    every = texts(slides)
    assert "Housing finance (larger)" not in every and "(larger)" not in every
    assert any(s.title.endswith("· Housing finance") for s in slides)
    gv = deck.lone_halves(v)
    assert "Housing finance" in {x["layer"] for x in gv["layers"]}
    assert all("(larger)" not in str(m.get("layer") or "") for m in gv.get("members") or [])
    assert G.guide_plan(copy.deepcopy(v))[0] and "(larger)" not in " ".join(t for s in G.guide_plan(copy.deepcopy(v))[0] for _w, t in G.texts_of(s))


def test_both_halves_shown_keep_their_marks():
    v = renamed(base_view(), {"Housing finance": "Housing finance (larger)", "Vehicle finance and small lending NBFCs": "Housing finance (smaller)"})
    assert deck.lone_halves(v) is v                                            # nothing to change
    every = texts(plan(v))
    assert "Housing finance (larger)" in every and "Housing finance (smaller)" in every
    # the other half present but with no confirmed company: not shown, so the shown half is plain
    w = copy.deepcopy(v)
    for x in w["layers"]:
        if x["layer"] == "Housing finance (smaller)":
            for c in x["companies"]:
                c["status"] = "unverified"
    assert "Housing finance" in {x["layer"] for x in deck.lone_halves(w)["layers"]}
    assert "Housing finance (smaller)" in {x["layer"] for x in deck.lone_halves(w)["layers"]}


# ---------- 4. P/E from too few companies ----------
def thin_pe(v, n=1):
    v = copy.deepcopy(v)
    val = v["sections"]["valuation"]
    val["pe"] = {"n": n, "median": 10.2, "min": 10.2, "max": 10.2}
    val.update(n=12, losses=0, no_pe_profit=12 - n, market_pe={"n": 2579, "median": 19.8},
               own_5y={"median": 8.3, "n": 4, "since": "2026-11-18"},
               history=[{"d": d, "pe": p, "n": 12} for d, p in (("2026-11-18", 8.3), ("2026-11-26", 8.2), ("2026-12-02", 8.2), ("2026-12-11", 10.2))])
    val["peers"] = {"pe": {"n": 0, "sets": {"none": n}, "none": n}}
    return v


@pytest.mark.parametrize("n", [1, 2])
def test_no_pe_median_headline_or_line_from_fewer_than_three(n):
    s = next(x for x in plan(thin_pe(base_view(), n)) if x.title.startswith("Valuation"))
    every = texts([s])
    assert "The theme's median P/E is 10.2x" not in every and "median P/E is" not in (s.subtitle or "")
    assert not [b for b in s.blocks if b["kind"] == "lines"]                    # no weekly median line
    t = next(b for b in s.blocks if b["kind"] == "table")
    pe_row = next(r for r in t["rows"] if str(r[0]).startswith("P/E"))
    assert not re.search(r"\d", str(pe_row[1]).split("(")[0]) and "10.2x" not in pe_row[2]        # no median, no range of one or two
    if n == 1:
        assert "the 1 company with one" in every and not re.search(r"\b1 companies", every)


def test_three_pes_still_give_the_median_and_line():
    v = thin_pe(base_view(), 3)
    v["sections"]["valuation"]["pe"] = {"n": 3, "median": 10.2, "min": 8.0, "max": 12.0}
    s = next(x for x in plan(v) if x.title.startswith("Valuation"))
    assert [b for b in s.blocks if b["kind"] == "lines"]
    assert "The theme's median P/E is 10.2x now" in texts([s])


def test_a_weekly_point_keeps_its_count_and_none_of_too_few_is_a_median():
    pts = [{"d": f"2026-1{m}-0{d}", "pe": 9.0, "pe_n": 1} for m in (0, 1) for d in range(1, 8)]
    from datetime import date
    assert TD.own_pe_median(pts, date(2026, 12, 11)) is None
    assert TD.own_pe_median([{**p, "pe_n": 5} for p in pts], date(2026, 12, 11))["n"] == len(pts)
    assert TD.own_pe_median([{k: x for k, x in p.items() if k != "pe_n"} for p in pts], date(2026, 12, 11))["n"] == len(pts)   # kept points of before


def test_a_banks_other_income_never_makes_its_pe_gain_driven():
    yr = {"year": "Mar 2026", "sales": 466000.0, "profit": 70900.0, "other_income": 61000.0, "pbt": 95000.0}
    bank = {"region": "IN", "pe": 10.2, "market_cap": 723000.0, "years": [yr], "bank": True}
    assert stock_pages.pe_problem(bank) is None and stock_pages.shown_pe(bank) == 10.2
    other = {**bank, "bank": False}
    assert "gain-driven" in stock_pages.pe_problem(other)                      # a company of another kind keeps the test


# ---------- 5. the layers' medians chart keeps a readable plot ----------
def test_the_layers_medians_chart_is_never_squashed():
    for theme in (None,):
        slides = plan(base_view())
        for s in slides:
            for b in s.blocks:
                if b["kind"] == "columns" and "by layer" in (b.get("title") or s.title):
                    assert deck.plot_height(b) >= deck.SIDE_PLOT_MIN - 1e-6 or not s.title.startswith("Layers side by side"), (s.title, deck.plot_height(b))
    # a squashed box is refused: the chart then goes to the run's last page or its own page
    b = {"kind": "columns", "box": (deck.M, 5.6, deck.CW, 1.3), "title": "Median ROE and Net margin by layer", "fmt": "pct",
         "cats": ["Infrastructure and power-sector financiers", "Housing finance", "Vehicle finance and small lending NBFCs", "Gold loan lenders and small NBFCs",
                  "Diversified consumer and SME lending", "Microfinance lenders", "Investment and holding finance companies", "Other companies"],
         "series": [("ROE", [14.2, 13.9, 11.4, 12.6, 12.5, 6.2, 3.8, 8.1], deck.BLUE), ("Net margin", [27.4, 26.1, 14.4, 23.6, 16.1, 8.9, 16.4, 24.5], deck.ORANGE)],
         "how": deck.HOW["side"].format(a="ROE", b="Net margin")}
    assert deck.plot_height(b) < deck.SIDE_PLOT_MIN
    assert deck.plot_height({**b, "box": (deck.M, 3.0, deck.CW, 3.6)}) >= deck.SIDE_PLOT_MIN


def test_the_versions_are_bumped():
    assert deck.THEME_DECK_VERSION == 114 and G.GUIDE_VERSION == 8  # (changed on purpose, rel160 merging deck181, 12 Dec: deck 114); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: deck 113, guide 8); (changed on purpose, deck180: deck 112, guide 7)
