"""An Indian company's answer names its industry and itself from what is already stored (30 Dec 2026: `industry` was always None, and a company
whose sources were busy was titled by its symbol)."""
import pytest

from app import stock_pages
from app.intel.company import Research


@pytest.fixture
def hub(monkeypatch):
    kept, rows, pages = {}, {}, {}
    monkeypatch.setattr(stock_pages, "_sized_view", lambda region: {"own": rows})
    monkeypatch.setattr(stock_pages, "find", lambda region, s: (s, pages[s]) if s in pages else None)
    h = Research.__new__(Research)
    h.kept_facts = lambda region, s: kept.get(s)
    return h, kept, rows, pages


def test_the_industry_is_the_narrowest_name_the_app_holds(hub):
    h, kept, rows, _ = hub
    path = ["Information Technology", "IT - Software", "Computers - Software & Consulting"]
    assert h._industry_in("TCS", {"industry_path": path}, None) == path[-1]                    # the figures just read
    kept["TCS"] = {"industry": path[:2]}
    assert h._industry_in("TCS", {"name": "TCS"}, None) == "IT - Software"                     # its stored page
    assert h._industry_in("TCS", None, {"industry": path[:1]}) == "Information Technology"     # the figures standing in for a busy source
    rows["BIGBLOC"] = {"symbol": "BIGBLOC", "industry": "Cement & Cement Products", "sector": "Construction Materials"}
    rows["NEWCO"] = {"symbol": "NEWCO", "industry": None, "sector": "Healthcare"}
    assert [h._industry_in(s, {}, None) for s in ("BIGBLOC", "NEWCO", "UNKNOWN")] == ["Cement & Cement Products", "Healthcare", None]


def test_a_list_that_cannot_be_read_leaves_the_industry_out_not_the_page(hub, monkeypatch):
    h, *_ = hub
    monkeypatch.setattr(stock_pages, "_sized_view", lambda region: (_ for _ in ()).throw(RuntimeError("no list")))
    assert h._industry_in("TCS", None, None) is None


def test_a_company_is_never_named_by_its_symbol_while_a_name_is_stored(hub):
    h, kept, _, pages = hub
    assert h._name_in("TCS", {"name": "Tata Consultancy Services Ltd"}, None, {"name": "TCS"}, None) == "Tata Consultancy Services Ltd"
    assert h._name_in("TCS", None, None, {"name": "TCS"}, {"name": "Tata Consultancy"}) == "Tata Consultancy"       # the symbol again is no name
    pages["BIGBLOC"] = {"name": "Bigbloc Construction Ltd"}
    assert h._name_in("BIGBLOC", None, None, None, {"name": ""}) == "Bigbloc Construction Ltd"
    kept["KEPT"] = {"name": "Kept Industries Ltd"}
    assert h._name_in("KEPT", None) == "Kept Industries Ltd"
    assert h._name_in("NOWHERE", None) == "NOWHERE"
    assert h._name_in("BSE", {"name": "BSE Ltd"}) == "BSE Ltd"
