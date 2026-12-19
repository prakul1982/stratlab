"""guide168 (the owner's verdict on the live Airlines and travel guide, 11 Dec: "you need to work on them so much"): the guide built around
the theme's industry primer (app/guide_primer.py), with a fake AI answer and no network. The primer's answer is checked (a sentence with a
figure or an advice word left out, a part's steps only when all of them pass), the guide has a money-flow diagram of four actors or more,
each part's own steps where the primer gives them and the kind of business's template only where it doesn't, a layer split by market value
shown as one part, every part's card with what it does and its largest names, every year StratLab stores on the growth page, and every
page passing the gates; the route answers 202 "Preparing the guide" while the primer is being written, then sends the file."""
import copy
import re
import threading

import pytest

from app import deck
from app import guide_deck as G
from app.deckkit import primer as GP          # rm199: moved from app/guide_primer.py
from tests.fake_theme_structures import _theme
from tests.test_guide164 import ADVICE, all_texts, chemicals, nbfc_in, us_retail, view_of
from tests.test_research_api import api  # noqa: F401  (the research API on the fake sources)
from tests.test_theme1 import facts

YEARS = ["Mar 2022", "Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026"]
PARTS = ["Airlines", "Airports", "Online travel agents", "Hotels and resorts"]

# the AI's answer as it might come back: mostly good, with sentences the checks must leave out
FAKE_PRIMER = {
    "money_flow": {
        "actors": [{"name": "Airlines", "role": "Fly passengers and cargo between cities."},
                   {"name": "Passengers", "role": "Pay fares to fly."},
                   {"name": "Online travel agents", "role": "Sell tickets and rooms online."},
                   {"name": "Airports", "role": "Run runways, terminals and shops."},
                   {"name": "Aircraft lessors", "role": "Own the aircraft airlines fly."},
                   {"name": "Fuel suppliers", "role": "Sell jet fuel at airports."},
                   {"name": "Hotels", "role": "Rent rooms to travellers."}],
        "flows": [{"from": "Passengers", "to": "Airlines", "for": "ticket fares"},
                  {"from": "Online travel agents", "to": "Airlines", "for": "fares collected"},
                  {"from": "Airlines", "to": "Online travel agents", "for": "commission"},
                  {"from": "Airlines", "to": "Airports", "for": "landing and parking charges"},
                  {"from": "Airlines", "to": "Aircraft lessors", "for": "lease rent in dollars"},
                  {"from": "Airlines", "to": "Fuel suppliers", "for": "jet fuel"},
                  {"from": "Passengers", "to": "Hotels", "for": "room nights"},
                  {"from": "Airlines", "to": "Airports", "for": "350 parking slots"}]},     # a figure: left out
    "parts": [
        {"part": "Airlines", "what": "Airlines fly passengers and cargo on scheduled routes, selling seats in advance at changing fares.",
         "steps": [{"step": "Sell seats", "line": "Fares rise and fall with demand as the flight date nears."},
                   {"step": "Fill the plane", "line": "The share of seats sold on a flight is its load factor."},
                   {"step": "Add extras", "line": "Bags, seats and meals bring ancillary revenue."},
                   {"step": "Pay the costs", "line": "Fuel, leases, crew and airport charges come first."}]},
        {"part": "Airports", "what": "Airports run runways and terminals, charging airlines set fees and earning from shops and parking.",
         "steps": [{"step": "Charge airlines", "line": "Landing and parking charges are set by the regulator."},
                   {"step": "Serve passengers", "line": "Passengers pay a user fee in their ticket."},
                   {"step": "Lease space", "line": "Shops, lounges and parking add non-aeronautical revenue."}]},
        {"part": "Online travel agents", "what": "Online travel agents sell flights, hotels and holidays on websites and apps.",
         "steps": [{"step": "Draw travellers", "line": "Apps and websites compare fares and rooms."},
                   {"step": "Take bookings", "line": "Each booking passes through the agent's platform."},
                   {"step": "Earn commission", "line": "Airlines and hotels pay a commission on each sale, 7% on average."}]},   # a figure: steps under three
        {"part": "Hotels and resorts", "what": "Hotels rent rooms by the night and sell food, drink and events.",
         "steps": [{"step": "Fill rooms", "line": "Occupancy is the share of rooms sold each night."},
                   {"step": "Set room rates", "line": "Average room rate rises in peak season."},
                   {"step": "Sell food", "line": "Restaurants, bars and banquets add revenue."},
                   {"step": "Manage for owners", "line": "Some chains run hotels others own, for a fee."}]},
        {"part": "Space tourism", "what": "Not a part of this map.", "steps": []}],
    "kpis": [{"name": "Load factor", "means": "The share of an airline's seats that paying passengers fill.",
              "worked_out": "Passenger distance flown divided by seat distance available.", "part": "Airlines", "figure": "plf"},
             {"name": "Yield", "means": "What an airline earns for flying one passenger one kilometre.",
              "worked_out": "Passenger revenue divided by passenger kilometres.", "part": "Airlines", "figure": "yield_km"},
             {"name": "RASK and CASK", "means": "Revenue and cost for each seat kilometre an airline offers.",
              "worked_out": "Revenue or cost divided by available seat kilometres.", "part": "Airlines", "figure": ""},
             {"name": "Occupancy", "means": "The share of a hotel's rooms sold on a night.",
              "worked_out": "Room nights sold divided by room nights available.", "part": "Hotels and resorts", "figure": "room_occ"},
             {"name": "RevPAR", "means": "Room revenue for each room a hotel has, sold or not.",
              "worked_out": "Average room rate times occupancy.", "part": "Hotels and resorts", "figure": "nonsense_id"},
             {"name": "Take rate", "means": "The share of a booking's value an online agent keeps.", "worked_out": "Revenue divided by gross bookings.",
              "part": "Online travel agents", "figure": ""},
             {"name": "Passenger traffic", "means": "Airports handled 400 million passengers.", "worked_out": "", "part": "Airports"}],   # a figure: left out
    "costs": [{"cost": "Fuel", "line": "Jet fuel is usually an airline's largest cost and moves with oil prices."},
              {"cost": "Aircraft leases", "line": "Lease rent is often paid in dollars, so the rupee matters."},
              {"cost": "Airport charges", "line": "Landing, parking and navigation charges paid at every airport."},
              {"cost": "Crew and staff", "line": "Pilots, cabin crew and engineers."},
              {"cost": "Maintenance", "line": "Engines and airframes need checks at set intervals."}],
    "drivers": [{"kind": "demand", "driver": "Travel demand", "line": "Business and holiday travel rise and fall with incomes and confidence."},
                {"kind": "input costs", "driver": "Oil prices", "line": "Jet fuel prices follow crude oil."},
                {"kind": "prices", "driver": "The rupee", "line": "A weaker rupee raises dollar costs such as leases and fuel."},
                {"kind": "seasonality", "driver": "Holiday seasons", "line": "Festivals, summer and year-end holidays fill flights and rooms."},
                {"kind": "regulation", "driver": "Airport charges", "line": "The regulator resets airport charges at set intervals."},
                {"kind": "cycle", "driver": "Capacity cycle", "line": "Airlines add aircraft together, and fares fall when seats outrun demand."},
                {"kind": "demand", "driver": "Stock tips", "line": "Investors should buy travel stocks before the holidays."}],   # advice: left out
    "rules": [{"name": "DGCA", "line": "The Directorate General of Civil Aviation licenses airlines, crew and aircraft and sets safety rules."},
              {"name": "AERA", "line": "The Airports Economic Regulatory Authority sets the charges at major airports."},
              {"name": "Ministry of Civil Aviation", "line": "Sets aviation policy, including the regional connectivity scheme."},
              {"name": "Aircraft Rules, 1937", "line": "Rule 133A of the Aircraft Rules lets the DGCA issue binding civil aviation requirements."}],
    "questions": ["How full are its flights or rooms across the year, and how does that change by season?",
                  "Which of its costs are in dollars, and how much of its revenue is?",
                  "Does it own or lease its aircraft or hotels?",
                  "How much of its revenue comes from extras such as bags, food or shops?",
                  "Which charges are set by a regulator, and when are they reset?",
                  "Is this an undervalued stock to buy now?"],     # advice: left out
    "glossary": [{"term": "Load factor", "means": "The share of seats sold on a flight."},
                 {"term": "Ancillary revenue", "means": "Money from extras such as bags, seats and meals."},
                 {"term": "RevPAR", "means": "Room revenue for each available room."},
                 {"term": "Wet lease", "means": "Renting an aircraft with its crew."}],
}


def airlines_in(with_primer=True):
    """An Indian airlines and travel theme: airlines, airports, online travel agents, and hotels split into two halves by market value
    (as the analysis deck splits them), each company with five years of figures; four tailwinds and four risks, two naming rules."""
    def fact(i, sym, name, ind):
        base = 2000 + i * 150
        f = facts(sym, name, [base, base + 300, base + 650, base + 1000], [14 + i % 3, 15, 16, 17 + i % 2], [base // 14, base // 13, base // 12, base // 11],
                  cap=120000 - i * 7000, pe=25.0 + i, industry=("Consumer Services", ind))
        f["years"] = [{"year": "Mar 2022", "sales": base - 400, "profit": base // 20, "opm": 12, "debt": 100, "cfo": base // 16}] + f["years"]
        return f
    m, f = _theme("Airlines and travel", "IN", [("Airlines", "AL", "Airline", 4, "transport"), ("Airports", "AP", "Airport Services", 3, "services"),
                                               ("Online travel agents", "OT", "Travel Support Services", 3, "platform"),
                                               ("Hotels and resorts (larger)", "HL", "Hotels & Resorts", 3, "services"),
                                               ("Hotels and resorts (smaller)", "HS", "Hotels & Resorts", 3, "services")], fact,
                  summary="Airlines, airports, online travel agents and hotels carry and house India's travellers. Airlines fly passengers, airports "
                          "charge for using runways and terminals, agents book trips online and hotels rent rooms.")
    for x in m["value_chain"]:
        if x["layer"].endswith("(larger)"):
            x.update(scale="larger", sibling="Hotels and resorts (smaller)")
        elif x["layer"].endswith("(smaller)"):
            x.update(scale="smaller", sibling="Hotels and resorts (larger)")
    claim = lambda t, pol="", src=None: {"text": t, "status": "current" if src else "general", "policy": pol, "source": src}      # noqa: E731
    m["tailwinds"] = [claim("More people fly as incomes rise.", src={"headline": "Domestic air traffic rises", "at": "2026-11-20", "outlet": "A daily",
                                                                     "url": "https://example.com/t/1"}),
                      claim("Regional routes open new airports to scheduled flights.", "UDAN regional connectivity scheme"),
                      claim("Online booking reaches smaller towns."), claim("New hotels open in pilgrimage and hill towns.")]
    m["risks"] = [claim("Jet fuel prices swing with crude oil."), claim("A weaker rupee raises dollar lease rent."),
                  claim("Engine shortages ground aircraft.", src={"headline": "Engine checks ground planes", "at": "2026-11-18", "outlet": "A daily",
                                                                  "url": "https://example.com/t/2"}),
                  claim("Airport charges are reset by the regulator.", "AERA tariff orders")]
    v = view_of("IN", m, f)
    # the airlines' stated load factor and yield, and hotels' occupancy, as the companies' own documents state them (sector_ops)
    figs = {f"AL{i}": {"plf": {"v": 84.0 + i, "period": "Sep 2026", "as_of": "Sep 2026"}, "yield_km": {"v": 5.1 + i / 10, "period": "Sep 2026"}} for i in range(4)}
    hfigs = {"HL0": {"room_occ": {"v": 72.0, "period": "Sep 2026"}}, "HS0": {"room_occ": {"v": 66.0, "period": "Sep 2026"}}}
    v.setdefault("sections", {})["ops"] = {"profiles": {
        "airline": {"fit": [{"symbol": s_, "name": s_, "layer": "Airlines"} for s_ in figs], "figs": figs, "held": []},
        "hotel": {"fit": [{"symbol": s_, "name": s_, "layer": "Hotels"} for s_ in hfigs], "figs": hfigs, "held": []}}}
    if with_primer:
        v["primer"] = GP.validate(copy.deepcopy(FAKE_PRIMER), PARTS, GP.figure_ids("IN"))
    return v


FIX = {"airlines": airlines_in, "airlines-no-primer": lambda: airlines_in(False)}


@pytest.fixture(scope="module")
def air():
    v = airlines_in()
    slides, _ = G.guide_plan(v)
    return v, slides


def page(slides, title):
    return next((s for s in slides if s.title.startswith(title)), None)


def test_the_primer_is_checked_figures_and_advice_left_out():
    p = GP.validate(copy.deepcopy(FAKE_PRIMER), PARTS, GP.figure_ids("IN"))
    flat = str(p)
    assert "350" not in flat and "400 million" not in flat and "7% on average" not in flat           # figures never pass
    assert "Investors should" not in flat and "undervalued" not in flat                               # advice never passes
    assert [a["name"] for a in p["money_flow"]["actors"]][:2] == ["Airlines", "Passengers"] and len(p["money_flow"]["actors"]) == 7
    assert all(f["for"] != "350 parking slots" for f in p["money_flow"]["flows"]) and len(p["money_flow"]["flows"]) == 7
    assert p["parts"]["airlines"]["steps"][0] == {"title": "Offer seats", "text": "Fares rise and fall with demand as the flight date nears."}
    assert p["parts"]["hotels and resorts"]["what"] == "Hotels rent rooms by the night and offer food, drink and events."     # a trade said plainly
    # one step had a figure: the two left stand (guide172: two steps or more that pass are the part's own, never the generic template)
    assert [st["title"] for st in p["parts"]["online travel agents"]["steps"]] == ["Draw travellers", "Take bookings"]
    assert "space tourism" not in p["parts"]                          # a part the map doesn't have
    assert [k["name"] for k in p["kpis"]] == ["Load factor", "Yield", "RASK and CASK", "Occupancy", "RevPAR", "Take rate"]
    assert p["kpis"][0]["figure"] == "plf" and p["kpis"][4]["figure"] == ""           # an id StratLab doesn't store is dropped
    assert len(p["drivers"]) == 6 and len(p["questions"]) == 5 and p["dropped"] >= 5
    assert any(r["title"] == "Aircraft Rules, 1937" and "Rule 133A" in r["text"] for r in p["rules"])      # a rule's own number and a year stay
    assert GP.numberless("Under Section 234C of the Income-tax Act, 1961.") and not GP.numberless("Fares rose 12 times.")
    assert not GP.numberless("Fuel is half of the costs.")
    assert GP.validate({"questions": ["Why?"]}, PARTS) is None and GP.validate("nonsense", PARTS) is None
    # every word the primer keeps passes the decks' prose gate and the guide's advice words
    for t in re.findall(r"'([^']{12,})'", flat):
        assert deck.prose_flag(t) is None and not ADVICE.search(t), t


def test_every_page_passes_the_gates_and_shows_what_the_ai_wrote(air):
    v, slides = air
    gate = slides[0].gate
    assert gate["failed"] == [] and gate["passed"] == gate["of"], gate
    assert gate["dropped_n"] == 0 and gate["refit_n"] == 0, gate
    for s in slides:
        assert not deck.probe(s), (s.title, deck.probe(s))
    for t in all_texts(slides):
        assert "…" not in t and (deck.prose_flag(t) is None or t.startswith(G.SHOWS)) and not ADVICE.search(t.replace("shareholders", "")), t
    assert 12 <= len(slides) <= 16, [s.title for s in slides]
    for title in ("How the money flows", "How each part earns", "The industry's own measures", "What moves this industry", "Rules and regulators",
                  "Questions to ask"):
        s = page(slides, title)
        assert s is not None, title
        assert "written by ai from general knowledge" in " ".join(all_texts([s])).lower(), title          # labelled on every page it is on
    pictures = {"steps", "split", "dots", "nodes", "stats", "cards", "columns", "lines", "hbars", "flow", "moneymap", "icons", "lanes",
                "flowmap", "trend"}          # (changed on purpose, guide183: the guide's own money-flow picture and line chart)
    for s in slides[1:]:
        assert any(b["kind"] in pictures | ({"table"} if s.title == "Glossary" else set()) for b in s.blocks), s.title
        assert any(str(p_).startswith(G.SHOWS) for b in s.blocks for p_ in b.get("paras") or []), s.title
        assert not any(b["kind"] in ("waffle", "dots") for b in s.blocks), s.title          # no dot grid where a better picture exists


def test_the_money_flow_page_is_a_diagram_of_the_actors(air):
    v, slides = air
    s = page(slides, "How the money flows")
    # guide183 (changed on purpose, guide183): the guide's own money-flow picture ("flowmap"), every flow an arrow, none in a footnote
    mm = next(b for b in s.blocks if b["kind"] == "flowmap")
    assert len(mm["items"]) >= 4 and mm["items"][0]["title"] == "Airlines"
    labels = {(mm["items"][f["a"]]["title"], mm["items"][f["b"]]["title"], f["text"]) for f in mm["flows"]}
    assert ("Passengers", "Airlines", "Ticket fares") in labels and ("Airlines", "Aircraft lessors", "Lease rent in dollars") in labels
    lay = G.flowmap_geometry(mm, mm["arrow_rows"])
    hub_x = lay["boxes"][0][0]
    assert lay["boxes"][1][0] < hub_x < lay["boxes"][4][0]          # who pays the airlines on the left, whom they pay on the right
    drawn = {(mm["items"][a["of"][0]]["title"], mm["items"][a["of"][1]]["title"], a["label"]) for a in lay["arrows"]}
    assert ("Passengers", "Hotels", "Room nights") in drawn and not lay["also"]          # a payment between two outer actors, drawn too
    assert G.flowmap_problems(lay) == []
    costs = next(b for b in s.blocks if b["kind"] == "icons")
    assert [it["title"] for it in costs["items"]][:2] == ["Fuel", "Aircraft leases"]


def test_each_part_earns_by_its_own_steps_and_the_template_only_where_the_primer_has_none(air):
    v, slides = air
    lanes = [ln for s in slides if s.title.startswith("How each part earns") for b in s.blocks if b["kind"] == "lanes" for ln in b["items"]]
    by = {ln["title"]: [st["title"] for st in ln["steps"]] for ln in lanes}
    assert by["Airlines"] == ["Offer seats", "Fill the plane", "Add extras", "Pay the costs"]
    assert by["Airports"] == ["Charge airlines", "Serve passengers", "Lease space"]
    assert by["Hotels and resorts"][:2] == ["Fill rooms", "Set room rates"]
    # the agents' steps had a figure: guide172, the two left are their lane (two steps or more that pass stand)
    assert by["Online travel agents"] == ["Draw travellers", "Take bookings"]
    texts = " ".join(all_texts(slides))
    assert "Clients sign up for projects" not in texts and "Fees by the hour" not in texts       # no generic service template for an airline
    # with no primer, every lane is the template of its kind
    bare, _ = G.guide_plan(airlines_in(False))
    blanes = [ln for s in bare if s.title.startswith("How each part earns") for b in s.blocks if b["kind"] == "lanes" for ln in b["items"]]
    assert blanes and all(any([st["title"] for st in ln["steps"]] == [t for t, _ in k_[2]] for k_ in G.KINDS.values()) for ln in blanes)
    assert not page(bare, "How the money flows")


def test_size_halves_are_one_part_and_every_part_card_says_what_it_does_and_names_its_largest(air):
    v, slides = air
    names = [x["layer"] for x in G.parts_of(v)]
    assert names == PARTS and not any("(larger)" in n_ or "(smaller)" in n_ for n_ in names)
    hotels = next(x for x in G.parts_of(v) if x["layer"] == "Hotels and resorts")
    assert len(G.confirmed(hotels)) == 6 and len(hotels["_halves"]) == 2
    assert not any("(larger)" in t or "(smaller)" in t for t in all_texts(slides))
    cards = next(b for b in page(slides, "Each part in brief").blocks if b["kind"] == "cards")["items"]
    assert [c["title"] for c in cards] == PARTS
    for c in cards:
        assert len(c["lines"]) == 3 and c["lines"][-1].startswith("Largest: "), c
        assert len(c["lines"][0]) > 30 and not c["lines"][0].startswith(("Revenue", "Largest")), c          # what the part does
        assert re.match(r"\d+ companies", c["lines"][1]), c
    assert cards[0]["lines"][0].startswith("Airlines fly passengers")
    # the parts' size page: a revenue split, the companies of each part, and each part's median net margin
    s = page(slides, "The parts and their size")
    kinds = [b["kind"] for b in s.blocks]
    assert "split" in kinds and kinds.count("hbars") == 2


def test_the_measures_page_shows_definitions_and_stratlab_figures_where_stored(air):
    v, slides = air
    s = page(slides, "The industry's own measures")
    items = next(b for b in s.blocks if b["kind"] == "icons")["items"]
    by = {it["title"]: it for it in items}
    assert by["Load factor"]["sub"].startswith("StratLab: median 85.5% of the 4 companies that state it")        # 84, 85, 86, 87
    assert by["Occupancy"]["sub"].startswith("StratLab: ") and "median" not in by["Occupancy"]["sub"]        # two companies: no median
    assert not by["RASK and CASK"]["sub"].startswith("StratLab")          # not stored: the definition only
    assert "Worked out as" in by["Yield"]["sub"] or by["Yield"]["sub"].startswith("StratLab")


def test_growth_uses_every_year_and_compares_the_parts(air):
    v, slides = air
    s = page(slides, "How the industry has grown")
    col = next(b for b in s.blocks if b["kind"] == "columns")
    assert col["cats"] == YEARS
    hb = next(b for b in s.blocks if b["kind"] == "hbars")
    assert set(hb["cats"]) == set(PARTS) and all(isinstance(x, float) for x in hb["vals"])


def test_moves_rules_questions_and_glossary_carry_the_primer(air):
    v, slides = air
    moves = page(slides, "What moves this industry")
    drivers = next(b for b in moves.blocks if b["kind"] == "icons")["items"]
    assert len(drivers) >= 4 and drivers[0]["title"] == "Travel demand"
    # every tailwind and risk the map names, on a page of their own when they don't all fit under the drivers
    flow = [it for s in slides if s.title in ("What moves this industry", "Tailwinds and risks now") for b in s.blocks if b["kind"] == "flow" for it in b["items"]]
    assert {t[0] for it in flow for t in it["tags"][:1]} == {"Tailwind", "Risk"} and len(flow) == 8
    rules = " ".join(all_texts([page(slides, "Rules and regulators")]))
    assert "DGCA" in rules and "AERA" in rules and "UDAN regional connectivity scheme" in rules
    qs = next(b for b in page(slides, "Questions to ask").blocks if b["kind"] == "icons")["items"]
    assert len(qs) == 5 and all(q["text"].endswith("?") for q in qs)
    gloss = " ".join(all_texts([page(slides, "Glossary")]))
    assert "Ancillary revenue" in gloss and "Wet lease" in gloss


@pytest.mark.parametrize("make", [nbfc_in, chemicals, us_retail, lambda: airlines_in(False)])
def test_without_a_primer_the_guide_still_passes_and_keeps_its_fallbacks(make):
    v = make()
    slides, _ = G.guide_plan(v)
    gate = slides[0].gate
    assert gate["failed"] == [] and gate["passed"] == gate["of"], gate
    for s in slides:
        assert not deck.probe(s), (s.title, deck.probe(s))
    cards = next(b for b in page(slides, "Each part in brief").blocks if b["kind"] == "cards")["items"]
    assert all(c["lines"][-1].startswith("Largest: ") and len(c["lines"]) == 3 for c in cards)
    assert page(slides, "Questions to ask") is not None


def test_the_guide_version_is_bumped():
    assert G.GUIDE_VERSION >= 3 and GP.PRIMER_VERSION >= 1


def test_the_guide_route_says_preparing_while_the_primer_is_written_then_sends_it(api, monkeypatch):
    from app import computed
    from app import main as _main
    from app.intel import routes
    from app.intel import theme_routes
    _main.app.dependency_overrides[_main.current_profile] = lambda: {"id": "u1", "_plan": "basic", "plan": "basic"}
    monkeypatch.setattr(routes, "public_facts", lambda region, sym: None)
    monkeypatch.setattr(theme_routes, "PRIMER_WAIT", 0.05)
    from tests.engine_standin import engine_files
    engine_files(monkeypatch)                  # (changed on purpose, rm199: the guide is the engine's; its file stood in here)
    for k_ in [k_ for k_ in theme_routes._jobs if k_[0] == "primer"]:          # a primer job another test left (failed, so not asked again)
        del theme_routes._jobs[k_]
    release, asked = threading.Event(), []

    def slow_write(region, theme, m, ask):
        asked.append(theme)
        release.wait(5)
        names = GP.part_names(m)
        raw = copy.deepcopy(FAKE_PRIMER)
        raw["parts"] = [{"part": names[0], "what": "These companies run data centre buildings for clients.",
                         "steps": [{"step": "Build halls", "line": "Builds halls with power and cooling."},
                                   {"step": "Lease racks", "line": "Clients rent racks and power each month."},
                                   {"step": "Add services", "line": "Connections and support add fees."}]}]
        got = GP.validate(raw, names, GP.figure_ids(region))
        computed.put(GP.KIND, GP.primer_key(region, theme, m), {"primer": got, "at": 0}, label="test")
        return got
    monkeypatch.setattr(GP, "write", slow_write)
    try:
        r = api.get("/research/theme-dive/guide?q=AI%20data%20centers&region=US&format=pdf")
        assert r.status_code == 202 and r.json()["preparing"] and "Preparing the guide" in r.json()["message"]
        assert api.usage.count("deck") == 0                       # nothing counted while it is being written
        again = api.get("/research/theme-dive/guide?q=AI%20data%20centers&region=US&format=pdf")
        assert again.status_code == 202 and len(asked) == 1       # one primer asked for, however often the page asks
        release.set()
        for _ in range(100):
            j = next((x for k_, x in theme_routes._jobs.items() if k_[0] == "primer"), None)
            if j and j["state"] != "running":
                break
            threading.Event().wait(0.05)
        done = api.get("/research/theme-dive/guide?q=AI%20data%20centers&region=US&format=pdf")
        assert done.status_code == 200 and done.content[:5] == b"%PDF-" and api.usage.count("deck") == 1
        assert len(asked) == 1
    finally:
        release.set()
        theme_routes.DECK_CACHE._d.clear()
        for k_ in [k_ for k_ in theme_routes._jobs if k_[0] == "primer"]:
            del theme_routes._jobs[k_]
