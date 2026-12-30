"""The whole app wired to fakes: an in-memory database with signed-in users, fake market data for every market,
fake company, news, exchange and document sources, and a fake AI whose answers can be good, malformed or failing.
Real network calls are refused, so anything not faked behaves like a source that is down. Used by the stress tests."""
import json
import os
import random
import sys
import zlib

import httpx
from fastapi.testclient import TestClient

from app import ai_providers, db, main
from app.config import settings
from app.data import Registry
from app.data.coinbase import CoinbaseProvider
from app.intel import routes
from app.intel.company import Research
from app.intel.filings import NSEFilings
from app.intel.finnhub import Finnhub
from app.intel.news import GoogleNews, Wikipedia
from app.intel.screener import Screener
from app.intel.yahoo import Yahoo
from app.kite_service import TickHub
from app.live import LiveManager
from app.options.data import OptionsData
from app.options.session import IST
from datetime import date, datetime, timedelta
from tests import fake_cas, fake_fo_changes, fake_kite, fake_positioning, fake_stock_desks
from tests.fake_options_kite import FakeOptionsKite
from tests.fake_db import FakeSupabase, headers
from tests.fake_intel import fake_finnhub, fake_news, fake_screener, fake_wiki
from tests.fake_yahoo import fake_yahoo
from tests.pdfmaker import make_pdf
from tests.test_notebooks import wavy_coinbase

AI_SHAPES = [
    lambda: {"summary": "A company.", "segments": [], "capex": [], "outlook": [], "guidance": [], "measures": []},
    lambda: {"name": "Idea", "tf": "1d", "entry": [], "exit": [], "risk": {}},
    lambda: {},
    lambda: [],
    lambda: {"summary": None, "segments": "not a list", "capex": [{"what": None}], "guidance": [{"metric": 5, "low": "x"}]},
    lambda: {"scores": {"moat": "high"}, "composite": "NaN", "ideas": [None, 3, {"text": 7}]},
]


class FakeAI:
    """mode: "ok" (shapes in turn), "garbage" (not JSON), "fail" (provider error), "busy" (all providers busy)."""

    def __init__(self):
        self.mode, self.i, self.calls = "ok", 0, 0

    def __call__(self, system, text, **kw):
        self.calls += 1
        if self.mode == "fail":
            raise ai_providers.AIError("The AI couldn't answer.")
        if self.mode == "busy":
            raise ai_providers.AIBusy("Every AI provider is busy.")
        if self.mode == "garbage":
            return "Sure! Here is the answer: {not json"
        from tests import fake_theme
        themed = fake_theme.answer(system, text)
        if themed is not None:
            return themed
        self.i += 1
        return json.dumps(AI_SHAPES[self.i % len(AI_SHAPES)]())


class Switch(httpx.BaseTransport):
    """A fake source's transport with a fault switch: "down", "timeout", "500", "429", "403", "garbage" (a page
    instead of data), "empty" (valid but empty data) or None (normal)."""

    def __init__(self, inner: httpx.BaseTransport):
        self.inner, self.mode = inner, None

    def handle_request(self, request):
        m = self.mode
        if m == "down":
            raise httpx.ConnectError("connection refused", request=request)
        if m == "timeout":
            raise httpx.ReadTimeout("timed out", request=request)
        if m in ("500", "429", "403"):
            return httpx.Response(int(m), text="error", request=request)
        if m == "garbage":
            return httpx.Response(200, text="<html><body>Access denied. Please verify you are human.</body></html>",
                                  headers={"content-type": "text/html"}, request=request)
        if m == "empty":
            return httpx.Response(200, json={}, request=request)
        return self.inner.handle_request(request)


# What each company has filed with the exchange in the last months, in the exchange's own subjects (days ago, subject, text).
# Each company has its own: the demo's red flags are not one QIP repeated under every name. RELIANCE's three are in _nse.
_FILED = {
    "TCS": [(9, "Analysts/Institutional Investor Meet/Con. Call Updates", "Audio recording of the earnings call for the quarter ended September 30, 2026"),
            (11, "Outcome of Board Meeting", "Financial results for the quarter ended September 30, 2026 and interim dividend of Rs 11 per share"),
            (58, "Annual General Meeting", "Proceedings of the 31st Annual General Meeting")],
    "INFY": [(6, "Investor Presentation", "Investor presentation for the quarter ended September 30, 2026"),
             (30, "Change in Directorate", "Resignation of Mr Ramesh as Independent Director with effect from the close of business today"),
             (75, "Dividend", "Intimation of record date for the interim dividend")],
    "HDFCBANK": [(4, "Allotment of Securities", "Allotment of non-convertible debentures of Rs 3,000 crore on a private placement basis"),
                 (14, "Outcome of Board Meeting", "Financial results for the quarter ended September 30, 2026"),
                 (40, "Credit Rating", "Rating reaffirmed at the highest safety level by the rating agency")],
    "ITC": [(16, "Dividend", "Intimation of record date for the interim dividend"),
            (35, "Analysts/Institutional Investor Meet/Con. Call Updates", "Schedule of meetings with analysts and investors")],
    "TINYCO": [],           # listed on BSE only: its filings are BSE's (fake_intel)
    "SLOWCO": [(18, "Disclosure under SEBI Takeover Regulations", "Disclosure of creation of pledge by promoter, Regulation 31"),
               (47, "Outcome of Board Meeting", "Financial results for the quarter ended June 30, 2026")],
}
# a pool for every other company: each takes its own two or three (none for some), by a stable hash of its symbol
_POOL = [(5, "Outcome of Board Meeting", "Financial results for the quarter ended September 30, 2026"),
         (21, "Investor Presentation", "Investor presentation for the quarter ended September 30, 2026"),
         (33, "Dividend", "Intimation of record date for the interim dividend"),
         (52, "Analysts/Institutional Investor Meet/Con. Call Updates", "Transcript of the earnings call"),
         (66, "Annual General Meeting", "Notice of the Annual General Meeting"),
         (27, "Receipt of an order", "Receipt of an order worth Rs 450 crore")]


def company_filings(sym: str, today: date | None = None) -> list[dict]:
    """The exchange's announcements for one company: its own list, never another's. SLOWCO-BE files like SLOWCO."""
    from tests.fake_prices import on_trading_day
    t = today or date.today()
    base = sym.split("-")[0]
    got = _FILED.get(base)
    if got is None:
        k = zlib.crc32(sym.encode())
        picks = [] if k % 5 == 0 else [_POOL[(k + j * 2) % len(_POOL)] for j in range(1 + k % 3)]
        got = sorted(set(picks))
    return [{"symbol": sym, "desc": desc, "attchmntText": text, "seq_id": f"{sym}-{n}",
             "sort_date": on_trading_day(t - timedelta(days=ago), back=True).strftime("%Y-%m-%d 18:10:05"),
             "attchmntFile": f"https://nsearchives.nseindia.com/corporate/{sym}_{n}.pdf"} for n, (ago, desc, text) in enumerate(got, 1)]


def board_meetings(today=None) -> list[dict]:
    """The exchange's board-meeting list, relative to today: RELIANCE's results in two days, TCS's next week, and an
    INFY meeting about a dividend (not results)."""
    from tests.fake_prices import on_trading_day
    t = today or date.today()
    f = lambda d: on_trading_day(t + timedelta(days=d), back=d < 0).strftime("%d-%b-%Y")        # the exchange's meetings are on trading days
    return [{"bm_symbol": "RELIANCE", "sm_name": "Reliance Industries Limited", "bm_date": f(2), "bm_purpose": "Financial Results",
             "bm_desc": "To consider and approve the financial results for the quarter ended September 30, 2026",
             "attachment": "https://nsearchives.nseindia.com/bm.pdf"},
            {"bm_symbol": "TCS", "sm_name": "Tata Consultancy Services Limited", "bm_date": f(9), "bm_purpose": "Financial Results/Dividend",
             "bm_desc": "Financial results and interim dividend"},
            {"bm_symbol": "INFY", "sm_name": "Infosys Limited", "bm_date": f(3), "bm_purpose": "Dividend", "bm_desc": "Interim dividend"}]


def corporate_actions(today=None) -> list[dict]:
    """The exchange's corporate-actions list, relative to today: a TCS bonus going ex today and its dividend in three
    days, a RELIANCE dividend, an INFY split, an ITC buyback just gone, an AGM (not an action), and past dividends."""
    from tests.fake_prices import on_trading_day
    t = today or datetime.now(IST).date()
    # ex-dates fall on trading days; the bonus "going ex today" is on the latest session (Friday on a weekend), not Monday's
    f = lambda d: on_trading_day(t + timedelta(days=d), back=d <= 0).strftime("%d-%b-%Y")
    rows = [("TCS", "Tata Consultancy Services Limited", "Bonus 1:1", 0), ("TCS", "Tata Consultancy Services Limited", "Interim Dividend - Rs 11 Per Share", 3),
            ("RELIANCE", "Reliance Industries Limited", "Dividend - Rs 5.50 Per Share", 5),
            ("INFY", "Infosys Limited", "Face Value Split (Sub-Division) - From Rs 5/- Per Share To Re 1/- Per Share", 12),
            ("ITC", "ITC Limited", "Buy Back", -3), ("HDFCBANK", "HDFC Bank Limited", "Annual General Meeting", 4),
            ("TCS", "Tata Consultancy Services Limited", "Final Dividend - Rs - 30.0000", -100),
            ("TCS", "Tata Consultancy Services Limited", "Interim Dividend - Rs 10 Per Share", -200),
            ("TCS", "Tata Consultancy Services Limited", "Special Dividend - Rs 66 Per Share", -400),
            ("RELIANCE", "Reliance Industries Limited", "Dividend - Rs 10 Per Share", -60),
            ("HDFCBANK", "HDFC Bank Limited", "Dividend - Rs 22 Per Share", -120)]
    return [{"symbol": s, "series": "EQ", "comp": n, "subject": sub, "exDate": f(d), "recDate": f(d), "faceVal": "1",
             "bcStartDate": "-", "bcEndDate": "-", "isin": "-"} for s, n, sub, d in rows]


# real ISINs for the fake exchange's list, so broker files that carry only an ISIN and a name can be matched
ISINS = [("TCS", "Tata Consultancy Services Limited", "INE467B01029"), ("INFY", "Infosys Limited", "INE009A01021"),
         ("HDFCBANK", "HDFC Bank Limited", "INE040A01034"), ("ITC", "ITC Limited", "INE154A01025"),
         ("SBIN", "State Bank of India", "INE062A01020"), ("TATASTEEL", "Tata Steel Limited", "INE081A01020"),
         ("ICICIBANK", "ICICI Bank Limited", "INE090A01021"), ("BHARTIARTL", "Bharti Airtel Limited", "INE397D01024"),
         ("LT", "Larsen & Toubro Limited", "INE018A01030"), ("ASIANPAINT", "Asian Paints Limited", "INE021A01026")]


def deal_rows(today=None) -> dict:
    """The exchange's disclosures for RELIANCE, relative to today: a promoter's open-market purchase, a director's sale,
    a pledge, stock options (not a decision to buy), a substantial acquisition, and a bulk and a block deal."""
    t = today or date.today()
    f = lambda d, fmt="%d-%b-%Y": (t - timedelta(days=d)).strftime(fmt)        # noqa: E731
    pit = [{"symbol": "RELIANCE", "acqName": "Mukesh Shah Family Trust", "personCategory": "Promoter Group", "secType": "Equity Shares",
            "secAcq": "25,000", "secVal": "72500000", "tdpTransactionType": "Buy", "acqMode": "Market Purchase",
            "acqfromDt": f(20), "acqtoDt": f(20), "date": f(18, "%d-%b-%Y 19:30"), "afterAcqSharesPer": "50.12",
            "xbrl": "https://nsearchives.nseindia.com/corporate/xbrl/PIT_1.xml"},
           {"symbol": "RELIANCE", "acqName": "Asha Rao", "personCategory": "Director", "secType": "Equity Shares", "secAcq": "4000",
            "secVal": "11600000", "tdpTransactionType": "Sell", "acqMode": "Market Sale", "acqtoDt": f(40), "date": f(38, "%d-%b-%Y 18:00")},
           {"symbol": "RELIANCE", "acqName": "Mukesh Shah Family Trust", "personCategory": "Promoter Group", "secType": "Equity Shares",
            "secAcq": "100000", "tdpTransactionType": "Pledge Creation", "acqMode": "Pledge Creation", "acqtoDt": f(60), "date": f(58)},
           {"symbol": "RELIANCE", "acqName": "Ravi Kumar", "personCategory": "Employees/Designated Employees", "secType": "Equity Shares",
            "secAcq": "500", "secVal": "-", "tdpTransactionType": "Buy", "acqMode": "ESOP", "acqtoDt": f(10), "date": f(9)},
           {"symbol": "RELIANCE", "acqName": "Someone", "personCategory": "Director", "secType": "Warrants", "secAcq": "10",
            "tdpTransactionType": "Buy", "acqMode": "Market Purchase", "acqtoDt": f(5)}]
    sast = [{"symbol": "RELIANCE", "acquirerName": "Long Horizon Fund", "acqSaleType": "Acquisition", "noOfShareAcq": "1500000",
             "acquisitionMode": "Market Purchase", "acqToDate": f(30), "timestamp": f(29, "%d-%b-%Y %H:%M"), "totAftShareAcqPer": "5.02"}]
    bulk = [{"BD_DT_DATE": f(15), "BD_SYMBOL": "RELIANCE", "BD_SCRIP_NAME": "Reliance Industries Ltd", "BD_CLIENT_NAME": "Index Fund One",
             "BD_BUY_SELL": "BUY", "BD_QTY_TRD": 800000, "BD_TP_WATP": 2901.5, "BD_REMARKS": "-"}]
    block = [{"BD_DT_DATE": f(3), "BD_SYMBOL": "RELIANCE", "BD_CLIENT_NAME": "Pension Plan Two", "BD_BUY_SELL": "SELL",
              "BD_QTY_TRD": 120000, "BD_TP_WATP": 2895}]
    return {"pit": pit, "sast": sast, "bulk_deals": bulk, "block_deals": block}


def _deals_answer(r: httpx.Request):
    """The exchange's deal feeds (insider trades are tests/fake_pit's): one company's rows when a symbol is asked for,
    else the whole market's."""
    rows = deal_rows()
    key = {"/api/corporate-sast-reg29": "sast"}.get(r.url.path) or r.url.params.get("optionType", "")
    got = rows.get(key, [])
    sym = r.url.params.get("symbol")
    if sym:
        got = [x for x in got if (x.get("symbol") or x.get("BD_SYMBOL")) == sym]
    return httpx.Response(200, json={"data": got})


def surveillance_answers(today=None) -> dict:
    """The exchange's surveillance lists as it publishes them: RELIANCE on long-term ASM Stage II, TATASTEEL on
    short-term ASM Stage I, ITC on GSM Stage II and trade-to-trade (BE series, 5% band), INFY in the F&O ban."""
    t = today or date.today()
    asm = {"longterm": {"data": [{"symbol": "RELIANCE", "companyName": "Reliance Industries Limited", "isin": "INE002A01018",
                                  "asmSurvIndicator": "LTASM Stage II"}]},
           "shortterm": {"data": [{"symbol": "TATASTEEL", "companyName": "Tata Steel Limited", "asmSurvIndicator": "Stage I"}]}}
    gsm = {"data": [{"symbol": "ITC", "companyName": "ITC Limited", "gsmStage": "II"}]}
    ban = f"Securities in Ban For Trade Date {t.strftime('%d-%b-%Y').upper()}:\n1,INFY\n"
    sec = ["Symbol,Series,Security Name,Band,Remarks"] + [f"CO{i},EQ,Company {i} Limited,20," for i in range(400)]
    sec += ["RELIANCE,EQ,Reliance Industries Limited,No Band,", "INFY,EQ,Infosys Limited,20,", "TCS,EQ,Tata Consultancy,No Band,",
            "ITC,BE,ITC Limited,5,", "TATASTEEL,EQ,Tata Steel Limited,10,", "GOVTBOND,GS,Some Bond,No Band,"]
    return {"/api/reportASM": asm, "/api/reportGSM": gsm, "/api/reportESM": {"data": []},
            "/content/fo/fo_secban.csv": ban, "/content/equities/sec_list.csv": "\n".join(sec)}


MARKET_FLAGS = [
    ("TCS", "Tata Consultancy Services Limited", "Change in Auditors", "Resignation of the Statutory Auditor with effect from today"),
    ("INFY", "Infosys Limited", "Change in Directorate", "Resignation of Mr Ramesh as Independent Director"),
    ("HDFCBANK", "HDFC Bank Limited", "Credit Rating", "The rating agency has downgraded the long-term rating to AA"),
    ("ITC", "ITC Limited", "Qualified Institutions Placement", "The company has opened its QIP issue"),
    ("ONGC", "Oil and Natural Gas Corporation Limited", "Disclosure under SEBI Takeover Regulations", "Creation of pledge on promoter shares, Regulation 31"),
    ("SBIN", "State Bank of India", "Updates", "Board approved raising of funds up to Rs 5000 crore"),
    ("TATASTEEL", "Tata Steel Limited", "Change in Directorate", "Resignation of the Chief Financial Officer"),
    ("VEDL", "Vedanta Limited", "Default", "Delay in payment of interest on non-convertible debentures"),
    ("WIPRO", "Wipro Limited", "Outcome of Board Meeting", "Financial Results for the quarter"),                  # routine: never listed
]


def market_announcements(from_date: str | None) -> list[dict]:
    """A made-up day of announcements from every company, from the day asked for: about two flagged filings and a routine one."""
    day = datetime.strptime(from_date, "%d-%m-%Y").date() if from_date else date.today()
    n = day.toordinal()
    out = []
    for k in (n % 8, (n * 3 + 1) % 8, 8):
        sym, name, desc, text = MARKET_FLAGS[k]
        out.append({"symbol": sym, "sm_name": name, "desc": desc, "attchmntText": text, "sort_date": f"{day.isoformat()} {10 + k}:15:00",
                    "seq_id": f"m{n}-{k}", "attchmntFile": f"https://nsearchives.nseindia.com/corporate/{sym}_{n}.pdf"})
    return out


def _nse(sw=None):
    rows = [{"symbol": "RELIANCE", "desc": "Investor Presentation", "attchmntText": "Investor presentation for Q1 FY27",
             "sort_date": (date.today() - timedelta(days=60)).strftime("%Y-%m-%d 18:10:05"), "seq_id": "1", "attchmntFile": "https://nsearchives.nseindia.com/p.pdf"},
            {"symbol": "RELIANCE", "desc": "Analysts/Institutional Investor Meet/Con. Call Updates",
             "attchmntText": "Transcript of the earnings call", "sort_date": (date.today() - timedelta(days=56)).strftime("%Y-%m-%d 18:10:05"), "seq_id": "2",
             "attchmntFile": "https://nsearchives.nseindia.com/t.pdf"},
            {"symbol": "RELIANCE", "desc": "Qualified Institutions Placement", "attchmntText": "QIP opened",
             "sort_date": (date.today() - timedelta(days=13)).strftime("%Y-%m-%d 18:10:05"),     # recent whenever the tests run
             "seq_id": "3", "attchmntFile": "https://nsearchives.nseindia.com/q.pdf"}]

    def handler(r: httpx.Request):
        if r.url.path == "/":
            return httpx.Response(200, text="<html></html>", headers={"set-cookie": "nsit=abc; Path=/"})
        desk = fake_stock_desks.answer(r.url.path)
        if desk is not None:           # the stock desks' daily files: F&O and cash bhavcopies, MWPL, SLB, margin trading
            return httpx.Response(desk[0], content=desk[1])
        if r.url.path == "/api/corporate-announcements":
            if not r.url.params.get("symbol"):          # the whole market's announcements for one day (the red-flag list)
                return httpx.Response(200, json=market_announcements(r.url.params.get("from_date")))
            sym = r.url.params.get("symbol", "").upper()
            if sym == "RELIANCE" or sym.isdigit():
                return httpx.Response(200, json=rows)
            return httpx.Response(200, json=company_filings(sym))
        from tests import fake_pit
        pit = fake_pit.world_answer(r, deal_rows()["pit"])
        if pit is not None:            # insider trades: the list of filings and each filing's document
            return pit
        if r.url.path in ("/api/corporate-sast-reg29", "/api/historicalOR/bulk-block-short-deals"):
            return _deals_answer(r)
        surv = surveillance_answers().get(r.url.path)
        if surv is not None:
            return httpx.Response(200, text=surv) if isinstance(surv, str) else httpx.Response(200, json=surv)
        cas = fake_cas.answer(r.url.path, r.url.params)
        if cas is not None:            # the closing auction, just ended
            return httpx.Response(200, json=cas)
        from tests import fake_shp
        shp = fake_shp.answer(r)
        if shp is not None:            # the shareholding-pattern list and its XBRL documents
            return shp
        fo = fake_fo_changes.answer(r.url.path)
        if fo is not None:             # the F&O contract file and the circulars
            return httpx.Response(200, text=fo) if isinstance(fo, str) else httpx.Response(200, json=fo)
        pos = fake_positioning.answer(r.url.path)
        if pos is not None:            # the participant-wise files and the FII/DII numbers
            return httpx.Response(pos[0], text=pos[1]) if isinstance(pos[1], str) else httpx.Response(pos[0], json=pos[1])
        if r.url.path == "/api/corporate-board-meetings":
            return httpx.Response(200, json=board_meetings())
        if r.url.path == "/api/corporates-corporateActions":
            acts, p = corporate_actions(), r.url.params
            if p.get("symbol"):
                acts = [x for x in acts if x["symbol"] == p["symbol"]]
            if p.get("from_date") and p.get("to_date"):
                frm, to = (datetime.strptime(p[k], "%d-%m-%Y").date() for k in ("from_date", "to_date"))
                acts = [x for x in acts if frm <= datetime.strptime(x["exDate"], "%d-%b-%Y").date() <= to]
            return httpx.Response(200, json=acts)
        if r.url.path == "/api/equity-stockIndices":
            idx = r.url.params.get("index", "")
            names = ["RELIANCE", "TCS", "INFY", "HDFCBANK", "ITC"] if idx == "NIFTY 500" else []
            return httpx.Response(200, json={"data": [{"symbol": idx, "priority": 1}] + [{"symbol": n} for n in names]})
        if r.url.path == "/content/equities/EQUITY_L.csv":
            lines = ["SYMBOL,NAME OF COMPANY, SERIES, DATE OF LISTING, PAID UP VALUE, ISIN NUMBER"]
            lines += [f"CO{i},Company {i} Limited,EQ,01-Jan-2010,10,INE{i:05d}A01{i % 10}" for i in range(120)]
            lines += ["RELIANCE,Reliance Industries Limited,EQ,29-Nov-1995,10,INE002A01018", "NEWCO,New Company Limited,EQ,"
                      + datetime.now().strftime("%d-%b-%Y") + ",10,INE999N01011", "SOMEBOND,Some Bond,N1,01-Jan-2020,1000,INE888B07019"]
            lines += [f"{s},{n},EQ,01-Jan-2000,1,{isin}" for s, n, isin in ISINS]
            return httpx.Response(200, text="\n".join(lines))
        from tests import fake_vix
        vx = fake_vix.answer(r.url.path, r.url.params)
        if vx is not None:                            # India VIX: the index list, its chart and its history (vix.py)
            return httpx.Response(200, json=vx)
        if r.url.path == "/api/etf":                  # every ETF's price and last NAV (etf_nav.py)
            from tests import fake_etf
            return httpx.Response(200, json=fake_etf.answer_live())
        if r.url.path == "/content/equities/eq_etfseclist.csv":   # the ETFs' ISINs (the list above has none)
            from tests import fake_etf
            return httpx.Response(200, text=fake_etf.securities_csv())
        if r.url.path == "/api/holiday-master":
            return httpx.Response(200, json={"CM": [{"tradingDate": "26-Jan-2027", "weekDay": "Tuesday", "description": "Republic Day"},
                                                    {"tradingDate": "22-Mar-2027", "weekDay": "Monday", "description": "Holi"}],
                                             "FO": []})
        if r.url.path == "/api/quote-equity":
            # each company's own broad sector (fake_prices), so a holdings page groups banks with banks
            from tests.fake_prices import sector_of
            sym = r.url.params.get("symbol", "")
            macro = sector_of(sym) or "Energy"
            return httpx.Response(200, json={"industryInfo": {"macro": macro, "industry": "Refineries" if sym == "RELIANCE" else macro},
                                             "priceInfo": {"lastPrice": 2900.5}})
        return httpx.Response(200, text="<html></html>")
    t = httpx.MockTransport(handler)
    return NSEFilings(transport=sw(t) if sw else t, sleep=lambda s: None)


def _docs(sw=None):
    pdf = make_pdf(["Investor presentation. Revenue grew 12%. We expect EBITDA margin of 24% in FY27."] * 60)
    t = httpx.MockTransport(lambda r: httpx.Response(200, content=pdf))
    return main.Docs(transport=sw(t) if sw else t, check_host=lambda h: True, ocr=lambda data: "")


def _no_network(self, request):
    raise httpx.ConnectError("network disabled in tests", request=request)


_pg_clients: dict = {}


def _on_postgres(fake_db, monkeypatch):
    """MAIN_DB_TEST_DSN set: users' data in that Postgres (app/pgdb.py, as on Railway after the move) instead of the
    in-memory fake, one database per test worker, emptied for each test and given the fake's accounts. Sign-ins still
    go to the fake. Tests that look inside the fake's tables, or make it fail on purpose, don't apply in this mode."""
    import psycopg
    from app import pgdb
    base = os.environ["MAIN_DB_TEST_DSN"]
    name = "maintest_" + os.environ.get("PYTEST_XDIST_WORKER", "main")
    url = base.rsplit("/", 1)[0] + "/" + name
    client = _pg_clients.get(name)
    if client is None:
        with psycopg.connect(base, autocommit=True) as c:
            if not c.execute("select 1 from pg_database where datname = %s", (name,)).fetchone():
                c.execute(f'create database "{name}"')
        client = _pg_clients[name] = pgdb.PgClient(url)
        with client.connection() as c:
            pass
    with client.connection() as c:
        c.execute("truncate " + ", ".join(f"app.{t}" for t in pgdb.TABLES) + " restart identity cascade")
    client._auth_source = lambda: fake_db
    for p in fake_db.tables["profiles"]:
        client.table("profiles").insert(p).execute()
    return client


def build(monkeypatch, real_clock: bool = False) -> dict:
    """Wire the app to fakes. Returns handles the tests use: the client, the fake AI, the fake database."""
    # inv96: first, before this world's database is set up: India VIX quotes and history another test read, and its background first
    # read of the year ended (left running, its next pieces were stored in this world's database)
    from app import vix
    vix.forget()
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", _no_network)
    # the sources' pacing waits are politeness towards real servers; against fakes they only make a busy test (the
    # fuzz) slow by chance, depending on what ran before it, so no source waits for its rate limit here
    from app.intel.net import RateLimit
    monkeypatch.setattr(RateLimit, "take", lambda self, max_wait=8.0: True)
    fake_db = FakeSupabase()
    monkeypatch.setattr(db, "_client", fake_db)
    if os.environ.get("MAIN_DB_TEST_DSN"):
        monkeypatch.setattr(db, "_client", _on_postgres(fake_db, monkeypatch))
    db._profiles.clear()
    # blog2: the theme posts committed with a release (app/blog_themes) are stored by the job's first blog check after a deploy; a test
    # world starts with none of them (tests/test_blog2_theme_posts.py stores them on purpose)
    from app import blog_research
    monkeypatch.setattr(blog_research, "SEED_DIR", blog_research.SEED_DIR / "none-in-the-test-world")
    from app import invite_rewards, plans, pricing
    plans.forget_free_basic()                   # free Basic time another test gave
    # FREE-TIER: the smaller Free plan started before this world's accounts were made (fake_db dates them 1 Sep), so they have Free's
    # new limits; the grace for older accounts is tested in tests/test_free_tier.py with its own dates
    from app.config import settings as _settings
    monkeypatch.setattr(_settings, "FREE_TIER_CHANGE_AT", "2026-08-20T00:00:00+05:30")
    plans._promo.update(read_at=0.0, until=None)   # a launch offer another test started (the stress tests post /admin/promo)
    pricing.forget()                            # prices another test saved
    from app import invoices
    invoices.forget_gst()                       # the seller's GST answer another test cached
    invite_rewards._touched.clear()
    from app import corp_actions
    corp_actions._empty.clear()                 # company pages another test looked up with nothing found
    main._corp_tried.clear()                    # a calendar build another test tried a moment ago
    main._corp_asked.clear()                    # a company's history another test asked for and didn't get
    main._results.clear()                      # shared scan and rotation answers from an earlier test
    main._bse_map.clear()                       # the BSE-only list another test loaded
    main.suggester.clear()                      # the search list another test built from its own companies (the SIP test found no INFY)
    main._twins.update(day=None, map={})        # the BSE codes of NSE companies another test read (DD-003)
    from app import stock_pages
    stock_pages._companies.clear()              # public company pages: the list and built pages another test made
    stock_pages._dir.clear()                    # the A-Z and index directories built from it (SEO-1)
    stock_pages._dir_index.clear()
    stock_pages._NEWEST.clear()                 # seo102: the market's newest close, worked out from another test's index
    from app import public_themes as _pt
    _pt._THEMES_OF.clear()                      # seo102: the company-to-theme links another test's themes made
    main.stock_page_store.mem.clear()
    main.chart_cache.clear()                    # a company's chart closes another test read (PUB-1)
    main.chart_reads._d.clear()                 # ...and the reads it was held to
    main.stock_page_store.recent.clear()
    main._isin.update(day=None, map={}, tried=0.0)   # the ISIN list another test loaded
    from app import scan as _scan
    _scan._cache.clear()                        # daily bars another test cached under the same instrument id
    main.trading_calendar._holiday_cache.clear()
    from app import surveillance
    surveillance._cache.clear()                 # the surveillance lists another test stored
    from app import etf_nav
    etf_nav.forget()                            # the ETF list and gap history another test stored
    from app.intel import company as _company
    _company.forget_closed_quotes()             # quotes read after a close another test kept (LIVE5-001)
    from app import biz_updates, shareholders
    biz_updates.forget()                        # business-update reads and named holders another test stored
    shareholders.forget()
    from app import fo_changes
    fo_changes._cache.clear()                   # the F&O contract changes another test stored
    from app import closing_auction
    closing_auction.forget()                    # the closing auction another test stored
    from app import positioning
    positioning.clear_cache()                   # positioning days and live chains another test stored
    from app import exchange_days, stock_desks
    exchange_days.clear_cache()                 # the stock desks' days another test stored
    monkeypatch.setattr(stock_desks.runner, "pace", 0)
    from app.options import eod as options_eod
    from tests import fake_options_eod
    options_eod.forget()                        # options backtests' kept months another test stored, and their prices from the made-up market
    monkeypatch.setattr(options_eod, "FETCHER", options_eod.Fetcher(lambda: fake_options_eod.source()))
    from app import auth
    auth._cache.clear()
    auth._rejected.clear()
    monkeypatch.setattr(settings, "ADMIN_EMAILS", "owner@example.com")
    monkeypatch.setattr(settings, "FINNHUB_API_KEY", "k")
    faults: dict[str, Switch] = {}

    def sw(name):
        def wrap(t):
            faults[name] = Switch(t)
            return faults[name]
        return wrap
    kite = fake_kite.online()
    markets = Registry(kite, CoinbaseProvider(transport=sw("crypto")(wavy_coinbase())),
                       yahoo=Yahoo(transport=sw("market data")(fake_yahoo(varied=True))))
    ticks = TickHub(kite)
    monkeypatch.setattr(ticks, "start", lambda: None)
    clock = (lambda: datetime.now(IST)) if real_clock else (lambda: datetime.now(IST).replace(hour=12, minute=0))
    from tests import fake_prices      # the options desk's India VIX: the demo world's one reading
    options = OptionsData(FakeOptionsKite(live=True, drift={}, clock=clock, vix=fake_prices.level("INDIA VIX")))
    manager = LiveManager(kite, ticks, markets, options)
    for name, v in (("kite", kite), ("hub", ticks), ("markets", markets), ("options_data", options), ("manager", manager)):
        monkeypatch.setattr(main, name, v)
    hub = Research(kite, finnhub=Finnhub(transport=sw("us company data")(fake_finnhub())),
                   yahoo=Yahoo(transport=sw("research market data")(fake_yahoo(varied=True))),
                   screener=Screener(transport=sw("fundamentals")(fake_screener())), news=GoogleNews(transport=sw("news")(fake_news())),
                   wiki=Wikipedia(transport=sw("wikipedia")(fake_wiki())))
    monkeypatch.setattr(main, "research_hub", hub)
    routes.setup(hub, None, None)
    from app.intel.filings import BSEFilings, IndiaFilings
    from tests.fake_intel import fake_bse
    monkeypatch.setattr(main, "filings_feed", IndiaFilings(_nse(sw("exchange")), BSEFilings(transport=sw("bse filings")(fake_bse()), sleep=lambda s: None),
                                                           lambda s: main.bse_code(s)))
    monkeypatch.setattr(main.positioning_runner, "pace", 0)    # no pause between the fake exchange's files
    monkeypatch.setattr(main, "deep_docs", _docs(sw("documents")))
    from app.intel.sec import SEC
    from tests import fake_sec
    monkeypatch.setattr(main, "sec_feed", SEC(transport=sw("sec")(fake_sec.transport())))
    import importlib
    for m in ("app.intel.ai", "app.ask", "app.ideas", "app.deepdive", "app.report_card", "app.ai_writer", "app.importer"):
        importlib.import_module(m)              # load them now, so their copy of `complete` is swapped below
    ai, real_complete = FakeAI(), ai_providers.complete
    for name, mod in list(sys.modules.items()):
        if name.startswith("app.") and getattr(mod, "complete", None) is real_complete:
            monkeypatch.setattr(mod, "complete", ai)
    from app.intel import ai as intel_ai
    intel_ai._cache.clear()
    intel_ai._missed.clear()
    from app import computed
    computed.reset_for_tests()
    from app import audit
    runner = audit.Runner()
    monkeypatch.setattr(main, "audit_runner", runner)
    monkeypatch.setattr(main, "market_audit", audit.MarketAudit(lambda: main.filings_feed.all_equities(), main._market_check,
                                                                busy_fn=lambda: bool(runner.state.get("running")), pause=0))
    monkeypatch.setattr(main, "market_audit_us", audit.MarketAudit(lambda: main._sec_companies(), lambda s: main.audit_one(s, False, None, "US"),
                                                                   busy_fn=lambda: bool(runner.state.get("running")), pause=0,
                                                                   key="audit:market-us"))
    client = TestClient(main.app, raise_server_exceptions=False)

    def close():
        """Stop anything a test left running in the background: the audit, StratLab's own library strategies (a test that presses
        every Admin button starts them; they then published into the next test's database), paper sessions."""
        runner.cancel()
        assert main.library_seed.stop(main._seeding.locked), "the library's strategies were still being run a minute after the test"
        for sid in list(manager.sessions):
            try:
                manager.stop(sid, "test over")
            except Exception:
                manager.sessions.pop(sid, None)
    return {"client": client, "ai": ai, "db": fake_db, "rng": random.Random(7), "headers": headers, "kite": kite,
            "manager": manager, "faults": faults, "close": close}
