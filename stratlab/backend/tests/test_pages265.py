"""Release 265: the source's own growth row on sales below nil, and an Indian company's statements while the source is busy."""
import pytest
from fastapi import HTTPException

from app import company_tables as T
from app import data_rules
from app.company_engine.figures import keep
from app.intel import screener
from app.intel.net import NotFound, SourceError

LASA = {"cols": ["Mar 2025", "Jun 2025", "Mar 2026", "Jun 2026", "Mar 2027"],
        "rows": {"Sales": [39.14, 20.01, -0.13, 1.23, 4.0], "YoY Sales growth": [71.5, -35.1, -100.33, -93.85, 3176.9], "Net Profit": [1.0, -1.0, -2.0, -1.5, 0.1]}}


def test_the_sources_own_growth_row_has_none_on_sales_below_nil():
    """Lasa's quarters' table still said -100.33% for the quarter to Mar 2026 after Release 264, and would have said +3,177% a year later."""
    p = data_rules.drop_growth_below_nil({"quarters": {"cols": list(LASA["cols"]), "rows": {k: list(v) for k, v in LASA["rows"].items()}}})
    assert p["quarters"]["rows"]["YoY Sales growth"] == [71.5, -35.1, None, -93.85, None]
    assert p["quarters"]["rows"]["Sales"] == LASA["rows"]["Sales"] and p["quarters"]["rows"]["Net Profit"] == LASA["rows"]["Net Profit"]
    odd = {"pl": {"cols": ["Mar 2024", "Mar 2025 9m", "TTM"], "rows": {"Revenue": [0.0, 5.0], "Revenue growth %": [None, 4.0, 2.0]}}, "quarters": None}
    assert data_rules.drop_growth_below_nil(odd)["pl"]["rows"]["Revenue growth %"] == [None, 4.0, 2.0]          # no plain year before it: left as given


class Busy:
    def __init__(self, e):
        self.e = e

    def company(self, symbol):
        raise self.e


@pytest.fixture
def store(monkeypatch):
    held = {}
    monkeypatch.setattr(keep, "ComputedStore", lambda: type("S", (), {"get": lambda self, r, s: held.get((r, s))})())
    page = {"name": "Reliance Industries Ltd", "basis": "consolidated", "industry_path": ["Energy", "Refineries & Marketing"], "unit": "₹ crore",
            "fetched_at": "2026-12-31T08:00+00:00", "pl": {"cols": ["Mar 2025", "Mar 2026"], "rows": {"Sales": [962820.0, 1055780.0], "Net Profit": [81309.0, 90000.0]}},
            "balance": {"cols": ["Mar 2025", "Mar 2026"], "rows": {"Reserves": [829668.0, 900000.0]}}, "quarters": LASA}
    held[("IN", "RELIANCE")] = keep.piece_of(page, "IN", "RELIANCE")
    monkeypatch.setitem(T._wire, "bse_code", None)
    return held


def test_statements_come_from_the_last_read_while_the_source_is_busy(store, monkeypatch):
    monkeypatch.setitem(T._wire, "screener", lambda: Busy(SourceError("Screener.in", "busy (our rate limit)", busy=True)))
    v = T._statements("IN", "RELIANCE", None, {"full": True, "export": True})
    rows = {r["label"]: r["values"] for s in v["sections"] for r in s["rows"]}
    assert v["name"] == "Reliance Industries Ltd" and rows["Sales"] == [962820.0, 1055780.0] and v["bases"] == ["consolidated"]
    assert v["numbers_at"] == "2026-12-31T08:00+00:00"                       # the day it was read, never today's
    assert data_rules.EXCISE_SAID in " ".join(v["said"])                     # and what the page says beside the figures
    growth = next(r for r in v["quarters"]["rows"] if "growth" in r["label"])["values"]
    assert growth[2] is None and store[("IN", "RELIANCE")]["tables"]["quarters"]["rows"]["YoY Sales growth"][2] == -100.33      # the stored piece is not changed


@pytest.mark.parametrize("e, symbol, status", [(SourceError("Screener.in", "busy", busy=True), "TCS", 503), (NotFound("Screener.in", "no such company"), "RELIANCE", 404)])
def test_no_kept_read_or_a_real_answer_is_said_as_before(store, monkeypatch, e, symbol, status):
    monkeypatch.setitem(T._wire, "screener", lambda: Busy(e))
    with pytest.raises(HTTPException) as got:
        T.india_pages(symbol)
    assert got.value.status_code == status


def test_a_read_by_older_readers_is_not_shown(store, monkeypatch):
    store[("IN", "RELIANCE")]["reader"] = keep.READER - 1
    assert T.kept_page("RELIANCE") is None


def test_told_is_the_same_on_a_page_already_told():
    p = {"ratios": {}, "industry_path": [], "pl": {"cols": ["Jun 2024", "Mar 2025", "Mar 2026"], "rows": {"Sales": [2633.0, 2235.0, 3100.0]}}, "quarters": None, "balance": None}
    once = screener.told(p)
    assert screener.told(once) == once


@pytest.mark.parametrize("listing, listed", [
    ({"name": "Lasa Supergenerics Limited", "currency": "INR", "type": "EQUITY", "price": 3.36, "days": 4}, True),
    ({"name": "Gone Limited", "currency": "INR", "type": "EQUITY", "price": 3.36, "days": 400}, False),           # its last trade a year back: no longer listed
    ({"name": "A Fund", "currency": "INR", "type": "MUTUALFUND", "price": 3.36, "days": 1}, False),
    ({"name": "Somebody Inc", "currency": "USD", "type": "EQUITY", "price": 3.36, "days": 1}, False),
    (None, False)])
def test_a_share_the_brokers_list_leaves_out_has_its_page_while_it_trades(monkeypatch, listing, listed):
    """1 Jan 2027: "No listed company called LASA", a share that had traded on 28 December."""
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    from app.intel.company import Research
    asked = []
    r = object.__new__(Research)
    r.kite = SimpleNamespace(equity=lambda s: None, by_symbol=lambda s: None, search=lambda *a: [], ALIASES={})
    r._kite = lambda: True
    r.yahoo = SimpleNamespace(meta=lambda s: asked.append(s) or (listing and {**listing, "at": (datetime.now(timezone.utc) - timedelta(days=listing["days"])).isoformat()}))

    def first_read(tasks):
        raise LookupError                       # past the door: the rest of the page is read as for any share without the broker's feed
    r._run = first_read
    monkeypatch.setattr(Research, "renamed_in", None)
    with pytest.raises(LookupError if listed else NotFound):
        r._company_in("LASA")
    assert asked == ["LASA.NS"]


def test_a_busy_listing_source_is_busy_never_no_such_company(monkeypatch):
    from types import SimpleNamespace

    from app.intel.company import Research
    r = object.__new__(Research)
    r.yahoo = SimpleNamespace(meta=lambda s: (_ for _ in ()).throw(SourceError("Yahoo Finance", "busy", busy=True)))
    with pytest.raises(SourceError) as e:
        r._still_trades("LASA")
    assert e.value.busy


def test_the_signed_in_page_says_why_a_combined_company_has_no_figures(monkeypatch):
    from app.intel import routes, sec
    why = f"Since its report of 9 Nov 2026 {sec.ANOTHERS_YEARS}"
    monkeypatch.setattr(routes, "public_facts", lambda r, s: {"no_numbers": why})
    assert routes.without_other_accounts("US", {"symbol": "HOS", "metrics": []})["no_figures"] == why
    assert "no_figures" not in routes.without_other_accounts("IN", {"symbol": "HOS", "metrics": []})
