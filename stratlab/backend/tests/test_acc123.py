"""acc123: rules from the LIVE21 researcher A review (each test fails on Release 106 + tax landing)."""
from app import main  # noqa: F401, I001
from app.intel import grounding


def test_a_moving_average_distance_is_never_frozen_in_a_read_N03():
    for s in ("Shares trade 23.3% below their 50-day average.", "The price is 2.2% below its 50-day moving average.",
              "The 50-day average sits 14.0% above the 200-day average, so the price is 3.5% above its 200-day average."):
        assert grounding.frozen_price_fact(s), s
    assert not grounding.frozen_price_fact("The company uses a 50-day notice period for tenders.")
    assert not grounding.frozen_price_fact("Revenue grew 12% as the order book rose.")


def test_a_market_value_in_a_read_is_the_pages_of_now_N03():
    facts = {"market_cap": "₹18.07 lakh crore"}
    assert grounding.cap_current("Reliance's market value is ₹18.07 lakh crore.", facts)
    assert not grounding.cap_current("Reliance's market value is ₹17.86 lakh crore.", facts)
    assert grounding.cap_current("Revenue was ₹10.5 lakh crore.", facts)          # not a market value
    assert grounding.cap_current("Reliance's market value is ₹17.86 lakh crore.", {})   # no figure to judge by


def test_a_us_read_is_dated_on_the_new_york_day_N04(monkeypatch):
    import datetime as dt
    from app.intel import ai
    # 4 Dec 01:00 IST is still 3 Dec in New York
    class Fake(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return dt.datetime(2026, 12, 3, 20, 0, tzinfo=dt.timezone.utc).astimezone(tz)
    monkeypatch.setattr(dt, "datetime", Fake)
    assert ai.exchange_date("US").isoformat() == "2026-12-03"


def test_peers_never_reach_micro_caps_beside_a_mega_cap_N07():
    from app import company_tables as T
    rows = [{"symbol": "BIG", "market_cap": 1.8e7, "industry": "Refineries", "sector": "Energy"}]
    rows += [{"symbol": f"M{i}", "market_cap": c, "industry": "Refineries", "sector": "Energy"} for i, c in enumerate((543, 414, 98, 70, 69))]
    rows += [{"symbol": "ONGC", "market_cap": 3.0e6, "industry": "Oil", "sector": "Energy"}, {"symbol": "GAIL", "market_cap": 1.2e6, "industry": "Gas", "sector": "Energy"}]
    own, peers, basis = T.peer_set(rows, "BIG")
    assert {p["symbol"] for p in peers} == {"ONGC", "GAIL"}
    assert all(p["market_cap"] > 1e5 for p in peers)


def test_a_name_without_its_surname_tail_is_the_same_person_when_a_company_is_shared_N08():
    from app import investors
    keys = ["mahendra girdharilal wadhwani", "mahendra girdharilal", "mahendra shah"]
    comps = {"mahendra girdharilal wadhwani": {"CYBERMEDIA", "A"}, "mahendra girdharilal": {"CYBERMEDIA", "B"}, "mahendra shah": {"Z"}}
    got = investors.merge_names(keys, comps)
    assert sorted(map(sorted, got)) == [["mahendra girdharilal", "mahendra girdharilal wadhwani"], ["mahendra shah"]]
    # no shared holding: (changed on purpose, acc126, LIVE22 A N-08 / C C21-1: live they share none, 13 and 11 companies) one person when the
    # shorter name is the front of exactly one longer name and is not a common pair of words
    assert len(investors.merge_names(keys[:2], {keys[0]: {"A"}, keys[1]: {"B"}})) == 1
    common = ["rakesh kumar jain", "rakesh kumar gupta", "rakesh kumar"]
    assert len(investors.merge_names(common, {k: {k} for k in common})) == 3      # fits two people, or a common pair: left alone
    assert len(investors.merge_names(["anil kumar", "anil kumar shah"], {"anil kumar": {"A"}, "anil kumar shah": {"B"}})) == 2
    # without the companies the earlier rule stands
    assert len(investors.merge_names(keys[:2])) == 2


def test_the_index_counts_the_companies_the_page_lists_N08(monkeypatch):
    from app import investors, shareholders
    monkeypatch.setattr(investors, "_individuals", lambda: {"rekha jhunjhunwala": {"companies": {f"C{i}" for i in range(22)}, "spelt": {"Rekha Jhunjhunwala": 22}, "filed": "2026-11-01"}})
    monkeypatch.setattr(shareholders, "holdings", lambda keys: {"count": 24, "rows": []})
    investors.forget()
    assert investors.people()[0]["companies"] == 24
    investors.forget()


def test_a_thinly_traded_share_has_no_one_year_return_or_price_sentence_N09():
    from app import stock_pages
    flat = {"o": 550.0, "h": 550.0, "l": 550.0, "c": 550.0, "v": 0}
    live = {"o": 100.0, "h": 103.0, "l": 99.0, "c": 102.0, "v": 5000}
    thin = [live] * 5 + [flat] * 25
    assert stock_pages.traded_sessions(thin) == 5 and stock_pages.is_thin(thin)
    assert not stock_pages.is_thin([live] * 30) and stock_pages.traded_sessions([live] * 12) is None       # a new listing is not thin
    assert stock_pages.price_facts([{**live, "t": f"2026-10-{d:02d}"} for d in range(1, 6)] + [{**flat, "t": f"2026-11-{d:02d}"} for d in range(1, 26)]).get("thin_trading")
    facts = {"thin_trading": "x"}
    assert grounding.thin_price_claim("The share price has risen 214.3% over one year.", facts)
    assert not grounding.thin_price_claim("The share price has risen 214.3% over one year.", {})
    assert not grounding.thin_price_claim("Revenue grew 12% to $2.1 billion.", facts)


def test_a_deck_pe_far_from_the_pages_is_held_out_N01():
    from app.intel import theme_data as D
    r = D.validate_row({"symbol": "HEI", "cap": 50900.0, "pe": 23.2}, {"market_cap": 50900.0, "page_cap": 50900.0, "page_pe": 60.6, "pe": 23.2}, None)
    assert r["pe"] is None and "differs from the company page's P/E" in r["pe_flag"]
    r = D.validate_row({"symbol": "HEI", "cap": 50900.0, "pe": 60.0}, {"market_cap": 50900.0, "page_cap": 50900.0, "page_pe": 60.6, "pe": 60.0}, None)
    assert r["pe"] == 60.0 and "pe_flag" not in r
    row = {"market_cap": 50900.0, "price": 364.13, "price_at": "2026-12-02", "pe": 60.6}
    got = D.page_shares({"market_cap": 19600.0, "price": 364.13, "price_at": "2026-12-02", "pe": 23.2}, row)
    assert got["market_cap"] == 50900.0 and got["page_pe"] == 60.6 and got["pe"] == 60.6


def test_one_rounded_gap_in_the_headline_and_the_card_N12():
    from app import library
    from app.engine import verdict
    assert verdict.gap_points(-30.05) == "30.1" and verdict.gap_points(-30.04) == "30.0"
    assert verdict.gap_points(round(-25.19 - 4.86, 2)) == library._gap_points(round(-25.19 - 4.86, 2)) == "30.1"
    h = verdict.fact_headline("luck", [], 20, -25.19, 4.86)
    assert h.startswith("30.1 points behind buy and hold")


def test_the_size_tile_names_members_with_no_market_value_N02():
    from app.intel import theme_data as D
    rows = [{"symbol": "NVDA", "name": "Nvidia", "cap": 3.6e12}, {"symbol": "AVGO", "name": "Broadcom", "cap": 1.0e12},
            {"symbol": "TSM", "name": "TSMC", "cap": None, "abroad": True}]
    size = D.size_section(rows)
    assert size["no_value_n"] == 1 and size["no_value"][0]["name"] == "TSMC" and size["with_value"] == 2


def test_the_screens_roe_says_its_basis_N06():
    from app import screens
    # (changed on purpose, Release 236: one return on equity on every page, on the average of the year's start and end; no second basis to explain)
    assert "last financial year" in screens.RANGES["roe"][2] and "average of the year's start and end" in screens.RANGES["roe"][2] and "same figure on every page" in screens.RANGES["roe"][2]


def test_a_firm_filed_as_an_individual_is_not_a_person_acc126():
    from app import investors
    for n in ("Nksquared", "Abc Capital Advisors", "Xyz Family Office", "Raj Ventures Llp"):
        assert investors.looks_like_firm(n), n
    for n in ("Mahendra Girdharilal Wadhwani", "Radhakishan S Damani", "Vijay Kedia"):
        assert not investors.looks_like_firm(n), n
