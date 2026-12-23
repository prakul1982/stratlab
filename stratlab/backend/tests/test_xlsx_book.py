"""feat207xls: the styled workbook writer with live formulas (app/xlsx_book.py): its evaluator reads formulas as Excel does (the order of
operations, empty cells, errors, ranges), the file opens in a spreadsheet reader with its formulas, their stored results, styles, frozen
panes and column widths, and LibreOffice, where it is installed, works every formula out to the same answers."""
import io
import zipfile

import openpyxl  # noqa: E402  (the test reader only: the CI installs it beside pytest, tests.yml; the app writes with xlsx_book)
import pytest

from app import xlsx_book as X
from tests import xlsx_recalc


def _book():
    b = X.Book()
    s = b.sheet("Annual P&L")
    t = b.sheet("Ratios")
    s.set(1, 1, 10.0)
    s.set(2, 1, 4.0)
    s.set(3, 1, None, X.Style(fill="EDEDED"))          # a styled empty cell: not stored
    s.set(4, 1, "text")
    s.set(5, 1, -2.5, X.Style(fmt="#,##0;[Red]-#,##0"))
    return b, s, t


@pytest.mark.parametrize("formula,want", [
    ("'Annual P&L'!A1/'Annual P&L'!A2", 2.5),
    ("-2^2+2^3^2", 68.0),                                  # unary minus before ^, ^ left to right (Excel)
    ("1+2*3-4/2", 5.0),
    ("(1+5%)^2", 1.1025),
    ("IF('Annual P&L'!A3>0,1,2)", 2.0),                    # an empty cell is 0 in a comparison with a number
    ("IF(ISNUMBER('Annual P&L'!A3),1,\"blank\")", "blank"),
    ("ISBLANK('Annual P&L'!A3)", True),
    ("AVERAGE('Annual P&L'!A3,'Annual P&L'!A2)", 4.0),     # a referenced empty cell is left out of AVERAGE, as in Excel
    ("SUM('Annual P&L'!A1:A5)", 11.5),                     # a range's text and empty cells are left out
    ("COUNT('Annual P&L'!A1:A5)", 3.0),
    ("MIN('Annual P&L'!A1:A5)", -2.5),
    ("MAX('Annual P&L'!A1:A5)", 10.0),
    ("IFERROR(1/0,\"n.m.\")", "n.m."),
    ("IFERROR('Annual P&L'!A4*2,\"bad\")", "bad"),         # text in arithmetic is #VALUE!
    ("AND('Annual P&L'!A1>2,OR(FALSE,1))", True),
    ("NOT('Annual P&L'!A1=10)", False),
    ("\"a\"&'Annual P&L'!A2&\"b\"", "a4b"),
    ("ROUND(2.345,2)", 2.35),
    ("ROUND(-2.5,0)", -3.0),                               # half away from zero
    ("ABS('Annual P&L'!A5)+SIGN('Annual P&L'!A5)", 1.5),
    ("POWER(4,0.5)", 2.0),
    ("IF(\"abc\"<\"b\",1,0)", 1.0),
])
def test_the_evaluator_reads_formulas_as_excel_does(formula, want):
    b, s, t = _book()
    t.set(1, 1, formula=formula)
    got = X.evaluate(b)[("Ratios", 1, 1)]
    assert got == pytest.approx(want) if isinstance(want, float) else got == want


def test_errors_carry_through_and_a_circular_reference_is_a_writers_mistake():
    b, s, t = _book()
    t.set(1, 1, formula="1/0")
    t.set(2, 1, formula="A1+1")
    t.set(3, 1, formula="(-8)^0.5")
    got = X.evaluate(b)
    assert got[("Ratios", 1, 1)] == X.XErr("#DIV/0!") and got[("Ratios", 2, 1)] == X.XErr("#DIV/0!")
    assert got[("Ratios", 3, 1)] == X.XErr("#NUM!")
    t.set(4, 1, formula="A5")
    t.set(5, 1, formula="A4")
    with pytest.raises(X.FormulaError):
        X.evaluate(b)
    with pytest.raises(X.FormulaError):
        X.parse("FOO(1")


def test_the_file_opens_with_its_formulas_results_styles_frozen_panes_and_widths():
    b, s, t = _book()
    t.set(1, 1, None, X.Style(fmt="0.0%;[Red]-0.0%", bold=True, color="0000FF", fill="FFF2CC"), formula="'Annual P&L'!A1/'Annual P&L'!A2-3")
    t.set(2, 1, formula='IF(1>2,1,"n.m.")')
    t.freeze = (4, 2)
    t.width(1, 44)
    t.heights[2] = 30
    t.merges.append("B2:D2")
    data = b.to_bytes()
    z = zipfile.ZipFile(io.BytesIO(data))
    assert 'fullCalcOnLoad="1"' in z.read("xl/workbook.xml").decode()          # Excel works every formula out again on opening
    wb = openpyxl.load_workbook(io.BytesIO(data))
    assert wb.sheetnames == ["Annual P&L", "Ratios"]
    ws = wb["Ratios"]
    assert ws["A1"].value == "='Annual P&L'!A1/'Annual P&L'!A2-3"             # a live formula, not a pasted number
    c = ws["A1"]
    assert c.number_format == "0.0%;[Red]-0.0%" and c.font.b and c.font.color.rgb == "FF0000FF" and c.fill.fgColor.rgb == "FFFFF2CC"
    assert ws.freeze_panes == "C5" and ws.column_dimensions["A"].width == 44 and ws.row_dimensions[2].height == 30
    assert "B2:D2" in [str(m) for m in ws.merged_cells.ranges]
    cached = openpyxl.load_workbook(io.BytesIO(data), data_only=True)["Ratios"]
    assert cached["A1"].value == pytest.approx(-0.5) and cached["A2"].value == "n.m."      # its stored results, for viewers that never calculate
    assert wb["Annual P&L"]["A5"].number_format == "#,##0;[Red]-#,##0"
    # a sheet's name is unique and within Excel's rules
    used: set = set()
    assert X.sheet_name("A/B: [x]", used) == "A-B- -x-" and X.sheet_name("a/b: [x]", used) == "a-b- -x- 2"


def test_libreoffice_works_every_formula_out_to_the_writers_answers_where_installed():
    """LibreOffice opens the file with no stored results and works every formula out; its answers are the evaluator's. (Where LibreOffice
    is not installed, as on the CI runner, the evaluator's own answers are checked above and in the company workbook's tests.)"""
    b, s, t = _book()
    for i, f in enumerate(["'Annual P&L'!A1/'Annual P&L'!A2", "-2^2+2^3^2", "AVERAGE('Annual P&L'!A3,'Annual P&L'!A2)", 'IFERROR(1/0,"n.m.")',
                           "SUM('Annual P&L'!A1:A5)", "IF(ISNUMBER('Annual P&L'!A3),1,\"\")", "ROUND(-2.5,0)"]):
        t.set(i + 1, 1, formula=f)
    mine = X.evaluate(b)
    if not xlsx_recalc.available():
        assert mine[("Ratios", 2, 1)] == 68.0
        return
    lo = openpyxl.load_workbook(io.BytesIO(xlsx_recalc.recalculated(b.to_bytes(cached=False))), data_only=True)["Ratios"]
    for (sheet, r, c), v in mine.items():
        got = lo.cell(r, c).value
        if isinstance(v, float):
            assert got == pytest.approx(v), (r, c)
        else:
            assert (got or "") == (v or ""), (r, c)
