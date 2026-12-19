"""guide183: the review of the 11 Dec industry guides (rand3), each fix as a rule, with fake views and no network.

1. "How the money flows": every flow the primer gives is an arrow (Patients paying Chemists, Vehicle buyers paying Dealers and their
   financiers, Consumers paying Retailers), each payer left of whom it pays, nothing drawn over anything else; a flow no layout can draw is
   said under the picture, the fewest that way.
2. "The numbers that matter": the main business is the one with the most revenue (not the most companies), and its ratios are the theme's
   own medians, the analysis deck's figures, when it holds most of the theme's revenue.
3. One count of parts on every page: beyond eight, the smallest are one "Other parts".
4. The tailwinds and risks are the analysis deck's: every one when each list is four or fewer, else as many risks as tailwinds.
5. Plural theme names agree: "Private banks have", "Hospitals have".
6. The margins chart's labels never print over its years.
7. A page with no chart says so, its tiles at the top.
8. A rule that has ended is not named: the primer is asked for rules in force on its day, a rule it says has ended is left out."""
import copy
import datetime as dt
import re

import pytest

from app import deck
from app import guide_deck as G
from app.deckkit import primer as GP          # rm199: moved from app/guide_primer.py
from tests.fake_theme_structures import _theme
from tests.test_guide164 import all_texts, view_of
from tests.test_guide168 import FAKE_PRIMER, airlines_in, page
from tests.test_theme1 import facts

A = lambda n, r="": {"name": n, "role": r}      # noqa: E731
FLOWS = {
    "pharma": ([A("Pharma companies", "Make and offer medicines."), A("Chemists and stockists", "Stock and hand out medicines."),
                A("Export buyers", "Purchase generic medicines abroad."), A("Innovator companies", "Hire makers for development."),
                A("Patients", "Pay for medicines."), A("Input suppliers", "Supply chemicals and ingredients."), A("Government", "Taxes and tenders.")],
               [("Chemists and stockists", "Pharma companies", "Medicine stock"), ("Export buyers", "Pharma companies", "Generic medicines"),
                ("Innovator companies", "Pharma companies", "Development and manufacturing"), ("Pharma companies", "Input suppliers", "Raw materials"),
                ("Pharma companies", "Government", "Taxes and fees"), ("Government", "Pharma companies", "Public tenders"),
                ("Patients", "Chemists and stockists", "Branded medicines")], "Patients"),
    "auto": ([A("Automotive companies", "Design, make and offer vehicles."), A("Dealers", "Offer vehicles to buyers."), A("Vehicle buyers", "Pay for vehicles."),
              A("Vehicle financiers", "Lend to buyers."), A("Component makers", "Make parts."), A("Raw material suppliers", "Provide steel and rubber.")],
             [("Dealers", "Automotive companies", "Vehicles bought for resale"), ("Automotive companies", "Component makers", "Parts and systems"),
              ("Automotive companies", "Raw material suppliers", "Steel, rubber, metals"), ("Vehicle buyers", "Dealers", "Vehicle purchase price"),
              ("Vehicle financiers", "Dealers", "Loan-funded vehicle payment"), ("Vehicle buyers", "Vehicle financiers", "Loan instalments and interest")],
             "Vehicle buyers"),
    "fmcg": ([A("FMCG companies", "Make and offer daily goods."), A("Distributors", "Carry goods to shops."), A("Retailers", "Offer goods to shoppers."),
              A("Consumers", "Purchase daily goods."), A("Raw material suppliers", "Supply oils and packaging."), A("Media and advertisers", "Carry ads.")],
             [("Distributors", "FMCG companies", "Goods for resale"), ("Retailers", "Distributors", "Goods for shelves"), ("Consumers", "Retailers", "Product purchases"),
              ("FMCG companies", "Raw material suppliers", "Raw materials and packs"), ("FMCG companies", "Media and advertisers", "Advertising"),
              ("Retailers", "FMCG companies", "Direct supplies to chains")], "Consumers"),
    "hospital": ([A("Hospital chains", "Run hospitals."), A("Patients", "Pay for care."), A("Health insurers", "Pay claims."), A("Government schemes", "Pay for care."),
                  A("Doctors", "Treat patients."), A("Medical suppliers", "Supply drugs and devices.")],
                 [("Patients", "Hospital chains", "Bills paid directly"), ("Health insurers", "Hospital chains", "Cashless claims"), ("Patients", "Health insurers", "Premiums"),
                  ("Government schemes", "Hospital chains", "Package rates"), ("Hospital chains", "Doctors", "Fees and salaries"),
                  ("Hospital chains", "Medical suppliers", "Drugs and devices")], "Patients"),
    "bank": ([A("Private banks", "Take deposits and lend."), A("Borrowers", "Take loans."), A("Depositors", "Keep money with banks."), A("RBI", "Regulates banks."),
              A("Employees and vendors", "Run the network.")],
             [("Borrowers", "Private banks", "Interest on loans"), ("Private banks", "Depositors", "Interest on deposits"), ("Borrowers", "Private banks", "Fees and card charges"),
              ("Private banks", "Employees and vendors", "Salaries and services"), ("Private banks", "RBI", "Cash reserve kept"), ("Depositors", "Private banks", "Deposits")],
             "Borrowers"),
}


def with_flows(actors, flows):
    v = airlines_in()
    raw = {"money_flow": {"actors": actors, "flows": [{"from": a, "to": b, "for": t} for a, b, t in flows]},
           "kpis": [{"name": "Load factor", "means": "The share of seats filled."}]}
    v["primer"]["money_flow"] = GP.validate(raw, [], ())["money_flow"]
    return v


def flow_page(v):
    slides, _ = G.guide_plan(v)
    s = page(slides, "How the money flows")
    return slides, s, next(b for b in s.blocks if b["kind"] == "flowmap")


# ---------- 1. every flow an arrow ----------
@pytest.mark.parametrize("name", list(FLOWS))
def test_every_flow_is_an_arrow_each_payer_left_of_whom_it_pays(name):
    actors, flows, payer = FLOWS[name]
    slides, s, b = flow_page(with_flows(actors, flows))
    assert slides[0].gate["failed"] == [], slides[0].gate
    assert not deck.probe(s), deck.probe(s)
    lay = G.flowmap_geometry(b, b["arrow_rows"])
    assert G.flowmap_problems(lay) == [] and lay["also"] == [] and b["also"] == []
    title = {i: it["title"] for i, it in enumerate(b["items"])}
    drawn = {(title[a["of"][0]], title[a["of"][1]]): a for a in lay["arrows"]}
    for frm, to, what in flows:                     # every flow, payer to payee, with what it is for
        a = drawn[(frm, to)]
        assert what.lower() in a["label"].lower(), (frm, to, a["label"])
        fx, tx = lay["boxes"][next(i for i in title if title[i] == frm)][0], lay["boxes"][next(i for i in title if title[i] == to)][0]
        assert (a["to"][0] > a["from"][0]) == (tx > fx)          # the arrow points at whom it pays
    pi = next(i for i in title if title[i] == payer)            # the final payer has its arrows, and stands left of whom it pays
    mine = [a for a in lay["arrows"] if a["of"][0] == pi]
    assert mine and all(lay["boxes"][pi][0] < lay["boxes"][a["of"][1]][0] for a in mine)
    assert all(abs(a["from"][1] - a["to"][1]) < 1e-9 for a in lay["arrows"])      # every arrow level
    texts = " ".join(all_texts([s]))
    assert "Also, from" not in texts


def test_two_flows_the_same_way_are_one_arrow_and_both_are_said():
    actors, flows, _ = FLOWS["bank"]
    _, _, b = flow_page(with_flows(actors, flows))
    lay = G.flowmap_geometry(b, b["arrow_rows"])
    one = [a for a in lay["arrows"] if b["items"][a["of"][0]]["title"] == "Borrowers"]
    assert len(one) == 1 and one[0]["label"] == "Interest on loans; fees and card charges"


def test_a_flow_no_layout_can_draw_is_said_under_the_picture_the_fewest():
    actors = [A("Hub co"), A("Payer one"), A("Payer two"), A("Middle one"), A("Middle two"), A("Supplier"), A("Tax office")]
    flows = [("Payer one", "Middle one", "Fees"), ("Payer one", "Middle two", "Fees"), ("Payer two", "Middle one", "Fees"), ("Payer two", "Middle two", "Fees"),
             ("Middle one", "Hub co", "Goods"), ("Middle two", "Hub co", "Goods"), ("Hub co", "Supplier", "Inputs"), ("Hub co", "Tax office", "Taxes")]
    slides, s, b = flow_page(with_flows(actors, flows))
    assert slides[0].gate["failed"] == [] and not deck.probe(s)
    assert len(b["also"]) == 1 and len(b["flows"]) == len(flows) - 1          # one flow said in words, every other drawn
    assert all(t.startswith("Also, from Payer") for t in b["also"])        # a flow between two outer actors, never one of the centre's


def test_the_centre_in_the_headline_keeps_its_capitals():
    actors, flows, _ = FLOWS["fmcg"]
    _, s, _ = flow_page(with_flows(actors, flows))
    assert s.subtitle.endswith("with FMCG companies in the middle")
    assert G._low("IT services firms") == "IT services firms" and G._low("Pharma companies") == "pharma companies"


# ---------- 2. the main business by revenue, the analysis deck's figures ----------
def utilities_in():
    """Power producers and distributors with most of the revenue and wide margins, beside more cable makers with little revenue and thin
    margins (the live Power guide: the makers outnumber the utilities)."""
    def fact(i, sym, name, ind):
        big = sym.startswith(("PG", "PD"))
        base = 20000 + i * 900 if big else 600 + i * 20
        mg = [30, 31, 32, 33] if big else [11, 12, 12, 13]
        return facts(sym, name, [base, base + 1000, base + 2000, base + 3000] if big else [base, base + 40, base + 80, base + 120], mg,
                     [base // 8, base // 8, base // 7, base // 7] if big else [base // 20] * 4, cap=200000 - i * 5000, pe=(14.0 + i) if big else (30.0 + i),
                     industry=("Utilities", ind))
    m, f = _theme("Utilities", "IN", [("Power generation", "PG", "Power Generation", 4, "generation"),
                                      ("Power distribution", "PD", "Power Distribution", 3, "utility"),
                                      ("Cable and wire makers", "CB", "Cables - Electricals", 8, "making")], fact,
                  summary="Utilities produce and carry power to homes and businesses; cable makers supply them.")
    return view_of("IN", m, f)


def ratio_tile(slides, label):
    s = page(slides, "The numbers that matter here")
    return next(b["items"][0] for b in s.blocks if b["kind"] == "stats" and b["items"][0][0] == label)


def test_the_main_business_is_the_one_with_the_most_revenue_and_its_ratios_are_the_decks():
    v = utilities_in()
    slides, _ = G.guide_plan(v)
    assert slides[0].gate["failed"] == []
    s = page(slides, "The numbers that matter here")
    assert "utilities and power companies" in s.subtitle and "manufacturers" not in s.subtitle, s.subtitle
    sec = v["sections"]
    same = lambda text: {text, deck.whole_figures(text)}      # noqa: E731  (a whole figure printed whole, as the deck prints it)
    assert ratio_tile(slides, "EBITDA margin")[1] in same(deck._pc(sec["medians"]["ebitda"]["median"]))          # the analysis deck's theme median
    assert ratio_tile(slides, "EBITDA margin")[2] == f"Median of {sec['medians']['ebitda']['n']} companies"
    assert ratio_tile(slides, "P/E")[1] in same(deck._times(sec["valuation"]["pe"]["median"]))
    # the cable makers' own medians (the old reading) are not what the page shows
    cables = next(x for x in G.parts_of(v) if x["layer"] == "Cable and wire makers")
    assert ratio_tile(slides, "EBITDA margin")[1] not in same(deck._pc(G.ratio_value(v, "ebitda", [cables], False)["median"]))


def test_a_main_business_with_less_than_most_revenue_reads_its_own_parts():
    v = airlines_in()
    slides, _ = G.guide_plan(v)
    parts = G.parts_of(v)
    kind, k_parts, every = G.main_business(v, parts, G.kinds_of(v, parts))
    top = max(parts, key=lambda x: x.get("_rev") or 0)
    assert not every and [x["layer"] for x in k_parts] == [top["layer"]] == ["Hotels and resorts"]
    s = page(slides, "The numbers that matter here")
    assert "the main kind of business here by revenue" in s.subtitle and "of the companies of Hotels and resorts" in s.subtitle
    st = G.ratio_value(v, "ebitda", k_parts, False)
    assert ratio_tile(slides, "EBITDA margin")[1] in {deck._pc(st["median"]), deck.whole_figures(deck._pc(st["median"]))} and st["n"] >= deck.MIN_BASE
    for s_ in (s,):            # never a median of fewer than the deck's minimum
        for b in s_.blocks:
            if b["kind"] == "stats":
                m = re.match(r"Median of (\d+)", str(b["items"][0][2]))
                assert not m or int(m.group(1)) >= deck.MIN_BASE


# ---------- 3. one count of parts ----------
def nine_parts():
    names = [("Consulting", "CS"), ("Outsourcing", "OS"), ("Engineering services", "ES"), ("Cloud services", "CL"), ("Data analytics", "DA"),
             ("Cyber security", "CY"), ("Digital agencies", "DG"), ("Healthcare outsourcing", "HC"), ("Makers of their own products", "MP")]

    def fact(i, sym, name, ind):
        base = 4000 - i * 100
        return facts(sym, name, [base, base + 100, base + 200, base + 300], [18, 19, 20, 21], [base // 10] * 4, cap=90000 - i * 2000, pe=25.0,
                     industry=("Information Technology", ind))
    m, f = _theme("IT services", "IN", [(n_, p_, "IT Enabled Services", 2 if p_ == "MP" else 3, "services") for n_, p_ in names], fact)
    return view_of("IN", m, f), [n_ for n_, _ in names]


def test_beyond_eight_parts_the_smallest_are_one_part_and_every_page_counts_the_same():
    v, names = nine_parts()
    parts = G.parts_of(v)
    assert len(parts) == G.PARTS_MAX and parts[-1]["layer"] == G.OTHER_PARTS
    assert "Makers of their own products" in parts[-1]["_folded"]
    slides, _ = G.guide_plan(v)
    assert slides[0].gate["failed"] == []
    p2 = page(slides, "What this industry is")
    assert f"in {G.PARTS_MAX} parts of their value chain" in p2.subtitle, p2.subtitle
    chain = next(b for b in p2.blocks if b["kind"] == "nodes")["items"]
    assert len(chain) == G.PARTS_MAX and chain[-1]["title"] == G.OTHER_PARTS
    cards = [c["title"] for s in slides if s.title.startswith("Each part in brief") for b in s.blocks if b["kind"] == "cards" for c in b["items"]]
    assert cards == [x["layer"] for x in parts]
    briefs = [s for s in slides if s.title.startswith("Each part in brief")]
    assert all(s.subtitle.startswith(f"{G.PARTS_MAX} parts") for s in briefs)
    sizes = next(b for b in page(slides, "The parts and their size").blocks if b["kind"] == "hbars")
    assert len(sizes["cats"]) == G.PARTS_MAX
    # every company of the map is in one of the parts shown
    assert sum(len(G.confirmed(x)) for x in parts) == sum(len(G.confirmed(x)) for x in v["layers"])


# ---------- 4. the analysis deck's tailwinds and risks ----------
def test_the_tailwinds_and_risks_shown_balanced_or_all():
    c = lambda t, src=False: {"text": t, "status": "current" if src else "general", "source": {"headline": t} if src else None}      # noqa: E731
    tw, rk = [c(f"T{i}") for i in range(3)], [c(f"R{i}") for i in range(4)]
    assert [len(x) for x in G.claims_shown(tw, rk)] == [3, 4]                     # four or fewer each: every one
    six = [c(f"T{i}", src=i == 5) for i in range(6)]
    a, b = G.claims_shown(six, rk[:2])
    assert len(a) == len(b) == 2 and a[0]["text"] == "T5"                        # else as many risks as tailwinds, a dated one first
    assert [len(x) for x in G.claims_shown(six, [c(f"R{i}") for i in range(5)])] == [4, 4]
    assert [len(x) for x in G.claims_shown(six, [])] == [4, 0]


def test_the_guide_shows_the_same_tailwinds_and_risks_as_the_analysis_deck():
    v = airlines_in()
    long_ = ("Hospitals in smaller cities are opening more beds as insurance cover spreads, and state health schemes pay for more of the "
             "procedures they offer, which draws patients who once travelled to the metros for the same care.")
    v["tailwinds"] = v["tailwinds"][:2] + [{"text": long_, "status": "general", "policy": "", "source": None}]
    slides, _ = G.guide_plan(v)
    assert slides[0].gate["failed"] == []
    shown = [it["text"] for s in slides for b in s.blocks if b["kind"] == "flow" and s.title.startswith(("What moves", "Tailwinds")) for it in b["items"]]
    dslides, _ = deck.theme_plan(copy.deepcopy(v))
    dk = next(s for s in dslides if s.title == "Tailwinds and risks")
    dtexts = [it["text"] for b in dk.blocks if b["kind"] == "flow" for it in b["items"]]
    assert sorted(shown) == sorted(dtexts) and len(shown) == 3 + 4 and long_ in shown
    head = next(s.subtitle for s in slides if s.title.startswith(("What moves", "Tailwinds")) and "tailwind" in (s.subtitle or ""))
    assert head.startswith("3 tailwinds and 4 risks")


# ---------- 5. plural theme names ----------
def test_plural_theme_names_agree():
    for name, plural in (("Private banks", True), ("Hospitals", True), ("Textiles", True), ("NBFCs", True), ("Utilities (Indian power, gas)", True),
                         ("Airlines and travel", False), ("Telecom", False), ("FMCG", False), ("Electronics", False), ("Logistics", False)):
        assert G.plural_name(name) is plural, name
    v = airlines_in()
    v["sector"] = "Hospitals"
    p2 = page(G.guide_plan(v)[0], "What this industry is")
    assert p2.subtitle.startswith("Hospitals have 16 listed companies in 4 parts of their value chain"), p2.subtitle
    p2 = page(G.guide_plan(airlines_in())[0], "What this industry is")
    assert p2.subtitle.startswith("Airlines and travel has 16 listed companies in 4 parts of its value chain"), p2.subtitle


# ---------- 6. the margins chart ----------
def test_the_margins_labels_never_print_over_the_years():
    v = airlines_in()
    mg = v["sections"]["margins"]
    mg["ebitda"], mg["net"] = [43.7, 44.9, 45.0, 43.3, 47.9], [-14.5, -14.1, -12.2, -0.5, 16.3]       # the live Telecom guide's
    slides, _ = G.guide_plan(v)
    s = page(slides, "How the industry has grown")
    assert not any(b["kind"] == "lines" for b in s.blocks)
    b = next(b for b in s.blocks if b["kind"] == "trend")
    lay = G.trend_layout(b)
    assert G.trend_problems(lay) == [] and not deck.probe(s)
    px, py, pw, ph = lay["plot"]
    assert lay["cat_y"] >= py + ph                                               # the years under the plot, never at zero
    for text, (lx, ly, lw, lh), _c in lay["labels"]:
        assert ly + lh <= lay["cat_y"] and ly >= py, text
    assert {t for t, *_ in lay["labels"]} >= {"−14.5%", "−14.1%", "−12.2%", "43.7%", "16.3%"}
    assert [c for c, _x in lay["cats"]] == ["Mar 2022", "Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026"]


# ---------- 7. a page with no chart says what it holds ----------
def test_a_page_of_tiles_says_so_and_has_them_at_its_top():
    v = airlines_in()
    for x in v["layers"]:
        for c in x["companies"]:
            c["years"] = (c.get("years") or [])[-1:]
    v["sections"]["margins"] = {}
    slides, _ = G.guide_plan(v)
    s = page(slides, "How the industry has grown")
    assert not any(b["kind"] in ("columns", "lines", "trend", "hbars") for b in s.blocks)
    shows = next(p for b in s.blocks for p in b.get("paras") or [] if p.startswith(G.SHOWS))
    assert "over every year" not in shows and "margins" not in shows
    tiles = next(b for b in s.blocks if b["kind"] == "stats")
    assert abs(tiles["box"][1] - G.Y0) < 1e-9 and len(tiles["items"]) == 4
    assert any("No chart of every year here" in p for b in s.blocks for p in b.get("paras") or [])
    assert slides[0].gate["failed"] == []


# ---------- 8. no rule that has ended ----------
def test_the_primer_asks_for_rules_in_force_and_leaves_out_one_that_has_ended():
    day = dt.date(2026, 12, 11)
    prompt = GP.system_prompt("IN", day)
    assert "TODAY: 11 December 2026" in prompt and "in force on" in prompt and '"in_force"' in prompt
    raw = copy.deepcopy(FAKE_PRIMER)
    raw["rules"] += [{"name": "FAME scheme", "line": "Supports the purchase and making of electric vehicles.", "in_force": "ended"},
                     {"name": "FAME II", "line": "Subsidies for electric vehicles under the scheme (2019-2024).", "in_force": "yes"},
                     {"name": "Old aviation policy", "line": "It was replaced by the national civil aviation policy."}]
    p = GP.validate(raw, ["Airlines"], GP.figure_ids("IN"), today=day)
    titles = [r["title"] for r in p["rules"]]
    assert "DGCA" in titles and not {"FAME scheme", "FAME II", "Old aviation policy"} & set(titles)
    assert p["as_of"] == "2026-12-11"
    assert GP.rule_ended("Scheme ran till March 2024.", day) and not GP.rule_ended("Electricity Act, 2003: sets the frame.", day)
    assert not GP.rule_ended("Tariffs for 2025-26.", day)


def test_the_guide_leaves_out_a_kept_rule_that_has_ended_and_marks_the_rest_general_background():
    v = airlines_in()
    v["primer"]["rules"] = v["primer"]["rules"] + [{"title": "FAME scheme", "text": "The FAME scheme was replaced by PM E-DRIVE."}]
    v["primer"]["as_of"] = "2026-12-11"
    slides, _ = G.guide_plan(v, now=dt.datetime(2026, 12, 11, tzinfo=dt.timezone.utc))
    s = page(slides, "Rules and regulators")
    items = [it for b in s.blocks if b["kind"] == "flow" for it in b["items"]]
    assert not any("FAME" in it["text"] for it in items) and any("DGCA" in it["text"] for it in items)
    assert all(any(t[0].startswith(("General background", "Dated source")) for t in it["tags"]) for it in items)
    note = " ".join(p for b in s.blocks for p in b.get("paras") or [])
    assert "general background written by AI from general knowledge, asked for those in force on 11 Dec 2026" in note
