"""R211: a US company's earnings release read as the tables it is filed as (its 8-K's exhibit 99), by rule and with no AI.

Why: the airline, drinks, utility and health insurer decks showed nine boxes of "Not found in the documents read so far" while each figure stood
in a table of the company's own release ("Available seat miles (millions) 78,419 77,014"). The document reads flatten a filing to text, where a
label and its figures are lines apart and a column's period can't be told. Here the HTML's own grid is kept: each figure has the columns its
cell covers, each column the heading cells over it, so a figure's period is read off its own column.

`parse(html)` -> [Table]: rows of cells laid on the grid (colspan and rowspan followed), with the text right before the table (its title, its
scale). `rows(table)` -> [Row]: a data row's label, the section it stands under, and its figures, each with the period (`Col`) of its column.
Pure: no network, no state. A document is parsed once and dropped (the caller bounds its size: us_release.DOC_BYTES)."""
from __future__ import annotations

import re
from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser
from typing import NamedTuple

BEFORE = 700                     # characters of the text before a table kept with it (its title and its scale)
MAX_TABLES = 400
MAX_CELL = 400
_BLOCK = frozenset({"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table"})


@dataclass
class Cell:
    text: str
    at: int                       # the grid column it starts in
    to: int                       # ... and ends before


@dataclass
class Table:
    before: str
    rows: list[list[Cell]] = field(default_factory=list)


class _Reader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables: list[Table] = []
        self.tail = ""                    # the text read outside tables, its last BEFORE characters
        self.depth = 0
        self.skip = 0
        self.table: Table | None = None
        self.row: list[Cell] | None = None
        self.cell: list[str] | None = None
        self.span = (1, 1)
        self.at = 0
        self.down: dict[int, tuple[int, int]] = {}         # grid column -> (rows left, end column) of a cell that spans rows

    def _free(self) -> None:
        while self.at in self.down:
            left, to = self.down[self.at]
            if left <= 0:
                del self.down[self.at]
                break
            self.down[self.at] = (left - 1, to)
            self.at = to

    def _close_cell(self) -> None:
        if self.cell is None or self.row is None:
            return
        t = " ".join("".join(self.cell).replace("\u200b", "").split())[:MAX_CELL]
        cols, rows = self.span
        self.row.append(Cell(t, self.at, self.at + cols))
        if rows > 1:
            self.down[self.at] = (rows - 1, self.at + cols)
        self.at += cols
        self.cell = None

    def _close_row(self) -> None:
        self._close_cell()
        if self.row is not None and self.table is not None and any(c.text for c in self.row):
            self.table.rows.append([c for c in self.row if c.text])
        self.row = None

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "ix:header"):
            self.skip += 1
            return
        if tag == "table":
            self.depth += 1
            if self.depth == 1:
                self.table, self.down = Table(self.tail[-BEFORE:]), {}
            return
        if self.depth == 0:
            if tag in _BLOCK and not self.tail.endswith("\n"):
                self.tail = self.tail[-BEFORE:] + "\n"
            return
        if self.depth > 1:                # a table inside a cell: its words are the cell's
            if self.cell is not None and tag in ("td", "th", "tr"):
                self.cell.append(" ")
            return
        if tag == "tr":
            self._close_row()
            self.row, self.at = [], 0
        elif tag in ("td", "th"):
            if self.row is None:
                self.row, self.at = [], 0
            self._close_cell()
            self._free()
            a = dict(attrs)

            def n(k):
                try:
                    return max(1, min(200, int(str(a.get(k) or 1).strip() or 1)))
                except ValueError:
                    return 1
            self.span, self.cell = (n("colspan"), n("rowspan")), []
        elif self.cell is not None and tag in ("br", "p", "div"):
            self.cell.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "ix:header"):
            self.skip = max(0, self.skip - 1)
        elif tag == "table" and self.depth:
            self.depth -= 1
            if self.depth == 0 and self.table is not None:
                self._close_row()
                if self.table.rows and len(self.tables) < MAX_TABLES:
                    self.tables.append(self.table)
                self.table = None
        elif self.depth == 1 and tag == "tr":
            self._close_row()
        elif self.depth == 1 and tag in ("td", "th"):
            self._close_cell()
        elif self.depth == 0 and tag in _BLOCK and not self.tail.endswith("\n"):
            self.tail += "\n"

    def handle_data(self, data):
        if self.skip:
            return
        if self.depth == 0:
            self.tail = (self.tail + data)[-2 * BEFORE:]
        elif self.cell is not None:
            self.cell.append(data)


def parse(html: str) -> list[Table]:
    r = _Reader()
    try:
        r.feed(html or "")
        r.close()
    except Exception as e:                      # a page the parser can't finish: what it read so far
        print("us tables: not read whole:", type(e).__name__, str(e)[:100])
    return r.tables


# ---------- periods ----------
@dataclass(frozen=True)
class Col:
    """A column's period: its last day and its span ("quarter", "half", "nine_months", "year", "ytd" the year so far, "point" a date alone), or a
    change ("change")."""
    kind: str
    end: date | None = None


class Ctx(NamedTuple):
    """What a document's fiscal words are counted from: its own quarter's last day, that quarter's number and fiscal year, and the month its
    fiscal year ends in."""
    own: date
    q: int
    fy: int
    fye: int


_MON = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_M = r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b\.?"
_DATE = re.compile(_M + r"\s*(\d{1,2})\s*,?\s*(20\d\d)", re.I)
_DATE_NUM = re.compile(r"\b(\d{1,2})/(\d{1,2})/(20\d\d|\d\d)\b")
_MONTH_YEAR = re.compile(_M + r"\s*,?\s*(20\d\d)", re.I)
_MONTH_DAY = re.compile(_M + r"\s*(\d{1,2})\b(?!\s*,?\s*20)", re.I)
_YEAR = re.compile(r"(?<!\d)(20\d\d)(?!\d)")
_FY = re.compile(r"\bFY\s*['’]?\s*(20\d\d|\d\d)\b", re.I)
_SPAN = (("ytd", r"year[\s-]*to[\s-]*date|\bYTD\b"), ("nine_months", r"(?:nine|\b9)[\s-]*(?:months?|mos?\b)|(?:39|36|40)\s*weeks"),
         ("half", r"(?:six|\b6)[\s-]*(?:months?|mos?\b)|2[46]\s*weeks|first half"),
         ("year", r"(?:twelve|\b12)[\s-]*(?:months?|mos?\b)|5[23]\s*weeks|full[\s-]*year|\bannual|(?<!of the )(?:\bfiscal\s+|full\s+)?\byears?\b(?!\s*-?\s*over|[\s-]*ago)"),
         ("quarter", r"(?:three|\b3)[\s-]*(?:months?|mos?\b)|\bquarters?\b|1[2346]\s*weeks|(?:twelve|thirteen|fourteen|sixteen) weeks|\b[1-4]Q|\bQ[1-4]|\bquarterly|\bqtrs?\b"))
_SPANS = tuple((k, re.compile(rx, re.I)) for k, rx in _SPAN)
_QUARTER = re.compile(r"\b(?:([1-4])Q|Q([1-4]))(?:\s*['’]?\s*(20\d\d|\d\d)(?!\d))?|\b(first|second|third|fourth|1st|2nd|3rd|4th)[\s-]+(?:fiscal\s+)?(?:quarters?|qtr)\b", re.I)
_ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "1st": 1, "2nd": 2, "3rd": 3, "4th": 4}
CHANGE = re.compile(r"change|\bvs\.?\b|versus|variance|better|worse|increase|decrease|\binc\b|\bB/\(?W|y-?o-?y|q-?o-?q|year[\s-]over[\s-]year|\bchg\b|growth|∆|favorable|\bbps\b|^\s*%\s*$|\s%$", re.I)


def month_end(y: int, m: int) -> date:
    return date(y, m, monthrange(y, m)[1])


def _back(d: date, months: int) -> date:
    m = d.year * 12 + d.month - 1 - months
    return month_end(m // 12, m % 12 + 1)


def snap(d: date, fye: int) -> date:
    """The month end of the fiscal quarter a period that ended on `d` closes: the nearest of them (a 52-week year's quarters end up to a few
    weeks before the calendar's: 5 September closes a quarter named by September)."""
    ends = [_back(month_end(d.year + 1, fye), 3 * k) for k in range(0, 10)]
    best = min(ends, key=lambda e: abs((e - d).days))
    return best if abs((best - d).days) <= 27 else month_end(d.year, d.month)


def context(filed: date, fye: int, words: str = "") -> Ctx:
    """The document's own quarter: the latest fiscal quarter end before it was filed; its fiscal year as its own first words name it ("third
    quarter of fiscal 2026"), else the year the fiscal year ends in."""
    y = filed.year + 2
    ends = [_back(month_end(y, fye), 3 * k) for k in range(0, 16)]
    own = next(e for e in ends if (filed - e).days >= -3)
    q = 4 - ((fye - own.month) % 12) // 3
    fy = own.year + (1 if own.month > fye else 0)
    for m in re.finditer(r"\b(first|second|third|fourth)[\s-]+quarter\s+(?:of\s+)?(?:the\s+)?(?:fiscal\s+)?(?:year\s+)?(20\d\d)", words or "", re.I):
        if _ORD[m.group(1).lower()] == q and abs(int(m.group(2)) - fy) <= 1:
            fy = int(m.group(2))
            break
    return Ctx(own, q, fy, fye)


def fiscal_end(q: int, fy: int, c: Ctx) -> date:
    """The last day of fiscal quarter `q` of `fy`."""
    return _back(c.own, 3 * ((c.fy - fy) * 4 + (c.q - q)))


def _full(y) -> int:
    y = int(y)
    return y if y > 100 else 2000 + y


def period(text: str, c: Ctx, change: bool = True) -> Col | None:
    """The period a column's heading names ("Three Months Ended September 30, 2026", "3Q26", "3rd Qtr 2026", "SECOND QUARTER FY27", "September 30,
    2026"), a change column as "change", or None when it names none. With `change` False, a title: its words of change don't matter."""
    t = " ".join(str(text or "").split())
    if not t:
        return None
    if change and CHANGE.search(t):
        return Col("change")
    span = next((k for k, rx in _SPANS if rx.search(t)), "")
    year = _YEAR.search(t) or _FY.search(t)
    m = _DATE.search(t)
    try:
        if m:
            return Col(span or "point", snap(date(int(m.group(3)), _MON[m.group(1)[:3].lower()], min(28, int(m.group(2)))), c.fye))
        if (m := _DATE_NUM.search(t)) and 1 <= int(m.group(1)) <= 12:
            return Col(span or "point", snap(date(_full(m.group(3)), int(m.group(1)), min(28, int(m.group(2)))), c.fye))
        if (m := _QUARTER.search(t)) and (m.group(3) or year):
            q = int(m.group(1) or m.group(2) or _ORD[m.group(4).lower()])
            return Col("quarter" if span in ("", "quarter", "year") else span, fiscal_end(q, _full(m.group(3) or year.group(1)), c))
        if (m := _MONTH_YEAR.search(t)):
            return Col(span or "point", snap(month_end(int(m.group(2)), _MON[m.group(1)[:3].lower()]), c.fye) if span else
                       month_end(int(m.group(2)), _MON[m.group(1)[:3].lower()]))
        if (m := _MONTH_DAY.search(t)) and year:
            return Col(span or "point", snap(date(_full(year.group(1)), _MON[m.group(1)[:3].lower()], min(28, int(m.group(2)) or 1)), c.fye))
        if year and span:
            y = _full(year.group(1))
            if span == "year":
                return Col("year", fiscal_end(4, y, c))
            back = next((k for k in (0, 1, 2) if y in (c.own.year - k, c.fy - k)), None)       # "Quarter 2026": the document's own quarter, that year
            return Col(span, _back(c.own, 12 * back)) if back is not None else None
    except (ValueError, KeyError):
        return None
    return None


# ---------- rows ----------
NUM = re.compile(r"^\(?\s*[-−–+]?\s*\$?\s*\(?\s*(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)\s*\)?\s*(%|x|¢|bps|pts?\.?|points?)?\s*\)?\s*(?:\(\w{1,2}\)|\*+)?$", re.I)
_MARK = re.compile(r"^[\s$%()¢x*—–\-]*$")


@dataclass
class Fig:
    v: float
    shown: str
    unit: str                      # "%", "¢", "x", "$" as written with it, "pt" points, else ""
    col: Col | None
    at: int
    head: str = ""                 # the words of the headings over it


@dataclass
class Row:
    label: str
    section: str
    figs: list[Fig]
    title: str                     # the text before the table and its heading rows: where its scale is said
    quote: str
    table: Col | None = None       # the period the table's own title names
    over: str = ""                 # the words of the heading rows alone


def number(text: str) -> tuple[float, str] | None:
    """(value, the unit written with it) of a cell that is one figure, or None ("—" and "N/M" are none); "up 7%" and "down 2%" are figures too."""
    t = str(text or "").strip()
    way = re.match(r"(up|down)\s+(?=[\d.])", t, re.I)
    t = t[way.end():] if way else t
    m = NUM.match(t)
    if not m:
        return None
    v = float(m.group(1).replace(",", ""))
    neg = t.lstrip("$ ").startswith(("(", "-", "−", "–")) or bool(way and way.group(1).lower() == "down")
    u = (m.group(2) or "").lower()
    return (-v if neg else v), ("%" if u == "%" else "¢" if u == "¢" else "x" if u == "x" else "pt" if u else "$" if "$" in t else "")


def _headish(row: list[Cell]) -> bool:
    """Whether a row is one of headings: no figure in it but years, dates and quarters."""
    if any(number(c.text) is not None and not re.fullmatch(r"20\d\d", c.text.strip()) for c in row):
        return False
    return any(_YEAR.search(c.text) or _FY.search(c.text) or _QUARTER.search(c.text) or CHANGE.search(c.text) or any(rx.search(c.text) for _k, rx in _SPANS)
               or re.search(_M, c.text, re.I) for c in row)


NOTE_CHARS = 140


def _heads(row: list[Cell], begun: bool) -> bool:
    """A heading row: headish with something over the figures' columns (not one label in the first column alone); or, above the first figure,
    a row of words over the columns ("Price/Mix", "Unit Case Volume")."""
    over = [x for x in row if x.at > 0 or x.to > 3]
    if not over or len(row) == 1 and len(row[0].text) > NOTE_CHARS:             # a paragraph across the table is a note, never the figures' heading
        return False
    if _headish(row):
        return True
    return not begun and len([x for x in row if x.at > 0]) >= 1 and all(number(x.text) is None and not _MARK.match(x.text) for x in row)


def rows(t: Table, c: Ctx) -> list[Row]:
    """The table's data rows (see the module's note)."""
    out: list[Row] = []
    heads: list[list[Cell]] = []
    fresh, begun, section, waiting = True, False, "", ""
    memo: dict[tuple, Col | None] = {}
    before = " ".join(t.before.split()[-45:])
    wide = " ".join(x.text for r in t.rows[:3] for x in r if len(r) == 1 and len(x.text) < 160 and number(x.text) is None)
    named = next((x.text for r in t.rows[:4] if len(r) > 1 and r[0].at == 0 and _headish(r) for x in r[:1] if re.search(_M, x.text, re.I)), "")
    titled = (_dated(named, " ".join(x.text for r in t.rows[:4] if _headish(r) for x in r[1:3]), c) if named else None) or period(wide, c, change=False) \
        or _said(before, c)
    for row in t.rows:
        if _heads(row, begun and not fresh):
            if not fresh:
                heads, fresh = [], True
            heads.append(row)
            continue
        label = row[0].text if number(row[0].text) is None and not _MARK.match(row[0].text) else ""
        if not label and len(words := [x for x in row if re.search(r"[A-Za-z]{3}", x.text) and number(x.text) is None]) == 1:
            label = words[0].text                 # a table that names its rows between two periods' figures ("3Q26 | 2Q26 | Dollars in millions | YTD 2026")
        figs: list[Fig] = []
        for i, x in enumerate(row):
            got = number(x.text) if x.text != label else None
            if got is None:
                continue
            v, u = got
            nxt = row[i + 1].text.strip() if i + 1 < len(row) else ""
            prv = row[i - 1].text.strip() if i else ""
            if not u or u == "$":
                u = ("%" if nxt.startswith(("%", ")%")) else "¢" if nxt.startswith("¢") else "x" if nxt.lower() == "x" else "pt" if re.match(r"\)?\s*(?:pts?|bps|points?)\b", nxt, re.I)
                     else "$" if prv.endswith("$") else u)
            if prv in ("(", "$(", "-") and v > 0:
                v = -v
            figs.append(Fig(v, x.text.strip(), u, None, x.at if x.to - x.at == 1 else x.to - 1))
        if not figs:
            if label and len(row) == 1 and len(label) <= NOTE_CHARS:
                section = f"{section} / {label}" if waiting and waiting == section.split(" / ")[-1] and section.count(" / ") < 3 else label
                waiting = label                       # "Policies in Force", then "Personal Lines": the second is under the first
            continue
        fresh, begun = False, True
        if not label and waiting:
            label = waiting                       # a label on a line of its own over its figures
        waiting = ""
        for f in figs:
            words = tuple(next((x.text for x in h if x.at <= f.at < x.to), "") for h in heads)
            if words not in memo:
                memo[words] = _of(words, titled, c)
            f.col, f.head = memo[words], " ".join(x for x in words if x)
        out.append(Row(label, section, figs, t.before + "\n" + wide + "\n" + "\n".join(" ".join(x.text for x in h) for h in heads), " ".join(x.text for x in row), titled,
                       "\n".join(" ".join(x.text for x in h) for h in heads)))
    return out


def _dated(named: str, years: str, c: Ctx) -> Col | None:
    """The period a table's first column names over its rows ("Quarters Ended September 30,", its years over the figures)."""
    y = _YEAR.search(named) or _YEAR.search(years)
    return period(f"{named.rstrip(' ,')}, {y.group(1)}" if y and not _YEAR.search(named) else named, c, change=False)


def _said(before: str, c: Ctx) -> Col | None:
    """The period the words before a table name, when they say it is one ("for the three months ended", "as of"), never a letter's own date."""
    got = period(before, c, change=False)
    return got if got is not None and (got.kind != "point" or re.search(r"\b(?:as of|as at|at|ended|ending)\s+" + _M[2:], before, re.I)) else None


def _of(words: tuple, titled: Col | None, c: Ctx) -> Col | None:
    """The period of the headings over a figure; a year alone takes the span and the quarter the table's title names."""
    text = " ".join(x for x in words if x).strip()
    got = period(text, c)
    if got is None and titled is not None and titled.kind != "change" and (m := re.fullmatch(r"(?:as reported\s*)?(20\d\d)", text, re.I)):
        y = int(m.group(1))
        return Col(titled.kind, _back(titled.end, 12 * (titled.end.year - y))) if 0 <= titled.end.year - y <= 3 else None
    return got
