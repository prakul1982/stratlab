import json
import re
from datetime import datetime, timezone

import pytest
import time_machine
from fastapi.testclient import TestClient

from app import db, main
from app.config import settings
from app.intel import ai as A
from app.intel import routes
from app.intel.company import Research
from app.intel.finnhub import Finnhub
from app.intel.net import RateLimit
from app.intel.news import GoogleNews, Wikipedia
from app.intel.screener import Screener
from app.intel.yahoo import Yahoo
from app import suggest
from app.kite_service import KiteService
from tests.fake_intel import fake_finnhub, fake_news, fake_screener, fake_wiki
from tests.fake_yahoo import fake_yahoo

COMPANY_AI = {"summary": "Makes the chips that train AI models.", "scores": {"moat": 90, "growth": 95, "value": 30, "momentum": 80, "health": 85},
              "composite": 78, "valuation": "rich", "valuation_note": "Priced for growth.", "bull": ["Demand", "Software moat"],
              "bear": ["Customer concentration"], "segments": [{"label": "Data centre", "share": 88}, {"label": "Gaming", "share": "9"}],
              "position": "Sells the shovels.", "watch": ["Next earnings"],
              "ideas": [{"title": "Trend rider", "text": "Buy NVDA when the 20-day EMA crosses above the 50-day EMA, 6% stop loss", "why": "Strong trends"},
                        {"title": "", "text": "  "}, "not a dict"]}
SECTOR_AI = {"sector": "AI data centers", "summary": "Power is the bottleneck.", "clusters": [{"name": "Chips", "companies": [{"name": "Nvidia", "ticker": "nvda"}]}],
             "screen": [{"name": "Vertiv", "ticker": "VRT", "composite": 70}, {"name": "Nvidia", "ticker": "NVDA", "composite": 90}],
             "value_chain": [{"layer": "Chips", "description": "Makes the chips.", "companies": [{"name": "Nvidia", "ticker": "NVDA"}, {"name": "Vertiv", "ticker": "VRT"}]}],
             "tailwinds": ["Capex"], "risks": ["Rates"], "etfs": [{"ticker": "SMH", "name": "Semis"}]}
# each company's own description, as theme_routes would read it, and the AI's answers to the placement and claim checks
DESCRIPTIONS = {"NVDA": "Nvidia designs the chips that train AI models in data centers.", "VRT": "Vertiv makes the chips cooling and power systems for data centers."}
PULSE_AI = {"tone": "Calm.", "hot": [{"name": "Reliance", "ticker": "RELIANCE", "why": "Jio"}],
            "flows": [{"title": "Selling at the close", "detail": "Selling", "direction": "outflow"}, {"title": "x", "detail": "y", "direction": "weird"}],
            "themes": [{"theme": "Capex", "detail": "Rails", "example": "RVNL"}]}
COMPARE_AI = {"verdict": "NVDA and AAPL are both US-listed.", "winner": "nvda", "differences": ["Margins"], "a": {"composite": 80, "valuation": "RICH"},
              "b": {"composite": 60, "valuation": "fair"}}

US_LIST = [{"symbol": "NVDA", "name": "NVIDIA CORP"}, {"symbol": "VRT", "name": "Vertiv Holdings Co"},
           {"symbol": "AAPL", "name": "Apple Inc."}, {"symbol": "MSFT", "name": "MICROSOFT CORP"}]


@pytest.fixture
def api(monkeypatch, request):
    """The app's clock and the fake market's clock both stand at Monday 5 October 2026, 10:30 IST (India open): the market
    mood is only written from levels of the session that is open, so a run that crossed the open (the fake market still
    at 09:14, the app at 09:16) got "stale" levels and no read."""
    from tests import fake_prices
    day = datetime(2026, 10, 5, 5, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(fake_prices, "FROZEN", day)
    clock = time_machine.travel(day)
    clock.start()
    request.addfinalizer(clock.stop)            # stopped even when the set-up below fails (a travel left running moves every later test's clock)
    monkeypatch.setattr(settings, "FINNHUB_API_KEY", "k")
    monkeypatch.setattr(settings, "RESEARCH_AI_PER_DAY", 3)
    hub = Research(KiteService(), finnhub=Finnhub(transport=fake_finnhub()), yahoo=Yahoo(transport=fake_yahoo()),
                   screener=Screener(transport=fake_screener()), news=GoogleNews(transport=fake_news()),
                   wiki=Wikipedia(transport=fake_wiki()))
    # the sources' pacing, off for the test: three company reads in a row emptied the fake company source's bucket and,
    # with a request's 1 s wait, MSFT's read was "busy" (503) on some runs and not others
    for src in (hub.finnhub, hub.yahoo, hub.screener, hub.news, hub.wiki):
        if hasattr(src, "limit"):
            monkeypatch.setattr(src, "limit", RateLimit(10**7, 10**6))
    # its own list of US companies: the app's list is whatever other tests loaded (the SEC list or the stored pages)
    own = suggest.Suggester({"US": lambda: suggest.us_rows(US_LIST), "IN": lambda: []}, {"US": dict, "IN": dict})
    hub.local_search = lambda q, region: own.search_ranked(q, region, 10)
    routes.setup(hub, None, None)
    # the watchlist's "is it a listed company" check answers from this test's own lists, not from whatever list of
    # companies the app kept from an earlier test file (PR 326 CI: after test_mw1_watch, NVDA was "unknown" and the
    # round trip was refused); the refusal itself is tested in test_review_dd1 and test_mw1_watch
    monkeypatch.setattr(routes, "known_symbol", lambda region, sym: True if own.find(sym, region) or region == "IN" else None)
    A._cache.clear()
    calls, usage, settings_store = [], [], {}

    def fake_complete(system, text, **kw):
        calls.append(system)
        if "mapping a sector" in system:
            return json.dumps(SECTOR_AI)
        if "where listed companies belong" in system:
            body = json.loads(text.split("CHECKS:\n", 1)[1])
            return json.dumps({"checks": [{"id": f"{g}|{c['symbol']}", "does": True, "quote": " ".join(c["description"].split()[:6])}
                                          for c in body["companies"] for g in c["check_groups"]]})
        if "still current" in system:
            return json.dumps({"claims": []})
        if "market read" in system:
            return json.dumps(PULSE_AI)
        if "comparing two" in system:
            return json.dumps(COMPARE_AI)
        return json.dumps(COMPANY_AI)
    monkeypatch.setattr(A, "complete", fake_complete)
    from app.intel import theme_check, theme_routes
    monkeypatch.setattr(theme_routes, "evidence_reader", lambda region, names: lambda syms: ({s: {"about": DESCRIPTIONS[s], "industry": ""} for s in syms if s in DESCRIPTIONS}, set()))
    monkeypatch.setattr(theme_routes, "_headlines", lambda region: lambda q: [])
    theme_routes.VERDICTS.clear()
    monkeypatch.setattr(db, "count_usage", lambda u, kind, since: sum(1 for k in usage if k == kind))
    monkeypatch.setattr(db, "add_usage", lambda u, kind: usage.append(kind))
    monkeypatch.setattr(db, "get_setting", lambda k: settings_store.get(k))
    monkeypatch.setattr(db, "set_setting", lambda k, v: settings_store.__setitem__(k, v))
    main.app.dependency_overrides[main.current_profile] = lambda: {"id": "u1", "_plan": "free", "plan": "free"}
    c = TestClient(main.app)
    c.calls, c.usage = calls, usage
    yield c
    main.app.dependency_overrides.clear()


def test_company_and_chart_and_quotes(api):
    c = api.get("/research/company/us/nvda").json()
    assert c["name"] == "NVIDIA Corp" and c["instrument_id"] == "US:NVDA"
    india = api.get("/research/company/IN/RELIANCE").json()
    assert india["metrics"][0]["title"] == "Valuation"
    assert len(api.get("/research/chart/US/AAPL?range=1m").json()["candles"]) > 15
    assert api.get("/research/quotes?region=US&symbols=NVDA,AMD").json()["NVDA"]["price"] > 0
    assert api.get("/research/search?q=reliance&region=IN").json()[0]["symbol"] == "RELIANCE"


def test_bad_inputs(api):
    assert api.get("/research/company/XX/NVDA").status_code == 400
    assert api.get("/research/company/US/<script>").status_code in (400, 404)
    r = api.get("/research/company/US/NOPE")
    assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found" and "No US company" in r.json()["detail"]["message"]


def test_company_ai_is_cleaned_cached_and_counted(api, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test")        # payments live, so Pro is gated
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "s")
    monkeypatch.setattr(settings, "RAZORPAY_PLAN_BASIC", "plan_b")
    monkeypatch.setattr(settings, "RAZORPAY_PLAN_PRO", "plan_p")
    r = api.get("/research/company/US/NVDA/ai").json()
    # R5O-007: the model's revenue split is not sourced, so none is shown even when it sends one (this read
    # r["segments"][1] == Gaming 9%; the live AAPL read was "iPhone 100%, Services 0%, Mac 0%")
    assert r["segments"] == []
    assert not {"scores", "composite", "valuation"} & set(r)          # the AI's scores are ignored: no ratings
    assert [i["title"] for i in r["ideas"]] == ["Trend rider"]          # blank and malformed ideas dropped
    assert "generated_at" in r and api.usage == ["research_ai"]
    # (updated on purpose, FREE-TIER: a Free reader's fresh read is the one shared read Basic and Pro readers get, so no separate Free
    # copy written with the basic indicators only; it is counted against Free's day as before)
    assert "EMA" in api.calls[0] and "MACD" in api.calls[0]
    api.get("/research/company/US/NVDA/ai")                              # cached: no new AI call, not counted
    assert len(api.calls) == 1 and api.usage == ["research_ai"]
    from app import main as _m
    _m.app.dependency_overrides[_m.current_profile] = lambda: {"id": "u2", "_plan": "basic", "plan": "basic", "_paid_plan": "basic"}
    api.get("/research/company/US/NVDA/ai")                              # a Basic reader gets the same read: no AI call
    assert len(api.calls) == 1 and api.usage == ["research_ai"]
    # (updated on purpose, FREE-TIER: Free has no refreshes now; the Refresh below is a Basic reader's)
    # R19 (owner, 7 Nov): a Refresh within the guard window gives the stored read, "already fresh": no AI call, nothing counted
    r = api.get("/research/company/US/NVDA/ai?refresh=true").json()
    assert r["refresh_state"] == "fresh" and len(api.calls) == 1 and api.usage == ["research_ai"]
    from app import computed
    monkeypatch.setattr(computed, "DEFAULT_GUARD", 0)                  # past the window: written again, for everyone
    r = api.get("/research/company/US/NVDA/ai?refresh=true").json()
    # (updated on purpose, LIVE7B-002: the Refresh is one fresh AI read, counted once, with no separate refresh count)
    assert r["refresh_state"] == "done" and len(api.calls) == 2 and api.usage == ["research_ai", "research_ai"]
    _m.app.dependency_overrides[_m.current_profile] = lambda: {"id": "u1", "_plan": "free", "plan": "free"}
    r = api.get("/research/company/US/NVDA/ai?refresh=true").json()     # a Free reader's Refresh: the stored read, "capped", nothing spent
    assert r["refresh_state"] == "capped" and len(api.calls) == 2


def test_daily_ai_allowance(api, monkeypatch):
    from app.intel import routes
    # (updated on purpose, FREE-TIER: Free has its own 5 fresh reads a day now, not RESEARCH_AI_PER_DAY's 3: two already used today)
    api.usage.extend(["research_ai"] * 2)
    day = routes.datetime.now(routes.IST)

    class Fixed(routes.datetime):          # the cache key carries the date: hold it, so a run across midnight IST passes
        @classmethod
        def now(cls, tz=None):
            return day
    monkeypatch.setattr(routes, "datetime", Fixed)
    for sym in ("NVDA", "AAPL", "MSFT"):
        assert api.get(f"/research/company/US/{sym}/ai").status_code == 200
    # LIVE3-001: a theme answers with its official-industry base whatever the AI does; past the limit the AI's part says why it is missing
    r = api.get("/research/sector?q=AI data centers&region=US")
    assert r.status_code == 200 and r.json()["ai"]["state"] == "failed" and r.json()["ai"]["code"] == "research_ai_limit"
    assert "fresh AI reads" in r.json()["ai"]["message"] and r.json()["generated_at"] == 0
    assert api.get("/research/company/US/NVDA/ai").status_code == 200     # cached reads still work


def test_sector_pulse_compare(api):
    s = api.get("/research/sector?q=AI%20data%20centers&region=US").json()
    assert [x["ticker"] for x in s["screen"]] == ["VRT", "NVDA"] and s["clusters"][0]["companies"][0]["ticker"] == "NVDA"
    assert all(x["composite"] is None for x in s["screen"])                # listed in chain order, not ranked
    p = api.get("/research/pulse?region=IN").json()
    assert p["indices"][0]["name"] == "NIFTY 50" and p["headlines"]
    pa = api.get("/research/pulse/ai?region=IN").json()
    assert pa["flows"][0]["direction"] == "" and pa["flows"][1]["direction"] == ""      # no institutional figures behind them (R16B-003)
    cmp = api.get("/research/compare?region=US&a=NVDA&b=AAPL").json()
    assert cmp["a"]["name"] == "NVIDIA Corp" and cmp["ai"]["winner"] == "SPLIT" and cmp["ai"]["b"]["valuation"] is None
    assert "without saying which to own" in api.calls[-1] and "never advice" in api.calls[-1]
    assert api.get("/research/compare?region=US&a=NVDA&b=nvda").status_code == 400


def test_watchlist_round_trip(api):
    assert api.get("/research/watchlist").json() == {"items": []}
    items = [{"region": "IN", "symbol": "reliance", "name": "Reliance"}, {"region": "US", "symbol": "NVDA"},
             {"region": "IN", "symbol": "RELIANCE"}]
    assert len(api.put("/research/watchlist", json={"items": items}).json()["items"]) == 2
    assert api.get("/research/watchlist").json()["items"][0]["symbol"] == "RELIANCE"
    assert api.put("/research/watchlist", json={"items": [{"region": "XX", "symbol": "A"}]}).status_code == 422


def test_an_unreadable_ai_reply_asks_for_a_refresh_not_a_rephrase(api, monkeypatch):
    monkeypatch.setattr(A, "complete", lambda system, text, **kw: "not json at all")
    r = api.get("/research/company/US/NVDA/ai")
    # an unusable reply is an answer ("unavailable", and why), not a failed request on a page that has loaded
    assert r.status_code == 200 and r.json()["unavailable"] is True and r.json()["code"] == "ai_failed"
    assert r.json()["message"] == "The AI reply couldn't be read. Press Refresh to try again."


SCORE_WORDS = re.compile(r"\b(moat|momentum|health|score|scores|rating|grade)\b", re.I)


def _no_scores(read: dict):
    """No 0-100 score anywhere in a company read: no score fields, and every fact row is a plain number in words."""
    assert not {"scores", "composite", "valuation", "rating", "grade"} & set(read)
    for row in read["facts"]:
        assert not SCORE_WORDS.search(row["label"])
        for i in row["items"]:
            assert not SCORE_WORDS.search(i["label"] + " " + i["text"])
            assert not re.fullmatch(r"\d{1,3}(/100)?", i["text"].strip())     # never a bare 0-100 number


def test_company_ai_returns_facts_not_scores(api):
    """The company AI read carries plain-number rows (growth, price trend, debt and cash, margins and returns) and no
    0-100 scores, even when the model sends them anyway."""
    us = api.get("/research/company/US/NVDA/ai").json()
    _no_scores(us)
    ids = [r["id"] for r in us["facts"]]
    assert "price" in ids and "growth" in ids
    price = next(r for r in us["facts"] if r["id"] == "price")
    assert "Price vs 50-day average" in [i["label"] for i in price["items"]]
    assert any(i["text"].endswith(("above", "below")) for i in price["items"])
    india = api.get("/research/company/IN/RELIANCE/ai").json()
    _no_scores(india)
    rows = {r["id"]: {i["label"]: i["text"] for i in r["items"]} for r in india["facts"]}
    assert "a year" in rows["growth"]["Sales, 3 years"] and "ROCE" in rows["margins"]
    assert "No scores, ratings or grades" in api.calls[0] and '"scores"' not in api.calls[0]


def test_an_old_stored_read_with_scores_shows_none(api):
    """A read cached before scores were removed still goes out without them."""
    old = {"summary": "Old read.", "scores": {"moat": 90, "growth": 80}, "composite": 70, "valuation": "rich",
           "valuation_note": "", "bull": [], "bear": [], "segments": [], "position": "", "watch": [], "ideas": []}
    key = ("US", "NVDA", routes.has_indicators("free"))        # R19: one read per company until Refresh (no date in the key)
    A._cache.set(A._key("company", *key), dict(old, generated_at=1.0), 3600)
    r = api.get("/research/company/US/NVDA/ai").json()
    # (updated on purpose, Release 236: a kept read's figure rows are today's own, worked out as it is served, never the day it was written's)
    assert r["summary"] == "Old read." and [x["id"] for x in r["facts"]][:1] == ["growth"] and not api.calls
    _no_scores(r)


def test_pulse_names_an_index_that_could_not_load(api, monkeypatch):
    from app.intel import routes
    got = routes.hub.indices("IN")
    monkeypatch.setattr(routes.hub, "indices", lambda region, now=None: got[:1])
    p = api.get("/research/pulse?region=IN").json()
    assert [i["name"] for i in p["indices"]] == ["NIFTY 50"] and p["missing"] == ["SENSEX", "NIFTY BANK"]
    monkeypatch.setattr(routes.hub, "indices", lambda region, now=None: got)
    routes.hub.forget_snapshots()            # the levels are served from memory for a few seconds (R24-001): read again
    assert api.get("/research/pulse?region=IN").json()["missing"] == []
