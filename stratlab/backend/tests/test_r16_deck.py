"""R16 (owner, 7 Nov: the Automotive theme deck): the theme deck's generator checks its own figures, for every theme. Each check of the
handoff (THEMES-DECK-HANDOFF parts 1 to 5) on synthetic theme data: one-off earnings, broken series, operating figures held or old, one
quarter per median, false precision, mixed bases, membership, segments, peers of similar size, findings with page references, "Worth a
watch" by rule, the shorter deck, the headlines and the layout."""
import copy
import re
from datetime import date, datetime, timezone

from app.intel import theme_base as B
from app.intel import theme_data as D
from tests.test_export import plain, table_of, texts
from tests.test_theme1 import CHECKED, FACTS, TODAY, facts, src
from tests.gl50_read import blocks as read_blocks
from app.deckkit import figures as deckkit_figures  # noqa: E402  (rm199: moved out of the v1 deck modules)

NOW = datetime(2026, 11, 7, 6, 0, tzinfo=timezone.utc)
ADVICE = ("buy", "sell", "avoid", "attractive", "expensive", "cheap", "undervalued", "overvalued", "recommend", "target price")


def build(checked=None, facts_=None, **kw):
    f = {**FACTS, **(facts_ or {})}
    return D.build("IN", "Test theme", checked or CHECKED, D.Sources(TODAY, facts=f.get, index_rows=kw.pop("index_rows", lambda: []), **kw))


# ---------- part 1: data checks ----------
def test_a_net_margin_above_the_ebitda_margin_is_a_one_off_left_out_of_the_net_median_with_both_aggregates_said():
    gain = facts("GAIN", "Gain Co", [1000, 1100, 1200, 1300], [6, 6, 6, 6], [30, 30, 30, 320])      # 24.6% net on a 6% EBITDA margin
    two = {**CHECKED, "value_chain": [CHECKED["value_chain"][0], {**CHECKED["value_chain"][1], "companies": CHECKED["value_chain"][1]["companies"]
                                                                    + [{"name": "Gain Co", "ticker": "GAIN", "what": "makes cells"}]}]}
    out = build(two, {"GAIN": gain})
    cells = out["layers"][1]
    row = next(c for c in cells["companies"] if c["symbol"] == "GAIN")
    assert row["one_off"] and row["net"] > row["ebitda"]
    assert cells["one_off"] == ["GAIN"] and cells["stats"]["net"]["n"] == 2 and cells["net_all"]["n"] == 3
    ch = out["checks"]
    assert [x["symbol"] for x in ch["one_off"]] == ["GAIN"] and ch["net_with"] != ch["net_without"]
    assert not D.one_off(10, 9) and not D.one_off(-5, -1) and D.one_off(6, 24.6)


def test_the_theme_net_margin_over_time_never_carries_a_one_off_year():
    gain = facts("GAIN", "Gain Co", [1000, 1100, 1200, 1300], [6, 6, 6, 6], [30, 30, 30, 900])
    h = D.layer_history([D.company_row("IN", s, f) for s, f in (("MINEA", FACTS["MINEA"]), ("MINEB", FACTS["MINEB"]), ("GAIN", gain))])
    assert h["one_off"] == ["GAIN"] and h["net_n"] == 2 and h["n"] == 3
    assert h["net"][-1] < h["ebitda"][-1]


def test_a_demerger_or_a_new_listing_breaks_the_series_and_its_growth_is_not_worked_out():
    split = facts("SPLIT", "Split Co", [5000, 5200, 5400, 1900], [10, 10, 10, 10], [300, 300, 300, 100])      # the year after a demerger
    new = {**facts("NEWCO", "New Co", [1000], [12], [80]), "years": [{"year": "Mar 2026", "sales": 1000, "profit": 80, "opm": 12}]}
    assert D.series_break(D.company_row("IN", "SPLIT", split)) and D.series_break(D.company_row("IN", "NEWCO", new))
    assert not D.series_break(D.company_row("IN", "MINEA", FACTS["MINEA"]))
    two = {**CHECKED, "value_chain": [{**CHECKED["value_chain"][0], "companies": CHECKED["value_chain"][0]["companies"] + [
        {"name": "Split Co", "ticker": "SPLIT", "what": "mines ore"}, {"name": "New Co", "ticker": "NEWCO", "what": "mines ore"}]}, CHECKED["value_chain"][1]]}
    out = build(two, {"SPLIT": split, "NEWCO": new})
    lead = {x["symbol"]: x for x in out["sections"]["leaders"]}
    assert lead["SPLIT"]["sales_1y"] is None and lead["NEWCO"]["sales_1y"] is None and lead["MINEA"]["sales_1y"] is not None
    assert {x["symbol"] for x in out["checks"]["series"]} == {"SPLIT", "NEWCO"}
    assert out["sections"]["growth"]["aggregate"]["revenue_1y"]["n"] == 4           # the two broken series are out of the totals


BIZ = {"metric": "Total sales", "unit": "units", "span": "month", "period": "2026-10", "value": 75426, "prev": 70000, "year_ago": 60000,
       "change_prev": 7.8, "change_year": 25.7, "filed": "2026-11-01", "url": "https://example.com/f", "exchange": "NSE", "points": []}




def test_one_quarter_per_median_and_newer_results_filed_but_not_read_are_marked():
    rows = [{"symbol": f"S{i}", "name": f"Co {i}", "quarter": {"of": "Sep 2026 vs Sep 2025", "sales": 10.0 + i, "profit": 5.0}} for i in range(3)]
    rows += [{"symbol": "MM", "name": "MM Co", "quarter": {"of": "Jun 2026 vs Jun 2025", "sales": 27.8, "profit": 37.0}},
             {"symbol": "BO", "name": "BO Co", "quarter": {"of": "Jun 2026 vs Jun 2025", "sales": 22.0, "profit": -36.7}}]
    q = D.quarter_section(rows, [{"symbol": "MM", "date": "2026-11-05"}])
    assert q["quarter"] == "Sep 2026" and q["sales"]["n"] == 3 and q["sales"]["median"] == 11.0
    late = {x["symbol"]: x for x in q["earlier"]}
    assert late["MM"]["filed_unread"] == "2026-11-05" and late["BO"]["filed_unread"] is None


def test_whole_point_margins_print_without_false_precision_and_a_gap_within_rounding_is_not_called():
    assert D.pts(13.0, True) == "13%" and D.pts(-11.0, True) == "−11%"
    block = {"stats": {"ebitda": {"median": 13.0, "n": 3}}, "left_out": 0, "stats_over": "own", "companies": [1]}
    assert D.margin_line(block, 14.0) is None                                           # 1.0 point below: within the rounding of whole points
    assert D.margin_line(block, 15.5) is None          # changed on purpose (R27): the whole map's median is in no table, so never quoted
    r = D.company_row("IN", "MINEA", FACTS["MINEA"])
    assert r["ebitda_dp"] == 0 and D.company_row("IN", "MINEA", {**FACTS["MINEA"], "years": [{**y, "opm": y["opm"] + 0.4} for y in FACTS["MINEA"]["years"]]})["ebitda_dp"] == 1


def test_the_chain_names_a_highest_and_lowest_only_among_its_own_layers_of_two_or_more(monkeypatch):
    # R31: a test of the ranking rules on fixtures of 3 or 4 companies a layer, run at the marks' floor (COMPARE_MIN); the headline floor
    # of 5 (HEADLINE_MIN) on the same fixtures is tested in tests/test_r31_bound.py
    monkeypatch.setattr("app.intel.theme_data.HEADLINE_MIN", 3)
    blocks = [{"layer": "A", "n": 3, "revenue": 1, "official": False, "stats": {"ebitda": {"median": 17.0, "n": 3}}, "companies": []},
              {"layer": "B", "n": 3, "revenue": 1, "official": False, "stats": {"ebitda": {"median": 13.0, "n": 3}}, "companies": []},
              {"layer": "Official CV", "n": 2, "revenue": 1, "official": True, "stats": {"ebitda": {"median": 9.5, "n": 2}}, "companies": []},
              {"layer": "Lone", "n": 1, "revenue": 1, "official": False, "stats": {"ebitda": {"median": 30.0, "n": 1}}, "companies": []}]
    blocks = read_blocks(blocks)  # gl50 (R50, updated on purpose): the layers' way of earning read, else no layer is ranked
    c = D.chain_table(blocks)
    assert (c["highest"], c["lowest"]) == ("A", "B") and c["compared"] == ["A", "B"]
    close = [{**blocks[0], "stats": {"ebitda": {"median": 14.0, "n": 3}}}, blocks[1]]
    # changed on purpose (R17-011): a gap within the rounding is said, with the layers counted, never left to a sentence that isn't checked
    assert D.chain_table(close)["highest"] is None
    assert D.chain_table(close)["line"] == "The median EBITDA margins of the 2 layers with at least 3 companies are within 1.0 point of each other: no layer stands apart."   # R20: a base of 3; lane d1: "1 point", no layer stands apart (updated on purpose)


# ---------- part 2: classification ----------
def test_a_company_whose_own_words_dont_show_the_work_is_listed_not_confirmed_and_out_of_every_median_and_total():
    words = D.theme_words({"sector": "Automotive sector (India)", "placements": {"industries": ["Auto Components & Equipments", "Passenger Cars & Utility Vehicles"]},
                           "value_chain": [{"layer": "Vehicle assembly and brands"}], "sub_themes": [{"name": "Commercial vehicles", "detail": "Trucks and buses."}]}, "Automotive")
    assert D.membership({"base": True, "basis": "industry", "what": "Olectra makes electric buses and composite insulators"}, words) == "core"
    assert D.membership({"base": True, "basis": "industry", "what": "Ebix supplies on-demand software to insurance companies"}, words) == "unverified"
    # changed on purpose (R17-012): own words that say nothing of the work (none, or "established in 1981") leave the exchange's industry standing
    assert D.membership({"base": True, "basis": "industry", "what": ""}, words) == "core"
    assert D.membership({"base": True, "basis": "industry", "what": "The Company was established in 1981"}, words) == "core"
    assert D.membership({"base": False, "verified": True, "what": "x"}, words) == "exposure"
    assert D.membership({"base": False, "verified": False, "what": ""}, words) == "unverified"
    assert D.membership({"ticker": "OLD"}, words) == "core"                                  # a map from before the checks
    ins = facts("EBIX", "Ebix Co", [500, 600, 700, 800], [30, 30, 30, 30], [100, 120, 140, 160], cap=900000)
    layers = [{**CHECKED["value_chain"][0], "companies": [{**c, "base": True, "basis": "industry", "verified": True} for c in CHECKED["value_chain"][0]["companies"]]
               + [{"name": "Ebix Co", "ticker": "EBIX", "base": True, "basis": "industry", "verified": False, "what": "supplies insurance software"}]},
              CHECKED["value_chain"][1]]
    out = build({**CHECKED, "value_chain": layers}, {"EBIX": ins})
    mining = out["layers"][0]
    assert mining["unverified"] == ["EBIX"] and mining["n"] == 2 and mining["listed"] == 3 and mining["stats"]["ebitda"]["n"] == 2
    assert out["status"]["EBIX"] == "unverified" and out["sections"]["size"]["companies"] == 4          # out of the totals (changed on purpose, rel106 merging deck105: Reliance, a whole company with no theme segment, is listed apart, not counted: 5 → 4)
    assert "EBIX" not in [b["symbol"] for b in out["sections"]["size"]["biggest"]]


def test_a_company_runs_several_businesses_when_its_own_segments_say_so_not_by_a_list():
    row = {"symbol": "MM", "industry": ["Passenger Cars"]}
    assert D.is_diversified(row, [{"name": "Auto", "share_pct": 55}, {"name": "Farm", "share_pct": 30}, {"name": "Finance", "share_pct": 15}])
    assert not D.is_diversified({"symbol": "M&M", "industry": []}, [{"name": "Auto", "share_pct": 80}, {"name": "Farm", "share_pct": 20}])   # segments overrule the list
    assert D.is_diversified({"symbol": "X", "industry": ["Diversified"]}) and not D.is_diversified({"symbol": "X", "industry": ["Metals"]})
    out = build(segments=lambda s: [{"share_pct": 50}, {"share_pct": 50}] if s == "CELLA" else None)
    assert "CELLA" in out["company_wide"]


def test_valuation_is_set_beside_listed_companies_of_similar_market_value_with_growth_and_roce():
    # changed on purpose (R27): ten peers of the companies' own sector (the minimum), of similar value; another sector's never count
    market = [{"symbol": f"P{i}", "market_cap": 20000 + i * 1000, "pe": 10.0, "sales_cagr_3y": 5.0, "roce": 10.0, "sector": "Metals"} for i in range(10)]
    market += [{"symbol": "HUGE", "market_cap": 5_000_000, "pe": 90.0, "sales_cagr_3y": 50.0, "roce": 50.0, "sector": "Metals"},
               {"symbol": "OTHER", "market_cap": 20000, "pe": 90.0, "sales_cagr_3y": 50.0, "roce": 50.0, "sector": "Chemicals"}]
    out = build(index_rows=lambda: market)
    peers = out["sections"]["valuation"]["peers"]
    assert peers["pe"]["peers"] == 10.0 and peers["pe"]["premium"] > 0 and peers["roce"]["peers"] == 10.0 and peers["sales_3y"]["peers"] == 5.0
    pp = peers["pe"]
    # changed on purpose (R18): one formatter, whole figures print whole (21x, 110%, 10x)
    w = deckkit_figures.whole_figures
    # changed on purpose (R27): the peer set is said and is the companies' own sector of similar value; never the whole market
    # changed on purpose (R35): the line names the close its prices are of (the peers' and the companies' own latest price day)
    assert pp["as_of"] == "2026-10-05" and pp["symbols_n"] == 10 and pp["symbols"] == sorted(f"P{i}" for i in range(10))
    assert pp["premium"] == round((pp["theme"] / pp["peers"] - 1) * 100, 1)        # the ratio of the two medians the table shows
    # R27: the same companies against peers with no sector (no comparable set): counted, never compared with the whole market
    bare = build(index_rows=lambda: [{k: x for k, x in m.items() if k != "sector"} for m in market])["sections"]["valuation"]["peers"]
    assert bare["pe"]["n"] == 0 and bare["pe"]["none"] >= 1 and "market" not in bare["pe"]["sets"]


def test_red_flags_are_said_once_a_rights_issue_is_a_corporate_action_and_an_auditor_resigning_comes_first():
    items = [{"symbol": "OLA", "at": "2026-10-07", "category": "fund_raise", "label": "Rights issue (fund raise)"},
             {"symbol": "OLA", "at": "2026-10-07", "category": "fund_raise", "label": "Rights issue (fund raise)"},
             {"symbol": "APL", "at": "2026-10-06", "category": "resign", "label": "Director or key officer resigned"},
             {"symbol": "APL", "at": "2026-10-06", "category": "resign", "label": "Director or key officer resigned"},
             {"symbol": "TML", "at": "2026-10-31", "category": "auditor", "label": "Auditor resigned"}]
    flags = D.flagged_rows(items, {})
    assert [(x["symbol"], x["label"]) for x in flags] == [("TML", "Auditor resigned"), ("APL", "Director or key officer resigned")]
    assert [x["symbol"] for x in D.fund_raises(items, {})] == ["OLA"]


def test_quote_pages_picks_and_other_markets_headlines_are_left_out():
    # LIVE6-018 (updated on purpose): a headline is kept only with its source
    keep = [{"headline": "Mahindra & Mahindra Q2 results: Farm equipment revenue grows", "company": "M&M", "source": "Paper"},
            {"headline": "Skoda Auto Volkswagen India cedes land for crash test site", "company": None, "source": "Paper"},
            {"headline": "Press Release", "company": "Tata Motors", "source": "Exchange filing"}]
    drop = [{"headline": "Mahindra & Mahindra Share Price - Live NSE: M&M Stock Price & Chart", "company": "M&M"},
            {"headline": "MAHINDRA & MAHINDRA LTD Option Chain - Live", "company": "M&M"},
            {"headline": "13,613 Put Contracts at Rs 3,000 Strike on Mahindra & Mahindra Ltd", "company": "M&M"},
            {"headline": "Diwali Stock Picks 2026: L&T, Adani Power, Maruti Suzuki India", "company": "Maruti"},
            {"headline": "Maruti Suzuki India Ltd Shows Mixed Technical Signals Amid Price Momentum Shift", "company": "Maruti"},
            {"headline": "Mexico's Automotive Sector Gains Tax Relief Under 2027 Plan", "company": None},
            {"headline": "Schaeffler to Cut Further 3,460 Jobs in Europe as Auto Industry Deteriorates", "company": None}]
    assert all(D.headline_kept(x, "IN") for x in keep)
    assert not any(D.headline_kept(x, "IN") for x in drop)


def test_what_a_company_does_is_a_business_sentence_never_a_heading_a_glued_word_or_a_sales_line():
    assert B.one_line("**Company Overview ** Steel Strips Wheels Ltd was incorporated in 1985. It manufactures steel wheels for cars.") == "It manufactures steel wheels for cars"
    assert B.one_line("Incorporatedin1994, Uniparts India provides engineering systems to off-highway vehicles.") == "Uniparts India provides engineering systems to off-highway vehicles"
    assert B.one_line("Hero MotoCorp, the world's largest maker of motorcycles, reported total dispatches of 7,34,403 units in October 2026. "
                      "Hero MotoCorp makes motorcycles and scooters.") == "Hero MotoCorp makes motorcycles and scooters"
    assert B.one_line("Incorporated in 1983, RACL Geartech Ltd manufactures automotive gears Business Overview: RACL makes gears.") == "RACL Geartech Ltd manufactures automotive gears"
    long = B.one_line("It makes " + "fuel injection systems, power tools, " * 12)
    assert long.endswith("…") and not long[:-1].endswith(("sys", "too"))                     # cut at a word, with an ellipsis

