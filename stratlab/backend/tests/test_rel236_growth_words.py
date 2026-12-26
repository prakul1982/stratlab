"""Release 236 (Microsoft: "sales growth of 21.8%" in the calculator, "profit growth of 8.1%" in its analysis, at one 12% rate, and nothing on either page
said why): each growth today's price needs says what it measures and why the other differs, in one place's words, on every page that shows one."""
import re
from pathlib import Path

import app
from app import data_rules, dcf_inputs

ROOT = Path(app.__file__).parent


def test_each_line_says_its_own_measure_and_the_other_s_with_no_figure_in_it():
    for book in (False, True):
        cash, multiple = data_rules.growth_means("cash", book), data_rules.growth_means("multiple", book)
        assert cash != multiple and "another measure" in cash and "another measure" in multiple
        assert '"What the price assumes"' in cash and '"Value it yourself"' in multiple
        assert ("book value" in cash) == book and not re.search(r"\d", cash + multiple)
    assert "growth in sales" in data_rules.growth_means("cash") and "growth in profit" in data_rules.growth_means("multiple")


def test_the_calculator_the_deck_and_both_excel_sheets_carry_it():
    view = {"symbol": "X", "region": "IN", "currency": "INR", "snapshot": {"price": 100, "market_cap_cr": 1000},
            "numbers": {"unit": "₹ crore", "years": [{"year": "Mar 2026", "sales": 500, "fcf": 40, "worth": 300, "roe": 12}]}}
    assert dcf_inputs.inputs({}, view)["growth_note"] == data_rules.growth_means("cash")
    lender = {**view, "numbers": {**view["numbers"], "bank": True}}
    assert dcf_inputs.inputs({}, lender)["growth_note"] == data_rules.growth_means("cash", book=True)
    # every module of a page, a deck or a sheet that prints a growth the price needs asks for the line
    prints = re.compile(r"assume:growth@|growth today's price needs|today's price assumes", re.I)
    asks = {f.name for f in (ROOT / "company_engine/docs").rglob("*.py") if prints.search(f.read_text()) and "growth_means(" in f.read_text()}
    assert {"assumes.py", "workbook.py", "workbook_dcf.py"} <= asks
    card = (ROOT.parents[1] / "frontend/src/components/company/DcfCard.tsx").read_text()
    assert card.count("opensAt(open.priced") == card.count('data-testid="dcf-growth-note"') == 2      # the cash sums and the book value one
    cash = card.split("function Dcf(")[1].split("function Book(")[0]                 # (changed on purpose, web246: the basic and the full sum are one page)
    assert "isFull ? " in cash and "dcf-growth-note" in cash and "opensAt(open.priced" in cash


def test_a_non_lender_s_other_income_is_named_with_the_one_offs_in_it():
    from app.company_engine.docs import workbook
    from app.company_engine.docs.sections import closing, opening
    assert "one-offs" in data_rules.OTHER_INCOME                         # TCS's −₹124 crore of "Other income": one-off charges are in the line
    assert dict((k, n) for k, n, *_ in opening.FROM_EBITDA)["other_income"] == data_rules.OTHER_INCOME
    assert (data_rules.OTHER_INCOME, "st:other_income") in closing.PL
    for rows in (workbook.PL, workbook.QUARTER_ROWS):
        line = next(r for r in rows if r[0] == "other_income")
        assert line[1] == data_rules.OTHER_INCOME and line[2] == "Other income"          # a lender's is part of its business
