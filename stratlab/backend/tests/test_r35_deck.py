"""Release 35 (lane l1-deck): theme deck content fixes from the GPT reviews of the live R31.5-R31.9 decks, each generic (every sector, India
and the US) and each checked on theme_plan's own slides.
1. The peer P/E line names the close its prices are of on every slide that states it (publication_gate set it after the slides were written).
2. A layer page with companies left out of its calculations says who is in and why each of the others is not; names it leaves off are in
   the appendix's "Who is in each layer's calculations".
3. Each peer median keeps the peers behind it and their price date; a median more than 5% from the stored run before it is said with both.
4. A compact table never cuts a figure with its count ("74 days (59 of 90)"): the column is widened, else the cell wraps.
5. The appendix says in full each layer name its table shows cut.
Synthetic themes only: no real company's name or figure."""
import copy
import json
import re

from app import deck
from app.intel import theme_data as D
from app.intel import theme_routes as T
from tests.synth_structures_r27class import _rows, build
from tests.synthetic_themes_r27 import chemicals_in
from tests.test_export import plain, texts
from tests.test_r18_deck import NOW, deck_of
from tests.test_r20_deck import test_every_rule_holds_on_every_synthetic_theme as every_rule
from tests.test_r29_cover import card_lines

PRICED = "(prices at the 06 Oct 2026 close)"          # LIVE6-006: dates written day-month (updated on purpose)


def chemicals(day="2026-10-06"):
    region, m, f, market = chemicals_in()
    return region, m, f, [{**x, "price_at": day} for x in market]


def paras(slides, title):
    return [p for s in slides if s.title.startswith(title) for b in s.blocks if b["kind"] == "text" for p in b["paras"]]


# ---------- 1. the peer P/E line's price date ----------
def test_every_slide_that_states_the_peer_pe_names_its_price_date():
    region, m, f, market = chemicals()
    v, slides = deck_of(region, m, f, index_rows=lambda: market)
    pp = v["sections"]["valuation"]["peers"]["pe"]
    assert pp["as_of"] == "2026-10-06" and pp["premium"] is not None          # the peers' close, a day after the companies' own
    # deck89 (changed on purpose, owner 25 Nov): a findings line that gives way on its page is said in full among the appendix's notes
    noted = [r[1] for r in (deck.table_with(deck.with_held(slides), deck.NOTES_HEAD) or {}).get("rows") or [] if not isinstance(r, dict)]  # deck89 round 2 (changed on purpose, coordinator 25 Nov: the full records are kept with the deck, on the theme's page, not printed)
    said = [x for x in [s.subtitle or "" for s in slides] + card_lines(slides) + noted if "their peers' median of" in x]
    assert len(said) >= 3 and all(PRICED in x for x in said), said               # the findings, the questions and the valuation page
    assert PRICED in next(s.subtitle for s in slides if s.title == "Valuation")
    assert next(x for x in slides[0].gate["items"] if x["id"] == "reconcile")["ok"] and not slides[0].gate["dropped"]
    every_rule("chemicals, peers priced", v, slides)


def test_a_dive_kept_from_before_takes_the_decks_own_day_before_any_slide_is_written():
    region, m, f, market = chemicals()
    v, _ = deck_of(region, m, f, index_rows=lambda: market)
    v = copy.deepcopy(v)
    v["sections"]["valuation"]["peers"]["pe"].pop("as_of")                      # as a dive stored before R35 holds it
    slides = deck.theme_plan(v, now=NOW)[0]
    noted = [r[1] for r in (deck.table_with(deck.with_held(slides), deck.NOTES_HEAD) or {}).get("rows") or [] if not isinstance(r, dict)]      # deck89 (changed on purpose) · deck89 round 2 (changed on purpose, coordinator 25 Nov: the full records are kept with the deck, on the theme's page, not printed)
    said = [x for x in [s.subtitle or "" for s in slides] + card_lines(slides) + noted if "their peers' median of" in x]
    assert len(said) >= 3 and all(f"(prices at the {deck._day(v['as_of'])} close)" in x for x in said), said          # LIVE6-006: day-month (updated on purpose)
    # every reader of the peers goes through the one function that dates them
    src = open(deck.__file__).read()
    assert src.count("pe_peer_line(") - 1 == 3 and src.count("peers = dated_peers(v)") == 4
    assert not re.search(r"peers = \(?\(?(?:sec|val|v)\.get", src)


# ---------- 2. who is in a layer's calculations ----------
def it_theme():
    """One layer of thirty listed companies with twenty in its calculations (the live IT deck's shape: 27 listed, 17 in), and one of four."""
    t = build("IN", "IT services", [
        ("Large outsourcing", "Runs clients' systems.",
         _rows("RUN", 20, "Runwell Managed Services", "runs clients' IT systems under managed services contracts", "Computers - Software & Consulting",
               "managed_services")
         + _rows("TAG", 7, "Tagalong Software", "sells subscriptions for its own software", "Software Products", "software")
         + _rows("VAG", 2, "Vague", "a technology group", "Computers - Software & Consulting", "")
         + _rows("STR", 1, "Stranger", "a maker of steel pipes and tubes", "Iron & Steel Products", "")),
        ("Software products", "Sells software.", _rows("SAS", 4, "Cloudly", "sells subscriptions for its own SaaS software", "Software Products", "software")),
    ], [])
    m = t["map"]
    for c in m["value_chain"][0]["companies"]:
        kind = c["ticker"][:3]
        c.update(model={"RUN": "managed_services", "TAG": "software"}.get(kind, ""), model_confidence="high" if kind in ("RUN", "TAG") else "")
        if kind == "TAG":
            c["model_out"] = "other"
        elif kind == "VAG":
            c["model_out"] = "unknown"
        elif kind == "STR":
            c.update(base=False, basis="added", verified=False, model_out="unknown")
    for c in m["value_chain"][1]["companies"]:
        c.update(model="software", model_confidence="high")
    return t["region"], m, t["facts"]


def test_a_layer_page_says_who_is_in_its_calculations_and_why_each_other_is_not():
    region, m, f = it_theme()
    v, slides = deck_of(region, m, f)
    page = next(s for s in slides if s.title.endswith("· Large outsourcing"))
    assert page.subtitle.startswith("30 companies (20 in the layer's calculations)")
    assert any(s.title.startswith(deck.ROLL_TITLE) for s in deck.held(slides))          # deck89 round 2 (changed on purpose, coordinator 25 Nov: the full records are kept with the deck, on the theme's page, not printed): the full roll kept with the deck
    run, tag = "Runwell Managed Services", "Tagalong Software"
    note = paras(slides, page.title)
    roll_note = next(p for p in note if p.startswith("In the layer's calculations"))
    # thirty long names take more than two lines, and six of each group still do: two of each (ex49: the reasons said precisely take
    # more room), the count of the rest, and the appendix page that names every one
    # (updated on purpose, ex49: each reason is its kind with what exactly, the company's way of earning for a different revenue model)
    # deck89 (changed on purpose, owner 25 Nov): the layer's table is set close, so its page has the room to name two or three of each group
    k = 3 if f"{run} 2 " in roll_note or f"{run} 2," in roll_note else 2
    assert roll_note == ("In the layer's calculations (20 of 30): " + ", ".join(f"{run} {i}" for i in range(k)) + f" and {20 - k} more. "
                         "Left out (10): different revenue model: " + ", ".join(f"{tag} {i}" for i in range(k))     # each kind alone here, in full in the appendix
                         + f" and {7 - k} more; "       # lane m1: the reason first (updated on purpose)
                         f"insufficient evidence: Vague 0, Vague 1; not confirmed in the theme: Stranger 0. Every one: {deck.THEME_PAGE}.")   # deck89 round 2 (changed on purpose, coordinator 25 Nov: the full records are kept with the deck, on the theme's page, not printed)
    assert len(deck.wrap(roll_note, deck.BODY_MIN, deck.CW)) <= deck.ROLL_LINES
    assert not any(p.startswith("(not confirmed)") for p in note)             # no "(not confirmed)" row on the page: the roll's line says it
    text = next(b for b in page.blocks if b["kind"] == "text" and roll_note in b["paras"])
    assert sum(deck.note_h(p) for p in text["paras"]) <= text["box"][3] + 1e-6 and text["box"][1] + text["box"][3] <= deck.BOT + 1e-6    # in its room
    # the layer with every company in its calculations has no such line, and no row in the appendix
    assert not [p for p in paras(slides, "Layer 2") if "In the layer's calculations" in p]
    roll = next(s for s in deck.held(slides) if s.title.startswith(deck.ROLL_TITLE))          # deck89 round 2 (changed on purpose, coordinator 25 Nov: the full records are kept with the deck, on the theme's page, not printed)
    assert roll.eyebrow.endswith("· Appendix")
    table = next(b for b in roll.blocks if b["kind"] == "table")
    assert table["head"] == ["Layer", "In its calculations", "Left out, and why"] and [r[0] for r in table["rows"]] == ["Large outsourcing"]
    row = table["rows"][0]
    assert row[1] == "20 of 30: " + ", ".join(f"{run} {i}" for i in range(20))                  # every one named
    assert row[2] == ("10: different revenue model (software products and subscriptions): " + ", ".join(f"{tag} {i}" for i in range(7))
                      + "; insufficient evidence: Vague 0, Vague 1; not confirmed in the theme: Stranger 0")         # (updated on purpose, ex49)
    lay = deck.table_layout(table, table["box"][2], table["box"][3])
    assert len(lay["rows"]) == 1                                                               # the row is on its page whole
    assert f"are {deck.RECORDS}" in texts([s for s in slides if s.title == "Contents"])          # deck89 round 2 (changed on purpose, coordinator 25 Nov: the full records are kept with the deck, on the theme's page, not printed): the contents say the full records are there  # (changed on purpose, rel90: the figures' source lines, comparison basis and full checks are kept in StratLab's records for this deck, not on the theme's page, so the pointer says so)
    assert slides[0].gate["passed"] == slides[0].gate["of"], slides[0].gate
    # the appendix is its tables: every company's figures, then the roll (the every-rule check, changed on purpose for R35)
    assert all(s.title.startswith(("Every company's figures", deck.ROLL_TITLE, deck.SOURCES_TITLE, deck.METHOD_TITLE, deck.NOTES_TITLE, deck.COMPARE_TITLE,
                                   deck.LAYER_PROFILE_TITLE))
               for s in slides if s.eyebrow and s.eyebrow.endswith("· Appendix"))      # (R46: and the figures' source records, updated on purpose; deck89, changed on purpose: and "Method and coverage" and how the figures are built)
    every_rule("IT, a long roll", v, slides)


def test_a_short_roll_stays_on_the_layer_page_and_adds_no_appendix_page():
    from tests.synth_structures_r27class import banks_in
    from app.intel import theme_base as B
    t = banks_in()
    vc = B.by_model(copy.deepcopy(t["map"]["value_chain"]), t["models"], "Banks", tags=t["tags"], confidence=t["confidence"])
    v, slides = deck_of(t["region"], {**t["map"], "value_chain": vc}, t["facts"])
    page = next(s for s in slides if s.title.endswith("· Retail and commercial lenders"))
    # lane d1 (updated on purpose, R43): Quietfin 0 has no description of its own and the layer's industry: in its figures on its industry
    assert "(6 in the layer's calculations)" in page.subtitle
    roll = " ".join(paras(slides, page.title))
    # (updated on purpose, ex49: the reason said precisely, what evidence is missing)
    assert ("Left out (1): insufficient evidence (how it earns read only weakly): Vaguebank 0." in roll and "Quietfin 0" in roll) or "Quietfin 0 Ltd (on its industry)" in \
        [str(r[0]) for b in page.blocks if b["kind"] == "table" for r in b["rows"]]
    assert not any(s.title.startswith(deck.ROLL_TITLE) for s in slides)
    every_rule("banks, a short roll", v, slides)


def test_a_page_that_shows_every_company_says_it_on_their_rows_and_keeps_its_room():
    # changed on purpose, rel106 merging deck105 (LIVE20A-017): a layer named like its theme is no layer, so the theme is "Bank lending", the layer "Lenders"
    t = build("IN", "Bank lending", [
        ("Lenders", "Lend.", [(f"L{i}", f"Loanco {i} Ltd", "a bank that lends", "Private Sector Bank", "lending", (), "high") for i in range(3)]
         + [("LW", "Vaguefin Ltd", "a group", "Private Sector Bank", "lending", (), "low")]),
        ("Fund managers", "Fees.", [(f"F{i}", f"Fundco {i} Ltd", "manages funds for fees", "Asset Management Company", "asset_management", (), "high")
                                    for i in range(3)])], [])
    from app.intel import theme_base as B
    vc = B.by_model(copy.deepcopy(t["map"]["value_chain"]), t["models"], "Bank lending", tags=t["tags"], confidence=t["confidence"])
    _, slides = deck_of("IN", {**t["map"], "value_chain": vc}, t["facts"])
    page = next(s for s in slides if s.title.startswith("Layer ") and "Lenders" in s.title)
    assert "(3 in the layer's calculations)" in page.subtitle
    cells = [str(r[0]) for b in page.blocks if b["kind"] == "table" for r in b["rows"]]
    # (updated on purpose, ex49: the mark is the reason's kind, its note says what evidence is missing)
    assert cells[:4] == ["Loanco 0 Ltd", "Loanco 1 Ltd", "Loanco 2 Ltd", "Vaguefin Ltd (insufficient evidence)"]            # every company, the one left out marked
    note = deck.page_said(deck.with_held(slides), page.title)          # deck89 (changed on purpose, owner 25 Nov): with its notes in full in the appendix · deck89 round 2 (changed on purpose, coordinator 25 Nov: the full records are kept with the deck, on the theme's page, not printed)
    # gl52 (R52, updated on purpose): a low-confidence read is no fact, so it is never printed as what the company was read as
    assert "(insufficient evidence): Vaguefin Ltd: its evidence shows how it earns only weakly (low confidence)." in note and "read as" not in note
    assert "In the layer's calculations" not in note


def test_the_roll_counts_as_the_header_does_and_names_each_reason():
    cos = [{"symbol": "A", "name": "Alpha Ltd", "revenue": 10, "ebitda": 20.0, "net": 9.0},
           {"symbol": "B", "name": "Beta Limited", "revenue": 10, "ebitda": 20.0, "net": None},
           {"symbol": "C", "name": "Gamma Inc.", "revenue": 10, "ebitda": 20.0, "net": 30.0, "one_off": True},
           {"symbol": "W", "name": "Wide Corp", "revenue": 99, "ebitda": 11.0, "net": 5.0, "company_wide": True},
           {"symbol": "N", "name": "Nofig Ltd", "revenue": None},
           {"symbol": "O", "name": "Other Ltd", "revenue": 5, "model_out": "other"},
           {"symbol": "U", "name": "Unknown Ltd", "revenue": 5, "model_out": "unknown"},
           {"symbol": "X", "name": "Unsure Ltd", "revenue": 5, "status": "unverified", "model_out": "unknown"}]
    layer = {"layer": "L", "n": 5, "revenue": 129, "stats_over": "own"}
    ins, outs = deck.layer_roll(layer, cos)
    # (updated on purpose, ex49: the part left out of a partial company named, each left-out reason its kind with what exactly)
    assert ins == [("Alpha", ""), ("Beta", "partial: net margin not stored"), ("Gamma", "partial: net margin not reconciled"),
                   ("Wide", "partial: whole company's figures, revenue only")]
    assert outs == [("Nofig", "no figure stored"), ("Other", "different revenue model"), ("Unknown", "insufficient evidence"),
                    ("Unsure", "not confirmed in the theme")]
    assert deck.layer_head(layer, cos, lambda x: f"₹{x} cr").startswith("8 companies (4 in the layer's calculations)")
    line, cut = deck.roll_line(ins, outs)
    assert not cut and line == ("In the layer's calculations (4 of 8): Alpha; Beta (partial: net margin not stored), Gamma (partial: net margin not "
                                "reconciled), Wide (partial: whole company's figures, revenue only). Left out (4): different revenue model: Other; "
                                "insufficient evidence: Unknown; not confirmed in the theme: Unsure; no figure stored: Nofig.")
    # a layer whose every company is the whole company's keeps them in its medians: no "revenue only"
    assert deck.layer_roll({**layer, "stats_over": "all"}, cos)[0][3] == ("Wide", "")


# ---------- 3. the peers behind a peer median, and a median that moved ----------
def test_each_peer_median_keeps_its_peers_and_their_price_date():
    region, m, f, market = chemicals()
    v, _ = deck_of(region, m, f, index_rows=lambda: market)
    peers = v["sections"]["valuation"]["peers"]
    names = {x["symbol"] for x in market}
    for key in ("pe", "sales_3y", "roce"):
        pp = peers[key]
        assert pp["as_of"] == "2026-10-06" and 0 < len(pp["symbols"]) <= D.PEER_KEEP and pp["symbols_n"] >= len(pp["symbols"])
        assert set(pp["symbols"]) <= names and not set(pp["symbols"]) & set(f)             # peers outside the theme, by symbol
    assert "moved" not in peers["pe"]                                                       # a first run has nothing before it
    # bounded: a market of more peers than are kept names the most used and counts the rest
    rows = [{"symbol": f"T{i}", "pe": 20.0 + i, "cap": 10000.0, "sector": "Chemicals", "price_at": "2026-10-05"} for i in range(3)]
    wide = [{"symbol": f"M{i:03d}", "pe": 15.0, "market_cap": 9000.0 + i, "sector": "Chemicals", "price_at": "2026-10-07"} for i in range(D.PEER_KEEP + 30)]
    got = D.peers_section(rows, wide)["pe"]
    assert len(got["symbols"]) == D.PEER_KEEP and got["symbols_n"] == D.PEER_KEEP + 30 and got["as_of"] == "2026-10-07"
    assert D.peers_section(rows, [{k: x for k, x in w.items() if k != "price_at"} for w in wide], "2026-10-01")["pe"]["as_of"] == "2026-10-05"


def test_a_peer_median_more_than_five_percent_from_the_run_before_is_said_with_both():
    region, m, f, market = chemicals()
    base, _ = deck_of(region, m, f, index_rows=lambda: market)
    now = base["sections"]["valuation"]["peers"]["pe"]["peers"]
    was = round(now * 1.08, 1)
    asked = []

    def history(prev):
        def read(key, point):
            asked.append((key, point))
            return [{"d": "2026-09-01", "peers": 9.9, "k": 5}, prev, point]
        return read
    v, slides = deck_of(region, m, f, index_rows=lambda: market, peer_history=history({"d": "2026-10-01", "peers": was, "k": 24}))
    key, point = asked[-1]
    assert key == D.slug(m["sector"]) and point == {"d": "2026-10-06", "peers": now, "k": 24, "n": 11}
    mv = v["sections"]["valuation"]["peers"]["pe"]["moved"]
    assert mv == {"from": was, "on": "2026-10-01", "to": now, "at": "2026-10-06", "pct": round((now / was - 1) * 100, 1), "peers_from": 24, "peers_to": 24,
                  "n_from": None, "n_to": 11}
    note = next(ln for ln in card_lines([s for s in slides if s.title == "Valuation"]) if ln.startswith("Their peers' median P/E was"))
    w = deck.whole_figures
    assert note == w(f"Their peers' median P/E was {was:.1f}x at the 01 Oct 2026 close and is {now:.1f}x at the 06 Oct 2026 close: "
                     "prices moved between the two closes.")
    assert slides[0].gate["passed"] == slides[0].gate["of"], slides[0].gate
    every_rule("chemicals, peer median moved", v, slides)
    # within 5%: nothing is said; the same close with another peer list: said as that, with both counts
    v2, slides2 = deck_of(region, m, f, index_rows=lambda: market, peer_history=history({"d": "2026-10-01", "peers": round(now * 1.04, 1), "k": 24}))
    assert "moved" not in v2["sections"]["valuation"]["peers"]["pe"] and "Their peers' median P/E was" not in " ".join(card_lines(slides2))
    same = deck.peer_moved_line({"moved": D.peer_moved([{"d": "2026-10-06", "peers": 19.2, "k": 212, "n": 37},
                                                        {"d": "2026-10-06", "peers": 18.0, "k": 208, "n": 35}])})
    # changed on purpose (lane t1, LIVE7A-014): "18.0x" beside "19.2x" in one sentence keeps its decimal (one precision a text)
    assert w(same) == ("Their peers' median P/E was 19.2x at an earlier run on the 06 Oct 2026 close and is 18.0x now: the peers or their reported "
                       "figures changed; 37 of the theme's companies compared then, 35 now; 212 peers behind it then, 208 now.")
    assert D.peer_moved([{"d": "2026-10-06", "peers": 18.0}]) is None and D.peer_moved([]) is None and deck.peer_moved_line({}) == ""
    for word in ("cheap", "expensive", "fell", "rose", "worse", "better"):
        assert word not in note and word not in same


def test_the_kept_peer_medians_are_one_a_run_that_differs_and_never_more_than_a_few(monkeypatch):
    store = {}
    monkeypatch.setattr(T.db, "get_setting", lambda k, *a: store.get(k))
    monkeypatch.setattr(T.db, "set_setting", lambda k, val: store.__setitem__(k, val))
    read = T.sources("IN", "Speciality chemicals").peer_history
    first = read("x", {"d": "2026-10-01", "peers": 19.2, "k": 30})
    assert first == [{"d": "2026-10-01", "peers": 19.2, "k": 30}]
    assert read("x", {"d": "2026-10-01", "peers": 19.2, "k": 30}) == first                 # the same run again: not kept twice
    for i in range(2, 20):
        pts = read("x", {"d": f"2026-10-{i:02d}", "peers": 19.0 + i / 10, "k": 30})
    assert len(pts) == D.PEER_RUNS and pts[-1]["d"] == "2026-10-19" and pts[0]["d"] == "2026-10-12"
    assert list(store) == ["theme:peers:IN:speciality-chemicals"] and len(json.loads(store["theme:peers:IN:speciality-chemicals"])) == D.PEER_RUNS
    assert len(store["theme:peers:IN:speciality-chemicals"]) < 600                          # bounded storage
    assert T.sources("US", "Speciality chemicals").peer_history("x", {"d": "2026-10-01", "peers": 30.0, "k": 9}) == [{"d": "2026-10-01", "peers": 30.0, "k": 9}]
    assert D.DIVE_TEXT == 70          # (changed on purpose, fix188, 12 Dec: dive text 70: companies recalled on a word of their description, layers of financiers or of the theme's suppliers and other-principal members out of the core figures); (changed on purpose, fix187, 12 Dec: dive text 69: a layer's line says no cause the figures don't show); (changed on purpose, depth184, 11 Dec: dive text 68); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: dive text 67); (changed on purpose, deck180: dive text 66); (changed on purpose, deck127: rules 81, dive text 64, deck 103, 4 Dec); rel106 (changed on purpose, rel106 merging lane-deck105 and lane-ai117 together, 3 Dec: dive text 61, each lane bumped to 60); (changed on purpose, deck105: dive text 60, deck 100, 3 Dec); rel104 (changed on purpose, rel104 merging lane-deck101 and lane-data100 together, 2 Dec: dive text 59, deck 99, each above Release 103's 57/97); deck101 (changed on purpose, every live R99 deck read again 27 Nov: dive text 58, deck 98, Release 102 taking deck 97); data100 (changed on purpose, company data wrong at the source, 27 Nov: dive text 58, deck 97); deck99 (changed on purpose, the deck96 audit's open items, 27 Nov: dive text 57, deck 96); rel98 (fix98 and map98 together, 27 Nov: dive text 56, deck 95, changed on purpose); map98 (a company of the map's own layers whose own first business sentence states another principal business listed as other work); fix98 (changed on purpose, members no longer listed: dive text 55, deck 94); deck96 (changed on purpose, every live theme deck checked 26 Nov: dive text 54, deck 93); e90 (changed on purpose, the live R90 alcobev deck: dive text 53 so the kept dives carry the demerger and revenue-basis fixes); e89 (the owner's Alcoholic beverages deck, 25 Nov): RULES 80, PLACE_CARRY[80] = 79, EARLIER_MAX 35, dive text 52 (changed on purpose, e89); e85 (LIVE21A, the R84 decks): deck 91, dive text 51 (updated on purpose); e84 (LIVE20A, the R82 decks): RULES 79, PLACE_CARRY[79] = 78, EARLIER_MAX 34, deck 90, dive text 50, blog GEN 12 (updated on purpose); e83 (LIVE19A, the R81 decks): RULES 78, PLACE_CARRY[78] = 77, EARLIER_MAX 33, deck 89, dive text 49, blog GEN 11 (updated on purpose); e82 (LIVE18A, the R80 decks): RULES 77, PLACE_CARRY[77] = 76, EARLIER_MAX 32, deck 88, dive text 48 (updated on purpose); e81 (LIVE17A, the R79 decks): RULES 76, PLACE_CARRY[76] = 75, EARLIER_MAX 31, deck 87, dive text 47 (updated on purpose); e80 (LIVE16A, the R78 decks): RULES 75, PLACE_CARRY[75] = 74, EARLIER_MAX 30, deck 86, dive text 46 (updated on purpose); e79 (the live R77 decks): RULES 74, PLACE_CARRY[74] = 73, EARLIER_MAX 29, deck 85, dive text 45 (updated on purpose); e78 (the live R76 decks): RULES 73, PLACE_CARRY[73] = 72, EARLIER_MAX 28, deck 84, dive text 44 (updated on purpose); e77 (the live R76 decks): RULES 72, PLACE_CARRY[72] = 71, EARLIER_MAX 27, deck 83, dive text 43 (updated on purpose); fix20 (the live R75 decks): deck 82, dive text 42 (updated on purpose); r69e (R69): RULES 71, PLACE_CARRY[71] = 70, EARLIER_MAX 26, deck 81, dive text 41 (updated on purpose); r68e (R68): deck 80, dive text 40 (updated on purpose); r67e (R67): RULES 69, PLACE_CARRY[69] = 68, EARLIER_MAX 24, deck 79, dive text 39 (updated on purpose); r66e (R66): RULES 68, PLACE_CARRY[68] = 67, EARLIER_MAX 23, deck 78, dive text 38 (updated on purpose); r65e (R65): RULES 67, PLACE_CARRY[67] = 66, EARLIER_MAX 22, deck 77, dive text 37 (updated on purpose); r64e (R64): RULES 66, PLACE_CARRY[66] = 65, EARLIER_MAX 21, deck 76, dive text 36 (updated on purpose); r63e (R63): RULES 65, PLACE_CARRY[65] = 64, EARLIER_MAX 20, deck 75, dive text 35 (updated on purpose); r62 (R62): RULES 64, PLACE_CARRY[64] = 63, EARLIER_MAX 19, deck 74, dive text 34 (updated on purpose); r60 (R60): RULES 63, PLACE_CARRY[63] = 62, EARLIER_MAX 18, deck 73, dive text 33 (updated on purpose); r59 (R59): RULES 62, PLACE_CARRY[62] = 61, EARLIER_MAX 17, deck 72, dive text 32 (updated on purpose); r582 (R58.2): RULES 61, PLACE_CARRY[61] = 60, EARLIER_MAX 16, deck 71, dive text 31 (updated on purpose); r581 (R58.1): RULES 60, PLACE_CARRY[60] = 59, EARLIER_MAX 15, deck 70, dive text 30 (updated on purpose); r58 (R58): RULES 59, PLACE_CARRY[59] = 58, EARLIER_MAX 14, deck 69, dive text 29 (updated on purpose); r572 (R57.2): RULES 58, PLACE_CARRY[58] = 57, EARLIER_MAX 13, deck 68, dive text 28 (updated on purpose); p57 (R56 review): RULES 56, PLACE_CARRY[56] = 55, deck 67, dive text 27 (updated on purpose); t56 (R55 review): RULES 55, PLACE_CARRY[55] = 54, deck 66, dive text 26 (updated on purpose); v55 (R55 review): RULES 54, PLACE_CARRY[54] = 53, deck 65, dive text 25 (updated on purpose); c54 (R53 review): RULES 53, PLACE_CARRY[53] = 52, deck 64, dive text 24 (updated on purpose); d53 (R53): RULES 52, PLACE_CARRY[52] = 51, deck 63, dive text 23 (updated on purpose); gl52 (R52): RULES 51, PLACE_CARRY[51] = 50, deck 62, dive text 22 (updated on purpose); rv51 (R51): RULES 50, PLACE_CARRY[50] = 49, deck 61, dive text 21 (updated on purpose); gl50 (R50): RULES 49, PLACE_CARRY[49] = 48, deck 60, dive text 20 (updated on purpose); ex49 (R49): RULES 48, PLACE_CARRY[48] = 47, deck 59, dive text 19, precise exclusion reasons, the business-model ranking rule (updated on purpose); vr48 (R48): figures reconciled with the year's lines before any is held, the comparison basis (updated on purpose); cl48 (R48): deck 58, dive text 18, the coverage flag row and who earns another way said in layer lines (updated on purpose); vf46 (R46): dive text 17, each checked figure's source record, net above EBITDA reconciled line by line (updated on purpose); tx2 (R45/R46): RULES 45, PLACE_CARRY[45] = 44, deck 57 (dive text 17 from vf46), the taxonomy regression guard and the screening populations (updated on purpose); c1 (R44): RULES 44, PLACE_CARRY[44] = 43, deck 56, dive text 16 (55 and 15 are R44.1's), classification coverage from evidence (updated on purpose); R44 (lane v1): deck 54, dive text 14, verification states (updated on purpose); R43.1: dive text 13, whole-point margins counted among the margins there are (updated on purpose); lane d1: RULES 43, PLACE_CARRY[43] = 42, deck 53, dive text 12 (the outside review of the live R41 decks, updated on purpose); lane t1: dive text 11 (LIVE7A, updated on purpose); lane s3-r40: RULES 42, deck 50, dive text 10 (updated on purpose); lane m1 bumped it; LIVE6-007 too (updated on purpose)  # (changed on purpose, deck119: dive text 62, deck 101, 3 Dec) # (changed on purpose, rel108 merging lane-acc123 and lane-deck119: dive text 63, deck 102)


# ---------- 4. a median row's figure with its count is never cut ----------
def us_sector_deck():
    from tests.test_r20_deck import us_map_theme
    from tests.test_r23_metrics import companyfacts
    from app.intel import sector_metrics as S
    region, m, f = us_map_theme()
    pieces = {}
    for i, sym in enumerate(sorted(f)):
        got = S.us_figures(companyfacts())
        got.pop("_end")
        if i % 3 == 0:
            for k in ("sbc_share", "rpo_growth", "deferred_growth", "fcf_margin"):
                got.pop(k, None)                             # figures fewer companies file: "N of M" in their median cells
        pieces[sym] = {"family": "us", "end": "2026-01-31", "metrics": got}
    return deck_of(region, m, f, metrics=lambda s, fam: pieces.get(s))


def test_a_sector_tables_median_row_shows_every_count_whole():
    v, slides = us_sector_deck()
    pages = [s for s in slides if s.title.startswith(f"{deck.SECTOR_TITLE}: US companies")]
    assert pages
    seen = 0
    for s in pages:
        table = next(b for b in s.blocks if b["kind"] == "table")
        assert table.get("compact")                                   # one line a company
        lay = deck.table_layout(table, table["box"][2], table["box"][3])
        assert len(lay["rows"]) == len(table["rows"])                 # no row left off its page
        for given, shown in zip(table["rows"], lay["rows"]):
            if str(given[0]).startswith("Median"):
                assert shown[1:] == given[1:] and not any("…" in str(c) for c in shown[1:]), shown
                seen += sum(1 for c in given[1:] if deck.counted_cell(c))
    assert seen >= 3
    every_rule("US sector figures", v, slides)


def test_a_counted_cell_gets_room_from_the_other_columns_and_wraps_when_there_is_none():
    head = ["Company", "SBC / revenue", "Capex / revenue", "Capex", "Inventory days", "R&D / revenue", "FCF margin", "Period"]
    med = ["Median (companies)", "0.7% (71 of 90)", "1.4% (4 of 5)", "$113 m (4 of 5)", "74 days (59 of 90)", "– (1 of 5)", "2.3% (69 of 90)", ""]
    rows = [[f"Storefront Holdings {i} Inc", "0.2%", "n/a", "n/a", "161 days", "n/a", "–", "FY Jan 2026"] for i in range(12)] + [med]
    table = {"head": head, "rows": rows, "widths": [2.6] + [1.05] * 6 + [1.15], "tight": True, "compact": True}
    lay = deck.table_layout(table, deck.CW, 99)
    assert lay["rows"][-1] == med                                                              # the live Retail table read "74 days (59…"
    assert all(deck._width(c, deck.BODY_MIN, True) <= w - 0.2 for c, w in zip(med[1:7], lay["widths"][1:7]))        # each on one line
    assert lay["rows"][0][-1] == "FY Jan 2026" and abs(sum(lay["widths"]) - deck.CW) < 1e-6    # no column that fitted is cut for it
    assert lay["heights"][-1] == lay["heights"][-2]
    # nine such columns: no room to give, so the cell wraps (a taller row), still never cut
    head9 = ["Company"] + [f"Figure {i}" for i in range(9)] + ["Period"]
    med9 = ["Median (companies)"] + ["12.34% (119 of 119)"] * 9 + [""]
    lay9 = deck.table_layout({"head": head9, "rows": [["Some Bank Ltd"] + ["1.2%"] * 9 + ["H1 FY27"]] * 12 + [med9], "widths": [2.3] + [0.95] * 9 + [1.35],
                              "tight": True, "compact": True}, deck.CW, 99)
    assert lay9["rows"][-1] == med9 and lay9["heights"][-1] > lay9["heights"][-2]
    assert deck.counted_cell("19.5% (4)") and deck.counted_cell("$113 m (4 of 5)") and not deck.counted_cell("Alpha (India) Ltd") \
        and not deck.counted_cell("Median (companies)") and not deck.counted_cell("(4 of 5)")


# ---------- 5. the appendix's layer names in full ----------
def long_layers():
    return build("IN", "IT services", [
        ("Large-scale outsourcing and managed services for global enterprises", "Runs clients' systems.",
         _rows("RUN", 5, "Runwell", "runs clients' IT systems under managed services contracts", "Computers - Software & Consulting", "managed_services")),
        ("Digital engineering and consulting projects for chosen industries", "Projects.",
         _rows("PRJ", 5, "Codecraft", "delivers IT projects and consulting to clients", "Computers - Software & Consulting", "project_services")),
        ("Software", "Sells software.", _rows("SAS", 5, "Cloudly", "sells subscriptions for its own SaaS software", "Software Products", "software")),
    ], [])


def test_the_appendix_says_in_full_each_layer_name_it_shows_cut():
    t = long_layers()
    v, slides = deck_of(t["region"], t["map"], t["facts"])
    pages = [s for s in slides if s.title.startswith("Every company's figures")]
    full = {x["layer"] for x in v["layers"]}
    keyed = 0
    for s in pages:
        table = next(b for b in s.blocks if b["kind"] == "table")
        col = table["head"].index("Layer")
        lay = deck.table_layout(table, table["box"][2], table["box"][3])
        assert len(lay["rows"]) == len(table["rows"])
        cut = {}
        for given, shown in zip(table["rows"], lay["rows"]):
            if shown[col] != given[col]:
                cut[shown[col]] = given[col]
        note = " ".join(p for b in s.blocks if b["kind"] == "text" for p in b["paras"])
        assert "Software" not in cut.values() and set(cut.values()) <= full
        for short, name in cut.items():
            assert f"{short} = {name}" in note, (short, note)      # a name shown shorter (or cut) is given in full under the table
            keyed += 1
        assert ("Layer names in full:" in note) == bool(cut)
        text = next(b for b in s.blocks if b["kind"] == "text")
        assert deck.note_h(note) <= text["box"][3] + 1e-6 and table["box"][1] + table["box"][3] <= text["box"][1] + 1e-6       # the key has its room
    # with the same release's layout work the Layer column takes the room the figure columns don't use, so here every name is shown whole;
    # a name that is ever shown otherwise carries its key (the loop above) and is tested in the next test
    assert keyed == 0
    every_rule("IT, long layer names", v, slides)


def test_layer_names_take_the_room_the_figure_columns_dont_use_and_one_still_cut_is_said_in_full():
    head = ["Company", "Layer", "Market value", "Revenue", "Growth", "EBITDA", "Net", "ROCE", "P/E", "P/B"]
    widths = [2.5, 1.9, 1.2, 1.15, 0.95, 0.95, 0.9, 0.85, 0.8, 0.8]
    rows = [["Runwell 0 Ltd", "Other IT service companies", "₹9.04 lakh cr", "₹2.67 lakh cr", "+4.6%", "27%", "18.5%", "63%", "17.6x", "7.6x"],
            ["Codecraft 0 Ltd", "Digital engineering and consulting projects for industries", "₹95,645 cr", "₹14,748 cr", "+23.5%", "19%", "12.6%", "34.4%", "52.9x", "11.1x"],
            ["Codecraft 1 Ltd", "Digital engineering and consulting projects for governments", "₹390 cr", "₹693 cr", "−4.5%", "−2.6%", "5.1%†", "13%", "17.5x", "1x"]]
    # with the layout work of the same release every column takes the room its neighbours don't use, so these names are shown whole
    for t in ({"head": head, "rows": rows, "widths": widths, "compact": True}, {"head": head, "rows": rows, "widths": widths, "compact": True, "full": [1]}):
        lay = deck.table_layout(t, deck.CW, 99)
        assert [r[1] for r in lay["rows"]] == [r[1] for r in rows] and lay["widths"][1] > widths[1] * deck.CW / sum(widths)
        assert all(r[2:] == g[2:] for r, g in zip(lay["rows"], rows))                                                    # no figure cut for it
    assert deck.short_names(head, rows, widths, 1) == ""                                                                 # nothing to explain
    # where the figure columns leave no room (each carries its count), a name not shown as written is given in full under the table
    tight = [r[:2] + [x + " (59 of 90)" for x in r[2:]] for r in rows]
    key = deck.short_names(head, tight, [2.5, 0.9, 1.2, 1.15, 0.95, 0.95, 0.9, 0.85, 0.8, 0.8], 1)
    # changed on purpose (m2): no column is narrower than its cells need whole, so "Other IT service companies" is shown as written
    assert key.startswith("Layer names in full: ") and key.endswith(" = Digital engineering and consulting projects for governments.")
    assert "Other IT service companies" not in key
    assert deck.short_names(head, rows[:1], widths, 1) == "" and deck.short_names(head, rows, widths, None) == ""
    assert deck.THEME_DECK_VERSION == 114          # (changed on purpose, rel160 merging deck181, 12 Dec: deck 114); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: deck 113); (changed on purpose, deck180: deck 112); (changed on purpose, deck177: deck 111); (changed on purpose, fix175: rules 84, EARLIER_MAX 39, deck 110); (changed on purpose, deck127: rules 81, dive text 64, deck 103, 4 Dec); (changed on purpose, deck105: dive text 60, deck 100, 3 Dec); rel104 (changed on purpose, rel104 merging lane-deck101 and lane-data100 together, 2 Dec: dive text 59, deck 99, each above Release 103's 57/97); deck101 (changed on purpose, every live R99 deck read again 27 Nov: dive text 58, deck 98, Release 102 taking deck 97); data100 (changed on purpose, company data wrong at the source, 27 Nov: dive text 58, deck 97); conv101 (changed on purpose: deck 97, every page's footer names the site and the theme's public page); deck99 (changed on purpose, the deck96 audit's open items, 27 Nov: dive text 57, deck 96); rel98 (fix98 and map98 together, 27 Nov: dive text 56, deck 95, changed on purpose); map98 (a company of the map's own layers whose own first business sentence states another principal business listed as other work); fix98 (changed on purpose, members no longer listed: dive text 55, deck 94); deck96 (changed on purpose, every live theme deck checked 26 Nov: dive text 54, deck 93); deck89 (changed on purpose, owner 25 Nov: the theme deck remade as research): deck 92; e85 (LIVE21A, the R84 decks): deck 91 (updated on purpose); e84 (LIVE20A, the R82 decks): RULES 79, PLACE_CARRY[79] = 78, EARLIER_MAX 34, deck 90, dive text 50, blog GEN 12 (updated on purpose); e83 (LIVE19A, the R81 decks): RULES 78, PLACE_CARRY[78] = 77, EARLIER_MAX 33, deck 89, dive text 49, blog GEN 11 (updated on purpose); e82 (LIVE18A, the R80 decks): RULES 77, PLACE_CARRY[77] = 76, EARLIER_MAX 32, deck 88, dive text 48 (updated on purpose); e81 (LIVE17A, the R79 decks): RULES 76, PLACE_CARRY[76] = 75, EARLIER_MAX 31, deck 87, dive text 47 (updated on purpose); e80 (LIVE16A, the R78 decks): RULES 75, PLACE_CARRY[75] = 74, EARLIER_MAX 30, deck 86, dive text 46 (updated on purpose); e79 (the live R77 decks): RULES 74, PLACE_CARRY[74] = 73, EARLIER_MAX 29, deck 85, dive text 45 (updated on purpose); e78 (the live R76 decks): RULES 73, PLACE_CARRY[73] = 72, EARLIER_MAX 28, deck 84, dive text 44 (updated on purpose); e77 (the live R76 decks): RULES 72, PLACE_CARRY[72] = 71, EARLIER_MAX 27, deck 83, dive text 43 (updated on purpose); fix20 (the live R75 decks): deck 82, dive text 42 (updated on purpose); r69e (R69): RULES 71, PLACE_CARRY[71] = 70, EARLIER_MAX 26, deck 81, dive text 41 (updated on purpose); r68e (R68): deck 80, dive text 40 (updated on purpose); r67e (R67): RULES 69, PLACE_CARRY[69] = 68, EARLIER_MAX 24, deck 79, dive text 39 (updated on purpose); r66e (R66): RULES 68, PLACE_CARRY[68] = 67, EARLIER_MAX 23, deck 78, dive text 38 (updated on purpose); r65e (R65): RULES 67, PLACE_CARRY[67] = 66, EARLIER_MAX 22, deck 77, dive text 37 (updated on purpose); r64e (R64): RULES 66, PLACE_CARRY[66] = 65, EARLIER_MAX 21, deck 76, dive text 36 (updated on purpose); r63e (R63): RULES 65, PLACE_CARRY[65] = 64, EARLIER_MAX 20, deck 75, dive text 35 (updated on purpose); r62 (R62): RULES 64, PLACE_CARRY[64] = 63, EARLIER_MAX 19, deck 74, dive text 34 (updated on purpose); r60 (R60): RULES 63, PLACE_CARRY[63] = 62, EARLIER_MAX 18, deck 73, dive text 33 (updated on purpose); r59 (R59): RULES 62, PLACE_CARRY[62] = 61, EARLIER_MAX 17, deck 72, dive text 32 (updated on purpose); r582 (R58.2): RULES 61, PLACE_CARRY[61] = 60, EARLIER_MAX 16, deck 71, dive text 31 (updated on purpose); r581 (R58.1): RULES 60, PLACE_CARRY[60] = 59, EARLIER_MAX 15, deck 70, dive text 30 (updated on purpose); r58 (R58): RULES 59, PLACE_CARRY[59] = 58, EARLIER_MAX 14, deck 69, dive text 29 (updated on purpose); r572 (R57.2): RULES 58, PLACE_CARRY[58] = 57, EARLIER_MAX 13, deck 68, dive text 28 (updated on purpose); p57 (R56 review): RULES 56, PLACE_CARRY[56] = 55, deck 67, dive text 27 (updated on purpose); t56 (R55 review): RULES 55, PLACE_CARRY[55] = 54, deck 66, dive text 26 (updated on purpose); v55 (R55 review): RULES 54, PLACE_CARRY[54] = 53, deck 65, dive text 25 (updated on purpose); c54 (R53 review): RULES 53, PLACE_CARRY[53] = 52, deck 64, dive text 24 (updated on purpose); d53 (R53): RULES 52, PLACE_CARRY[52] = 51, deck 63, dive text 23 (updated on purpose); gl52 (R52): RULES 51, PLACE_CARRY[51] = 50, deck 62, dive text 22 (updated on purpose); rv51 (R51): RULES 50, PLACE_CARRY[50] = 49, deck 61, dive text 21 (updated on purpose); gl50 (R50): RULES 49, PLACE_CARRY[49] = 48, deck 60, dive text 20 (updated on purpose); ex49 (R49): RULES 48, PLACE_CARRY[48] = 47, deck 59, dive text 19, precise exclusion reasons, the business-model ranking rule (updated on purpose); vr48 (R48): figures reconciled with the year's lines before any is held, the comparison basis (updated on purpose); cl48 (R48): deck 58, dive text 18, the coverage flag row and who earns another way said in layer lines (updated on purpose); vf46 (R46): dive text 17, each checked figure's source record, net above EBITDA reconciled line by line (updated on purpose); tx2 (R45/R46): RULES 45, PLACE_CARRY[45] = 44, deck 57 (dive text 17 from vf46), the taxonomy regression guard and the screening populations (updated on purpose); c1 (R44): RULES 44, PLACE_CARRY[44] = 43, deck 56, dive text 16 (55 and 15 are R44.1's), classification coverage from evidence (updated on purpose); R44 (lane v1): deck 54, dive text 14, verification states (updated on purpose); lane d1: RULES 43, PLACE_CARRY[43] = 42, deck 53, dive text 12 (the outside review of the live R41 decks, updated on purpose); lane t1: deck 52, dive text 11 (LIVE7A, updated on purpose); R41: deck 51, coloured cells measured bold (updated on purpose); lane s3-r40: RULES 42, deck 50, dive text 10 (updated on purpose)  # (changed on purpose, deck119: dive text 62, deck 101, 3 Dec) # (changed on purpose, rel108 merging lane-acc123 and lane-deck119: dive text 63, deck 102) # (changed on purpose, deck171: deck 109, 11 Dec)
