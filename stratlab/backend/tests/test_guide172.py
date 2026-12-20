"""guide172: two gaps on the live Release 148 industry guides, reproduced on the live views (tests/fixtures/guide172: the Airlines and
travel and the NBFC themes' deck views as theme_routes.deck_view made them on 11 Dec, stripped to what guide_deck reads).

1. "How each part earns": the live Airlines guide's "Hotels and resorts" (a layer split by market value into "(larger)"/"(smaller)") and
   the NBFC guide's "Vehicle finance and small lending NBFCs" were given no steps by the primer (guide_primer.validate kept a part's steps
   only when three passed, a step's name only up to three words, its line only up to 100 characters; a too-long line was left out without a
   word), so the guide stood the generic "Service providers" template in ("Clients sign up for projects ... Fees by the hour"). Now two
   passing steps stand, the parts left with none are asked about once more alone (one more AI call a map, kept with the primer), a part
   still without steps shows its own "In short" line, and a hotel, an airline or an airport is never the service providers' template.
2. "Each part in brief": "Largest:" was missing on three of five cards (on all seven on the NBFC guide): the cards didn't fit their boxes
   and the layout gate dropped each card's last line, its names. And InterGlobe Aviation, the largest airline, was not named: its market
   value is held out of the theme's totals (cap_excluded), so it sorted last. Now every card shows whole on as many pages as it takes, with
   its two or three largest companies, one with no market value placed by its revenue."""
import copy
import gzip
import json
import pathlib
import re

import pytest

from app import computed
from app.deckkit import primer as GP          # rm199: moved from app/guide_primer.py
from tests.test_guide164 import ADVICE
from app.deckkit import mark as deckkit_mark  # noqa: E402  (rm199: moved out of the v1 deck modules)
from app.deckkit import text as deckkit_text  # noqa: E402  (rm199: moved out of the v1 deck modules)

FIX = pathlib.Path(__file__).parent / "fixtures" / "guide172"
SERVICE_TEMPLATE = ("Clients sign up for projects", "Fees by the hour", "Service providers")


def view(name: str) -> dict:
    return json.loads(gzip.open(FIX / f"{name}_view.json.gz", "rt", encoding="utf-8").read())


def map_of(v: dict) -> dict:
    """The theme's map as the primer is asked from it (guide_primer.ask_text, part_names)."""
    return {"sector": v["sector"], "summary": v["summary"], "value_chain": v["_map_value_chain"], "generated_at": v["_map_generated_at"]}


AIR_FIRST = {          # the AI's first answer: the hotels' steps mostly left out by the checks, the tour operators not answered at all
    "parts": [
        {"part": "Airlines and air charter operators", "what": "They fly passengers and cargo on scheduled routes and charter flights.",
         "steps": [{"step": "Sell seats", "line": "Fares rise and fall as the flight date nears."},
                   {"step": "Fill the plane", "line": "The share of seats sold on a flight is its load factor."},
                   {"step": "Add extras", "line": "Bags, seats and meals bring ancillary revenue."},
                   {"step": "Pay the costs", "line": "Fuel, leases, crew and airport charges come first."}]},
        {"part": "Airport operators and conglomerates", "what": "They build and run airports under long concessions.",
         "steps": [{"step": "Charge airlines", "line": "Landing and parking charges are set by the regulator."},
                   {"step": "Serve passengers", "line": "Passengers pay a user fee in their ticket."},
                   {"step": "Lease space", "line": "Shops, lounges and parking add non-aeronautical revenue."}]},
        {"part": "Online travel booking and ticketing platforms", "what": "They sell flights, hotels and holidays online.",
         "steps": [{"step": "Draw travellers", "line": "Apps and websites compare fares and rooms."},
                   {"step": "Take bookings", "line": "Each booking passes through the platform."},
                   {"step": "Earn commission", "line": "Airlines and hotels pay a commission on each sale."}]},
        {"part": "Hotels and resorts", "what": "They own or manage hotels and earn from rooms, food, events and management fees.",
         "steps": [{"step": "Fill the rooms", "line": "Guests book rooms directly, through travel sites or through agents."},
                   {"step": "Host weddings and events", "line": "Banquets, weddings and conferences add revenue beyond rooms."},   # four words: left out before
                   {"step": "Price by season", "line": "Hotels target business guests on weekdays and leisure guests at weekends."},   # an advice word
                   {"step": "Manage for owners", "line": "Chains hold management contracts and earn fees from hotels other companies own."}]}],   # an advice word
    "kpis": [{"name": "Load factor", "means": "The share of an airline's seats that paying passengers fill.", "worked_out": "Seats sold over seats flown.",
              "part": "Airlines and air charter operators", "figure": "plf"}],
}
AIR_AGAIN = {          # the second answer, for the parts left with no steps: the tour operators' steps (and an airline's, not asked: ignored)
    "parts": [
        {"part": "Tour operators and holiday packagers", "what": "They bundle flights, stays and local services into packages.",
         "steps": [{"step": "Design packages", "line": "Combine flights, hotels, transfers and sightseeing into set trips."},
                   {"step": "Contract in bulk", "line": "Book hotel rooms and seats ahead at lower rates."},
                   {"step": "Offer trips", "line": "Through branches, agents and websites to families and groups."},
                   {"step": "Run the tour", "line": "Guides, visas and forex, earning a margin on the whole bundle."}]},
        {"part": "Airlines and air charter operators", "what": "Not asked.", "steps": [{"step": "X", "line": "Y."}, {"step": "Z", "line": "W."}]}],
}


@pytest.fixture
def store(monkeypatch):
    """The shared store as a dict (computed.get / put), so the primer kept by write() is read back by stored()."""
    kept: dict = {}
    monkeypatch.setattr(computed, "put", lambda kind, key, value, **kw: kept.__setitem__((kind, json.dumps(key, default=str)), value) or {})
    monkeypatch.setattr(computed, "get", lambda kind, key, **kw: ({"value": kept[(kind, json.dumps(key, default=str))]}
                                                                    if (kind, json.dumps(key, default=str)) in kept else None))
    return kept


def asker(*answers):
    calls = []

    def ask(system, text):
        calls.append((system, text))
        return copy.deepcopy(answers[min(len(calls), len(answers)) - 1])
    return ask, calls


def lanes_of(slides):
    return {ln["title"]: ln for s in slides if s.title.startswith("How each part earns") for b in s.blocks if b["kind"] == "lanes"
            for ln in b["items"]}


def brief_of(slides):
    return [it for s in slides if s.title.startswith("Each part in brief") for b in s.blocks if b["kind"] == "cards" for it in b["items"]]


# guide201: the explainer's lists of an answer that has them all (what it makes, its buyers, how it is made, its types, ten words, questions)
EXPLAINED = {
    "makes": [{"product": "Air travel", "icon": "plane", "line": "Seats on flights between cities."},
              {"product": "Hotel stays", "icon": "bed", "line": "Rooms for travellers and guests."}],
    "buyers": [{"who": "Travellers", "icon": "person", "line": "People who travel for work or holidays."},
               {"who": "Companies", "icon": "building", "line": "Firms that send staff on trips."}],
    "making": [{"step": "Lease aircraft", "icon": "plane", "line": "Airlines lease planes from lessors."},
               {"step": "Plan routes", "icon": "globe", "line": "They choose the cities to fly between."},
               {"step": "Offer seats", "icon": "card", "line": "Travellers book seats online and through agents."},
               {"step": "Fly passengers", "icon": "plane", "line": "Crews fly the planes on the schedule."}],
    "types": [{"name": "Full-service airlines", "icon": "plane", "line": "Meals and lounges are part of the fare."},
              {"name": "Low-cost airlines", "icon": "tag", "line": "A low fare, with extras charged on their own."}],
    "glossary": [{"term": w, "icon": "book", "means": f"An industry word for {w.lower()}."} for w in
                 ("Load factor", "Yield", "Occupancy", "Room rate", "Slot", "Lessor", "Sector", "Codeshare", "Hub", "Fare class")],
    "questions": [{"question": q, "good": "A steady answer over the years.", "figure": ""} for q in
                  ("How full are its flights?", "What does it earn per seat?", "How many planes does it lease?")],
}
AIR_FIRST_EXPLAINED = {}            # the first answer, checked: AIR_FIRST holds none of the explainer


def test_the_primer_gives_every_part_steps_asking_once_more_for_the_parts_it_missed(store):
    v = view("air")
    m = map_of(v)
    names = GP.part_names(m)
    assert "Hotels and resorts" in names and not any("(larger)" in n_ or "(smaller)" in n_ for n_ in names)
    assert "Other airlines and travel companies" not in names          # the leftover group is not a part the primer is asked about
    ask, calls = asker(AIR_FIRST, AIR_AGAIN)
    p = GP.write("IN", "Airlines and travel", m, ask)
    # the hotels: two of four steps pass (a four-word name now passes; "target" and "hold" never do), and two steps stand
    assert [st["title"] for st in p["parts"]["hotels and resorts"]["steps"]] == ["Fill the rooms", "Host weddings and events"]
    # the tour operators, skipped by the first answer, asked about once more, alone, and their steps kept
    assert len(calls) == 2
    assert "Tour operators and holiday packagers" in calls[1][1] and "Airlines and air charter operators" not in calls[1][1]
    assert '"parts"' in calls[1][0] and '"money_flow"' not in calls[1][0]
    assert [st["title"] for st in p["parts"]["tour operators and holiday packagers"]["steps"]][:2] == ["Design packages", "Contract in bulk"]
    assert p["parts"]["airlines and air charter operators"]["steps"][0]["title"] == "Offer seats"         # the answer not asked for is ignored
    # (changed on purpose, guide201: the same second call also asks for the explainer's lists the first answer lacked)
    assert GP.missing_parts(p, names) == [] and p["asked_again"][0] == "Tour operators and holiday packagers"
    assert "Airlines and air charter operators" not in p["asked_again"] and set(p["asked_again"][1:]) == set(GP.missing_explainer(AIR_FIRST_EXPLAINED))
    # kept: the guide reads it back, and nothing asks again
    assert GP.stored("IN", "Airlines and travel", m) == p
    # every word kept passes the decks' gate and the guide's advice words
    for t in re.findall(r"'([^']{12,})'", str(p["parts"])):
        assert deckkit_text.prose_flag(t) is None and not ADVICE.search(t), t


def test_one_extra_call_at_most_and_none_when_every_part_has_steps(store):
    m = map_of(view("air"))
    full = copy.deepcopy(AIR_FIRST)
    full["parts"] += AIR_AGAIN["parts"][:1]
    full.update(EXPLAINED)          # (changed on purpose, guide201: nothing missing now includes the explainer's lists)
    ask, calls = asker(full)
    GP.write("IN", "Airlines and travel", m, ask)
    assert len(calls) == 1                                  # nothing missing: no second call
    store.clear()
    ask, calls = asker(AIR_FIRST, {"parts": []}, AIR_AGAIN)
    p = GP.write("IN", "Airlines and travel", m, ask)
    assert len(calls) == 2 and GP.missing_parts(p, GP.part_names(m)) == ["Tour operators and holiday packagers"]      # bounded: two calls
    store.clear()

    def failing(system, text):
        if failing.n:
            raise TimeoutError("the AI took too long")
        failing.n += 1
        return copy.deepcopy(AIR_FIRST)
    failing.n = 0
    p = GP.write("IN", "Airlines and travel", m, failing)
    assert p["parts"]["hotels and resorts"]["steps"]       # a failed second call leaves the first answer as it was


def test_a_part_still_without_steps_shows_what_it_does_in_short_never_fake_steps(store):
    v = view("air")
    first = copy.deepcopy(AIR_FIRST)
    first["parts"][3]["steps"] = first["parts"][3]["steps"][2:]          # the hotels: no step passes
    ask, calls = asker(first, AIR_AGAIN)
    v["primer"] = GP.write("IN", "Airlines and travel", map_of(v), ask)
    assert "Hotels and resorts" in calls[1][1] and "Left out of the last answer: advice or forecast: target" in calls[1][1]   # told why

