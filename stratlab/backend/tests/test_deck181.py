"""deck181 (the review of 22 live theme decks, 11 Dec build: rand3/review/defects.md, the analysis deck's side): a layer's market value chart
draws every company with a value and says who it doesn't (RC4); one count and one figure on every page (RC5: the cover's and the appendix's
core, a layer's left-out count, a type's median of its own rows, n.m. beyond ±100% everywhere, the P/E line's point of the day the headline's);
the quarter a shareholding pattern is of (RC7); a small layer's own figures, never a row of dashes (RC8); one precision a row of tiles and a
text restating a table's figure, a lakh crore as a lakh crore, no ISO date in prose (RC9); a range on one line, a line's label off the line,
no headline lost for a figure no tile shows (RC10); no near-empty page (RC11); tailwinds and risks in balance, the headline counting what is
drawn (RC13); the layout gate failing a layer's row of dashes and a near-empty page. Synthetic data shaped like the review's cases only."""
import copy
import functools
import re
from datetime import date

import pytest

from app import deck
from tests.deck171_fixture import live_deck


@functools.lru_cache(maxsize=None)
def base_view():
    v, _ = live_deck()
    return v


def plan(v):
    return deck.theme_plan(copy.deepcopy(v))[0]


def co(sym, name, cap, **kw):
    return {"symbol": sym, "name": name, "cap": cap, "calc": {"in": True, "why": ""}, **kw}


# ---------- RC4: the market value chart draws every company with a value ----------
IT_LAYER5 = [co("BBOX", "Black Box Ltd", 19119.3, model_confidence="low", by_map=True),
             co("IVALUE", "Ivalue Infosolutions Ltd", 1563.4, model_confidence="low"),
             co("GENESYS", "Genesys International Corporation Ltd", 1079.3, model_confidence="low"),
             co("ORIENT", "Orient Technologies Ltd", 901.3, model_confidence="low"),
             co("ACS", "ACS Technologies Ltd", 576.0, model_confidence="medium"),
             co("TERA", "Tera Software Ltd", 371.6, model_confidence="high"),
             co("NETWEB", "Netweb Technologies India Ltd", 25991.1, model_out="other", calc={"in": False, "why": "other business"})]


def test_every_company_with_a_market_value_is_drawn_the_left_out_in_grey():
    """Fails before (IT services p.12: ACS and Tera drawn, Black Box ₹19,119 cr and Netweb ₹25,991 cr not)."""
    ch = deck.cap_chart(IT_LAYER5, {"NETWEB"}, "inr", deck.HOW["layer_cap"])
    assert ch["cats"][:2] == ["Netweb Technologies India Ltd", "Black Box Ltd"] and len(ch["cats"]) == 7
    assert ch["colors"][0] == deck.MUTED and set(ch["colors"][1:]) == {deck.BLUE}
    assert "grey bar" in ch["how"] and ch["title"] == "Market value by company"


def test_who_is_not_drawn_is_said():
    cos = IT_LAYER5 + [co("NOVAL", "No Value Ltd", None)] + [co(f"S{i}", f"Small {i} Ltd", 50.0 - i) for i in range(4)]
    ch = deck.cap_chart(cos, set(), "inr", deck.HOW["layer_cap"])
    assert ch["title"] == "Market value, the 8 largest of 11 companies" and len(ch["cats"]) == 8
    assert "Not drawn, no market value stored: No Value Ltd." in ch["how"] and "grey" not in ch["how"]
    assert deck.cap_chart(cos[:1], set(), "inr", "x") is None                 # one bar is no chart


def test_a_layer_page_charts_a_company_read_at_low_confidence_in_its_figures():
    v = copy.deepcopy(base_view())
    lay = next(x for x in v["layers"] if x["layer"] == "Microfinance lenders")
    top = max(lay["companies"], key=lambda c: c.get("cap") or 0)
    top["model_confidence"] = "low"
    s = next(x for x in plan(v) if x.title.endswith("· Microfinance lenders"))
    bars = [b for b in s.blocks if b["kind"] == "hbars" and str(b.get("title")).startswith("Market value")]
    assert bars and top["name"] in bars[0]["cats"]


# ---------- RC5: one count and one figure ----------
def test_a_layers_line_counts_its_left_out_by_its_rows():
    """Fails before (IT services p.13: "6 companies (5 in the layer's calculations)" over "3 of 6 are listed but left out")."""
    cos = [{"symbol": s, "model_out": mo, "model_confidence": mc} for s, mo, mc in
           [("INV", None, ""), ("SAG", None, ""), ("BLS", None, "low"), ("DYN", None, "medium"), ("VAK", None, "medium"), ("PRO", "unknown", "low")]]
    line = ("They earn mainly from fees for running processes. 3 of 6 are listed but left out of this layer's figures and rankings, as their "
            "evidence doesn't show, or only weakly shows, how they earn. 1 of the 3 also earns from licences.")
    got = deck.recount_line(line, cos, {"PRO"})
    assert "1 of 6 is listed but left out of this layer's figures and rankings, as its evidence shows how it earns only weakly." in got
    assert "1 of the 5 also earns" in got and "3 of 6" not in got
    assert deck.recount_line(line, cos[:3] + cos[3:], {"PRO", "INV", "SAG"}) == line          # the count agrees: as it is
    assert "listed but left out" not in deck.recount_line(line, cos, set())


def test_the_appendix_counts_the_core_as_the_cover_does():
    """Fails before (Hospitals: cover "Core with figures 52", appendix "50 core members"; the deck counted a layer's companies adjacent where
    the dive's rows didn't)."""
    v = copy.deepcopy(base_view())
    adj = next(x for x in v["layers"] if x["layer"] == "Microfinance lenders")
    adj["adjacent"] = {"kind": "microfinance", "theme": "lenders"}
    flagged = adj["companies"][:3]
    for c in flagged:
        c["adjacent"] = True                      # the dive marks 3 of its 5 rows; the other 2 are in its totals
    v["adjacent"] = [{"symbol": c["symbol"], "name": c["name"], "layer": adj["layer"], "kind": "microfinance"} for c in adj["companies"]]
    n0 = v["members_with_figures"]
    for apart in (0, 1):              # the dive's core: every row but the 3 adjacent ones (and one left out of every total)
        w = copy.deepcopy(v)
        w["members_with_figures"] = n0 - 3 - apart
        slides = plan(w)
        apx = next(s for s in slides if s.title.startswith("Every company's figures"))
        m = re.search(r": (\d+) core members(?:, (\d+) compan\w+ left out of every total)? and 3 adjacent participants", apx.subtitle)
        assert m and int(m.group(2) or 0) == apart, apx.subtitle
        cover = {it[0]: it[1] for b in slides[0].blocks if b["kind"] == "stats" for it in b["items"]}
        assert int(m.group(1)) == int(cover["Core with figures"].replace(",", "")), (apx.subtitle, cover)


INSURERS = {"keys": ["solvency", "claims_ratio", "combined_ratio", "premium_growth"],
            "rows": [{"name": "ICICI Lombard", "type": "general", "solvency": 2.75, "claims_ratio": 74.5, "combined_ratio": 107.0, "premium_growth": 9.1},
                     {"name": "New India", "type": "general", "solvency": 1.61, "claims_ratio": 118.5, "combined_ratio": 138.5, "premium_growth": 5.1},
                     {"name": "Go Digit", "type": "health", "solvency": 2.43, "claims_ratio": 73.3, "combined_ratio": 112.3, "premium_growth": -8.4},
                     {"name": "Niva Bupa", "type": "health"}, {"name": "Star Health", "type": "health"}],
            "states": {k: ["value", "value", "value", "n.c.", "n.c."] for k in ("solvency", "claims_ratio", "combined_ratio", "premium_growth")}}


def test_a_types_median_is_of_the_rows_its_table_prints():
    """Fails before (Insurance p.10: "Median, health insurers 2.43x / 68.5% (3 of 4)" under one health insurer with figures)."""
    got = deck.type_medians(INSURERS, "health", INSURERS["keys"])
    assert got["medians"]["claims_ratio"] == {"n": 1, "median": 73.3, "of": 3}
    assert deck._medn_of(got["medians"]["claims_ratio"], 3, deck._pc).startswith("–")       # one company: no median
    gen = deck.type_medians(INSURERS, "general", INSURERS["keys"])["medians"]["combined_ratio"]
    assert gen["n"] == 2 and gen["median"] == pytest.approx(122.75)


def test_a_net_margin_beyond_100_percent_is_nm_on_every_page_its_gain_marked():
    """Fails before (FMCG p.11 "116.0%‡", Telecom p.10 "260.3%‡" beside the appendix's "n.m.")."""
    assert deck.co_cell({"net": 260.3, "gain": True}, "net", str) == "n.m.‡"
    assert deck.co_cell({"net": 260.3}, "net", str) == "n.m."
    assert deck.co_cell({"net": 56.8, "gain": True}, "net", str) == "56.8%‡"                 # within ±100%: as before (guard)


def test_the_pe_lines_point_of_the_decks_day_is_the_headlines_median():
    """Fails before (Telecom p.19: "38.2x" in the headline, the weekly line's 11 Dec point 37.6x; "kept since 2026-11-08")."""
    v = copy.deepcopy(base_view())
    val = v["sections"]["valuation"]
    v["as_of"] = "2026-12-11"
    val["pe"] = {"n": 15, "median": 38.19, "min": 7.75, "max": 85.6, "p10": 9.43, "p90": 64.09}
    val.update(market_pe={"n": 2624, "median": 19.7}, own_5y={"median": 35.3, "n": 5, "since": "2026-11-08"},
               history=[{"d": d, "pe": p, "n": 34} for d, p in (("2026-11-08", 35.3), ("2026-11-14", 33.1), ("2026-11-20", 38.2),
                                                               ("2026-12-03", 33.3), ("2026-12-11", 37.6))])
    s = next(x for x in plan(v) if x.title.startswith("Valuation"))
    line = next(b for b in s.blocks if b["kind"] == "lines")
    assert line["series"][0][1][-1] == pytest.approx(38.2, abs=0.05)
    words = " ".join(ln for b in s.blocks if b["kind"] == "cards" for it in b["items"] for ln in it.get("lines") or [])
    assert "kept since 08 Nov 2026" in words and "2026-11-08" not in words


# ---------- RC7: the quarter a shareholding pattern is of ----------
@pytest.mark.parametrize("filed,quarter", [("2026-10-26", "2026-09-30"), ("2026-12-02", "2026-09-30"), ("2026-11-19", "2026-09-30"),
                                           ("2026-09-30", "2026-09-30"), ("2026-02-10", "2025-12-31"), ("2026-03-31", "2026-03-31")])
def test_a_shareholding_pattern_is_of_the_quarter_it_ends(filed, quarter):
    assert deck.quarter_end(filed) == quarter


def test_a_promoters_move_says_the_quarter_not_the_filing_month():
    """Fails before (Power p.26: KPI Green "in the quarter to Dec 2026", dated 02 Dec 2026)."""
    v = {"sections": {"ownership": {"holdings": [{"symbol": "KPI", "name": "KPI Green Energy Ltd", "quarter": "2026-12-02", "promoter": 51.8,
                                                  "promoter_change": 3.3}]}}}
    got = deck.watch_list(v, date(2026, 12, 11))
    assert got[0]["fact"].endswith("in the quarter to Sep 2026") and got[0]["at"] == "2026-12-02"


# ---------- RC8: a small layer's own figures, never a row of dashes ----------
def test_a_layer_of_two_shows_its_companies_figures():
    """Fails before (Telecom p.5: "Enterprise connectivity and messaging 3 of 4  –  –  –" beside Tata Communications' 19.4% and RailTel's 14.9%)."""
    assert deck.few_said({"n": 2, "median": 17.15, "min": 14.9, "max": 19.4}, 2, deck._pc) == "14.9%, 19.4%"
    assert deck.few_said({"n": 1, "median": 8.8, "min": 8.8, "max": 8.8}, 1, deck._pc) == "8.8%"
    assert deck.few_said({"n": 3, "median": 8.8, "min": 1.0, "max": 9.0}, 3, deck._pc) == ""          # a median of 3 is a median
    assert deck.few_said({"n": 1, "median": 8.8}, 2, deck._pc) == ""                                   # stats of other companies: nothing
    assert deck.all_dash(["Makers of their own products", "2", "–", "–", "–"]) and not deck.all_dash(["X", "2", "–", "8.8%", "–"])


def test_the_value_chain_and_side_by_side_tables_have_no_row_of_dashes():
    v = copy.deepcopy(base_view())
    small = next(x for x in v["layers"] if x["layer"] == "Microfinance lenders")
    small["companies"] = small["companies"][:2]
    for k, st in (small.get("stats") or {}).items():
        if isinstance(st, dict) and st.get("n"):
            vals = [c.get(k) for c in small["companies"] if c.get(k) is not None]
            small["stats"][k] = {"n": len(vals), "median": sum(vals) / len(vals), "min": min(vals), "max": max(vals)} if vals else None
    for r in v["chain"]["rows"]:
        if r["layer"] == small["layer"]:
            r["n"] = r["listed"] = 2
            for k in ("roe", "net", "nii_assets", "gnpa", "pb", "roce", "ebitda"):
                if r.get(f"{k}_n"):
                    r[f"{k}_n"] = min(2, r[f"{k}_n"])
    slides = plan(v)
    for s in slides:
        if s.title.startswith(deck.LAYER_TABLES):
            for b in s.blocks:
                if b["kind"] == "table":
                    assert not [r for r in b["rows"] if isinstance(r, list) and deck.all_dash(r)], (s.title, b["rows"])
    assert not [f for f in deck.empty_flags(slides) if f["why"] == "a layer's row of dashes"]


# ---------- RC9: number formats ----------
def test_a_row_of_tiles_prints_one_precision():
    """Fails before (Hospitals p.4: "+20%" and "47x" beside "21.6%")."""
    s = deck.Slide("Key findings", "x")
    s.add("stats", (deck.M, deck.TOP, deck.CW, 1.4), items=[("Revenue growth", "+20.0%", "median"), ("P/E", "47.0x", "median"), ("EBITDA margin", "21.6%", "")])
    deck.whole_deck([s])
    assert [it[1] for it in s.blocks[0]["items"]] == ["+20.0%", "47.0x", "21.6%"]
    t = deck.Slide("Key findings", "x")
    t.add("stats", (deck.M, deck.TOP, deck.CW, 1.4), items=[("Revenue growth", "+20.0%", ""), ("P/E", "47.0x", "")])
    deck.whole_deck([t])
    assert [it[1] for it in t.blocks[0]["items"]] == ["+20%", "47x"]                 # no decimal beside them: whole (the owner, 7 Nov)
    assert not deck.precision_problems([s]) and not deck.precision_problems([t])


def test_a_headline_restating_a_tables_figure_prints_it_as_the_table_does():
    """Fails before (Insurance p.12: "Revenue together grew +7%" over the table's "+7.0%")."""
    s = deck.Slide("Growth and profitability", "Revenue together grew +7.0% in the latest year")
    s.add("table", (deck.M, deck.TOP, 8.0, 1.0), head=["Measure", "Together, 1 year"], rows=[["Revenue", "+7.0%"], ["Net profit", "+18.4%"]], widths=[3, 2])
    deck.whole_deck([s])
    assert s.subtitle == "Revenue together grew +7.0% in the latest year" and s.blocks[0]["rows"][0][1] == "+7.0%"
    assert not deck.precision_problems([s])


def test_a_lakh_crore_of_rupees_prints_as_one():
    """Fails before (Private banks p.11: "₹33,27,500 crore")."""
    assert deck._bizval(3327500.0, "₹ crore") == "₹33.28 lakh crore"
    assert deck._bizval(651491.0, "₹ crore") == "₹6.51 lakh crore"
    assert deck._bizval(92287.0, "₹ crore") == "₹92,287 crore"
    assert deck._bizval(34.2, "%") == "34.2%"


# ---------- RC10: layout ----------
def test_a_range_that_would_wrap_beside_the_chart_takes_the_table_wider():
    head = ["Company", "Industry", "Revenue", "EBITDA margin", "Net margin", "ROCE", "Year"]
    widths = [2.6, 1.7, 1.2, 1.2, 1.1, 1.0, 1.1]
    body = [["Tata Motors Ltd", "Commercial Vehicles", "₹83,855 cr", "9.1%", "3.6%", "35.9%", "Mar 2026"]]
    tail = [["Range", "", "", "9.1% to 19.1%", "3.6% to 13.4%", "11.3% to 36.0%", ""]]
    assert deck.tail_wraps(head, body, tail, widths, deck.CW - 3.9)
    assert not deck.tail_wraps(head, body, tail, widths, deck.CW)


def test_a_lines_low_point_has_its_label_under_it():
    """Fails before (Telecom p.19: "33.1x" and "33.3x" struck through by the line)."""
    vs = [35.3, 33.1, 38.2, 33.3, 37.6]
    assert [deck.label_below(vs, j) for j in range(5)] == [False, True, False, True, False]


def test_the_balance_sheet_headline_keeps_its_counts_on_the_tiles():
    """Fails before (Chemicals p.21 with no headline: "19 of 93 cover their interest less than twice", 19 on no tile, dropped by the check)."""
    from tests.test_deck_look import full_view
    v = copy.deepcopy(full_view())
    v["sections"]["balance"] = {"with_debt_equity": 98, "above_1": 26, "cover_under_2": 19, "cfo_n": 80,
                                "debt_equity": {"n": 98, "median": 0.3, "min": 0.0, "max": 3.1},
                                "interest_cover": {"n": 93, "median": 8.2, "min": -3.0, "max": 90.0},
                                "cfo_to_profit": {"n": 80, "median": 0.9, "min": -2.0, "max": 4.0}}
    s = next(x for x in plan(v) if x.title == "Balance sheet and cash")
    assert "26 of 98 companies have borrowings above their equity" in s.subtitle and "19 of 93" in s.subtitle, s.subtitle


# ---------- RC11: no near-empty page ----------
def test_the_last_page_of_a_long_table_is_never_one_row():
    head, widths = ["Company", "Market value"], [4.0, 2.0]
    rows = [[f"Company {i} Ltd", f"₹{1000 + i} cr"] for i in range(52)]
    h = deck.table_height(head, rows[:25], widths, 8.0) + 0.05
    pages = deck.table_pages(head, rows, widths, 8.0, h, most=26)
    assert sum(len(p) for p in pages) == 52 and min(len(p) for p in pages) >= 3, [len(p) for p in pages]


def test_a_short_list_of_dated_updates_keeps_its_room_under_the_tailwinds():
    """Fails before (Insurance p.18, Telecom p.24: a page of one dated update)."""
    one = [{"name": "Persistent Systems Limited", "fact": "Promoters' stake −1.4 pts to 27.6% in the quarter to Sep 2026", "at": "2026-10-26",
            "status": "Filed", "source": "Shareholding filing", "ref": "Ownership"}]
    assert 0.5 < deck.updates_room(one) < 2.0 and deck.updates_room([]) == 0.0 and deck.updates_room(one * 4) == 0.0
    v = copy.deepcopy(base_view())
    v["tailwinds"] = [{"text": "Rising credit demand from small businesses and households in smaller towns widens the lenders' market.", "status": ""}] * 3
    v["risks"] = [{"text": "Rising funding costs and stress in unsecured loans could raise credit costs for lenders with large exposure.", "status": ""}] * 4
    v["sections"].setdefault("ownership", {})["holdings"] = [{"symbol": "X", "name": "Persistent Systems Limited", "quarter": "2026-10-26",
                                                              "promoter": 27.6, "promoter_change": -1.4}]
    slides = plan(v)
    assert not [s for s in slides if s.title == deck.UPDATES_TITLE]
    tw = [s for s in slides if s.title.startswith("Tailwinds and risks")][-1]          # under the claims' last page
    assert deck.UPDATES_TITLE in (getattr(tw, "also", None) or [])
    assert not [f for f in deck.probe(tw) if f["kind"] in ("overflow", "rows", "cut")]


def test_a_near_empty_page_of_one_table_joins_the_page_before():
    """Fails before (IT services p.18: "Sector operating figures" for one company's attrition, most of the page empty)."""
    prev = deck.Slide("Layers of two companies or fewer", "2 layers")
    prev.add("table", (deck.M, deck.TOP, deck.CW, 1.0), head=["Company", "Revenue"], rows=[["A Ltd", "₹10 cr"]], widths=[4, 2], tight=True)
    prev.add("text", (deck.M, deck.BOT - 0.25, deck.CW, 0.25), paras=["A note."], size=deck.BODY_MIN, floor=deck.BODY_MIN, color=deck.MUTED)
    s = deck.Slide(f"{deck.SECTOR_TITLE}: IT services companies", "1 IT services company whose own documents state these measures")
    s.add("table", (deck.M, deck.TOP, deck.CW, 4.5), head=["Company", "Attrition", "Source", "Period"],
          rows=[["Zensar Technologies Limited", "9.3%", "Presentation, p. 15", "Sep 2026"]], widths=[4, 1, 2, 1])
    s.add("text", (deck.M, deck.BOT - 0.25, deck.CW, 0.25), paras=["–: fewer than 3 companies have the figure."], size=deck.BODY_MIN,
          floor=deck.BODY_MIN, color=deck.MUTED)
    assert deck.body_fill(s) < deck.SHORT_FILL and [f for f in deck.empty_flags([s]) if f["why"].startswith("a near-empty page")]
    body = [prev, s]
    deck.join_short(body)
    assert body == [prev] and s.title in prev.also
    assert any(b["kind"] == "table" and b["rows"][0][0] == "Zensar Technologies Limited" for b in prev.blocks)
    assert not [f for f in deck.probe(prev) if f["kind"] in ("overflow", "rows", "cut")]


# ---------- RC13: tailwinds and risks in balance ----------
def test_the_claims_rule_dated_first_all_up_to_four_each_else_as_many_risks_as_tailwinds():
    """The one rule the deck and the guide show claims by (deck.balanced_claims)."""
    tw = [{"text": f"t{i}", "status": "current" if i == 2 else "", "source": {"headline": "h"} if i == 2 else None} for i in range(3)]
    rk = [{"text": f"r{i}"} for i in range(6)]
    a, b = deck.balanced_claims(tw, rk)
    assert [x["text"] for x in a] == ["t2", "t0", "t1"] and [x["text"] for x in b] == ["r0", "r1", "r2"]     # dated first; 3 and 3
    a, b = deck.balanced_claims(tw, rk[:4])
    assert (len(a), len(b)) == (3, 4)                                          # each list 4 or fewer: every claim
    a, b = deck.balanced_claims(tw * 3, rk)
    assert (len(a), len(b)) == (4, 4)                                          # at most 4 each
    assert [len(x) for x in deck.balanced_claims([], rk)] == [0, 4]


def test_tailwinds_and_risks_are_shown_whole_and_counted_as_drawn():
    """Fails before (Hospitals p.23: "3 tailwinds and 2 risks" over a page of 2 and 2; Private banks p.21: all 3 tailwinds, 2 of 4 risks)."""
    v = copy.deepcopy(base_view())
    long_ = ("Ayushman Bharat PM-JAY gives government-funded cover for hospital care to lower-income families, widening the base of insured "
             "patients across the industry's larger chains and their regional peers, and in smaller cities too.")
    src = {"headline": "Ayushman Bharat Crosses 50 Crore Cards, Authorises Rs 2.18 Lakh Cr In Claims of hospital care for families",
           "at": "2026-12-07", "outlet": "BW Healthcare World", "url": "https://example.com/a"}
    v["tailwinds"] = [{"text": long_, "status": "current", "source": src} for _ in range(3)]
    v["risks"] = [{"text": long_.replace("gives", "may cut"), "status": "current", "source": src} for _ in range(4)]
    pages = [x for x in plan(v) if x.title.startswith("Tailwinds and risks")]
    kinds = []
    for s in pages:
        fl = next(b for b in s.blocks if b["kind"] == "flow")
        drawn = deck.flow_layout(fl)
        assert len(drawn) == len(fl["items"]), s.title                          # every item given is drawn, whole
        kinds += [it["tags"][0][0] for it, *_ in drawn]
        assert s.subtitle.startswith("3 tailwinds and 4 risks"), s.subtitle
    assert (kinds.count("Tailwind"), kinds.count("Risk")) == (3, 4)


# ---------- the gate ----------
def test_the_gate_fails_a_layers_row_of_dashes():
    s = deck.Slide("The value chain by layer", "x")
    s.add("table", (deck.M, deck.TOP, deck.CW, 2.0), head=["Layer", "Companies", "Revenue", "EBITDA margin"],
          rows=[["Makers of their own products", "2", "–", "–"], ["IT services", "9", "₹7.74 lakh cr", "19.2%"]], widths=[3, 1, 1, 1])
    got = deck.empty_flags([s])
    assert [f["text"] for f in got if f["why"] == "a layer's row of dashes"] == ["Makers of their own products"]
    assert any(d["why"] == "a layer's row of dashes" for d in deck.layout_gate([s])["failed"])


def test_the_built_deck_keeps_the_gate():
    v = copy.deepcopy(base_view())
    _pdf, gate = deck.build_theme_gated(v, pdf=True)
    assert gate["passed"] == gate["of"], [x for x in gate["items"] if not x["ok"]] + list(gate.get("dropped") or [])[:5]


# ---------- the coordinator's follow-ups after Release 157 (deck180 live) ----------
def test_a_headline_cut_with_two_dots_prints_whole_and_the_gate_catches_one_that_isnt():
    """Fails before (the live Chemicals deck p.23 and guide p.14: the stored headline "... export cost pre..", printed "pre…" by the text
    repair)."""
    got = deck.whole_headline("Hormuz disruption emerges as key risk for India; chemical sector faces feedstock, energy and export cost pre..")
    assert got == "Hormuz disruption emerges as key risk for India; chemical sector faces feedstock, energy and export cost"
    assert deck.tidy_text("export cost pre.. · 09 Dec 2026")[0] == "export cost pre · 09 Dec 2026"
    gate = {"passed": 1, "of": 1, "items": [{"id": "layout", "ok": True, "dropped": 0}]}
    assert not deck.printed_ellipsis(gate, ["export cost pre.. · 09 Dec 2026"])["items"][0]["ok"]
    assert deck.printed_ellipsis(gate, ["U.S. sales rise 1.2x to 384.5x", "Inc."])["items"][0]["ok"]
    v = copy.deepcopy(base_view())
    v["risks"] = [{"text": "Crude oil, natural gas and coal price swings change feedstock and power costs faster than lenders' borrowers pass them on.",
                   "status": "current", "source": {"headline": "Hormuz disruption emerges as key risk for India; chemical sector faces feedstock, "
                                                               "energy and export cost pre..", "at": "2026-12-09", "outlet": "ET Chemicals", "url": ""}}]
    s = next(x for x in plan(v) if x.title.startswith("Tailwinds and risks"))
    subs = [it.get("sub") or "" for b in s.blocks if b["kind"] == "flow" for it in b["items"]]
    assert any("export cost · 09 Dec 2026 · ET Chemicals" in x for x in subs), subs
    assert not [x for x in subs if deck.ELLIPSIS.search(x)]


def test_the_layers_side_by_side_of_eight_lender_layers_with_counts_is_one_page():
    """Fails before (the live NBFC deck after deck180: "Layers side by side (1 of 2)" of 4 rows and "(2 of 2)" of 3, half empty, its
    medians "26.1% (12 of 13)")."""
    v = copy.deepcopy(base_view())
    for x in v["layers"]:
        for k, st in (x.get("stats") or {}).items():
            if isinstance(st, dict) and (st.get("n") or 0) >= 4:
                st["n"] = st["n"] - 1                 # a median of one company fewer than the layer: "(5 of 6)" in each cell
    pages = [s for s in plan(v) if s.title.startswith("Layers side by side")]
    assert len(pages) == 1, [s.title for s in pages]
    assert not [f for f in deck.probe(pages[0]) if f["kind"] in ("overflow", "rows", "cut")]


def test_a_tag_chip_never_crosses_its_card():
    """Fails before (the owner's live Air conditioners deck p.16: "General background (AI, no dated source)" past its card's right edge
    beside "Tailwind", three columns): a chip that doesn't fit beside another takes the next row, and the gate fails one wider than its card."""
    iw = (deck.CW - 0.6) / 3 - 2 * deck.FLOW_PAD
    tags = [("Tailwind", deck.UP, deck.UP_SOFT), ("General background (AI, no dated source)", deck.MUTED, deck.CHIP)]
    rows = deck.chip_rows(tags, iw)
    assert len(rows) == 2 and all(x + w <= iw + 1e-6 for row in rows for _l, _f, _b, x, w in row)
    assert deck.chip_rows(tags, deck.CW / 2)[0][1][0] == tags[1][0]            # room for both: one row, as before
    item = {"tags": tags, "text": "A claim.", "sub": None}
    assert deck._flow_item_h(item, iw) == pytest.approx(deck._flow_item_h(item, deck.CW / 2) + 0.32)
    s = deck.Slide("Tailwinds and risks", "x")
    s.add("flow", (deck.M, deck.TOP, deck.CW, 4.0), cols=3, items=[item] * 3, size=12, fill=True, spread=True)
    assert not [f for f in deck.empty_flags([s], False) if f["why"].startswith("a tag chip")]
    narrow = deck.Slide("Tailwinds and risks", "x")
    narrow.add("flow", (deck.M, deck.TOP, 4.0, 4.0), cols=2, items=[item] * 2, size=12, fill=True, spread=True)
    assert [f for f in deck.empty_flags([narrow], False) if f["why"] == "a tag chip past its card's edge"]
