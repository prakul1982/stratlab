"""usdata211 (the live US company decks of 23 Dec): the data behind them, on fixtures shaped as the failing companies' own SEC facts. Names
("NEXTERA ENERGY INC"), 52/53-week periods (Deere's year to 1 Nov, Coca-Cola's quarter to 2 Oct, Costco's 12- and 16-week quarters), a
combined filer whose last two quarterly reports the SEC's company facts lack (NextEra, Prologis), ten years kept for the deck with earnings a
share, the S&P 500's closes, and a fall said as a fall."""
import json
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest

from app import data_rules as DR
from app import deepdive, stock_pages
from app.company_engine import identity
from app.company_engine.figures import keep, kept, price as P, upkeep, us_lines, us_long
from app.company_engine.figures import long as L
from app.company_engine.figures import quarters as Q
from app.company_engine.model import build as MB
from app.company_engine.model import peers as PEERS
from app.intel import sec
from tests.test_data100 import NS, _ctx

M = 1_000_000


# ---------- shaped facts ----------
def row(start, end, val, form, filed, accn=""):
    return {**({"start": start} if start else {}), "end": end, "val": val, "form": form, "filed": filed, "accn": accn or f"{form}-{filed}"}


def later(iso, days):
    return (date.fromisoformat(iso) + timedelta(days=days)).isoformat()


def company(year_ends, quarter_days, sales, margin=0.2, shares=100 * M, extra_quarters=0, direct=True):
    """The facts of a company whose fiscal years end on `year_ends` and whose quarters run `quarter_days` days each: each year's 10-K (the year
    and the balance sheet) and its three 10-Qs (the quarter when `direct`, and the year so far). `sales`: a year's, $ million."""
    rev, eps, ni, eq = [], [], [], []

    def add(s, e, v, form, filed):
        rev.append(row(s, e, v * M, form, filed))
        ni.append(row(s, e, v * margin * M, form, filed))
        eps.append(row(s, e, round(v * margin * M / shares, 4), form, filed))
    for i, (end, total) in enumerate(zip(year_ends, sales)):
        start = later(year_ends[i - 1], 1) if i else later(end, -363)
        add(start, end, total, "10-K", later(end, 50))
        eq.append(row(None, end, total * 0.5 * M, "10-K", later(end, 50)))
        at, so_far = start, 0.0
        for d in quarter_days[:3]:
            q_end = later(at, d - 1)
            v = total * d / sum(quarter_days)
            so_far += v
            if direct or at == start:
                add(at, q_end, v, "10-Q", later(q_end, 30))
            if at != start:
                add(start, q_end, so_far, "10-Q", later(q_end, 30))
            at = later(q_end, 1)
    at = start = later(year_ends[-1], 1)
    for k in range(extra_quarters):
        q_end = later(at, quarter_days[k] - 1)
        add(at, q_end, sales[-1] * 1.1 * quarter_days[k] / sum(quarter_days), "10-Q", later(q_end, 30))
        at = later(q_end, 1)
    cover = [row(None, max(r["end"] for r in rev), shares, "10-Q", later(max(r["end"] for r in rev), 30))]
    return {"cik": 1, "entityName": "DEERE & CO", "facts": {
        "dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": cover}}},
        "us-gaap": {"Revenues": {"units": {"USD": rev}}, "NetIncomeLoss": {"units": {"USD": ni}}, "StockholdersEquity": {"units": {"USD": eq}},
                    "EarningsPerShareDiluted": {"units": {"USD/shares": eps}}}}}


DEERE_ENDS = ["2015-11-01", "2016-10-30", "2017-10-29", "2018-10-28", "2019-11-03", "2020-11-01", "2021-10-31", "2022-10-30", "2023-10-29",
              "2024-10-27", "2025-11-02", "2026-11-01"]
SALES = [28862, 26644, 29738, 37358, 39258, 35540, 44024, 52577, 61251, 51716, 45684, 47704]
WEEKS13 = (91, 91, 91, 91)


def deere():
    return sec.build(company(DEERE_ENDS, WEEKS13, SALES), {"name": "DEERE & CO", "sic": "3523", "fiscalYearEnd": "1101"}, symbol="DE")


# ---------- 1. names ----------
@pytest.mark.parametrize("filed, symbol, want", [
    ("NEXTERA ENERGY INC", "NEE", "NextEra Energy Inc"), ("UNITEDHEALTH GROUP INC", "UNH", "UnitedHealth Group Inc"),
    ("DELTA AIR LINES, INC.", "DAL", "Delta Air Lines, Inc."), ("ELI LILLY & Co", "LLY", "Eli Lilly & Co"),
    ("JPMORGAN CHASE & CO", "JPM", "JPMorgan Chase & Co"), ("COCA COLA CO", "KO", "Coca-Cola Co"), ("O REILLY AUTOMOTIVE INC", "ORLY", "O'Reilly Automotive Inc"),
    ("LOWES COMPANIES INC", "LOW", "Lowe's Companies Inc"), ("GE AEROSPACE", "GE", "GE Aerospace"), ("IBM", "IBM", "IBM"),
    ("ADVANCED MICRO DEVICES INC", "AMD", "Advanced Micro Devices Inc"), ("PNC FINANCIAL SERVICES GROUP, INC.", "PNC", "PNC Financial Services Group, Inc."),
    ("AON PLC", "AON", "Aon plc"), ("Nextera Energy", "NEE", "NextEra Energy"),               # a name an earlier title case kept
    ("HCA HEALTHCARE, INC.", "HCA", "HCA Healthcare, Inc.")])             # "GE HealthCare" on the list spells no other company's
def test_a_us_name_in_capitals_is_written_as_the_company_writes_it(filed, symbol, want):
    assert stock_pages.proper_name(filed, symbol) == want


def test_every_plain_name_of_the_us_list_comes_back_from_capitals():
    from app import universes
    rows = [(r[0], r[1]) for r in universes.sp500_doc()["rows"] if not set("(|–") & set(r[1])]
    off = {n for s, n in rows if stock_pages.proper_name(n.upper() + " INC", s) != n + " Inc"}
    assert len(rows) > 400 and off <= {"Dexcom", "Idexx Laboratories", "Nvidia", "Oneok",          # the app's own spellings (_SPELLED)
                                              "Nike, Inc."}          # ov252 (30 Dec 2026): NIKE, as its own filing writes it (data/own_names.json)


def test_decks_peers_and_a_parent_s_name_go_through_the_one_caser():
    inputs = {"region": "US", "symbol": "DAL", "page_facts": {"name": "DELTA AIR LINES, INC.", "region": "US", "symbol": "DAL"}}
    assert MB.build(inputs).header.name == "Delta Air Lines, Inc."
    assert PEERS._member("NEE", "", "US", {"name": "NEXTERA ENERGY INC", "symbol": "NEE", "region": "US"}).name == "NextEra Energy Inc"
    assert PEERS._member("ONGC", "ONGC", "IN", None).name == "ONGC"                     # an Indian name is as the exchange lists it
    assert sec.proper("DELTA AIR LINES") == "Delta Air Lines" and sec.proper("EVERSOURCE ENERGY") == "Eversource Energy"
    assert identity.header.__module__ == "app.company_engine.identity"


# ---------- 2. fiscal periods ----------
def test_a_period_ending_in_the_first_days_of_a_month_is_the_month_before_s():
    assert DR.period_label("2026-11-01") == "Oct 2026" and DR.period_label("2026-10-31") == "Oct 2026" and DR.period_label("2027-01-03") == "Dec 2026"
    assert DR.period_label("2026-10-02", 12) == "Sep 2026" and DR.period_label("2024-05-05", 1) == "Apr 2024"
    # a third quarter of 12 weeks to 4 May one year and 10 May the next is May's in both (a fiscal year to August)
    assert DR.period_label("2024-05-04", 8) == DR.period_label("2025-05-10", 8)[:3] + " 2024" == "May 2024"
    assert all(DR.fiscal_month_end(e) == e for e in ("2026-03-31", "2026-06-30", "2024-02-29"))            # India's period ends are unchanged


def test_deere_s_years_quarters_seasons_and_growth_are_of_october():
    p = deere()
    assert p["pl"]["cols"] == [f"Oct {y}" for y in range(2015, 2027)]
    assert p["quarters"]["cols"][-5:] == ["Oct 2025", "Jan 2026", "Apr 2026", "Jul 2026", "Oct 2026"]
    nums = deepdive.numbers(p)
    assert nums["fye"] == 10 and all(q["sales_yoy"] is not None for q in nums["quarters"][-4:])      # each quarter has its year-ago one
    assert p["year_end"] == "2026-11-01"                                                              # the day itself is kept
    st = L.from_tables(keep.piece_of(us_long.page_of(p), "US", "DE"), "US", "DE", False, [], L.LONG_KIND)
    qs, _ = Q.quarterly({"region": "US", "symbol": "DE", "long_piece": keep.piece_of(us_long.page_of(p), "US", "DE")}, False, 10)
    assert st.years[-1].label == "Oct 2026" and st.years[-1].end == "2026-10-31"
    assert set(qs.seasonality.shares) == {"Q1", "Q2", "Q3", "Q4"} and qs.seasonality.years == 3


def test_coca_cola_s_quarter_to_2_october_keeps_its_growth_on_the_year_before():
    f = company([f"{y}-12-31" for y in range(2021, 2026)], (92, 91, 91, 92), [38655, 43004, 45754, 47061, 47941], extra_quarters=3)
    p = sec.build(f, {"name": "COCA COLA CO", "sic": "2080"}, symbol="KO")
    assert max(r["end"] for r in f["facts"]["us-gaap"]["Revenues"]["units"]["USD"]) == "2026-10-01"
    assert p["quarters"]["cols"][-1] == "Sep 2026"
    last = deepdive.numbers(p)["quarters"][-1]
    assert last["quarter"] == "Sep 2026" and last["sales_yoy"] == pytest.approx(10.0, abs=1.0)
    docs = us_lines.docs_from(f)
    assert "2026-09-30" in docs and docs["2026-09-30"]["end"] == "2026-09-30"           # the filed lines are of the same month


def test_a_year_of_12_and_16_week_quarters_has_four():
    f = company(["2023-09-03", "2024-09-01", "2025-08-31", "2026-08-30"], (84, 84, 84, 112), [242290, 254453, 275235, 303154], extra_quarters=1)
    p = sec.build(f, {"name": "COSTCO WHOLESALE CORP /NEW", "sic": "5331"}, symbol="COST")
    assert p["quarters"]["cols"][-5:] == ["Nov 2025", "Feb 2026", "May 2026", "Aug 2026", "Nov 2026"]
    assert p["quarters"]["rows"]["Sales"][-2] == pytest.approx(303154 * 112 / 364, rel=0.001)       # the year less nine months
    assert p["ttm_end"] and p["eps"]["basis"] == "ttm"
    assert [c for c in sec.build(company(["2024-12-31", "2025-12-31"], (91, 91, 91, 92), [100, 110]), {}, symbol="X")["quarters"]["cols"]][-1] == "Dec 2025"


# ---------- 3. the quarterly reports the SEC's facts lack ----------
NEE_CIK, FPL_CIK = 753308, 37634


def nextera_report(q_end: str, sales: float, ytd: float) -> str:
    """NextEra's combined 10-Q as its own data file gives it: its figures plain, Florida Power & Light's under LegalEntityAxis."""
    q_start, y_start = f"{q_end[:4]}-{int(q_end[5:7]) - 2:02d}-01", q_end[:4] + "-01-01"
    ctx = [_ctx("q", q_start, q_end), _ctx("y", y_start, q_end), _ctx("fq", q_start, q_end, "FloridaPowerLightCompanyMember"), _ctx("c", None, q_end),
           _ctx("fc", None, q_end, "FloridaPowerLightCompanyMember")]
    body = "".join(f'<us-gaap:Revenues contextRef="{c}" unitRef="USD">{v * M:.0f}</us-gaap:Revenues><us-gaap:NetIncomeLoss contextRef="{c}" unitRef="USD">'
                   f'{v * 0.25 * M:.0f}</us-gaap:NetIncomeLoss>' for c, v in (("q", sales), ("y", ytd), ("fq", sales / 2)))
    body += (f'<dei:EntityCentralIndexKey contextRef="c">{NEE_CIK:010d}</dei:EntityCentralIndexKey>'
             f'<dei:EntityCentralIndexKey contextRef="fc">{FPL_CIK:010d}</dei:EntityCentralIndexKey>')
    unit = '<xbrli:unit id="USD"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>'
    return f'<?xml version="1.0" encoding="utf-8"?><xbrli:xbrl {NS}>{"".join(ctx)}{unit}{body}</xbrli:xbrl>'


def nextera(calls, busy=False):
    f = company([f"{y}-12-31" for y in range(2021, 2026)], (90, 91, 92, 92), [18800, 23000, 28114, 24753, 27412], extra_quarters=1)
    f["entityName"] = "NEXTERA ENERGY INC"
    annual = "10-K-" + later("2025-12-31", 50)
    first = next(r["accn"] for r in f["facts"]["us-gaap"]["Revenues"]["units"]["USD"] if r["end"] > "2026-03-01")
    rec = [("10-Q", "0000753308-26-000081", "2026-10-21", "nee-20260930.htm"), ("10-Q", "0000753308-26-000060", "2026-07-24", "nee-20260630.htm"),
           ("10-Q", first, "2026-04-23", "nee-20260331.htm"), ("10-K", annual, "2026-02-13", "nee-20251231.htm")]
    subs = {"cik": NEE_CIK, "name": "NEXTERA ENERGY INC", "sic": "4911", "sicDescription": "Electric Services", "tickers": ["NEE"], "exchanges": ["NYSE"],
            "filings": {"recent": {k: [r[i] for r in rec] for i, k in enumerate(("form", "accessionNumber", "filingDate", "primaryDocument"))}
                        | {"items": [""] * len(rec)}, "files": []}}

    def handler(r):
        path = r.url.path
        calls.append(path)
        if path == "/files/company_tickers.json":
            return httpx.Response(200, json={"0": {"cik_str": NEE_CIK, "ticker": "NEE", "title": "NEXTERA ENERGY INC"}})
        if path.startswith("/submissions/"):
            return httpx.Response(200, json=subs)
        if path.startswith("/api/xbrl/companyfacts/"):
            return httpx.Response(200, json=f)
        if path.endswith("nee-20260930_htm.xml"):
            return httpx.Response(503) if busy else httpx.Response(200, text=nextera_report("2026-09-30", 8900, 23635))
        if path.endswith("nee-20260630_htm.xml"):
            return httpx.Response(200, text=nextera_report("2026-06-30", 7300, 14735))          # (its first quarter is 7,435 here)
        return httpx.Response(404)
    return httpx.MockTransport(handler)


def test_quarterly_reports_missing_from_the_sec_s_facts_are_read_from_their_own_files():
    calls = []
    c = sec.SEC(transport=nextera(calls))
    p = c.company("NEE")
    assert p["quarters"]["cols"][-3:] == ["Mar 2026", "Jun 2026", "Sep 2026"]
    assert p["quarters"]["rows"]["Sales"][-2:] == [7300, 8900] and p["ttm_end"] == "2026-09-30"           # its own, never the subsidiary's 4,450
    assert p["quarters"]["rows"]["Net Profit"][-1] == 2225
    reads = [x for x in calls if x.endswith("_htm.xml")]
    assert len(reads) == 2 and not any("20260331" in x for x in reads)              # only the two the facts lack
    got = us_lines.refresh("NEE", c, datetime(2026, 12, 23, tzinfo=timezone.utc), put=lambda r, s, v: kept_docs.update(v) or True)
    assert got["kept"] and sorted(kept_docs["docs"])[-1] == "2026-09-30" and len([x for x in calls if x.endswith("_htm.xml")]) == 2      # cached by filing


kept_docs: dict = {}


def test_a_quarterly_report_the_sec_is_too_busy_to_give_is_asked_for_again_soon():
    p = sec.SEC(transport=nextera([], busy=True)).company("NEE")
    assert p["quarters"]["cols"][-1] == "Jun 2026" and p["quarters_unread"] == "2026-10-21"
    f = {"quarters_unread": "2026-10-21", "v": stock_pages.FACTS_VERSION, "region": "US", "symbol": "NEE", "years": []}
    now = datetime(2026, 12, 23, 23, 30, tzinfo=timezone.utc).timestamp()
    assert not stock_pages.fresh({"ts": now - stock_pages.UNREAD_FRESH - 5, "facts": f}, "US", now)


def test_missing_quarters_are_the_newest_reports_the_facts_hold_no_figure_of():
    recent = {"form": ["10-Q", "10-K", "10-Q", "10-Q", "10-Q"], "accessionNumber": ["a", "k", "b", "c", "d"],
              "filingDate": ["2026-10-21", "2026-02-13", "2026-07-24", "2026-04-23", "2025-06-01"], "primaryDocument": ["a.htm", "k.htm", "b.htm", "c.htm", "d.htm"]}
    facts = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": [{"accn": "c", "val": 1}]}}}}}
    assert [x["accn"] for x in sec.missing_quarters({"filings": {"recent": recent}}, facts)] == ["a", "b"]           # not one from 16 months ago
    assert sec.missing_quarters({}, facts) == []


def test_capital_spending_named_its_own_way_every_year_is_unknown_never_nil():
    f = company([f"{y}-12-31" for y in range(2021, 2026)], (90, 91, 92, 92), [100, 110, 120, 130, 140])
    g = f["facts"]["us-gaap"]
    k = [r for r in g["Revenues"]["units"]["USD"] if r["form"] == "10-K"]
    g["NetCashProvidedByUsedInOperatingActivities"] = {"units": {"USD": k}}
    g["PropertyPlantAndEquipmentNet"] = {"units": {"USD": [row(None, r["end"], 500 * M, "10-K", r["filed"]) for r in k]}}
    g["DepreciationDepletionAndAmortization"] = {"units": {"USD": [{**r, "val": 20 * M} for r in k]}}
    assert sec.build(f, {}, symbol="X")["cashflow"]["rows"]["Capex"] == [None] * 5


# ---------- 4. ten years kept ----------
def test_a_us_company_keeps_ten_years_with_earnings_and_book_value_a_share():
    store = {}
    st_ = type("S", (), {"get": lambda self, r, s: store.get((r, s)), "put": lambda self, r, s, v: store.__setitem__((r, s), v) or True})()
    p = {**deere(), "documents": [{"kind": "earnings_release", "at": "2026-11-25"}, {"kind": "annual_report", "at": "2026-12-17"}]}
    piece = us_long.keep("DE", p, [], store=st_)
    assert piece["results_days"] == ["2026-11-25"] and len(json.dumps(piece)) < 8000
    assert us_long.keep("DE", p, [], store=st_) is None                                      # the same again is not written again
    st, gaps = L.statements({"region": "US", "symbol": "DE", "long_piece": piece}, False)
    assert [y.label for y in st.years] == [f"Oct {y}" for y in range(2016, 2027)]
    assert st.lines["eps"][-1].value == pytest.approx(47704 * 0.2 / 100) and st.lines["eps"][-1].unit == "$"
    assert st.lines["shares"][-1].value == pytest.approx(100, abs=0.1)
    assert not any("standalone" in g.what or "years stored" in g.what for g in gaps)


def test_the_multiple_over_time_and_the_exit_multiple_of_its_own_are_drawn():
    p = {**deere(), "documents": [{"kind": "earnings_release", "at": "2026-11-25"}]}
    day0, bars = date(2016, 1, 4), []
    for i in range(0, 4005):
        d = day0 + timedelta(days=i)
        if d.weekday() < 5 and d < date(2026, 12, 23):
            bars.append({"t": d.isoformat(), "c": 1000 + i / 10})
    inputs = {"region": "US", "symbol": "DE", "as_of": "2026-12-23", "long_piece": keep.piece_of(us_long.page_of(p), "US", "DE"),
              "page_facts": {"region": "US", "symbol": "DE", "name": "DEERE & CO", "price": bars[-1]["c"], "price_at": "2026-12-22", "pe": 14.7,
                             "market_cap": 140000.0, "years": [], "currency": "USD", "unit": "$ million"},
              "kept": {"closes": kept.closes_piece(None, bars, "2026-12-23"),
                       "index": {"code": "^GSPC", "name": "S&P 500", "closes": kept.closes_piece(None, [{**b, "c": b["c"] * 2} for b in bars], "2026-12-23")}}}
    m = MB.build(inputs)
    pe, pb = m.valuation.history["pe"], m.valuation.history["pb"]
    assert pe.state == pb.state == "ok" and pe.months >= 110
    assert m.valuation.assumes.state == "ok" and "own_median" in m.valuation.assumes.exits
    assert m.price.index_name == "S&P 500" and len(m.price.index_rebased) >= 100
    mv = m.price.results_moves[-1]
    assert mv.results_date == "2026-11-25" and mv.index_move_pct is not None and mv.move_pct is not None


def test_earnings_a_share_not_on_today_s_share_basis_are_left_out():
    p = {**deere(), "annual_filed": "2026-12-17"}
    now = us_long.eps_basis(p)[0][-1]
    split = {**p, "shares": p["shares"] * 4}
    assert us_long.eps_basis(split)[0] == [None] * 12                                         # four times the shares and no split known
    years, quarters = us_long.eps_basis(split, [{"date": "2026-12-20", "numerator": 4, "denominator": 1}])
    assert years[-1] == pytest.approx(now / 4, abs=0.001) and quarters == [None] * 12          # the quarters' are from before it
    assert us_long.split_factor(p, [{"date": "2026-12-20", "numerator": 1281, "denominator": 1000}]) == 1.0      # a spin-off is no split
    for k in ({"currency": "TWD"}, {"ads_ratio": 5}, {"shares": None}):
        assert not any(us_long.eps_basis({**p, **k})[0])
    page = us_long.page_of({**p, "ads_ratio": 5})
    assert "EPS in $" not in page["pl"]["rows"] and page["pl"]["rows"]["Sales"]


# ---------- 5. the index ----------
@pytest.fixture
def store(monkeypatch):
    kv, closes = {}, {}
    monkeypatch.setattr(upkeep, "_db", lambda: type("D", (), {"get_setting": staticmethod(kv.get), "set_setting": staticmethod(kv.__setitem__)}))
    monkeypatch.setattr(kept, "_store_get", lambda kind, r, s: closes.get((r, s)))
    monkeypatch.setattr(kept, "_store_put", lambda kind, r, s, v: closes.__setitem__((r, s), v) or True)
    return kv, closes


def test_the_index_s_daily_closes_are_kept_and_read_at_most_once_a_day(store):
    _kv, closes = store
    now, asked = datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc), []

    def chart(region, sym, rng, tf):
        asked.append((region, sym, rng))
        return {"candles": [{"t": (date(2026, 12, 22) - timedelta(days=i)).isoformat(), "c": 7000.0 + i} for i in range(200)]}
    assert upkeep.index_daily("US", chart, now)["daily"][-1] == ["2026-12-22", 7000.0]
    assert upkeep.index_daily("US", chart, now) is None and asked == [("US", "^GSPC", "1y")]                     # current: no read
    closes[("US", "^GSPC")] = {**closes[("US", "^GSPC")], "daily": closes[("US", "^GSPC")]["daily"][:-20], "hash": ""}
    assert upkeep.index_daily("US", chart, now) is None and len(asked) == 1                    # behind, but asked once today already
    assert upkeep.index_daily("US", chart, now + timedelta(days=1)) is not None and len(asked) == 2


def test_a_us_deck_s_click_fills_its_closes_and_the_index_s_once(store):
    asked = []

    def chart(region, sym, rng, tf):
        asked.append((region, sym, rng))
        return {"candles": [{"t": (date(2026, 12, 22) - timedelta(days=30 * i)).isoformat(), "c": 100.0 + i} for i in range(130)]}
    now = datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc)
    assert upkeep.fill_now("US", "DE", chart, now) == ["US:^GSPC", "US:DE"]
    assert upkeep.fill_now("US", "KO", chart, now) == ["US:KO"] and len(asked) == 3 and all(a[2] == "max" for a in asked)
    from app.company_engine import reads
    assert not reads.closes_missing("US", "DE", now) and reads.closes_missing("US", "PLD", now)


def test_the_index_s_move_on_a_results_day_comes_from_its_kept_closes():
    days = [f"2026-10-{d:02d}" for d in (22, 23, 26, 27, 28, 29, 30)]
    piece = lambda vs: {"daily": [list(x) for x in zip(days, vs)], "rows": []}                                  # noqa: E731
    pr, gaps = P.price({"page_facts": {}, "long_piece": {"results_days": ["2026-10-27"]},
                        "kept": {"closes": piece([70, 70, 70, 69, 69, 69, 69]), "index": {"name": "S&P 500", "closes": piece([100, 100, 100, 101, 101, 101, 101])}}})
    assert [(m.move_pct, m.index_move_pct) for m in pr.results_moves] == [(-1.43, 1.0)]
    assert not any("index's move" in g.what for g in gaps)


# ---------- 6. a fall is said as a fall ----------
def _spans(changes: dict, lender=False):
    from tests.company_engine import fake_company as F
    m = F.cement() if not lender else F.bank()
    vals = dict(m.ratios.values)
    for k, v in changes.items():
        vals[k] = vals[k].model_copy(update={"value": v, "state": "ok"}) if k in vals else F.fv(k, v, unit="%")
    return m.model_copy(update={"ratios": m.ratios.model_copy(update={"values": vals})})


def test_a_growth_below_nil_reads_fell_and_its_figure_still_resolves():
    from app.company_engine.docs import refs as R
    from app.company_engine.narrative import findings as FI
    from app.company_engine.narrative import headlines as H
    from app.theme_engine.bridge import _figure
    m = _spans({"sales_cagr_10y": -8.0, "profit_cagr_5y": -21.8})
    sym, year = m.header.symbol, m.statements.years[-1].label
    t = H.joined(H.growth(m, sym, year))
    assert t.startswith("Sales fell 8.0% a year over ten years, to ") and "−" not in t
    items = {i["key"]: i["text"] for i in FI.items(m)}
    assert H.joined(items["growth"]).startswith("Sales fell 8.0% a year") and H.joined(items["profit"]) == "Net profit fell 21.8% a year over five years"
    assert _figure(items["profit"]) == "−21.8%"                                              # the card leads with the signed figure
    ref = f"co:{sym}:sales_cagr_10y"
    assert R.display(m, ref + R.SIZE) == "8.0%" and R.display(m, ref) == "−8.0%" and R.value(m, ref + R.SIZE) == -8.0
    with pytest.raises(R.UnknownRef):
        R.resolve(m, f"co:{sym}:roe{R.SIZE}")                                                 # only a growth has a size
    up = H.joined(H.growth(_spans({"sales_cagr_10y": 6.0}), sym, year))
    assert up.startswith("Sales grew +6.0% a year over ten years")
    flat = H.joined(H.growth(_spans({"sales_cagr_10y": -0.04}), sym, year))
    assert "fell" not in flat                                                                 # it prints 0.0%


def test_a_share_count_that_fell_is_said_to_fall():
    from app.company_engine.flags import wording as W
    assert W.TEMPLATES["dilution.fewer"][0].startswith("The share count fell {growth} a year") and W.kind_of("dilution.fewer", "growth", {}) == "size"
    from app.theme_engine.docs import fmt
    assert fmt.show(-2.4, "size") == "2.4%"


@pytest.mark.parametrize("rates, want", [
    ((6.0, -8.0), "One's sales grew +6.0% a year over five years; Two's fell 8.0%"),
    ((-3.0, -8.0), "One's sales fell less over five years, 3.0% a year, against 8.0% for Two"),
    ((-8.0, -8.0), "One and Two's sales fell at the same rate over five years, 8.0%"),
    ((6.0, 2.0, -8.0), "One's sales grew fastest over five years, +6.0% a year; Three's fell 8.0%"),
    ((-1.0, -2.0, -8.0), "One's sales fell least over five years, 1.0% a year; Three's most, 8.0%"),
    ((6.0, 2.0), "One's sales grew faster over five years, +6.0% a year, against +2.0% for Two")])
def test_a_comparison_s_growth_title_says_fell_of_a_fall(rates, want):
    from app.company_engine.compare import doc as D
    from app.company_engine.compare import refs as CR
    from tests.company_engine.compare_fixtures import renamed
    ms = {s: renamed(_spans({"sales_cagr_5y": v}), s, name) for (s, name), v in zip((("ONE", "One"), ("TWO", "Two"), ("THREE", "Three")), rates)}
    cmp = D.Cmp(CR.CompareSet(ms, list(ms)))
    got = D.finding(cmp, "sales_cagr_5y", lambda s: f"co:{s}:sales_cagr_5y")
    assert "".join(x["text"] for x in got) == want


def test_the_deep_dive_keeps_the_statements_and_a_page_build_only_refreshes_kept_ones(monkeypatch):
    from app import main
    stored = {}
    monkeypatch.setattr(keep.ComputedStore, "get", lambda self, r, s: stored.get((r, s)))
    monkeypatch.setattr(keep.ComputedStore, "put", lambda self, r, s, v: stored.__setitem__((r, s), v) or True)
    monkeypatch.setattr(us_long, "kept", lambda s: ("US", s) in stored)
    p = deere()
    main._keep_long_us("DE", p, only_kept=True)
    assert not stored                                              # a public page's build alone never fills the store
    main._keep_long_us("DE", p)
    assert stored[("US", "DE")]["tables"]["pl"]["cols"][-1] == "Oct 2026"
    main._keep_long_us("DE", {**p, "name": "Deere"}, only_kept=True)
    main._keep_long_us("BAC-PL", p)                                # a preferred share is no company of its own
    assert list(stored) == [("US", "DE")]
