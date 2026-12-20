"""hist201: a bank's lens history from a real presentation's stated quarters.

HDFC Bank's Q1 FY2027 earnings presentation (filed 18 Jul 2026; tests/fixtures/kpi_collect/HDFCBANK_q1fy27_presentation.txt, its text as
the exchange serves it) states its CASA ratio in a table row over six period ends ("Particulars Sep'23 Mar'24 Mar'25 Dec'25 Mar'26 Jun'26
... CASA ratio 38% 38% 35% 34% 34% 32%") and its NIM for the quarter (3.26%). The golden HDFCBANK capture (16 Dec 2026) holds the collector's
read of the Q2 FY2027 presentation (filed 17 Oct 2026): CASA 32% at Sep 2026, NIM 3.16% for the quarter. `hdfc_q1_then_q2` is the record the
collector keeps after reading Q1 and then Q2 (kpi_collect._read_one's steps, the Q1 reply of tests/fixtures/kpi_collect/replies.json):
nothing in it is typed in by hand; every figure is read off one of the two documents by the collector's own checks."""
from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path

from app.intel import kpi_collect as C
from tests.company_engine import cdeck1a_fixtures as FX

FIX = Path(__file__).resolve().parent.parent / "fixtures" / "kpi_collect"
Q1_DOC = {"url": "https://nsearchives.nseindia.com/corporate/HDFCBANK_q1fy27.pdf", "title": "Q1 FY2027 Earnings Presentation",
          "filed_at": "2026-07-18", "kind": "presentation"}


def q1_text() -> str:
    return (FIX / "HDFCBANK_q1fy27_presentation.txt").read_text()


def q1_reply() -> dict:
    return json.loads((FIX / "replies.json").read_text())["HDFCBANK"]


def hdfc_q1_then_q2() -> dict:
    """The collector's HDFCBANK record after reading the Q1 FY2027 presentation and then the Q2 FY2027 one (the golden capture's read)."""
    q2 = copy.deepcopy(FX.golden("hdfcbank")["kpi_collect"])
    rec: dict = {}
    w = {"fam": "banks"}
    now = datetime(2026, 7, 20, 6, tzinfo=timezone.utc)
    C._read_one("HDFCBANK", w, Q1_DOC, Q1_DOC["url"], q1_text(), lambda s, t: json.dumps(q1_reply()), {"casa", "nim"}, rec, now)
    # the Q2 read, as the capture holds it: its document's figures (their quotes' headings are not in the capture, so its series is its
    # kept figures alone), merged over the Q1 record the way _read_one merges a newer document's read
    base = rec["series"]
    C.with_history(rec, q2["doc"]["url"])
    q2_series = C.seeded_series({"measures": q2["measures"], "doc": q2["doc"]})
    rec.update({k: v for k, v in q2.items() if k not in ("history", "series", "series_v")})
    rec["series"], rec["series_v"] = C.merged_series(base, q2_series), C.SERIES_V
    return rec


def hdfc_inputs() -> dict:
    """The golden HDFCBANK inputs with the collector's record after both reads."""
    inp = copy.deepcopy(FX.golden("hdfcbank"))
    inp["kpi_collect"] = hdfc_q1_then_q2()
    return inp
