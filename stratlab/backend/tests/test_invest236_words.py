"""Whose profit a quarter's is, and a holder class that jumps in one quarter: each said by one shared rule, everywhere it shows."""
from pathlib import Path

from app import company_tables as T, holding_moves as HM, stock_pages as sp
from app.intel import grounding as G
from app.profit_words import quarter_note

APP = Path(__file__).resolve().parents[1] / "app"
COLS = ["Sep 2025", "Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"]
BANK = {"cols": COLS, "rows": {"FIIs +": [45.56, 43.87, 34.48, 33.79, 34.68], "DIIs +": [45.06, 46.74, 39.94, 42.32, 41.77], "Government": [0.27, 0.27, 0.22, 0.22, 0.22],
                               "Public +": [9.11, 9.13, 25.36, 23.68, 23.32], "No. of Shareholders": [2020382, 2139595, 2082901, 2104810, 2058795]}}


def _with(**rows):
    return T.holding_quarters({"cols": COLS, "rows": {**BANK["rows"], **rows}})


def test_a_jump_between_classes_is_said_as_likely_with_its_figures():
    note = HM.note(T.holding_quarters(BANK))
    assert "Between Dec 2025 and Mar 2026" in note and "rose from 9.1% to 25.4%" in note and "(FIIs) fell 9.4 points" in note and "(DIIs) fell 6.8 points" in note
    assert "likely" in note
    rows = [{"label": "FIIs", "value": 34.68, "change": -10.88}, {"label": "Public", "value": 23.32, "change": 14.21}]
    assert G.class_move({"rows": rows, "note": note})["classes"] == ["FIIs", "Public"]          # the AI read never calls it selling


def test_it_is_not_said_when_the_figures_do_not_support_it():
    assert HM.note(_with(**{"No. of Shareholders": [2020382, 2139595, 2882901, 2904810, 2958795]})) is None        # new shareholders came: people bought
    assert HM.note(_with(**{"No. of Shareholders": [None] * 5})) is None                                             # not known: nothing claimed
    assert HM.note(_with(**{"Promoters +": [40.0, 40.0, 24.0, 24.0, 24.0]})) is None                                # a promoter's sale
    assert HM.note(_with(**{"Public +": [9.1, 15.1, 25.4, 33.7, 40.3]})) is None                                    # it moves like that every quarter
    block = {"FIIs +": [30.0, 30.0, 20.0, 20.0, 20.0], "DIIs +": [20.0, 20.0, 30.0, 30.0, 30.0], "Public +": [10.0] * 5}
    assert HM.note(_with(**block)) is None                                                                          # funds sold to funds: a trade


def test_the_history_card_and_the_deck_say_it_too():
    v = T.shareholding_view("IN", "X", {"shareholding": BANK}, {"full": True})
    assert v["move_note"] == HM.note(T.holding_quarters(BANK))
    assert "likely a large holder" in HM.deck_note(T.holding_quarters(BANK))


def test_every_table_of_quarters_says_whose_profit_it_is():
    assert "consolidated" in quarter_note("IN", "consolidated") and "minority shareholders" in quarter_note("IN", "consolidated")
    assert "standalone" in quarter_note("IN", "standalone") and quarter_note("US", "consolidated") == "" and quarter_note("IN", None) == ""
    f = {"region": "IN", "basis": "consolidated", "unit": "₹ crore", "quarters": [{"quarter": q, "sales": 100.0, "profit": 10.0} for q in COLS]}
    assert quarter_note("IN", "consolidated") in sp._quarters(f) and "Net profit is" not in sp._quarters({**f, "region": "US"})
    for part in ("intel/company.py", "company_tables.py", "stock_pages.py", "company_subpages.py", "company_engine/docs/sections/statements.py"):
        assert "quarter_note(" in (APP / part).read_text(encoding="utf-8"), part
    assert "statements.whose(ctx)" in (APP / "company_engine/docs/sections/closing.py").read_text(encoding="utf-8")
    for part in ("intel/company.py", "company_tables.py", "company_engine/docs/sections/market.py"):
        assert "holding_moves." in (APP / part).read_text(encoding="utf-8"), part


def test_the_deck_page_says_the_jump_and_passes_its_checks():
    from app.company_engine import contracts as K
    from app.company_engine.docs import deck
    from app.company_engine.gates import run
    from tests.company_engine import fake_company2 as F2
    from tests.depth210_expect import but_for

    def notes(m):
        spec = deck.build(m)
        assert run.docs(m, spec).counts["P0"] == 0 and but_for(run.docs(m, spec)).grade == "A"
        return {b.id: b.how_to_read for s in spec.sections for b in s.blocks}
    m = F2.bank_full()
    assert "likely a large holder" not in notes(m)["holding_bars"] and "Net profit is" in notes(m)["quarters"]
    ends = [q.period_end for q in m.ownership.quarters][-5:]
    qs = [K.OwnershipQuarter(period_end=e, fii=q["fiis"], dii=q["diis"], govt=q["government"], public=q["public"], holders_count=q["shareholders"])
          for e, q in zip(ends, T.holding_quarters(BANK)[-len(ends):])]
    if len(qs) < 3:
        qs = [K.OwnershipQuarter(period_end=e, fii=q["fiis"], dii=q["diis"], govt=q["government"], public=q["public"], holders_count=q["shareholders"])
              for e, q in zip(("2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"), T.holding_quarters(BANK))]
    jumped = m.model_copy(update={"ownership": m.ownership.model_copy(update={"quarters": qs})})
    assert "likely a large holder counted" in notes(jumped)["holding_bars"]
