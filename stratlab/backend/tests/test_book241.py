"""Release 241: everything a fund house's monthly file gives about a scheme, beside its listed shares (app/mf_book.py). The sheets are made
up (tests/fake_book241.py), but for the listed shares' own lines, which are the trimmed real copy's."""
import json

import pytest

from app import db, mf_book as B, mf_portfolio as P, mf_schemes as M, money_mf_nav as N, money_mf_ter as T
from tests import fake_book241 as F, fake_mf207 as O
from tests.fake_db import headers
from tests.test_mf207 import FIX, paid, w  # noqa: F401

NOV, OCT, FUND = "2026-11-30", "2026-10-31", "paragparikhflexicap"


def rows_of(day=NOV):
    return P.workbook_sheets(F.ppfas(day))[0][1]


def book_of(rows, scale=100.0, as_of=NOV):
    return B.finish(B.read_book(rows, P._header(rows)[0], as_of), scale)


def test_every_line_in_its_group_and_the_shares_as_before():
    got, was = P.read_workbook(F.ppfas(NOV), NOV), P.read_workbook((O.FIX / "ppfas_2026-11-30.xlsx").read_bytes(), NOV)
    assert got["schemes"] == was["schemes"] and got["skipped"] == was["skipped"]          # the listed shares: nothing about them moved
    title, b = got["books"][0]
    assert title == "Parag Parikh Flexi Cap Fund" and b["whole"] and not b["off"] and not b["deriv_in"]
    assert [g for g, _ in B.GROUPS if g in b["groups"]] == ["equity", "foreign", "trust", "units", "bond", "govt", "money", "metal", "deriv", "cash"]
    assert b["groups"]["equity"][0] == round(sum(h[1] for h in got["schemes"][0]["rows"].values()), 2)
    assert sum(v[0] for g, v in b["groups"].items() if g != "deriv") == pytest.approx(100, abs=0.05)
    assert b["lines"]["bond"][0] == ["7.35% Exim Bank (27/07/2028)", "INE514E08GE8", "CRISIL AAA", 1000.0, 4.12, 665635.79, 8.23, None, "2028-07-27"]
    assert b["lines"]["bond"][1][8] is None                                              # a name with only a year gives no maturity day
    assert b["lines"]["govt"][0][8] == "2065-04-15" and b["lines"]["foreign"][0][2] == "Computer Software"
    assert b["lines"]["deriv"][0][3:5] == [-120000.0, -0.61]


def test_what_is_printed_under_the_portfolio():
    b = book_of(rows_of())
    facts = {f[0]: f[2:] for f in b["facts"]}
    assert facts["turnover_ex"] == ["n", 19.94, ""] and facts["maturity"] == ["time", 2.4, "years"] and facts["ytm"] == ["pct", 7.31, ""]
    assert facts["deriv_exposure"] == ["lakh", -98552.87, ""] and facts["idcw"] == ["nil", None, ""] and facts["illiquid"] == ["nil", None, ""]
    assert b["navs"] == [["Direct Plan - Growth", 89.2332, 97.7858, None], ["Regular Plan - Growth", 81.227, 88.9662, None]]
    assert b["positions"] == [["Hedging", "Maruti Suzuki India Limited", "", "Short", 16250.5, 15980.0, 4120.5]]


@pytest.mark.parametrize("line,want", [
    ("Portfolio Turnover Ratio: 1.35 TIMES", ["turnover", "Portfolio turnover", "n", 1.35, "times"]),
    ("PORTFOLIO TURNOVER RATIO is 0.36 times", ["turnover", "Portfolio turnover", "n", 0.36, "times"]),
    ("AVERAGE MATURITY : 0.53 YEARS", ["maturity", "Average maturity", "time", 0.53, "years"]),
    ("Total investments in foreign securities: Rs. 1,250.50 Crores", ["foreign_total", "Invested in foreign securities", "lakh", 125050.0, ""]),
    ("Portfolio Turnover Ratio is the lower of the purchases or sales of the last 12 months over the average assets", None),
    ("AVERAGE MATURITY : 0 YEARS", None),
    ("The scheme's exposure in derivative instruments is explained in the note", None)])
def test_a_fact_is_taken_only_with_its_value_beside_it(line, want):
    assert B.facts_of([["", line]]) == ([want] if want else [])


def test_isin_structure_says_the_group():
    g = lambda isin, name="X", qty=1.0, heading=None, **k: B.group_of(isin, name, qty, heading, **k)     # noqa: E731
    assert g("INE040A01034") == "equity" and g("INE040A01034", unlisted=True) == "unlisted" and g("INE040A01034", qty=-5) == "deriv"
    assert (g("INE514E08GE8"), g("INE814H07190"), g("INE476A16F78"), g("INE242A14ZC6")) == ("bond", "bond", "money", "money")
    assert (g("INE0NR623014"), g("INE041025011"), g("INF879O01068")) == ("trust", "trust", "units")
    assert g("IN002025Z419", "364 Days Tbill") == "money" and g("IN0020250018", "6.90% GOI") == "govt" and g("IN1020230620") == "govt"
    assert g("US02079K3059", "Alphabet Inc A") == "foreign" and g("US9229083632", "Vanguard S&P 500 ETF") == "units"
    assert not B.is_isin("IRSSWAP07877") and B.group_of("IRSSWAP07877", "IRS - SW2024", 1.0, "deriv") == "deriv"      # a house's own code isn't an ISIN
    assert g("", "GOLD (1 KG) COMMODITY", -10, "metal") == "deriv" and g("", "GOLD (1 KG) COMMODITY", 10, "metal") == "metal"
    assert g("", "TREPS / Reverse Repo", None, "bond") == "money" and g("", "Net Receivables", None, "money") == "cash"


def _set(rows, name, col, v):
    return [[*r[:col], v, *r[col + 1:]] if len(r) > col and r[1] == name else list(r) for r in rows]


def test_a_group_that_doesnt_add_up_shows_nothing_and_says_so():
    # one bond's value misread: the whole no longer comes to the grand total, and that block no longer to its own; every other block still does
    b = book_of(_set(rows_of(), "7.35% Exim Bank (27/07/2028)", 5, "865635.79"))
    assert not b["whole"] and b["off"]["bond"] == "its lines don't add up to the total printed under them"
    assert "bond" not in b["groups"] and "bond" not in b["lines"]
    assert {"equity", "foreign", "trust", "govt", "money"} <= set(b["groups"]) and b["lines"]["govt"]
    # a % that doesn't go with its market value
    b = book_of(_set(rows_of(), "Embassy Office Parks REIT", 6, "0.0417"))
    assert b["whole"] and b["off"] == {"trust": "market values and % to net assets don't agree"}
    # a sheet with no grand total gives no book at all, and its shares are read as before
    assert B.read_book([r for r in rows_of() if r[1:2] != ["GRAND TOTAL"]], 2, NOV)["why"]


@pytest.fixture
def sources(monkeypatch):
    store: dict[str, str] = {}
    monkeypatch.setattr(db, "get_setting", lambda k: store.get(k))
    monkeypatch.setattr(db, "set_setting", lambda k, v: store.__setitem__(k, v))
    monkeypatch.setattr(db, "get_settings", lambda ks: {k: store[k] for k in ks if k in store})
    monkeypatch.setattr(N, "fetch_text", lambda url: (FIX / "navall.txt").read_text())
    monkeypatch.setattr(N, "MIN_SCHEMES", 1)
    monkeypatch.setattr(M, "post_json", O.post)
    monkeypatch.setattr(M, "fetch_text", lambda url: O.master())
    monkeypatch.setattr(P, "fetch", F.fetch)
    for mod, k, v in ((M, "MIN_ROWS", 1), (M, "PAUSE", 0), (M, "BACKGROUND", False), (P, "PAUSE", 0), (P, "BACKGROUND", False)):
        monkeypatch.setattr(mod, k, v)
    monkeypatch.setattr(T, "ensure", lambda: {"s": {}, "parts": []})
    N.forget(); M.forget(); P.forget()
    yield store
    N.forget(); M.forget(); P.forget()


def test_stored_apart_and_shown_beside_the_month_before(sources):
    M.refresh()
    assert P.refresh_source("ppfas") == 2
    key = f"{P.BOOK_KEY}ppfas:{FUND}"
    assert sorted(json.loads(sources[key])) == [OCT, NOV] and '"lines"' not in sources[P.KEY + "ppfas"]
    b = P.fund_book(FUND)
    assert (b["month"], b["prev_month"], b["months"]) == (NOV, OCT, [OCT, NOV]) and b["url"].endswith(".xlsx")
    by = {x["name"]: x for x in b["lines"]}
    assert by["6.90% GOI 15042065"]["qty"] == 2 * by["6.90% GOI 15042065"]["prev_qty"]
    assert by["REC Limited (20/01/2027)"]["is_new"] and not by["Canara Bank (18/12/2026)"]["is_new"]
    assert next(g for g in b["groups"] if g["key"] == "money")["prev_pct"] == 8.27
    first = P.fund_book(FUND, OCT)
    assert first["prev_month"] is None and not any(x["is_new"] or x["prev_qty"] for x in first["lines"])
    assert P.fund_book("no such fund") is None and P.months_with(FUND, b) == [NOV, OCT]


def test_a_month_stored_before_is_filled_in_and_its_shares_never_touched(sources):
    M.refresh()
    P.refresh_source("ppfas")
    before = json.loads(sources[P.KEY + "ppfas"])
    for m in before["months"].values():                       # as Release 240 stored it, with a figure of its own to prove nothing is re-read
        m.pop("book"), m.pop("book_tries")
        m["schemes"][FUND]["rows"][0][1] = 123.0
    old = json.dumps(before)
    sources.clear()
    sources[P.KEY + "ppfas"] = old
    P.forget(); M.refresh()
    assert P.refresh_source("ppfas") == 0                     # no month of shares read
    after = json.loads(sources[P.KEY + "ppfas"])
    assert {m: x["schemes"] for m, x in after["months"].items()} == {m: x["schemes"] for m, x in before["months"].items()}
    assert after["names"] == before["names"] and P.fund_book(FUND)["lines"]


def test_a_file_that_wont_open_is_tried_three_times(sources, monkeypatch):
    M.refresh()
    P.refresh_source("ppfas")
    for m in P._load("ppfas")["months"].values():
        m["book"] = 0
    asked = []

    def down(url, payload=None):
        if url.endswith(".xlsx"):
            asked.append(url)
            raise OSError("down")
        return F.fetch(url, payload)
    monkeypatch.setattr(P, "fetch", down)
    for _ in range(5):
        P.refresh_source("ppfas")
    assert len(asked) == 2 * P.BOOK_TRIES and P.fund_holdings(FUND)["rows"]


def test_the_page_gives_everyone_the_split_and_paid_plans_the_lines(w, paid, monkeypatch):  # noqa: F811
    monkeypatch.setattr(P, "fetch", F.fetch)
    c, url = w["client"], "/invest/funds/parag-parikh-flexi-cap-fund"
    c.get(url, headers=headers("free-token"))
    free = c.get(url, headers=headers("free-token")).json()
    assert free["book"]["lines"] == [] and free["book"]["positions"] == [] and free["book"]["total_lines"] == 16
    assert len(free["book"]["groups"]) == 10 and free["book"]["facts"] and free["months"] == [NOV, OCT]
    pro = c.get(url, params={"month": OCT}, headers=headers("pro-token")).json()
    assert pro["holdings"]["month"] == pro["book"]["month"] == OCT and len(pro["book"]["lines"]) == 15 and pro["holdings"]["prev_month"] is None
    assert c.get(url, params={"month": "2020-01-31"}, headers=headers("pro-token")).json()["book"]["month"] == NOV
    assert c.get(url, params={"month": "x"}, headers=headers("pro-token")).status_code == 400
    assert c.get("/invest/funds/hdfc-flexi-cap-fund", headers=headers("pro-token")).json()["book"] is None
