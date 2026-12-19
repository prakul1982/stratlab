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

from app.intel import theme_data as D
from app.intel import theme_routes as T
from tests.synth_structures_r27class import _rows, build
from tests.synthetic_themes_r27 import chemicals_in
from tests.test_export import plain, texts
from tests.test_r18_deck import NOW
from tests.test_r29_cover import card_lines
from app.deckkit import figures as deckkit_figures  # noqa: E402  (rm199: moved out of the v1 deck modules)
from app.deckkit import versions as deckkit_versions  # noqa: E402  (rm199: moved out of the v1 deck modules)

PRICED = "(prices at the 06 Oct 2026 close)"          # LIVE6-006: dates written day-month (updated on purpose)


def chemicals(day="2026-10-06"):
    region, m, f, market = chemicals_in()
    return region, m, f, [{**x, "price_at": day} for x in market]


def paras(slides, title):
    return [p for s in slides if s.title.startswith(title) for b in s.blocks if b["kind"] == "text" for p in b["paras"]]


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


# ---------- 3. the peers behind a peer median, and a median that moved ----------
def test_each_peer_median_keeps_its_peers_and_their_price_date():
    region, m, f, market = chemicals()
    names = {x["symbol"] for x in market}
    # bounded: a market of more peers than are kept names the most used and counts the rest
    rows = [{"symbol": f"T{i}", "pe": 20.0 + i, "cap": 10000.0, "sector": "Chemicals", "price_at": "2026-10-05"} for i in range(3)]
    wide = [{"symbol": f"M{i:03d}", "pe": 15.0, "market_cap": 9000.0 + i, "sector": "Chemicals", "price_at": "2026-10-07"} for i in range(D.PEER_KEEP + 30)]
    got = D.peers_section(rows, wide)["pe"]
    assert len(got["symbols"]) == D.PEER_KEEP and got["symbols_n"] == D.PEER_KEEP + 30 and got["as_of"] == "2026-10-07"
    assert D.peers_section(rows, [{k: x for k, x in w.items() if k != "price_at"} for w in wide], "2026-10-01")["pe"]["as_of"] == "2026-10-05"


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


# ---------- 5. the appendix's layer names in full ----------
def long_layers():
    return build("IN", "IT services", [
        ("Large-scale outsourcing and managed services for global enterprises", "Runs clients' systems.",
         _rows("RUN", 5, "Runwell", "runs clients' IT systems under managed services contracts", "Computers - Software & Consulting", "managed_services")),
        ("Digital engineering and consulting projects for chosen industries", "Projects.",
         _rows("PRJ", 5, "Codecraft", "delivers IT projects and consulting to clients", "Computers - Software & Consulting", "project_services")),
        ("Software", "Sells software.", _rows("SAS", 5, "Cloudly", "sells subscriptions for its own SaaS software", "Software Products", "software")),
    ], [])


def test_layer_names_take_the_room_the_figure_columns_dont_use_and_one_still_cut_is_said_in_full():
    head = ["Company", "Layer", "Market value", "Revenue", "Growth", "EBITDA", "Net", "ROCE", "P/E", "P/B"]
    widths = [2.5, 1.9, 1.2, 1.15, 0.95, 0.95, 0.9, 0.85, 0.8, 0.8]
    rows = [["Runwell 0 Ltd", "Other IT service companies", "₹9.04 lakh cr", "₹2.67 lakh cr", "+4.6%", "27%", "18.5%", "63%", "17.6x", "7.6x"],
            ["Codecraft 0 Ltd", "Digital engineering and consulting projects for industries", "₹95,645 cr", "₹14,748 cr", "+23.5%", "19%", "12.6%", "34.4%", "52.9x", "11.1x"],
            ["Codecraft 1 Ltd", "Digital engineering and consulting projects for governments", "₹390 cr", "₹693 cr", "−4.5%", "−2.6%", "5.1%†", "13%", "17.5x", "1x"]]
    assert deckkit_versions.THEME_DECK_VERSION == 114          # (changed on purpose, rel160 merging deck181, 12 Dec: deck 114); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: deck 113); (changed on purpose, deck180: deck 112); (changed on purpose, deck177: deck 111); (changed on purpose, fix175: rules 84, EARLIER_MAX 39, deck 110); (changed on purpose, deck127: rules 81, dive text 64, deck 103, 4 Dec); (changed on purpose, deck105: dive text 60, deck 100, 3 Dec); rel104 (changed on purpose, rel104 merging lane-deck101 and lane-data100 together, 2 Dec: dive text 59, deck 99, each above Release 103's 57/97); deck101 (changed on purpose, every live R99 deck read again 27 Nov: dive text 58, deck 98, Release 102 taking deck 97); data100 (changed on purpose, company data wrong at the source, 27 Nov: dive text 58, deck 97); conv101 (changed on purpose: deck 97, every page's footer names the site and the theme's public page); deck99 (changed on purpose, the deck96 audit's open items, 27 Nov: dive text 57, deck 96); rel98 (fix98 and map98 together, 27 Nov: dive text 56, deck 95, changed on purpose); map98 (a company of the map's own layers whose own first business sentence states another principal business listed as other work); fix98 (changed on purpose, members no longer listed: dive text 55, deck 94); deck96 (changed on purpose, every live theme deck checked 26 Nov: dive text 54, deck 93); deck89 (changed on purpose, owner 25 Nov: the theme deck remade as research): deck 92; e85 (LIVE21A, the R84 decks): deck 91 (updated on purpose); e84 (LIVE20A, the R82 decks): RULES 79, PLACE_CARRY[79] = 78, EARLIER_MAX 34, deck 90, dive text 50, blog GEN 12 (updated on purpose); e83 (LIVE19A, the R81 decks): RULES 78, PLACE_CARRY[78] = 77, EARLIER_MAX 33, deck 89, dive text 49, blog GEN 11 (updated on purpose); e82 (LIVE18A, the R80 decks): RULES 77, PLACE_CARRY[77] = 76, EARLIER_MAX 32, deck 88, dive text 48 (updated on purpose); e81 (LIVE17A, the R79 decks): RULES 76, PLACE_CARRY[76] = 75, EARLIER_MAX 31, deck 87, dive text 47 (updated on purpose); e80 (LIVE16A, the R78 decks): RULES 75, PLACE_CARRY[75] = 74, EARLIER_MAX 30, deck 86, dive text 46 (updated on purpose); e79 (the live R77 decks): RULES 74, PLACE_CARRY[74] = 73, EARLIER_MAX 29, deck 85, dive text 45 (updated on purpose); e78 (the live R76 decks): RULES 73, PLACE_CARRY[73] = 72, EARLIER_MAX 28, deck 84, dive text 44 (updated on purpose); e77 (the live R76 decks): RULES 72, PLACE_CARRY[72] = 71, EARLIER_MAX 27, deck 83, dive text 43 (updated on purpose); fix20 (the live R75 decks): deck 82, dive text 42 (updated on purpose); r69e (R69): RULES 71, PLACE_CARRY[71] = 70, EARLIER_MAX 26, deck 81, dive text 41 (updated on purpose); r68e (R68): deck 80, dive text 40 (updated on purpose); r67e (R67): RULES 69, PLACE_CARRY[69] = 68, EARLIER_MAX 24, deck 79, dive text 39 (updated on purpose); r66e (R66): RULES 68, PLACE_CARRY[68] = 67, EARLIER_MAX 23, deck 78, dive text 38 (updated on purpose); r65e (R65): RULES 67, PLACE_CARRY[67] = 66, EARLIER_MAX 22, deck 77, dive text 37 (updated on purpose); r64e (R64): RULES 66, PLACE_CARRY[66] = 65, EARLIER_MAX 21, deck 76, dive text 36 (updated on purpose); r63e (R63): RULES 65, PLACE_CARRY[65] = 64, EARLIER_MAX 20, deck 75, dive text 35 (updated on purpose); r62 (R62): RULES 64, PLACE_CARRY[64] = 63, EARLIER_MAX 19, deck 74, dive text 34 (updated on purpose); r60 (R60): RULES 63, PLACE_CARRY[63] = 62, EARLIER_MAX 18, deck 73, dive text 33 (updated on purpose); r59 (R59): RULES 62, PLACE_CARRY[62] = 61, EARLIER_MAX 17, deck 72, dive text 32 (updated on purpose); r582 (R58.2): RULES 61, PLACE_CARRY[61] = 60, EARLIER_MAX 16, deck 71, dive text 31 (updated on purpose); r581 (R58.1): RULES 60, PLACE_CARRY[60] = 59, EARLIER_MAX 15, deck 70, dive text 30 (updated on purpose); r58 (R58): RULES 59, PLACE_CARRY[59] = 58, EARLIER_MAX 14, deck 69, dive text 29 (updated on purpose); r572 (R57.2): RULES 58, PLACE_CARRY[58] = 57, EARLIER_MAX 13, deck 68, dive text 28 (updated on purpose); p57 (R56 review): RULES 56, PLACE_CARRY[56] = 55, deck 67, dive text 27 (updated on purpose); t56 (R55 review): RULES 55, PLACE_CARRY[55] = 54, deck 66, dive text 26 (updated on purpose); v55 (R55 review): RULES 54, PLACE_CARRY[54] = 53, deck 65, dive text 25 (updated on purpose); c54 (R53 review): RULES 53, PLACE_CARRY[53] = 52, deck 64, dive text 24 (updated on purpose); d53 (R53): RULES 52, PLACE_CARRY[52] = 51, deck 63, dive text 23 (updated on purpose); gl52 (R52): RULES 51, PLACE_CARRY[51] = 50, deck 62, dive text 22 (updated on purpose); rv51 (R51): RULES 50, PLACE_CARRY[50] = 49, deck 61, dive text 21 (updated on purpose); gl50 (R50): RULES 49, PLACE_CARRY[49] = 48, deck 60, dive text 20 (updated on purpose); ex49 (R49): RULES 48, PLACE_CARRY[48] = 47, deck 59, dive text 19, precise exclusion reasons, the business-model ranking rule (updated on purpose); vr48 (R48): figures reconciled with the year's lines before any is held, the comparison basis (updated on purpose); cl48 (R48): deck 58, dive text 18, the coverage flag row and who earns another way said in layer lines (updated on purpose); vf46 (R46): dive text 17, each checked figure's source record, net above EBITDA reconciled line by line (updated on purpose); tx2 (R45/R46): RULES 45, PLACE_CARRY[45] = 44, deck 57 (dive text 17 from vf46), the taxonomy regression guard and the screening populations (updated on purpose); c1 (R44): RULES 44, PLACE_CARRY[44] = 43, deck 56, dive text 16 (55 and 15 are R44.1's), classification coverage from evidence (updated on purpose); R44 (lane v1): deck 54, dive text 14, verification states (updated on purpose); lane d1: RULES 43, PLACE_CARRY[43] = 42, deck 53, dive text 12 (the outside review of the live R41 decks, updated on purpose); lane t1: deck 52, dive text 11 (LIVE7A, updated on purpose); R41: deck 51, coloured cells measured bold (updated on purpose); lane s3-r40: RULES 42, deck 50, dive text 10 (updated on purpose)  # (changed on purpose, deck119: dive text 62, deck 101, 3 Dec) # (changed on purpose, rel108 merging lane-acc123 and lane-deck119: dive text 63, deck 102) # (changed on purpose, deck171: deck 109, 11 Dec)
