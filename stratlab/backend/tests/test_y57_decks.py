"""y57 (Release 57, the full audit of the 24 live R56 decks): counts and labels that contradict across pages (RC8), unusual values and headline
ranges (RC9), the sub-theme picker (RC11), change-log and statement hygiene (RC14).
(clean209: scripts/deck_check.py, which read the v1 deck's PDFs, went with that deck; so did its tests here.) Synthetic themes; no company or theme name in app code."""
import copy
import shutil
from datetime import date

from app.intel import theme_data as D
from tests.test_r17_fixes import NOW, theme_a
from app.deckkit import text as deckkit_text  # noqa: E402  (rm199: moved out of the v1 deck modules)


def test_the_pe_partition_counts_a_profitable_company_with_no_pe_apart_from_loss_makers():
    """Fails before (SW-11, BIO-13): losses counted every annual loss, with a P/E or not, and a profitable company with no P/E read as a
    loss-maker: 78 + 29 of 100."""
    rows = [{"symbol": f"S{i}", "pe": pe, "profit": p, "ev_ebitda": None, "cap": 100.0}
            for i, (pe, p) in enumerate(((20.0, 10.0), (30.0, -5.0), (None, -3.0), (None, 8.0), (None, None)))]
    val = D.valuation_section(rows, [])
    assert (val["pe"]["n"], val["losses"], val["no_pe_profit"], val["n"]) == (2, 1, 2, 5)
    assert val["pe"]["n"] + val["losses"] + val["no_pe_profit"] == val["n"]


def test_the_appendix_says_what_no_pe_means_and_a_headline_range_is_its_10th_to_90th_percentile():
    """Fails before: "P/E on the last four quarters (none for a loss-maker)" over profitable rows; IT's headline "P/E 1.8x to 886.6x"."""
    st = D.stat_mid([1.8] + [20.0 + i for i in range(18)] + [886.6])
    assert (st["min"], st["max"]) == (1.8, 886.6) and 20.0 < st["p10"] < st["p90"] < 40.0


def test_a_verified_net_margin_above_ebitda_is_a_gain_outside_the_business_out_of_the_net_median():
    """Fails before (AUTO-3, CHEM-6, CG-7: Tata Motors PV's 151.3% net on 4.5% EBITDA, covered by a demerger gain the filed lines show, kept
    unmarked in medians while a US deck's like case is marked † and left out)."""
    r = {"net": 151.3, "ebitda": 4.5, "filed": {"sales": 1000.0, "profit": 1513.0, "opm": 4.5, "other_income": 1600.0, "unit": "₹ crore"}}
    D.verify_net(r)
    assert r["verify"]["net"]["state"] == D.VERIFIED and r["gain"] and not r["one_off"]
    plain = {"net": 9.0, "ebitda": 15.0, "filed": {"sales": 1000.0, "profit": 90.0, "opm": 15.0, "unit": "₹ crore"}}
    D.verify_net(plain)
    assert not plain.get("gain") and D.in_median(plain, "net") == 9.0


def test_a_fiscal_quarter_within_two_months_is_the_latest_never_earlier():
    """Fails before (SW-16, CYB-6): Oracle, Salesforce, Palo Alto and 33 more "still on an earlier quarter", on fiscal quarters ending in
    August or October."""
    rows = [{"symbol": f"S{i}", "name": f"S{i}", "quarter": {"of": "Sep 2026 vs Sep 2025", "sales": 5.0, "profit": 1.0}} for i in range(6)]
    rows += [{"symbol": "AUG", "name": "Aug Co", "quarter": {"of": "Aug 2026 vs Aug 2025", "sales": 3.0, "profit": 1.0}},
             {"symbol": "OCT", "name": "Oct Co", "quarter": {"of": "Oct 2026 vs Oct 2025", "sales": 4.0, "profit": 1.0}},
             {"symbol": "JUN", "name": "Jun Co", "quarter": {"of": "Jun 2026 vs Jun 2025", "sales": 2.0, "profit": 1.0}}]
    q = D.quarter_section(rows)
    assert q["quarter"] == "Sep 2026" and q["fiscal"] == 2 and len(q["companies"]) == 8 and [x["symbol"] for x in q["earlier"]] == ["JUN"]


def test_a_sub_theme_lists_only_companies_with_words_its_layer_s_members_and_those_its_text_names():
    """Fails before (PAY-14, BIO-20, HOS-11): a sub-theme company with no description under the footnote that says each has one; Viking
    alone in an obesity sub-theme whose text names two members; 1 of a 26-company layer."""
    layers = [{"layer": "Regional and mid-sized hospital operators", "companies": [{"ticker": f"H{i}", "name": f"Hosp {i} Ltd", "what": "runs hospitals"}
                                                                                    for i in range(5)]},
              {"layer": "Large drug makers", "companies": [{"ticker": "LLY", "name": "Eli Lilly & Co", "what": "makes medicines"},
                                                           {"ticker": "NVO", "name": "Novo Nordisk A/S", "what": "makes medicines"}]},
              {"layer": "Clinical-stage developers", "companies": [{"ticker": "VKTX", "name": "Viking Therapeutics", "what": "develops drugs"},
                                                                   {"ticker": "WQ", "name": "Wordless Corp", "what": ""}]}]
    sub = {"name": "Regional and mid-sized hospitals", "detail": "Hospital chains outside the metros.", "companies": [{"ticker": "H0", "name": "Hosp 0 Ltd",
                                                                                                                    "what": "runs hospitals"}]}
    assert {c["ticker"] for c in D.sub_picked(sub, layers)} == {f"H{i}" for i in range(5)}
    obesity = {"name": "Metabolic and obesity drugs", "detail": "GLP-1 drugs from Lilly and Novo Nordisk lead the market.",
               "companies": [{"ticker": "VKTX", "name": "Viking Therapeutics", "what": "develops drugs"}, {"ticker": "WQ", "name": "Wordless Corp", "what": ""}]}
    assert {c["ticker"] for c in D.sub_picked(obesity, layers)} == {"VKTX", "LLY", "NVO"}


def test_a_company_under_insolvency_or_with_a_loss_over_revenue_on_negative_equity_is_out_of_every_median_with_why():
    """Fails before (TEL-5): Reliance Communications, in insolvency, "net margin −3543.0%" in a 3-company layer median, its range
    "−3543.0% to 5.8%"."""
    now = {"what": "The company has been under Corporate Insolvency Resolution Process since June 2023, with the Committee of Creditors in charge."}
    assert D.distress_of(now) == "under an insolvency or resolution process, by its own words"
    for past in ("It underwent CIRP and has since emerged under new management.", "In Feb 2023 the NCLT approved the resolution plan; it was under "
                 "CIRP before.", "Following insolvency proceedings, it was acquired in 2022.", "It shut down in 2009 after filing for bankruptcy."):
        assert D.distress_of({"what": past}) == "", past
    shell = {"what": "Provides telecom services.", "neg_equity": True, "net": -3543.0}
    assert D.distress_of(shell) == "negative equity and a net loss larger than its revenue"
    assert D.distress_of({**shell, "net": -40.0}) == "" and D.distress_of({**shell, "neg_equity": False}) == ""      # a loss-maker alone is no shell
    # in the dive: out of the layer's medians and range, and the theme's, and said with why
    region, m, f = theme_a()
    m = copy.deepcopy(m)
    m["value_chain"][1]["companies"][3]["what"] = now["what"]
    dive = D.build(region, m["sector"], m, D.Sources(date(2026, 10, 5), facts=f.get))
    conv = next(b for b in dive["layers"] if b["layer"] == "Converters")
    hit = next(r for r in conv["companies"] if r.get("distress"))
    assert hit["symbol"] == "CONV03" and D.in_median(hit, "net") is None and D.in_median(hit, "ebitda") is None
    assert conv["stats"]["net"]["n"] == conv["n"] - 1 and conv["distress"] == [hit["name"]]
    assert [x["symbol"] for x in dive["distress"]] == ["CONV03"]
    from app.intel import theme_routes as T
