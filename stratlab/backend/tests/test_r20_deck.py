"""Release 20 (owner, 7 Nov: "fixes must be global, not for these three decks"): every rule of the theme deck checked across many synthetic themes
of different shapes, India and the US: an insurer and NBFC theme, IT services, pharma with a demerger, a US theme with an AI map of five layers,
and edge cases (one company in a layer, a layer of loss-makers, a theme where most companies have no figures, a long theme of 60 companies),
beside the earlier ones (packaging, US payments, private banks, US named lists, makers, the every-part fixture). Facts only: no figure or
name is tuned to a real company."""
import re
import threading
from datetime import datetime, timezone

import pytest

from app import stock_pages
from app.intel import theme_base as B
from app.intel import theme_data as D
from app.intel import theme_routes as T
from tests.test_export import plain, table_of, texts
from tests.test_r17_fixes import theme_a, theme_b
from tests.test_r18_deck import NOW, bank_facts, bank_theme, maker_theme, us_list_theme
from tests.test_theme1 import TODAY, facts
from app.deckkit import text as deckkit_text  # noqa: E402  (rm199: moved out of the v1 deck modules)

IMPORTANT = ("table", "hbars", "columns", "lines", "cards", "stats", "flow")


def co(sym, name, what="", industry="", base=True, verified=True):
    return {"ticker": sym, "name": name, "what": what, "industry": industry, "base": base, "basis": "industry" if base else "added", "verified": verified}


def placements(n):
    return {"checked": True, "pending": 0, "placed": n, "total": n, "base": n, "named": 0, "added": 0, "confirmed": 0}


# ---------- the new synthetic themes ----------
def nbfc_theme():
    """India, lender-like but no bank: vehicle and housing financiers and life insurers, in the AI's own layers."""
    groups = {"Vehicle finance": ("VF", "Non Banking Financial Company (NBFC)", 3), "Housing finance": ("HF", "Housing Finance Company", 3),
              "Life insurance": ("LI", "Life Insurance", 3)}
    m = {"sector": "Lenders and insurers", "summary": "Non-bank lenders and insurers.", "value_chain": [], "sub_themes": [], "tailwinds": [], "risks": [],
         "placements": placements(9), "generated_at": 1.0}
    f = {}
    for layer, (p_, ind, n) in groups.items():
        cos = [co(f"{p_}{i}", f"{layer.split()[0]} Fin {i} Ltd", f"provides {layer.lower()}", ind) for i in range(n)]
        m["value_chain"].append({"layer": layer, "description": f"Companies in {layer.lower()}.", "companies": cos})
        for i, c in enumerate(cos):
            lend = {"gnpa": 2.0 + i, "nnpa": 1.0, "nii_assets": 6.0 + i * 0.5, "roa": 2.5} if p_ != "LI" else {"roa": 1.0}
            f[c["ticker"]] = {**facts(c["ticker"], c["name"], [3000, 3400, 3900, 4500 + i * 200], [None] * 4, [600, 700, 800, 900 + i * 30],
                                      cap=80000 - i * 9000, pe=22.0, roce=None, de=None), "bank": True, "roe": 14.0 + i * 2, "pb": 3.0 - i * 0.3,
                              "lender": lend}
    return "IN", m, f


def it_theme():
    """India, asset-light: the exchange's two IT industries are the layers; high returns, margins filed with decimals."""
    soft = [co(f"SW{i}", f"Soft {i} Ltd", "provides software and consulting services", "Computers - Software & Consulting") for i in range(5)]
    ites = [co(f"BP{i}", f"Process {i} Ltd", "provides business process services", "IT Enabled Services") for i in range(3)]
    m = {"sector": "IT services", "summary": "Software and IT-enabled services exporters.", "sub_themes": [], "tailwinds": [], "risks": [],
         "value_chain": [{"layer": "Computers - Software & Consulting", "official": True, "basis": "industry", "description": "", "companies": soft},
                         {"layer": "IT Enabled Services", "official": True, "basis": "industry", "description": "", "companies": ites}],
         "placements": {**placements(8), "industries": ["Computers - Software & Consulting", "IT Enabled Services"]}}
    f = {}
    for i, c in enumerate(soft + ites):
        f[c["ticker"]] = facts(c["ticker"], c["name"], [5000, 5600, 6100, 6700 + i * 100], [24.5, 25.1, 23.8, 22.4 + i * 0.7], [800, 900, 950, 1000 + i * 20],
                               cap=200000 - i * 15000, pe=28.0 + i, roce=38.0 + i, latest_yoy={"of": "Sep 2026 vs Sep 2025", "sales": 6.0 + i, "profit": 4.0 - i, "basis": "quarter"})
    return "IN", m, f


def pharma_theme():
    """India, pharmaceuticals and biotech, a demerger in one company's stored corporate actions."""
    ph = [co(f"PH{i}", f"Pharma {i} Ltd", "manufactures generic formulations for domestic and export markets", "Pharmaceuticals") for i in range(6)]
    bt = [co(f"BT{i}", f"Bio {i} Ltd", "develops biosimilars", "Biotechnology") for i in range(3)]
    m = {"sector": "Pharma", "summary": "Generic drug makers and biotech.", "sub_themes": [], "tailwinds": [], "risks": [],
         "value_chain": [{"layer": "Pharmaceuticals", "official": True, "basis": "industry", "description": "", "companies": ph},
                         {"layer": "Biotechnology", "official": True, "basis": "industry", "description": "", "companies": bt}],
         "placements": {**placements(9), "industries": ["Pharmaceuticals", "Biotechnology"]}}
    f = {}
    for i, c in enumerate(ph + bt):
        f[c["ticker"]] = facts(c["ticker"], c["name"], [2000, 2200, 2500, 2700 + i * 50], [21, 22, 20, 19 + i % 4], [300, 320, 350, 380 + i * 10],
                               cap=90000 - i * 7000, pe=30.0)
    return "IN", m, f


def pharma_actions(sym):
    return [{"kind": "demerger", "ex_date": "2025-12-01"}] if sym == "PH1" else []


def us_map_theme():
    """The US with an AI map of five business-model layers, one of them a single company, one all loss-makers; the SEC's industries differ
    inside a layer."""
    spec = {"Endpoint security": 3, "Network security": 3, "Identity": 3, "Cloud security": 3, "Security services": 1}
    inds = ["Services-Prepackaged Software", "Computer Communications Equipment", "Services-Computer Integrated Systems Design"]
    m = {"sector": "Cyber defence", "summary": "Companies that protect computers, networks and identities.", "value_chain": [], "sub_themes": [],
         "tailwinds": [], "risks": [], "placements": placements(13), "generated_at": 1.0}
    f, k = {}, 0
    for layer, n in spec.items():
        cos = [co(f"U{k + i}", f"{layer.split()[0]} Co {i}", f"sells {layer.lower()} products", inds[(k + i) % 3]) for i in range(n)]
        m["value_chain"].append({"layer": layer, "description": f"{layer} products.", "companies": cos})
        for i, c in enumerate(cos):
            loss = layer == "Cloud security"
            f[c["ticker"]] = {**facts(c["ticker"], c["name"], [800, 950, 1100, 1300 + i * 40], [-12.0 - i] * 4 if loss else [18.0, 19.5, 21.0, 22.5 + i],
                                      [-90, -80, -70, -60 - i] if loss else [90, 110, 130, 150 + i * 5], cap=60000 - (k + i) * 3000,
                                      pe=None if loss else 45.0 + i, latest_yoy={"of": "Sep 2026 vs Sep 2025", "sales": 15.0 + i, "profit": 9.0 if not loss else None,
                                                                             "basis": "quarter"}),
                              "region": "US", "unit": "$ million"}
        k += n
    return "US", m, f


def sparse_theme():
    """India, most companies with no stored figures (2 of 9 have them)."""
    cos = [co(f"SP{i}", f"Sparse {i} Ltd", "makes industrial valves", "Industrial Products") for i in range(9)]
    m = {"sector": "Valves", "summary": "", "value_chain": [{"layer": "Industrial Products", "official": True, "basis": "industry", "description": "", "companies": cos}],
         "sub_themes": [], "tailwinds": [], "risks": [], "placements": {**placements(9), "industries": ["Industrial Products"]}}
    f = {c["ticker"]: facts(c["ticker"], c["name"], [400, 420, 450, 480], [14, 14, 15, 15], [30, 32, 34, 36], cap=5000 - i * 300) for i, c in enumerate(cos[:2])}
    f.update({c["ticker"]: {**facts(c["ticker"], c["name"], [1, 1, 1, 1], [1, 1, 1, 1], [1, 1, 1, 1], cap=900), "years": [], "net_margin": None, "opm": None,
                            "roce": None, "pe": None} for c in cos[2:4]})          # stored pages with no figure in them
    return "IN", m, f


def long_theme(n=60):
    """India, 60 companies in three of the exchange's industries (the appendix's size)."""
    names = ["Cement & Cement Products", "Iron & Steel", "Civil Construction"]
    layers = []
    f = {}
    for j, ind in enumerate(names):
        cos = [co(f"L{j}{i:02d}", f"Long Registered Company Name Number {j}{i:02d} Limited", "manufactures building materials", ind) for i in range(n // 3)]
        layers.append({"layer": ind, "official": True, "basis": "industry", "description": "", "companies": cos})
        for i, c in enumerate(cos):
            f[c["ticker"]] = facts(c["ticker"], c["name"], [900, 1000, 1100, 1200 + i], [15, 16, 17, 18], [60, 70, 80, 90], cap=50000 - (j * 20 + i) * 500)
    m = {"sector": "Building materials", "summary": "Cement, steel and construction.", "value_chain": layers, "sub_themes": [], "tailwinds": [], "risks": [],
         "placements": {**placements(n), "industries": names}}
    return "IN", m, f


def _count(n):
    return f"{n} compan{'y' if n == 1 else 'ies'}"


# ---------- 1. plain names for industries shown as layers ----------
def test_industries_shown_as_layers_have_plain_names_in_both_markets():
    for raw, plain_ in (("Computer Peripheral Equipment, Nec", "Computer hardware"), ("Services-Prepackaged Software", "Software"),
                        ("Services-Business Services, Nec", "Business services"), ("Telephone Communications (No Radiotelephone)", "Telecom services"),
                        ("Services-Help Supply Services", "Help Supply Services"), ("Wholesale-Drugs Proprietaries And Druggists' Sundries",
                                                                                   "Wholesale-Drugs Proprietaries & Druggists' Sundries"),
                        ("Ship Building & Allied Services", "Shipbuilding"), ("Computers - Software & Consulting", "IT services"),
                        ("Explosives", "Explosives"), ("AUTO PARTS", "Auto Parts"), ("", "")):
        assert B.plain_industry(raw) == plain_, raw
    rows = [{"symbol": "A", "industry": "Services-Prepackaged Software", "market_cap": 10}, {"symbol": "B", "industry": "Services-Prepackaged Software", "market_cap": 5}]
    out = B.with_base({"value_chain": []}, {"value_chain": [], "sub_themes": []}, rows, ["Services-Prepackaged Software"])
    assert out["value_chain"][0]["layer"] == "Software" and out["placements"]["industries"] == ["Services-Prepackaged Software"]   # matching stays on the raw name


# ---------- 2. a lender theme keeps the AI map's own layers ----------
def test_a_lender_theme_keeps_the_maps_layers_when_the_check_empties_them():
    rows = [{"symbol": f"B{i}", "name": f"Bank {i}", "industry": "Private Sector Bank", "market_cap": 100 - i} for i in range(8)]
    ai = {"value_chain": [{"layer": "Deposit gathering", "companies": [{"ticker": f"B{i}", "name": f"Bank {i}"} for i in range(3)]},
                          {"layer": "Retail and SME lending", "companies": [{"ticker": f"B{i}", "name": f"Bank {i}"} for i in (3, 4, 5, 0)]},
                          {"layer": "Microfinance", "companies": [{"ticker": "OUT1", "name": "Another industry"}]}], "sub_themes": []}
    checked = {"value_chain": [{**x, "companies": []} for x in ai["value_chain"]], "sub_themes": []}       # every "does it do this work" said no
    out = B.with_base(ai, checked, rows, ["Private Sector Bank"])
    lay = {x["layer"]: [c["ticker"] for c in x["companies"]] for x in out["value_chain"]}
    assert lay["Deposit gathering"] == ["B0", "B1", "B2"] and lay["Retail and SME lending"] == ["B3", "B4", "B5"]      # each bank in its first layer
    assert lay["Microfinance"] == [] and lay["Private banks"] == ["B6", "B7"]                     # the rest under its industry (R21: plain name)
    keep = {x["layer"]: [c["ticker"] for c in x["companies"]] for x in B.with_base(ai, {**checked, "value_chain": [
        {**ai["value_chain"][0], "companies": [{"ticker": "B0", "verified": True}]}, {**ai["value_chain"][1], "companies": [{"ticker": "B3", "verified": True}]},
        {**ai["value_chain"][2], "companies": []}]}, rows, ["Private Sector Bank"])["value_chain"]}
    assert keep["Deposit gathering"] == ["B0"] and keep["Retail and SME lending"] == ["B3"]                            # two layers kept: the check stands
    region, m, f, _, _ = bank_theme()


def test_a_map_layer_without_a_name_is_never_drawn():
    # R20 live: the Cybersecurity map came back with four of five layers named "" ("Layer 2 ·", "lowest in (6.6%)")
    from app.intel import ai as A
    assert A.layer_name({"layer": "", "name": "Identity and access"}) == "Identity and access"
    assert A.layer_name({"layer": "  ", "title": " Endpoint  security "}) == "Endpoint security" and A.layer_name({"layer": ""}) == ""
    rows = [{"symbol": f"S{i}", "name": f"Sec {i}", "industry": "Software", "market_cap": 100 - i} for i in range(6)]
    ai = {"value_chain": [{"layer": "Network security", "companies": [{"ticker": "S0"}, {"ticker": "S1"}, {"ticker": "S2"}]},
                          {"layer": "", "companies": [{"ticker": "S3"}, {"ticker": "S4"}]}], "sub_themes": []}
    checked = {"value_chain": [{**x, "companies": [{**c, "verified": True} for c in x["companies"]]} for x in ai["value_chain"]], "sub_themes": []}
    out = B.with_base(ai, checked, rows, ["Software"])                  # a map kept in the store from before the reader's fix
    names = [x["layer"] for x in out["value_chain"]]
    assert "" not in names and all(n.strip() for n in names)
    placed = {c["ticker"] for x in out["value_chain"] for c in x["companies"]}
    assert {"S3", "S4"} <= placed                                       # its companies are still in the deck, under their industry


def test_a_deck_waits_briefly_for_the_map_and_its_check_that_are_being_written(monkeypatch):
    calls = {"n": 0}
    done = threading.Event()
    maps = [{"generated_at": 0}, {"generated_at": 5.0}]

    class R:
        @staticmethod
        def sector_map(profile, region, q, refresh):
            calls["n"] += 1
            return "IN", "x theme", maps[min(calls["n"] - 1, 1)], []

        @staticmethod
        def theme_map(profile, region, q):          # R19: the theme library's stored read first (none kept here)
            return R.sector_map(profile, region, q, False)
    monkeypatch.setattr(T, "job_of", lambda key: {"state": "running", "done": done} if key[0] == "map" else None)
    monkeypatch.setattr(T, "checked", lambda r, theme, m: {**m, "placements": {"checked": True}})
    monkeypatch.setattr(T, "with_descriptions", lambda r, m: m)
    threading.Timer(0.05, done.set).start()
    r, theme, m = T.map_for_deck(R, {}, "IN", "x theme", wait=5)
    assert m["generated_at"] == 5.0 and calls["n"] == 2


def test_deposit_growth_comes_from_the_reported_balance_sheet_and_only_where_it_is():
    p = {"pl": {"cols": ["Mar 2025", "Mar 2026"], "rows": {"Revenue": [100, 120], "Interest": [60, 70], "Net Profit": [15, 18]}},
         "balance": {"cols": ["Mar 2025", "Mar 2026"], "rows": {"Total Assets": [1000, 1200], "Deposits": [800, 900]}}}
    assert stock_pages.lender_figures(p)["deposit_growth"] == 12.5
    p["balance"]["rows"].pop("Deposits")
    assert "deposit_growth" not in stock_pages.lender_figures(p)
    region, m, f = nbfc_theme()

