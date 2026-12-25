"""Release 229 (the owner, 25 Dec 2026): IndiGo had no market value in the Airlines and travel theme."""
from app import stock_pages
from app.intel import sec

INDIGO = {"region": "IN", "symbol": "INDIGO", "price": 5300.0, "market_cap": 204934.0, "market_cap_unit": "\u20b9 crore", "unit": "\u20b9 crore", "pb": 41.09, "roe": -29.3,
          "bank": False, "years": [{"year": "Mar 2025", "sales": 80803.0, "profit": 7258.0, "worth": 9368.0}, {"year": "Mar 2026", "sales": 84962.0, "profit": -2300.0, "worth": 6300.0}]}


def test_an_airline_with_a_small_book_after_losses_keeps_its_market_value():
    assert stock_pages.cap_problem(INDIGO) is None and stock_pages.shown_cap(INDIGO) == 204934.0
    assert stock_pages.shown_pe({**INDIGO, "pe": None}) is None               # a loss still has no P/E


def test_a_value_the_accounts_do_not_bear_out_is_still_left_out():
    bad = "price to book out of range"
    assert stock_pages.cap_problem({**INDIGO, "market_cap": 700000.0}) == bad                    # a share count far off: its equity would be 17,000 crore
    assert stock_pages.cap_problem({**INDIGO, "years": [{"year": "Mar 2026", "sales": 84962.0, "profit": -2300.0}]}) == bad       # no equity to check it by
    assert stock_pages.cap_problem({**INDIGO, "years": [{"year": "Mar 2026", "sales": 200.0, "worth": 5000.0}]}) is not None        # a shell's revenue
    assert stock_pages.cap_problem({**INDIGO, "market_cap": 204934.0, "years": [{"year": "Mar 2026", "sales": 700.0, "worth": 5000.0}]}) is not None      # 293 times it


CR = "\u20b9 crore"


def test_the_nifty_500s_dear_shares_keep_their_values():
    """Release 230: each had none on 25 Dec 2026; figures from its own page."""
    def page(**kw):
        year = {"year": "Mar 2026", **{k: kw.pop(k) for k in ("sales", "profit", "worth")}}
        return {"region": "IN", "unit": CR, "market_cap_unit": CR, "years": [year], **kw}
    for f in (page(symbol="PTCIL", market_cap=38160.0, price=25465.0, pb=24.28, sales=603.0, profit=102.0, worth=1507.0),
              page(symbol="MFSL", market_cap=49006.0, price=1420.0, pb=8.554, sales=46000.0, profit=122.0, worth=5700.0, bank=True),
              page(symbol="NYKAA", market_cap=107603.4, price=375.75, pb=65.0, sales=10000.0, profit=204.0, worth=1450.0)):
        assert stock_pages.shown_cap(f) == f["market_cap"], f["symbol"]


def _filed(unit: float) -> tuple[dict, dict]:
    """A US company whose average share counts are tagged in `unit`s of a share (McDonald's: 713.4 for 713.4 million)."""
    def flow(v):
        return [{"start": f"{y}-01-01", "end": f"{y}-12-31", "val": v, "form": "10-K", "fp": "FY", "fy": y, "filed": f"{y + 1}-02-20"} for y in (2024, 2025)]
    gaap = {"Revenues": {"units": {"USD": flow(26_000e6)}}, "NetIncomeLoss": {"units": {"USD": flow(8_560e6)}},
            "EarningsPerShareBasic": {"units": {"USD/shares": flow(12.0)}}, "EarningsPerShareDiluted": {"units": {"USD/shares": flow(11.95)}},
            "WeightedAverageNumberOfSharesOutstandingBasic": {"units": {"shares": flow(713.4e6 / unit)}}}
    cover = [{"end": "2026-01-31", "val": 710_398_642, "form": "10-K", "fp": "FY", "fy": 2025, "filed": "2026-02-20"}]
    return ({"cik": 63908, "entityName": "MCDONALDS CORP", "facts": {"us-gaap": gaap, "dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": cover}}}}},
            {"name": "MCDONALDS CORP", "sic": "5812", "fiscalYearEnd": "1231"})


def test_averages_filed_in_thousands_or_millions_agree_with_the_cover():
    for unit in (1, 1e3, 1e6):
        p = sec.build(*_filed(unit))
        assert p["shares"] == 710_398_642 and p.get("shares_agree") and not p.get("shares_apart"), unit
        assert round(p["avg_shares"]) == 713_400_000 or unit == 1e3 and p["avg_shares"], unit
    assert sec.build(*_filed(1e2)).get("shares_apart")                       # a hundredth is no unit: still not shown


def test_a_company_put_under_a_new_parent_keeps_its_reports():
    """Sysco Holdings Corp took Sysco's ticker with no annual report of its own: the index list names the registrant that has them."""
    class S(sec.SEC):
        def submissions(self, cik, fresh=False):
            assert cik == 96021
            return {"name": "SYSCO CORP", "sic": "5140", "tickers": [], "filings": {"recent": {"form": ["10-K"], "accessionNumber": ["0000096021-26-000001"]}}}
    new = {"name": "Sysco Holdings Corp", "sic": "", "tickers": ["SYY"], "filings": {"recent": {"form": ["S-4"], "accessionNumber": ["0001104659-26-000001"]}}}
    s = S()
    assert s.index_registrant(2100000, new) and not s.index_registrant(96021, new)
    assert s.predecessor(2100000, new)[0] == 96021
    assert s.predecessor(2100000, {**new, "name": "Another Foods Inc"}) is None          # the name must be the same company's


def test_a_real_business_with_no_market_value_is_built_again_first():
    f = {"region": "US", "price": 287.0, "sales_usd": 26885.0, "shares_apart": True, "market_cap": 202581.0}
    day = 86400
    assert stock_pages.cap_gap_due(f, day) and not stock_pages.cap_gap_due(f, 600)
    now = {**f, "cap_checks": stock_pages.CAP_CHECKS}
    assert not stock_pages.cap_gap_due(now, day) and stock_pages.cap_gap_due(now, 4 * day)
    assert not stock_pages.cap_gap_due({**f, "shares_apart": False}, 9 * day)               # it has one
    assert not stock_pages.cap_gap_due({**f, "sales_usd": 3.0}, 9 * day)                    # a shell
    assert not stock_pages.cap_gap_due({**f, "no_numbers": "new"}, 9 * day)


def test_a_tile_without_a_page_is_named_as_the_index_names_it():
    from app import heatmap
    row = [100.0] + [0.0] * (len(heatmap.PERIODS) + 2)
    assert heatmap.tile("GOOG", row, None, None, "US")["n"] == "Alphabet Inc. (Class C)"
    assert heatmap.tile("BIRET", row, None, None, "IN")["n"] == "BIRET"
    assert heatmap.tile("MSFT", row, {"name": "MICROSOFT CORP"}, None, "US")["n"] == "Microsoft Corp"
