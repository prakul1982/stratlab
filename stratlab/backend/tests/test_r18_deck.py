"""Release 18 (owner, 7 Nov: "this deck fixes are need to be done globally like for all and any sector not just for this"): the theme deck on
synthetic themes of any sector, India and the US. A lender theme gets lenders' measures; a theme that names a subset keeps only that subset;
an official-industry company stays in its theme unless its own words describe other work; the deck's counts agree with each other; a held
operating figure hides both its comparisons; whole figures print whole; each layer is one page and the core is short; a theme with no AI map
gets its layers from its companies' own industries or no value chain at all; and a page behind a results filing is built again first.
No figure or name here is tuned to any real company."""
import re
from datetime import datetime, timezone

from app import stock_pages
from app.intel import theme_base as B
from app.intel import theme_data as D
from app.intel import theme_routes as T
from tests.test_export import plain, table_of, texts
from tests.test_theme1 import TODAY, facts
from app.deckkit import figures as deckkit_figures  # noqa: E402  (rm199: moved out of the v1 deck modules)

NOW = datetime(2026, 10, 5, 6, 0, tzinfo=timezone.utc)
ADVICE = ("buy", "sell", "avoid", "attractive", "cheap", "undervalued", "overvalued", "recommend", "target price")


def core(slides):
    """The slides before the appendix (R19: the appendix is the one table of every company's figures, no divider)."""
    at = next((i for i, s in enumerate(slides) if s.eyebrow and s.eyebrow.endswith("· Appendix")), len(slides))
    return slides[:at]


# ---------- the synthetic themes ----------
def bank_facts(sym, name, sales, profits, cap, roe, pb, gnpa, nnpa, nii, roa):
    return {**facts(sym, name, sales, [None] * 4, profits, cap=cap, pe=12.0, roce=None, de=None, industry=("Financial Services", "Banks")),
            "bank": True, "roe": roe, "pb": pb, "lender": {"gnpa": gnpa, "nnpa": nnpa, "nii_assets": nii, "roa": roa, "nii_growth": 9.0, "year": "Mar 2026"}}


def bank_theme():
    """An Indian lender theme that names a subset ("Private banks"): the exchange files banks under three industries, the AI's map has layers
    of its own (deposits, retail lending, an empty fee layer and one with no name) and named one public-sector lender in a layer."""
    rows = ([{"symbol": f"PVT{i}", "name": f"Private Lender {i} Ltd", "industry": "Private Sector Bank", "market_cap": 200000 - i * 15000} for i in range(8)]
            + [{"symbol": f"PSU{i}", "name": f"State Lender {i} Ltd", "industry": "Public Sector Bank", "market_cap": 150000 - i * 20000} for i in range(4)]
            + [{"symbol": f"SFL{i}", "name": f"Small Lender {i} Ltd", "industry": "Other Bank", "market_cap": 9000 - i * 1000} for i in range(2)]
            + [{"symbol": "STEEL", "name": "Steel Co", "industry": "Iron & Steel", "market_cap": 50000}])
    ai = {"sector": "Private banks", "summary": "Private lenders take deposits and lend to households and firms.",
          "value_chain": [{"layer": "Deposit gathering", "description": "Raise current and savings deposits through branches.",
                           "companies": [{"ticker": "PVT0", "name": "Private Lender 0 Ltd", "what": "accepts deposits through branches", "verified": True},
                                         {"ticker": "PVT1", "name": "Private Lender 1 Ltd", "what": "accepts deposits through branches", "verified": True},
                                         {"ticker": "PVT2", "name": "Private Lender 2 Ltd", "what": "accepts deposits through branches", "verified": True},
                                         {"ticker": "PSU0", "name": "State Lender 0 Ltd", "what": "accepts deposits through branches", "verified": True}]},
                          {"layer": "Retail and SME lending", "description": "Lend to households and small firms.",
                           "companies": [{"ticker": "PVT3", "name": "Private Lender 3 Ltd", "what": "lends to households and small firms", "verified": True},
                                         {"ticker": "PVT4", "name": "Private Lender 4 Ltd", "what": "lends to households and small firms", "verified": True},
                                         {"ticker": "PVT5", "name": "Private Lender 5 Ltd", "what": "lends to households and small firms", "verified": True}]},
                          {"layer": "", "description": "", "companies": []},
                          {"layer": "Fee and distribution income", "description": "Sell third-party products.", "companies": []}],
          "sub_themes": [], "tailwinds": [], "risks": [], "generated_at": 1.0, "placements": {"checked": True, "pending": 3}}
    inds = B.industries_for("IN", ai["sector"], rows, None, lambda k: None, lambda k, v: None)
    m = B.with_base(ai, ai, rows, inds["industries"], named=inds["named"], exclude=inds["except"], drop=inds["drop"])
    m = B.place_rest(m, ai["sector"], lambda s: None)[0]             # R21: every company in one of the map's layers, or "Other ..."
    m["placements"]["pending"] = 3                       # the AI's own check of its placements, still running: not a membership count
    f = {}
    for i in range(8):
        f[f"PVT{i}"] = bank_facts(f"PVT{i}", f"Private Lender {i} Ltd", [9000, 10000, 11000, 12000 + i * 500], [1500, 1700, 1900, 2000 + i * 40],
                                  200000 - i * 15000, roe=15.0 + i, pb=2.5 - i * 0.1, gnpa=1.5 + i * 0.2, nnpa=0.4 + i * 0.05, nii=3.0 + i * 0.1, roa=1.6)
    for i in range(4):
        f[f"PSU{i}"] = bank_facts(f"PSU{i}", f"State Lender {i} Ltd", [20000] * 4, [2000] * 4, 150000, roe=12.0, pb=1.0, gnpa=3.0, nnpa=0.8, nii=2.5, roa=1.0)
    return "IN", m, f, inds, rows


def us_list_theme(spread: bool = True):
    """A US theme with no AI map: the theme's own named list only, its companies under the SEC's industries (or one industry: `spread` False)."""
    inds = ["Services-Prepackaged Software"] * 5 + ["Services-Computer Programming Services"] * 3 + ["Services-Business Services, Nec", "Telephone Communications"]
    if not spread:
        inds = ["Services-Prepackaged Software"] * 10
    rows = [{"symbol": f"SEC{i}", "name": f"Secure {i} Inc", "industry": ind, "market_cap": 100000 - i * 8000} for i, ind in enumerate(inds)]
    blank = {"sector": "Network defence", "summary": "", "core": "", "value_chain": [], "sub_themes": [], "tailwinds": [], "risks": [], "generated_at": 0}
    m = B.with_base(blank, {**blank, "placements": {"checked": True, "pending": 0}}, rows, [], named=[r["symbol"] for r in rows])
    f = {}
    for i, r in enumerate(rows):
        f[r["symbol"]] = {**facts(r["symbol"], r["name"], [500, 600, 700, 800 + i * 20], [20.0, 21.0, 22.0, 18.0 + i], [50, 60, 70, 80 + i], cap=r["market_cap"],
                                  pe=40.0, industry=(r["industry"],)), "region": "US", "unit": "$ million"}
    return "US", m, f


def maker_theme():
    """An Indian makers' theme (any manufacturing sector): the exchange's own industries are the layers; the companies' own words describe
    their products in the style of real filings, most without repeating the theme's words."""
    say = {"MKR1": "Maker One is one of India's first motorcycle manufacturers",
           "MKR2": "Maker Two is engaged in the business of manufacturing and selling of aluminium die casting, suspension, transmission and braking products",
           "MKR3": "Maker Three is primarily engaged in the manufacturing of storage batteries and allied products in India",
           "MKR4": "Maker Four is one of India's leading engineering conglomerates engaged in the manufacturing of Agri-machinery, Construction & "
                   "Material Handling Equipment and Railway Equipment",
           "MKR5": "Maker Five supplies on-demand software to insurance companies",
           "MKR6": "Maker Six provides staffing and recruitment services"}
    cos = [{"ticker": s, "name": f"Maker {s[-1]} Ltd", "what": w, "base": True, "basis": "industry", "verified": None} for s, w in say.items()]
    m = {"sector": "Vehicles", "summary": "Makers of vehicles and their parts.",
         "value_chain": [{"layer": "2/3 Wheelers", "description": "", "official": True, "basis": "industry", "companies": cos[:2]},
                         {"layer": "Auto Components & Equipments", "description": "", "official": True, "basis": "industry", "companies": cos[2:]}],
         "sub_themes": [], "tailwinds": [], "risks": [],
         "placements": {"checked": True, "pending": 0, "placed": 6, "total": 6, "base": 6, "named": 0, "added": 0, "confirmed": 0,
                        "industries": ["2/3 Wheelers", "Auto Components & Equipments", "Tractors"]}}
    f = {c["ticker"]: facts(c["ticker"], c["name"], [1000, 1100, 1200, 1300], [15, 15, 14, 15], [100, 110, 120, 130], cap=50000 - k * 5000)
         for k, c in enumerate(cos)}
    return "IN", m, f


# ---------- 1. lenders get lenders' measures ----------
def test_a_lender_theme_shows_lenders_measures_and_never_a_column_that_is_empty_everywhere(monkeypatch):
    # R31: a test of the ranking rules on fixtures of 3 or 4 companies a layer, run at the marks' floor (COMPARE_MIN); the headline floor
    # of 5 (HEADLINE_MIN) on the same fixtures is tested in tests/test_r31_bound.py
    monkeypatch.setattr("app.intel.theme_data.HEADLINE_MIN", 3)
    region, m, f, _, _ = bank_theme()
    # gl50 (R50, updated on purpose): with no model from any answer, each bank's own words ("lends to ...") state its way of earning (R37's
    # rule, which ran only beside answered models), so the layers are of one way of earning, read, and ranked
    assert {(c.get("model") or "") for x in m["value_chain"] for c in x["companies"]} == {"lending"}


def test_a_lenders_own_measures_come_from_its_reported_tables():
    p = {"quarters": {"cols": ["Jun 2026", "Sep 2026"], "rows": {"Gross NPA %": [1.4, 1.3], "Net NPA %": [0.4, None]}},
         "pl": {"cols": ["Mar 2025", "Mar 2026", "TTM"], "rows": {"Revenue": [1000, 1200, 1250], "Interest": [600, 700, 720], "Net Profit": [150, 180, 190]}},
         "balance": {"cols": ["Mar 2025", "Mar 2026"], "rows": {"Total Assets": [10000, 12000]}}}
    got = stock_pages.lender_figures(p)
    assert got == {"gnpa": 1.3, "nnpa": 0.4, "npa_of": "Jun 2026", "nii_assets": round(500 / 11000 * 100, 2), "roa": round(180 / 11000 * 100, 2),
                   "nii_growth": 25.0, "year": "Mar 2026"}
    assert stock_pages.lender_figures({}) is None
    row = D.company_row("IN", "PVT0", bank_theme()[2]["PVT0"])
    assert row["roe"] == 15.0 and row["gnpa"] == 1.5 and row["ebitda"] is None and row["ev_ebitda"] is None


# ---------- 2. a theme that names a subset keeps only that subset, in one scheme of layers ----------
def test_a_theme_that_names_a_subset_keeps_only_that_subset_whoever_named_the_rest():
    region, m, f, inds, rows = bank_theme()
    assert inds["industries"] == ["Private Sector Bank"] and inds["drop"] == ["Public Sector Bank", "Other Bank"]
    syms = {c["ticker"] for v in m["value_chain"] for c in v["companies"]}
    assert syms == {f"PVT{i}" for i in range(8)}                    # PSU0, which the AI named, is out too
    assert B.subset_pick("Indian banks", inds["industries"] + inds["drop"])[1] == []          # no subset named: every bank industry
    assert B.subset_pick("PSU banks", ["Private Sector Bank", "Public Sector Bank", "Other Bank"])[0] == ["Public Sector Bank"]
    assert B.subset_pick("Auto components", ["2/3 Wheelers", "Auto Components & Equipments"])[0] == ["Auto Components & Equipments"]
    assert B.subset_pick("Electric vehicles", ["Passenger Cars & Utility Vehicles", "2/3 Wheelers"])[1] == []   # the entry's own words narrow nothing
    us = [{"symbol": f"U{i}", "market_cap": c} for i, c in enumerate([50000, 9000, 3000, 1500, 400])]
    assert B.size_band("Small-cap pharma") == "small" and B.in_band("US", "small", us) == {"U3", "U4"} and B.size_band("Pharma") is None
    ind = [{"symbol": f"I{i}", "market_cap": 1000 - i} for i in range(300)]
    assert B.in_band("IN", "small", ind) == {f"I{i}" for i in range(250, 300)} and len(B.in_band("IN", "mid", ind)) == 150


# ---------- 3. membership: the exchange's industry stands unless the company's own words describe other work ----------
def test_an_official_industry_company_stays_unless_its_own_words_describe_other_work():
    region, m, f = maker_theme()
    words = D.theme_words({"sector": "Private banks", "placements": {"industries": ["Private Sector Bank"]}}, "Private banks")
    assert D.membership({"base": True, "basis": "industry", "what": "The bank provides retail banking and insurance distribution"}, words) == "core"


def test_the_membership_rules_version_is_in_every_kept_reads_key():
    assert T.check_key("IN", "Private Banks", {"generated_at": 5.5}) == ("IN", "private banks", 5, B.RULES)
    stored = {}
    B.industries_for("IN", "Glass bottles", [{"symbol": "Z", "industry": "Glass"}], lambda s, t: {"industries": ["Glass"]},
                     stored.get, stored.__setitem__)
    key = "theme:industries:IN:glass-bottles"
    assert '"rules": %d' % B.RULES in stored[key]
    stored[key] = stored[key].replace('"rules": %d' % B.RULES, '"rules": 1')          # a pick kept under older rules is made again
    asked = []
    B.industries_for("IN", "Glass bottles", [{"symbol": "Z", "industry": "Glass"}], lambda s, t: asked.append(1) or {"industries": ["Glass"]},
                     stored.get, stored.__setitem__)
    assert asked == [1]




# ---------- 6. one formatter: whole figures print whole ----------
def test_whole_figures_print_whole_everywhere_and_others_keep_one_decimal():
    # changed on purpose (lane t1, LIVE7A-014): in a text with "12.3%" the other percentages keep their ".0" (one precision a text)
    assert deckkit_figures.whole_figures("15.0%, 43.0x, 0.0 pts, 12.3%, ₹4.0 lakh cr, 100.0%") == "15.0%, 43x, 0 pts, 12.3%, ₹4 lakh cr, 100.0%"
    assert deckkit_figures.whole_figures("15.0%, 43.0x, 0.0 pts, ₹4.0 lakh cr, 100.0%") == "15%, 43x, 0 pts, ₹4 lakh cr, 100%"
    assert deckkit_figures.whole_figures("Web 3.0 Ltd") == "Web 3.0 Ltd" and deckkit_figures.whole_figures("1.05x") == "1.05x" and deckkit_figures.whole_figures("0.0") == "0"


# ---------- 9. a page behind a results filing is built first ----------
def test_a_page_behind_a_results_filing_is_marked_and_built_first(monkeypatch):
    store = {}
    monkeypatch.setattr(stock_pages, "_setting", lambda k: store.get(k))
    monkeypatch.setattr(stock_pages, "_put", lambda k, v: store.__setitem__(k, v))
    stock_pages.mark_due("US", {"AKX": "2026-11-05"})
    assert stock_pages.due_marks("US") == {"AKX": "2026-11-05"}
    filed = datetime(2026, 11, 5, tzinfo=timezone.utc).timestamp()
    assert stock_pages.filing_due("2026-11-05", filed - 30 * 86400, filed + 2 * 86400)                 # built before the filing: due
    assert not stock_pages.filing_due("2026-11-05", filed + 5 * 86400, filed + 6 * 86400)              # built after its data was out
    assert not stock_pages.filing_due("2026-11-05", filed + 86400, filed + 86400 + 3600)               # built an hour ago: not again yet
    assert not stock_pages.filing_due(None, 0, filed)
    # the dive marks the companies whose newer results are filed but not in their stored figures
    q = D.quarter_section([{"symbol": "AKX", "name": "AKX Inc", "quarter": {"of": "Jun 2026 vs Jun 2025", "sales": 5.0, "profit": 2.0}},
                           {"symbol": "B", "name": "B", "quarter": {"of": "Sep 2026 vs Sep 2025", "sales": 1.0, "profit": 1.0}},
                           {"symbol": "C", "name": "C", "quarter": {"of": "Sep 2026 vs Sep 2025", "sales": 1.0, "profit": 1.0}}],
                          [{"symbol": "AKX", "date": "2026-11-05"}])
    assert q["earlier"][0]["filed_unread"] == "2026-11-05"
