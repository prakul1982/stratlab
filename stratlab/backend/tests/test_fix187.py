"""fix187 (follow-ups in the live v1 decks, 12 Dec): (1) the guide shows tailwinds and risks by the analysis deck's own rule
(deck.balanced_claims), one function for both; (2) a layer's "What it does" line says no cause the figures don't show (the live Utilities
deck's "They earn from equipment sales and servicing, driven by order books." dropped by the prose check); (3) a company whose own words state
a principal business of another kind than the theme's (Polycab's cables and wires, Subros's vehicle air conditioning) is listed, in no figure,
in the owner's Air conditioners theme. Synthetic data only."""
import copy

from app import deck
from app import guide_deck as G
from app.intel import theme_base as B
from app.intel import theme_data as D
from tests.test_guide168 import airlines_in
from tests.test_theme1 import TODAY, facts


# ---------- 1. the guide's tailwinds and risks: the analysis deck's rule ----------
def test_the_guide_picks_its_claims_by_the_analysis_decks_function():
    assert G.claims_shown is deck.balanced_claims and G.CLAIMS_EACH == deck.CLAIMS_EACH


def test_the_guide_and_the_deck_show_the_same_claims_when_they_must_be_balanced():
    """6 tailwinds and 2 risks: both show 2 of each, a dated one first, and both headlines count 2 and 2."""
    v = airlines_in()
    src = {"headline": "Airport capacity grows at regional airports", "at": "2026-12-01", "outlet": "Example News", "url": "https://example.com/a"}
    tw = [{"text": f"Regional airport number {i} opens more slots for new routes flown by low-cost carriers across the country.",
           "status": "current" if i == 4 else "general", "policy": "", "source": src if i == 4 else None} for i in range(6)]
    rk = [{"text": f"Fuel price risk number {i} could raise the cost of flying for every airline in the market.", "status": "general",
           "policy": "", "source": None} for i in range(2)]
    v["tailwinds"], v["risks"] = tw, rk
    slides, _ = G.guide_plan(copy.deepcopy(v))
    shown = [it["text"] for s in slides for b in s.blocks if b["kind"] == "flow" and s.title.startswith(("What moves", "Tailwinds"))
             for it in b["items"]]
    dslides, _ = deck.theme_plan(copy.deepcopy(v))
    dtexts = [it["text"] for s in dslides if s.title.startswith("Tailwinds and risks") for b in s.blocks if b["kind"] == "flow"
              for it in b["items"]]
    assert sorted(shown) == sorted(dtexts) and len(shown) == 4
    assert tw[4]["text"] in shown                       # the dated one first, so it is among the two shown
    head = next(s.subtitle for s in slides if s.title.startswith(("What moves", "Tailwinds")) and "tailwind" in (s.subtitle or ""))
    assert head.startswith("2 tailwinds and 2 risks"), head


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
        assert deck.prose_flag(B.without_causes(t)) is None and deck.prose_flag(t)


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


def test_the_price_page_reads_the_cached_candles(monkeypatch):
    """Fails before: `from . import sec` (app has no sec module; it is app.intel's) raised outside the try, so gather left the price out of
    every live company deck (TCS, Polycab, Subros, Apple on 12 Dec: no "Share price over the year" page)."""
    from app import company_deck, scan, universes
    bars = [{**b, "t": b["t"] + "T00:00:00-05:00"} for b in _bars(60)]
    monkeypatch.setattr(universes, "resolve", lambda reg, region, items: (["US:ZZFIX"], None))
    scan._cache.set("US:ZZFIX", (0.0, bars), 60)
    assert company_deck._bars_from_cache("ZZFIX", "US") == bars
    monkeypatch.setattr(company_deck, "closed_day", lambda region: bars[-2]["t"][:10])        # the last candle a session still trading
    monkeypatch.setattr(company_deck, "_index_from_cache", lambda r: None)
    c = company_deck.gather("ZZFIX", "US", {"p": {}})
    assert c["price"]["bars"][-1]["t"] == bars[-2]["t"][:10] and len(c["price"]["bars"]) == 59     # "Last close" is a close


def _price_page(bars, index=None):
    from app import company_deck
    v = {"region": "IN", "name": "Example Ltd"}
    return company_deck.price_slide(v, {"price": {"bars": bars, "index": index}}, lambda x: x)


def test_the_price_page_labels_each_point_by_its_day_and_says_its_period():
    s = _price_page(_bars(252))
    assert s.title == "Share price over the year" and "the 52-week range" in s.subtitle
    lines = next(b for b in s.blocks if b["kind"] == "lines")
    assert len(set(lines["cats"])) == len(lines["cats"]) and lines["cats"][0] == "11 Dec 2025", lines["cats"][:3]
    assert lines["fmt"] == "num1t"
    assert next(b for b in s.blocks if b["kind"] == "range52")["title"] == "52-week range"
    # under a year of closes: the days they are of, never "the year" or "52-week"
    s = _price_page(_bars(90, start="2026-08-03"))
    assert s.title == "Share price since 03 Aug 2026" and "the range since 03 Aug 2026" in s.subtitle, (s.title, s.subtitle)
    assert next(b for b in s.blocks if b["kind"] == "range52")["title"] == "Range since 03 Aug 2026"
    assert "52-week" not in s.subtitle


def test_the_index_is_set_beside_the_share_only_over_the_same_days():
    bars = _bars(252)
    idx = {"name": "NIFTY 50", "bars": [{"t": b["t"], "c": 1000 + i} for i, b in enumerate(bars)]}
    s = _price_page(bars, idx)
    assert len(next(b for b in s.blocks if b["kind"] == "lines")["series"]) == 2
    short = {"name": "NIFTY 50", "bars": idx["bars"][:-5]}            # the index's closes stop five sessions before the share's
    s = _price_page(bars, short)
    assert len(next(b for b in s.blocks if b["kind"] == "lines")["series"]) == 1
    assert not any("NIFTY" in str(it) for b in s.blocks if b["kind"] == "stack" for it in b["items"])
