"""deck143 (LIVE24 A, 6 Dec): the theme's margin together from each company's latest year when no same-companies history is kept (US
semiconductors), and no price trend read from a share that hardly trades (WBHC: "+214.3% over one year" of a quote that traded once)."""
from app import deck
from app.intel import ai as A
from app.intel.key_facts import price_trend


def _co(sym, rev, e, **kw):
    return {"symbol": sym, "name": sym, "revenue": rev, "ebitda": e, "calc": {"in": True}, **kw}


def _dive(margins=None):
    small = [_co(f"S{i}", 100, 5.0) for i in range(6)]
    big = [_co("BIG", 50000, 60.0), _co("WIDE", 90000, 10.0), _co("ODD", 1000, 30.0, dust=True)]
    return {"company_wide": ["WIDE"], "layers": [{"layer": "A", "companies": small + big}],
            "sections": {"margins": margins, "medians": {"ebitda": {"median": 5.0, "n": 7}}}}


def test_theme_together_falls_back_to_latest_year():
    v = _dive()
    period, value, n = deck.theme_together(v)
    assert period == "latest year" and n == 7                      # the whole-company and dust rows are out, as in the median
    assert value == round((600 * 5.0 + 50000 * 60.0) / 50600, 1)
    lab, val, note = deck.cover_margin(v["sections"], 5.0, lambda x: f"{x}%", v)
    assert lab == "EBITDA margin, together" and val == f"{value}%" and "median 5.0%" in note
    tiles = [t for t in deck.findings_tiles(v, {}, lambda x: f"{x}%", lambda x: x) if "margin" in t[0].lower()]
    assert tiles[0][0] == "EBITDA margin, together" and "Revenue-weighted over 7 companies, latest year" in tiles[0][2]


def test_theme_together_prefers_same_companies_history():
    v = _dive({"years": ["FY24", "FY25"], "ebitda": [20.0, 22.0], "n": 9})
    assert deck.theme_together(v) == ("FY25", 22.0, 9)


def test_close_margins_keep_the_median_tile():
    v = _dive()
    for b in v["layers"]:
        for c in b["companies"]:
            c["ebitda"] = 5.0
    assert deck.cover_margin(v["sections"], 5.0, lambda x: f"{x}%", v) == ("Median EBITDA margin", "5.0%")


def _bars(traded):
    out = []
    for i in range(250):
        c = 175.0 if i < 60 else 550.0
        h, lo = (c * 1.01, c * 0.99) if traded else (c, c)
        out.append({"t": f"2026-{1 + i // 21:02d}-{1 + i % 21:02d}", "o": c, "h": h, "l": lo, "c": c, "v": 1000.0 if traded else 0.0})
    return out


def test_no_price_trend_of_no_trades():
    assert price_trend(_bars(False)) is None
    assert price_trend(_bars(True)) is not None


def test_read_of_a_thin_share_loses_its_trend_clauses():
    read = {"summary": "Net income was $75.7 m in FY25, up from $56.7 m in FY24, and the share price has risen 214.3% over one year.",
            "bear": ["The 150-day average puts the stock in Stage 3 (topping), and the dividend yield is 0.0%."],
            "bull": ["Return on equity is 14.7%."]}
    out = A.without_price_trend(read)
    assert out["summary"] == "Net income was $75.7 m in FY25, up from $56.7 m in FY24."
    assert out["bear"] == ["The dividend yield is 0.0%."] and out["bull"] == read["bull"]
    assert A.thin_bars(_bars(False)) and not A.thin_bars(_bars(True)) and not A.thin_bars(None)


def test_served_read_drops_a_stored_trend_row_when_thin():
    read = {"facts": [{"id": "price", "label": "Price trend", "items": [{"label": "1-year price change", "text": "+214.3%"}]},
                      {"id": "margins", "label": "Margins", "items": []}]}
    out = A.with_live_price(read, {"range52": {"low": 175.0, "high": 550.0}, "region": "US"}, _bars(False))
    assert [r["id"] for r in out["facts"]] == ["margins"]


def test_ready_made_scans_say_when_they_cant_be_backtested():
    from app import formula_screen as FS, screen_backtest as SB
    got = {s["name"]: s["untested"] for s in SB.with_testable(FS.ready_made())}
    assert got["P/E under 12"] == []                     # (changed on purpose, val154: P/E as of each day is kept now)
    assert got["Sales growth 3Y above 20%"] == [] and got["RSI under 30"] == []
    assert all(isinstance(v, list) for v in got.values())


def test_layer_line_says_the_margin_together_beside_a_far_median():
    v = {"layers": [{"layer": "Fabless chip design", "ebitda_whole": False}, {"layer": "Equipment", "ebitda_whole": False}],
         "chain": {"line": "Median EBITDA margin by layer: Fabless chip design 7.2% (22 of 27 companies); Equipment 21.8%. They are not ranked.",
                   "rows": [{"layer": "Fabless chip design", "ebitda": 7.15, "aggregate": 46.9},
                            {"layer": "Equipment", "ebitda": 21.8, "aggregate": 25.0}]}}
    got = deck.layer_line_together(v)["chain"]["line"]
    assert got == ("Median EBITDA margin by layer: Fabless chip design 7.2% (22 of 27 companies), 46.9% revenue-weighted; Equipment 21.8%. "
                   "They are not ranked.")
    other = {"chain": {"line": "Median ROE by layer: Banks 12.0%.", "rows": [{"layer": "Banks", "ebitda": 1.0, "aggregate": 40.0}]}}
    assert deck.layer_line_together(other) is other


def test_measure_names_inside_a_phrase():
    assert deck.mid_case("Dividend yield") == "dividend yield" and deck.mid_case("Gross NPA") == "gross NPA"
    assert deck.mid_case("CET1 ratio") == "CET1 ratio" and deck.mid_case("FFO / revenue") == "FFO / revenue"
