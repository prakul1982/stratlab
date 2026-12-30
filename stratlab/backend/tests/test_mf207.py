"""feat207mf: mutual fund schemes and their monthly portfolios. AMFI's fund performance table, NAV file and scheme list, and three
fund houses' monthly portfolio workbooks, all trimmed real copies of what each source published in December 2026
(tests/fixtures/mf207, made from the full files by trimming rows, never by editing figures)."""
import io
import json
import re
import zipfile
from pathlib import Path

import pytest

from app import db, mf_portfolio as P, mf_routes as R, mf_schemes as M, money_mf_nav as N, money_mf_ter as T, xray
from app.config import settings
from tests import world as W
from tests.fake_db import headers
from tests import fake_mf207 as F

FIX = Path(__file__).parent / "fixtures" / "mf207"
ADVICE = re.compile(r"\b(buy|sell|accumulate|avoid|best|top pick|star|recommend(?:ed)?|outperform(?:er)?|winner|loser)\b", re.I)
ISINS = F.ISINS
FIRST = ("dsp", "tata", "ppfas")          # the houses these fixtures answer; the later ones (funds211) are in test_funds211.py and are down here


answer, fake_post, fake_fetch = F.answer, F.post, F.fetch


def _of_first(got: dict) -> dict:
    assert all(n == 0 for k, n in got.items() if k not in FIRST)
    return {k: n for k, n in got.items() if k in FIRST}


@pytest.fixture
def sources(monkeypatch):
    """Every source answered from the fixtures; no pauses and no threads; an in-memory database."""
    store: dict[str, str] = {}
    monkeypatch.setattr(db, "get_setting", lambda k: store.get(k))
    monkeypatch.setattr(db, "set_setting", lambda k, v: store.__setitem__(k, v))
    monkeypatch.setattr(db, "get_settings", lambda ks: {k: store[k] for k in ks if k in store})
    monkeypatch.setattr(N, "fetch_text", lambda url: (FIX / "navall.txt").read_text())
    monkeypatch.setattr(N, "MIN_SCHEMES", 1)
    monkeypatch.setattr(M, "post_json", fake_post)
    monkeypatch.setattr(M, "fetch_text", lambda url: (FIX / "schemedata.csv").read_text())
    monkeypatch.setattr(P, "fetch", fake_fetch)
    for mod, k, v in ((M, "MIN_ROWS", 1), (M, "PAUSE", 0), (M, "BACKGROUND", False), (P, "PAUSE", 0), (P, "BACKGROUND", False)):
        monkeypatch.setattr(mod, k, v)
    monkeypatch.setattr(T, "ensure", lambda: {"s": {}, "parts": []})
    N.forget(); M.forget(); P.forget()
    yield store
    N.forget(); M.forget(); P.forget()


# ---------- the NAV file's new columns ----------
def test_nav_file_with_plan_and_option_columns():
    """AMFI's daily file now writes the plan and the option in columns of their own; the name is the fund's alone."""
    got = N.parse((FIX / "navall.txt").read_text())
    r = got["schemes"]["122639"]
    assert (r["name"], r["plan"], r["option"], r["nav"], r["date"], r["amc"]) == (
        "Parag Parikh Flexi Cap Fund", "Direct Plan", "Growth", 96.2368, "2026-12-22", "PPFAS Mutual Fund")
    assert r["category"] == "Equity Scheme - Flexi Cap Fund"
    # name matching (Money's CAS statements) tells the plans apart again, by the plan and option columns
    assert N.find(got, name="Parag Parikh Flexi Cap Fund - Direct Plan - Growth")["code"] == "122639"
    assert N.find(got, name="Parag Parikh Flexi Cap Fund Regular Growth")["code"] == "122640"
    # the compact saved copy keeps them, and a copy saved before (8 fields a row) still reads
    back, _ = N._unpack(N._pack(got, 1.0))
    assert back["schemes"]["122639"]["plan"] == "Direct Plan" and back["schemes"]["122639"]["option"] == "Growth"
    old = json.dumps({"at": 1, "cats": ["c"], "amcs": ["a"], "rows": [["1", "", "", "X Fund - Direct Plan - Growth", 10.0, "2026-12-22", 0, 0]]})
    assert N._unpack(old)[0]["schemes"]["1"]["plan"] == ""


# ---------- AMFI's tables ----------
def test_reads_the_performance_table_and_scheme_list(sources, monkeypatch):
    asked = []
    monkeypatch.setattr(M, "post_json", lambda path, body: asked.append((path, body)) or fake_post(path, body))
    done = M.refresh()
    # what the Fund performance page itself asks: the filters, each category's sub-categories, then each open-ended sub-category
    # for every fund house at the table's own report date
    assert asked[0] == ("fundperformancefilters", '""') and ("getsubcategory", {"category": 1}) in asked
    perf = [b for p, b in asked if p == "fundperformance"]
    assert perf and all(b["maturityType"] == 1 and b["mfid"] == 0 and b["reportDate"] == "21-Dec-2026" for b in perf)
    assert done == {"perf": True, "master": True}
    st = M.status()
    assert st["funds_in_table"] == 9 and st["report"] == "2026-12-21" and st["schemes_in_list"] >= 30
    stored = json.loads(sources[M.PERF_KEY])
    assert stored["subs"] == [["Equity", "Flexi Cap"], ["Equity", "Small Cap"]]
    row = next(r for r in stored["rows"] if r[0] == "Parag Parikh Flexi Cap Fund")
    # name, benchmark, both riskometers, NAV date, both NAVs, AUM (₹ crore) and the returns exactly as AMFI's table gives them
    src = next(r for r in answer("perf_rows.json")["1:3"] if r["schemeName"] == "Parag Parikh Flexi Cap Fund")
    assert row[1:8] == ["Nifty 500 TRI", "Very High", "Very High", "2026-12-21", src["navRegular"], src["navDirect"], 160172.62]
    assert len(row[9]) == M.RET_LEN and row[9][:3] == [1.4845, 2.1098, 1.8888] and row[9][3:6] == [
        round(src["return3YearRegular"], 4), round(src["return3YearDirect"], 4), round(src["return3YearBenchmark"], 4)]
    # nothing is read again while the copies are fresh
    assert M.refresh() == {"perf": False, "master": False}


def test_a_failed_read_keeps_the_last_good_copy(sources, monkeypatch):
    M.refresh()
    before = sources[M.PERF_KEY]
    monkeypatch.setattr(M, "post_json", lambda p, b: {"validationMsg": "FAILURE", "data": None})
    assert M.refresh(force=True)["perf"] is False
    assert sources[M.PERF_KEY] == before and "FAILURE" not in M.status()["perf_error"] and M.status()["perf_error"]
    monkeypatch.setattr(M, "MIN_ROWS", 50)                      # a read with too few funds is no read
    monkeypatch.setattr(M, "post_json", fake_post)
    assert M.refresh(force=True)["perf"] is False and sources[M.PERF_KEY] == before


def test_perf_row_leaves_out_what_isnt_a_number():
    r = M.perf_row({"schemeName": " X  Fund ", "benchmark": "B", "return1YearRegular": "abc", "return1YearDirect": float("nan"),
                    "return1YearBenchmark": 1e9, "dailyAUM": -5, "navDate": "21-Dec-2026"}, 0)
    assert r[0] == "X Fund" and r[9][:3] == [None, None, None] and r[7] is None and r[4] == "2026-12-21"
    assert M.perf_row({"schemeName": ""}, 0) is None


def test_fund_keys_join_amfis_spellings():
    assert M.fund_key("Kotak Flexicap Fund") == M.fund_key("Kotak Flexi Cap Fund") == "kotakflexicap"
    assert M.fund_key("ICICI Prudential Large Cap Fund (erstwhile Bluechip Fund)") == M.fund_key("ICICI Prudential Large Cap Fund")
    assert M.fund_key("TATA ELSS - TAX SAVER FUND") == M.fund_key("Tata ELSS Tax Saver Fund")
    assert M.fund_key("HDFC Large & Mid Cap Fund") == M.fund_key("HDFC Large and Mid Cap Fund")
    assert M.slug("Parag Parikh Flexi Cap Fund") == "parag-parikh-flexi-cap-fund"


def test_funds_join_the_table_and_the_nav_file(sources):
    M.refresh()
    fs = M.funds()
    pp = fs["by_id"]["parag-parikh-flexi-cap-fund"]
    assert pp["amc"] == "PPFAS Mutual Fund" and pp["perf"][0] == "Parag Parikh Flexi Cap Fund"
    assert [(p["code"], p["plan"], p["option"]) for p in pp["plans"]] == [
        ("122639", "direct", "Growth"), ("153964", "direct", "Monthly IDCW Payout"), ("122640", "regular", "Growth"),
        ("153965", "regular", "Monthly IDCW Payout")]
    assert pp["plans"][0]["launch"] == "2013-05-13" and pp["plans"][0]["min"] == 1000
    # AMFI's table writes "Kotak Flexi Cap Fund" and the NAV file "Kotak Flexicap Fund": one fund
    kotak = fs["by_id"][fs["by_key"]["kotakflexicap"]]
    assert kotak["perf"] and kotak["plans"]
    # a plan whose last NAV is long gone (an FMP of 2021) is no fund page
    assert not any("Fixed Maturity" in f["name"] for f in fs["by_id"].values())
    assert M.find_by_isin("INF879O01308")["id"] == "parag-parikh-flexi-cap-fund"


def test_close_ended_scheme_without_a_table_row_is_left_out(sources, monkeypatch):
    nav = (FIX / "navall.txt").read_text().replace("03-Sep-2021", "22-Dec-2026")      # the FMP with a fresh NAV
    monkeypatch.setattr(N, "fetch_text", lambda url: nav)
    N.forget()
    M.refresh()
    assert not any("Fixed Maturity" in f["name"] for f in M.funds()["by_id"].values())


def test_view_returns_against_benchmark_and_category(sources):
    M.refresh()
    v = M.view("parag-parikh-flexi-cap-fund")
    assert v["sub"] == {"category": "Equity", "name": "Flexi Cap", "funds": 5}
    assert (v["benchmark"], v["aum_cr"], v["risk"], v["report"]) == ("Nifty 500 TRI", 160172.62, "Very High", "2026-12-21")
    one = v["returns"][0]
    assert one["period"] == "1y" and (one["regular"], one["direct"], one["benchmark"]) == (1.4845, 2.1098, 1.8888)
    # the category average is the plain average of the 5 Flexi Cap funds' 1-year direct returns in the table
    perf = answer("perf_rows.json")["1:3"]
    want = round(sum(r["return1YearDirect"] for r in perf) / len(perf), 2)
    assert one["cat_direct"] == want and one["cat_direct_n"] == 5
    assert one["vs_bench_direct"] == round(2.1098 - 1.8888, 2) and one["vs_cat_direct"] == round(2.1098 - want, 2)
    since = v["returns"][-1]
    assert since["period"] == "since" and since["regular"] is not None and "benchmark_direct" in since
    assert M.view("no-such-fund") is None
    text = json.dumps(v)
    assert not ADVICE.search(v["disclaimer"] + v["method"])
    assert "recommend" not in text.lower().replace("not a recommendation", "")


def test_ter_is_matched_by_name(sources, monkeypatch):
    monkeypatch.setattr(T, "ensure", lambda: {"parts": ["base", "total"], "s": {"Parag Parikh Flexi Cap Fund": ["2026-12-01", "c", "Open Ended", [1.2, 1.33], [0.5, 0.63]]}})
    monkeypatch.setattr(T, "match", lambda name: "Parag Parikh Flexi Cap Fund" if "Parag" in name else None)
    M.refresh()
    assert M.view("parag-parikh-flexi-cap-fund")["ter"] == {"regular": 1.33, "direct": 0.63, "date": "2026-12-01",
                                                          "matched": "Parag Parikh Flexi Cap Fund", "history": []}
    assert M.view("dsp-flexi-cap-fund")["ter"] is None


def test_search_by_category_and_words(sources):
    M.refresh()
    got = M.search(sub="Small Cap")
    assert [r["name"] for r in got["rows"]][:1] and all(r["sub"] == "Small Cap" for r in got["rows"]) and got["total"] == 4
    aums = [r["aum_cr"] for r in got["rows"]]
    assert aums == sorted(aums, reverse=True)                          # largest first
    assert {s["name"]: s["funds"] for s in got["subs"]} == {"Flexi Cap": 5, "Small Cap": 4}
    assert [r["id"] for r in M.search(q="parag flexi")["rows"]] == ["parag-parikh-flexi-cap-fund"]
    assert M.search(q="zzz")["rows"] == []


def test_the_funds_list_is_narrowed_sorted_and_paged_over_every_fund(sources):
    """Release 241: a house, a riskometer, a size and ahead or behind the benchmark; sorted by any figure, the funds without it last; a page at a time."""
    M.refresh()
    every = M.search()["rows"]
    assert len(every) == M.search()["total"] > 5
    house = every[0]["amc"]
    got = M.search(house=house)
    assert {r["amc"] for r in got["rows"]} == {house} and got["total"] == sum(r["amc"] == house for r in every)
    assert {h["name"]: h["funds"] for h in got["houses"]} == {r["amc"]: sum(x["amc"] == r["amc"] for x in every) for r in every if r["amc"]}   # every house stays on offer
    assert all(r["risk"] == "Very High" for r in M.search(risk="Very High")["rows"])
    sizes = [M.search(size=k)["total"] for k in M.SIZES]
    assert sum(sizes) == sum(r["aum_cr"] is not None for r in every)                                  # each fund with a size is in one band
    for y, (a, b) in M.YEARS.items():
        both = [r for r in every if r[a] is not None and r[b] is not None]
        ahead = M.search(against="ahead", years=y)
        assert {r["id"] for r in ahead["rows"]} == {r["id"] for r in both if r[a] > r[b]}
        assert M.search()["against"][y] == {"ahead": ahead["total"], "of": len(both)}
        vals = [M.ahead_by(r, y) for r in M.search(sort=f"d{y}")["rows"]]
        have = [v for v in vals if v is not None]
        assert have == sorted(have, reverse=True) and vals[:len(have)] == have                        # those without the figure come last
        assert [v for v in (M.ahead_by(r, y) for r in M.search(sort=f"d{y}", desc=False)["rows"]) if v is not None] == have[::-1]
    names = [r["name"] for r in M.search(sort="name")["rows"]]
    assert names == sorted(names, key=str.lower)
    paged = [r["id"] for o in range(0, len(every), 3) for r in M.search(limit=3, offset=o)["rows"]]
    assert paged == [r["id"] for r in every]
    assert M.search(sort="junk", size="junk", years="9", against="junk")["total"] == len(every)


def test_any_two_figures_narrow_the_funds_list(sources):
    """Release 241 ("Custom"): a size, a place against the benchmark and a return between any two figures, both counted; a fund without the figure is out."""
    M.refresh()
    every = M.search()["rows"]
    aums = sorted(r["aum_cr"] for r in every if r["aum_cr"] is not None)
    got = M.search(aum=(aums[1], aums[-2]))
    assert sorted(r["aum_cr"] for r in got["rows"]) == aums[1:-1]
    assert got["holds"]["aum"] == [aums[0], aums[-1]] == M.search()["holds"]["aum"]                   # what can be typed doesn't shrink with what was typed
    for y, (a, _) in M.YEARS.items():
        rets = sorted(r[a] for r in every if r[a] is not None)
        gaps = sorted(d for r in every if (d := M.ahead_by(r, y)) is not None)
        assert M.search()["holds"]["ret"][y] == ([rets[0], rets[-1]] if rets else None) and M.search()["holds"]["gap"][y] == ([gaps[0], gaps[-1]] if gaps else None)
        assert M.search(ret=(rets[1], None), years=y)["total"] == sum(v >= rets[1] for v in rets)
        assert M.search(gap=(None, gaps[0]), years=y)["total"] == sum(v <= gaps[0] for v in gaps) >= 1
    assert M.search(aum=(aums[-1] + 1, None))["rows"] == []


# ---------- monthly portfolios ----------
def test_links_on_each_houses_page():
    for src in FIRST:
        got = P.SOURCES[src]["links"]((FIX / f"{src}_page.html").read_text(), "")
        assert sorted(got) == ["2026-10-31", "2026-11-30"], src
    assert "debt-fortnightly" not in json.dumps(P._links_dsp((FIX / "dsp_page.html").read_text(), ""))


def test_dates_as_each_house_writes_them():
    assert P.date_in("Monthly Portfolio Statement as on November 30, 2026") == "2026-11-30"
    assert P.date_in("Portfolio as on 30-11-26") == "2026-11-30"
    assert P.date_in("Portfolio as on 30th November 2026") == "2026-11-30"
    assert P.date_in("Portfolio as at 31.10.2026") == "2026-10-31"
    assert P.date_in("Portfolio for November") is None


def test_reads_each_houses_workbook():
    tata = P.read_workbook((FIX / "tata_2026-11-30.xlsx").read_bytes(), "2026-11-30")
    assert sorted(s["title"] for s in tata["schemes"]) == ["TATA FLEXI CAP FUND", "TATA SMALL CAP FUND"]
    small = next(s for s in tata["schemes"] if s["title"] == "TATA SMALL CAP FUND")
    assert small["as_of"] == "2026-11-30" and small["rows"]["INE659A01023"] == [5015310.0, 4.31, 54629.26]       # % as written (percent)
    pp = P.read_workbook((FIX / "ppfas_2026-11-30.xlsx").read_bytes(), "2026-11-30")
    hdfc = pp["schemes"][0]["rows"]["INE040A01034"]
    assert pp["schemes"][0]["title"] == "Parag Parikh Flexi Cap Fund" and hdfc == [158729224.0, 8.59, 1387769.61]  # a fraction (0.0859) made %
    dsp = P.read_workbook((FIX / "dsp_2026-11-30.zip").read_bytes(), "2026-11-30", P.SOURCES["dsp"]["member"])
    flexi = next(s for s in dsp["schemes"] if s["title"] == "DSP Flexi Cap Fund")
    assert flexi["rows"]["INE040A01034"] == [14958000.0, 10.01, 130777.79]
    assert flexi["rows"]["INE468B01019"][1] == 0.0                     # "*" in place of a %: valued at nil, kept at 0%
    assert all(s["title"].startswith("DSP") for s in dsp["schemes"])   # the debt workbook in the zip isn't read


def test_a_sheet_that_doesnt_read_cleanly_is_not_used():
    head = [["X Equity Fund"], ["Portfolio as on 30-11-26"], ["Name", "ISIN", "Industry", "Quantity", "Market value (Rs. in Lakhs)", "% to NAV"]]
    good = [["A Ltd", "INE040A01034", "Banks", "100", "500", "5"], ["B Ltd", "INE090A01021", "Banks", "100", "200", "2"]]
    s = P.read_sheet(head + good)
    assert P.clean(s, 1.0, "2026-11-30") is None
    # a market value read from the wrong column: value over % no longer agrees across holdings
    bad = P.read_sheet(head + [["A Ltd", "INE040A01034", "Banks", "100", "500", "5"], ["B Ltd", "INE090A01021", "Banks", "100", "900", "2"]])
    assert P.clean(bad, 1.0, "2026-11-30") == "market values and % to net assets don't agree"
    assert P.clean(s, 1.0, "2026-10-31") == "dated 2026-11-30, not the month read"
    assert P.clean(P.read_sheet(head + [["A", "INE040A01034", "", "10", "", "120"]]), 1.0, "2026-11-30").startswith("holdings add up")
    unread = P.read_sheet(head + [["A Ltd", "INE040A01034", "Banks", "100", "500", "n/a"]])
    assert unread["why"].startswith("a holding (INE040A01034) has no readable %")
    assert P.read_sheet([["Notes"], ["nothing here"]])["why"].startswith("no line of column names")
    # a futures short leg, a debt ISIN and a foreign share are not holdings of listed Indian shares
    mixed = P.read_sheet(head + good + [["A Fut", "INE040A01034", "", "-50", "-250", "-2.5"], ["NCD", "INE040A07015", "AAA", "10", "100", "1"],
                                        ["Alphabet", "US02079K3059", "", "5", "100", "1"]])
    assert sorted(mixed["rows"]) == ["INE040A01034", "INE090A01021"] and mixed["rows"]["INE040A01034"][0] == 100


def test_scale_from_grand_total_else_largest_holding():
    assert P.scale_of([{"total": 1.0, "rows": {}}]) == 100.0
    assert P.scale_of([{"total": 100.0, "rows": {}}]) == 1.0
    assert P.scale_of([{"total": None, "rows": {"x": [1, 0.08, 1]}}]) == 100.0
    assert P.scale_of([{"total": None, "rows": {"x": [1, 8.5, 1]}}]) == 1.0
    assert P.scale_of([{"total": None, "rows": {}}]) is None


def test_a_sheet_cut_at_the_line_cap_is_not_used(monkeypatch):
    monkeypatch.setattr(P, "MAX_SHEET_ROWS", 5)
    rows = [["X Fund"], ["Portfolio as on 30-11-26"], ["Name", "ISIN", "Industry", "Quantity", "Mkt Val (Rs. Lacs)", "% to NAV"]] + \
        [[f"S{i}", "INE040A01034", "", "1", "1", "1"] for i in range(8)]
    import openpyxl                                           # writing a test workbook only; reading never needs it
    wb = openpyxl.Workbook()
    for r in rows:
        wb.active.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    got = P.read_workbook(buf.getvalue(), "2026-11-30")
    assert got["schemes"] == [] and got["skipped"] == [["X Fund", "more than 5 lines"]]


def test_refresh_stores_two_months_and_the_changes(sources):
    M.refresh()
    assert _of_first(P.refresh()) == {"dsp": 2, "tata": 2, "ppfas": 2}
    assert _of_first(P.refresh()) == {"dsp": 0, "tata": 0, "ppfas": 0}            # nothing new: only the pages are looked at again
    st = P.status()["sources"]
    assert st["dsp"]["months"] == ["2026-10-31", "2026-11-30"] and st["tata"]["schemes"]["2026-11-30"] == 2
    h = P.fund_holdings("paragparikhflexicap")
    assert (h["house"], h["month"], h["prev_month"]) == ("PPFAS", "2026-11-30", "2026-10-31")
    hdfc = next(r for r in h["rows"] if r["isin"] == "INE040A01034")
    assert hdfc["change"] == "same" and hdfc["qty_change"] == 0 and hdfc["pct"] == 8.59
    moved = [r for r in h["rows"] if r["change"] in ("added", "cut")]
    for r in moved:                                                     # a change is in shares, and says how many
        assert r["qty_change"] == round(r["qty"] - r["prev_qty"]) and (r["qty_change"] > 0) == (r["change"] == "added")
    assert h["counts"]["exited"] == len(h["exited"])
    assert sum(h["counts"].values()) == len(h["rows"]) + len(h["exited"])
    # each fund house's stored copy stays small (Railway's database): the trimmed months here are a few KB
    assert all(len(sources[P.KEY + s]) < 40_000 for s in FIRST)


def test_a_month_with_one_file_failing_keeps_the_others(sources, monkeypatch):
    M.refresh()
    real = fake_fetch
    monkeypatch.setattr(P, "fetch", lambda url: b"not a workbook" if "tatamutualfund.com/system" in url and "October" in url else real(url))
    assert P.refresh()["tata"] == 1
    st = P.status()["sources"]["tata"]
    assert st["months"] == ["2026-11-30"] and "2026-10-31" in st["error"]


def test_a_house_page_that_is_down(sources, monkeypatch):
    def down(url):
        raise OSError("refused")
    monkeypatch.setattr(P, "fetch", down)
    assert _of_first(P.refresh()) == {"dsp": 0, "tata": 0, "ppfas": 0}
    assert P.status()["sources"]["dsp"]["error"].startswith("OSError")


def test_change_words():
    assert P.change_of(100, 100, True) == "same" and P.change_of(150, 100, True) == "added" and P.change_of(50, 100, True) == "cut"
    assert P.change_of(100, None, True) == "new" and P.change_of(None, 100, True) == "exited" and P.change_of(100, None, False) == "no_prev"
    assert P.change_of(200, 100, True, ratio=2.0) == "same"           # a 1:1 bonus: the restated quantity is unchanged


def test_a_bonus_seen_in_every_fund_is_not_an_addition(sources):
    """When every fund holding a company shows the same ratio of quantities, it is a bonus or a split, not buying."""
    M.refresh()
    P.refresh()
    held = 0
    for src in FIRST:
        d = P._load(src)
        for k, s in d["months"]["2026-11-30"]["schemes"].items():
            prev = {x[0]: x[1] for x in (d["months"]["2026-10-31"]["schemes"].get(k) or {}).get("rows") or []}
            for r in s["rows"]:
                if r[0] == "INE040A01034" and prev.get(r[0]):
                    r[1] = prev[r[0]] * 2
                    held += 1
    with P._lock:
        P._mem["index"] = None
    assert held >= 3 and P.ratios()["INE040A"] == pytest.approx(2.0)
    h = P.fund_holdings("paragparikhflexicap")
    hdfc = next(r for r in h["rows"] if r["isin"] == "INE040A01034")
    assert hdfc["change"] == "same" and hdfc["restated"] is True and hdfc["qty_change"] == 0
    v = P.stock_view("INE040A01034")
    assert all(r["change"] == "same" and r["restated"] for r in v["rows"] if r["prev_qty"] and r["qty"])


def test_stock_view_and_coverage(sources):
    M.refresh()
    P.refresh()
    v = P.stock_view("INE002A01018")          # Reliance in the trimmed months
    assert v["coverage"]["houses"][0]["name"] == "DSP" and "DSP, Tata, PPFAS" in v["coverage"]["note"]
    picked = [r for r in v["rows"] if not r["by_rule"]]                    # funds211: index and arbitrage funds are counted apart
    assert v["held"] == sum(1 for r in picked if r["qty"]) and v["by_rule_held"] == sum(1 for r in v["rows"] if r["by_rule"] and r["qty"])
    for r in v["rows"]:
        assert r["change"] in ("new", "added", "cut", "exited", "same", "no_prev") and r["month"] == "2026-11-30"
        if r["change"] == "exited":
            assert r["qty"] is None and r["prev_qty"]
    assert sum(v["counts"].values()) == len(picked)


def test_disclosures_for_the_xray(sources):
    M.refresh()
    P.refresh()
    got = P.disclosures(["INF879O01027", "INF179K01UT0", ""], lambda isin: {"INE040A01034": "HDFCBANK"}.get(isin))
    assert list(got) == ["INF879O01027"]                                # HDFC Flexi Cap's house isn't read: no disclosure
    hs = got["INF879O01027"]["holdings"]
    assert hs[0] == {"key": "HDFCBANK", "name": "HDFC Bank Limited", "pct": 8.59} and got["INF879O01027"]["as_of"] == "2026-11-30"
    lines, counts = xray.look_through([{"key": "HDFCBANK", "name": "HDFC Bank", "value": 1000.0}],
                                      [{"key": "pp", "name": "PPFCF", "isin": "INF879O01027", "value": 10000.0, "equity": True}], got)
    assert counts == {"funds_looked_through": 1, "funds_single": 0}
    hdfc = next(x for x in lines if x["key"] == "HDFCBANK")
    assert hdfc["value"] == pytest.approx(1000 + 10000 * 0.0859)


# ---------- the routes ----------
@pytest.fixture
def w(monkeypatch):
    world = W.build(monkeypatch)
    monkeypatch.setattr(N, "fetch_text", lambda url: (FIX / "navall.txt").read_text())
    monkeypatch.setattr(N, "MIN_SCHEMES", 1)
    monkeypatch.setattr(M, "post_json", fake_post)
    monkeypatch.setattr(M, "fetch_text", lambda url: (FIX / "schemedata.csv").read_text())
    monkeypatch.setattr(P, "fetch", fake_fetch)
    for mod, k, v in ((M, "MIN_ROWS", 1), (M, "PAUSE", 0), (M, "BACKGROUND", False), (P, "PAUSE", 0), (P, "BACKGROUND", False)):
        monkeypatch.setattr(mod, k, v)
    monkeypatch.setattr(T, "ensure", lambda: {"s": {}, "parts": []})
    monkeypatch.setattr(R, "_isin_of", {"fn": ISINS.get, "symbol_of": {v: k for k, v in ISINS.items()}.get})
    N.forget(); M.forget(); P.forget()
    yield world
    world["close"]()
    N.forget(); M.forget(); P.forget()


@pytest.fixture
def paid(monkeypatch):
    for k, v in (("RAZORPAY_KEY_ID", "rzp_live_x"), ("RAZORPAY_KEY_SECRET", "s"), ("RAZORPAY_PLAN_BASIC", "plan_b"), ("RAZORPAY_PLAN_PRO", "plan_p")):
        monkeypatch.setattr(settings, k, v)


def test_funds_list_route(w):
    c = w["client"]
    assert c.get("/invest/funds").status_code == 401
    r = c.get("/invest/funds", params={"sub": "Flexi Cap"}, headers=headers("free-token"))
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 5 and body["report"] == "2026-12-21" and body["coverage"]["funds"] == 5
    assert {"r1y", "r3y", "r5y", "r1y_bm", "aum_cr", "benchmark"} <= body["rows"][0].keys()
    assert not ADVICE.search(json.dumps(body).replace("not a recommendation", ""))
    assert c.get("/invest/funds", params={"q": "x" * 81}, headers=headers("free-token")).status_code == 422


def test_fund_page_route_and_plan_gate(w, paid):
    c = w["client"]
    free = c.get("/invest/funds/parag-parikh-flexi-cap-fund", headers=headers("free-token")).json()
    assert free["full"] is False and free["plan_name"] == "Basic" and free["benchmark"] == "Nifty 500 TRI"
    h = free["holdings"]
    assert len(h["rows"]) == R.FREE_ROWS and h["total_rows"] > R.FREE_ROWS and h["counts"] is None and h["exited"] == []
    assert set(h["rows"][0]) == {"isin", "name", "industry", "pct", "symbol"} and h["rows"][0]["symbol"] == "HDFCBANK"
    full = c.get("/invest/funds/parag-parikh-flexi-cap-fund", headers=headers("basic-token")).json()
    assert full["full"] is True and len(full["holdings"]["rows"]) == full["holdings"]["total_rows"]
    assert {"change", "qty", "qty_change", "prev_pct"} <= full["holdings"]["rows"][0].keys()
    # a fund whose house isn't read: its facts, and no holdings
    hdfc = c.get("/invest/funds/hdfc-flexi-cap-fund", headers=headers("pro-token")).json()
    assert hdfc["holdings"] is None and hdfc["returns"] and "PPFAS" in hdfc["coverage"]["note"]
    assert c.get("/invest/funds/no-such-fund", headers=headers("pro-token")).status_code == 404
    assert c.get("/invest/funds/Bad_Id", headers=headers("pro-token")).status_code in (400, 404)


def test_the_funds_with_the_same_shares(w, paid):
    """The redesign, 88 (30 Dec 2026): of each company both funds hold, the smaller share of the two, added up."""
    c, url = w["client"], "/invest/funds/parag-parikh-flexi-cap-fund"
    mine = {r["isin"]: r["pct"] for r in c.get(url, headers=headers("basic-token")).json()["holdings"]["rows"]}
    got = c.get(f"{url}/same-shares", headers=headers("basic-token")).json()
    assert got["available"] and got["full"] and got["rows"] and got["companies"] == len(mine) and got["equity_pct"] == round(sum(mine.values()), 2)
    assert [r["in_common"] for r in got["rows"]] == sorted((r["in_common"] for r in got["rows"]), reverse=True)
    assert all(r["fund"] != "Parag Parikh Flexi Cap Fund" and 0 < r["companies"] <= r["its_companies"] for r in got["rows"])
    top = next(r for r in got["rows"] if r["id"])
    other = {r["isin"]: r["pct"] for r in c.get(f"/invest/funds/{top['id']}", headers=headers("basic-token")).json()["holdings"]["rows"]}
    both = set(mine) & set(other)
    assert top["companies"] == len(both) and top["its_companies"] == len(other)
    assert abs(top["in_common"] - sum(min(mine[i], other[i]) for i in both)) < 0.011
    free = c.get(f"{url}/same-shares", headers=headers("free-token")).json()
    assert free["full"] is False and len(free["rows"]) <= R.FREE_ROWS and free["total_rows"] == got["total_rows"]
    # a fund whose house isn't read, and one that isn't there
    assert c.get("/invest/funds/hdfc-flexi-cap-fund/same-shares", headers=headers("basic-token")).json()["available"] is False
    assert c.get("/invest/funds/no-such-fund/same-shares", headers=headers("basic-token")).status_code == 404


def test_fund_moves_route(w, paid):
    c = w["client"]
    r = c.get("/research/fund-moves/HDFCBANK", headers=headers("free-token")).json()
    assert r["available"] is True and r["full"] is False and len(r["rows"]) <= R.FREE_ROWS and r["total_rows"] >= len(r["rows"])
    assert r["counts"] and r["coverage"]["houses"]
    paid_r = c.get("/research/fund-moves/HDFCBANK", headers=headers("basic-token")).json()
    assert paid_r["full"] is True and len(paid_r["rows"]) == paid_r["total_rows"]
    pcts = [x["pct"] or 0 for x in paid_r["rows"]]
    assert pcts == sorted(pcts, reverse=True)                          # the largest stake first
    none = c.get("/research/fund-moves/ZZZZ", headers=headers("free-token")).json()
    assert none["available"] is False and none["rows"] == []
    assert c.get("/research/fund-moves/A;B", headers=headers("free-token")).status_code in (400, 404)


def test_admin_routes(w):
    c = w["client"]
    assert c.get("/admin/funds", headers=headers("pro-token")).status_code == 403
    r = c.post("/admin/funds/read", headers=headers("admin-token"))
    assert r.status_code == 200
    st = c.get("/admin/funds", headers=headers("admin-token")).json()
    assert st["schemes"]["funds_in_table"] == 9 and st["portfolios"]["sources"]["tata"]["months"] == ["2026-10-31", "2026-11-30"]
    jobs = c.get("/admin/jobs", headers=headers("admin-token")).json()
    row = next(j for j in jobs["jobs"] if j["id"] == "funds")
    assert row["run"] == [{"label": "Read now", "path": "/admin/funds/read"}]


def test_a_nav_file_in_the_old_layout_still_gives_plans_and_options(sources, monkeypatch):
    """Before late 2026 the file wrote "X Fund - Direct Plan - Growth" in one column: the fund, plan and option are read from it."""
    old = (Path(__file__).parent / "fixtures" / "mf" / "NAVAll.txt").read_text()
    monkeypatch.setattr(N, "fetch_text", lambda url: F.with_old_nav(old))
    N.forget()
    M.refresh()
    pp = M.funds()["by_id"]["parag-parikh-flexi-cap-fund"]
    assert [(p["code"], p["plan"], p["option"]) for p in pp["plans"]][:2] == [("122639", "direct", "Growth"), ("153964", "direct", "Monthly IDCW Payout")]


def test_a_house_read_before_amfis_lists_stores_nothing_and_is_read_again(sources, monkeypatch):
    """A portfolio read while no fund names are known (the NAV file not read yet, the performance table neither) keeps nothing,
    so the month is read again once they are in, never kept empty for good."""
    def down(url):
        raise OSError("down")
    monkeypatch.setattr(N, "fetch_text", down)
    N.forget()
    assert _of_first(P.refresh()) == {"dsp": 0, "tata": 0, "ppfas": 0}
    assert P.status()["sources"]["tata"]["months"] == [] and "no scheme matched" in P.status()["sources"]["tata"]["error"]
    monkeypatch.setattr(N, "fetch_text", lambda url: (FIX / "navall.txt").read_text())
    N.forget()
    M.refresh()
    assert _of_first(P.refresh()) == {"dsp": 2, "tata": 2, "ppfas": 2}


def test_a_month_listing_more_files_is_read_again(sources, monkeypatch):
    M.refresh()
    P.refresh()
    page = (FIX / "ppfas_page.html").read_text().replace("</ul>", '<li><a href="/downloads/portfolio-disclosure/2026/PPLF_PPFAS_Monthly_Portfolio_Report_November_30_2026.xlsx">Liquid</a></li></ul>')
    real = fake_fetch
    monkeypatch.setattr(P, "fetch", lambda url: page.encode() if url == P.SOURCES["ppfas"]["page"] else real(url))
    assert P.refresh()["ppfas"] == 1                                  # November again, now with two files; October stays
    assert P._load("ppfas")["months"]["2026-11-30"]["files"] == 2


def test_an_unknown_sub_category_lists_no_fund(sources):
    M.refresh()
    assert M.search(sub="No Such Category")["rows"] == []


def test_the_industry_bodys_misspelt_category_is_written_right(sources):
    """Live on 25 Dec 2026: "Conservative Hyrbid (18)" in the funds page's list; a link with either spelling opens it."""
    M.refresh()
    M._mem["perf"]["subs"][1] = ["Hybrid", "Conservative Hyrbid"]
    M._mem["funds"] = None
    got = M.search(sub="Conservative Hyrbid")
    assert got["total"] == 4 and all(r["sub"] == "Conservative Hybrid" for r in got["rows"]) and M.search(sub="conservative hybrid")["total"] == 4
    assert {"name": "Conservative Hybrid", "category": "Hybrid", "funds": 4} in got["subs"]


def test_a_fund_with_no_direct_plan_goes_by_its_one_plan():
    """26 Dec: every ETF had no return in the list, and its page opened on "No figure" (AMFI's table has its one plan under "regular")."""
    rets = [-1.5373, None, -1.4889, 7.274, None, 7.3428, 9.5632, None, 9.6316, 13.5673, None, 13.6709, 12.1, None, 12.2, None]
    perf = ["An ETF", "Nifty 50 TRI", "Very High", "Very High", "2026-12-23", 275.3, None, 229077.69, 0, rets]
    plan = {"code": "1", "plan": "regular", "option": "IDCW"}
    f = {"id": "an-etf", "name": "An ETF", "amc": "", "category": "", "plans": [plan], "perf": perf, "sub": None}
    r = M.row_view(f, {"subs": []})
    assert (r["r1y"], r["r3y"], r["r5y"], r["one_plan"]) == (-1.5373, 7.274, 9.5632, True)
    assert M.ahead_by(r, "5") == round(9.5632 - 9.6316, 4)
    # a fund with a direct plan too young for a figure is never given its regular plan's as if it were the direct one's
    young = {**f, "plans": [{**plan, "code": "2", "plan": "direct"}, plan]}
    assert M.row_view(young, {"subs": []})["r1y"] is None and not M.one_plan(young)
    assert not M.one_plan({**f, "perf": None}) and not M.one_plan({**f, "perf": [*perf[:9], [None] * M.RET_LEN]})
