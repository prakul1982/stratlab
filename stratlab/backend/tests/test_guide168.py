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

from app.deckkit import primer as GP          # rm199: moved from app/guide_primer.py
from tests.fake_theme_structures import _theme
from tests.test_guide164 import ADVICE
from tests.test_research_api import api  # noqa: F401  (the research API on the fake sources)
from tests.test_theme1 import facts
from app.deckkit import text as deckkit_text  # noqa: E402  (rm199: moved out of the v1 deck modules)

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
        assert deckkit_text.prose_flag(t) is None and not ADVICE.search(t), t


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
