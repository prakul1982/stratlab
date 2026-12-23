"""Data lane: the sector figures collector (app/intel/kpi_collect) on recorded documents, no network.

The documents are the text of real filings, trimmed to the pages read (tests/fixtures/kpi_collect):
- HDFC Bank's Q1 FY27 earnings presentation (hdfc.bank.in, the copy production's document read cites);
- Apollo Hospitals' Q2 FY27 investor presentation (nsearchives, APOLLOHOSP_04112026184717_SE_Investors_Presentation.pdf);
- UltraTech Cement's Q2 FY26 investor presentation (nsearchives, ULTRACEMCO_20102025145536_InvestorPresentation.pdf);
- Bharti Airtel's Q2 FY26 quarterly report (nsearchives, BHARTIARTL_03112025164116_QR.pdf);
- HDFC Life's 9M FY26 results press release (nsearchives, filed under PRASAD_15012026165126_Press_Release_1501.pdf);
- a segment table redrawn in the exchange's results format (ITC_segments_redrawn.txt: no ITC document was in the index to record).
The AI's replies are recorded (replies.json), each with the mistakes a reply makes: a figure from the wrong column, a measure the quote does
not name, a made-up quote, a dollar figure for a rupee one, a chart's figure whose column can't be told."""
import json
from contextlib import nullcontext
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.intel import kpi_collect as C
from app.theme_engine.figures import kpi_catalog as K
from app.theme_engine.figures import sector_reads
from tests.fake_doc_store import MemoryDocStore

FIX = Path(__file__).parent / "fixtures" / "kpi_collect"
REPLIES = json.loads((FIX / "replies.json").read_text())
DOCS = {"HDFCBANK": ("HDFCBANK_q1fy27_presentation.txt", "2026-07-18", "banks"),
        "APOLLOHOSP": ("APOLLOHOSP_q2fy27_presentation.txt", "2026-11-04", "hospitals"),
        "ULTRACEMCO": ("ULTRACEMCO_q2fy26_presentation.txt", "2025-10-20", "cement"),
        "BHARTIARTL": ("BHARTIARTL_q2fy26_quarterly_report.txt", "2025-11-03", "telecom"),
        "HDFCLIFE": ("HDFCLIFE_9mfy26_results.txt", "2026-01-15", "insurance"),
        "ITC": ("ITC_segments_redrawn.txt", "2026-10-23", "fmcg")}
IST = timezone(timedelta(hours=5, minutes=30))


class Settings:
    """app_settings over a dict, counting writes."""

    def __init__(self):
        self.d, self.writes = {}, 0

    def get_setting(self, k):
        return self.d.get(k)

    def set_setting(self, k, v):
        self.d[k] = v
        self.writes += 1


@pytest.fixture
def kv(monkeypatch):
    s = Settings()
    monkeypatch.setattr(C, "_db", lambda: s)
    C.setup()
    yield s
    C.setup()


def text(sym):
    return (FIX / DOCS[sym][0]).read_text()


def doc(sym, filed=None):
    return {"url": f"https://nsearchives.nseindia.com/corporate/{sym}.pdf", "title": "Investor Presentation", "filed_at": filed or DOCS[sym][1],
            "kind": "presentation"}


def read(sym, reply=None):
    return C.read(sym, DOCS[sym][2], doc(sym), text(sym), lambda system, t: json.dumps(reply or REPLIES[sym]), segments=sym == "ITC")


def kept(got):
    return {m["key"]: (m["value"], m["period"], m.get("change")) for m in got["measures"]}


def held(got):
    return [(h["key"], h["why"]) for h in got["held"]]


# ---------- each figure checked against its document ----------
def test_bank_casa_and_nim_kept_from_their_period_s_column_and_a_wrong_column_held():
    got = read("HDFCBANK")
    # "CASA ratio 38% 38% 35% 34% 34% 32%" under "Sep'23 Mar'24 Mar'25 Dec'25 Mar'26 Jun'26": Q1 FY27 is the Jun'26 column
    assert kept(got) == {"casa": ("32%", "Q1 FY27", None), "nim": ("3.26%", "Q1 FY27", None)}
    assert held(got) == [("casa", "the figure is not in Q1 FY27's column")]
    m = got["measures"][0]
    assert m["quote"] == "CASA ratio 38% 38% 35% 34% 34% 32%" and m["source"]["url"].endswith("HDFCBANK.pdf") and m["end"] == "2026-06-30"


def test_hospital_beds_occupancy_and_stay_kept_and_a_measure_the_quote_does_not_name_held():
    got = read("APOLLOHOSP")
    assert kept(got) == {"beds_op": ("8522 beds", "Q2 FY27", None), "occupancy": ("73%", "Q2 FY27", None),
                         "alos": ("3.07 days", "Q2 FY27", None)}
    # Q2FY27 and H1FY27 both end in September: the column is the quarter's, never the half year's 71%
    assert ("occupancy", "the figure is not in Q2 FY27's column") in held(got)
    # revenue per in-patient is not ARPOB: never kept as it
    assert ("arpob", "neither its quote nor its table's heading names it (ARPOB)") in held(got)


def test_cement_volume_capacity_and_ebitda_kept_the_stated_ebitda_a_tonne_only_a_check():
    got = read("ULTRACEMCO")
    assert kept(got) == {"ebitda_q": ("₹ 3094 crore", "Q2 FY26", None), "cem_volume": ("33.85 million tonnes", "Q2 FY26", None),
                         "cem_capacity": ("166.76 million tonnes", "Q2 FY26", None)}
    assert dict(held(got)) == {"cem_realisation": "its table row holds 1 figures under 3 period headings: its column can't be told",
                               "cem_util": "its quote is not in the document word for word"}


def test_telecom_arpu_in_rupees_subscribers_in_millions_with_their_change():
    got = read("BHARTIARTL")
    assert kept(got) == {"arpu": ("₹ 256", "Sep 2025", None), "subscribers": ("364.192 million", "Sep 2025", "+3.6% YoY"),
                         "churn": ("2.9%", "Sep 2025", None), "data_per_user": ("28.3 GB", "Sep 2025", None)}
    assert held(got) == [("arpu", "not in rupees: US$")]


def test_insurer_vnb_margin_and_ape_with_its_growth():
    got = read("HDFCLIFE")
    assert kept(got) == {"ape": ("₹ 11387 crore", "9M FY26", "+11% YoY"), "vnb_margin": ("24.4%", "9M FY26", None),
                         "vnb": ("₹ 2773 crore", "9M FY26", None)}
    assert held(got) == []


def _one(body: str, figure: dict, family="hospitals", filed="2026-11-04"):
    return C.read("X", family, {"url": "u", "filed_at": filed}, body, lambda s, t: json.dumps({"figures": [figure], "segments": []}))


def test_a_target_an_unnamed_period_an_out_of_range_figure_and_an_unwritten_unit_are_held():
    body = "Hospitals update\nWe target bed occupancy of 80% by FY29 across the network\nBed occupancy at 64% in the quarter\n" \
           "Operational beds 1,240,000 at the quarter's end\nARPOB of 61,500 a day\n"
    assert held(_one(body, {"key": "occupancy", "value": "80", "unit": "%", "period": "Q2 FY27",
                            "quote": "We target bed occupancy of 80% by FY29"})) == [("occupancy", "a plan, target or guidance, not a figure of a period")]
    assert held(_one(body, {"key": "occupancy", "value": "64", "unit": "%", "period": "latest",
                            "quote": "Bed occupancy at 64% in the quarter"})) == [("occupancy", "no period is named: latest")]
    assert held(_one(body, {"key": "beds_op", "value": "1,240,000", "unit": "beds", "period": "Q2 FY27",
                            "quote": "Operational beds 1,240,000 at the quarter's end"}))[0][1].startswith("F7: 1.24e+06 is outside")
    assert held(_one(body, {"key": "arpob", "value": "61,500", "unit": "Rs", "period": "Q2 FY27", "quote": "ARPOB of 61,500 a day"})) == \
        [("arpob", "the rupee is not written beside it")]
    # a period this document can't report (after it was filed) and one long before it
    assert "is not a period this document" in held(_one(body, {"key": "occupancy", "value": "64", "unit": "%", "period": "Q3 FY27",
                                                               "quote": "Bed occupancy at 64% in the quarter"}))[0][1]
    # the document's own quarter is the only period a figure with no heading beside it can be
    assert held(_one(body, {"key": "occupancy", "value": "64", "unit": "%", "period": "Q1 FY27", "quote": "Bed occupancy at 64% in the quarter"})) == \
        [("occupancy", "no heading beside it names Q1 FY27, and it is not the document's own quarter")]
    assert kept(_one(body, {"key": "occupancy", "value": "64", "unit": "%", "period": "Q2 FY27", "quote": "Bed occupancy at 64% in the quarter"})) == \
        {"occupancy": ("64%", "Q2 FY27", None)}


def test_periods_and_headings_read_as_the_documents_write_them():
    assert C.period_of("Q2FY27") == (date(2026, 9, 30), "quarter") and C.period_of("9M FY26") == (date(2025, 12, 31), "nine_months")
    assert C.period_of("Sep-25") == (date(2025, 9, 30), "point") and C.period_of("quarter ended September 30, 2026") == (date(2026, 9, 30), "quarter")
    assert C.period_of("30.09.2026") == (date(2026, 9, 30), "point") and C.period_of("FY26") == (date(2026, 3, 31), "year")
    # ordinary words are no months: "market share at 10.9%", "may 12"
    assert C.labels("industry market share at 10.9%") == [] and C.period_of("latest") is None
    assert [C.canonical(*C.period_of(p)) for p in ("Q4FY26", "H1 FY27", "9MFY26", "Jun'26")] == ["Q4 FY26", "H1 FY27", "9M FY26", "Jun 2026"]
    assert C.own_period(date(2026, 11, 4)) == date(2026, 9, 30) and C.own_period(date(2026, 7, 1)) == date(2026, 6, 30)
    assert C.own_period(date(2026, 3, 31)) == date(2025, 12, 31)
    # a "000's" unit and the digits of a heading are no figures of the row
    assert [v for _, v in C.numbers("Customer Base 000's 364,192 362,796 0.4% 351,640 3.6%", False)] == [364192.0, 362796.0, 351640.0]
    assert [v for _, v in C.numbers("Q2FY27 Q2FY26 4G customers 12", False)] == [12.0]


# ---------- cement's EBITDA a tonne: worked out by the readers on one period of one document ----------
def test_ebitda_a_tonne_is_worked_out_on_a_matched_period_never_taken_as_stated():
    got = read("ULTRACEMCO")
    rec = {"doc": {"url": "u"}, **got}
    ops = sector_reads.read_company("cement", "ULTRACEMCO", "IN", None, C.with_collected(None, rec))["ops"]
    # 3,094 crore over 33.85 million tonnes, both of Q2 FY26 in one document: the 914 the document states agrees within EBITDA_T_GAP
    assert ops["cem_ebitda_t"].value == 914.0 and ops["cem_ebitda_t"].state == "ok" and ops["cem_ebitda_t"].flags[0].startswith("worked out")
    assert ops["cem_volume"].value == 33.85 and ops["cem_capacity"].value == 166.76 and ops["cem_volume"].source.kind == "document_read"
    assert ops["cem_volume"].period.end == "2025-09-30" and ops["cem_realisation"].value is None if "cem_realisation" in ops else True


def test_an_ebitda_not_of_the_volume_s_scope_is_held_and_volumes_of_another_period_give_no_ebitda_a_tonne():
    body = ("Q2 FY26 performance\nParticulars Volume (Mnt) EBITDA (₹ Crores) EBITDA ₹/Mt\nCement business 30.00 3,094 1,200\n"
            "Sales volume in Q1 FY26 was 29.10 Mnt\n")
    figs = [{"key": "ebitda_q", "value": "3,094", "unit": "Rs crore", "period": "Q2 FY26", "quote": "Cement business 30.00 3,094 1,200"},
            {"key": "cem_volume", "value": "30.00", "unit": "Mnt", "period": "Q2 FY26", "quote": "Cement business 30.00 3,094 1,200"},
            {"key": "ebitda_t_stated", "value": "1,200", "unit": "Rs/Mt", "period": "Q2 FY26", "quote": "Cement business 30.00 3,094 1,200"}]
    got = C.read("X", "cement", {"url": "u", "filed_at": "2025-10-20"}, body, lambda s, t: json.dumps({"figures": figs}))
    assert set(kept(got)) == {"cem_volume"} and held(got)[0][0] == "ebitda_q" and "not one scope" in held(got)[0][1]
    other = [{"key": "ebitda_q", "value": "3,094", "unit": "Rs crore", "period": "Q2 FY26", "quote": "Cement business 30.00 3,094 1,200"},
             {"key": "cem_volume", "value": "29.10", "unit": "Mnt", "period": "Q1 FY26", "quote": "Sales volume in Q1 FY26 was 29.10 Mnt"}]
    got = C.read("X", "cement", {"url": "u", "filed_at": "2025-10-20"}, body, lambda s, t: json.dumps({"figures": other}))
    assert set(kept(got)) == {"ebitda_q", "cem_volume"}
    ops = sector_reads.read_company("cement", "X", "IN", None, C.with_collected(None, {"doc": {"url": "u"}, **got}))["ops"]
    assert ops["cem_ebitda_t"].value is None and ops["cem_ebitda_t"].flags[0].startswith(K.NOT_DISCLOSED)


# ---------- a reported segment split, whole or not at all ----------
def test_a_conglomerate_s_segment_split_is_kept_whole_without_its_parent_or_eliminations():
    got = read("ITC")
    segs = {s["name"]: (s["revenue"], s["share_pct"]) for s in got["segments"]}
    assert segs == {"FMCG - Cigarettes": (9412.18, 41.4), "FMCG - Others": (6210.4, 27.3), "Agri Business": (4912.75, 21.6),
                    "Paperboards, Paper & Packaging": (2201.66, 9.7)}
    assert all(s["share_of"] == "listed segments" and s["period"] == "Q2 FY27" for s in got["segments"])
    # counted by its theme's segment once the split is stored (figures/segments.attribute, F5)
    from app.theme_engine import compat
    from app.theme_engine.contracts import Company, LayerDef, MembershipDecision
    from app.theme_engine.figures import segments as attr
    co = Company(symbol="ITC", region="IN", name="ITC", segments=compat.segments_from(got["segments"]))
    layer = LayerDef(id="cig", name="Cigarettes and tobacco", definition="", family="fmcg")
    a = attr.attribute(co, MembershipDecision(symbol="ITC", role="conglomerate_segment", layer_id="cig"), layer, 78868.0)
    assert a.segment == "FMCG - Cigarettes" and a.state == "ok" and round(a.revenue) == round(78868.0 * 0.414)
    # one segment whose figure is not in its column: no split at all, never a partial one
    bad = json.loads(json.dumps(REPLIES["ITC"]))
    bad["segments"][3]["value"] = "6,812.30"
    got = read("ITC", bad)
    assert got["segments"] == [] and held(got) == [("segments", "Agri Business: the figure is not in Q2 FY27's column")]


# ---------- into the stored data the lens pages read ----------
LENS_KEYS = {"HDFCBANK": {("lender", "casa"): 32.0, ("lender", "nim"): 3.26},
             "APOLLOHOSP": {("ops", "beds_op"): 8522.0, ("ops", "occupancy"): 73.0, ("ops", "alos"): 3.07},
             "ULTRACEMCO": {("ops", "cem_ebitda_t"): 914.0, ("ops", "cem_volume"): 33.85, ("ops", "cem_capacity"): 166.76},
             "BHARTIARTL": {("ops", "arpu"): 256.0, ("ops", "subscribers"): 364.192, ("ops", "subscriber_growth"): 3.6, ("ops", "churn"): 2.9,
                            ("ops", "data_per_user"): 28.3},
             "HDFCLIFE": {("insurer", "vnb_margin"): 24.4, ("insurer", "ape_growth"): 11.0}}
BESIDE = {"HDFCLIFE": {("insurer", "ape"): 11387.0, ("insurer", "vnb"): 2773.0}}       # amounts kept beside the lens's growth and margin


@pytest.mark.parametrize("sym", sorted(LENS_KEYS))
def test_the_figures_reach_the_lens_keys_through_the_engine_s_readers(sym):
    from app.theme_engine.lens import library as L
    fam = DOCS[sym][2]
    rec = {"doc": {"url": doc(sym)["url"], "filed_at": DOCS[sym][1]}, **read(sym)}
    got = sector_reads.read_company(fam, sym, "IN", None, C.with_collected(None, rec))
    names = {(x.bucket, x.key) for k in L.load()[fam].kpis for x in k.figure}
    for (bucket, key), v in {**LENS_KEYS[sym], **BESIDE.get(sym, {})}.items():
        fv = got[bucket][key]
        assert (bucket, key) in names or (bucket, key) in BESIDE.get(sym, {}), (fam, bucket, key)   # the very bucket and key the lens reads
        assert fv.value == v and fv.state == "ok" and fv.source.kind == "document_read" and fv.period.end, (key, fv)


def test_the_documents_reader_merges_the_collected_figures_and_the_newer_period_wins(monkeypatch, kv):
    from app import db, deepdive
    from app.theme_engine.figures import readers
    q1 = {"measures": [{"name": "CASA ratio", "value": "34%", "period": "Q4 FY26", "quote": "CASA ratio 34%",
                        "source": {"url": "old.pdf", "at": "2026-04-19"}}], "segments": [{"name": "Retail", "share_pct": 52.0}]}
    monkeypatch.setattr(deepdive, "stored", lambda key: {"business": q1, "at": "x"} if key == "HDFCBANK" else None)
    monkeypatch.setattr(db, "prefetch_settings", lambda keys: None)
    rec = {"doc": {"url": doc("HDFCBANK")["url"], "filed_at": "2026-07-18"}, **read("HDFCBANK")}
    C.save("HDFCBANK", rec)
    b = readers.documents_reader("IN")("HDFCBANK")
    assert [m["period"] for m in b["measures"]] == ["Q4 FY26", "Q1 FY27", "Q1 FY27"] and b["segments"] == q1["segments"]
    lender = sector_reads.read_company("banks", "HDFCBANK", "IN", None, b)["lender"]
    assert lender["casa"].value == 32.0 and lender["casa"].period.end == "2026-06-30"
    # nothing collected: the document read exactly as before; a US company is never merged
    assert readers.documents_reader("IN")("AXISBANK") is None and readers.documents_reader("US")("HDFCBANK") is None
    # the segments reader falls back to the collected split only where the stored read has none
    C.save("ITC", {"segments": read("ITC")["segments"]})
    src = SimpleNamespace(segments=lambda s: [{"name": "Retail"}] if s == "HDFCBANK" else None)
    readers.with_collected_segments(src, "IN")
    assert src.segments("HDFCBANK") == [{"name": "Retail"}] and [s["name"] for s in src.segments("ITC")][:1] == ["FMCG - Cigarettes"]
    assert src.segments("AXISBANK") is None and readers.with_collected_segments(src, "IN") is src


# ---------- the companies of the opened themes ----------
def _built(rows, layers=(("banks_l", "banks"), ("fmcg_l", "fmcg"))):
    decisions = [SimpleNamespace(symbol=s, role=role, layer_id=layer) for s, role, layer, _ in rows]
    figures = {s: SimpleNamespace(figures={"revenue": SimpleNamespace(value=rev)}) for s, _, _, rev in rows}
    companies = {s: SimpleNamespace(segments=[]) for s, _, _, _ in rows}
    mem = SimpleNamespace(name="Theme", layers=[SimpleNamespace(id=i, family=f, name=i) for i, f in layers], decisions=decisions)
    return SimpleNamespace(membership=mem, figures=figures, companies=companies)


def test_an_opened_theme_notes_its_largest_counted_members_once_a_day(monkeypatch, kv):
    from app.theme_engine.lens import library
    monkeypatch.setattr(library, "family_for", lambda layer, theme: (layer.family, []))
    monkeypatch.setattr(C, "PER_THEME", 4)
    rows = [("SMALLBANK", "core", "banks_l", 900.0), ("HDFCBANK", "core", "banks_l", 300000.0), ("ICICIBANK", "core", "banks_l", 200000.0),
            ("AXISBANK", "core", "banks_l", 120000.0), ("NESTLE", "core", "fmcg_l", 20000.0), ("ITC", "conglomerate_segment", "fmcg_l", 78868.0),
            ("ADJ", "adjacent", "banks_l", 999999.0)]
    assert C.note_theme("IN", "private-banks", _built(rows)) == 4
    want = C.load_want()
    # the largest four of the families read (or a conglomerate whose segment is not stored); an FMCG company's KPIs are not asked, an
    # adjacent company is not counted, the smallest bank waits
    assert sorted(want) == ["AXISBANK", "HDFCBANK", "ICICIBANK", "ITC"] and want["ITC"]["seg"] is True and want["HDFCBANK"]["seg"] is False
    assert [s for s, _ in sorted(want.items(), key=lambda kv_: C.order_key(*kv_))] == ["HDFCBANK", "ICICIBANK", "AXISBANK", "ITC"]
    # a second theme's largest company goes ahead of this theme's second
    assert C.note_theme("IN", "fmcg", _built([("NESTLE", "conglomerate_segment", "fmcg_l", 20000.0)])) == 1
    assert [s for s, _ in sorted(C.load_want().items(), key=lambda kv_: C.order_key(*kv_))][:3] == ["HDFCBANK", "NESTLE", "ICICIBANK"]
    rows = rows + [("NESTLE", "conglomerate_segment", "fmcg_l", 20000.0)]
    n = kv.writes
    C.note_theme("IN", "fmcg", _built([("NESTLE", "conglomerate_segment", "fmcg_l", 20000.0)]))
    assert kv.writes == n                                     # nothing new: not written again
    assert C.note_theme("US", "x", _built(rows)) == 0


# ---------- the idle turn: the day's cap, the cache, the order ----------
def _store(*syms, filed=None):
    st = MemoryDocStore()
    for s in syms:
        d = doc(s, (filed or {}).get(s))
        st.save({**d, "region": "IN", "symbol": s, "link": d["url"]}, [(1, text(s))])
    return st


def _want(kv, **fams):
    kv.set_setting(C.WANT_KEY, json.dumps({s: {"fam": f, "rev": 100.0 - i, "rank": i, "seg": s == "ITC", "themes": ["t"], "day": "2026-12-13"}
                                           for i, (s, f) in enumerate(fams.items())}))


def _asker(calls, fail=()):
    def ask(system, t):
        sym = next(s for s in REPLIES if f"({s}, NSE)" in t)
        calls.append(sym)
        if sym in fail:
            from app.ai_providers import AIError
            raise AIError("the provider is busy")
        return json.dumps(REPLIES[sym])
    return ask


def at(day, hour=11):
    return datetime(2026, 12, day, hour, 0, tzinfo=IST)


def test_the_idle_turn_reads_one_company_at_a_time_largest_first_within_the_day_s_cap(kv):
    st = _store("HDFCBANK", "APOLLOHOSP", "HDFCLIFE", filed={"HDFCLIFE": "2026-10-15"})
    _want(kv, HDFCBANK="banks", APOLLOHOSP="hospitals", HDFCLIFE="insurance")
    calls, env = [], {"KPI_READS_PER_DAY": "2"}
    for _ in range(4):
        C.tick(at(13), st, _asker(calls), env)
    assert calls == ["HDFCBANK", "APOLLOHOSP"] and C.used(at(13))["reads"] == 2      # the day's cap, the largest first
    assert C.stored("HDFCBANK")["doc"]["url"].endswith("HDFCBANK.pdf") and {m["key"] for m in C.stored("HDFCBANK")["measures"]} == {"casa", "nim", "crar"}      # (changed on purpose, depth210: the document's own row of its capital ratio is kept too)
    C.tick(at(14), st, _asker(calls), env)
    assert calls[-1] == "HDFCLIFE"                                                        # the next day, the next company
    # kept per document: looked at again after CHECK_HOURS, never read again while no newer document is filed
    for day in (15, 16):
        n = kv.writes
        assert C.tick(at(day), st, _asker(calls), env) is None
        assert kv.writes == n + 1                   # one write a turn (when each was looked at), never one a company
    assert len(calls) == 3
    n = kv.writes
    assert C.tick(at(16, 13), st, _asker(calls), env) is None and kv.writes == n     # all looked at within CHECK_HOURS: nothing written
    # a newer presentation filed: read again, once
    d = doc("HDFCBANK", "2026-12-10")
    st.save({**d, "url": d["url"].replace(".pdf", "_q3.pdf"), "region": "IN", "symbol": "HDFCBANK", "link": d["url"].replace(".pdf", "_q3.pdf")},
            [(1, text("HDFCBANK"))])
    C.tick(at(17), st, _asker(calls), env)
    C.tick(at(18), st, _asker(calls), env)
    assert calls[3:] == ["HDFCBANK"] and C.stored("HDFCBANK")["doc"]["url"].endswith("_q3.pdf")
    # off: nothing read
    assert C.tick(at(19), st, _asker(calls), {"KPI_READS_PER_DAY": "0"}) is None and len(calls) == 4
    assert C.due({"KPI_READS_PER_DAY": "0"}) is False


def test_a_failed_read_keeps_the_earlier_figures_and_is_tried_again_later_at_most_twice(kv):
    st = _store("HDFCBANK", filed={"HDFCBANK": "2026-10-18"})
    _want(kv, HDFCBANK="banks")
    C.save("HDFCBANK", {"doc": {"url": "older.pdf"}, "measures": [{"key": "casa", "name": "CASA ratio", "value": "34%"}]})
    calls = []
    got = C.tick(at(13), st, _asker(calls, fail={"HDFCBANK"}))
    assert got["done"][0]["outcome"] == "failed" and C.stored("HDFCBANK")["measures"][0]["value"] == "34%"
    C.tick(at(13, 20), st, _asker(calls, fail={"HDFCBANK"}))             # within RETRY_HOURS (and CHECK_HOURS): not tried
    C.tick(at(14, 12), st, _asker(calls, fail={"HDFCBANK"}))
    C.tick(at(15, 13), st, _asker(calls))                               # tried MAX_TRIES times: left
    assert calls == ["HDFCBANK", "HDFCBANK"] and C.stored("HDFCBANK")["tried"]["n"] == 2


def test_a_stale_index_is_looked_up_on_the_exchange_only_outside_the_quiet_hours_and_within_the_day_s_lookups(monkeypatch, kv):
    st = _store("APOLLOHOSP", filed={"APOLLOHOSP": "2026-06-10"})          # older than FRESH_DAYS
    _want(kv, APOLLOHOSP="hospitals", HDFCBANK="banks")
    looked = []

    def from_exchange(sym, today, problems):
        looked.append(sym)
        d = doc(sym, "2026-11-04" if sym == "APOLLOHOSP" else "2026-07-18")
        return ({**d, "url": d["url"].replace(".pdf", "_exchange.pdf")}, text(sym))
    monkeypatch.setattr(C, "from_exchange", from_exchange)
    monkeypatch.setattr(C, "LOOKUPS_PER_DAY", 1)
    C.setup(feed=lambda: object(), docs=lambda: object())
    calls = []
    C.tick(at(13, 23), st, _asker(calls))                               # 11 PM IST: the index only (its older document is read)
    assert looked == [] and calls == ["APOLLOHOSP"] and C.stored("APOLLOHOSP")["doc"]["filed_at"] == "2026-06-10"
    C.tick(at(15, 11), st, _asker(calls))                               # by day: the exchange's newer document, read
    assert looked == ["APOLLOHOSP"] and calls[-1] == "APOLLOHOSP" and C.stored("APOLLOHOSP")["doc"]["filed_at"] == "2026-11-04"
    C.tick(at(15, 12), st, _asker(calls))                               # the day's one lookup is spent: HDFC Bank waits
    assert looked == ["APOLLOHOSP"] and C.stored("HDFCBANK")["none"].startswith("no investor presentation")
    C.tick(at(16, 13), st, _asker(calls))
    assert looked == ["APOLLOHOSP", "HDFCBANK"] and calls[-1] == "HDFCBANK"


def test_the_re_check_job_reads_sector_figures_in_its_idle_turn_only(monkeypatch):
    from app.intel import theme_recheck as R
    from app.intel import theme_routes
    from app.theme_engine import nightly
    monkeypatch.setattr(R, "queue", lambda: 0)
    monkeypatch.setattr(R, "_load", dict)
    monkeypatch.setattr(R, "_turn", lambda phase: nullcontext())
    monkeypatch.setattr(theme_routes, "refresh_sample", lambda who: None)
    monkeypatch.setattr(nightly, "due", lambda now: [])
    ran = []
    monkeypatch.setattr(C, "due", lambda: True)
    monkeypatch.setattr(C, "tick", lambda: ran.append(1) or {"done": [{"symbol": "HDFCBANK", "outcome": "read"}]})
    assert R.Job().tick() is None and ran == [1]
    monkeypatch.setattr(C, "due", lambda: False)
    R.Job().tick()
    assert ran == [1]
    monkeypatch.setattr(R, "_load", lambda: {"todo": [["IN", "x"]]})           # a theme waiting: no idle turn
    monkeypatch.setattr(R, "step", lambda work=None: {"theme": ["IN", "x"]})
    monkeypatch.setattr(C, "due", lambda: True)
    R.Job().tick()
    assert ran == [1]


def test_admin_shows_the_day_s_reads_and_the_list(kv):
    _want(kv, HDFCBANK="banks")
    row = C.admin_row()
    assert row["name"] == "Sector figures from filings" and "at most 20 document reads a day" in row["schedule"]
    assert any("1 companies of the themes opened" in x for x in row["log"])
