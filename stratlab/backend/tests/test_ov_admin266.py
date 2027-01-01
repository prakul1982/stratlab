"""Release 266 (the owner, 1 Jan: "I don't know why I'm seeing 6 issues … in admin"): nine lines under Needs your attention, one of them the owner's. What each was."""
import json
from datetime import date, datetime, timezone
from types import SimpleNamespace as NS

import httpx
import pytest

import app.main  # noqa: F401  (the modules in the order the server loads them)
from app import autofix, db, engine_nightly as N, engine_watch as W, market_events as M, mf_portfolio as P, rules, rules_watch as R, typed_tables as T

BAD = {"counts": {"P0": 1}, "passed": False, "findings": [{"code": "Z9", "severity": "P0", "subject": "web:x", "message": "no"}]}


@pytest.fixture
def kept(monkeypatch):
    d: dict = {}
    monkeypatch.setattr(db, "get_setting", lambda k: d.get(k))
    monkeypatch.setattr(db, "update_setting", lambda k, fn: d.__setitem__(k, fn(d.get(k))))
    monkeypatch.setattr(db, "set_setting", lambda k, v: d.__setitem__(k, v))
    W._said.clear()
    W._open.update(at=0.0, d=None)
    return d


def test_a_deck_is_counted_once_whatever_is_open_on_it(kept):
    """"49 subjects" were 27 decks: a deck's page, PDF and guide each had a line of their own."""
    for part in ("build", "web, a line left out", "analysis, a line left out"):
        W.graded("theme", "IN", "fmcg", "FMCG", BAD, part=part)
    W.graded("company", "US", "LHX", "L3Harris", BAD)
    W.missing("theme", "IN", "utility", "Utilities", "no version passes since 2026-12-28: each has a fault", part="served")
    c = W.checks()[0]
    assert c.problem.startswith("3 decks: Utilities (IN), which can't be opened yet, ") and c.problem.count("FMCG") == 1
    assert c.ours and not c.mail


def test_a_kept_page_made_under_older_rules_is_no_problem_of_a_deck(kept):
    W.graded("theme", "IN", "cement", "Cement", BAD, part="kept page")
    assert W.checks()[0].problem is None and W.rows() == []


def test_the_nights_clean_look_closes_what_stood_open_on_it(kept, monkeypatch):
    """A line left out of a PDF stood for 14 days unless someone downloaded that very PDF again."""
    for part in ("company, a line left out", "company_web, a line left out", "web page, a page left out"):
        W.graded("company", "US", "PANW", "Palo Alto", BAD, part=part)
    W.graded("company", "US", "PANWX", "Another", BAD, part="company, a line left out")
    monkeypatch.setattr(N, "_company", lambda x, store: ([], []))
    N.look({"kind": "company", "region": "US", "id": "PANW", "name": "Palo Alto"}, None)
    assert [x["id"] for x in W.rows()] == ["PANWX"]
    # a theme's look does not draw its web page: that line waits for the page's own next build
    for part in ("web page, a page left out", "analysis, a line left out"):
        W.graded("theme", "US", "software", "Software", BAD, part=part)
    monkeypatch.setattr(N, "_theme", lambda x, store: ([], []))
    N.look({"kind": "theme", "region": "US", "id": "software", "name": "Software"}, None)
    assert [x["part"] for x in W.rows() if x["id"] == "software"] == ["web page, a page left out"]


def test_the_listed_decks_are_looked_at_first_and_never_take_every_place():
    rows = [{"kind": "theme", "region": r, "id": f"t{i}"} for i, r in enumerate(["IN", "US"] * 6)]
    seen = {f"theme:{x['region']}:{x['id']}": "2026-12-31" for x in rows[:6]}
    listed = frozenset(f"theme:{x['region']}:{x['id']}" for x in rows[:6])
    got = [x["id"] for x in N.sample(rows, seen, "theme", 6, listed)]
    assert len(got) == len(set(got)) == 6 and sum(i in {x["id"] for x in rows[:6]} for i in got) == 3
    assert N.sample(rows, seen, "theme", 6) == N.sample(rows, seen, "theme", 6, frozenset())


def test_what_is_ours_says_so_in_admins_list():
    now = datetime(2027, 1, 1, 6, tzinfo=timezone.utc)
    st = {"open": {}, "history": [], "mail": {}, "mailed": {}}
    autofix.sweep([autofix.Check(id="a", name="A", problem="x", owner_only=True, ours=True, mail=False), autofix.Check(id="b", name="B", problem="y", owner_only=True, mail=False)], now, st)
    assert {e["id"]: e["ours"] for e in autofix.status(st)["escalated"]} == {"a": True, "b": False}
    assert all(c.ours for c in T.checks(date(2027, 1, 1)))


def test_a_year_with_no_release_yet_is_no_failure():
    """1 Jan 2027: the ministry answers 204 with nothing in it for 2027, read as "sent something that isn't data"."""
    web = M.Web.__new__(M.Web) if hasattr(M, "Web") else next(c for c in vars(M).values() if isinstance(c, type) and hasattr(c, "pdf_text")).__new__(
        next(c for c in vars(M).values() if isinstance(c, type) and hasattr(c, "pdf_text")))
    web._send = lambda *a, **k: httpx.Response(204)
    assert web.json("https://x", body={"year": 2027}) is None and M.read_mospi_releases(None) == []
    web._send = lambda *a, **k: httpx.Response(200, text="<html>")
    with pytest.raises(Exception):
        web.json("https://x")


def test_a_house_that_turns_programs_away_is_asked_weekly_and_is_no_failed_job(kept, monkeypatch):
    asked = []

    def no(cfg):
        asked.append(1)
        raise httpx.HTTPStatusError("403", request=httpx.Request("GET", "https://x"), response=httpx.Response(403))
    monkeypatch.setattr(P, "listing_of", no)
    monkeypatch.setitem(P._mem, "status", None)
    P.refresh_source("invesco")
    h = P.status()["sources"]["invesco"]
    assert h["refused"] and "doesn't let programs" in h["error"] and "HTTPStatusError" not in h["error"]
    P.refresh_source("invesco")
    assert len(asked) == 1
    P.refresh_source("invesco", force=True)
    assert len(asked) == 2
    monkeypatch.setitem(P._mem, "status", None)


def test_a_circular_the_code_already_carries_waits_for_nobody():
    done = {"why": "new circular", "items": [{"id": "1", "no": "NSE/FAOP/78316"}]}
    assert R._not_done(done) is None and R._not_done(None) is None
    assert [c["id"] for c in R._not_done({**done, "items": done["items"] + [{"id": "2", "no": "NSE/FAOP/99999"}]})["items"]] == ["2"]


def test_the_half_years_lot_sizes_ask_for_no_review_and_an_old_check_still_does():
    day = date(2027, 7, 2)
    due = {a["area"]: a for a in rules.review_status(day, {a: "2027-06-20" for a in rules.AREAS})}
    assert not due["market_rules"]["due"]
    assert all(a["due"] for a in rules.review_status(day, {a: "2027-01-01" for a in rules.AREAS}))
