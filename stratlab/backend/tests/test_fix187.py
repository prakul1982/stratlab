"""fix187 (follow-ups in the live v1 decks, 12 Dec): (1) the guide shows tailwinds and risks by the analysis deck's own rule
(deck.balanced_claims), one function for both; (2) a layer's "What it does" line says no cause the figures don't show (the live Utilities
deck's "They earn from equipment sales and servicing, driven by order books." dropped by the prose check); (3) a company whose own words state
a principal business of another kind than the theme's (Polycab's cables and wires, Subros's vehicle air conditioning) is listed, in no figure,
in the owner's Air conditioners theme. Synthetic data only."""
import copy

from app.intel import theme_base as B
from app.intel import theme_data as D
from tests.test_theme1 import TODAY, facts
from app.deckkit import market as deckkit_market  # noqa: E402  (rm199: moved out of the v1 deck modules)
from app.deckkit import text as deckkit_text  # noqa: E402  (rm199: moved out of the v1 deck modules)


# ---------- 2. a layer's line says no cause the figures don't show ----------
def test_a_cause_hanging_off_a_sentence_is_cut_and_a_sentence_of_a_cause_left_out():
    eq = ("Companies that manufacture transformers, turbines, generators, switchgear and grid equipment sold to utilities and industry. They "
          "earn from equipment sales and servicing, driven by order books.")
    assert B.without_causes(eq) == ("Companies that manufacture transformers, turbines, generators, switchgear and grid equipment sold to "
                                    "utilities and industry. They earn from equipment sales and servicing.")
    cab = "Makers of power and telecom cables sold to utilities. They earn from product sales, driven by copper costs and volumes."
    assert B.without_causes(cab) == "Makers of power and telecom cables sold to utilities. They earn from product sales."
    assert B.without_causes("They sell power. Margins are driven by fuel costs.") == "They sell power."
    assert B.without_causes("Plants run on gas; earnings rise because tariffs are set.") == ""
    # a line with no cause is as it was, and every line it leaves passes the deck's prose check
    plain = "Margins are set by regulated return on equity, fuel pass-through and the payment record of state buyers."
    assert B.without_causes(plain) == plain
    for t in (eq, cab):
        assert deckkit_text.prose_flag(B.without_causes(t)) is None and deckkit_text.prose_flag(t)


def test_the_dive_writes_each_layers_line_without_a_cause():
    """Fails before: the layer's description went into the dive as the map wrote it, and the deck's prose check dropped its sentence."""
    rows = [{"symbol": f"EQ{i}", "name": f"Grid Equipment {i} Ltd", "industry": "Heavy Electrical Equipment", "market_cap": 9000 - 1000 * i}
            for i in range(3)]
    desc = "These companies make transformers and switchgear for utilities. They earn from equipment sales, driven by order books."
    ai = {"sector": "Power equipment", "summary": "", "core": "", "sub_themes": [], "tailwinds": [], "risks": [], "generated_at": 0,
          "value_chain": [{"layer": "Transformer and switchgear makers", "description": desc,
                           "companies": [{"ticker": r["symbol"], "name": r["name"], "what": "makes transformers and switchgear",
                                          "verified": True} for r in rows]}]}
    m = B.with_base(ai, {**ai, "placements": {"checked": True, "pending": 0}}, rows, [])
    f = {r["symbol"]: facts(r["symbol"], r["name"], [500, 600, 700, 800], [20.0, 21.0, 22.0, 18.0], [50, 60, 70, 80], cap=r["market_cap"],
                            pe=12.0, industry=(r["industry"],)) for r in rows}
    dive = D.build("IN", "Power equipment", m, D.Sources(TODAY, facts=f.get))
    lay = next(v for v in dive["layers"] if v["layer"] == "Transformer and switchgear makers")
    assert lay["description"] == "These companies make transformers and switchgear for utilities. They earn from equipment sales."
    assert D.DIVE_TEXT == 70          # (changed on purpose, fix188, 12 Dec: dive text 70: companies recalled on a word of their description, layers of financiers or of the theme's suppliers and other-principal members out of the core figures); (changed on purpose, fix187, 12 Dec: dive text 69: every theme's figures worked out again)


# ---------- 3. a principal business of another kind than the theme's ----------
POLYCAB = ("Polycab is India’s leading manufacturers of cables and wires and allied products such as uPVC conduits and lugs and glands. We have "
           "a range of cables and wires for practically every application. More recently Polycab has also launched a wide range of consumer "
           "electrical products like Fans, Switches, Switchgear, LED lights and Luminaries, Solar Inverters, and Pumps.")
SUBROS = ("It is engaged in the business of manufacturing and supplying Auto Air Conditioning products for all major Automakers in Passenger "
          "and Commercial Vehicle Space. It has a technical collaboration with Denso Corporation. The company is India's largest Air "
          "Conditioning & Thermal Products manufacturer.")
SUBROS_LINE = "The company is India's largest Air Conditioning & Thermal Products manufacturer"
AC = "Air conditioners (room ACs and cooling components) in India"


def test_cable_makers_and_vehicle_part_makers_are_another_kind_than_an_air_conditioners_theme():
    o = D.other_principal(AC, "Branded AC makers and marketers", POLYCAB.split(". ")[0])
    assert o and o["of"] == "theme" and o["kind"] == "cables and wires", o
    # two verbs of what it does are no list, and "Air Conditioning" inside the words that state another kind is that kind's product
    o = D.other_principal(AC, "Branded AC makers and marketers", SUBROS.split(". ")[0])
    assert o and o["of"] == "theme" and o["kind"] == "vehicle parts and systems" and o["said"] == "Auto Air Conditioning products", o
    assert D.other_principal("Air conditioning", "Branded AC makers", SUBROS.split(". ")[0])["of"] == "theme"
    # (guard) of the theme's own kind where the theme's name says it: cable makers in Utilities and Capital goods, a vehicle part maker in
    # Auto components; and the room AC makers stay
    assert D.other_principal("Utilities (Indian power, gas and water-linked infrastructure)", "Cable and wire makers", POLYCAB.split(". ")[0]) is None
    assert D.other_principal("Capital goods", "Electrical equipment makers", POLYCAB.split(". ")[0]) is None
    assert D.other_principal("Auto components", "Thermal and air conditioning systems", SUBROS.split(". ")[0]) is None
    for line in ("Voltas is engaged in the business of air conditioning, refrigeration, electro - mechanical projects as an EPC contractor",
                 "Blue Star manufactures room air conditioners, commercial refrigeration and cooling products", SUBROS_LINE):
        assert D.other_principal(AC, "Branded AC makers and marketers", line) is None, line


def _ac_dive(about):
    rows = [{"symbol": s, "name": n, "industry": ind, "market_cap": cap} for s, n, ind, cap in (
        ("VOLTAS", "Voltas Limited", "Household Appliances", 40000), ("BLUESTARCO", "Blue Star Limited", "Household Appliances", 35000),
        ("LLOYD", "Lloyd Cooling Ltd", "Household Appliances", 9000), ("SUBROS", "Subros Ltd", "Other Industrial Products", 4200),
        ("POLYCAB", "Polycab India Limited", "Cables - Electricals", 110000))]
    what = {"VOLTAS": "Voltas is engaged in the business of air conditioning, refrigeration and cooling products",
            "BLUESTARCO": "Blue Star manufactures room air conditioners, commercial refrigeration and cooling products",
            "LLOYD": "Lloyd Cooling makes and sells room air conditioners under its own brand", "SUBROS": SUBROS_LINE,
            "POLYCAB": POLYCAB.split(". ")[0]}
    ai = {"sector": AC, "summary": "", "core": "", "sub_themes": [], "tailwinds": [], "risks": [], "generated_at": 0,
          "value_chain": [{"layer": "Branded AC makers and marketers", "description": "",
                           "companies": [{"ticker": r["symbol"], "name": r["name"], "what": what[r["symbol"]], "verified": True} for r in rows]}]}
    m = B.with_base(ai, {**ai, "placements": {"checked": True, "pending": 0}}, rows, [])
    f = {r["symbol"]: facts(r["symbol"], r["name"], [500, 600, 700, 800 + i * 20], [20.0, 21.0, 22.0, 18.0 + i], [50, 60, 70, 80 + i],
                            cap=r["market_cap"], pe=12.0, industry=(r["industry"],)) for i, r in enumerate(rows)}
    return D.build("IN", AC, m, D.Sources(TODAY, facts=f.get, about=lambda s: about.get(s, what[s])))


def _row(dive, sym):
    return next(c for v in dive["layers"] for c in v["companies"] if c["symbol"] == sym)


def test_the_air_conditioners_dive_lists_polycab_and_subros_in_no_figure():
    """Fails before: Polycab and Subros counted among the branded room AC makers as description-verified members, in the layer's medians and
    the theme's totals; Subros's shown line ("India's largest Air Conditioning & Thermal Products manufacturer") says the theme's product,
    its stored words' first sentence that it makes vehicles' air conditioning."""
    dive = _ac_dive({"SUBROS": SUBROS, "POLYCAB": POLYCAB})
    for s, kind, said in (("POLYCAB", "cables and wires", "cables and wires"), ("SUBROS", "vehicle parts and systems", "Auto Air Conditioning")):
        r = _row(dive, s)
        assert r["status"] == "unverified" and r["evidence"] == "not_confirmed" and r["calc"]["in"] is False, (s, r["status"], r["calc"])
        assert r["other_work"]["kind"] == kind and said in r["theme"]["why"], (s, r.get("other_work"), r["theme"]["why"])
    for s in ("VOLTAS", "BLUESTARCO", "LLOYD"):         # (guard) the room AC makers stay, confirmed by their own words
        r = _row(dive, s)
        assert r["status"] != "unverified" and r["calc"]["in"], (s, r["status"], r["calc"])
    # (guard) with no stored words beyond its shown line, Subros stays as it was: missing words never remove a member
    assert _row(_ac_dive({"POLYCAB": POLYCAB}), "SUBROS")["status"] != "unverified"


# ---------- 4. the company deck's price page ----------
def _bars(n, start="2025-12-11", c0=100.0):
    import datetime as dt
    d0 = dt.date.fromisoformat(start)
    out, d = [], d0
    while len(out) < n:
        if d.weekday() < 5:
            c = c0 + len(out) * 0.5
            out.append({"t": d.isoformat(), "c": c, "h": c + 1, "l": c - 1})
        d += dt.timedelta(days=1)
    return out



