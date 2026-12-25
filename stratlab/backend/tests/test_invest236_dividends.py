"""One rule for a dividend yield, in both markets and on every surface (app/dividends.py): regular dividends only, a special shown apart."""
import re
from pathlib import Path

import pytest

from app import corp_actions, dividends as D, stock_pages
from app.intel import company, theme_data

APP = Path(__file__).parents[1] / "app"
COST = [("2023-12-27", 15.0), ("2024-02-01", 1.02), ("2024-04-25", 1.16), ("2024-07-26", 1.16), ("2024-11-01", 1.16), ("2025-02-07", 1.16), ("2025-05-02", 1.3),
        ("2025-08-01", 1.3), ("2025-10-31", 1.3), ("2026-01-30", 1.3), ("2026-05-01", 1.47), ("2026-07-24", 1.47), ("2026-10-30", 1.47), ("2026-11-24", 30.0)]
CME = [("2025-03-07", 1.25), ("2025-06-09", 1.25), ("2025-09-09", 1.25), ("2025-12-12", 1.25), ("2026-03-10", 7.45), ("2026-06-09", 1.3), ("2026-09-09", 1.3), ("2026-12-11", 1.3)]


def pay(rows):
    return [{"date": d, "amount": a} for d, a in rows]


def us_rows(rows):
    return corp_actions.us_rows("X", {"dividends": pay(rows)})


def test_a_one_off_beside_the_regular_payments_is_special():
    y = D.year(pay(COST), "2026-12-24")
    assert y["regular"] == 5.71 and y["specials"] == [{"date": "2026-11-24", "amount": 30.0}] and y["total"] == 35.71
    assert D.shown(pay(COST), 1050.0, "2026-12-24") == {"div_yield": 0.54, "div_special": 30.0, "div_special_at": "2026-11-24", "div_special_n": 1, "div_rule": D.RULE}


def test_a_special_paid_with_a_regular_one_is_only_the_part_above_it():
    y = D.year(pay(CME), "2026-12-24")
    assert y["regular"] == pytest.approx(5.2) and y["specials"] == [{"date": "2026-03-10", "amount": 6.15}]


@pytest.mark.parametrize("rows", [
    [("2024-05-10", 0.5), ("2024-11-10", 1.6), ("2025-05-10", 0.5), ("2025-11-10", 1.7), ("2026-05-10", 0.55), ("2026-11-10", 1.8)],            # interim and final
    [("2024-06-01", 3.0), ("2025-06-01", 3.0), ("2026-06-01", 12.0)],                                                                         # once a year: no regular one to tell by
    [("2025-02-01", 0.6), ("2025-05-01", 1.9), ("2025-08-01", 0.4), ("2025-11-01", 1.2), ("2026-02-01", 2.6), ("2026-05-01", 0.9), ("2026-08-01", 3.1)],  # varies with profit
    [("2025-08-01", 0.01), ("2025-11-01", 0.01), ("2026-02-01", 0.01), ("2026-05-01", 0.01), ("2026-08-01", 0.08), ("2026-11-01", 0.08)],        # a payment raised for good
    [("2025-11-01", 0.01), ("2026-02-01", 0.01), ("2026-05-01", 0.01), ("2026-08-01", 0.01), ("2026-11-01", 0.08)],                              # ...or only just raised: not judged yet
    [(f"2026-{m:02d}-02", 0.004) for m in range(1, 13)] + [("2026-01-03", 0.048), ("2026-04-08", 0.057), ("2026-07-07", 0.067), ("2026-10-15", 0.073)],        # monthly, and quarterly ones beside
    [("2025-08-22", 0.261), ("2025-11-14", 0.323), ("2026-01-02", 0.247), ("2026-04-24", 0.124), ("2026-06-03", 0.143), ("2026-08-25", 0.53), ("2026-11-20", 0.408)],  # varies: 0.41 comes near 0.53
])
def test_a_payment_that_may_carry_on_is_never_called_special(rows):
    y = D.year(pay(rows), "2026-12-24")
    assert y["special"] == 0 and y["regular"] == y["total"] > 0


def test_the_exchanges_own_word_decides_in_india():
    rows = [{"kind": "dividend", "ex_date": d, "amount": a, "sub": s} for d, a, s in
            (("2026-01-16", 11, "interim"), ("2026-01-16", 46, "special"), ("2026-05-25", 31, "final"), ("2026-07-15", 12, "interim"), ("2025-10-15", 11, "interim"))]
    y = D.year(stock_pages.dividend_list(rows), "2026-10-08")
    assert y["regular"] == 65 and y["specials"] == [{"date": "2026-01-16", "amount": 46}]          # and the final ₹31 beside ₹11 interims stays regular


TCS = [("2025-01-17", "Interim Dividend - Rs 10 Per Share Special Dividend - Rs 66 Per Share"), ("2025-06-04", "Dividend - Rs 30 Per Share"),
       ("2025-07-16", "Interim Dividend - Rs 11 Per Share"), ("2025-10-15", "Interim Dividend - Rs 11 Per Share"),
       ("2026-01-16", "Interim Dividend Rs 11 Per Share/ Special Dividend Rs 46 Per Share"), ("2026-05-25", "Dividend - Rs 31 Per Share"),
       ("2026-07-15", "Interim Dividend - Rs 12 Per Share"), ("2026-10-14", "Interim Dividend - Rs 12 Per Share")]


def test_a_final_dividend_the_exchange_does_not_call_final_is_regular_in_india():
    raw = [{"symbol": "TCS", "subject": s, "exDate": corp_actions.date.fromisoformat(d).strftime("%d-%b-%Y")} for d, s in TCS]
    rows = corp_actions.india_rows(raw)
    y = D.year(stock_pages.dividend_list(rows, restate=True), "2026-12-24")
    assert y["regular"] == 66 and y["specials"] == [{"date": "2026-01-16", "amount": 46}]          # 11 + 31 + 12 + 12
    marked = {r["ex_date"]: r for r in corp_actions.with_specials(rows) if r["ex_date"] == "2026-05-25"}
    assert "pecial" not in marked["2026-05-25"]["text"]


HSBC = [("2024-03-07", 1.55), ("2024-05-09", 1.55), ("2024-08-16", 0.5), ("2024-11-08", 0.5), ("2025-03-07", 1.8), ("2025-05-09", 0.5), ("2025-08-15", 0.5),
        ("2025-11-07", 0.5), ("2026-03-13", 2.25), ("2026-05-15", 0.5), ("2026-08-14", 0.5), ("2026-11-06", 0.5)]
BUCKLE = [("2024-04-12", 0.35), ("2024-07-12", 0.35), ("2024-10-11", 0.35), ("2025-01-15", 2.85), ("2025-04-11", 0.35), ("2025-07-15", 0.35), ("2025-10-15", 0.35),
          ("2026-01-15", 3.35), ("2026-04-15", 0.35), ("2026-07-15", 0.35), ("2026-10-15", 0.35)]


def test_a_larger_payment_made_every_year_is_the_final_and_a_retailers_yearly_extra_is_not():
    y = D.year(pay(HSBC), "2026-12-24")
    assert y["regular"] == 3.75 and not y["specials"]
    y = D.year(pay(BUCKLE), "2026-12-24")
    assert y["regular"] == pytest.approx(1.4) and y["specials"] == [{"date": "2026-01-15", "amount": 3.0}]
    assert [m["date"] for m in D.marked(pay([("2024-01-11", 2.85)] + BUCKLE)) if m["special"]] == ["2024-01-11", "2025-01-15", "2026-01-15"]     # once a year, each year


def test_the_company_page_shows_the_regular_yield_the_special_and_what_the_payout_uses():
    c = {"region": "US", "quote": {"price": 1050.0}, "metrics": [{"title": "Per share", "items": [{"label": "EPS TTM", "value": 21.92}, {"label": "Div yield", "value": 0.55, "unit": "%"},
                                                                                          {"label": "Payout ratio", "value": 172.0, "unit": "%"}]}]}
    got = {i["label"]: i for i in company.with_dividend_yield(c, us_rows(COST), "2026-12-24")["metrics"][0]["items"]}
    assert got["Div yield"]["value"] == 0.54 and "special dividend of $30 (24 Nov 2026)" in got["Div yield"]["note"]
    assert got["Payout ratio"]["value"] == 26.0 and "regular dividends" in got["Payout ratio"]["note"] and "with the special dividend 162.9%" in got["Payout ratio"]["note"]


def test_the_corporate_actions_card_names_it(monkeypatch):
    from datetime import date
    monkeypatch.setattr(corp_actions, "actions_for", lambda *a, **k: us_rows(COST))
    monkeypatch.setattr(corp_actions, "load_cached", lambda r: {"rows": []})
    got = corp_actions.company("US", "X", None, date(2026, 12, 24), fetch=False)
    assert got["past"][0]["label"] == "Special dividend" and got["past"][1]["label"] == "Dividend"
    assert got["dividends_12m"]["amount"] == 35.71 and got["dividends_12m"]["regular"] == 5.71 and "$30 (24 Nov 2026)" in got["dividends_12m"]["special_words"]
    assert D.year(stock_pages.dividend_list(got["past"]), "2026-12-24")["regular"] == 5.71            # the company page reads these rows: the same answer


OLD = {"region": "US", "symbol": "X", "v": stock_pages.FACTS_VERSION, "currency": "USD", "price": 1050.0, "price_at": "2026-12-24", "div_yield": 3.4, "unit": "$ million", "years": [{"year": "Aug 2026"}]}


def test_a_stored_page_is_put_right_from_its_stored_list_with_nothing_read(monkeypatch):
    monkeypatch.setattr(corp_actions, "hist_load", lambda r, s: {"at": "x", "rows": us_rows(COST)})
    f = stock_pages.with_regular_yield("US", "X", OLD)
    assert f["div_yield"] == 0.54 and f["div_special"] == 30.0
    text = dict(stock_pages._stats(f))["Dividend yield"]
    assert text == "0.54%; a special dividend of $30 (24 Nov 2026) is apart"
    later = stock_pages.with_regular_yield("US", "X", {**f, "price_at": "2027-12-24"})                 # the special leaves the 12 months in time
    assert later["div_special"] is None
    monkeypatch.setattr(corp_actions, "hist_load", lambda r, s: (_ for _ in ()).throw(AssertionError("read again")))
    assert stock_pages.with_regular_yield("US", "X", {**f, "div_special": None})["div_yield"] == 0.54


def test_a_theme_takes_the_pages_yield_at_the_same_close():
    f = {"price": 1050.0, "price_at": "2026-12-24", "market_cap": 466000.0, "div_yield": 3.4}
    assert theme_data.page_shares(f, {"price": 1050.0, "price_at": "2026-12-24", "market_cap": 466000.0, "div_yield": 0.54})["div_yield"] == 0.54


def test_no_other_place_adds_up_a_years_dividends():
    """The price job, a served page, a peeked page and a build all go through the rule; no other module divides dividends by a price."""
    src = (APP / "stock_pages.py").read_text()
    assert src.count("with_regular_yield(") == 4                                                      # its definition, both price jobs, peek
    main = (APP / "main.py").read_text()
    assert "stock_pages.with_regular_yield(r, s, f)" in main and main.count("dividends.shown(") == 4
    for p in APP.rglob("*.py"):
        if p.name != "dividends.py":
            assert not re.search(r"special\w* dividends? (?:is|are) (?:counted|included)|specials included", p.read_text()), p


def test_a_home_listing_that_was_busy_is_asked_again_soon(monkeypatch):
    kept = {}
    monkeypatch.setattr(corp_actions._home_fill, "set", lambda k, v, ttl: kept.update({k[0]: ttl}))
    monkeypatch.setattr(corp_actions._home_fill, "get", lambda k: None)

    def busy(symbol, *a):
        if symbol == "E":
            raise RuntimeError("busy")
        return []
    monkeypatch.setattr(corp_actions, "_home_missing", busy)
    for s in ("E", "HSBC"):
        assert corp_actions.home_listing_dividends(s, [], None, corp_actions.date(2026, 12, 24)) == []
    assert kept == {"E": 600, "HSBC": 12 * 3600}
