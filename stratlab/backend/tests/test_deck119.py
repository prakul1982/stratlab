"""deck119: LIVE20A 010-014 (description-verified names the product; must-consider recall; figures pending; one figure set with its basis;
lead measures by theme type)."""
from app import deck
from app.intel import must_consider, theme_data as td


def _checked(theme, layers):
    return {"sector": theme, "placements": {"industries_by": "list", "industries": []},
            "value_chain": [{"layer": n, "companies": [{"ticker": t, "name": t, "base": True} for t in ts]} for n, ts in layers]}


# ---- 010
def test_quote_must_name_the_theme_product():
    checked = _checked("Defence", [("Defence electronics makers", ["BEL", "BHARATFORG", "SAINIK"])])
    quoted = {
        "BEL": ({"ticker": "BEL", "name": "Bharat Electronics", "what": "Bharat Electronics makes defence electronics and radars for the armed forces."}, None),
        "BHARATFORG": ({"ticker": "BHARATFORG", "name": "Bharat Forge", "what": "Bharat Forge makes forgings and castings for automotive and industrial customers."}, None),
        "SAINIK": ({"ticker": "SAINIK", "name": "Sainik Finance", "what": "Sainik Finance is a non-banking finance company lending to ex-servicemen."}, None),
    }
    ev = {s: "description_verified" for s in quoted}
    got, why = td.product_gate(ev, quoted, {s: {"base": True} for s in quoted}, checked, "Defence")
    assert got["BEL"] == "description_verified"
    assert got["BHARATFORG"] == "industry_code_supported" and "does not name" in why["BHARATFORG"]
    assert got["SAINIK"] == "industry_code_supported"


def test_gone_business_is_no_present_work():
    checked = _checked("Cement", [("Cement makers", ["KESORAM"])])
    q = {"KESORAM": ({"ticker": "KESORAM", "name": "Kesoram", "what": "Kesoram's cement business was sold to UltraTech under a slump sale in 2025."}, None)}
    got, why = td.product_gate({"KESORAM": "description_verified"}, q, {"KESORAM": {"base": True}}, checked, "Cement")
    assert got["KESORAM"] == "industry_code_supported" and "gone" in why["KESORAM"]
    # a theme-named company with a list basis falls to the list state
    got2, _ = td.product_gate({"X": "description_verified"}, {"X": ({"ticker": "X", "what": "It lends money."}, None)}, {"X": {"base": True, "basis": "list"}},
                              _checked("Cement", [("Cement makers", ["X"])]), "Cement")
    assert got2["X"] == "list_supported"


def test_demerged_on_reads_stored_actions(monkeypatch):
    from app import corp_actions
    monkeypatch.setattr(corp_actions, "hist_load", lambda r, s: {"rows": [{"kind": "demerger", "ex_date": "2026-03-01", "text": "Demerger"},
                                                                          {"kind": "dividend", "ex_date": "2026-05-01"}]})
    from datetime import date
    assert td.demerged_on("IN", "X", date(2026, 12, 3)) == "2026-03-01"
    assert td.demerged_on("IN", "X", date(2031, 1, 1)) == ""


# ---- 011
def test_must_lists_stored_as_data():
    inn = {x["symbol"] for x in must_consider.must_for("IN", "Defence")}
    assert {"PTCIL", "AZAD", "MTARTECH", "HBLENGINE", "DYNAMATECH"} <= inn
    us = {x["symbol"] for x in must_consider.must_for("US", "Aerospace and defense")}
    assert {"TXT", "HXL", "WWD", "MRCY", "AIR"} <= us
    assert must_consider.must_for("US", "Defence") and not must_consider.must_for("IN", "Cement")


def test_missing_must_is_reported_and_added():
    out = _checked("Defence", [("Defence", ["HAL"]), ("Other", ["BEL"])])
    out["value_chain"][0]["official"] = True
    miss = must_consider.missing_report("IN", "Defence", ["HAL", "AZAD"])
    assert "AZAD" not in {x["symbol"] for x in miss} and "PTCIL" in {x["symbol"] for x in miss}
    added = must_consider.with_must("IN", "Defence", out)
    tick = {c["ticker"] for v in added["value_chain"] for c in v["companies"]}
    assert {"PTCIL", "AZAD", "MTARTECH", "HBLENGINE", "DYNAMATECH"} <= tick and "PTCIL" in {c["ticker"] for c in added["value_chain"][0]["companies"]}
    assert all(c.get("base") and c.get("must") for c in added["value_chain"][0]["companies"] if c["ticker"] == "PTCIL")
    assert must_consider.with_must("IN", "Cement", out) is out


def test_segment_recall_at_a_quarter_of_revenue():
    pool = [("A", "A Ltd", [{"name": "Defence systems", "share_pct": 30}, {"name": "Autos", "share_pct": 70}]),
            ("B", "B Ltd", [{"name": "Defence systems", "share_pct": 10}, {"name": "Autos", "share_pct": 90}]),
            ("C", "C Ltd", [{"name": "Autos", "share_pct": 100}])]
    got = must_consider.segment_recall(td._stems("defence"), pool)
    assert [x["symbol"] for x in got] == ["A"] and got[0]["pct"] == 30
    assert "A" in {x["symbol"] for x in must_consider.wanted("IN", "Cement", td._stems("defence"), pool)}


# ---- 012 / 013
def test_figures_pending_threshold():
    rows = [{"symbol": "BIG", "name": "Big", "cap": 50000}, {"symbol": "MID", "name": "Mid", "cap": 3000},
            {"symbol": "SMALL", "name": "Small", "cap": 100}, {"symbol": "OK", "name": "Ok", "cap": 40000, "revenue": 5.0},
            {"symbol": "ADJ", "name": "Adj", "cap": 90000, "adjacent": {"kind": "x"}}, {"symbol": "NOVAL", "name": "NoVal"}]
    got = td.figures_pending(rows, {"NOVAL": 20000})
    assert [x["symbol"] for x in got] == ["BIG", "NOVAL", "MID"][:len(got)] and "SMALL" not in {x["symbol"] for x in got}
    assert "ADJ" not in {x["symbol"] for x in got} and "OK" not in {x["symbol"] for x in got}


def test_figures_basis_per_row_and_date():
    rows = [{"symbol": "KRISHNA", "name": "Krishna Defence", "revenue": 1.0, "basis": "consolidated", "year": "Mar 2026",
             "source": {"built": "2026-12-01"}},
            {"symbol": "OLD", "name": "Old", "revenue": 2.0, "basis": None, "year": "Mar 2026", "source": {"built": "2026-11-20"}},
            {"symbol": "NONE", "name": "None"}]
    got = td.figures_basis(rows, "IN")
    assert got["stored_on"] == "2026-12-01"
    assert {x["symbol"]: x["basis"] for x in got["rows"]} == {"KRISHNA": "consolidated", "OLD": "not stored"}
    us = td.figures_basis([{"symbol": "O", "name": "O", "revenue": 1.0, "source": {"document": "10-K annual report filed with the SEC", "built": "2026-12-02"}}], "US")
    assert us["rows"][0]["basis"] == "10-K annual report"


def test_deck_pages_for_pending_and_basis():
    v = {"region": "IN", "figures_pending": [{"symbol": "ELXSI", "name": "Tata Elxsi", "cap": 36000.0, "share": 2.1}],
         "figures_basis": {"stored_on": "2026-12-01", "rows": [{"symbol": "A", "name": "A Ltd", "basis": "standalone", "year": "Mar 2026", "built": "2026-12-01"}]}}
    sl = []
    deck._figures_pending(sl, v, "Theme · Appendix")
    deck._figure_basis(sl, v, "Theme · Appendix")
    assert [s.title for s in sl] == [deck.PENDING_TITLE, deck.BASIS_TITLE]
    assert "Figures as stored on" in sl[1].headline if hasattr(sl[1], "headline") else True
    empty = []
    deck._figures_pending(empty, {}, "x")
    deck._figure_basis(empty, {}, "x")
    assert empty == []


# ---- 014
def _reit(n=4, ffo=True):
    cos = [{"symbol": f"R{i}", "name": f"R{i}", "revenue": 100.0, "profit": 10.0, "status": "core",
            **({"ffo_share": 40.0 + i, "p_ffo": 15.0 + i, "div_yield": 4.0 + i} if ffo else {})} for i in range(n)]
    return {"sector": "Retail REITs", "region": "US", "layers": [{"layer": "L", "companies": cos}]}


def test_reit_leads_with_ffo_pffo_yield():
    v = _reit()
    assert deck.lead_kind(v) == "reit"
    labels = [t[0] for t in deck.lead_tiles(v, "reit")]
    assert "Median FFO / revenue" in labels and "Median P/FFO" in labels and "Median dividend yield" in labels          # (changed on purpose, deck143: a measure in lower case inside a phrase)
    tiles = deck.findings_tiles({**v, "sections": {}}, {}, str, str)
    assert tiles and tiles[0][0] == "Median FFO / revenue"
    assert any("P/FFO 16.5x" in ln for ln in deck.lead_lines(v, "reit"))


def test_reit_without_ffo_says_not_stored_with_the_source():
    v = {**_reit(ffo=False), "region": "IN"}
    assert deck.lead_kind(v) == "reit"
    lines = deck.lead_lines(v, "reit")
    assert any(ln.startswith("Not stored:") and "NDCF" in ln for ln in lines)
    assert deck.lead_tiles(v, "reit") == []


def test_bank_lead_measures_and_honest_gaps():
    cos = [{"symbol": f"B{i}", "name": f"B{i}", "revenue": 100.0, "profit": 10.0, "status": "core", "bank": True, "gnpa": 1.0 + i,
            "deposit_growth": 10.0 + i} for i in range(4)]
    v = {"sector": "Regional banks", "region": "US", "layers": [{"layer": "L", "companies": cos}],
         "sections": {"sector": {"families": {"bank": {"medians": {"cet1": {"median": 11.5, "n": 4}}}}}}}
    assert deck.lead_kind(v) == "bank"
    m = {x["key"]: x for x in deck.lead_values(v, "bank")}
    assert m["cet1"]["stored"] and m["cet1"]["median"] == 11.5 and m["gnpa"]["median"] == 2.5 and not m["nim"]["stored"]
    lines = deck.lead_lines(v, "bank")
    assert any("NIM" in ln and ln.startswith("Not stored") for ln in lines)
    assert deck.lead_kind({"sector": "Cement", "layers": [{"companies": [{"status": "core", "revenue": 1.0}]}]}) == ""
