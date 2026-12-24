"""Release 227: US figures the analyst's review of 24 Dec 2026 found missing (F27, F28): KLA's P/E across its 10-for-1 split, AbbVie's with a book
value below zero, and why a page shows none."""
from app import stock_pages
from app.intel import sec


def _facts(eps, shares):
    row = lambda s, e, v, filed, form="10-Q": {"start": s, "end": e, "val": v, "filed": filed, "form": form, "accn": filed}      # noqa: E731
    return {"us-gaap": {"EarningsPerShareDiluted": {"units": {"USD/shares": [row(*r) for r in eps]}},
                        "WeightedAverageNumberOfDilutedSharesOutstanding": {"units": {"shares": [row(*r) for r in shares]}}}}


# KLA as filed: 10-for-1 between its 10-Q of 30 Apr 2026 and its 10-K of 6 Aug 2026
EPS = [("2024-07-01", "2025-06-30", 30.37, "2025-08-08", "10-K"), ("2024-07-01", "2025-06-30", 3.04, "2026-08-06", "10-K"),
       ("2025-07-01", "2025-09-30", 8.47, "2025-10-31"), ("2025-07-01", "2025-09-30", 0.85, "2026-10-29"),
       ("2025-07-01", "2025-12-31", 17.15, "2026-01-30"), ("2025-10-01", "2025-12-31", 8.68, "2026-01-30"),
       ("2025-07-01", "2026-03-31", 26.27, "2026-04-30"), ("2026-01-01", "2026-03-31", 9.12, "2026-04-30"),
       ("2025-07-01", "2026-06-30", 3.66, "2026-08-06", "10-K"), ("2026-07-01", "2026-09-30", 1.18, "2026-10-29")]
SHARES = [("2024-07-01", "2025-06-30", 133_750_000, "2025-08-08", "10-K"), ("2024-07-01", "2025-06-30", 1_337_502_000, "2026-08-06", "10-K"),
          ("2025-07-01", "2025-09-30", 132_381_000, "2025-10-31"), ("2025-07-01", "2025-09-30", 1_323_808_000, "2026-10-29"),
          ("2025-07-01", "2025-12-31", 132_205_000, "2026-01-30"), ("2025-10-01", "2025-12-31", 132_009_000, "2026-01-30"),
          ("2025-07-01", "2026-03-31", 132_073_000, "2026-04-30"), ("2026-01-01", "2026-03-31", 131_750_000, "2026-04-30"),
          ("2025-07-01", "2026-06-30", 1_319_633_000, "2026-08-06", "10-K"), ("2026-07-01", "2026-09-30", 1_311_064_000, "2026-10-29")]


def test_quarters_before_a_split_are_put_on_the_new_share_count():
    f = _facts(EPS, SHARES)
    (old, new, ratio), = sec.share_splits(f, f["us-gaap"]["EarningsPerShareDiluted"]["units"]["USD/shares"])
    assert (old, new) == ("2025-10-31", "2026-08-06") and round(ratio, 3) == 10
    q = sec.quarterly(f, sec.EPS, "USD/shares")
    assert {k: round(v, 3) for k, v in q.items() if k >= "2025-12-31"} == {"2025-12-31": 0.868, "2026-03-31": 0.912, "2026-06-30": 1.033, "2026-09-30": 1.18}
    got = sec.eps_ttm(f, "USD", "2026-06-30", {"2026-06-30": 3.66})
    assert got["basis"] == "ttm" and round(got["value"], 2) == 3.99, "it was -4.0 to 18.7, and the company had no P/E"


def test_a_quarter_whose_basis_cannot_be_told_is_left_out_and_no_split_changes_nothing():
    q = sec.quarterly(_facts(EPS, [s for s in SHARES if s[3] != "2026-01-30"]), sec.EPS, "USD/shares")
    assert "2025-12-31" not in q or abs(q["2025-12-31"] - 0.868) < 0.01
    plain = _facts([r for r in EPS if r[3] < "2026-08"], [s for s in SHARES if s[3] < "2026-08"])
    assert sec.quarterly(plain, sec.EPS, "USD/shares")["2025-12-31"] == 8.68


def test_a_merger_that_doubles_the_share_count_is_no_split():
    """The count of a period restated with no per-share figure moving the other way (a pooled merger, a slip) changes nothing."""
    f = _facts([("2025-07-01", "2025-09-30", 1.0, "2025-10-31"), ("2025-07-01", "2025-09-30", 1.0, "2026-10-29")],
               [("2025-07-01", "2025-09-30", 100, "2025-10-31"), ("2025-07-01", "2025-09-30", 200, "2026-10-29")])
    assert sec.share_splits(f, f["us-gaap"]["EarningsPerShareDiluted"]["units"]["USD/shares"]) == []


def _page(**over):
    years = [{"year": f"Dec {y}", "profit": p} for y, p in ((2023, 4863.0), (2024, 4278.0), (2025, 4226.0))]
    return {"region": "US", "symbol": "ABBV", "price": 292.62, "price_at": "2026-12-24", "market_cap": 517240.0, "market_cap_unit": "$ million", "unit": "$ million",
            "pe": 50.4, "eps": 5.81, "pe_basis": "ttm", "pe_end": "2026-09-30", "sales_usd": 61160.0, "years": years, "book_value": -1.85, "pb": None, **over}


def test_a_profitable_company_with_a_book_value_below_zero_keeps_its_pe():
    assert stock_pages.shown_pe(_page()) == 50.4 and stock_pages.pe_missing_why(_page()) is None
    lossy = _page(years=[{"year": "Dec 2023", "profit": -900.0}, {"year": "Dec 2024", "profit": -20.0}, {"year": "Dec 2025", "profit": 4226.0}])
    assert stock_pages.shown_pe(lossy) is None and "below zero after losses" in stock_pages.pe_missing_why(lossy)


def test_a_missing_pe_says_why_on_the_app_page(monkeypatch):
    from app.intel import routes
    c = {"region": "US", "symbol": "MRK", "quote": {"price": 138.86}, "metrics": [{"title": "Valuation", "items": [{"label": "P/E", "value": 141.7}, {"label": "P/S", "value": 5.1}]}]}
    # Merck: $0.98 a share over four quarters beside $18 bn of profit in the last full year
    mrk = _page(symbol="MRK", price=138.86, market_cap=342324.0, pe=141.7, eps=0.98, book_value=21.0, years=[{"year": "Dec 2024", "profit": 17117.0}, {"year": "Dec 2025", "profit": 18254.0}])
    for f, said in ((mrk, "one-off charge or gain"), ({**mrk, "pe": None, "eps": -3.15}, "a loss has no P/E")):
        monkeypatch.setattr(routes, "public_facts", lambda r, s, f=f: f)
        item = next(i for g in routes.with_public_eps("US", c)["metrics"] for i in g["items"] if i["label"] == "P/E")
        assert item["value"] is None and item["text"] == "n/a" and said in item["note"]


def test_a_book_value_below_zero_gives_no_roe_and_no_price_to_book(monkeypatch):
    """AbbVie, live on 24 Dec 2026: ROE 127.1% and P/B 358.7 with equity of -$3.3 bn at the year's end and -$4.6 bn at the last quarter's."""
    from app.intel import routes
    f = _page(roe=127.1)
    assert stock_pages.shown_roe(f) is None and stock_pages.shown_roe({**f, "book_value": 21.0}) == 127.1
    c = {"region": "US", "symbol": "ABBV", "quote": {"price": 292.62}, "market_cap": 517.24e9,
         "metrics": [{"title": "Valuation", "items": [{"label": "P/B", "value": 358.7}]}, {"title": "Profitability", "items": [{"label": "ROE", "value": 127.1}]}]}
    monkeypatch.setattr(routes, "public_facts", lambda r, s: f)
    assert not {"P/B", "ROE"} & {i["label"] for g in routes.with_filed_ratios("US", c)["metrics"] for i in g["items"]}


def test_the_newest_filed_quarter_is_named_when_the_estimates_source_is_behind(monkeypatch):
    """NVIDIA on 24 Dec 2026: its table ended at the July quarter, with the October quarter ($2.70) filed a month before."""
    from app.intel import routes
    q = {"2026-01-25": 1.76, "2026-04-26": 2.39, "2026-07-26": 2.46, "2026-10-25": 2.70}
    monkeypatch.setattr(routes, "public_facts", lambda r, s: {"v": stock_pages.FACTS_VERSION, "eps_q": q, "years": [{"year": "Jan 2026"}]})
    rows = [{"period": p, "actual": a, "estimate": e, "surprise_pct": 1.0} for p, a, e in (("2026-03-31", 1.62, 1.56), ("2026-06-30", 1.87, 1.79), ("2026-09-30", 2.22, 2.14))]
    c = {"region": "US", "symbol": "NVDA", "metrics": [], "earnings": rows}
    got = routes.with_filed_results("US", c)
    assert got["earnings_filed"] == {"period": "2026-10-25", "gaap": 2.70, "fiscal": "Q3 FY27"} and len(got["earnings"]) == 3
    now = routes.with_filed_results("US", {**c, "earnings": rows + [{"period": "2026-12-31", "actual": 2.5, "estimate": 2.4, "surprise_pct": 4.2}]})
    assert "earnings_filed" not in now


def test_names_holidays_and_page_names_are_written_as_people_write_them():
    """The analyst's F30: "LAM Research", "ELI Lilly", "President's Day", "Conservative Hyrbid" and "working_capital" on the page."""
    from datetime import date

    from app import money_mf_nav
    from app.data import calendar as tc
    from app.theme_engine.narrative.text import short_name
    assert [short_name(n) for n in ("LAM RESEARCH CORP", "ELI LILLY & Co", "ABBVIE INC", "KLA CORP", "ITC LTD", "ABB INDIA LTD", "HDFC BANK LTD")] \
        == ["Lam Research", "Eli Lilly", "AbbVie", "KLA", "ITC", "ABB India", "HDFC Bank"]
    assert tc.holiday_name("US", date(2027, 2, 15)) == "Presidents' Day" and tc.holiday_name("US", date(2027, 7, 5)) == "Independence Day"
    head = "Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Net Asset Value;Date\n"
    got = money_mf_nav.parse(head + "\nOpen Ended Schemes(Hybrid Scheme - Conservative Hyrbid Fund)\n\nX Mutual Fund\n101;INF1;-;X Fund;10.5;23-Dec-2026\n")
    assert got["schemes"]["101"]["category"] == "Hybrid Scheme - Conservative Hybrid Fund"
    from app.company_engine.docs.sections.closing import SECTION_WORDS
    assert SECTION_WORDS["working_capital"] == "Working capital"


def test_with_the_brokers_login_ended_the_deep_view_stands_on_the_pages_own_candles(monkeypatch):
    """HDFC Bank, 25 Dec 2026, 5 am IST: ₹860.00 in the calculator beside ₹859.80 on the page, and no trend."""
    from datetime import date, timedelta

    from app import main
    from app.intel import company
    monkeypatch.setattr(main, "price_status", lambda s, m="IN": (None, "error"))
    day = date.today()
    bars = [{"t": f"{day - timedelta(days=299 - i)}T00:00:00+05:30", "o": 800 + i / 5, "h": 802 + i / 5, "l": 799 + i / 5, "c": 800 + i / 5} for i in range(300)]
    monkeypatch.setattr(main.research_hub, "chart", lambda *a, **k: {"candles": bars})
    monkeypatch.setattr(main, "with_session", lambda t, b, m, now=None: t)
    trend, why = main.price_status_page("HDFCBANK")
    assert why is None and trend["price"] == 859.8 and trend["st_up"]
    snap = company.at_live_price({"price": 860.0, "market_cap_cr": 1327214.0, "pe": 16.5}, main.close_price(trend))
    assert snap["price"] == 859.8 and round(snap["market_cap_cr"]) == 1326905
    monkeypatch.setattr(main.research_hub, "chart", lambda *a, **k: 1 / 0)
    assert main.price_status_page("HDFCBANK") == (None, "error")
    monkeypatch.setattr(main, "price_status", lambda s, m="IN": (None, "untraded"))
    assert main.price_status_page("X") == (None, "untraded")
