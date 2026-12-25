"""A beat or a miss is said only when the result and the estimate count earnings the same way (intel/estimates.py), on the company page, in its AI read
and in the results calendar's words."""
import re
from datetime import date
from pathlib import Path

from app import results
from app.intel import estimates as E
from app.intel import grounding, routes

APP = Path(__file__).parents[1] / "app"


def _rows(*r):
    return [{"period": p, "actual": a, "estimate": e, "surprise_pct": 1.0} for p, a, e in r]


COSTCO = _rows(("2026-03-31", 4.58, 4.6516), ("2026-06-30", 4.93, 5.0254), ("2026-09-30", 6.60, 6.6561))
FILED = {"2026-02-15": 4.58, "2026-05-10": 4.93, "2026-08-30": 6.75, "2026-11-22": 5.66}


def test_a_result_the_source_counts_another_way_is_neither_a_beat_nor_a_miss():
    got, basis = E.against_filings(COSTCO, FILED, 8)
    assert basis == "gaap" and [r["compared"] for r in got] == [True, True, False]
    last = got[-1]
    assert last["actual"] == 6.75 and last["source_actual"] == 6.60 and last["surprise_pct"] is None and last["period"] == "2026-08-30"
    assert "6.75" in last["why"] and "6.60" in last["why"] and "aren't compared" in last["why"]
    assert [r["surprise_pct"] for r in got[:2]] == [-1.5, -2.0]                        # 4.58 against 4.65, 4.93 against 5.03


def test_an_adjusted_company_is_compared_on_the_source_basis_with_gaap_apart():
    rows = _rows(("2026-03-31", 1.62, 1.56), ("2026-06-30", 1.87, 1.79), ("2026-09-30", 2.22, 2.14))
    got, basis = E.against_filings(rows, {"2026-01-25": 1.76, "2026-04-26": 2.39, "2026-07-26": 2.46}, 1)
    assert basis == "adjusted" and all(r["compared"] for r in got) and [r["actual"] for r in got] == [1.62, 1.87, 2.22]
    assert [r["surprise_pct"] for r in got] == [3.8, 4.5, 3.7] and [r["gaap"] for r in got] == [1.76, 2.39, 2.46]


def test_with_nothing_filed_to_check_against_nothing_is_said():
    got, basis = E.against_filings(COSTCO, None)
    assert basis is None and not E.compared(got) and len(E.left_out(got)) == 3 and all(r["surprise_pct"] is None for r in got)


def test_the_company_page_uses_the_rule_with_and_without_filed_figures(monkeypatch):
    assert routes.filed_results is E.against_filings
    c = {"symbol": "X", "earnings": COSTCO, "metrics": []}
    for eps_q, want in ((FILED, [True, True, False]), (None, [False] * 3)):
        monkeypatch.setattr(routes, "public_facts", lambda r, s, q=eps_q: {"v": 99, "years": [{"year": "Aug 2026"}], **({"eps_q": q} if q else {})})
        assert [r["compared"] for r in routes.with_filed_results("US", c)["earnings"]] == want


def test_the_ai_read_may_only_count_and_quote_compared_quarters():
    rows, _ = E.against_filings(COSTCO, FILED, 8)
    facts = {"earnings_surprises": E.compared(rows), "earnings_not_compared": E.left_out(rows)}
    ok = grounding.PageFacts(facts, "US", date(2026, 12, 25))._beats_ok
    assert not ok("It missed the estimate in the latest quarter.")
    assert not ok("It beat the consensus estimate in zero of the last three quarters.".replace("zero", "one"))
    assert not ok("EPS came in at $6.60 against an estimate of $6.66.")
    assert ok("EPS came in at $4.58 against an estimate of $4.65.")
    none = grounding.PageFacts({"earnings_surprises": [], "earnings_not_compared": E.left_out(E.against_filings(COSTCO, None)[0])}, "US", date(2026, 12, 25))._beats_ok
    assert not none("It beat the consensus estimate last quarter.") and none("Revenue rose 8% in the year.")


def test_the_ai_facts_and_the_calendar_go_through_the_rule():
    ai = (APP / "intel" / "ai.py").read_text()
    assert 'estimates.compared(c.get("earnings"))' in ai and 'estimates.left_out(c.get("earnings"))' in ai
    assert results.reported({"epsActual": 6.6})[0] == {"label": results.EPS_LABEL, "value": "$6.60"} and results.EPS_LABEL != "EPS"


def test_no_other_place_works_out_a_surprise():
    """Only estimates.py sets a surprise against a filing; the source's own reader builds the rows it is given."""
    users = {p.relative_to(APP).as_posix() for p in APP.rglob("*.py") if re.search(r"surprise_shown\(|\"surprise_pct\":", p.read_text())}
    assert users == {"intel/estimates.py", "intel/company.py"}
