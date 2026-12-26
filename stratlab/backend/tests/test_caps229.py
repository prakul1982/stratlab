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


def test_no_market_value_and_no_reason_is_built_again_the_same_day():
    """Release 247: Karur Vysya Bank's stored page, and every deck that reads it, had no market value while its company page had one."""
    f = {"region": "IN", "price": 308.4, "market_cap": None, "years": [{"year": "Mar 2026", "sales": 11983.0}], "bank": True, "v": stock_pages.FACTS_VERSION,
         "cap_checks": stock_pages.CAP_CHECKS, "fig_rule": stock_pages.FIGURE_RULE, "cap_rule": 99}
    assert stock_pages.cap_missing_reason(f) == "unknown"
    now = 1_798_290_000.0
    assert stock_pages.cap_gap_due(f, 7 * 3600) and not stock_pages.cap_gap_due(f, 3600)
    assert stock_pages.fresh({"ts": now - 3600, "facts": f}, "IN", now) and not stock_pages.fresh({"ts": now - 7 * 3600, "facts": f}, "IN", now)
    has = {**f, "market_cap": 29847.7}
    assert not stock_pages.cap_gap_due(has, 7 * 3600) and stock_pages.fresh({"ts": now - 7 * 3600, "facts": has}, "IN", now)
    assert not stock_pages.cap_gap_due({**f, "years": [{"year": "Mar 2026", "sales": 3.0}]}, 9 * 86400)      # a shell


def test_a_tile_without_a_page_is_named_as_the_index_names_it():
    from app import heatmap
    row = [100.0] + [0.0] * (len(heatmap.PERIODS) + 2)
    assert heatmap.tile("GOOG", row, None, None, "US")["n"] == "Alphabet Inc. (Class C)"
    assert heatmap.tile("BIRET", row, None, None, "IN")["n"] == "BIRET"
    assert heatmap.tile("MSFT", row, {"name": "MICROSOFT CORP"}, None, "US")["n"] == "Microsoft Corp"


def test_a_new_parent_is_matched_by_the_ticker_asked_for():
    """Release 234: the new registrant's own filing list names no ticker in its first weeks; its page still finds the reports."""
    class S(sec.SEC):
        def submissions(self, cik, fresh=False):
            name, own = ("SYSCO CORP", []) if cik == 96021 else ("COCA COLA CO", ["KO"])
            return {"name": name, "sic": "5140", "tickers": own, "filings": {"recent": {"form": ["10-K"], "accessionNumber": [f"{cik:010d}-26-000001"]}}}
    new = {"name": "Sysco Holdings Corp", "sic": "", "tickers": [], "filings": {"recent": {"form": ["S-4"], "accessionNumber": ["0001104659-26-000001"]}}}
    s = S()
    assert not s.index_registrant(2100000, new) and s.index_registrant(2100000, new, "SYY")
    assert s.predecessor(2100000, new) is None and s.predecessor(2100000, new, "SYY")[0] == 96021
    assert s.predecessor(2100000, new, "KO") is None                                         # another company's ticker finds nothing


def test_a_company_with_no_annual_report_has_a_page():
    """Release 234: a page with no profit table failed at interest cover ('NoneType' object is not iterable), so Honeywell Aerospace's and every
    such company's page could never be built again."""
    from app import deepdive
    from app.intel import key_facts
    assert deepdive._years(None) == deepdive._years({"cols": None}) == []
    assert key_facts.interest_cover_value({"cols": None, "rows": {}}) is None
    p = {"name": "HONEYWELL AEROSPACE INC", "ratios": {}, "pl": None, "balance": None, "cashflow": None, "quarters": None, "industry_path": [], "region": "US",
         "unit": "$ million", "currency": "USD", "documents": [], "foreign": True, "no_numbers": "Only quarterly results filed so far."}
    f = stock_pages.facts("US", "HONA", p, {}, {}, None, {"price": 201.0, "price_at": "2026-12-24"}, [], "Listed in the US", None, {"no_numbers": p["no_numbers"]})
    assert f["no_numbers"] and f["price"] == 201.0


def test_depositary_shares_of_a_preferred_series_are_not_the_common_shares():
    head = "Securities registered pursuant to Section 12(b) of the Act: Title of each class Trading Symbol(s) Name of each exchange on which registered "
    arch = (head + "Common shares, $0.0011 par value per share ACGL NASDAQ Stock Market Depositary shares, each representing a 1/1,000th interest in a "
            "5.45% Series F preferred share ACGLO NASDAQ Stock Market Depositary shares, each representing a 1/1,000th interest in a 4.55% Series G "
            "preferred share ACGLN NASDAQ Stock Market Securities registered pursuant to Section 12(g) of the Act: None")
    assert sec.ads_ratio(arch) == {"ratio": None, "ads": False}
    tsmc = head + "Common Shares, par value NT$10.00 each* New York Stock Exchange American Depositary Shares, each representing five Common Shares TSM NYSE"
    assert sec.ads_ratio(tsmc) == {"ratio": 5, "ads": True}
    itau = head + "American Depositary Shares, each representing 1 preferred share, without par value ITUB New York Stock Exchange"
    assert sec.ads_ratio(itau) == {"ratio": 1, "ads": True}
    both = (head + "American Depositary Shares, each representing two ordinary shares ABC NYSE Depositary shares, each representing a 1/40th interest in a "
            "Series A preferred share ABCP NYSE")
    assert sec.ads_ratio(both) == {"ratio": 2, "ads": True}
    plain = head + "Depositary Shares, each representing ten ordinary shares XYZ NYSE Preferred shares XYZP NYSE"
    assert sec.ads_ratio(plain)["ads"]                                                        # the word "preferred" belongs to another class


def test_a_report_the_sec_was_too_busy_to_give_is_asked_for_again_within_the_hour():
    """Release 237: Arch Capital had no market value for days: its report couldn't be read during one build, so whether its shares are
    depositary shares wasn't known, and nothing asked again."""
    from app import main
    checks = main.us_cap_checks({"currency": "USD", "ads_unread": True, "pl": {"cols": ["Dec 2025"], "rows": {"Sales": [18778.0]}}}, "ACGL")
    f = {"region": "US", "price": 103.3, "market_cap": 33633.0, "v": stock_pages.FACTS_VERSION, "cap_checks": stock_pages.CAP_CHECKS,
         "fig_rule": stock_pages.FIGURE_RULE, "bank": True, **checks}
    assert stock_pages.shown_cap(f) is None and checks["ads_unread"]
    now = 1_798_200_000.0
    assert stock_pages.fresh({"ts": now - 600, "facts": f}, "US", now) and not stock_pages.fresh({"ts": now - 3700, "facts": f}, "US", now)
    assert stock_pages.cap_gap_due(f, 3700) and not stock_pages.cap_gap_due(f, 600)
    read = {k: v for k, v in f.items() if k not in ("ads_unread", "cap_unverified")}
    assert stock_pages.shown_cap(read) == 33633.0 and stock_pages.fresh({"ts": now - 3700, "facts": read}, "US", now)


def test_the_index_list_is_whole_and_its_names_are_clean():
    """Release 237: five members had been bought since the list's day and left holes in the US map; one name carried a stray bar."""
    import json
    from app import universes
    d = json.loads(universes.SP500_FILE.read_text(encoding="utf-8"))
    rows = d["rows"]
    assert len(rows) == 503 and len({r[0] for r in rows}) == 503 and d["as_of"] >= "2026-12-25"
    assert all(r[1] == r[1].strip(" |") and "|" not in r[1] and "." not in r[0] and isinstance(r[3], int) for r in rows)


def test_rel239_the_sector_lists_name_only_companies_that_still_trade():
    """Release 239: the drill-in lists kept symbols of companies bought since (Marathon Oil, Comerica, Electronic Arts, Gujarat Gas), and
    "GOLD", once Barrick's, had become Gold.com's, shown among the gold miners. A sector fund holds S&P 500 companies of its own sector, so
    its list is held to the kept S&P 500 list; an industry list is held to the symbols known to be gone or another company's."""
    from app import breadth, rotation, sector_members, universes
    sector = {r[0]: breadth.GICS_NAMES.get(r[2], r[2]) for r in universes.sp500_doc()["rows"]}
    for fund in rotation.SECTORS["US"]["members"]:
        wrong = [s for s in sector_members.US[fund] if sector.get(s) != rotation.US_NAMES[fund]]
        assert not wrong, (fund, wrong)
    gone = {"AVB", "BLD", "CMA", "CTRA", "EA", "EQR", "EXAS", "GOLD", "GPS", "MRO", "SNV", "TMHC", "WBS", "GUJGASLTD"}
    for market in (sector_members.US, sector_members.IN):
        for name, members in market.items():
            assert not gone & set(members) and len(members) == len(set(members)), name
