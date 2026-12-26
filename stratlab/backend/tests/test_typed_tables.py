"""Release 242: a typed list or rate near its end is mailed to the owner, at most once in 14 days for each; the lists a public file has
are read by themselves and kept only when they look right."""
from datetime import date, datetime, timedelta, timezone

import pytest

from app import autofix, fixed_income as F, owner_rates, rules, stock_pages, tax_total, typed_tables as T, universes as U
from app.data import calendar, sessions
from tests import world as W


@pytest.fixture
def w(monkeypatch):
    built = W.build(monkeypatch)
    U.sp500_doc.cache_clear()
    yield built
    monkeypatch.undo()
    U.sp500_doc.cache_clear()
    stock_pages._forget_us_list()
    built["close"]()


def problem(id, day):
    return {c.id: c for c in T.checks(date.fromisoformat(day))}[f"table:{id}"].problem


def test_each_table_speaks_up_on_its_own_day_and_not_before(w, monkeypatch):
    monkeypatch.setattr(U, "sp500_doc", lambda: {"as_of": "2026-12-25", "rows": []})
    for id, quiet, loud, words in (
            ("sp500", "2027-04-04", "2027-04-05", "101 days old"),
            ("small-savings", "2027-01-10", "2027-01-11", "ended on 31 Dec 2026"),
            ("epf", "2027-05-31", "2027-06-01", "FY 2026-27's should be out"),
            ("tax-rules", "2027-02-14", "2027-02-15", "FY 2027-28's slabs and rates will be missing"),
            ("market-times", "2027-01-17", "2027-01-18", "from 8 Feb 2027"),
            ("groups", "2027-12-25", "2027-12-26", "last checked on 25 Dec 2026")):
        assert problem(id, quiet) is None, id
        assert words in problem(id, loud), id
    assert "are missing" in problem("tax-rules", "2027-04-01")
    monkeypatch.setattr(calendar, "all_coverage", lambda day: [{"market": "IN", "name": "India", "state": "warn", "known_until": None},
                                                              {"market": "JP", "name": "Japan", "state": "warn", "known_until": "2027-12-31"}])
    assert problem("holiday-package", "2027-11-20") == "holidays run out for Japan on 31 Dec 2027."      # India's list has its own check
    monkeypatch.setattr(rules, "REVIEWED", {a: "2027-04-02" for a in rules.AREAS})
    assert problem("rules-review", "2027-05-01") is None and "income tax" in problem("rules-review", "2027-07-05")


def test_a_table_put_right_goes_quiet(w, monkeypatch):
    owner_rates.reset()
    try:
        now = owner_rates.ITEMS["small_savings"]["now"]()
        owner_rates.use("small_savings", {**now, "year": 2027, "quarter": 1, "frb": ["2027-01-01", "2027-06-30"]})
        assert problem("small-savings", "2027-02-01") is None and F.SMALL_SAVINGS["to"] == "2027-03-31"
        owner_rates.use("epf", {"rate": 8.25, "fy": 2026})
        assert problem("epf", "2027-07-01") is None
    finally:
        owner_rates.reset()
    monkeypatch.setattr(tax_total, "LAST_FY", 2027)
    monkeypatch.setattr(sessions, "COMING", [])
    assert problem("tax-rules", "2027-03-01") is None and problem("market-times", "2027-02-08") is None


def test_one_mail_a_table_in_14_days_naming_what_to_do(w):
    sent, st, t0 = [], autofix._empty(), datetime(2027, 2, 15, 4, 0, tzinfo=timezone.utc)
    for d in range(20):
        now = t0 + timedelta(days=d)
        checks = [c for c in T.checks(now.date()) if c.id == "table:tax-rules"]
        autofix.sweep(checks, now, st, send=lambda s, t: sent.append((d, s, t)) or True)
    assert [d for d, _, _ in sent] == [0, 14] and "Tax rules" in sent[0][1] and "Finance Act" in sent[0][2]
    assert all(c.owner_only and c.remind == 14 and c.action for c in T.checks(date(2027, 1, 20)))
    from app import main  # noqa: F401
    assert T.checks in autofix._sources


# ---------- the S&P 500 list ----------
def csv_of(rows):
    return "Symbol,Security,GICS Sector,GICS Sub-Industry,Headquarters Location,Date added,CIK,Founded,Exchange\n" + "\n".join(
        f'{s.replace("-", ".")},"{n}",{sec},x,"A, B",2020-01-01,{cik},1900,NYSE' for s, n, sec, cik in rows)


def test_the_sp500_list_is_read_weekly_and_kept_when_it_looks_right(w):
    doc = U.sp500_doc()
    rows, as_of = [list(r) for r in doc["rows"]], date.fromisoformat(doc["as_of"])
    asked = []

    def fetch(url, new=None):
        asked.append(url)
        return csv_of(new or rows)
    assert U.refresh_sp500(fetch, as_of + timedelta(days=6))["read"] is False and not asked
    gone, day = rows[7], as_of + timedelta(days=7)
    changed = [[s, n.upper() if s == "AAPL" else n, sec, cik] for s, n, sec, cik in rows if s != gone[0]] + [["ZZZQ", "New Company", "Energy", 99]]
    assert U.refresh_sp500(lambda u: fetch(u, changed), day) == {"read": True, "in": ["ZZZQ"], "out": [gone[0]]}
    now = U.sp500_doc()
    assert now["as_of"] == day.isoformat() and "ZZZQ" in U.sp500_symbols() and "BRK-B" in U.sp500_symbols() and gone[0] not in U.sp500_names()
    assert U.sp500_names()["AAPL"] == {r[0]: r[1] for r in rows}["AAPL"]                      # a company already listed keeps its name
    assert stock_pages._sp500_sectors()["ZZZQ"] == "Energy"
    U.sp500_doc.cache_clear()                                                                # a restart
    assert U.sp500_doc()["as_of"] == day.isoformat()


@pytest.mark.parametrize("bad", ["", "<html>404</html>", "half", "sector", "moved", "twice"])
def test_a_list_that_looks_wrong_is_never_used(w, bad):
    doc = U.sp500_doc()
    rows = [list(r) for r in doc["rows"]]
    text = {"half": lambda: csv_of(rows[:250]), "sector": lambda: csv_of([[*r[:2], "Sport", r[3]] if i == 3 else r for i, r in enumerate(rows)]),
            "moved": lambda: csv_of([[f"Q{chr(65 + i // 26)}{chr(65 + i % 26)}X", *r[1:]] if i < 40 else r for i, r in enumerate(rows)]),
            "twice": lambda: csv_of(rows + [rows[0]])}.get(bad, lambda: bad)()
    with pytest.raises(ValueError, match="wasn't used"):
        U.refresh_sp500(lambda u: text, date.fromisoformat(doc["as_of"]) + timedelta(days=30))
    assert U.sp500_doc() == doc


# ---------- the most traded F&O stocks ----------
def test_the_liquid_fno_group_follows_the_exchanges_open_interest_monthly(w):
    group = lambda: next(p for p in U.presets("IN") if p["id"] == "fno_liquid")  # noqa: E731
    assert "as_of" not in group() and len(group()["symbols"]) == 25
    rows = [{"symbol": f"S{i:03}", "oi": 1000 * i, "px": 10.0} for i in range(1, 201)] + [{"symbol": "NOPX", "oi": 10 ** 9, "px": None}]
    assert not U.refresh_liquid(rows[:60], date(2026, 12, 25))                               # half a file
    assert U.refresh_liquid(rows, date(2026, 12, 25))
    assert group()["symbols"][0] == "S200" and group()["count"] == 25 and group()["as_of"] == "25 Dec 2026"
    assert not U.refresh_liquid(rows, date(2027, 1, 20)) and U.refresh_liquid(rows, date(2027, 1, 22))


def test_every_hand_picked_group_of_companies_says_its_date(w):
    for market in ("US", "UK", "EU", "JP"):
        assert all(p.get("as_of") for p in U.presets(market)), market
