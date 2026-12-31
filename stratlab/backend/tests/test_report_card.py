"""Management report card: periods parsed, targets pulled from calls cleaned (sourced, forward-looking only), checked
against the reported numbers, repeats counted once, and the endpoint gated, stored and limited like the other reads."""
import json
from datetime import date

from app import deepdive, report_card as rc
from tests.test_deepdive import FakeDocs, api, company  # noqa: F401  (api is a fixture)


def test_periods():
    assert rc.parse_period("FY26") == {"kind": "FY", "fy": 2026}
    assert rc.parse_period("FY 2025-26") == {"kind": "FY", "fy": 2026}
    assert rc.parse_period("fy'27") == {"kind": "FY", "fy": 2027}
    assert rc.parse_period("2025-26") == {"kind": "FY", "fy": 2026}
    assert rc.parse_period("Q2 FY26") == rc.parse_period("2QFY26") == rc.parse_period("Q2FY2026") == {"kind": "Q", "fy": 2026, "q": 2}
    assert rc.parse_period("next year") is None and rc.parse_period(None) is None
    assert rc.period_end({"kind": "Q", "fy": 2026, "q": 2}) == date(2025, 9, 30)
    assert rc.period_end({"kind": "Q", "fy": 2026, "q": 4}) == date(2026, 3, 31)
    assert rc._table_label({"kind": "Q", "fy": 2026, "q": 3}) == "Dec 2025" and rc._table_label({"kind": "FY", "fy": 2025}) == "Mar 2025"


CALLS = {"S1": {"title": "Q4 FY24 call transcript", "at": "2024-05-10T10:00", "url": "u-old", "kind": "transcript"},
         "S2": {"title": "Q2 FY25 call transcript", "at": "2024-11-10T10:00", "url": "u-mid", "kind": "transcript"}}


def g(metric, low, period, source="S1", high=None, what="target"):
    return {"metric": metric, "low": low, "high": high, "period": period, "what": what, "quote": "we expect", "source": source}


AI = {"guidance": [g("revenue_growth", 15, "FY25", high=18), g("margin", 21, "FY25", what="EBITDA margin of 21%"), g("capex", "25", "FY25"),
                   g("profit growth", 30, "FY25"), g("revenue_growth", 20, "FY27"), g("other", None, None, what="Start the new plant"),
                   g("revenue_growth", 12, "FY24"),                  # FY24 had ended when this was said: a result, not a promise
                   g("margin", 20, "FY25", source="S9"),             # not one of the calls read
                   g("revenue_growth", 15, "FY25", source="S2", high=18),   # repeated: counted once
                   g("margin", 19.5, "FY25", source="s2", what="EBITDA margin of 19.5%"),           # lowered later: shown as a revision
                   g("margin", None, "FY26", what="better margins")]}  # no figure: kept as a qualitative promise


def test_clean_keeps_sourced_forward_targets():
    out = rc.clean(AI, CALLS)              # no texts given: quotes aren't checked here (see the next tests)
    assert len(out) == 9
    assert not any(x["period"] == "FY24" for x in out) and all(x["source"]["url"] in ("u-old", "u-mid") for x in out)
    capex = next(x for x in out if x["metric"] == "capex")
    assert capex["low"] == 25.0 and capex["period"] == "FY25"
    assert next(x for x in out if x["what"] == "better margins")["metric"] == "other"
    assert any(x["metric"] == "profit_growth" for x in out)


def test_checked_against_the_numbers():
    nums = deepdive.numbers(company())    # FY25: sales 200 (+17.6%), profit 25 (+25%), OPM 19, capex 23
    card = rc.view({"guidance": rc.clean(AI, CALLS), "read": [], "at": "x"}, nums, today=date(2026, 9, 30))
    by = {(r["metric"], r["period"]): r for r in card["rows"]}
    assert by[("revenue_growth", "FY25")]["result"] == "met" and by[("revenue_growth", "FY25")]["actual"] == 17.6
    # (changed on purpose, Release 236: the target says which margin it is, and a share met isn't worked out from fewer than five settled targets)
    assert by[("ebitda_margin", "FY25")]["result"] == "missed" and by[("ebitda_margin", "FY25")]["revised"]["low"] == 19.5
    assert by[("capex", "FY25")]["result"] == "met" and by[("capex", "FY25")]["unit"] == "crore"     # 23 vs 25: within 10%
    assert by[("profit_growth", "FY25")]["result"] == "missed"
    assert by[("revenue_growth", "FY27")]["result"] == "pending"
    assert sum(r["metric"] == "revenue_growth" and r["period"] == "FY25" for r in card["rows"]) == 1
    assert (card["met"], card["missed"], card["pending"], card["unchecked"], card["score"]) == (2, 2, 1, 0, None)
    assert card["no_figure"] == 2 and all(r["why"] for r in card["rows"] if r["result"] == "unchecked")      # two plans with no figure, each says so


def test_quarterly_targets_use_the_quarter_a_year_earlier():
    nums = {"years": [], "quarters": [{"quarter": q, "sales": s, "profit": 5, "opm": o} for q, s, o in
                                      [("Jun 2024", 40, 18), ("Sep 2024", 45, 19), ("Dec 2024", 50, 19), ("Mar 2025", 52, 20),
                                       ("Jun 2025", 48, 19), ("Sep 2025", 54, 20)]]}
    row = rc.check({"metric": "revenue_growth", "low": 18.0, "high": None, "period": "Q2 FY26"}, nums, date(2026, 1, 1))
    assert row["actual"] == 20.0 and row["result"] == "met"
    assert rc.check({"metric": "ebitda_margin", "low": 21.0, "high": None, "period": "Q2 FY26"}, nums)["result"] == "missed"
    assert rc.check({"metric": "revenue_growth", "low": 18.0, "high": None, "period": "Q3 FY26"}, nums, date(2026, 1, 20))["result"] == "pending"


def test_calls_spread_over_two_years():
    docs = [{"kind": "transcript", "at": f"2026-{m:02d}-01", "title": str(m), "url": str(m)} for m in range(1, 10)]
    docs.append({"kind": "presentation", "at": "2026-09-05", "title": "p", "url": "p"})
    picked = rc.pick_calls(docs)
    assert len(picked) == rc.MAX_CALLS and picked[0]["at"] == "2026-09-01" and picked[-1]["at"] == "2026-01-01"


def test_endpoint_reads_calls_once_and_counts_toward_the_limit(api, monkeypatch):  # noqa: F811
    c, who, _calls, usage = api
    seen = []

    def complete(system, text, **kw):
        seen.append(text)
        return json.dumps({"guidance": [{"metric": "margin", "low": 20, "period": "FY27", "what": "20% EBITDA margin", "quote": "capex of Rs 500 crore", "source": "S1"}]})
    monkeypatch.setattr(rc, "complete", complete)
    # (updated on purpose, FREE-TIER: the test's daily cap of 2 is RESEARCH_AI_PER_DAY, Basic's now; Free has its own 5)
    who["p"] = {"id": "u1", "plan": "pro", "_plan": "pro", "_paid_plan": "basic"}
    assert c.get("/research/deep/ACME").json()["card"] is None
    v = c.post("/research/deep/ACME/card").json()
    row = v["card"]["rows"][0]
    assert row["result"] == "pending" and row["source"]["title"] == "Q1 FY27 call transcript" and usage.count("research_ai") == 1
    assert v["card"]["problems"] and not v["card_stale"] and v["calls"] == 2
    c.post("/research/deep/ACME/card")                       # fresh: no new AI call
    assert len(seen) == 1 and usage.count("research_ai") == 1
    c.post("/research/deep/ACME/card?refresh=true")
    assert c.post("/research/deep/ACME/card?refresh=true").status_code == 429


def test_relative_periods_resolve_from_the_call_date():
    said = date(2025, 8, 10)                                    # in FY26
    assert rc.fy_of(said) == 2026 and rc.fy_of(date(2026, 2, 1)) == 2026 and rc.fy_of(date(2026, 4, 1)) == 2027
    assert rc.parse_period("next year", said) == {"kind": "FY", "fy": 2027}
    assert rc.parse_period("this fiscal", said) == {"kind": "FY", "fy": 2026}
    assert rc.parse_period("current financial year", said) == {"kind": "FY", "fy": 2026}
    assert rc.parse_period("Q3 FY26", said) == {"kind": "Q", "fy": 2026, "q": 3}
    assert rc.parse_period("next year") is None                 # without a date it can't be pinned down
    out = rc.clean({"guidance": [g("revenue_growth", 15, None, what="15% growth next year")]},
                   {"S1": {"title": "Call", "at": "2025-08-10T10:00", "url": "u"}})
    assert out[0]["period"] == "FY27"


def test_made_up_quotes_and_analyst_numbers_are_dropped():
    text = ("Analyst: Would margins reach 25%? CFO: We are confident EBITDA margin will be about 21% for the full year. "
            "We plan capex of Rs 1,200 crore in FY27 for new beds.")
    items = {"guidance": [
        {"metric": "margin", "low": 21, "period": "FY26", "what": "21% margin", "quote": "EBITDA margin will be about 21% for the full year", "source": "S1"},
        {"metric": "margin", "low": 25, "period": "FY26", "what": "25% margin", "quote": "margins will reach 25% by the end of the year", "source": "S1"},
        {"metric": "capex", "low": 1200, "period": "FY27", "what": "Capex", "quote": "capex of Rs 1,200 crore in FY27", "source": "S1"}]}
    labels = {"S1": {"title": "Call", "at": "2025-08-10T10:00", "url": "u"}}
    out = rc.clean(items, labels, {"S1": text})
    assert [x["low"] for x in out] == [21.0, 1200.0]          # the 25% "quote" isn't in the call


def test_each_call_is_read_on_its_own_and_a_cut_off_reply_keeps_what_is_complete(monkeypatch):
    calls = [{"kind": "transcript", "at": f"2025-{m:02d}-10T10:00", "title": f"Call {m}", "url": f"u{m}"} for m in (5, 8, 11)]
    texts = {"u5": "We expect revenue growth of 15% in FY26.", "u8": "EBITDA margin should be 22% in FY27.", "u11": "x"}
    seen = []

    def complete(system, text, **kw):
        seen.append(text)
        if "Call 8" in text:      # cut off after the first complete item
            return '{"guidance": [{"metric": "margin", "low": 22, "period": "FY27", "what": "22% margin", "quote": "EBITDA margin should be 22% in FY27", "source": "S1"}, {"metric": "capex", "lo'
        if "Call 11" in text:
            raise rc.AIError("busy")
        return json.dumps({"guidance": [{"metric": "revenue_growth", "low": 15, "period": "FY26", "what": "15% growth",
                                         "quote": "revenue growth of 15% in FY26", "source": "S1"}]})
    monkeypatch.setattr(rc, "complete", complete)
    out = rc.read("ACME", "Acme", calls, FakeDocs(texts), (None, None))
    assert len(seen) == 3 and all(t.count("[S1]") == 1 for t in seen) and "CALL DATE: 2025-08-10 (that is FY26)" in seen[1]
    assert sorted(x["low"] for x in out["guidance"]) == [15.0, 22.0]
    assert [r["title"] for r in out["read"]] == ["Call 11", "Call 8", "Call 5"][1:] and any("Call 11" in p for p in out["problems"])
    monkeypatch.setattr(rc, "complete", lambda *a, **k: (_ for _ in ()).throw(rc.AIError("down")))
    import pytest
    with pytest.raises(rc.AIError):
        rc.read("ACME", "Acme", calls, FakeDocs(texts), (None, None))


def test_targets_are_settled_from_what_the_company_said_later(monkeypatch):
    from datetime import date
    g0 = {"metric": "other", "low": 85, "high": 90, "period": "FY26", "what": "Loan-to-deposit ratio 85-90%", "unit": "%",
          "quote": "", "said_at": "2025-01-20", "source": {}}
    out = {"problems": [], "guidance": [
        dict(g0),
        {"metric": "other", "low": 60, "high": None, "period": "FY26", "what": "Retail mix about 60%", "unit": "%",
         "quote": "", "said_at": "2025-01-20", "source": {}},
        {"metric": "other", "low": 40, "high": None, "period": "Q3 FY26", "what": "CASA ratio 40%", "unit": "%",
         "quote": "", "said_at": "2025-01-20", "source": {}},
        {"metric": "other", "low": 40, "high": None, "period": "FY28", "what": "CASA ratio 40%", "unit": "%",
         "quote": "", "said_at": "2025-01-20", "source": {}}]}
    feb = {"title": "Q3 FY26 call", "at": "2026-02-10T10:00", "url": "https://x/q3.pdf", "kind": "transcript"}
    may = {"title": "Q4 FY26 call", "at": "2026-05-20T10:00", "url": "https://x/q4.pdf", "kind": "transcript"}
    pairs = [(feb, "Our loan to deposit ratio is at 95% this quarter and we will bring it down. CASA ratio was 38% in the quarter. " * 30),
             (may, "For the full year FY26 the loan to deposit ratio came in at 88% as we guided. Retail mix ended the year at 55%. " * 30)]
    seen = {}

    def fake(system, text, **k):
        seen["text"] = text
        return json.dumps({"results": [
            {"id": "T1", "actual": 95, "met": False, "quote": "Our loan to deposit ratio is at 95% this quarter", "source": "S1"},  # before FY26 ended
            {"id": "T1", "actual": 88, "met": True, "quote": "the loan to deposit ratio came in at 88% as we guided", "source": "S2"},
            {"id": "T2", "actual": 61, "met": True, "quote": "Retail mix ended the year at 55%", "source": "S2"},     # number not in the quote
            {"id": "T3", "actual": 38, "met": False, "quote": "CASA ratio was 38% in the quarter", "source": "S1"},
            {"id": "T3", "actual": 41, "met": True, "quote": "CASA ratio of 41% achieved", "source": "S2"}]})          # not in the document
    monkeypatch.setattr(rc, "complete", fake)
    rc.settle(out, pairs, (None, None), "Bank", 3, today=date(2026, 10, 3))
    g = out["guidance"]
    assert g[0]["doc_check"]["actual"] == 88 and g[0]["doc_check"]["met"] and g[0]["doc_check"]["source"]["title"] == "Q4 FY26 call"
    assert "doc_check" not in g[1]                     # the quoted number isn't the one claimed
    assert g[2]["doc_check"]["actual"] == 38 and g[2]["doc_check"]["met"] is False
    assert "doc_check" not in g[3] and "FY28" not in seen["text"]          # FY28 hasn't ended: not even asked
    row = rc.check(g[0], {"years": [], "quarters": []}, date(2026, 10, 3))
    assert row["result"] == "met" and row["actual"] == 88 and row["settled_by"]["quote"].startswith("the loan")
    assert rc.check(g[2], {"years": [], "quarters": []}, date(2026, 10, 3))["result"] == "missed"
    assert rc.calls_for(1) == 4 and rc.calls_for(2) == 6 and rc.calls_for(5) == 12


# ---- UI-CO item 7: the owner's report card for a company whose targets showed "0.2%" for a 20% CAGR, a PAT margin filed as the operating
# margin, a statement about the past counted as a target, and half the card "couldn't check" ----
LABELS = {"S1": {"title": "Q2 FY26 call", "at": "2025-11-14T10:00", "url": "u1", "kind": "transcript"}}
NUMS = {"fye": 3, "unit": "₹ crore", "quarters": [],
        "years": [{"year": "Mar 2024", "sales": 1000.0, "profit": 20.0, "opm": 2.5, "roe": 10.0}, {"year": "Mar 2025", "sales": 1241.0, "profit": 30.0, "opm": 2.9, "roe": 14.0},
                  {"year": "Mar 2026", "sales": 1400.0, "profit": 35.0, "opm": 2.7, "roe": 16.0}]}


def item(metric, low, period, what, quote, high=None, **more):
    return {"metric": metric, "low": low, "high": high, "period": period, "what": what, "quote": quote, "source": "S1", **more}


def one(**kw):
    out = rc.clean({"guidance": [item(**kw)]}, LABELS)
    assert len(out) == 1, out
    return out[0]


def test_a_percentage_is_shown_as_management_said_it():
    a = one(metric="revenue_growth", low=0.2, period="FY28", what="CAGR of 20%", quote="we will keep a CAGR of 20% for the next few years")
    assert (a["low"], a["high"]) == (20.0, None) and a["unit"] == "%"
    b = one(metric="revenue_growth", low=0.3, high=0.5, period="FY28", what="30-50% growth in the business", quote="in the excess of 30% to 50% growth on a Y-O-Y basis we expect")
    assert (b["low"], b["high"]) == (30.0, 50.0)
    assert one(metric="margin", low=0.5, period="FY28", what="0.5% margin gain", quote="we expect a 0.5% gain in margin")["low"] == 0.5     # really 0.5: left alone
    assert one(metric="margin", low=20, period="FY28", what="20% margin", quote="we expect twenty percent")["low"] == 20.0
    assert one(metric="revenue_growth", low=0.2, period="FY28", what="20 percent", quote="we expect twenty percent growth")["low"] == 20.0   # no digits said: a fraction is a percentage
    # a card stored with the fraction is shown right, and once
    stored = {"guidance": [{**a, "low": 0.2, "high": None}, {**b, "low": 0.3, "high": 0.5, "period": "FY29"}], "read": [], "at": "x"}
    got = sorted((r["low"], r["high"] or 0) for r in rc.view(stored, NUMS, date(2026, 10, 1))["rows"])
    assert got == [(20.0, 0), (30.0, 50.0)]


def test_a_pat_margin_is_a_net_margin_and_is_checked_as_one():
    t = one(metric="margin", low=1.5, period="FY26", what="PAT margin of 1.5%", quote="1.5% is a safer PAT margin which we can consider")
    assert t["metric"] == "net_margin" and rc.METRICS[t["metric"]] == "Net margin"
    t2 = one(metric="margin", low=3.0, period="FY26", what="PAT margin of 3%", quote="we expect a PAT margin of 3% this year")
    row = rc.check(t2, NUMS, date(2026, 10, 1))
    assert row["actual"] == 2.5 and row["result"] == "missed"                    # 35 / 1400, not the 2.7% operating margin
    assert rc.check(one(metric="margin", low=2.7, period="FY26", what="EBITDA margin", quote="we expect EBITDA margin of 2.7% in FY26"), NUMS, date(2026, 10, 1))["result"] == "met"
    g = one(metric="margin", low=5, period="FY26", what="gross margins", quote="we normally expect gross margins of around 5% from us")
    assert g["metric"] == "gross_margin"
    r = rc.check(g, NUMS, date(2026, 10, 1))
    assert r["result"] == "unchecked" and "Gross margin" in r["why"] and r["actual"] is None         # never set against the EBITDA margin


def test_a_statement_about_the_past_or_an_analysts_question_is_not_a_target():
    texts = {"S1": ""}
    past = {"guidance": [item("revenue_growth", 20, "FY27", "CAGR of 20%", "our CAGR has been 20% for last 20 years"),
                         item("revenue_growth", 15, "FY27", "15% growth in the topline", "are we expecting similar at least 10% to 15% growth in the topline?"),
                         item("other", None, "FY27", "add brand-wise revenue", "add the brand-wise revenue contribution for each quarter sir like what you have did"),
                         item("revenue_growth", 20, "FY27", "20% growth", "we have grown 20% and we expect to keep that going next year")]}
    out = rc.clean(past, LABELS)
    assert [x["what"] for x in out] == ["20% growth"]
    stored = {"guidance": [{**x, "source": {}} for x in rc.clean({"guidance": [past["guidance"][3]]}, LABELS)] +
              [{"metric": "revenue_growth", "low": 0.2, "high": None, "period": "FY27", "what": "CAGR of 20%", "quote": "our CAGR has been 20% for last 20 years",
                "said_at": "2025-11-14", "source": {}, "unit": "%"}], "read": [], "at": "x"}
    assert len(rc.view(stored, NUMS, date(2026, 10, 1))["rows"]) == 1          # a card stored before shows no history either


def test_topline_is_revenue_growth_not_profit_growth():
    t = one(metric="profit_growth", low=10, high=15, period="FY27", what="10% to 15% growth in the topline", quote="we expect at least 10% to 15% growth in the topline")
    assert t["metric"] == "revenue_growth"
    p = one(metric="revenue_growth", low=20, period="FY27", what="PAT growth of 20%", quote="we are confident of PAT growth of 20%")
    assert p["metric"] == "profit_growth"
    e = one(metric="other", low=12, period="FY26", what="EBITDA growth of 12%", quote="we expect EBITDA growth of 12% this year", unit="%")
    assert e["metric"] == "ebitda_growth"
    assert rc.check(e, NUMS, date(2026, 10, 1))["actual"] == 5.0                 # 1400 x 2.7% = 37.8 against 1241 x 2.9% = 36.0


def test_what_cannot_be_checked_says_why_and_what_can_is_settled():
    today = date(2026, 10, 1)
    rows = {
        "roe": one(metric="other", low=15, period="FY26", unit="%", what="ROE target", quote="we envision that +15% ROE we will reach"),
        "no period": one(metric="net_margin", low=1.5, period=None, what="PAT margin of 1.5%", quote="1.5% is a safer PAT margin for the long run we will see"),
        "segment": one(metric="revenue_growth", low=30, high=50, period="FY27", what="30-50% growth in enterprise business", quote="we expect 30% to 50% growth in our enterprise business"),
        "multiple": one(metric="revenue_growth", low=3, high=4, period="FY27", what="semiconductor business growth at least 3x or 4x", quote="we expect growth at least 3x or 4x of overall growth"),
        "plan": one(metric="other", low=None, period="FY27", what="start a plant", quote="we will start the new plant"),
    }
    res = {k: rc.check(v, NUMS, today) for k, v in rows.items()}
    assert res["roe"]["result"] == "met" and res["roe"]["actual"] == 16.0                       # the equity is in the reported tables: settled
    assert res["no period"]["result"] == "unchecked" and "No year" in res["no period"]["why"]
    assert res["segment"]["result"] == "unchecked" and "enterprise" in res["segment"]["why"] and "whole company" in res["segment"]["why"]
    assert res["multiple"]["result"] == "unchecked" and rows["multiple"]["unit"] == "x"
    assert res["plan"]["result"] == "unchecked" and res["plan"]["qualitative"] and res["plan"]["why"]
    card = rc.view({"guidance": list(rows.values()), "read": [], "at": "x"}, NUMS, today)
    assert card["unchecked"] == 3 and card["no_figure"] == 1 and card["met"] == 1                # the plan with no figure is not "couldn't check"
    assert all(r.get("why") for r in card["rows"] if r["result"] == "unchecked")


# ---------- ai117 (021): numeric guidance read from the words, settled against the next reported period, said plainly when there is none ----------
def test_ai117_numeric_guidance_from_release_words_without_ai():
    said = date(2025, 8, 20)
    text = ("Revenue is expected to be $43.0 billion, plus or minus 2%, in the third quarter of fiscal 2026. "
            "We expect revenue growth of 15 to 18% in FY26. We target an EBITDA margin of about 20% for FY27. "
            "Our revenue grew 18% last year. The company does not provide guidance for FY27 revenue growth of 12%. Capex of Rs 1,500 crore is planned in FY26.")
    got = {(g["metric"], g["period"]): g for g in rc.outlook_guidance(text, said, 3)}
    assert got[("revenue", "Q3 FY26")]["low"] == 42140.0 and got[("revenue", "Q3 FY26")]["high"] == 43860.0 and got[("revenue", "Q3 FY26")]["unit"] == "million"
    assert (got[("revenue_growth", "FY26")]["low"], got[("revenue_growth", "FY26")]["high"]) == (15.0, 18.0)
    assert got[("margin", "FY27")]["low"] == 20.0 and got[("capex", "FY26")]["low"] == 1500.0 and got[("capex", "FY26")]["unit"] == "crore"
    assert not any(g["what"].startswith(("Our revenue grew", "The company does not")) for g in got.values())
    # carried through clean like an AI target: the quote must be in the document, the period not yet over
    labels = {"S1": {"title": "release", "at": "2025-08-20T10:00", "url": "u", "kind": "earnings_release"}}
    out = rc.clean({"guidance": [{**g, "source": "S1"} for g in got.values()]}, labels, {"S1": text})
    assert len(out) == len(got)


def test_ai117_next_quarter_and_merge():
    assert rc.parse_period("next quarter", date(2025, 8, 20), 3) == {"kind": "Q", "fy": 2026, "q": 3}
    assert rc.parse_period("this quarter", date(2025, 8, 20), 3) == {"kind": "Q", "fy": 2026, "q": 2}
    assert rc.parse_period("the next quarter", date(2026, 2, 1), 3) == {"kind": "Q", "fy": 2027, "q": 1}
    a = [{"metric": "margin", "period": "FY26", "low": 20.0}]
    assert rc.merge_guidance(a, [{"metric": "margin", "period": "FY26", "low": 20.0}, {"metric": "capex", "period": "FY26", "low": 5.0}]) == a + [{"metric": "capex", "period": "FY26", "low": 5.0}]


def test_ai117_card_says_plainly_why_no_verdict():
    nums = deepdive.numbers(company())
    none = rc.view({"guidance": [], "read": [{"kind": "transcript"}], "at": "x"}, nums, today=date(2026, 9, 30))
    assert none["numeric"] == 0 and "No numeric guidance was found" in none["note"]
    pend = rc.view({"guidance": rc.clean({"guidance": [g("revenue_growth", 20, "FY27")]}, CALLS), "read": [], "at": "x"}, nums, today=date(2026, 9, 30))
    assert pend["numeric"] == 1 and pend["note"] and "reported yet" in pend["note"]
    done = rc.view({"guidance": rc.clean({"guidance": [g("revenue_growth", 15, "FY25", high=18)]}, CALLS), "read": [], "at": "x"}, nums, today=date(2026, 9, 30))
    assert done["met"] == 1 and done["note"] is None


def test_ai117_presentation_outlook_read_without_an_ai_request(monkeypatch):
    calls = [{"kind": "transcript", "at": "2025-08-10T10:00", "title": "Call", "url": "c"},
             {"kind": "presentation", "at": "2025-08-10T09:00", "title": "Q1 FY26 results presentation", "url": "p"}]
    texts = {"c": "Call text. " * 400, "p": ("We expect revenue growth of 15 to 18% in FY27. " + "Slide text about the quarter. " * 120)}
    seen = []
    monkeypatch.setattr(rc, "complete", lambda s, t, **k: seen.append(t) or json.dumps({"guidance": []}))
    out = rc.read("ACME", "Acme", calls, FakeDocs(texts), (None, None))
    assert len(seen) == 1                                           # the presentation costs no AI request
    assert any(g["metric"] == "revenue_growth" and g["low"] == 15.0 and g["period"] == "FY27" for g in out["guidance"])
    assert any(r["kind"] == "presentation" for r in out["read"])


def test_a_us_targets_money_is_in_dollars_and_millions():
    """R211 (Deere's live deck, 23 Dec: a promise of "5000 to 5500 crore")."""
    from app import report_card as RC
    g = {"metric": "other", "low": 5.0, "high": 5.5, "unit": "crore", "period": "FY26", "what": "Net income of $5.0 to $5.5 billion",
         "quote": "we expect net income of $5.0 to $5.5 billion for the full year"}
    once = RC.fix(g)
    assert once and once["unit"] == "million" and (once["low"], once["high"]) == (5000, 5500)
    again = RC.fix(once)
    assert (again["low"], again["high"], again["unit"]) == (5000, 5500, "million")              # read twice, raised once
    already = RC.fix({**g, "low": 5000, "high": 5500})
    assert (already["low"], already["high"], already["unit"]) == (5000, 5500, "million")
    rs = RC.fix({**g, "low": 5000, "high": 5500, "what": "Net profit of Rs 5,000 to 5,500 crore", "quote": "net profit of Rs 5,000 to 5,500 crore this year"})
    assert rs["unit"] == "crore" and rs["low"] == 5000


def test_a_us_decks_promise_is_written_in_dollars():
    from app.company_engine.figures import business as B
    row = {"low": 5000, "high": 5500, "unit": "million"}
    assert B._target(row, True) == "$5.0 bn to $5.5 bn" and B._amount(812.0, "million", True) == "$812 mn"
    assert B._target({"low": 5000, "high": None, "unit": "crore"}) == "₹5,000 crore" and B._amount(14.5, "%", True) == "14.5%"
