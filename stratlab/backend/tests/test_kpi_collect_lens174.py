"""lens174: the sector figures collector (app/intel/kpi_collect) for every lens family's wider measures, no network.

The documents (tests/fixtures/kpi_collect/*X_q2fy27_*.txt) are redrawn in the shapes Indian results presentations use, with made-up
companies and figures: a hospital's results table "Q2FY27 Q2FY26 YoY H1FY27 H1FY26 YoY" whose rows leave the change or the half year blank,
its payor mix and bed pipeline; a bank's asset quality, efficiency and loan mix; a lender's book; an IT company's dollar revenue, margin and
mix; a drug maker's US sales and filings; a power company's capacity, pipeline and tariff. The AI's replies are recorded
(replies_lens174.json), each with the mistakes a reply makes: a year-ago or half-year column, a measure the quote does not name, a scale
the unit does not say, a target."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.intel import kpi_collect as C
from app.theme_engine.figures import kpi_catalog as K
from app.theme_engine.figures import sector_reads
from app.theme_engine.lens import library as L

FIX = Path(__file__).parent / "fixtures" / "kpi_collect"
REPLIES = json.loads((FIX / "replies_lens174.json").read_text())
DOCS = {"HOSPX": ("HOSPX_q2fy27_table_shapes.txt", "hospitals"), "BANKX": ("BANKX_q2fy27_presentation.txt", "banks"),
        "NBFCX": ("NBFCX_q2fy27_presentation.txt", "nbfc"), "ITX": ("ITX_q2fy27_results.txt", "it_services"),
        "PHARMAX": ("PHARMAX_q2fy27_presentation.txt", "pharma"), "POWERX": ("POWERX_q2fy27_presentation.txt", "power")}
FILED = "2026-11-04"
US = {"reits", "software", "semiconductors"}           # the collector reads Indian companies' documents only


def text(sym):
    return (FIX / DOCS[sym][0]).read_text()


def read(sym, reply=None):
    return C.read(sym, DOCS[sym][1], {"url": f"https://example.org/{sym}.pdf", "filed_at": FILED, "title": "Investor presentation"},
                  text(sym), lambda system, t: json.dumps(reply or REPLIES[sym]))


def kept(got):
    return {m["key"]: (m["value"], m["period"], m.get("change")) for m in got["measures"]}


def held(got):
    return {h["key"]: h["why"] for h in got["held"]}


# ---------- each figure checked against its document ----------
def test_a_hospital_s_table_rows_with_blank_columns_its_payor_mix_and_its_pipeline():
    got = read("HOSPX")
    k = kept(got)
    # "Operational beds 4,210 3,980 6%" and "Occupancy (%) 76% 71%" under "Q2FY27 Q2FY26 YoY H1FY27 H1FY26 YoY": the half year left blank
    assert k["beds_op"] == ("4210 beds", "Q2 FY27", None) and k["occupancy"] == ("76%", "Q2 FY27", None)
    # "ARPOB (Rs)": a row of the table, every column filled
    assert k["arpob"] == ("₹ 69212", "Q2 FY27", None)
    assert {x: k[x][0] for x in ("payor_cash", "payor_insurance", "intl_patients", "ip_share")} == \
        {"payor_cash": "28%", "payor_insurance": "46%", "intl_patients": "12%", "ip_share": "78%"}
    assert k["mature_margin"][0] == "27.4%" and k["new_margin"][0] == "-3.1%"
    # a pipeline is kept as the document states it at its own quarter, whatever year the plan runs to; a cost stated for projects too
    assert k["beds_pipeline"] == ("2300 beds", "Sep 2026", None) and k["capex_per_bed"] == ("₹ 120 lakh", "Sep 2026", None)
    assert (k["hospitals_n"][0], k["cities"][0], k["doctors"][0]) == ("19", "11", "2840")
    h = held(got)
    assert h == {"alos": "the figure is not in Q2 FY27's column",               # 3.44 is the half year's
                 "payor_govt": "the figure is not in Q2 FY27's column",         # 15% is a year earlier's
                 "ebitda_per_bed": "its scale (lakh, crore) is not written beside it: Rs"}


def test_a_bank_s_coverage_capital_efficiency_and_loan_mix():
    got = read("BANKX")
    assert kept(got) == {"pcr": ("74.2%", "Sep 2026", None), "slippage": ("1.9%", "Q2 FY27", None), "crar": ("17.8%", "Sep 2026", None),
                         "cd_ratio": ("86.4%", "Q2 FY27", None), "retail_share": ("54%", "Sep 2026", None),
                         "wholesale_share": ("30%", "Sep 2026", None), "msme_share": ("16%", "Sep 2026", None)}
    assert held(got) == {"cost_income": "the figure is not in Q2 FY27's column"}               # 41.0% is the quarter before's


def test_a_lender_s_book_with_its_growth_and_a_stage_three_share_is_no_coverage():
    got = read("NBFCX")
    k = kept(got)
    assert k["aum"] == ("₹ 52410 crore", "Q2 FY27", "+25% YoY") and k["disbursements"] == ("₹ 9820 crore", "Q2 FY27", "+21% YoY")
    assert {x: k[x][0] for x in ("collection_eff", "stage2", "spread", "yield_loans")} == \
        {"collection_eff": "98.6%", "stage2": "4.1%", "spread": "7.9%", "yield_loans": "15.2%"}
    assert held(got) == {"pcr": "neither its quote nor its table's heading names it (Provision coverage)"}


def test_an_it_company_s_dollar_revenue_margin_hiring_and_mix():
    got = read("ITX")
    assert kept(got) == {"usd_revenue": ("$ 3120 million", "Q2 FY27", None), "ebit_margin": ("21.3%", "Q2 FY27", None),
                         "net_adds": ("-2145", "Q2 FY27", None), "na_share": ("58.4%", "Q2 FY27", None),
                         "europe_share": ("28.1%", "Q2 FY27", None), "bfsi_share": ("31.2%", "Q2 FY27", None)}
    assert held(got) == {}


def test_a_drug_maker_s_us_sales_and_filings_and_a_power_company_s_capacity_pipeline_and_tariff():
    k = kept(read("PHARMAX"))
    assert k["us_sales"] == ("$ 412 million", "Q2 FY27", "+6% YoY") and k["anda_pending"] == ("89", "Sep 2026", None)
    assert k["anda_approvals"] == ("4", "Q2 FY27", None)
    k = kept(read("POWERX"))
    assert k == {"mw_installed": ("18450 MW", "Sep 2026", None), "mw_pipeline": ("4250 MW", "Sep 2026", None),
                 "tariff": ("₹ 4.85", "Q2 FY27", None), "availability": ("92.4%", "Q2 FY27", None)}


def _one(sym, figure):
    return C.read("X", DOCS[sym][1], {"url": "u", "filed_at": FILED}, text(sym), lambda s, t: json.dumps({"figures": [figure], "segments": []}))


def test_a_target_is_never_a_figure_and_a_pipeline_needs_words_that_say_so():
    t = _one("HOSPX", {"key": "occupancy", "value": "80", "unit": "%", "period": "FY29", "quote": "We target occupancy of 80% by FY29."})
    assert held(t) == {"occupancy": "a plan, target or guidance, not a figure of a period"}
    p = _one("HOSPX", {"key": "beds_pipeline", "value": "4,210", "unit": "beds", "period": "Q2FY27", "quote": "Operational beds 4,210 3,980 6%"})
    assert held(p) == {"beds_pipeline": "its quote does not say it is being added (a pipeline), so it is no pipeline"}
    q = _one("HOSPX", {"key": "beds_pipeline", "value": "2,500", "unit": "beds", "period": "FY29",
                       "quote": "We are adding ~2,300 beds over FY27-FY29 across 6 projects, all under construction."})
    assert held(q) == {"beds_pipeline": "the figure is not in its quote"}
    made_up = _one("HOSPX", {"key": "payor_cash", "value": "31", "unit": "%", "period": "Q2FY27", "quote": "Cash share 31% 30%"})
    assert held(made_up) == {"payor_cash": "its quote is not in the document word for word"}


@pytest.mark.parametrize("sym,figure,want", [
    ("HOSPX", {"key": "ebitda_per_bed", "value": "71.5", "unit": "Rs lakh", "period": "Q2FY27",
               "quote": "EBITDA per bed (Rs lakh, annualised) 71.5 in Q2FY27"}, ("₹ 71.5 lakh", None)),
    ("PHARMAX", {"key": "us_sales", "value": "412", "unit": "Rs crore", "period": "Q2FY27", "quote": "US formulations 412 389 6%"},
     (None, "not in US dollars: Rs crore")),
    ("POWERX", {"key": "mw_pipeline", "value": "4,250", "unit": "GW", "period": "FY29",
                "quote": "Capacity under construction: 4,250 MW, to be commissioned by FY29"}, (None, "MW or GW is not written beside it: GW")),
    ("POWERX", {"key": "tariff", "value": "4.85", "unit": "$", "period": "Q2FY27", "quote": "Average tariff of Rs 4.85/kWh in Q2FY27"},
     (None, "not in rupees: $")),
])
def test_the_wider_measures_units_must_be_written_beside_them(sym, figure, want):
    got = _one(sym, figure)
    if want[0]:
        assert got["measures"][0]["value"] == want[0]
    else:
        assert got["measures"] == [] and held(got) == {figure["key"]: want[1]}


# ---------- a table row laid under its headings ----------
Q27, Q26 = ("p", (C._month_end(2026, 9), "quarter")), ("p", (C._month_end(2025, 9), "quarter"))
H27, H26 = ("p", (C._month_end(2026, 9), "half")), ("p", (C._month_end(2025, 9), "half"))
CHG = ("c", None)
TABLE = [Q27, Q26, CHG, H27, H26, CHG]


@pytest.mark.parametrize("n,period,want", [
    (6, Q27[1], 0), (6, H27[1], 3),          # every column filled, the changes too
    (4, Q27[1], 0), (4, H27[1], 2),          # the periods filled, the changes blank
    (3, Q27[1], 0), (2, Q27[1], 0),          # the quarter's block alone (with or without its change), the half year blank
    (2, H27[1], None),                       # ... which never gives a half year's figure
    (1, Q27[1], None), (5, Q27[1], None),    # no way to lay the row
])
def test_a_row_is_read_only_when_it_fits_its_headings_one_way(n, period, want):
    assert C.aligned(n, TABLE, period) == want


def test_the_heading_row_names_its_change_columns():
    cols = C.heading_cols("Hospitals\nRs Mio Q2FY27 Q2FY26 YoY H1FY27 H1FY26 YoY\n")
    assert [c[0] for c in cols] == ["p", "p", "c", "p", "p", "c"]
    assert C.heading_cols("No table here") == []
    assert C.aligned(1, [Q27, Q26, Q27], Q27[1]) is None                        # one block of three: a lone figure is never placed


# ---------- every measure reaches the key its lens reads ----------
def _families():
    return sorted(f for f in L.load() if f not in US)


def test_every_asked_measure_is_named_as_its_catalogue_reads_it_and_its_lens_reads_its_key():
    from app.intel import sector_ops
    from app.theme_engine.figures.sector_kpis import profile_for
    import re
    for fam in _families():
        names = {(x.bucket, x.key) for k in L.load()[fam].kpis for x in k.figure}
        for it in C.items_for(fam):
            k = K.BY_KEY.get(it.key)
            if k is None:            # a sector_ops profile measure (or the stated EBITDA a tonne, a check only)
                assert it.key in sector_ops.MEASURES.get(profile_for(fam) or "", ()) or it.key in ("ebitda_q", "ebitda_t_stated"), (fam, it.key)
                continue
            assert fam in k.families, (fam, it.key)
            assert re.search(k.names, it.name, re.I) and not (k.not_names and re.search(k.not_names, it.name, re.I)), (fam, it.key, it.name)
            # the amounts kept beside the lens's growths and margins (AUM, APE, VNB: test_r3a_readers pins them out of the lenses)
            assert (k.bucket, k.key) in names or it.key in ("aum", "ape", "vnb"), (fam, it.key)


def test_every_measure_an_indian_lens_reads_from_presentations_is_asked():
    # what is read elsewhere: the reported segment split, the monthly sales filing, a growth from its measure's change, a worked-out ratio
    elsewhere = {"segment_splits", "auto_monthly_sales", "cement_ebitda_t"}
    from_change = {"aum_growth", "ape_growth", "subscriber_growth"}
    for fam in _families():
        asked = {it.key for it in C.items_for(fam)}
        for k in L.load()[fam].kpis:
            # (changed on purpose, lens200: "accounts", a figure worked out from the filed accounts, is read off the stored page like "page")
            if k.source_kind in ("page", "accounts", "sector_metrics", "sec_filing") or k.reader in elsewhere or k.id in from_change:
                continue
            assert any(f.key in asked for f in k.figure), (fam, k.id)


def test_the_core_measures_are_asked_before_the_extended_ones():
    for fam in _families():
        core = {k.id: k.core for k in L.load()[fam].kpis}
        order = [core[it.key] for it in C.items_for(fam)[len(C.FAMILIES.get(fam, ())) + len(C.PROFILE_ITEMS.get(fam, ())):] if it.key in core]
        assert order == sorted(order, reverse=True), fam


def test_a_late_core_measure_keeps_its_room_in_the_excerpts():
    from app.docs import windows
    filler = "".join(f"Page {i}: occupancy commentary across the network, occupancy by cluster.\n" + "x" * 900 + "\n" for i in range(40))
    doc = filler + "Payor mix Q2FY27 Q2FY26\nCash 28% 30%\nInsurance (incl. TPA) 46% 43%\n"
    its = C.items_for("hospitals")
    assert "Insurance (incl. TPA) 46%" in C.excerpts(doc, its, False)
    assert "Insurance (incl. TPA) 46%" not in windows(doc, [it.words for it in its], width=500, limit=C.EXCERPT)   # in document order: crowded out
    assert len(C.excerpts(doc, its, False)) <= C.EXCERPT + 200


@pytest.mark.parametrize("sym,want", [
    ("HOSPX", {("ops", "payor_cash"): 28.0, ("ops", "payor_insurance"): 46.0, ("ops", "intl_patients"): 12.0, ("ops", "ip_share"): 78.0,
               ("ops", "beds_pipeline"): 2300.0, ("ops", "capex_per_bed"): 120.0, ("ops", "mature_margin"): 27.4, ("ops", "new_margin"): -3.1,
               ("ops", "arpob"): 69212.0, ("ops", "doctors"): 2840.0}),
    ("BANKX", {("ops", "pcr"): 74.2, ("ops", "crar"): 17.8, ("ops", "slippage"): 1.9, ("ops", "retail_share"): 54.0, ("ops", "cd_ratio"): 86.4}),
    ("NBFCX", {("ops", "aum_growth"): 25.0, ("ops", "disb_growth"): 21.0, ("ops", "stage2"): 4.1, ("ops", "collection_eff"): 98.6,
               ("ops", "spread"): 7.9, ("ops", "yield_loans"): 15.2}),
    ("ITX", {("ops", "usd_revenue"): 3120.0, ("ops", "ebit_margin"): 21.3, ("ops", "net_adds"): -2145.0, ("ops", "bfsi_share"): 31.2}),
    ("PHARMAX", {("ops", "us_sales"): 412.0, ("ops", "us_growth"): 6.0, ("ops", "anda_pending"): 89.0}),
    ("POWERX", {("ops", "mw_pipeline"): 4250.0, ("ops", "tariff"): 4.85, ("ops", "availability"): 92.4, ("ops", "mw_installed"): 18450.0}),
])
def test_the_wider_figures_reach_the_lens_keys_through_the_engine_s_readers(sym, want):
    fam = DOCS[sym][1]
    rec = {"doc": {"url": f"https://example.org/{sym}.pdf", "filed_at": FILED}, **read(sym)}
    got = sector_reads.read_company(fam, sym, "IN", None, C.with_collected(None, rec))
    names = {(x.bucket, x.key) for k in L.load()[fam].kpis for x in k.figure}
    for (bucket, key), v in want.items():
        fv = got[bucket][key]
        assert (bucket, key) in names, (fam, key)
        assert fv.value == v and fv.state == "ok" and fv.source.kind in ("document_read", "sector_ops") and fv.period.end, (key, fv)


# ---------- the idle turn: a document read again for the measures added since, within its share of the day ----------
class Settings:
    def __init__(self):
        self.d = {}

    def get_setting(self, k):
        return self.d.get(k)

    def set_setting(self, k, v):
        self.d[k] = v


def test_a_document_read_before_the_wider_measures_is_read_again_within_half_the_day_s_reads(monkeypatch):
    from tests.fake_doc_store import MemoryDocStore
    kv = Settings()
    monkeypatch.setattr(C, "_db", lambda: kv)
    C.setup()
    st = MemoryDocStore()
    for s in ("HOSPX", "BANKX", "NBFCX"):
        url = f"https://example.org/{s}.pdf"
        st.save({"url": url, "link": url, "title": "Investor presentation", "filed_at": FILED, "kind": "presentation", "region": "IN",
                 "symbol": s}, [(1, text(s))])
        # read before lens174: the same document, fewer measures asked
        C.save(s, {"doc": {"url": url, "filed_at": FILED}, "asked": ["beds_op"], "measures": []})
    kv.set_setting(C.WANT_KEY, json.dumps({s: {"fam": DOCS[s][1], "rev": 100.0 - i, "rank": i, "seg": False, "themes": ["t"], "day": "2026-12-13"}
                                           for i, s in enumerate(("HOSPX", "BANKX", "NBFCX"))}))
    calls = []

    def ask(system, t):
        sym = next(s for s in DOCS if f"({s}, NSE)" in t)
        calls.append(sym)
        return json.dumps(REPLIES[sym])
    now = datetime(2026, 12, 14, 11, 0, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    env = {"KPI_READS_PER_DAY": "4"}
    for _ in range(4):
        C.tick(now, st, ask, env)
    assert calls == ["HOSPX", "BANKX"] and C.used(now) == {"reads": 2, "lookups": 0, "again": 2, "click": 0}   # half of four reads (changed on purpose, depth210: a click's reads counted apart)
    assert {m["key"] for m in C.stored("HOSPX")["measures"]} >= {"payor_cash", "beds_pipeline"}
    assert "payor_cash" in C.stored("HOSPX")["asked"]
    C.setup()
