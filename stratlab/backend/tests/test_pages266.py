"""Release 266: one page a company, however the broker lists its share."""
from types import SimpleNamespace

import pytest

from app import kite_service
from app.us_ticker import canon_in


def test_a_shares_series_is_no_part_of_its_symbol():
    for series in kite_service.NSE_SERIES:
        assert canon_in(f"HMT-{series}") == "HMT"
    for own in ("BAJAJ-AUTO", "M&M", "500325", "CAMLIN-RE1", "-BE", "BEST", "IL&FSENGG"):
        assert canon_in(own) == own


def test_every_research_address_reads_a_symbol_without_its_series():
    from app import company_tables
    from app.intel import routes
    assert routes.symbol_of("ETML-SM", "IN") == "ETML" == company_tables._symbol("etml-sm", "IN")
    assert company_tables._symbol("BRK.B", "US") == "BRK-B" and routes.symbol_of("X-BE", "US") == "X-BE"


@pytest.mark.parametrize("rows, want", [
    ([("SALASAR", "SALASAR TECHNO ENGINEERING LIM", "BSE"), ("SALASAR-BE", "Salasar Techno Engineering Limited", "NSE")], [("SALASAR", "Salasar Techno Engineering Limited", "NSE")]),
    ([("HMT-BZ", "HMT -", "NSE")], [("HMT", "HMT", "NSE")]),
    ([("ABC", "ABC LTD", "NSE"), ("ABC", "ABC LTD", "BSE"), ("500001", "B ONLY", "BSE")], [("ABC", "ABC LTD", "NSE"), ("500001", "B ONLY", "BSE")])])
def test_the_search_names_each_company_once_under_its_own_symbol(rows, want):
    from app.intel.company import Research
    r = object.__new__(Research)
    r._kite = lambda: True
    r.kite = SimpleNamespace(search=lambda q, allow_fno, limit: [{"symbol": s, "name": n, "exchange": e, "type": "EQ"} for s, n, e in rows])
    assert [(x["symbol"], x["name"], x["exchange"]) for x in r.search("what", "IN")] == want


def test_an_old_symbol_is_its_company_as_listed_now_on_every_part_of_its_page(monkeypatch):
    from app import company_tables, stock_pages
    from app.intel import routes
    monkeypatch.setattr(stock_pages, "find", lambda region, s: ("ETERNAL", {}) if s == "ETERNAL" else None)
    monkeypatch.setattr(stock_pages, "renamed_to", lambda region, s: "ETERNAL" if (region, s) == ("IN", "ZOMATO") else None)
    for read in (routes.symbol_of, company_tables._symbol):
        assert read("zomato", "IN") == "ETERNAL" and read("ETERNAL", "IN") == "ETERNAL" and read("NEWCO", "IN") == "NEWCO" and read("ZOMATO", "US") == "ZOMATO"


def test_four_losing_quarters_are_called_a_loss_not_a_gain():
    from app.intel.company import _gain
    item = {"label": "Net margin", "value": -310.0}
    assert _gain(item, "the last four reported quarters together are a loss")["text"] == "n/m (a loss)"
    assert _gain(item, "other income is over half the year's profit before tax")["text"] == "n/m (gain-driven)" and _gain(item, None) is item
