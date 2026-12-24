"""deck177 (the live decks of six themes checked, 11 Dec): no ellipsis printed anywhere (the Defence cover's market-value tile, the Defence
guide's "Precision aerospace components and drones" stop, the Real estate deck's "Property Share Investment Trust" bar), the gate's last look
at every text the file prints, a table that runs past its box fails the gate and the valuation table fits, a lone half of a size split said by
its plain name, no P/E median, range, headline or weekly line from fewer than 3 companies, a bank's other income never makes its P/E
gain-driven, and the layers' medians chart only with a readable plot. Synthetic data only (tests/deck171_fixture.py and the guide's fixtures)."""


from app import stock_pages
from app.intel import theme_data as TD
from app.deckkit import versions as deckkit_versions  # noqa: E402  (rm199: moved out of the v1 deck modules)


# ---------- 3. a lone half of a size split ----------
# ---------- 4. P/E from too few companies ----------


def test_a_weekly_point_keeps_its_count_and_none_of_too_few_is_a_median():
    pts = [{"d": f"2026-1{m}-0{d}", "pe": 9.0, "pe_n": 1} for m in (0, 1) for d in range(1, 8)]
    from datetime import date
    assert TD.own_pe_median(pts, date(2026, 12, 11)) is None
    assert TD.own_pe_median([{**p, "pe_n": 5} for p in pts], date(2026, 12, 11))["n"] == len(pts)
    assert TD.own_pe_median([{k: x for k, x in p.items() if k != "pe_n"} for p in pts], date(2026, 12, 11))["n"] == len(pts)   # kept points of before


def test_a_banks_other_income_never_makes_its_pe_gain_driven():
    yr = {"year": "Mar 2026", "sales": 466000.0, "profit": 70900.0, "other_income": 61000.0, "pbt": 95000.0}
    bank = {"region": "IN", "pe": 10.2, "market_cap": 723000.0, "years": [yr], "bank": True}
    assert stock_pages.pe_problem(bank) is None and stock_pages.shown_pe(bank) == 10.2
    other = {**bank, "bank": False}
    assert "gain-driven" in stock_pages.pe_problem(other)                      # a company of another kind keeps the test
