"""hist201 (the owner: "Start bank history"): every lens measure keeps a quarterly history, bounded.

- the sector collector keeps every period a kept figure's own quote states (a table row's other columns, a sentence's other periods), each
  checked as a figure of its own, in the record's per-measure series (at most twelve a measure), one span and one basis a line, and never
  replaces a period kept by a later read of it unless a later document states another figure (then it keeps the one it replaced);
- a record read before series were kept gets them from its document's text with no AI read, in the idle turn it already has;
- the results filings' reader keeps the earlier quarters' own figures (gross and net NPA, CET1) within a few further reads, never replacing
  a kept period's figure unless the filing restated it."""
from __future__ import annotations

import json

from app.intel import kpi_collect as C
from app.intel import sector_metrics as S
from tests import test_kpi_collect as T
from tests import test_r23_metrics as R
from tests.test_kpi_collect import kv  # noqa: F401  (the app_settings fixture)


def _pts(series, key):
    return [(p["period"], p["v"]) for p in series.get(key) or []]


# ---------- the collector's series ----------
def test_a_kept_bank_figure_s_table_row_gives_every_period_its_headings_name_on_one_basis():
    got = T.read("HDFCBANK")             # the Q1 FY2027 presentation: "Particulars Sep'23 Mar'24 Mar'25 Dec'25 Mar'26 Jun'26 ... CASA ratio ..."
    assert T.kept(got)["casa"][:2] == ("32%", "Q1 FY27")                      # the latest figure is as before
    assert _pts(got["series"], "casa") == [("Sep 2023", 38.0), ("Mar 2024", 38.0), ("Mar 2025", 35.0), ("Dec 2025", 34.0),
                                           ("Mar 2026", 34.0), ("Q1 FY27", 32.0)]
    assert {p["basis"] for p in got["series"]["casa"]} == {"standalone"}       # the page says STANDALONE
    assert _pts(got["series"], "nim") == [("Q1 FY27", 3.26)]                    # a chart's figures are never laid under headings after them
    assert all(p["source"]["url"].endswith("HDFCBANK.pdf") and p["source"]["at"] == "2026-07-18" for p in got["series"]["casa"])


def test_a_line_keeps_one_span_a_quarter_never_beside_a_half_year():
    got = T.read("APOLLOHOSP")           # "Q2FY27 Q2FY26 YoY H1FY27 H1FY26 YoY": the quarter's occupancy, never the half year's
    assert _pts(got["series"], "occupancy") == [("Q2 FY26", 69.0), ("Q2 FY27", 73.0)]


def _p(end, v, at, url, value=None):
    return {"end": end, "span": "point", "period": end[:7], "v": v, "value": value or f"{v:g}%", "source": {"at": at, "url": url}}


def test_a_kept_period_is_never_replaced_by_a_later_read_of_it_unless_a_later_document_restates_it():
    old = {"casa": [_p("2026-03-31", 34.0, "2026-04-20", "q4"), _p("2026-06-30", 32.0, "2026-07-18", "q1")]}
    same = C.merged_series(old, {"casa": [_p("2026-06-30", 32.0, "2026-10-17", "q2"), _p("2026-09-30", 31.5, "2026-10-17", "q2")]})
    assert [(p["end"], p["source"]["url"]) for p in same["casa"]] == [("2026-03-31", "q4"), ("2026-06-30", "q1"), ("2026-09-30", "q2")]
    restated = C.merged_series(old, {"casa": [_p("2026-06-30", 33.1, "2026-10-17", "q2")]})["casa"][1]
    assert restated["v"] == 33.1 and restated["restated"] == {"v": 32.0, "value": "32%", "at": "2026-07-18", "url": "q1"}
    assert C.merged_series(old, {"casa": [_p("2026-06-30", 33.1, "2026-07-18", "q1")]}) == old        # the same document read again
    assert C.merged_series(old, {"casa": [_p("2026-06-30", 33.1, "2026-04-01", "q0")]}) == old        # an older document: no restatement
    assert C.merged_series(old, {"casa": [_p("2026-06-30", 32.04, "2026-10-17", "q2", "32.0%")]}) == old   # the same figure, rounded
    many = C.merged_series({}, {"casa": [_p(f"{2020 + i // 4}-{(3, 6, 9, 12)[i % 4]:02d}-28", 30.0 + i, "2026-10-17", "q2") for i in range(20)]})
    assert len(many["casa"]) == C.SERIES_MOST and many["casa"][0]["v"] == 38.0                       # the oldest dropped


def test_a_record_read_before_series_seeds_them_from_its_documents_oldest_first():
    rec = {"doc": {"url": "q2", "filed_at": "2026-10-17"}, "measures": [{"key": "casa", "end": "2026-09-30", "v": 31.0, "value": "31%"}],
           "history": [{"doc": {"url": "q1", "filed_at": "2026-07-18"}, "measures": [{"key": "casa", "end": "2026-06-30", "v": 32.0}]},
                       {"doc": {"url": "q4", "filed_at": "2026-04-20"}, "measures": [{"key": "casa", "end": "2026-03-31", "v": 34.0}]}]}
    got = C.seeded_series(rec)["casa"]
    assert [(p["end"], p["v"], p["source"]["url"]) for p in got] == [("2026-03-31", 34.0, "q4"), ("2026-06-30", 32.0, "q1"),
                                                                   ("2026-09-30", 31.0, "q2")]


def test_the_idle_turn_adds_a_read_record_s_series_from_its_document_s_text_with_no_ai_read(kv):  # noqa: F811
    st = T._store("HDFCBANK")
    T._want(kv, HDFCBANK="banks")
    first = T.read("HDFCBANK")
    # (changed on purpose, depth210: a document an earlier reader left mostly unread is read once more, test_depth210; this one is the current reader's)
    old = {"v": 1, "reader": C.READER, "family": "banks", "doc": T.doc("HDFCBANK"), "read_at": "2026-07-20T00:00:00+00:00",
           **{k: v for k, v in first.items() if k != "series"}}
    old["measures"] = [{k: v for k, v in m.items() if k != "basis"} for m in old["measures"]]      # as a record read before hist201
    C.save("HDFCBANK", old)
    calls = []
    got = C.tick(T.at(13), st, T._asker(calls), {"KPI_READS_PER_DAY": "2"})
    rec = C.stored("HDFCBANK")
    assert calls == [] and C.used(T.at(13))["reads"] == 0                    # no AI read, none of the day's reads
    assert got == {"done": [{"symbol": "HDFCBANK", "outcome": "series", "added": 5}]}
    assert rec["series_v"] == C.SERIES_V and len(rec["series"]["casa"]) == 6
    # (changed on purpose, depth210: the same turn adds the document's own row of its capital ratio, with no AI; what was read stays as it was)
    assert rec["measures"][:len(old["measures"])] == old["measures"] and [m["key"] for m in rec["measures"][len(old["measures"]):]] == ["crar"]
    assert C.tick(T.at(14), st, T._asker(calls), {"KPI_READS_PER_DAY": "2"}) is None and calls == []      # done once


def test_a_newer_document_s_read_keeps_the_earlier_series_and_adds_its_own(kv):  # noqa: F811
    from datetime import datetime, timezone
    rec: dict = {}
    w, now = {"fam": "banks"}, datetime(2026, 7, 20, tzinfo=timezone.utc)
    ask = lambda s, t: json.dumps(T.REPLIES["HDFCBANK"])          # noqa: E731
    C._read_one("HDFCBANK", w, {**T.doc("HDFCBANK"), "url": "u1"}, "u1", T.text("HDFCBANK"), ask, {"casa", "nim"}, rec, now)
    later = T.text("HDFCBANK").replace("Particulars Sep'23 Mar'24 Mar'25 Dec'25 Mar'26 Jun'26", "Particulars Mar'24 Mar'25 Dec'25 Mar'26 Jun'26 Sep'26") \
        .replace("CASA ratio 38% 38% 35% 34% 34% 32%", "CASA ratio 38% 35% 34% 34% 33% 31%")
    reply = {"figures": [{"key": "casa", "value": "31", "unit": "%", "period": "Sep'26", "quote": "CASA ratio 38% 35% 34% 34% 33% 31%"}]}
    C._read_one("HDFCBANK", w, {**T.doc("HDFCBANK", "2026-10-17"), "url": "u2"}, "u2", later, lambda s, t: json.dumps(reply), {"casa", "nim"}, rec, now)
    casa = {p["period"]: p for p in rec["series"]["casa"]}
    assert [p["v"] for p in rec["series"]["casa"]] == [38.0, 38.0, 35.0, 34.0, 34.0, 33.0, 31.0]
    assert casa["Sep 2023"]["source"]["url"] == "u1" and casa["Mar 2024"]["source"]["url"] == "u1"        # kept as first filed
    jun = next(p for p in rec["series"]["casa"] if p["end"].startswith("2026-06"))
    assert jun["v"] == 33.0 and jun["restated"]["v"] == 32.0                                               # the later document restated it
    assert rec["history"][0]["doc"]["url"] == "u1" and rec["series_v"] == C.SERIES_V


# ---------- the results filings' earlier quarters ----------
def _bank(end, start, ytd, gnpa, adv=True):
    return R.bank_doc(end, start, ytd, 900, 500, gnpa=gnpa, nnpa=gnpa / 3, prov=20, adv=1000 if adv else None, dep=1200 if adv else None)


def _rows():
    names = [("30-SEP-2026", "S26"), ("30-JUN-2026", "J26"), ("31-MAR-2026", "M26"), ("31-DEC-2025", "D25"), ("30-SEP-2025", "S25")]
    docs = {R.ARCH + f"INTEGRATED_FILING_BANKING_{n}_WEB.xml": d for (_q, n), d in zip(names, (
        _bank("2026-09-30", "2026-07-01", "2026-04-01", 0.0111), _bank("2026-06-30", "2026-04-01", "2026-04-01", 0.0117),
        _bank("2026-03-31", "2026-01-01", "2025-04-01", 0.0124), _bank("2025-12-31", "2025-10-01", "2025-04-01", 0.0130),
        _bank("2025-09-30", "2025-07-01", "2025-04-01", 0.0136)))}
    return R.FakeNse([R.lst(q, R.ARCH + f"INTEGRATED_FILING_BANKING_{n}_WEB.xml") for q, n in names]), docs


def test_a_results_read_keeps_the_earlier_quarters_own_figures_within_its_further_reads():
    nse, docs = _rows()
    read = []
    got = S.read_india("BANKA", "bank", nse, fetch=lambda u: read.append(u) or docs[u], pause=0, have={"2026-09-30"}, backfill=2)
    assert len(read) == 4                       # the latest, the year before (as before) and two earlier quarters
    assert [(e["end"], e["metrics"]["gnpa_f"]["v"]) for e in got["earlier"]] == [("2026-06-30", 1.17), ("2026-03-31", 1.24), ("2025-09-30", 1.36)]
    assert set(got["earlier"][0]["metrics"]) == {"gnpa_f", "nnpa_f", "cet1"} and "standalone" in got["earlier"][0]["metrics"]["gnpa_f"]["source"]
    read.clear()
    again = S.read_india("BANKA", "bank", nse, fetch=lambda u: read.append(u) or docs[u], pause=0,
                         have={"2026-09-30", "2026-06-30", "2026-03-31", "2025-09-30"}, backfill=2)
    assert len(read) == 3 and [e["end"] for e in again["earlier"]] == ["2025-12-31"]          # only what is not kept
    assert "earlier" not in S.read_india("BANKA", "bank", nse, fetch=lambda u: docs[u], pause=0)   # no backfill asked: as before


def test_the_earlier_quarters_fill_the_history_never_replacing_a_kept_figure_unless_restated():
    old = {"end": "2026-06-30", "metrics": {"gnpa_f": {"v": 1.17, "period": "Jun 2026", "source": "a"}},
           "history": [{"end": "2026-03-31", "metrics": {"gnpa_f": {"v": 1.24, "period": "Mar 2026", "source": "a"},
                                                         "credit_cost": {"v": 0.5, "source": "a"}}}]}
    new = {"end": "2026-09-30", "metrics": {"gnpa_f": {"v": 1.11, "source": "b"}},
           "earlier": [{"end": "2026-03-31", "metrics": {"gnpa_f": {"v": 1.24, "source": "b"}, "cet1": {"v": 17.0, "source": "b"}}},
                       {"end": "2025-12-31", "metrics": {"gnpa_f": {"v": 1.30, "source": "b"}}},
                       {"end": "2026-06-30", "metrics": {"gnpa_f": {"v": 1.19, "source": "b"}}}]}
    got = S.with_history(new, old)
    by = {h["end"]: h["metrics"] for h in got["history"]}
    assert "earlier" not in got and [h["end"] for h in got["history"]] == ["2026-06-30", "2026-03-31", "2025-12-31"]
    assert by["2026-03-31"]["gnpa_f"] == {"v": 1.24, "period": "Mar 2026", "source": "a"}          # the kept figure stays as filed
    assert by["2026-03-31"]["cet1"]["v"] == 17.0 and by["2026-03-31"]["credit_cost"]["v"] == 0.5   # filled where it had none
    assert by["2026-06-30"]["gnpa_f"]["v"] == 1.19 and by["2026-06-30"]["gnpa_f"]["restated"] == {"v": 1.17, "source": "a"}
    same = S.with_history({"end": "2026-06-30", "metrics": {"gnpa_f": {"v": 1.2, "source": "c"}}}, old)
    assert same["metrics"]["gnpa_f"]["restated"] == {"v": 1.17, "source": "a"}                      # the latest period restated


def test_a_piece_kept_before_its_earlier_quarters_is_read_once_more_on_the_worker_never_in_the_dive_s_time(monkeypatch):
    kept = {"family": "bank", "end": "2026-09-30", "metrics": {"gnpa_f": {"v": 1.1}}}
    queued, now = [], [2_000_000_000.0]
    monkeypatch.setattr(S, "stored", lambda region, symbol: kept)
    monkeypatch.setattr(S, "queue", lambda region, symbol, family, again=False: queued.append((symbol, family, again)))
    monkeypatch.setattr(S, "read", lambda *a: (_ for _ in ()).throw(AssertionError("read in the dive's time")))
    monkeypatch.setattr(S.time, "time", lambda: now[0])
    monkeypatch.setattr(S, "_hist_tried", {})
    get = S.reader("IN")
    assert get("BANKA", "bank") is kept and get("BANKA", "bank") is kept
    assert queued == [("BANKA", "bank", "hist")]                       # once, however many dives ask, until HIST_RETRY has passed
    now[0] += S.HIST_RETRY
    get("BANKA", "bank")
    assert len(queued) == 2
    kept["hist_v"] = S.HIST_V
    now[0] += S.HIST_RETRY
    get("BANKA", "bank")
    assert len(queued) == 2 and not S.hist_due(kept, "bank") and not S.hist_due({**kept, "hist_v": 0}, "us")


def test_a_company_s_deck_inputs_queue_its_earlier_quarters_once_too(monkeypatch):
    from app.company_engine import inputs as I
    kept = {"family": "insurer", "end": "2026-09-30", "metrics": {"solvency": {"v": 1.9}}}
    queued = []
    monkeypatch.setattr(S, "stored", lambda region, symbol: kept)
    monkeypatch.setattr(S, "queue", lambda region, symbol, family, again=False: queued.append((symbol, family, again)))
    monkeypatch.setattr(S, "_hist_tried", {})
    assert I._sector_metrics("IN", "LIFEA") is kept and I._sector_metrics("IN", "LIFEA") is kept
    assert queued == [("LIFEA", "insurer", "hist")]
