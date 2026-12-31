"""feat207xls: a styled Excel workbook (.xlsx) with live formulas, written with no spreadsheet library (as xlsx_write.py is).

xlsx_write.py writes plain tables of numbers; a company's model needs more: cells that are formulas over other cells (a ratio that
references the statement cells it divides, a growth rate an input cell drives), styles (frozen headers, number formats with negatives in
red, inputs in blue on a highlighted fill, column widths, wrapped notes) and the formulas' results stored beside them.

Every formula is written with the value it gives (its cached value), worked out here by a small evaluator of the formulas this app writes
(`evaluate`): arithmetic, comparisons, text joins, ranges and IF, IFERROR, AND, OR, NOT, ISNUMBER, ISBLANK, ABS, SIGN, SUM, AVERAGE,
MIN, MAX, COUNT, ROUND and POWER; wb211: MEDIAN, LARGE, SUMIFS, COUNTIFS, SUBTOTAL, named ranges and array formulas (a condition over a
column, `Cell.array`). So a file opens with its figures in every viewer (a phone's preview, a mail attachment's quick look,
which never calculate), and Excel and LibreOffice work every formula out again when it is opened (fullCalcOnLoad) and whenever an input is
changed. A test opens the workbook in LibreOffice, has it recalculate everything and checks its answers are these cached values.

wb211 (additive, a theme's workbook): a sheet can carry a filter on its header row, links to other sheets, data bars, a list to pick a
cell's value from, header rows repeated on every printed page, and native charts (`Chart`: columns, bars or lines over ranges of the
workbook, their points stored in the file too); a book can name its ranges (`Book.names`), so a formula reads as words.

rel217 (additive, a company's DCF sheets): SUMPRODUCT, a total's border (a thin line above, a double one below), words that take a colour
when a cell says them (`Sheet.flags`), a footer on every printed page (`Sheet.footer`), and `shown`: a number as its format prints it, so a
column's width is set by the longest figure in it.

val248 (additive, a company's valuation models): QUARTILE and TEXT, and a chart of floating bars (`Chart("range")`): each row's bar from its low
to its high, stacked on a first series that is not drawn.

Coordinates are Excel's own: rows and columns from 1 (`ref(5, 3)` is "C5")."""
from __future__ import annotations

import io
import math
import re
import zipfile
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from statistics import median as _median
from xml.sax.saxutils import escape

from . import memguard

NS = ('xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
MAX_TEXT = 32000


def col_name(col: int) -> str:
    s, c = "", col
    while c:
        c, r = divmod(c - 1, 26)
        s = chr(65 + r) + s
    return s


def ref(row: int, col: int, fixed: bool = False) -> str:
    """"C5" (or "$C$5") for row 5, column 3."""
    return f"${col_name(col)}${row}" if fixed else f"{col_name(col)}{row}"


def col_index(name: str) -> int:
    n = 0
    for ch in name.upper():
        n = n * 26 + ord(ch) - 64
    return n


def quoted(sheet: str) -> str:
    """A sheet's name as a formula writes it: 'Annual P&L'!C5."""
    return "'" + sheet.replace("'", "''") + "'"


def sheet_name(name: str, used: set[str]) -> str:
    """Excel's rules: 31 characters at most, none of []:*?/\\, and unique in the workbook."""
    base = re.sub(r"[\[\]:*?/\\]", "-", name).strip()[:31] or "Sheet"
    out, n = base, 2
    while out.lower() in used:
        out = f"{base[:28]} {n}"
        n += 1
    used.add(out.lower())
    return out


@dataclass(frozen=True)
class Style:
    """How a cell looks. Colours are RGB hex ("1F4E79"); `fmt` is an Excel number format code; `border` "bottom" or "top" (thin), or "total" (rel217:
    thin above, double below)."""
    bold: bool = False
    italic: bool = False
    size: float | None = None
    color: str | None = None
    fill: str | None = None
    fmt: str | None = None
    wrap: bool = False
    align: str | None = None          # left | center | right
    valign: str | None = None         # top | center
    indent: int = 0
    border: str | None = None

    def but(self, **kw) -> "Style":
        return Style(**{**self.__dict__, **kw})


PLAIN = Style()


@dataclass
class Cell:
    value: object = None              # a number, text, True/False or None
    formula: str | None = None        # without its "=" sign
    style: Style = PLAIN
    array: bool = False               # wb211: an array formula ({=...} in Excel): a range in it is worked through value by value


@dataclass
class Chart:
    """wb211: a native chart over the workbook's own cells: "column", "bar" (sideways) or "line". `series`: (name, category range, value
    range, colour, line width in points or None), each range as a formula names it ("'Five years'!$C$6:$G$6"); at a cell (row, col), a
    size in pixels. Columns and bars print each value at their end (in `fmt`, whose zero part is best left empty: a cell of words is drawn
    as nothing, valued nil) in place of a value axis; a line has its axis."""
    kind: str
    title: str
    series: list
    at: tuple[int, int]
    size: tuple[int, int] = (560, 300)
    fmt: str = "General"
    legend: bool = False
    # val248: "range" (sideways floating bars): `series` are stacked, one with no colour is not drawn (it only pushes the next to its start)


@dataclass
class Sheet:
    name: str
    cells: dict = field(default_factory=dict)          # (row, col) -> Cell
    widths: dict = field(default_factory=dict)         # col -> width in characters
    heights: dict = field(default_factory=dict)        # row -> height in points
    freeze: tuple[int, int] | None = None              # (rows, cols) kept in view
    tab: str | None = None
    grid: bool = True
    merges: list = field(default_factory=list)          # "A1:F1"
    # wb211 (additive)
    filter: str | None = None                           # "A5:X184": the header row and its rows, with Excel's filter buttons
    links: list = field(default_factory=list)           # (cell, "'Companies'!A1", tip): a link to a place in this workbook
    bars: list = field(default_factory=list)            # (range, colour): a data bar in each cell, from zero to the range's largest
    pick: list = field(default_factory=list)            # (range, [choices]): a list to pick the cell's value from
    repeat: tuple[int, int] | None = None               # (first, last) row printed again at the top of every page
    one_page: bool = False                              # printed on one page, not one page wide
    tall: bool = False                                  # printed upright: a sheet about as high as it is wide, or higher
    charts: list = field(default_factory=list)          # Chart
    # rel217 (additive)
    flags: list = field(default_factory=list)           # (range, word, colour): the cell's own words in that colour, bold, when it says the word
    footer: str = ""                                    # printed at the foot of every page, with the page's number
    breaks: list = field(default_factory=list)          # rows after which a printed page ends

    def set(self, row: int, col: int, value=None, style: Style = PLAIN, formula: str | None = None, array: bool = False) -> str:
        """Put a value or a formula (`formula`, no "=") in a cell; returns the cell's reference ("C5")."""
        if formula is not None and formula.startswith("="):
            formula = formula[1:]
        self.cells[(row, col)] = Cell(value, formula, style, array)
        return ref(row, col)

    def style(self, row: int, col: int, style: Style) -> None:
        c = self.cells.get((row, col))
        if c is None:
            self.cells[(row, col)] = Cell(None, None, style)
        else:
            c.style = style

    def width(self, col: int, w: float) -> None:
        self.widths[col] = w


class Book:
    def __init__(self) -> None:
        self.sheets: list[Sheet] = []
        self._used: set[str] = set()
        self.names: dict[str, str] = {}          # wb211: a range's name -> the range ("Revenue" -> "'Companies'!$F$6:$F$184")

    def sheet(self, name: str, tab: str | None = None) -> Sheet:
        s = Sheet(sheet_name(name, self._used), tab=tab)
        self.sheets.append(s)
        return s

    def get(self, name: str) -> Sheet | None:
        return next((s for s in self.sheets if s.name == name), None)

    # ---------- the formulas' results ----------
    def calculate(self) -> None:
        """Work every formula out (evaluate) and keep its result as the cell's value (what the file stores beside the formula)."""
        ev = Evaluator(self)
        for s in self.sheets:
            for (r, c), cell in s.cells.items():
                if cell.formula is not None:
                    cell.value = ev.cell(s.name, r, c)
        for s in self.sheets:
            for cell in s.cells.values():
                if (f := small_times(cell.style.fmt, cell.value)) != cell.style.fmt:
                    cell.style = cell.style.but(fmt=f)

    def to_bytes(self, cached: bool = True) -> bytes:
        """The workbook's file. `cached` False leaves the formulas' results out (a test's check that another program works them out)."""
        if cached:
            self.calculate()
        st = _Styles()
        out = io.BytesIO()
        drawn = [s for s in self.sheets if s.charts]
        charts = [c for s in drawn for c in s.charts]
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            n = len(self.sheets)
            z.writestr("[Content_Types].xml", HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                       '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                       '<Default Extension="xml" ContentType="application/xml"/>'
                       '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                       '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                       '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
                       + "".join(f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                                 for i in range(n))
                       + "".join(f'<Override PartName="/xl/drawings/drawing{i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.drawing+xml"/>'
                                 for i in range(len(drawn)))
                       + "".join(f'<Override PartName="/xl/charts/chart{i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>'
                                 for i in range(len(charts))) + "</Types>")
            z.writestr("_rels/.rels", HEAD + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                       '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
                       '</Relationships>')
            z.writestr("docProps/core.xml", HEAD + '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                       'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:creator>StratLab</dc:creator></cp:coreProperties>')
            z.writestr("xl/workbook.xml", HEAD + f'<workbook {NS}><bookViews><workbookView activeTab="0"/></bookViews><sheets>'
                       + "".join(f'<sheet name="{escape(s.name, {chr(34): "&quot;"})}" sheetId="{i + 1}" r:id="rId{i + 1}"/>'
                                 for i, s in enumerate(self.sheets))
                       + "</sheets>" + self._names_xml() + '<calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>')
            z.writestr("xl/_rels/workbook.xml.rels", HEAD + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       + "".join(f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i + 1}.xml"/>'
                                 for i in range(n))
                       + f'<Relationship Id="rId{n + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
            st.dxfs = list(dict.fromkeys(color for s in self.sheets for _at, _word, color in s.flags))
            bodies = [_sheet_xml(s, st, i == 0, cached) for i, s in enumerate(self.sheets)]
            self._draw(z, drawn)
            z.writestr("xl/styles.xml", st.xml())
            for i, b in enumerate(bodies):
                z.writestr(f"xl/worksheets/sheet{i + 1}.xml", b)
        return out.getvalue()

    def _names_xml(self) -> str:
        """The named ranges, each sheet's filter and the rows it prints on every page (Excel keeps the last two as names too)."""
        xs = [f'<definedName name="{escape(k)}">{escape(v)}</definedName>' for k, v in self.names.items()]
        for i, s in enumerate(self.sheets):
            if s.filter:
                a, _, b = s.filter.partition(":")
                at = ":".join("$" + re.sub(r"(\d+)", r"$\1", x) for x in (a, b))
                xs.append(f'<definedName name="_xlnm._FilterDatabase" localSheetId="{i}" hidden="1">{escape(quoted(s.name))}!{at}</definedName>')
            if s.repeat:
                xs.append(f'<definedName name="_xlnm.Print_Titles" localSheetId="{i}">{escape(quoted(s.name))}!${s.repeat[0]}:${s.repeat[1]}</definedName>')
        return f'<definedNames>{"".join(xs)}</definedNames>' if xs else ""

    def _draw(self, z, drawn: list) -> None:
        """Each sheet's charts: its drawing (where each stands) and a file for each chart."""
        rel = 'xmlns="http://schemas.openxmlformats.org/package/2006/relationships"'
        base = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        ev, k = Evaluator(self), 0
        for i, s in enumerate(drawn):
            z.writestr(f"xl/worksheets/_rels/sheet{self.sheets.index(s) + 1}.xml.rels",
                       HEAD + f'<Relationships {rel}><Relationship Id="rId1" Type="{base}/drawing" Target="../drawings/drawing{i + 1}.xml"/></Relationships>')
            z.writestr(f"xl/drawings/drawing{i + 1}.xml", HEAD + _drawing_xml(s.charts))
            z.writestr(f"xl/drawings/_rels/drawing{i + 1}.xml.rels", HEAD + f"<Relationships {rel}>" + "".join(
                f'<Relationship Id="rId{j + 1}" Type="{base}/chart" Target="../charts/chart{k + j + 1}.xml"/>' for j in range(len(s.charts))) + "</Relationships>")
            for c in s.charts:
                k += 1
                z.writestr(f"xl/charts/chart{k}.xml", HEAD + _chart_xml(c, ev, s.name))


# ---------- charts (wb211) ----------
_DML = "http://schemas.openxmlformats.org/drawingml/2006"
EMU = 9525                        # a pixel
CHART_INK, CHART_GRID = "5F6B7A", "E3E7EC"


def _drawing_xml(charts: list) -> str:
    out = []
    for i, c in enumerate(charts):
        out.append(f'<xdr:oneCellAnchor><xdr:from><xdr:col>{c.at[1] - 1}</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>{c.at[0] - 1}</xdr:row>'
                   f'<xdr:rowOff>0</xdr:rowOff></xdr:from><xdr:ext cx="{c.size[0] * EMU}" cy="{c.size[1] * EMU}"/><xdr:graphicFrame macro=""><xdr:nvGraphicFramePr>'
                   f'<xdr:cNvPr id="{i + 2}" name="Chart {i + 1}" descr="{escape(c.title, {chr(34): "&quot;"})}"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr>'
                   '<xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>'
                   f'<a:graphic><a:graphicData uri="{_DML}/chart"><c:chart xmlns:c="{_DML}/chart" r:id="rId{i + 1}"/></a:graphicData></a:graphic>'
                   "</xdr:graphicFrame><xdr:clientData/></xdr:oneCellAnchor>")
    return (f'<xdr:wsDr xmlns:xdr="{_DML}/spreadsheetDrawing" xmlns:a="{_DML}/main" '
            f'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">{"".join(out)}</xdr:wsDr>')


def _tx_pr(size: int, bold: bool = False, color: str = CHART_INK) -> str:
    return (f'<c:txPr><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr sz="{size * 100}" b="{int(bold)}"><a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
            '</a:defRPr></a:pPr><a:endParaRPr lang="en-US"/></a:p></c:txPr>')


def _labels(code: str) -> str:
    """Each column's or bar's value at its end."""
    off = "".join(f'<c:{k} val="0"/>' for k in ("showCatName", "showSerName", "showPercent", "showBubbleSize"))
    return (f'<c:dLbls><c:numFmt formatCode="{escape(code, {chr(34): "&quot;"})}" sourceLinked="0"/><c:spPr><a:noFill/><a:ln><a:noFill/></a:ln></c:spPr>{_tx_pr(9)}'
            f'<c:dLblPos val="outEnd"/><c:showLegendKey val="0"/><c:showVal val="1"/>{off}</c:dLbls>')


def _points(cats: str, vals: str, fmt: str, ev: "Evaluator", here: str) -> str:
    """A series' names and values: its ranges, and their points kept beside them."""
    cv, vv = ev.rng(cats, here), ev.rng(vals, here)
    return (f'<c:cat><c:strRef><c:f>{escape(cats)}</c:f><c:strCache><c:ptCount val="{len(cv)}"/>'
            + "".join(f'<c:pt idx="{j}"><c:v>{_text(_join(v))}</c:v></c:pt>' for j, v in enumerate(cv) if v is not None) + "</c:strCache></c:strRef></c:cat>"
            f'<c:val><c:numRef><c:f>{escape(vals)}</c:f><c:numCache><c:formatCode>{escape(fmt)}</c:formatCode><c:ptCount val="{len(vv)}"/>'
            + "".join(f'<c:pt idx="{j}"><c:v>{float(v)!r}</c:v></c:pt>' for j, v in enumerate(vv)
                      if isinstance(v, (int, float)) and not isinstance(v, bool)) + "</c:numCache></c:numRef></c:val>")


def _title_xml(c: Chart, ev: "Evaluator", here: str) -> str:
    """A chart's title: its words, or ("='Sheet'!$A$1") the words a cell holds, which follow the cell."""
    if c.title.startswith("="):
        said = ev.ev(parse(c.title[1:]), here)
        return (f'<c:title><c:tx><c:strRef><c:f>{_text(c.title[1:])}</c:f><c:strCache><c:ptCount val="1"/><c:pt idx="0"><c:v>{_text(str(said or ""))}</c:v></c:pt></c:strCache>'
                '</c:strRef></c:tx><c:overlay val="0"/><c:txPr><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr sz="1100" b="1"><a:solidFill><a:srgbClr val="1F3A5F"/></a:solidFill>'
                '</a:defRPr></a:pPr><a:endParaRPr lang="en-US"/></a:p></c:txPr></c:title>')
    return (f'<c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr sz="1100" b="1"/></a:pPr><a:r><a:rPr lang="en-US" sz="1100" b="1">'
            f'<a:solidFill><a:srgbClr val="1F3A5F"/></a:solidFill></a:rPr><a:t>{_text(c.title)}</a:t></a:r></a:p></c:rich></c:tx><c:overlay val="0"/></c:title>')


def _range_xml(c: Chart, ev: "Evaluator", here: str) -> str:
    """val248: sideways floating bars (a valuation's football field, a one-at-a-time table's tornado): one stack a row on one pair of axes, which every
    spreadsheet program draws the same (a line laid over sideways bars, or a second pair of axes, is drawn differently by each). A mark on every row,
    such as today's price, is a thin piece of the stack."""
    grid = f'<a:ln w="6350"><a:solidFill><a:srgbClr val="{CHART_GRID}"/></a:solidFill></a:ln>'
    sers = []
    for i, (name, cats, vals, color, _w) in enumerate(c.series):
        look = f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>' if color else "<a:noFill/>"
        sers.append(f'<c:ser><c:idx val="{i}"/><c:order val="{i}"/><c:tx><c:v>{_text(name)}</c:v></c:tx><c:spPr>{look}<a:ln><a:noFill/></a:ln></c:spPr>'
                    f'<c:invertIfNegative val="0"/>{_points(cats, vals, c.fmt, ev, here)}</c:ser>')
    plot = (f'<c:barChart><c:barDir val="bar"/><c:grouping val="stacked"/><c:varyColors val="0"/>{"".join(sers)}<c:gapWidth val="40"/><c:overlap val="100"/>'
            '<c:axId val="1"/><c:axId val="2"/></c:barChart>')
    axes = ('<c:catAx><c:axId val="1"/><c:scaling><c:orientation val="maxMin"/></c:scaling><c:delete val="0"/><c:axPos val="l"/>'
            '<c:numFmt formatCode="General" sourceLinked="0"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="low"/>'
            f'<c:spPr>{grid}</c:spPr>{_tx_pr(9)}<c:crossAx val="2"/><c:crosses val="autoZero"/><c:auto val="0"/><c:lblAlgn val="ctr"/>'
            '<c:lblOffset val="100"/><c:noMultiLvlLbl val="1"/></c:catAx>'
            '<c:valAx><c:axId val="2"/><c:scaling><c:orientation val="minMax"/><c:min val="0"/></c:scaling><c:delete val="0"/><c:axPos val="b"/>'
            f'<c:majorGridlines><c:spPr>{grid}</c:spPr></c:majorGridlines><c:numFmt formatCode="{escape(c.fmt, {chr(34): "&quot;"})}" sourceLinked="0"/>'
            '<c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="nextTo"/><c:spPr><a:ln><a:noFill/></a:ln></c:spPr>'
            f'{_tx_pr(9)}<c:crossAx val="1"/><c:crosses val="max"/><c:crossBetween val="between"/></c:valAx>')
    return (f'<c:chartSpace xmlns:c="{_DML}/chart" xmlns:a="{_DML}/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<c:roundedCorners val="0"/><c:chart>{_title_xml(c, ev, here)}<c:autoTitleDeleted val="0"/><c:plotArea><c:layout/>{plot}{axes}</c:plotArea>'
            '<c:plotVisOnly val="0"/><c:dispBlanksAs val="gap"/></c:chart>'
            f'<c:spPr><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill>{grid}</c:spPr></c:chartSpace>')


def _chart_xml(c: Chart, ev: "Evaluator", here: str) -> str:
    """One chart: thin marks, one value axis from zero for columns and bars, a light grid, its points kept beside its ranges."""
    if c.kind == "range":
        return _range_xml(c, ev, here)
    line = c.kind == "line"
    sers = []
    for i, (name, cats, vals, color, width) in enumerate(c.series):
        fill = f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
        look = (f'<c:spPr><a:ln w="{int((width or 2) * 12700)}" cap="rnd">{fill}<a:round/></a:ln></c:spPr><c:marker><c:symbol val="circle"/><c:size val="5"/>'
                f'<c:spPr>{fill}<a:ln w="9525"><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill></a:ln></c:spPr></c:marker>' if line
                else f'<c:spPr>{fill}</c:spPr><c:invertIfNegative val="0"/>{_labels(c.fmt)}')
        sers.append(f'<c:ser><c:idx val="{i}"/><c:order val="{i}"/><c:tx><c:v>{_text(name)}</c:v></c:tx>{look}{_points(cats, vals, c.fmt, ev, here)}'
                    + ('<c:smooth val="0"/>' if line else "") + "</c:ser>")
    if line:
        plot = f'<c:lineChart><c:grouping val="standard"/><c:varyColors val="0"/>{"".join(sers)}<c:marker val="1"/><c:axId val="1"/><c:axId val="2"/></c:lineChart>'
    else:
        plot = (f'<c:barChart><c:barDir val="{"bar" if c.kind == "bar" else "col"}"/><c:grouping val="clustered"/><c:varyColors val="0"/>{"".join(sers)}'
                '<c:gapWidth val="60"/><c:axId val="1"/><c:axId val="2"/></c:barChart>')
    side = c.kind == "bar"
    # a bar below nil: room at the left for its value, clear of the names there
    nums = [v for s in c.series for v in ev.rng(s[2], here) if isinstance(v, (int, float)) and not isinstance(v, bool)] if side else []
    low = f'<c:min val="{min(nums) - 0.12 * (max(max(nums), 0) - min(nums))!r}"/>' if nums and min(nums) < 0 else ""
    grid = f'<a:ln w="6350"><a:solidFill><a:srgbClr val="{CHART_GRID}"/></a:solidFill></a:ln>'
    cat_ax = (f'<c:catAx><c:axId val="1"/><c:scaling><c:orientation val="{"maxMin" if side else "minMax"}"/></c:scaling><c:delete val="0"/>'
              f'<c:axPos val="{"l" if side else "b"}"/><c:numFmt formatCode="General" sourceLinked="0"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/>'
              f'<c:tickLblPos val="low"/><c:spPr>{grid}</c:spPr>{_tx_pr(9)}<c:crossAx val="2"/><c:crosses val="autoZero"/><c:auto val="0"/>'
              '<c:lblAlgn val="ctr"/><c:lblOffset val="100"/><c:noMultiLvlLbl val="1"/></c:catAx>')
    val_ax = (f'<c:valAx><c:axId val="2"/><c:scaling><c:orientation val="minMax"/>{low}</c:scaling><c:delete val="{int(not line)}"/><c:axPos val="{"b" if side else "l"}"/>'
              + (f'<c:majorGridlines><c:spPr>{grid}</c:spPr></c:majorGridlines>' if line else "") + f'<c:numFmt formatCode="{escape(c.fmt, {chr(34): "&quot;"})}" sourceLinked="0"/>'
              f'<c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="nextTo"/><c:spPr><a:ln><a:noFill/></a:ln></c:spPr>{_tx_pr(9)}'
              f'<c:crossAx val="1"/><c:crosses val="{"max" if side else "autoZero"}"/><c:crossBetween val="between"/></c:valAx>')
    # sideways bars leave room at the right for the longest one's value
    room = ('<c:layout><c:manualLayout><c:layoutTarget val="outer"/><c:xMode val="edge"/><c:yMode val="edge"/><c:x val="0.01"/><c:y val="0.13"/>'
            '<c:w val="0.88"/><c:h val="0.84"/></c:manualLayout></c:layout>') if side else "<c:layout/>"
    legend = f'<c:legend><c:legendPos val="b"/><c:overlay val="0"/>{_tx_pr(9)}</c:legend>' if c.legend else ""
    return (f'<c:chartSpace xmlns:c="{_DML}/chart" xmlns:a="{_DML}/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<c:roundedCorners val="0"/><c:chart>{_title_xml(c, ev, here)}<c:autoTitleDeleted val="0"/><c:plotArea>{room}{plot}{cat_ax}{val_ax}</c:plotArea>{legend}'
            '<c:plotVisOnly val="0"/><c:dispBlanksAs val="gap"/></c:chart>'
            f'<c:spPr><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:ln w="6350"><a:solidFill><a:srgbClr val="{CHART_GRID}"/></a:solidFill></a:ln></c:spPr>'
            "</c:chartSpace>")


# ---------- styles ----------
class _Styles:
    def __init__(self) -> None:
        self.fonts = ['<font><sz val="11"/><name val="Calibri"/></font>']
        self.fills = ['<fill><patternFill patternType="none"/></fill>', '<fill><patternFill patternType="gray125"/></fill>']
        self.borders = ["<border><left/><right/><top/><bottom/><diagonal/></border>"]
        self.fmts: list[str] = []
        self.xfs = ['<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>']
        self._by: dict[Style, int] = {}
        self.dxfs: list[str] = []                        # rel217: the colours of the sheets' flags

    def _font(self, s: Style) -> int:
        x = ("<font>" + ("<b/>" if s.bold else "") + ("<i/>" if s.italic else "") + f'<sz val="{s.size or 11}"/>'
             + (f'<color rgb="FF{s.color}"/>' if s.color else "") + '<name val="Calibri"/></font>')
        if x not in self.fonts:
            self.fonts.append(x)
        return self.fonts.index(x)

    def _fill(self, s: Style) -> int:
        if not s.fill:
            return 0
        x = f'<fill><patternFill patternType="solid"><fgColor rgb="FF{s.fill}"/><bgColor indexed="64"/></patternFill></fill>'
        if x not in self.fills:
            self.fills.append(x)
        return self.fills.index(x)

    def _border(self, s: Style) -> int:
        if not s.border:
            return 0
        side = '<{0} style="thin"><color rgb="FF9AA5B1"/></{0}>'
        parts = "".join(side.format(k) if k == s.border else f"<{k}/>" for k in ("left", "right", "top", "bottom"))
        if s.border == "total":
            parts = "<left/><right/>" + side.format("top") + side.format("bottom").replace("thin", "double")
        x = f"<border>{parts}<diagonal/></border>"
        if x not in self.borders:
            self.borders.append(x)
        return self.borders.index(x)

    def _fmt(self, s: Style) -> int:
        if not s.fmt:
            return 0
        if s.fmt not in self.fmts:
            self.fmts.append(s.fmt)
        return 164 + self.fmts.index(s.fmt)

    def index(self, s: Style) -> int:
        if s in self._by:
            return self._by[s]
        f, fi, b, n = self._font(s), self._fill(s), self._border(s), self._fmt(s)
        # every cell centred top to bottom unless its style says otherwise, so a figure sits level with a wrapped note beside it
        al = ("<alignment" + (f' horizontal="{s.align}"' if s.align else "") + f' vertical="{s.valign or "center"}"'
              + (' wrapText="1"' if s.wrap else "") + (f' indent="{s.indent}"' if s.indent else "") + "/>")
        x = (f'<xf numFmtId="{n}" fontId="{f}" fillId="{fi}" borderId="{b}" xfId="0"' + (' applyNumberFormat="1"' if n else "")
             + (' applyFont="1"' if f else "") + (' applyFill="1"' if fi else "") + (' applyBorder="1"' if b else "")
             + (' applyAlignment="1">' + al + "</xf>" if al else "/>"))
        self.xfs.append(x)
        self._by[s] = len(self.xfs) - 1
        return self._by[s]

    def xml(self) -> str:
        fm = (f'<numFmts count="{len(self.fmts)}">' + "".join(f'<numFmt numFmtId="{164 + i}" formatCode="{escape(c, {chr(34): "&quot;"})}"/>'
                                                             for i, c in enumerate(self.fmts)) + "</numFmts>") if self.fmts else ""
        return (HEAD + '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">' + fm
                + f'<fonts count="{len(self.fonts)}">{"".join(self.fonts)}</fonts>'
                + f'<fills count="{len(self.fills)}">{"".join(self.fills)}</fills>'
                + f'<borders count="{len(self.borders)}">{"".join(self.borders)}</borders>'
                + '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                + f'<cellXfs count="{len(self.xfs)}">{"".join(self.xfs)}</cellXfs>'
                # the named "Normal" style: without it Excel readers warn "Workbook contains no default style" (DH-013)
                + '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
                + (f'<dxfs count="{len(self.dxfs)}">' + "".join(f'<dxf><font><b/><color rgb="FF{c}"/></font></dxf>' for c in self.dxfs) + "</dxfs>"
                   if self.dxfs else '<dxfs count="0"/>') + '<tableStyles count="0"/></styleSheet>')


def _text(v) -> str:
    return escape(_BAD.sub("", str(v)))[:MAX_TEXT]


def _cell_xml(r: int, c: int, cell: Cell, s: int, cached: bool) -> str:
    at = f'r="{ref(r, c)}"' + (f' s="{s}"' if s else "")
    v = cell.value
    if cell.formula is not None:
        f = f'<f t="array" ref="{ref(r, c)}">{escape(cell.formula)}</f>' if cell.array else f"<f>{escape(cell.formula)}</f>"
        if not cached:
            return f"<c {at}>{f}</c>"
        if isinstance(v, XErr):
            return f'<c {at} t="e">{f}<v>{escape(v.code)}</v></c>'
        if isinstance(v, bool):
            return f'<c {at} t="b">{f}<v>{int(v)}</v></c>'
        if isinstance(v, (int, float)) and math.isfinite(v):
            return f"<c {at}>{f}<v>{float(v)!r}</v></c>"
        return f'<c {at} t="str">{f}<v>{_text("" if v is None else v)}</v></c>'
    if v is None or v == "":
        return f"<c {at}/>" if s else ""
    if isinstance(v, bool):
        return f'<c {at} t="b"><v>{int(v)}</v></c>'
    if isinstance(v, (int, float)):
        if not math.isfinite(v):
            return f"<c {at}/>" if s else ""
        return f"<c {at}><v>{float(v)!r}</v></c>" if isinstance(v, float) else f"<c {at}><v>{v}</v></c>"
    return f'<c {at} t="inlineStr"><is><t xml:space="preserve">{_text(v)}</t></is></c>'


def _sheet_xml(sh: Sheet, st: _Styles, first: bool, cached: bool) -> str:
    rows: dict[int, list] = {}
    for (r, c), cell in sh.cells.items():
        rows.setdefault(r, []).append((c, cell))
    body = []
    for r in sorted(rows):
        cells = "".join(_cell_xml(r, c, cell, st.index(cell.style), cached) for c, cell in sorted(rows[r], key=lambda t: t[0]))
        ht = sh.heights.get(r)
        body.append(f'<row r="{r}"' + (f' ht="{ht}" customHeight="1"' if ht else "") + f">{cells}</row>")
    pane = ""
    if sh.freeze and (sh.freeze[0] or sh.freeze[1]):
        fr, fc = sh.freeze
        tl = ref(fr + 1, fc + 1)
        act = "bottomRight" if fr and fc else "bottomLeft" if fr else "topRight"
        pane = (f'<pane{f" xSplit={chr(34)}{fc}{chr(34)}" if fc else ""}{f" ySplit={chr(34)}{fr}{chr(34)}" if fr else ""} topLeftCell="{tl}" '
                f'activePane="{act}" state="frozen"/><selection pane="{act}" activeCell="{tl}" sqref="{tl}"/>')
    view = (f'<sheetViews><sheetView workbookViewId="0"{" tabSelected=" + chr(34) + "1" + chr(34) if first else ""}'
            f'{" showGridLines=" + chr(34) + "0" + chr(34) if not sh.grid else ""}>{pane}</sheetView></sheetViews>')
    # printed landscape (upright where the sheet says so), one page wide (as many pages down as it takes)
    pr = f'<sheetPr>{f"<tabColor rgb={chr(34)}FF{sh.tab}{chr(34)}/>" if sh.tab else ""}<pageSetUpPr fitToPage="1"/></sheetPr>'
    cols = "".join(f'<col min="{c}" max="{c}" width="{w}" customWidth="1"/>' for c, w in sorted(sh.widths.items()))
    merges = (f'<mergeCells count="{len(sh.merges)}">' + "".join(f'<mergeCell ref="{m}"/>' for m in sh.merges) + "</mergeCells>") if sh.merges else ""
    return (HEAD + f"<worksheet {NS}>{pr}{view}" + '<sheetFormatPr defaultRowHeight="15"/>' + (f"<cols>{cols}</cols>" if cols else "")
            + f'<sheetData>{"".join(body)}</sheetData>' + (f'<autoFilter ref="{sh.filter}"/>' if sh.filter else "") + merges + _extras_xml(sh, st.dxfs)
            + '<pageMargins left="0.4" right="0.4" top="0.5" bottom="0.5" header="0.3" footer="0.3"/>'
            + '<pageSetup paperSize="9" orientation="' + ("portrait" if sh.tall else "landscape") + '" fitToWidth="1" fitToHeight="' + str(int(sh.one_page)) + '"/>'
            + (f'<headerFooter><oddFooter>&amp;L&amp;8{_text(sh.footer.replace("&", "&&"))}&amp;R&amp;8Page &amp;P of &amp;N</oddFooter></headerFooter>' if sh.footer else "")
            + (f'<rowBreaks count="{len(sh.breaks)}" manualBreakCount="{len(sh.breaks)}">' + "".join(f'<brk id="{r}" max="16383" man="1"/>' for r in sh.breaks)
               + "</rowBreaks>" if sh.breaks else "")
            + ('<drawing r:id="rId1"/>' if sh.charts else "")
            + "</worksheet>")


def _extras_xml(sh: Sheet, dxfs: list[str] = ()) -> str:
    """A sheet's data bars, lists to pick from and links (wb211), in the order the file format asks for."""
    q = {chr(34): "&quot;"}
    out = [f'<conditionalFormatting sqref="{at}"><cfRule type="dataBar" priority="{i + 1}"><dataBar><cfvo type="num" val="0"/><cfvo type="max"/>'
           f'<color rgb="FF{color}"/></dataBar></cfRule></conditionalFormatting>' for i, (at, color) in enumerate(sh.bars)]
    out += [f'<conditionalFormatting sqref="{at}"><cfRule type="cellIs" dxfId="{dxfs.index(color)}" priority="{len(sh.bars) + i + 1}" operator="equal">'
            f'<formula>"{escape(word, q)}"</formula></cfRule></conditionalFormatting>' for i, (at, word, color) in enumerate(sh.flags)]
    if sh.pick:
        out.append(f'<dataValidations count="{len(sh.pick)}">' + "".join(
            f'<dataValidation type="list" allowBlank="1" showErrorMessage="1" sqref="{at}"><formula1>"{escape(",".join(xs), q)}"</formula1></dataValidation>'
            for at, xs in sh.pick) + "</dataValidations>")
    if sh.links:
        out.append("<hyperlinks>" + "".join(f'<hyperlink ref="{at}" location="{escape(to, q)}" tooltip="{escape(tip, q)}" display="{escape(tip, q)}"/>'
                                            for at, to, tip in sh.links) + "</hyperlinks>")
    return "".join(out)


# ---------- the evaluator ----------
class XErr:
    """An Excel error value (#DIV/0!, #VALUE!, #NUM!, #REF!, #NAME?): carried through arithmetic as Excel does."""
    __slots__ = ("code",)

    def __init__(self, code: str) -> None:
        self.code = code

    def __eq__(self, o) -> bool:
        return isinstance(o, XErr) and o.code == self.code

    def __hash__(self) -> int:
        return hash(self.code)

    def __repr__(self) -> str:
        return self.code


class FormulaError(ValueError):
    """A formula the evaluator cannot read (a writer's mistake: the tests make every formula of a workbook readable)."""


_TOK = re.compile(r"""\s*(?:
    (?P<num>\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)
  | (?P<str>"(?:[^"]|"")*")
  | (?P<ref>(?:(?:'(?:[^']|'')+'|[A-Za-z_][A-Za-z0-9_ .]*?)!)?\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}\$?\d+)?)(?![A-Za-z0-9_(])
  | (?P<fn>[A-Z][A-Z0-9.]*)\s*\(
  | (?P<bool>TRUE|FALSE)\b
  | (?P<name>[A-Za-z_][A-Za-z0-9_]*)(?![A-Za-z0-9_(!])
  | (?P<op><=|>=|<>|[-+*/^&=<>(),:%])
)""", re.X)
_CELL = re.compile(r"\$?([A-Z]{1,3})\$?(\d+)")


def tokens(f: str) -> list[tuple[str, str]]:
    out, i = [], 0
    while i < len(f):
        if f[i:].strip() == "":
            break
        m = _TOK.match(f, i)
        if not m or m.end() == i:
            raise FormulaError(f"cannot read {f!r} at {f[i:i + 20]!r}")
        kind = m.lastgroup
        out.append((kind, m.group(kind)))
        i = m.end()
    return out


class _Parser:
    """A Pratt parser over `tokens`: comparison < & < + - < * / < ^ < unary minus < % (Excel's order)."""
    BIN = {"=": 1, "<>": 1, "<": 1, ">": 1, "<=": 1, ">=": 1, "&": 2, "+": 3, "-": 3, "*": 4, "/": 4, "^": 5}

    def __init__(self, toks: list) -> None:
        self.t, self.i = toks, 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def take(self):
        tok = self.peek()
        self.i += 1
        return tok

    def expr(self, bp: int = 0):
        left = self.unary()
        while True:
            kind, v = self.peek()
            if kind == "op" and v == "%":
                self.take()
                left = ("pct", left)
                continue
            if kind != "op" or v not in self.BIN or self.BIN[v] <= bp:
                return left
            p = self.BIN[v]
            self.take()
            right = self.expr(p)            # left to right within one level, as Excel (2^3^2 is 64)
            left = ("bin", v, left, right)

    def unary(self):
        kind, v = self.peek()
        if kind == "op" and v in "-+":
            self.take()
            inner = self.unary_operand()
            return ("neg", inner) if v == "-" else inner
        return self.primary()

    def unary_operand(self):
        # Excel: unary minus binds tighter than ^ (-2^2 is 4)
        x = self.unary()
        kind, v = self.peek()
        if kind == "op" and v == "%":
            self.take()
            return ("pct", x)
        return x

    def primary(self):
        kind, v = self.take()
        if kind == "num":
            return ("num", float(v))
        if kind == "str":
            return ("str", v[1:-1].replace('""', '"'))
        if kind == "bool":
            return ("num_bool", v == "TRUE")
        if kind in ("ref", "name"):
            return (kind, v)
        if kind == "fn":
            args = []
            if self.peek() == ("op", ")"):
                self.take()
                return ("fn", v, ())
            while True:
                args.append(self.expr())
                k, x = self.take()
                if (k, x) == ("op", ")"):
                    return ("fn", v, tuple(args))
                if (k, x) != ("op", ","):
                    raise FormulaError(f"expected , or ) in {v}(…), found {x!r}")
        if (kind, v) == ("op", "("):
            e = self.expr()
            if self.take() != ("op", ")"):
                raise FormulaError("unclosed (")
            return e
        raise FormulaError(f"unexpected {v!r}")


@memguard.while_used
@lru_cache(maxsize=8192)                   # rel217: a workbook is worked out several times while it is written; a tree never changes
def parse(formula: str):
    p = _Parser(tokens(formula))
    tree = p.expr()
    if p.i != len(p.t):
        raise FormulaError(f"left over in {formula!r}: {p.t[p.i:]}")
    return tree


def _num(v):
    """A value as a number in arithmetic: empty is 0, TRUE 1; text that reads as a number is that number; else #VALUE!."""
    if isinstance(v, XErr):
        return v
    if v is None:
        return 0.0
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).strip())
    except ValueError:
        return XErr("#VALUE!")


def _truth(v):
    if isinstance(v, XErr):
        return v
    if v is None:
        return False
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v != 0
    t = str(v).upper()
    if t in ("TRUE", "FALSE"):
        return t == "TRUE"
    return XErr("#VALUE!")


def _rank(v) -> int:
    return 0 if isinstance(v, (int, float)) and not isinstance(v, bool) else 1 if isinstance(v, str) else 2


def _compare(op: str, a, b):
    for x in (a, b):
        if isinstance(x, XErr):
            return x
    if a is None:
        a = "" if isinstance(b, str) else False if isinstance(b, bool) else 0.0
    if b is None:
        b = "" if isinstance(a, str) else False if isinstance(a, bool) else 0.0
    ra, rb = _rank(a), _rank(b)
    if ra != rb:
        x, y = ra, rb
    elif ra == 1:
        x, y = a.lower(), b.lower()
    else:
        x, y = float(a), float(b)
    return {"=": x == y, "<>": x != y, "<": x < y, ">": x > y, "<=": x <= y, ">=": x >= y}[op]


def _round(x: float, n: int) -> float:
    """Excel's ROUND: half away from zero, of the fifteen digits a cell holds (wb211: 0.01045 to four places is 0.0105, whatever the last
    binary digit of the float says)."""
    return float(Decimal(f"{x:.15g}").quantize(Decimal(1).scaleb(-n), ROUND_HALF_UP))


@memguard.while_used
@lru_cache(maxsize=8192)
def _refs(tree) -> tuple[str, ...]:
    """The cells, ranges and names a formula's tree reads, each once, in order."""
    out: dict[str, None] = {}
    todo = [tree]
    while todo:
        t = todo.pop()
        if t[0] in ("ref", "name"):
            out[t[1]] = None
        else:
            todo.extend(y for x in reversed(t[1:]) for y in (reversed(x) if isinstance(x, tuple) and x and isinstance(x[0], tuple) else (x,)) if isinstance(y, tuple))
    return tuple(out)


class Evaluator:
    def __init__(self, book: Book) -> None:
        self.book = book
        self.sheets = {s.name: s for s in book.sheets}
        self.memo: dict[tuple, object] = {}
        self.busy: set[tuple] = set()
        self.trees: dict[str, object] = {}
        self.array = False                                # wb211: the cell being worked out holds an array formula
        self.ranges: dict[tuple, list] = {}               # (sheet, "A5:A20") -> its values
        self.ahead = False                                # rel217: the cells a formula stands on are being worked out before it (_ahead)
        self.parts: dict[tuple, object] = {}              # an array formula's conditions, each worked out once (a part's row asks many times)

    def cell(self, sheet: str, r: int, c: int):
        k = (sheet, r, c)
        if k in self.memo:
            return self.memo[k]
        sh = self.sheets.get(sheet)
        if sh is None:
            return XErr("#REF!")
        cell = sh.cells.get((r, c))
        if cell is None:
            return None
        if cell.formula is None:
            return cell.value
        if not self.ahead:
            self.ahead = True
            try:
                self._ahead(k)
            finally:
                self.ahead = False
        if k in self.busy:
            raise FormulaError(f"circular reference at {sheet}!{ref(r, c)}")
        self.busy.add(k)
        outer, self.array = self.array, cell.array
        try:
            tree = self.trees.get(cell.formula)
            if tree is None:
                tree = self.trees[cell.formula] = parse(cell.formula)
            v = self.ev(tree, sheet)
            if isinstance(v, list):          # a range left as the answer: Excel's implicit intersection is not used here
                v = XErr("#VALUE!")
            if isinstance(v, float) and not math.isfinite(v):
                v = XErr("#NUM!")
        finally:
            self.array = outer
            self.busy.discard(k)
        self.memo[k] = v
        return v

    def _needs(self, k: tuple):
        """The formula cells the formula at k reads (not worked out yet)."""
        tree = parse(self.sheets[k[0]].cells[k[1:]].formula)
        for text in _refs(tree):
            sh, rest = self._where(self.book.names.get(text, text), k[0])
            cells = self.sheets[sh].cells if sh in self.sheets else {}
            a, _, b = rest.partition(":")
            ma, mb = _CELL.fullmatch(a), _CELL.fullmatch(b or a)
            if (sh, rest) in self.ranges or not (ma and mb):
                continue
            r1, r2 = sorted((int(ma.group(2)), int(mb.group(2))))
            c1, c2 = sorted((col_index(ma.group(1)), col_index(mb.group(1))))
            for r in range(r1, r2 + 1):
                for c in range(c1, c2 + 1):
                    x = cells.get((r, c))
                    if x is not None and x.formula is not None and (sh, r, c) not in self.memo:
                        yield (sh, r, c)

    def _ahead(self, k: tuple) -> None:
        """rel217: what the formula at k stands on, worked out from the bottom up with a list of its own, so a long chain of cells (a search of
        forty steps, each on the one before) never runs into the program's own limit on calls within calls."""
        stack, on = [(k, self._needs(k))], {k}
        while stack:
            at, needs = stack[-1]
            nxt = next((x for x in needs if x not in on), None)
            if nxt is not None:
                on.add(nxt)
                stack.append((nxt, self._needs(nxt)))
                continue
            stack.pop()
            if stack and at not in self.memo:
                self.cell(*at)

    def _where(self, text: str, here: str) -> tuple[str, str]:
        if "!" in text:
            sh, _, rest = text.rpartition("!")
            if sh.startswith("'"):
                sh = sh[1:-1].replace("''", "'")
            return sh, rest
        return here, text

    def rng(self, text: str, here: str) -> list:
        sh, rest = self._where(text, here)
        if (sh, rest) in self.ranges:
            return self.ranges[(sh, rest)]
        a, _, b = rest.partition(":")
        ma, mb = _CELL.fullmatch(a), _CELL.fullmatch(b or a)
        r1, r2 = sorted((int(ma.group(2)), int(mb.group(2))))
        c1, c2 = sorted((col_index(ma.group(1)), col_index(mb.group(1))))
        out = self.ranges[(sh, rest)] = [self.cell(sh, r, c) for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)]
        return out

    def ev(self, t, here: str):
        kind = t[0]
        if kind == "num":
            return t[1]
        if kind == "str":
            return t[1]
        if kind == "num_bool":
            return t[1]
        if kind == "ref":
            if ":" in t[1].rpartition("!")[2]:
                return self.rng(t[1], here)
            sh, rest = self._where(t[1], here)
            m = _CELL.fullmatch(rest)
            return self.cell(sh, int(m.group(2)), col_index(m.group(1)))
        if kind == "name":
            at = self.book.names.get(t[1])
            if at is None:
                return XErr("#NAME?")
            return self.ev(("ref", at), here)
        if kind == "neg":
            got = self.ev(t[1], here)
            if self.array and isinstance(got, list):
                return [v if isinstance(v, XErr) else -v for v in map(_num, got)]
            v = _num(got)
            return v if isinstance(v, XErr) else -v
        if kind == "pct":
            v = _num(self.ev(t[1], here))
            return v if isinstance(v, XErr) else v / 100
        if kind == "bin":
            if not self.array:
                return self.binary(t[1], self.ev(t[2], here), self.ev(t[3], here))
            k = (here, t)
            if k not in self.parts:
                self.parts[k] = _each(lambda a, b: self.binary(t[1], a, b), self.ev(t[2], here), self.ev(t[3], here))
            return self.parts[k]
        if kind == "fn":
            return self.call(t[1], t[2], here)
        raise FormulaError(f"unknown node {kind}")

    def binary(self, op: str, a, b):
        if isinstance(a, list) or isinstance(b, list):
            return XErr("#VALUE!")
        if op in ("=", "<>", "<", ">", "<=", ">="):
            return _compare(op, a, b)
        if op == "&":
            for x in (a, b):
                if isinstance(x, XErr):
                    return x
            return _join(a) + _join(b)
        x, y = _num(a), _num(b)
        if isinstance(x, XErr):
            return x
        if isinstance(y, XErr):
            return y
        if op == "+":
            return x + y
        if op == "-":
            return x - y
        if op == "*":
            return x * y
        if op == "/":
            return XErr("#DIV/0!") if y == 0 else x / y
        if op == "^":
            return _power(x, y)
        raise FormulaError(op)

    def _flat(self, args, here: str) -> list:
        """The numbers of SUM/AVERAGE/MIN/MAX/COUNT's arguments as Excel takes them: a range's or a cell reference's empty cells, text and
        TRUE/FALSE are left out (AVERAGE(C5, D5) with C5 empty is D5); a value typed into the formula itself is read as a number."""
        out = []
        for a in args:
            v = self.ev(a, here)
            if isinstance(v, list) or a[0] == "ref":
                vs = v if isinstance(v, list) else [v]
                out.extend(x for x in vs if isinstance(x, XErr) or (isinstance(x, (int, float)) and not isinstance(x, bool)))
            else:
                out.append(v if isinstance(v, XErr) else _num(v) if v is not None else 0.0)
        return out

    def call(self, name: str, args: list, here: str):
        if name == "IF":
            if not 1 <= len(args) <= 3:
                raise FormulaError("IF takes 1 to 3 arguments")
            got = self.ev(args[0], here)
            if self.array and isinstance(got, list):       # wb211: value by value; an error in the half not taken is not carried
                a = self.ev(args[1], here) if len(args) > 1 else True
                b = self.ev(args[2], here) if len(args) > 2 else False

                def one(c, x, y):
                    c = _truth(c)
                    v = c if isinstance(c, XErr) else x if c else y
                    return 0.0 if v is None else v         # an empty cell taken out of a range is a zero, as Excel gives it
                return _each(one, got, a, b)
            c = _truth(got)
            if isinstance(c, XErr):
                return c
            if c:
                return self.ev(args[1], here) if len(args) > 1 else True
            return self.ev(args[2], here) if len(args) > 2 else False
        if name == "IFERROR":
            v = self.ev(args[0], here)
            return self.ev(args[1], here) if isinstance(v, XErr) else v
        if name in ("AND", "OR"):
            vals = []
            for a in args:
                v = self.ev(a, here)
                for x in (v if isinstance(v, list) else [v]):
                    if isinstance(x, XErr):
                        return x
                    if isinstance(v, list) and not isinstance(x, (int, float)):
                        continue
                    t = _truth(x)
                    if isinstance(t, XErr):
                        return t
                    vals.append(t)
            if not vals:
                return XErr("#VALUE!")
            return all(vals) if name == "AND" else any(vals)
        if name == "NOT":
            t = _truth(self.ev(args[0], here))
            return t if isinstance(t, XErr) else not t
        if name == "ISNUMBER":
            v = self.ev(args[0], here)
            if self.array and isinstance(v, list):
                return [isinstance(x, (int, float)) and not isinstance(x, bool) for x in v]
            return isinstance(v, (int, float)) and not isinstance(v, bool)
        if name == "ISBLANK":
            return self.ev(args[0], here) is None
        if name in ("ABS", "SIGN"):
            v = _num(self.ev(args[0], here))
            if isinstance(v, XErr):
                return v
            return abs(v) if name == "ABS" else (v > 0) - (v < 0)
        if name in ("SUM", "AVERAGE", "MIN", "MAX", "COUNT"):
            vals = self._flat(args, here)
            if name == "COUNT":
                return float(sum(1 for v in vals if not isinstance(v, XErr)))
            err = next((v for v in vals if isinstance(v, XErr)), None)
            if err is not None:
                return err
            if name == "SUM":
                return float(sum(vals))
            if name == "AVERAGE":
                return XErr("#DIV/0!") if not vals else sum(vals) / len(vals)
            if not vals:
                return 0.0
            return min(vals) if name == "MIN" else max(vals)
        if name == "SUMPRODUCT":                         # rel217: a range's words and blanks count as nil; what a sum inside it gives must be numbers
            outer, self.array = self.array, True
            try:
                xs = []
                for a in args:
                    v = self.ev(a, here)
                    v = v if isinstance(v, list) else [v]
                    xs.append([x if isinstance(x, XErr) else float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else 0.0 for x in v])
            finally:
                self.array = outer
            if len({len(x) for x in xs}) != 1:
                return XErr("#VALUE!")
            total = 0.0
            for row in zip(*xs):
                err = next((x for x in row if isinstance(x, XErr)), None)
                if err is not None:
                    return err
                total += math.prod(row)
            return total
        if name == "MEDIAN":
            vals = self._flat(args, here)
            err = next((v for v in vals if isinstance(v, XErr)), None)
            return err if err is not None else float(_median(vals)) if vals else XErr("#NUM!")
        if name == "LARGE":
            vals, k = self._flat(args[:1], here), _num(self.ev(args[1], here))
            err = next((v for v in [k, *vals] if isinstance(v, XErr)), None)
            if err is not None:
                return err
            return float(sorted(vals, reverse=True)[int(k) - 1]) if 1 <= int(k) <= len(vals) else XErr("#NUM!")
        if name == "QUARTILE":                            # val248: between two figures as Excel's QUARTILE (QUARTILE.INC) has it
            vals, k = self._flat(args[:1], here), _num(self.ev(args[1], here))
            err = next((v for v in [k, *vals] if isinstance(v, XErr)), None)
            if err is not None:
                return err
            if not vals or not 0 <= int(k) <= 4:
                return XErr("#NUM!")
            xs, at = sorted(vals), (len(vals) - 1) * int(k) / 4
            low = int(at)
            return float(xs[low] + (xs[min(low + 1, len(xs) - 1)] - xs[low]) * (at - low))
        if name == "TEXT":                                # val248: a number in words, in one of this app's number formats
            v, code = _num(self.ev(args[0], here)), self.ev(args[1], here)
            if isinstance(v, XErr):
                return v
            m = re.search(r"\.([0#]+)", str(code))
            return shown(_round(v, (len(m.group(1)) if m else 0) + (2 if "%" in str(code) else 0)), str(code))
        if name in ("SUMIFS", "COUNTIFS"):
            head = 1 if name == "SUMIFS" else 0
            keep = None
            for i in range(head, len(args), 2):
                hit = _criterion(self.ev(args[i + 1], here))
                got = [hit(v) for v in self.ev(args[i], here)]
                keep = got if keep is None else [a and b for a, b in zip(keep, got)]
            if not head:
                return float(sum(keep or []))
            xs = [v for v, k in zip(self.ev(args[0], here), keep or []) if k]
            err = next((v for v in xs if isinstance(v, XErr)), None)
            return err if err is not None else float(sum(v for v in xs if isinstance(v, (int, float)) and not isinstance(v, bool)))
        if name == "SUBTOTAL":                            # of the rows a filter shows: a file is written with every row shown
            what = int(_num(self.ev(args[0], here))) % 100
            vals = [x for a in args[1:] for v in [self.ev(a, here)] for x in (v if isinstance(v, list) else [v])]
            nums = [float(v) for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
            if what == 3:
                return float(sum(1 for v in vals if v is not None))
            if what in (2, 9):
                return float(len(nums)) if what == 2 else sum(nums, 0.0)
            raise FormulaError(f"SUBTOTAL {what} is not one the evaluator knows")
        if name == "ROUND":
            x, n = _num(self.ev(args[0], here)), _num(self.ev(args[1], here))
            for v in (x, n):
                if isinstance(v, XErr):
                    return v
            return _round(x, int(n))
        if name == "POWER":
            x, y = _num(self.ev(args[0], here)), _num(self.ev(args[1], here))
            for v in (x, y):
                if isinstance(v, XErr):
                    return v
            return _power(x, y)
        raise FormulaError(f"function {name} is not one the evaluator knows")


def _each(f, *xs):
    """f over its arguments value by value (a single value stands beside every value of a range); one value when none is a range."""
    n = max((len(x) for x in xs if isinstance(x, list)), default=None)
    if n is None:
        return f(*xs)
    if any(isinstance(x, list) and len(x) != n for x in xs):
        raise FormulaError("ranges of different lengths in one array formula")
    return [f(*(x[i] if isinstance(x, list) else x for x in xs)) for i in range(n)]


def _criterion(c):
    """SUMIFS' and COUNTIFS' test: "<>No", ">1", or a value to equal (words in any case; no wildcard is written here)."""
    text = _join(c)
    m = re.match(r"(<>|<=|>=|=|<|>)(.*)$", text, re.S)
    op, want = m.groups() if m else ("=", text)
    try:
        num = float(want)
    except ValueError:
        num = None

    def hit(v) -> bool:
        if num is not None:
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                return op == "<>"
            return bool(_compare(op, float(v), num))
        if op in ("=", "<>"):
            return (_join(v).lower() == want.lower()) == (op == "=")
        return isinstance(v, str) and bool(_compare(op, v, want))
    return hit


def _join(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    return str(v)


def _power(x: float, y: float):
    if x == 0 and y < 0:
        return XErr("#DIV/0!")
    if x < 0 and not float(y).is_integer():
        return XErr("#NUM!")
    try:
        v = x ** y
    except OverflowError:
        return XErr("#NUM!")
    return v if isinstance(v, float) and math.isfinite(v) else XErr("#NUM!")


def evaluate(book: Book) -> dict[tuple, object]:
    """Every formula's value: {(sheet, row, col): value}."""
    ev = Evaluator(book)
    return {(s.name, r, c): ev.cell(s.name, r, c) for s in book.sheets for (r, c), cell in s.cells.items() if cell.formula is not None}


_TIMES = re.compile(r'0\.0+"x"(?:;\[Red\]-0\.0+"x")?')
TIMES_FINE = '0.00"x";[Red]-0.00"x"'
TIMES_TINY = '[>=0.005]0.00"x";[=0]0.0"x";"<0.01x"'


def small_times(fmt: str | None, v) -> str | None:
    """The number format a multiple's cell needs to say what the deck says (theme_engine/docs/fmt.times): under a tenth two decimals, and one too small
    for those "<0.01x", never a nil it isn't. ov r43 (a median debt to equity of 0.0014 read "0.0x" in the theme's workbook)."""
    if not fmt or not isinstance(v, int | float) or isinstance(v, bool) or not 0 < abs(v) < 0.095 or not _TIMES.fullmatch(fmt):
        return fmt
    return TIMES_TINY if 0 < v < 0.005 else TIMES_FINE


def shown(value, fmt: str | None) -> str:
    """rel217: a number as this app's number formats print it ("#,##0", "0.0%", '0.00"x"', "0.0000"), for a column's width; words as they are."""
    if value is None or isinstance(value, bool):
        return "" if value is None else str(value).upper()
    if not isinstance(value, (int, float)):
        return str(value)
    if fmt == TIMES_TINY:
        return f"{value:.2f}x" if value >= 0.005 else "0.0x" if value == 0 else "<0.01x"
    parts = (fmt or "General").split(";")
    code = parts[1] if value < 0 and len(parts) > 1 else parts[0]
    x = abs(value) if value < 0 and len(parts) > 1 else value
    code = re.sub(r"\[[^\]]*\]", "", code)
    m = re.search(r"[#0][#0,]*(?:\.([0#]+))?", code)
    if not m:
        return f"{value:.10g}"
    if "%" in code:
        x *= 100
    n = f"{x:{',' if ',' in m.group(0) else ''}.{len(m.group(1) or '')}f}"
    return (code[:m.start()] + n + code[m.end():]).replace('"', "").replace("\\", "")
