"""deck127: LIVE22 A deck findings (membership evidence, foreign-listed size, headline margin) and the bank page's filed NPA."""
from app import deck
from app.intel import company, theme_base, theme_check, theme_data as td, theme_routes


def test_rules_81_carries_80_so_the_must_lists_reach_stored_maps():
    assert theme_base.RULES == 87 and theme_routes.PLACE_CARRY[87] == 86 and theme_routes.PLACE_CARRY[86] == 85 and theme_routes.PLACE_CARRY[85] == 84 and theme_routes.PLACE_CARRY[81] == 80 and theme_routes.EARLIER_MAX >= 36  # (changed on purpose, p0ac, 12 Dec: rules 87); (changed on purpose, depth184, 11 Dec: rules 86); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: rules 85); (changed on purpose, fix175: rules 84, EARLIER_MAX 39, deck 110)
    assert td.DIVE_TEXT == 70 and deck.THEME_DECK_VERSION == 114  # (changed on purpose, fix188, 12 Dec: dive text 70: companies recalled on a word of their description, layers of financiers or of the theme's suppliers and other-principal members out of the core figures); (changed on purpose, fix187, 12 Dec: dive text 69: a layer's line says no cause the figures don't show); (changed on purpose, rel160 merging deck181, 12 Dec: deck 114); (changed on purpose, depth184, 11 Dec: dive text 68); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: dive text 67, deck 113); (changed on purpose, deck180: deck 112); (changed on purpose, deck180: dive text 66); (changed on purpose, deck177: deck 111); (changed on purpose, fix175: rules 84, EARLIER_MAX 39, deck 110); (changed on purpose, deck171: deck 109, 11 Dec)


def test_finance_business_is_not_a_cement_member_but_is_a_lenders():
    said = "Sainik Finance & Industries Ltd is in the business of investment & finance activities"
    got = theme_check.off_scope(said, "Cement cement makers Regional integrated producers", "Sainik Finance & Industries Ltd")
    assert got and got["kind"] == "investment and finance activities"
    assert got["text"].count("Sainik Finance") == 1                    # the name put back whole, never doubled
    assert theme_check.off_scope(said, "Non-bank lenders NBFC lenders", "Sainik Finance & Industries Ltd") is None
    assert theme_check.off_scope(said, "Payments and fintech", "Sainik Finance & Industries Ltd") is None


def test_size_says_what_the_us_listed_abroad_are_worth():
    rows = [{"symbol": "NVDA", "name": "NVIDIA", "cap": 3.6e12}, {"symbol": "AVGO", "name": "Broadcom", "cap": 1.5e12}]
    far = [{"symbol": "TSM", "name": "TSMC", "cap": 1.95e12}, {"symbol": "ASML", "name": "ASML", "cap": 0.4e12}]
    size = td.size_section(rows, foreign=far)
    assert size["total_cap"] == 5.1e12                                  # the foreign issuers stay out of the total
    assert size["abroad_listed"]["n"] == 2 and size["abroad_listed"]["total_cap"] == 2.35e12
    assert size["abroad_listed"]["names"][0]["symbol"] == "TSM"
    assert "abroad_listed" not in td.size_section(rows)
    cap = lambda x: f"${x / 1e12:.2f} tn"      # noqa: E731
    said = deck.abroad_words(size, cap)
    assert "2 US-listed companies based abroad (TSMC, ASML)" in said and "$2.35 tn more and outside it" in said
    assert deck.abroad_words({}, cap) == ""


def test_margin_tile_leads_with_the_margin_together_when_the_median_is_far():
    sec = {"medians": {"ebitda": {"median": 12.3, "n": 40}}, "margins": {"years": ["FY25", "FY26"], "ebitda": [30.0, 33.4], "n": 40}}
    ebm = lambda x: f"{x:.1f}%"      # noqa: E731
    tiles = deck.findings_tiles({"sections": sec}, {}, ebm, lambda x: str(x))
    t = next(x for x in tiles if x[0].startswith("EBITDA margin"))
    assert t[0] == "EBITDA margin, together" and t[1] == "33.4%" and "Revenue-weighted over 40 companies, FY26" in t[2] and "12.3%" in t[2]
    sec["margins"]["ebitda"] = [12.0, 13.1]
    tiles = deck.findings_tiles({"sections": sec}, {}, ebm, lambda x: str(x))
    assert next(x for x in tiles if "EBITDA margin" in x[0])[0] == "Median EBITDA margin"
    assert deck.cover_margin(sec, 12.3, ebm) == ("Median EBITDA margin", "12.3%")
    sec["margins"]["ebitda"] = [30.0, 33.4]
    assert deck.cover_margin(sec, 12.3, ebm)[0] == "EBITDA margin, together"


def test_bank_page_reads_the_filed_npa_when_its_table_is_older(monkeypatch):
    qt = {"cols": ["Sep 2024", "Dec 2024"], "rows": {"Gross NPA": [2.5, 2.1], "Net NPA": [0.6, 0.5]}}
    scr = {"quarters": qt}
    monkeypatch.setattr(company, "stale_quarter", lambda cols, at: True)
    filed = {"gnpa": (1.4, "Sep 2026"), "nnpa": (0.4, "Sep 2026")}
    got = {x["label"]: x for x in company.bank_metrics(scr, filed)}
    assert got["Gross NPA"]["value"] == 1.4 and "Sep 2026" in got["Gross NPA"]["note"] and not got["Gross NPA"].get("stale")
    assert got["Net NPA"]["value"] == 0.4
    old = {"gnpa": (9.9, "Mar 2024")}                                   # an older filing never replaces a newer table
    got = {x["label"]: x for x in company.bank_metrics(scr, old)}
    assert got["Gross NPA"]["value"] == 2.1 and got["Gross NPA"]["stale"] == "Dec 2024"
    assert {x["label"]: x["value"] for x in company.bank_metrics(scr)}["Gross NPA"] == 2.1


def test_filed_npa_reads_the_stored_figures(monkeypatch):
    from app.intel import sector_metrics
    monkeypatch.setattr(sector_metrics, "stored", lambda r, s: {"metrics": {"gnpa_f": {"v": 1.4, "period": "Sep 2026"}, "nnpa_f": {"v": None, "period": "Sep 2026"}}})
    assert company.filed_npa("SBIN") == {"gnpa": (1.4, "Sep 2026")}
    monkeypatch.setattr(sector_metrics, "stored", lambda r, s: None)
    assert company.filed_npa("SBIN") == {}


def test_p_ffo_prints_one_decimal_in_every_place():
    assert deck.sector_fmt("p_ffo")(14.7) == "14.7x" and deck.col_fmt("p_ffo")(14.7) == "14.7x"
    assert deck.sector_fmt("p_ffo")(14.70) == deck.col_fmt("p_ffo")(14.7)


def _defence_dive(segs):
    from tests.test_deck99 import TODAY, B, D, facts
    what = {"LMT": "Lockheed makes defense aircraft, missiles and military systems", "RTX": "RTX makes defense systems, engines and missiles",
            "GD": "General Dynamics builds military submarines and defense systems", "BFG": "BFG is engaged in the manufacturing of forged and machined components for the auto and industrial sectors",
            "MIX": "MIX makes defense electronics and also consumer goods"}
    cos = [("LMT", "Lockheed Martin Corp", 100000), ("RTX", "RTX Corp", 120000), ("GD", "General Dynamics Corp", 80000), ("BFG", "Bharat Forge Ltd", 15000),
           ("MIX", "Mixco Inc", 9000)]
    rows = [{"symbol": s, "name": n, "industry": "Aircraft", "market_cap": c} for s, n, c in cos]
    ai = {"sector": "Defense", "summary": "", "core": "", "sub_themes": [], "tailwinds": [], "risks": [], "generated_at": 0,
          "value_chain": [{"layer": "Defense primes", "description": "", "companies": [{"ticker": s, "name": n, "what": what[s], "verified": True} for s, n, _ in cos]}]}
    m = B.with_base(ai, {**ai, "placements": {"checked": True, "pending": 0}}, rows, [])
    f = {r["symbol"]: {**facts(r["symbol"], r["name"], [500, 600, 700, 800 + i * 20], [20.0, 21.0, 22.0, 18.0 + i], [50, 60, 70, 80 + i],
                               cap=r["market_cap"], pe=12.0, industry=(r["industry"],)), "region": "US", "unit": "$ million",
                       "annual_form": "10-K", "annual_filed": "2026-02-01"} for i, r in enumerate(rows)}
    return D.build("US", "Defense", m, D.Sources(TODAY, facts=f.get, about=lambda s: what.get(s), segments=segs.get))


def test_a_diversified_company_with_a_small_theme_segment_is_adjacent_not_core():
    """Fails before: Bharat Forge, 6.5% of revenue in defence, forgings for the auto sector, a core member of the Defence deck."""
    segs = {"BFG": [{"name": "Defense", "share_pct": 6.5}, {"name": "Automotive forgings", "share_pct": 60.0}, {"name": "Industrial", "share_pct": 33.5}],
            "MIX": [{"name": "Defense electronics", "share_pct": 40.0}, {"name": "Consumer goods", "share_pct": 60.0}]}
    dive = _defence_dive(segs)
    by = {c["symbol"]: c for v in dive["layers"] for c in v["companies"]}
    adj = {x["symbol"]: x for x in dive["adjacent"]}
    assert "BFG" in adj and adj["BFG"]["kind"] == td.MINOR_KIND and "6.5% of revenue" in adj["BFG"]["text"]
    assert "MIX" not in adj and "LMT" not in adj and "BFG" in by
    assert "adjacent participant" in td.adjacent_label(adj["BFG"]) and "small share" in td.adjacent_said(adj["BFG"])
    assert dive["population_rule"] == td.POPULATION == 4
    assert "BFG" not in [x["symbol"] for x in dive["sections"]["size"]["biggest"]]


def test_the_size_page_and_cover_say_the_us_listed_abroad_beside_the_total():
    from datetime import datetime, timezone
    from tests.test_m2_text import updates_view, texts
    v = updates_view()
    size = v["sections"]["size"]
    size["abroad_listed"] = {"n": 5, "total_cap": 2.9e6, "names": [{"symbol": "TSM", "name": "TSMC", "cap": 1.95e6}, {"symbol": "ASML", "name": "ASML", "cap": 0.5e6}]}
    slides = deck.theme_plan(v, now=datetime(2026, 11, 7, tzinfo=timezone.utc))[0]
    everything = texts(slides)
    assert "US-listed, based abroad" in everything and "TSMC" in everything and "and 3 more" in everything
    assert "5 US-listed companies based abroad (TSMC, ASML and 3 more) are worth" in everything          # (changed on purpose, deck171: no ellipsis on a page)
    assert slides[0].gate["passed"] == slides[0].gate["of"], slides[0].gate["dropped"]
