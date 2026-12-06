"""rev144 (LIVE25 A, 6 Dec): a REIT's dividends set against its FFO, not its earnings after depreciation (Realty Income's read: "the
payout ratio is 222.9% of EPS")."""
import pytest

from app import main  # noqa: F401, I001
from app.intel import ai as A, company, sector_metrics as SM


def _reit(monkeypatch, yield_pct=5.4):
    monkeypatch.setattr(SM, "stored", lambda r, s: {"metrics": {"ffo": {"v": 3860.0, "period": "FY 2025", "basis": "reported"}}})
    c = {"region": "US", "symbol": "O", "market_cap": 5.7e10, "metrics": [{"title": "Per share and returns", "items": [
        {"label": "Div yield", "value": yield_pct, "unit": "%"},
        {"label": "Payout ratio", "value": 222.9, "unit": "%", "note": "$3.25 of dividends a share over $1.46 of earnings a share"}]}]}
    return company.with_sector_panel(c)


def test_a_reit_page_gives_dividends_over_ffo_and_says_why(monkeypatch):
    out = _reit(monkeypatch)
    items = {i["label"]: i for g in out["metrics"] for i in g["items"]}
    pffo = items["P/FFO"]["value"]
    assert items["Dividends / FFO"]["value"] == pytest.approx(round(5.4 * pffo, 1))
    assert "pays from FFO" in items["Dividends / FFO"]["note"] and "see Dividends / FFO" in items["Payout ratio"]["note"]
    assert A.pays_from_ffo(out) and not A.pays_from_ffo({"metrics": []})


def test_no_dividend_no_ffo_cover(monkeypatch):
    out = _reit(monkeypatch, yield_pct=0.0)
    labels = [i["label"] for g in out["metrics"] for i in g["items"]]
    assert "Dividends / FFO" not in labels
    assert next(i for g in out["metrics"] for i in g["items"] if i["label"] == "Payout ratio")["note"].endswith("earnings a share")


def test_a_reit_read_loses_its_payout_of_earnings_clause():
    read = {"summary": "FY25 revenue was $5.75 billion, and the dividend payout ratio is 222.9% of EPS.",
            "bear": ["The payout ratio is 222.9% of EPS of $1.46.", "Interest coverage is 2.02 times."]}
    out = A.without_clauses(read, A.EPS_PAYOUT)
    assert out["summary"] == "FY25 revenue was $5.75 billion." and out["bear"] == ["Interest coverage is 2.02 times."]


def test_too_few_pes_say_nothing_of_peers():
    from app import deck
    val = {"pb": {"median": 1.1, "n": 12, "min": 0.7, "max": 1.5}, "pe": {"median": 9.0, "n": 1}, "peers": {"pe": {"n": 0}}}
    assert deck.descriptive_line(val) == "The theme's own median P/B 1.1x (12 companies, 0.7x to 1.5x)"
    val["pe"] = {"median": 20.0, "n": 17, "min": 10.0, "max": 40.0}
    assert deck.descriptive_line(val).endswith("comparable peers for 0 of the 17 with a P/E, so no relative figure")
