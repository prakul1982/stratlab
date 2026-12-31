"""Round 6, the owner's review on the live site (8 Oct 2026): each test is built on the real example the reviewer saw."""
from datetime import date

from app import main  # noqa: F401, I001  (first: the app loads the newsletter job before the modules built on it)


# ---------- R6O-001: the company read's numbers are the page's own ----------
def _tcs() -> dict:
    """TCS's page on 8 Oct 2026, as the reviewer saw it: the yearly table to FY26, the Sep 2026 quarter filed."""
    years = ["FY19", "FY20", "FY21", "FY22", "FY23", "FY24", "FY25", "FY26"]
    sales = [146463, 156949, 164177, 191754, 225458, 240893, 255324, 267021]
    profit = [31562, 32447, 32562, 38449, 42303, 46099, 48797, 49454]
    return {
        "region": "IN", "symbol": "TCS", "name": "Tata Consultancy Services Ltd", "currency": "INR",
        "quote": {"price": 2076.0, "change_pct": -0.21}, "range52": {"low": 1976.8, "high": 3350.0}, "market_cap": 7.5e12,
        "metrics": [
            {"title": "Valuation", "items": [{"label": "P/E", "value": 14.6}, {"label": "P/B", "value": 7.01},
                                             {"label": "Div yield", "value": 5.35, "note": "₹111 a share in the last 12 months"}]},
            {"title": "Returns and quality", "items": [{"label": "ROCE", "value": 63.0}, {"label": "ROE", "value": 51.8},
                                                       {"label": "Net margin", "value": 18.5}]},
            {"title": "Sales growth", "items": [{"label": "Latest YoY", "value": 4.6}, {"label": "3Y CAGR", "value": 5.8},
                                                {"label": "5Y CAGR", "value": 10.2}]},
            {"title": "Profit growth", "items": [{"label": "Latest YoY", "value": 1.3}, {"label": "3Y CAGR", "value": 5.3},
                                                 {"label": "5Y CAGR", "value": 8.7}]},
            {"title": "Stock price CAGR", "items": [{"label": "1Y", "value": -31.4}]},
        ],
        "trend": {"unit": "₹ Cr", "revenue": [{"y": y, "v": v} for y, v in zip(years, sales)],
                  "profit": [{"y": y, "v": v} for y, v in zip(years, profit)]},
        "quarters": {"cols": ["Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"], "sales": [67087, 70698, 72275, 73188],
                     "profit": [10720, 13784, 13420, 13934]},
        "results_calendar": {"next": {"symbol": "TCS", "date": "2026-10-08"}, "last": None},
        "news": [{"headline": "TCS Q2 results: net profit at Rs 13,934 crore"}],
    }


def _aapl() -> dict:
    years = ["FY20", "FY21", "FY22", "FY23", "FY24", "FY25"]
    rev = [274.51e9, 365.82e9, 394.33e9, 383.29e9, 391.04e9, 416.16e9]
    ni = [57.41e9, 94.68e9, 99.80e9, 97.0e9, 93.74e9, 112.01e9]
    return {
        "region": "US", "symbol": "AAPL", "name": "Apple Inc", "currency": "USD",
        "quote": {"price": 339.37, "change_pct": 0.8}, "range52": {"low": 243.42, "high": 345.34},
        "margins": {"gross": 48.6, "operating": 33.2, "net": 27.6},
        "metrics": [
            {"title": "Valuation", "items": [{"label": "P/E", "value": 38.92}]},
            {"title": "Profitability", "items": [{"label": "Net margin", "value": 27.6}]},
            {"title": "Growth", "items": [{"label": "Revenue YoY", "value": 14.2}, {"label": "Revenue 5Y", "value": 8.7}]},
            {"title": "Per share and returns", "items": [{"label": "EPS TTM", "value": 8.72}, {"label": "1Y return", "value": 30.0}]},
        ],
        "trend": {"unit": "USD", "revenue": [{"y": y, "v": v} for y, v in zip(years, rev)],
                  "profit": [{"y": y, "v": v} for y, v in zip(years, ni)]},
        "earnings": [{"period": "2025-09-30", "actual": 1.85, "estimate": 1.77}, {"period": "2025-12-31", "actual": 2.84, "estimate": 2.73},
                     {"period": "2026-03-31", "actual": 2.01, "estimate": 1.95}, {"period": "2026-06-30", "actual": 1.91, "estimate": 1.85}],
        "next_earnings": {"date": "2026-10-29"},
    }


def _ground(c: dict, read: dict):
    from app.intel import ai as A
    from app.intel.grounding import ground_company
    facts = A.company_facts(c)
    base = {"summary": "", "valuation_note": "", "position": "", "bull": [], "bear": [], "watch": [], "ideas": []}
    return facts, ground_company({**base, **read}, facts, c["region"], date(2026, 10, 8))


def test_the_ai_is_told_the_latest_year_and_that_the_quarter_is_filed(monkeypatch):
    from app.intel import ai as A
    monkeypatch.setattr(A, "ist_date", lambda: date(2026, 10, 8))
    facts = A.company_facts(_tcs())
    assert facts["latest_fiscal_year"].startswith("FY26 is the latest full year reported")
    assert facts["results"]["status"] == "filed" and facts["results"]["latest_quarter"] == "Sep 2026 (Q2 FY2027)"
    assert "already filed" in facts["fiscal_now"]
    # each Key numbers figure under its group: the sales and profit CAGRs are no longer one "3Y CAGR"
    assert facts["metrics"]["Sales growth: 5Y CAGR"] == 10.2 and facts["metrics"]["Profit growth: 5Y CAGR"] == 8.7
    us = A.company_facts(_aapl())["results"]
    assert us["status"] == "upcoming" and us["next_results_date"] == "2026-10-29"


def test_tcs_read_drops_the_wrong_cagrs_yield_and_results_day(monkeypatch):
    from app.intel import ai as A
    monkeypatch.setattr(A, "ist_date", lambda: date(2026, 10, 8))
    _, out = _ground(_tcs(), {
        "summary": ("TCS is India's largest IT services company. Revenue has grown from ₹146,463 cr in FY19 to an estimated "
                    "₹240,893 cr in FY24, a 5-year CAGR of about 8.7%. Net profit rose from ₹31,562 cr in FY19 to ₹46,099 cr in FY24, "
                    "a CAGR of about 8.7%. Sales grew from ₹1,46,463 cr in FY19 to ₹2,67,021 cr in FY26."),
        "valuation_note": "Dividend yield is 3.08% and the P/E is 14.60.",
        "bull": ["Return on equity is 51.8%.", "Dividend yield is 5.3%.", "Profit has compounded at 8.7% a year over five years."],
        "watch": ["Q2 FY2027 results are due today (2026-10-08).", "The next board meeting date isn't announced yet."],
    })
    assert out["summary"] == "TCS is India's largest IT services company. Sales grew from ₹1,46,463 cr in FY19 to ₹2,67,021 cr in FY26."
    assert out["valuation_note"] == ""                               # 3.08% is not the page's 5.3% yield
    assert out["bull"] == ["Return on equity is 51.8%.", "Dividend yield is 5.3%.", "Profit has compounded at 8.7% a year over five years."]
    assert out["watch"] == ["The next board meeting date isn't announced yet."]


def test_a_cagr_is_worked_out_again_from_the_table():
    from app.intel.grounding import PageFacts
    from app.intel import ai as A
    page = PageFacts(A.company_facts(_tcs()), "IN", date(2026, 10, 8))
    assert round(page.cagr("revenue", 2019, 2024), 1) == 10.5 and round(page.cagr("profit", 2019, 2024), 1) == 7.9
    assert page.check("Revenue grew from ₹146,463 cr in FY19 to ₹240,893 cr in FY24 at a CAGR of 10.5%.") is False   # FY24 isn't the latest
    assert page.check("Sales compounded at 10.2% a year over the last five years.") is True
    assert page.check("Sales compounded at 8.7% a year over the last five years.") is False                          # that is profit's


def test_aapl_read_drops_old_year_margins_and_a_past_quarter_told_as_ahead(monkeypatch):
    from app.intel import ai as A
    monkeypatch.setattr(A, "ist_date", lambda: date(2026, 10, 8))
    _, out = _ground(_aapl(), {
        "summary": ("Apple designs iPhones, Macs and services. Net margin declined to 27.6% in FY24 from prior years. "
                    "Revenue grew 14.2% YoY in the latest year, generating over $390 billion in revenue in FY24. "
                    "Revenue rose 6.4% in FY25 to $416.16 billion."),
        "bull": ["Net margin over the last twelve months is 27.6%.", "Revenue YoY is 14.2%."],
        "watch": ["Fiscal quarter ending 2026-12-31 earnings release (actual EPS 2.84 vs estimate 2.73)",
                  "Results on 2026-10-29."],
    })
    assert out["summary"] == "Apple designs iPhones, Macs and services. Revenue rose 6.4% in FY25 to $416.16 billion."
    assert out["bull"] == ["Net margin over the last twelve months is 27.6%.", "Revenue YoY is 14.2%."]
    assert out["watch"] == ["Results on 2026-10-29."]


def test_the_read_quotes_the_pages_one_year_return():
    from app.intel import ai as A
    from app.intel.grounding import PageFacts
    page = PageFacts(A.company_facts(_aapl()), "US", date(2026, 10, 8))
    assert page.check("The share price is up 30.0% over the past year.") is True
    assert page.check("The share price is up 31.4% over the past year.") is False


def test_judgements_on_the_business_are_dropped():
    from app.intel import ai as A
    from app.intel.grounding import PageFacts
    page = PageFacts(A.company_facts(_aapl()), "US", date(2026, 10, 8))
    assert page.check("The most important factor is its strong earnings momentum.") is False
    assert page.check("A forward P/E of 9.45 indicating low valuation.") is False


# ---------- R6O-008: one figure per thing on a page ----------
def test_us_pe_is_the_pages_price_over_its_eps_ttm():
    from app.intel.company import us_pe
    assert us_pe(339.37, 8.72, 37.98) == 38.92
    assert us_pe(339.37, None, 37.98) == 37.98            # an ADR's EPS is per home share: the source's P/E stays


def test_key_facts_quote_the_pages_one_year_return():
    from app.intel.key_facts import build
    c = {"metrics": [{"title": "Per share and returns", "items": [{"label": "1Y return", "value": 59.7}]}]}
    from datetime import timedelta
    start = date(2025, 9, 1)
    bars = [{"t": (start + timedelta(days=i)).isoformat(), "c": 35.0 if i < 200 else 55.74} for i in range(400)]
    rows = {r["id"]: r for r in build(c, None, bars)}
    one = next(i for i in rows["price"]["items"] if i["label"] == "1-year price change")
    assert one["text"] == "+59.7%"


class _FakeYahoo:
    """Eni on 8 Oct 2026: the ADR's history without Sep and Nov 2025, the Milan listing with them."""
    def meta(self, s):
        return {"E": {"name": "Eni S.p.A.", "currency": "USD"}, "ENI.MI": {"name": "Eni S.p.A.", "currency": "EUR"}}[s]

    def search(self, q):
        return [{"symbol": "E", "quoteType": "EQUITY", "longname": "Eni S.p.A."},
                {"symbol": "ENI.MI", "quoteType": "EQUITY", "longname": "Eni S.p.A."}]

    def events(self, s):
        assert s == "ENI.MI"
        return {"dividends": [{"date": d, "amount": a} for d, a in (("2024-11-18", 0.25), ("2025-03-24", 0.25), ("2025-05-19", 0.25),
                ("2025-09-22", 0.26), ("2025-11-24", 0.26), ("2026-03-23", 0.26), ("2026-05-18", 0.27), ("2026-09-21", 0.27))]}

    def chart(self, s, tf, days, ttl=None):
        assert s == "EURUSD=X"
        rates = {"2024-11-18": 1.06, "2025-03-24": 1.08, "2025-05-19": 1.124, "2025-09-22": 1.175, "2025-11-24": 1.152,
                 "2026-03-23": 1.181, "2026-05-18": 1.168, "2026-09-21": 1.163}
        return {"candles": [{"t": d, "c": r} for d, r in rates.items()]}


def test_an_adrs_missing_dividends_come_from_its_home_listing():
    from app import corp_actions as CA
    adr = [CA.row("US", "E", {"kind": "dividend", "sub": "dividend", "label": "Dividend", "text": "x", "amount": a}, date.fromisoformat(d))
           for d, a in (("2024-11-19", 0.543), ("2025-03-25", 0.52), ("2025-05-20", 0.571), ("2026-03-24", 0.614),
                        ("2026-05-19", 0.631), ("2026-09-22", 0.628))]
    got = CA._home_missing("E", adr, _FakeYahoo(), date(2026, 10, 8))
    assert [g["ex_date"] for g in got] == ["2025-09-22", "2025-11-24"]
    assert all(g["converted"] and 0.58 < g["amount"] < 0.63 for g in got)
    assert "converted" in got[0]["text"]


def test_a_us_pages_yield_is_its_listed_payments_over_the_price():
    from app.intel.company import with_dividend_yield
    c = {"region": "US", "quote": {"price": 55.74},
         "metrics": [{"title": "Per share and returns", "items": [{"label": "Div yield", "value": 6.05, "unit": "%"}]}]}
    divs = [{"kind": "dividend", "amount": a, "ex_date": d} for d, a in
            (("2025-11-24", 0.60), ("2026-03-24", 0.614), ("2026-05-19", 0.631), ("2026-09-22", 0.628))]
    item = with_dividend_yield(c, divs, "2026-10-08")["metrics"][0]["items"][0]
    assert item["value"] == round(2.473 / 55.74 * 100, 2) and item["note"].startswith("$2.473 a share in the last 12 months")


# ---------- R6O-016: results already filed are not "coming up" ----------
def test_a_filed_results_day_is_said_as_filed_on_the_money_calendar(monkeypatch):
    from app import corp_actions, holdings, money_calendar, results
    day = date(2026, 10, 8)
    monkeypatch.setattr(money_calendar, "tracked", lambda uid: ({}, [("IN", "TCS"), ("IN", "INFY")]))
    monkeypatch.setattr(results, "between", lambda region, frm, to, syms=None: [
        {"symbol": "TCS", "date": "2026-10-08", "purpose": "Results", "out": {"at": "2026-10-08T17:02", "title": "Financial results"}},
        {"symbol": "INFY", "date": "2026-10-16", "purpose": "Results"}] if region == "IN" else [])
    monkeypatch.setattr(corp_actions, "prefetch", lambda *a, **k: None)
    monkeypatch.setattr(corp_actions, "load", lambda region: {"rows": []})
    monkeypatch.setattr(corp_actions, "between", lambda *a, **k: [])
    monkeypatch.setattr(holdings, "load", lambda uid: {})
    evs = {e["symbol"]: e for e in money_calendar.holdings_events("u", day, date(2026, 10, 31)) if e.get("symbol")}
    assert evs["TCS"]["title"] == "TCS: results filed" and evs["TCS"]["kind"] == "results_out"
    assert evs["INFY"]["title"] == "INFY: results" and evs["INFY"]["kind"] == "results"


# ---------- R6O-002: red flags follow what the filing is about ----------
import pytest  # noqa: E402


@pytest.mark.parametrize("desc,text,cat,sev", [
    # MOL Meghmani: an amalgamation the NCLT sanctions is a merger, not insolvency
    ("Amalgamation/Merger", "MOL Meghmani Organics Limited has informed the Exchange that the Hon'ble NCLT, Ahmedabad Bench has "
     "sanctioned the Scheme of Amalgamation of the wholly owned subsidiary with the Company", "deal", "info"),
    # POLYCAB: a filing under the insolvency subject that doesn't show the company as the debtor
    ("Corporate Insolvency Resolution Process", "Polycab India Limited has informed the Exchange regarding Corporate Insolvency Resolution Process",
     "insolvency_other", "info"),
    ("Corporate Insolvency Resolution Process", "The Company, as an operational creditor, filed an application against XYZ Limited under Section 9 of the IBC",
     "insolvency_other", "info"),
    # ICICIBANK: the depositories certificate is routine whatever it names
    ("Certificate under SEBI (Depositories and Participants) Regulations, 2018",
     "ICICI Bank Limited has informed the Exchange about Certificate under Regulation 74(5) for the quarter, covering its bonds", "other", "info"),
    # RAYMONDREL: a generic update reporting on money already raised
    ("General Updates", "Raymond Realty Limited has informed the Exchange regarding the monitoring agency report for the preferential issue",
     "other", "info"),
    # TITAN: a generic update that names commercial paper without raising any
    ("Updates", "Titan Company Limited has informed the Exchange regarding listing of commercial papers on the exchange", "other", "info"),
    # still flagged: the company's own insolvency, and a generic update reporting a decision to raise money
    ("Corporate Insolvency Resolution Process", "The NCLT has admitted the application filed by a financial creditor and initiated the corporate "
     "insolvency resolution process against the Company; an interim resolution professional has been appointed", "insolvency", "red"),
    ("Insolvency and Bankruptcy", "The NCLT has admitted the application under Section 7 of the IBC and initiated the corporate insolvency resolution process against the Company",
     "insolvency", "red"),
    ("General Updates", "The Board approved the issue of equity shares on a preferential basis to the promoters", "preferential", "red"),
])
def test_red_flags_on_the_filings_the_owner_saw(desc, text, cat, sev):
    from app.intel import filings as F
    assert F.classify(desc, text) == (cat, sev)


def test_stored_flags_are_read_again_with_the_new_rules():
    from app.intel import filings as F
    assert F.RULES_VERSION >= 3


# ---------- R6O-003: a job's run is kept, and a fresh feed is never "Not run yet" ----------
def test_a_jobs_run_is_stored_when_it_is_written(monkeypatch):
    from app import db, job_status
    saved = {}
    monkeypatch.setattr(db, "set_setting", lambda k, v: saved.__setitem__(k, v))
    monkeypatch.setattr(db, "get_setting", lambda k: saved.get(k))
    st = job_status.Status("etf-r6o", {"read": None, "last_error": None})
    st["last_error"] = None
    assert "jobstatus:etf-r6o" not in saved                     # nothing has run yet
    st.update(read="2026-10-08T15:46")
    assert "2026-10-08T15:46" in saved["jobstatus:etf-r6o"]
    # after a restart the job's memory is empty: the stored run shows, marked as from before the restart
    got = job_status.kept("etf-r6o", {"read": None})
    assert got["read"] == "2026-10-08T15:46" and got["before_restart"]


def test_the_feeds_that_said_not_run_yet_keep_their_runs():
    from app import job_status, main
    from app import market_events_routes, fo_changes_routes
    for job, key in ((main.etf_job, "etf"), (main.vix_job, "vix"), (main.positioning_job, "positioning"), (main.surv_job, "surveillance"),
                     (market_events_routes.job, "events"), (fo_changes_routes.job, "fo"), (main.closing_auction_job, "closing-auction"),
                     (main.recorder, "option-chains")):
        assert isinstance(job.status, job_status.Status) and job.status.key == key


def test_a_feed_without_a_run_on_this_server_shows_its_datas_own_time():
    from app.admin_jobs import _ran
    at, why = _ran({"last_run": None}, "last_run", data=lambda: "2026-10-08T18:45")
    assert at == "2026-10-08T18:45" and "stored data" in why[0]
    assert _ran({"last_run": "2026-10-08T19:00"}, "last_run", data=lambda: "x") == ("2026-10-08T19:00", [])
    assert _ran({}, "last_run", data=lambda: (_ for _ in ()).throw(ValueError("down"))) == (None, [])


# ---------- R6O-004: the brief's counts and headlines ----------
def test_a_briefs_headlines_are_the_markets_from_its_day_once_and_whole():
    from app.newsletter.content import pick_headlines
    us = [{"headline": "Former German spy chief arrested on suspicion of spying for Russia", "at": "2026-10-07T14:00:00+00:00"},
          {"headline": "Ohio voters line up before dawn for early voting", "at": "2026-10-07T12:00:00+00:00"},
          {"headline": "Gen Alpha kids are earning money in new ways", "at": "2026-10-07T12:00:00+00:00"},
          {"headline": "Private capital is reshaping Hollywood moviemaking", "at": "2026-10-07T12:00:00+00:00"},
          {"headline": "Stocks slip as Treasury yields climb; Nasdaq falls 0.2%", "at": "2026-10-07T20:10:00+00:00"}]
    assert [h["headline"] for h in pick_headlines("US", us, "2026-10-07", "2026-10-07")] == ["Stocks slip as Treasury yields climb; Nasdaq falls 0.2%"]
    india = [{"headline": "Why is the stock market down today? 3 factors behind Sensex, Nifty 50 fall", "at": "2026-10-08T05:00:00+00:00"},
             {"headline": "Why is the stock market down today? 3 factors behind Sensex, Nifty 50 fall", "at": "2026-10-08T06:00:00+00:00"},
             {"headline": "Sensex drops 571 points, investors lose Rs 5 lakh cr", "at": "2026-10-01T10:00:00+00:00"},
             {"headline": "Five reasons India's stock market is sinking even when its economy is growing", "at": "2026-10-08T04:00:00+00:00"},
             {"headline": "Why is market crashing today? Sensex slumps 1,100 points, Nifty below 22,250. 7 key factors behind Rs 10 l",
              "at": "2026-10-08T09:00:00+00:00"}]
    got = [h["headline"] for h in pick_headlines("IN", india, "2026-10-08", "2026-10-08",
                                                 seen={"five reasons india s stock market is sinking even when its economy is growing"})]
    assert got == ["Why is the stock market down today? 3 factors behind Sensex, Nifty 50 fall",
                   "Why is market crashing today? Sensex slumps 1,100 points, Nifty below 22,250. 7 key factors behind Rs 10…"]


def test_the_summary_counts_the_sectors_the_section_lists():
    from app.newsletter.write import fix_counts
    rot = [{"title": "Sector rotation", "items": [{"text": "Nifty Media moved"}, {"text": "Nifty PSU Bank moved"}]}]
    s = "NIFTY 50 −0.76%; SENSEX −0.59% today. 6 sectors moved to another quadrant on the rotation chart."
    assert fix_counts(s, rot) == "NIFTY 50 −0.76%; SENSEX −0.59% today. 2 sectors moved to another quadrant on the rotation chart."
    us = "S&P 500 −0.22% today. 5 sectors moved to another quadrant on the rotation chart."
    assert fix_counts(us, [{"title": "Indices", "items": []}]) == "S&P 500 −0.22% today."
    assert fix_counts("Two sectors moved to another quadrant.", rot) == "Two sectors moved to another quadrant."


def test_stored_briefs_are_tidied_once(monkeypatch):
    import json as _j
    from app import db
    from app.newsletter import job as J
    store = {}
    monkeypatch.setattr(db, "get_setting", lambda k: store.get(k))
    monkeypatch.setattr(db, "set_setting", lambda k, v: store.__setitem__(k, v))
    monkeypatch.setattr(J.write, "render", lambda issue: ("<p>", "text"))
    today = date.today().isoformat()
    from datetime import timedelta
    yday = (date.today() - timedelta(days=1)).isoformat()
    heads = lambda *t: {"title": "Headlines", "items": [{"text": x, "url": None, "lines": []} for x in t]}    # noqa: E731
    a = {"id": f"market.IN.{yday}", "kind": "market", "region": "IN", "day": yday, "weekly": False,
         "summary": "NIFTY 50 +0.98% today. 5 sectors moved to another quadrant on the rotation chart.",
         "sections": [{"title": "Sector rotation", "items": [{"text": "x"}] * 4}, heads("Five reasons India's stock market is sinking")]}
    b = {"id": f"market.IN.{today}", "kind": "market", "region": "IN", "day": today, "weekly": False,
         "summary": "NIFTY 50 −1.64% today. 6 sectors moved to another quadrant on the rotation chart.",
         "sections": [{"title": "Sector rotation", "items": [{"text": "y"}] * 2},
                      heads("Five reasons India's stock market is sinking", "Sensex falls 1,100 points", "Sensex falls 1,100 points",
                            "Gen Alpha kids are earning money")]}
    for i in (a, b):
        J.save(i)
    assert J.repair_headlines("IN") == 2
    got = _j.loads(store[f"news:market:IN:{today}"])
    assert got["summary"].endswith("2 sectors moved to another quadrant on the rotation chart.")
    assert [i["text"] for i in got["sections"][1]["items"]] == ["Sensex falls 1,100 points"]
    assert _j.loads(store[f"news:market:IN:{yday}"])["summary"].endswith("4 sectors moved to another quadrant on the rotation chart.")
    assert J.repair_headlines("IN") == 0                        # once: nothing left to change


# ---------- R6O-005: the assistant page says the plan it is seen on ----------
def test_the_assistant_page_names_the_viewed_plan(monkeypatch):
    from app import mcp_keys, mcp_server
    monkeypatch.setattr(mcp_keys, "keys", lambda uid: [])
    monkeypatch.setattr(mcp_keys, "entries", lambda uid: [])
    got = mcp_server.page({"id": "owner", "_plan": "free", "_view_as": "free"})
    assert got["allowed"] is False and got["plan"] == "Pro" and got["your_plan"] == "Free"
    assert mcp_server.page({"id": "owner", "_plan": "basic"})["your_plan"] == "Basic"


# ---------- R6O-007: NIFTY 500, Midcap 150 and Smallcap 250 get their counts ----------
def test_groups_without_counts_are_filled_at_the_first_chance(monkeypatch):
    """8 Oct 2026: the three groups got their lists after the day's run was marked done, while All NSE and the NIFTY 50
    already had history, so the job counted the market as filled and the three stayed on "No counts ... yet"."""
    from datetime import datetime, timedelta, timezone
    from app import breadth as B, db
    store = {}
    monkeypatch.setattr(db, "get_setting", lambda k: store.get(k))
    monkeypatch.setattr(db, "set_setting", lambda k, v: store.__setitem__(k, v))
    now = datetime(2026, 10, 8, 17, 30, tzinfo=timezone.utc)          # 23:00 IST, the day's run already marked done
    store["newsjob:breadth-IN"] = "2026-10-08"
    kept = [(date(2026, 10, 7) - timedelta(days=n)).isoformat() for n in range(400)]
    for g in ("nse_all", "nifty50"):
        B.save_hist(g, {d: [1] * len(B.COLS) for d in kept})
    syms = [f"S{i:02d}" for i in range(24)]

    def load(region, sym, days):
        start = date(2026, 10, 8) - timedelta(days=days)
        out, px = [], 100.0 + int(sym[1:])
        for n in range(days + 1):
            d = start + timedelta(days=n)
            if d.weekday() < 5:
                px *= 1.001 if (n + int(sym[1:])) % 3 else 0.998
                out.append({"t": d.isoformat(), "o": px, "h": px * 1.01, "l": px * 0.99, "c": px, "v": 1000})
        return out
    runner = B.Runner(load, None, lambda name: syms, lambda: [{"symbol": s} for s in syms], sectors=lambda r: {}, gap=0)
    job = B.Job(runner, ready=lambda r: r == "IN")
    assert job.tick(now) == 1
    for g in ("nifty500", "midcap150", "smallcap250"):
        v = B.view(g, "1y", full=False, brief=True)
        assert v["today"] and v["as_of"] == "2026-10-08", g
    # tried once a day: a check five minutes later, or after a restart, doesn't read the market again
    assert B.Job(runner, ready=lambda r: r == "IN").tick(now + timedelta(minutes=5)) == 0


# ---------- R6O-009: one close per stock on the screener, the scan and the company page ----------
def test_the_screener_and_scan_take_the_company_pages_close():
    from app.page_close import overlay
    quotes = {"TCS": {"price": 2076.0, "change_pct": -0.2067, "at": "2026-10-08T15:59:58+05:30"}}
    screen = [{"symbol": "TCS", "price": 2077.0, "price_at": "2026-10-08"}, {"symbol": "INFY", "price": 1400.0, "price_at": "2026-10-08"}]
    got = overlay(screen, quotes, "price_at")
    assert got[0]["price"] == 2076.0 and got[0]["price_source"] == "NSE" and got[1]["price"] == 1400.0
    scan_rows = [{"symbol": "TCS", "price": 2077.0, "chg": -0.159, "t": "2026-10-08"}]
    got = overlay(scan_rows, quotes, "t", "chg")
    assert got[0]["price"] == 2076.0 and round(got[0]["chg"], 2) == -0.21
    # a quote for another day (the scan stored yesterday's match) leaves the row's own close
    assert overlay([{"symbol": "TCS", "price": 2080.3, "as_of": "2026-10-07"}], quotes, "as_of")[0]["price"] == 2080.3


def test_the_scan_and_screener_routes_use_it():
    import inspect
    from app import main
    assert "with_nse_close" in inspect.getsource(main.run_scan) and "with_nse_close" in inspect.getsource(main.screens_run)
    assert "with_nse_close" in inspect.getsource(main._stored_scan)


# ---------- R6O-010: the notebook's unseen-data check, and the demerger its prices don't adjust for ----------
def test_unseen_data_cant_pass_on_three_trades():
    from app.engine import verdict as V
    t = lambda pnl: {"pnl": pnl}                               # noqa: E731
    trades = [t(-500)] * 10 + [t(400), t(300), t(400)]        # RELIANCE "R test": 13 trades, 3 of them unseen, +1.1%
    built = [True] * 10 + [False] * 3
    got = V.unseen_check(trades, [], 100000, built, [False] * 13, ("2021", "2025", "2025", "2026"), 100)
    assert got["status"] == "warn" and "Only 3 trades" in got["detail"] and "at least 5" in got["detail"]
    five = V.unseen_check(trades[:8] + [t(200)] * 5, [], 100000, [True] * 8 + [False] * 5, [False] * 13, ("a", "b", "c", "d"), 100)
    assert five["status"] == "pass"
    assert V.MIN_UNSEEN_TRADES == 5


def test_a_demerger_in_the_test_window_is_named(monkeypatch):
    from app import corp_actions as CA
    monkeypatch.setattr(CA, "history", lambda *a, **k: [])

    class Feed:
        def actions_of(self, sym):
            return "nse", [{"symbol": "RELIANCE", "subject": "Demerger", "exDate": "20-Jul-2023", "recDate": "20-Jul-2023", "comp": "Reliance Industries"},
                           {"symbol": "RELIANCE", "subject": "Bonus 1:1", "exDate": "28-Oct-2024", "recDate": "28-Oct-2024"},
                           {"symbol": "RELIANCE", "subject": "Dividend - Rs 10 Per Share", "exDate": "14-Aug-2025"}]
    got = CA.unadjusted("IN", "RELIANCE", "2021-10-08", "2026-10-08", {"in": Feed()})
    assert [(r["kind"], r["ex_date"]) for r in got] == [("demerger", "2023-07-20")]       # a bonus is adjusted in the candles
    assert CA.unadjusted("IN", "RELIANCE", "2024-01-01", "2026-10-08", {"in": Feed()}) == []


# ---------- R6O-017: the theme map keeps companies tied to the theme ----------
def test_clearly_unrelated_companies_leave_the_theme_map():
    from app.intel.grounding import drop_unrelated, tidy_text
    ind = {"HAL": "Capital Goods Aerospace & Defense", "BEL": "Capital Goods Aerospace & Defense", "BDL": "Capital Goods Aerospace & Defense",
           "SOLARINDS": "Chemicals Explosives", "RELIANCE": "Oil Gas & Consumable Fuels Refineries & Marketing",
           "HAVELLS": "Consumer Durables Consumer Electronics", "MTNL": "Telecommunication Telecom - Services",
           "DATAPATTNS": "Capital Goods Aerospace & Defense"}
    out = {"sector": "India defence",
           "screen": [{"ticker": t, "name": t} for t in ("HAL", "BEL", "BDL", "SOLARINDS")],
           "clusters": [{"name": "Missiles & Rocketry", "companies": [{"name": "BDL", "ticker": "BDL"}, {"name": "Reliance", "ticker": "RELIANCE"},
                                                                      {"name": "Solar", "ticker": "SOLARINDS"}]},
                        {"name": "Defence Electronics & Systems", "companies": [{"name": "BEL", "ticker": "BEL"}, {"name": "Havells", "ticker": "HAVELLS"},
                                                                                {"name": "MTNL", "ticker": "MTNL"}, {"name": "Data Patterns", "ticker": "DATAPATTNS"},
                                                                                {"name": "Hindustan Shipyard Ltd", "ticker": ""}]}],
           "value_chain": [{"layer": "Platforms", "companies": [{"name": "HAL", "ticker": "HAL"}, {"name": "Reliance", "ticker": "RELIANCE"}]}]}
    got = drop_unrelated(out, ind.get)
    names = [[c["ticker"] or c["name"] for c in cl["companies"]] for cl in got["clusters"]]
    assert names == [["BDL", "SOLARINDS"], ["BEL", "DATAPATTNS", "Hindustan Shipyard Ltd"]]
    assert [c["ticker"] for c in got["value_chain"][0]["companies"]] == ["HAL"]
    assert tidy_text("Defence spending is rising through partnerships..") == "Defence spending is rising through partnerships."
    assert tidy_text("and so on...") == "and so on..."


# ---------- R6O-018: an ETF's close is a day it traded ----------
def test_an_etf_that_didnt_trade_has_no_close_for_the_day(monkeypatch):
    from app import etf_nav as E
    saved = {}
    monkeypatch.setattr(E.db, "set_setting", lambda k, v: saved.__setitem__(k, v))
    monkeypatch.setattr(E, "prune", lambda: None)
    live = {"rows": {"MOGSEC": {"price": 62.5, "isin": "", "nav": 64.7, "nav_date": "2026-10-07", "volume": 0},
                     "NIFTYBEES": {"price": 254.08, "isin": "", "nav": 254.4, "nav_date": "2026-10-07", "volume": 125000}}}
    assert E.record_close("2026-10-07", live, {}) == 2
    import json as _j
    day = _j.loads(saved["etfnav:day:2026-10-07"])
    assert day["MOGSEC"][0] is None and day["NIFTYBEES"][0] == 254.08
    # through the day: a price with no trades isn't set against that day's NAV either
    assert E.same_day("MOGSEC", 62.5, "2026-10-07", "2026-10-07", 0)[0] != 62.5
    parsed = E.parse_exchange({"data": [{"symbol": "MOGSEC", "ltP": "62.50", "qty": 0, "nav": "64.70"}], "navDate": "07-Oct-2026"})
    assert parsed["rows"]["MOGSEC"]["volume"] == 0


# ---------- R6O-019: positioning after the close ----------
def test_a_chain_read_after_the_close_is_of_the_close():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from app.positioning import chain_time
    ist = ZoneInfo("Asia/Kolkata")
    # R8B-006 changed the close's time on purpose: options trade until 15:40 since 3 Aug 2026, so a chain read after the
    # close is of 15:40, not 15:30 (before that day the segment closed at 15:30, as the last line shows)
    assert chain_time(datetime(2026, 10, 8, 23, 45, tzinfo=ist)) == ("2026-10-08T15:40:00+05:30", "close")
    assert chain_time(datetime(2026, 10, 8, 11, 0, tzinfo=ist)) == ("2026-10-08T11:00:00+05:30", "live")
    assert chain_time(datetime(2026, 10, 10, 10, 0, tzinfo=ist))[0] == "2026-10-09T15:40:00+05:30"     # a Saturday: Friday's close
    assert chain_time(datetime(2026, 10, 8, 15, 35, tzinfo=ist))[1] == "live"                            # F&O still trading
    assert chain_time(datetime(2026, 7, 1, 23, 45, tzinfo=ist))[0] == "2026-07-01T15:30:00+05:30"


def test_todays_expiry_is_gone_after_it_expires():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from app.options.data import expired_today
    ist = ZoneInfo("Asia/Kolkata")
    assert expired_today("BFO", datetime(2026, 10, 8, 23, 45, tzinfo=ist)) is True       # SENSEX weekly of 8 Oct, at 23:45
    assert expired_today("BFO", datetime(2026, 10, 8, 15, 0, tzinfo=ist)) is False
    assert expired_today("MCX", datetime(2026, 10, 8, 23, 0, tzinfo=ist)) is False


# ---------- R6O-021: the brief previews carry real figures, or made-up ones on a day that has passed ----------
def test_the_brief_preview_is_the_real_issue_when_there_is_one(monkeypatch):
    from app import email_previews as P
    from app.newsletter import job
    real = {"id": "market.IN.2026-10-03-weekly", "kind": "market", "weekly": True, "subject": "Market Brief India, week to 3 Oct: NIFTY 50 −3.11%",
            "html": "<p>NIFTY 50: 22,421.55, −3.11% over the week</p>", "text": "NIFTY 50: 22,421.55, −3.11% over the week"}
    monkeypatch.setattr(job, "recent", lambda kind, scope, limit=20: [real] if scope == "IN" else [])
    subject, html, text = P._market("IN", True)
    assert subject.endswith("−3.11%") and "−3.11%" in text
    monkeypatch.setattr(P, "_today", lambda: date(2026, 10, 9))       # Friday, just after midnight: the sample is Thursday's
    assert "Thu 8 Oct" in P._market("US", False)[0]


# ---------- R6O-025: the market read after the close says "closed" ----------
def test_the_pulse_after_the_close_says_closed(monkeypatch):
    from app.intel import ai as A
    seen = {}

    def fake(system, text, **k):
        seen["facts"] = text
        return '{"tone": "Indian markets opened sharply lower on Thursday, with the NIFTY 50 at 22,231.8.", "hot": [], "flows": [], "themes": []}'
    monkeypatch.setattr(A, "complete", fake)
    idx = [{"name": "NIFTY 50", "price": 22231.8, "change_pct": -1.64, "high52": 26277.35, "low52": 22182.55}]
    out = A.pulse("IN", "", idx, [], (None, None), closed=True)
    assert out["tone"] == "Indian markets closed sharply lower on Thursday, with the NIFTY 50 at 22,232."      # the card's whole points (DE-017)
    assert "The market has closed for the day" in seen["facts"]
    # during the session the words stay as written
    assert "opened" in A.pulse("IN", "", idx, [], (None, None), closed=False)["tone"]
    import inspect
    from app.intel import routes
    assert "closed=not market_open(r)" in inspect.getsource(routes.pulse_ai)


def test_a_us_companys_dividends_in_cents_are_not_looked_up_abroad():
    from app import corp_actions as CA

    class NoCalls:
        def __getattr__(self, name):
            raise AssertionError(f"no read expected: {name}")
    rows = [CA.row("US", "AAPL", {"kind": "dividend", "sub": "dividend", "label": "Dividend", "text": "x", "amount": a}, date.fromisoformat(d))
            for d, a in (("2026-02-09", 0.26), ("2026-05-11", 0.26), ("2026-08-10", 0.27))]
    assert CA._home_missing("AAPL", rows, NoCalls(), date(2026, 10, 8)) == []


def test_a_us_payout_ratio_is_the_twelve_months_dividends_over_the_twelve_months_earnings():
    from app.intel.company import with_dividend_yield
    c = {"region": "US", "quote": {"price": 190.0},
         "metrics": [{"title": "Per share and returns", "items": [
             {"label": "EPS TTM", "value": 7.91, "unit": "money"}, {"label": "Div yield", "value": 0.02, "unit": "%"},
             {"label": "Payout ratio", "value": 3.5, "unit": "%"}]}]}
    divs = [{"kind": "dividend", "amount": 0.13, "ex_date": d} for d in ("2025-12-04", "2026-03-12", "2026-06-11", "2026-09-10")]
    items = {i["label"]: i for i in with_dividend_yield(c, divs, "2026-10-08")["metrics"][0]["items"]}
    assert items["Payout ratio"]["value"] == 6.6 and "$0.52" in items["Payout ratio"]["note"]


def test_a_dividend_with_todays_ex_date_is_in_the_twelve_months_not_coming_up():
    from datetime import date
    from app import corp_actions
    rows = [{"kind": "dividend", "amount": a, "ex_date": d, "sub": "special" if a == 46 else "interim"} for d, a in
            (("2025-10-14", 100), ("2025-10-15", 65), ("2026-01-10", 46), ("2026-10-14", 12), ("2026-10-20", 7))]
    orig = corp_actions.actions_for
    corp_actions.actions_for = lambda *a, **k: rows
    try:
        got = corp_actions.company("IN", "TCS", None, date(2026, 10, 14))
    finally:
        corp_actions.actions_for = orig
    assert got["dividends_12m"]["amount"] == 65 + 46 + 12 and got["dividends_12m"]["count"] == 3
    assert [r["ex_date"] for r in got["ahead"]] == ["2026-10-20"]
    assert got["past"][0]["ex_date"] == "2026-10-14"


def test_the_public_pages_special_dividend_is_named_beside_its_yield():
    from app import stock_pages
    divs = stock_pages.dividend_list([{"kind": "dividend", "ex_date": "2026-01-10", "amount": 46, "sub": "special"},
                                      {"kind": "dividend", "ex_date": "2026-10-14", "amount": 12, "sub": "interim"}])
    assert stock_pages.special_in_year(divs, "2026-10-14") == 46
    assert stock_pages.special_in_year(divs, "2027-02-01") is None
    f = {"region": "IN", "price": 2300, "div_yield": 0.52, "div_special": 46, "div_special_at": "2026-01-10", "unit": "₹ crore"}    # (changed on purpose, invest236: the yield is of the regular dividends, the special shown apart)
    assert ("Dividend yield", "0.52%; a special dividend of ₹46 (10 Jan 2026) is apart") in stock_pages._stats(f)


def test_a_uuid_in_a_providers_error_is_shown_as_the_models_name():
    from types import SimpleNamespace
    from app import ai_providers
    u = "0f2a81b6-1c3d-4e5f-8a9b-0c1d2e3f4a5b"
    st = SimpleNamespace(aliases={u: "@cf/meta/llama-3.1-8b"})
    assert ai_providers.named(st, f"model {u} is gone") == "model @cf/meta/llama-3.1-8b is gone"
    assert ai_providers.named(SimpleNamespace(aliases={}), f"model {u} is gone") == "model unnamed model (0f2a81b6…) is gone"


# ---------- rx260: a column named "Last close" holds closes ----------
def test_during_a_session_the_live_quote_is_not_put_in_the_close_column():
    from app.page_close import overlay
    quotes = {"TCS": {"price": 3050.04, "change_pct": 0.4, "at": "2026-10-28T11:00:00+05:30"}}
    today = [{"symbol": "TCS", "price": 3040.0, "price_at": "2026-10-28"}]
    got = overlay(today, quotes, "price_at", closed="2026-10-27")          # the market still trades: 28 Oct has no close
    assert got == [{**today[0], "price_last": True}]
    got = overlay([{**today[0], "price_last": True}], quotes, "price_at", closed="2026-10-28")          # its close is out: the quote is it
    assert got == [{"symbol": "TCS", "price": 3050.04, "price_at": "2026-10-28", "price_source": "NSE"}]
    assert overlay([{"symbol": "TCS", "price": 3040.0, "price_at": "2026-10-27"}], quotes, "price_at", closed="2026-10-27")[0] == {"symbol": "TCS", "price": 3040.0, "price_at": "2026-10-27"}


def test_a_page_priced_by_a_trade_says_so_in_the_screeners_index():
    from app import screens
    f = {"region": "US", "symbol": "KO", "name": "Coca-Cola", "price": 70.0, "price_at": "2026-10-27", "high52": 74.0, "market_cap": 300000}
    assert "price_last" not in screens.row("US", "KO", {**f, "price_basis": "close"}) and screens.row("US", "KO", {**f, "price_basis": "last"})["price_last"] is True
    # ...and a close that takes its place takes the word away too
    index = {"rows": [screens.row("US", "KO", {**f, "price_basis": "last"})]}
    screens._priced.setdefault("US", {})["KO"] = (0.0, {k: screens.row("US", "KO", {**f, "price": 71.0, "price_basis": "close"}).get(k) for k in screens.PRICE_FIELDS})
    try:
        got = screens._with_prices("US", index)["rows"][0]
    finally:
        screens._priced["US"].pop("KO")
    assert got["price"] == 71.0 and not got["price_last"]
