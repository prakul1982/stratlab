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


# ---------- wb211: conditions over a column, named ranges, filters, links and charts (a theme's workbook) ----------
def _table():
    b = X.Book()
    s = b.sheet("Rows")
    for i, (part, on, v) in enumerate([("Steel", "Yes", 10.0), ("steel", "Yes", 20.0), ("Steel", "No", 90.0), ("Zinc", "Yes", "n.m."), ("Zinc", "Yes", 7.0),
                                       ("Steel", "Yes", None), ("Steel", "Yes", 40.0)]):
        for c, x in enumerate((part, on, v), 1):
            s.set(1 + i, c, x)
    b.names = {"Part": "'Rows'!$A$1:$A$7", "On": "'Rows'!$B$1:$B$7", "Size": "'Rows'!$C$1:$C$7"}
    return b, s, b.sheet("Sums")


@pytest.mark.parametrize("formula,array,want", [
    ('MEDIAN(IF((Part="Steel")*(On="Yes")*ISNUMBER(Size),Size))', True, 20.0),           # words in any case; "No", words and empty cells left out
    ('MEDIAN(IF((Part="Steel")*(On="Yes"),Size))', True, 15.0),                            # an empty cell taken out of a range is a nil, as in Excel
    ('SUM((Part="Zinc")*ISNUMBER(Size))', True, 1.0),
    ('LARGE(IF(ISNUMBER(Size),Size),2)', True, 40.0),
    ('MIN(IF((On="Yes")*ISNUMBER(Size),Size))', True, 7.0),
    ('MEDIAN(IF(Part="None",Size))', True, X.XErr("#NUM!")),
    ('SUMIFS(Size,Part,"Steel",On,"<>No")', False, 70.0),
    ('COUNTIFS(Part,"Zinc",Size,">5")', False, 1.0),
    ('COUNTIFS(Size,"n.m.")', False, 1.0),
    ("SUBTOTAL(103,Size)", False, 6.0),
    ("SUBTOTAL(109,Size)", False, 167.0),
    ("ROUND(0.01045,4)", False, 0.0105),                                                   # of the fifteen digits a cell holds
    ("Nothing", False, X.XErr("#NAME?")),
])
def test_the_evaluator_reads_conditions_over_a_column_as_excel_does(formula, array, want):
    b, _s, t = _table()
    t.set(1, 1, formula=formula, array=array)
    got = X.evaluate(b)[("Sums", 1, 1)]
    assert got == pytest.approx(want) if isinstance(want, float) else got == want
    # (LibreOffice skips an empty cell there where Excel counts a nil: the workbooks ask ISNUMBER first, so both give one answer)
    if xlsx_recalc.available() and isinstance(want, float) and array and "ISNUMBER" in formula:
        lo = openpyxl.load_workbook(io.BytesIO(xlsx_recalc.recalculated(b.to_bytes(cached=False))), data_only=True)["Sums"]
        assert lo["A1"].value == pytest.approx(want)


def test_a_chart_a_filter_a_link_and_a_list_are_written_as_excel_keeps_them():
    b, s, t = _table()
    s.filter, s.repeat, s.pick, s.bars = "A1:C7", (1, 1), [("B2:B7", ["Yes", "No"])], [("C1:C7", "9DC8F7")]
    s.merges.append("E1:F1")
    s.links.append(("A2", "'Sums'!A1", "Go to Sums"))
    t.charts += [X.Chart(k, f"A {k}", [("Size", "'Rows'!$A$1:$A$7", "'Rows'!$C$1:$C$7", "257DE0", 2.0)], (3, 1), fmt="0.0") for k in ("line", "column", "bar")]
    data = b.to_bytes()
    wb = openpyxl.load_workbook(io.BytesIO(data))
    ws = wb["Rows"]
    assert ws.auto_filter.ref == "A1:C7" and ws.print_title_rows == "$1:$1" and ws.data_validations.dataValidation[0].sqref == "B2:B7"
    assert ws["A2"].hyperlink.location == "'Sums'!A1" and "C1:C7" in [str(r.sqref) for r in ws.conditional_formatting]
    assert wb.defined_names["Size"].attr_text == "'Rows'!$C$1:$C$7"
    assert [type(c).__name__ for c in wb["Sums"]._charts] == ["LineChart", "BarChart", "BarChart"]
    xml = zipfile.ZipFile(io.BytesIO(data)).read("xl/charts/chart1.xml").decode()
    assert xml.count("<c:v>") == 1 + 7 + 5                          # its name, its categories, and the five values that are numbers (words are a gap)


def test_a_long_chain_of_cells_and_a_sum_of_products_are_worked_out():
    """rel217 (a company's DCF sheets): a search of many steps, each on the one before, asked for from its end; SUMPRODUCT over ranges and over the
    sums made of them, words and blanks counting as nil; a circular chain is still a writer's mistake."""
    b = X.Book()
    s = b.sheet("S")
    s.set(1, 1, 1.0)
    for r in range(2, 3001):
        s.set(r, 1, formula=f"IF(ISNUMBER(A{r - 1}),A{r - 1}+1,\"\")")
    assert X.Evaluator(b).cell("S", 3000, 1) == 3000.0
    for i, (x, y) in enumerate(((1.0, 2.0), (3.0, 4.0), ("n.m.", 5.0), (None, 6.0)), 1):
        s.set(i, 3, x)
        s.set(i, 4, y)
    s.set(1, 5, formula="SUMPRODUCT(C1:C4,D1:D4)")
    s.set(2, 5, formula="SUMPRODUCT(D1:D2*(1+0.5)^C1:C2-1)")
    s.set(3, 5, formula="SUMPRODUCT(C1:C2,D1:D3)")
    ev = X.Evaluator(b)
    assert ev.cell("S", 1, 5) == 14.0 and ev.cell("S", 2, 5) == pytest.approx(2 * 1.5 + 4 * 1.5 ** 3 - 2) and ev.cell("S", 3, 5) == X.XErr("#VALUE!")
    s.set(1, 6, formula="F2+1")
    s.set(2, 6, formula="F1+1")
    with pytest.raises(X.FormulaError):
        X.Evaluator(b).cell("S", 1, 6)


@pytest.mark.parametrize("value,fmt,want", [(-1234567.5, "#,##0;[Red]-#,##0", "-1,234,568"), (0.1234, "0.0%;[Red]-0.0%", "12.3%"), (-2.5, '0.00"x";[Red]-0.00"x"', "-2.50x"),
                                            (0.5, "0.0000", "0.5000"), (7, "0", "7"), ("n.m.", "0", "n.m."), (None, "0", "")])
def test_a_number_as_its_format_prints_it(value, fmt, want):
    assert X.shown(value, fmt) == want
