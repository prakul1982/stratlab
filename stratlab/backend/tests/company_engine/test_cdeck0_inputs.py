"""cdeck0 (company plan phase 0, sections 6.1 and 8): the owner's read-only capture of one company's stored inputs,
GET /admin/company-engine/inputs/{region}/{symbol}.

- only the owner gets it (a paying member, a free member and no sign-in are refused; GET only);
- it answers with every stored part, read from the store and never from a source (a part not stored is null), and the report card's
  score is never in it;
- its answer is bounded: long lists cut to their newest items, the largest parts dropped in order, each cut named."""
import json
from datetime import date

import pytest

from app import db, deals, shareholders
from app.company_engine import inputs as I
from tests import world

PRO = world.headers("pro-token")
FREE = world.headers("free-token")
ADMIN = world.headers("admin-token")
PATH = "/admin/company-engine/inputs/IN/TCS"


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    yield built
    built["close"]()


def test_only_the_owner_gets_a_companys_inputs_and_only_by_get(w):
    c = w["client"]
    assert c.get(PATH, headers=PRO).status_code == 403
    assert c.get(PATH, headers=FREE).status_code == 403
    assert c.get(PATH).status_code in (401, 403)
    assert c.post(PATH, headers=ADMIN).status_code == 405
    assert [r.methods for r in I.router.routes] == [{"GET"}]
    r = c.get(PATH, headers=ADMIN)
    assert r.status_code == 200 and r.json()["schema"] == "company-inputs/1" and r.json()["symbol"] == "TCS"
    assert c.get("/admin/company-engine/inputs/UK/TCS", headers=ADMIN).status_code == 400
    assert c.get("/admin/company-engine/inputs/IN/%3Cscript%3E", headers=ADMIN).status_code == 400


def test_the_capture_holds_every_stored_part_and_reads_no_source(w, monkeypatch):
    from app import company_tables, deepdive, main, public_themes, redflags, results
    from app.deckkit import market as market_cache          # rm199: the candle-cache helpers moved out of company_deck.py
    from app.intel import kpi_collect, routes, sector_metrics
    today = date(2026, 12, 16)
    facts = {"name": "Tata Consultancy Services Ltd", "years": [{"year": "Mar 2026", "sales": 255000.0}], "quarters": [{"quarter": "Sep 2026"}],
             "filings": [{"title": "Results"}]}
    monkeypatch.setattr(routes, "public_facts", lambda r, s: facts if (r, s) == ("IN", "TCS") else None)
    long = {"name": "TCS", "basis": "consolidated", "fetched_at": "2026-12-15T10:00:00", "pl": {"cols": ["Mar 2015", "Mar 2026"], "rows": {}},
            "shareholding": {"cols": ["Sep 2026"], "rows": {"Promoters": [71.8]}}}
    main.research_hub.screener.kept.set("TCS", long, 600)
    db.set_setting(shareholders.KEY + "TCS", json.dumps({"name": "TCS", "isin": "INE467B01029", "q": {"2026-09-30": {"rows": []}}}))
    db.set_setting(deals.DAY_KEY + "2026-12-10", json.dumps([{"id": "a", "symbol": "TCS", "kind": "bulk", "date": "2026-12-10"},
                                                             {"id": "b", "symbol": "INFY", "kind": "bulk", "date": "2026-12-10"}]))
    db.set_setting(deals.DAY_KEY + "2025-01-01", json.dumps([{"id": "old", "symbol": "TCS", "kind": "bulk", "date": "2025-01-01"}]))
    db.set_setting("deep:card:v3:TCS", json.dumps({"at": "2026-12-01", "rows": [{"what": "margin"}], "score": 80}))
    monkeypatch.setattr(deepdive, "stored", lambda k: {"at": "x", "business": {"segments": [{"name": "BFSI", "share_pct": 31.0}]}} if k == "TCS" else None)
    monkeypatch.setattr(kpi_collect, "stored", lambda s: {"measures": [{"name": "Headcount"}]})
    monkeypatch.setattr(sector_metrics, "stored", lambda r, s: None)
    monkeypatch.setattr(redflags.flags, "between", lambda r, a, b: [{"id": 1, "symbol": "TCS", "at": "2026-11-01", "category": "kmp_resign"},
                                                                    {"id": 2, "symbol": "INFY", "at": "2026-11-02"}])
    monkeypatch.setattr(redflags, "current", lambda r, rows: rows)
    monkeypatch.setattr(results, "lookup", lambda r, s: {"next": {"date": "2027-01-09"}, "last": None})
    monkeypatch.setattr(market_cache, "bars_from_cache", lambda s, r: [{"t": "2026-12-15T00:00:00", "c": 3400.0, "h": 1}])  # rm199: moved
    monkeypatch.setattr(company_tables, "_peers", lambda r, s, see: {"basis": "industry", "basis_words": "same industry", "as_of": "2026-12-15",
                                                                    "rows": [{"symbol": "INFY", "name": "Infosys Ltd", "pe": 25.0}]})
    monkeypatch.setattr(public_themes, "themes_of", lambda r: {"TCS": [("/themes/in/it", "IT services", "Large IT services")]})
    # no source is read: every network call fails loudly
    monkeypatch.setattr(main.research_hub.screener, "company", lambda *a, **k: pytest.fail("Screener read"))
    got = I.collect("IN", "TCS", today)
    assert got["schema"] == "company-inputs/1" and got["region"] == "IN" and got["symbol"] == "TCS" and got["as_of"] == "2026-12-16"
    assert got["page_facts"] == facts and got["quarters"] == [{"quarter": "Sep 2026"}]
    assert got["long"]["page"]["pl"]["cols"] == ["Mar 2015", "Mar 2026"] and got["long"]["basis"] == "consolidated"
    assert got["long_piece"] is None                                             # phase 1 keeps it
    assert got["shareholding"]["categories"]["rows"]["Promoters"] == [71.8] and got["shareholding"]["named"]["isin"] == "INE467B01029"
    assert [d["id"] for d in got["deals"]["items"]] == ["a"]                     # its own, within the window
    assert got["report_card"] == {"at": "2026-12-01", "rows": [{"what": "margin"}]}  # never its score
    assert got["segments"] == [{"name": "BFSI", "share_pct": 31.0}] and got["business"]["read"]["at"] == "x"
    assert got["kpi_collect"] == {"measures": [{"name": "Headcount"}]} and got["sector_metrics"] is None
    assert got["filings"]["page"] == [{"title": "Results"}] and [x["id"] for x in got["filings"]["red_flags"]] == [1]
    assert got["filings"]["results"]["calendar"]["next"]["date"] == "2027-01-09"
    assert got["prices"]["bars"] == [{"t": "2026-12-15", "c": 3400.0}]
    assert got["peers"]["members"] == [{"symbol": "INFY", "name": "Infosys Ltd"}] and got["peers"]["basis"] == "industry"
    assert got["themes"] == [{"url": "/themes/in/it", "theme": "IT services", "layer": "Large IT services"}]
    assert "trimmed" not in got
    main.research_hub.screener.kept.set("TCS", None, 0)


def test_a_company_whose_page_is_being_rebuilt_keeps_its_name(w, monkeypatch):
    """Release 209 (the browser test of Reliance beside ITC): with no stored page the deck was titled by its symbol ("Reliance" for RELIANCE);
    the market list's name stands in, and only then."""
    from app import stock_pages
    from app.intel import routes
    monkeypatch.setattr(stock_pages, "find", lambda r, s: (s, {"name": "RELIANCE INDUSTRIES LIMITED"}))
    monkeypatch.setattr(I, "long_page", lambda r, s: None)
    monkeypatch.setattr(routes, "public_facts", lambda r, s: None)
    got = I.collect("IN", "RELIANCE", date(2026, 12, 16))
    assert got["listed_name"] == "Reliance Industries Limited"
    from app.company_engine.model import build as MB
    assert MB.build(got).header.name == "Reliance Industries Limited"
    # with the statements page in memory, its name is the one read (the market list may not name the company yet)
    monkeypatch.setattr(stock_pages, "find", lambda r, s: (s, {"name": None}))
    monkeypatch.setattr(I, "long_page", lambda r, s: {"name": "Reliance Industries Ltd", "pl": {"cols": [], "rows": {}}})
    assert MB.build(I.collect("IN", "RELIANCE", date(2026, 12, 16))).header.name == "Reliance Industries Ltd"
    monkeypatch.setattr(routes, "public_facts", lambda r, s: {"name": "Reliance Industries Ltd"})
    assert "listed_name" not in I.collect("IN", "RELIANCE", date(2026, 12, 16))


def test_a_part_that_cannot_be_read_is_a_gap_never_a_failed_capture(w, monkeypatch):
    from app.intel import routes

    def broken(r, s):
        raise RuntimeError("store down")
    monkeypatch.setattr(routes, "public_facts", broken)
    got = I.collect("US", "MSFT", date(2026, 12, 16))
    assert got["page_facts"] is None and got["quarters"] is None
    # India-only stored parts are null for a US company, never read under another key
    assert got["long"] is None and got["deals"] is None and got["shareholding"]["named"] is None and got["kpi_collect"] is None


def test_the_answer_is_bounded():
    big = {"schema": I.SCHEMA, "deals": {"items": [{"id": i} for i in range(1000)]}, "prices": {"bars": [{"t": "x", "c": i} for i in range(900)]},
           "filings": {"documents": [{"id": i, "title": "t" * 200} for i in range(500)], "red_flags": []},
           "long": {"page": {"pl": "x" * 50_000}}, "business": {"read": {"text": "y" * 50_000}}, "peers": {"members": []}}
    got = I.bounded(json.loads(json.dumps(big)))
    assert len(got["deals"]["items"]) == 300 and len(got["prices"]["bars"]) == 400 and len(got["filings"]["documents"]) == 200
    assert got["trimmed"][:3] == ["filings.documents 500 -> 200", "deals.items 1000 -> 300", "prices.bars 900 -> 400"]
    small = I.bounded(json.loads(json.dumps(big)), limit=60_000)
    assert I.size(small) <= 60_000 and small["prices"]["bars"] is None and small["filings"]["documents"] is None
    assert "prices.bars" in small["trimmed"] and "business.read" in small["trimmed"] and "long.page" not in small["trimmed"]
    assert small["long"]["page"]                                                # dropped only as far as needed
    assert small["deals"]["items"]
    assert I.size(I.bounded({"schema": I.SCHEMA}, limit=10)) > 10 and I.bounded({"schema": I.SCHEMA}) == {"schema": I.SCHEMA}
