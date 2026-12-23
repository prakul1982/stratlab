"""feat207xls: a styled Excel workbook (.xlsx) with live formulas, written with no spreadsheet library (as xlsx_write.py is).

xlsx_write.py writes plain tables of numbers; a company's model needs more: cells that are formulas over other cells (a ratio that
references the statement cells it divides, a growth rate an input cell drives), styles (frozen headers, number formats with negatives in
red, inputs in blue on a highlighted fill, column widths, wrapped notes) and the formulas' results stored beside them.

Every formula is written with the value it gives (its cached value), worked out here by a small evaluator of the formulas this app writes
(`evaluate`): arithmetic, comparisons, text joins, ranges and IF, IFERROR, AND, OR, NOT, ISNUMBER, ISBLANK, ABS, SIGN, SUM, AVERAGE,
MIN, MAX, COUNT, ROUND and POWER. So a file opens with its figures in every viewer (a phone's preview, a mail attachment's quick look,
which never calculate), and Excel and LibreOffice work every formula out again when it is opened (fullCalcOnLoad) and whenever an input is
changed. A test opens the workbook in LibreOffice, has it recalculate everything and checks its answers are these cached values.

Coordinates are Excel's own: rows and columns from 1 (`ref(5, 3)` is "C5")."""
from __future__ import annotations

import io
import math
import re
import zipfile
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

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
    """How a cell looks. Colours are RGB hex ("1F4E79"); `fmt` is an Excel number format code; `border` "bottom" or "top" (thin)."""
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

    def set(self, row: int, col: int, value=None, style: Style = PLAIN, formula: str | None = None) -> str:
        """Put a value or a formula (`formula`, no "=") in a cell; returns the cell's reference ("C5")."""
        if formula is not None and formula.startswith("="):
            formula = formula[1:]
        self.cells[(row, col)] = Cell(value, formula, style)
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

    def to_bytes(self, cached: bool = True) -> bytes:
        """The workbook's file. `cached` False leaves the formulas' results out (a test's check that another program works them out)."""
        if cached:
            self.calculate()
        st = _Styles()
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            n = len(self.sheets)
            z.writestr("[Content_Types].xml", HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                       '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                       '<Default Extension="xml" ContentType="application/xml"/>'
                       '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                       '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                       '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
                       + "".join(f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                                 for i in range(n)) + "</Types>")
            z.writestr("_rels/.rels", HEAD + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                       '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
                       '</Relationships>')
            z.writestr("docProps/core.xml", HEAD + '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                       'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:creator>StratLab</dc:creator></cp:coreProperties>')
            z.writestr("xl/workbook.xml", HEAD + f'<workbook {NS}><bookViews><workbookView activeTab="0"/></bookViews><sheets>'
                       + "".join(f'<sheet name="{escape(s.name, {chr(34): "&quot;"})}" sheetId="{i + 1}" r:id="rId{i + 1}"/>'
                                 for i, s in enumerate(self.sheets))
                       + '</sheets><calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>')
            z.writestr("xl/_rels/workbook.xml.rels", HEAD + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       + "".join(f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i + 1}.xml"/>'
                                 for i in range(n))
                       + f'<Relationship Id="rId{n + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
            bodies = [_sheet_xml(s, st, i == 0, cached) for i, s in enumerate(self.sheets)]
            z.writestr("xl/styles.xml", st.xml())
            for i, b in enumerate(bodies):
                z.writestr(f"xl/worksheets/sheet{i + 1}.xml", b)
        return out.getvalue()


# ---------- styles ----------
class _Styles:
    def __init__(self) -> None:
        self.fonts = ['<font><sz val="11"/><name val="Calibri"/></font>']
        self.fills = ['<fill><patternFill patternType="none"/></fill>', '<fill><patternFill patternType="gray125"/></fill>']
        self.borders = ["<border><left/><right/><top/><bottom/><diagonal/></border>"]
        self.fmts: list[str] = []
        self.xfs = ['<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>']
        self._by: dict[Style, int] = {}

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
                + '<dxfs count="0"/><tableStyles count="0"/></styleSheet>')


def _text(v) -> str:
    return escape(_BAD.sub("", str(v)))[:MAX_TEXT]


def _cell_xml(r: int, c: int, cell: Cell, s: int, cached: bool) -> str:
    at = f'r="{ref(r, c)}"' + (f' s="{s}"' if s else "")
    v = cell.value
    if cell.formula is not None:
        f = f"<f>{escape(cell.formula)}</f>"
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
    # printed landscape, one page wide (as many pages down as it takes)
    pr = f'<sheetPr>{f"<tabColor rgb={chr(34)}FF{sh.tab}{chr(34)}/>" if sh.tab else ""}<pageSetUpPr fitToPage="1"/></sheetPr>'
    cols = "".join(f'<col min="{c}" max="{c}" width="{w}" customWidth="1"/>' for c, w in sorted(sh.widths.items()))
    merges = (f'<mergeCells count="{len(sh.merges)}">' + "".join(f'<mergeCell ref="{m}"/>' for m in sh.merges) + "</mergeCells>") if sh.merges else ""
    return (HEAD + f"<worksheet {NS}>{pr}{view}" + '<sheetFormatPr defaultRowHeight="15"/>' + (f"<cols>{cols}</cols>" if cols else "")
            + f'<sheetData>{"".join(body)}</sheetData>{merges}'
            + '<pageMargins left="0.4" right="0.4" top="0.5" bottom="0.5" header="0.3" footer="0.3"/>'
            + '<pageSetup paperSize="9" orientation="landscape" fitToWidth="1" fitToHeight="0"/></worksheet>')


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
        if kind == "ref":
            return ("ref", v)
        if kind == "fn":
            args = []
            if self.peek() == ("op", ")"):
                self.take()
                return ("fn", v, args)
            while True:
                args.append(self.expr())
                k, x = self.take()
                if (k, x) == ("op", ")"):
                    return ("fn", v, args)
                if (k, x) != ("op", ","):
                    raise FormulaError(f"expected , or ) in {v}(…), found {x!r}")
        if (kind, v) == ("op", "("):
            e = self.expr()
            if self.take() != ("op", ")"):
                raise FormulaError("unclosed (")
            return e
        raise FormulaError(f"unexpected {v!r}")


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
    """Excel's ROUND: half away from zero."""
    m = 10 ** n
    return math.floor(abs(x) * m + 0.5) / m * (1 if x >= 0 else -1)


class Evaluator:
    def __init__(self, book: Book) -> None:
        self.book = book
        self.sheets = {s.name: s for s in book.sheets}
        self.memo: dict[tuple, object] = {}
        self.busy: set[tuple] = set()
        self.trees: dict[str, object] = {}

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
        if k in self.busy:
            raise FormulaError(f"circular reference at {sheet}!{ref(r, c)}")
        self.busy.add(k)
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
            self.busy.discard(k)
        self.memo[k] = v
        return v

    def _where(self, text: str, here: str) -> tuple[str, str]:
        if "!" in text:
            sh, _, rest = text.rpartition("!")
            if sh.startswith("'"):
                sh = sh[1:-1].replace("''", "'")
            return sh, rest
        return here, text

    def rng(self, text: str, here: str) -> list:
        sh, rest = self._where(text, here)
        a, _, b = rest.partition(":")
        ma, mb = _CELL.fullmatch(a), _CELL.fullmatch(b or a)
        r1, r2 = sorted((int(ma.group(2)), int(mb.group(2))))
        c1, c2 = sorted((col_index(ma.group(1)), col_index(mb.group(1))))
        return [self.cell(sh, r, c) for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)]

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
        if kind == "neg":
            v = _num(self.ev(t[1], here))
            return v if isinstance(v, XErr) else -v
        if kind == "pct":
            v = _num(self.ev(t[1], here))
            return v if isinstance(v, XErr) else v / 100
        if kind == "bin":
            return self.binary(t[1], self.ev(t[2], here), self.ev(t[3], here))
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
            c = _truth(self.ev(args[0], here))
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
