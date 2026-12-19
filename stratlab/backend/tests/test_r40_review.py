"""Release 40 (lane s3-r40): the owner's outside review of the live Release 39 decks, each fix generic and proven on the exact replay of the
live placement inputs (tests/test_exact_replay.py, refreshed to the Release 39 inputs: the moves and drops are in its APPROVED and DROPPED).

1. "outside the the theme": the peer set's sentence said as "this theme"; a repeated word said once on the finished pages and counted, in the
   deck's gate and in scripts/deck_check.py.
2. "Online retailers and marketplaces" names both a retailer's and a platform's way of earning: it takes the online sellers of its industry.
3. A company the theme's industry brought in whose own words describe another business (propane under retail, solar under semiconductors)
   is dropped from the theme and named on its coverage.
4. A layer the split named only by how its companies earn ("Makers of their own products") is shown, never ranked.
5. Auto: Bosch and Asahi India Glass in the component suppliers' figures (one industry, kin ways of making); a market-value half showing
   fewer than SPLIT_PART companies in its figures is undone.
6. The coverage says how many companies fit none of the map's layers; deck_check flags a theme where "Other" holds over 40%."""
import importlib.util
import os
import re

from app.intel import theme_base as B
from app.intel import theme_check as C
from app.intel import theme_data as D
from tests.test_exact_replay import RECOVERED, live, now_layers, pre_map, replay
from tests.test_export import texts
from app.deckkit import fonts as deckkit_fonts  # noqa: E402  (rm199: moved out of the v1 deck modules)
from app.deckkit import text as deckkit_text  # noqa: E402  (rm199: moved out of the v1 deck modules)
from app.deckkit import versions as deckkit_versions  # noqa: E402  (rm199: moved out of the v1 deck modules)

PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "scripts", "deck_check.py")
spec = importlib.util.spec_from_file_location("deck_check_r40", PATH)
DC = importlib.util.module_from_spec(spec)
spec.loader.exec_module(DC)


def test_deck_check_counts_a_repeated_word_on_a_line_and_across_a_line_break_of_running_text():
    text = ("THEME · VALUATION\nValuation\nMedian P/E for the companies with comparable peers (own sector, similar market value: outside the\n"
            "the theme for 93)\n Of of the 12 companies\n\f")
    r = DC.check_text(text)
    assert r["counts"]["repeated"] == 2 and DC.failed(r)
    assert sorted(f["text"].split(" in: ")[0] for f in r["findings"] if f["kind"] == "repeated") == ["'Of of'", "'the the'"]
    ok = ("A\nB\n Bora Bora Resorts and R R Kabel Ltd; it had had a merger\n"
          "                                     vehicle makers\n"
          "                                                                     makers\n\f")
    assert DC.check_text(ok)["counts"]["repeated"] == 0          # a name, "had had", and another column's cell below: never counted


# ---------- 2. a layer whose name states two ways of earning ----------
def test_a_layer_name_states_each_way_of_earning_it_names():
    assert C.name_models("Online retailers and marketplaces") == {"retail", "platform"}
    assert C.name_models("Online marketplaces") == {"platform"}
    assert C.name_models("Off-price, dollar and discount store chains") == {"retail"}
    assert C.name_models("Tyre manufacturers") == set()


def test_only_online_sellers_join_the_online_layer_on_the_exact_replay():
    d = live("retail")
    # c1 (updated on purpose): in the inputs read from the live Release 43 the online sellers are in the layer of their official industry,
    # "Catalog and mail-order houses" (d1, R43 industry_group); c1 (R44) adds Caro Holdings, with no words of its own, by that industry
    was = {c["ticker"] for v in d["value_chain"] if v["layer"] == "Catalog and mail-order houses" for c in v["companies"]}
    now = {s_ for s_, x in now_layers("retail").items() if x == "Catalog and mail-order houses"}
    # lane d1 (updated on purpose): R40's nine online sellers are live since (in the inputs read from Release 41), and stay
    joined = {"CHWY", "RVLV", "SFIX", "DDL", "NXH", "AKA", "HOUR", "LITB", "QVCG"}
    assert was | {"CAHO"} == now and joined <= now
    for s_ in joined:                          # each says "online" or "e-commerce" in its own words
        assert re.search(r"\bonline\b|\be-?commerce\b", d["evidence"][s_], re.I), s_
    # the thrift chain shares its industry, not its words: it stays in "Other"; the pawnbrokers are another business (R43): out of the theme
    assert now_layers("retail")["SVV"] == "Other" and not {"FCFS", "EZPW"} & set(now_layers("retail"))


# ---------- 3. another business filed under the theme's industry ----------
def test_propane_and_heating_oil_distributors_filed_as_retail_are_another_business():
    fuel = C.model_evidence("Retail-Miscellaneous Retail", "is primarily engaged in the retail distribution of propane and related equipment sales.")
    assert C.off_industry(fuel)
    assert C.off_industry(C.model_evidence("Retail-Miscellaneous Retail", "delivers home heating oil and fuel oil to customers."))
    shop = C.model_evidence("Retail-Miscellaneous Retail", "sells propane, outdoor gear and merchandise through its 300 stores.")
    assert not C.off_industry(shop)                                             # a store chain that sells propane among its goods
    assert not C.off_industry(C.model_evidence("Utilities", "distributes propane to homes."))       # not filed as retail: not this rule


def test_another_business_is_dropped_from_the_theme_and_named_once_with_its_industry():
    # lane d1 (updated on purpose): the inputs are read from the live Release 41, whose placement already dropped R40's propane distributors
    # and solar makers (so they are on the live coverage, not in the inputs); the replay under R43 drops the retail filers of another business
    # c1 (updated on purpose): the inputs are read from the live Release 43, whose placement already dropped R40's propane distributors and
    # R43's retail filers of another business (on the live coverage, not in the inputs); the replay under R44 drops c1's five
    d = live("retail")
    live_off = d["placements"]["off_industry"]
    r43 = {"CDW", "EZPW", "FBCD", "FCFS", "IPSI", "NSIT", "TMS", "WBUY"}
    assert {x["ticker"] for x in live_off} == r43 | {"FGPR", "SPH"}
    out, _ = replay("retail", carried=True)
    off = out["placements"]["off_industry"]
    c1 = {"AMZE", "ESSI", "LIVE", "MDEX", "VIPZ"}
    assert {x["ticker"] for x in off} == c1 and not (c1 | r43 | {"FGPR", "SPH"}) & {c["ticker"] for v in out["value_chain"] for c in v["companies"]}
    m = pre_map(d, RECOVERED["origin"].get("retail"), RECOVERED["description"].get("retail"))
    m["placements"] = {"total": 96, "placed": 96, "base": 96}
    counted, _ = B.place_rest(m, d["theme"], lambda s_: d["evidence"].get(s_), ask=None, kept=d["kept"], carried=True)
    assert {k: counted["placements"][k] for k in ("total", "placed", "base")} == {"total": 91, "placed": 91, "base": 91}
    assert {x["ticker"] for x in live("semis")["placements"]["off_industry"]} == {"DQ", "TE", "TYGO", "FTCI", "SUNE", "ASTI", "MAXNQ"}
    v = {"placements": {"off_industry": [x for x in live_off if x["ticker"] in ("SPH", "FGPR")]}}


def test_a_company_the_map_named_is_never_dropped():
    vc = [{"layer": "Chip makers", "companies": [{"ticker": "SOL", "name": "Sol", "industry": "Semiconductors & Related Devices"}]},
          {"layer": "Other", "official": True, "basis": "rest", "companies": [{"ticker": "PV", "name": "PV", "industry": "Semiconductors"}]}]
    ev = {"SOL": "Industry: Semiconductors. Makes solar modules.", "PV": "Industry: Semiconductors. Makes solar modules."}
    out, off = B.without_off_industry(vc, {"PV"}, ev.get)
    assert [x["ticker"] for x in off] == ["PV"] and [v["layer"] for v in out] == ["Chip makers"]          # "Other" left empty: dropped
    assert out[0]["companies"][0]["ticker"] == "SOL"


# ---------- 4. a layer named only by how its companies earn ----------
def test_a_split_layer_named_by_how_its_companies_earn_is_shown_never_ranked():
    out, _ = replay("semis", carried=True)
    makers = next(v for v in out["value_chain"] if v["layer"] == "Makers of their own products")
    assert makers["model"].get("by_how") and makers.get("by_model")
    assert not any((v.get("model") or {}).get("by_how") for v in out["value_chain"] if not v.get("by_model"))
    assert not D.headline_ok(12, 12, makers["model"]) and D.headline_ok(12, 12, {**makers["model"], "by_how": False})

    def blk(name, e, how=False):
        cos = [{"symbol": f"{name}{i}", "status": "core", "year": "Dec 2025"} for i in range(6)]
        return {"layer": name, "n": 6, "revenue": 100.0, "companies": cos, "stats": {"ebitda": {"n": 6, "median": e}, "net": None, "roce": None},
                "model": {"id": "manufacturing", "family": "making", "line": "", **({"by_how": True} if how else {})}}
    ch = D.chain_table([blk("Analog chips", 30.0), blk("Power chips", 20.0), blk("Makers of their own products", 45.0, how=True)])
    assert ch["highest"] == "Analog chips" and set(ch["compared"]) == {"Analog chips", "Power chips"}
    assert ch["line"].endswith("Shown, not ranked: Makers of their own products (45.0%), a group by how they earn, of different businesses.")
    assert ch["line"].startswith("Median EBITDA margin is highest in") and "among the 2 layers with at least 5 companies with the figure and one kind of business." in ch["line"]  # r69e (LIVE13A-009, updated on purpose): the finding first, the layers it ranks after it


# ---------- 5. auto ----------
def test_bosch_and_asahi_are_in_the_component_layer_s_figures():
    out, _ = replay("auto", carried=True)
    rows = {c["ticker"]: c for v in out["value_chain"] if v["layer"].startswith("Component and systems suppliers") for c in v["companies"]}
    for s_ in ("BOSCHLTD", "ASAHIINDIA"):
        assert rows[s_]["model"] == "manufacturing" and not rows[s_].get("model_out")
    # a company of another business is never counted for its kin: a solar maker filed as semiconductors in a makers' layer stays out
    vc = [{"layer": "Chip makers", "companies": [{"ticker": f"P{i}", "industry": "Semis"} for i in range(4)] + [{"ticker": "SOL", "industry": "Semis"}]}]
    ev = {**{f"P{i}": "Industry: Semis. Designs and sells parts." for i in range(4)}, "SOL": "Industry: Semiconductors. Makes solar modules."}
    got = B.by_model(vc, {**{f"P{i}": "components" for i in range(4)}, "SOL": "manufacturing"}, "Chips", evidence_of=ev.get)
    assert next(c for c in got[0]["companies"] if c["ticker"] == "SOL").get("model_out") == "other"


def test_a_half_showing_fewer_than_split_part_companies_in_its_figures_is_undone():
    out, _ = replay("auto", carried=True)
    fm, _ = B.for_figures(out)
    shown = {c["ticker"] for v in fm["value_chain"] for c in v["companies"]}
    small = next(v for v in out["value_chain"] if v["layer"] == "Component and systems suppliers (smaller)")
    assert len(small["companies"]) == 69 and len([c for c in small["companies"] if c["ticker"] in shown]) == 1          # why: the figures' cap
    got = B.unsplit_unshown(out["value_chain"], shown)
    layers = [v["layer"] for v in got if v["layer"].startswith("Component and systems suppliers")]
    assert layers == ["Component and systems suppliers"]
    bank, _ = replay("bank", carried=True)                 # both halves show 5: kept
    every = {c["ticker"] for v in bank["value_chain"] for c in v["companies"]}
    assert B.unsplit_unshown(bank["value_chain"], every) == bank["value_chain"]


# ---------- 6. "Other" counted on the coverage ----------
def test_the_coverage_says_how_many_companies_fit_none_of_the_map_s_layers_and_deck_check_flags_over_40_percent():
    low = DC.check_text("A\nB\n In no layer   40 of 100   companies fit none of the map's layers (in “Other”)\n\f")
    high = DC.check_text("A\nB\n In no layer   50 of 100   companies fit none of the map's layers (in “Other”)\n\f")
    assert low["counts"]["other>40%"] == 0 and high["counts"]["other>40%"] == 1
    assert not DC.failed(high) and DC.failed(high, strict=True)
    assert "50 of 100 companies fit none of the map's layers (50%)" in DC.report({"d": high})


# ---------- the deck's cache key (another lane's finding) ----------
def test_the_deck_s_cache_key_changes_with_the_dive_text_and_the_sector_figure_rules(monkeypatch):
    from datetime import date

    from app.intel import sector_metrics as S
    from app.intel import theme_routes as TR
    args = ("IN", "Automotive", "pdf", date(2026, 11, 12), 1, False, (True, False), 0)
    key = TR.deck_key(*args)
    assert key == ("IN", "automotive", "pdf", "2026-11-12", 1, False, (True, False), B.RULES, deckkit_versions.THEME_DECK_VERSION,
                   f"td{D.DIVE_TEXT}", f"sm{S.VERSION}", 0)
    monkeypatch.setattr(D, "DIVE_TEXT", D.DIVE_TEXT + 1)
    assert TR.deck_key(*args) != key
    monkeypatch.setattr(D, "DIVE_TEXT", D.DIVE_TEXT - 1)
    assert TR.deck_key(*args) == key
    monkeypatch.setattr(S, "VERSION", S.VERSION + 1)
    assert TR.deck_key(*args) != key

