"""The look StratLab's Excel workbooks share (wb211: moved here from a company's workbook, so a theme's is written in the same one): the
colours, the number formats, the cell styles, and a row's height for wrapped words (xlsx_book.py is the writer)."""
from __future__ import annotations

from . import xlsx_book as X

# colours (RGB) and styles
NAVY, INK, MUTED, RED_ = "1F3A5F", "1B1F24", "5F6B7A", "C00000"
HEAD_FILL, INPUT_FILL, MISSING_FILL, OUT_FILL, SECTION_FILL = "E8EEF5", "FFF2CC", "EDEDED", "E2F0D9", "F4F6F9"
INPUT_BLUE = "0000FF"
MONEY = "#,##0;[Red]-#,##0"
PRICE = "#,##0.00;[Red]-#,##0.00"
PCT = "0.0%;[Red]-0.0%"
PCT2 = "0.00%;[Red]-0.00%"
TIMES = '0.00"x";[Red]-0.00"x"'
DAYS = "0;[Red]-0"
NUM2 = "#,##0.00;[Red]-#,##0.00"
FACTOR = "0.0000"

S_TITLE = X.Style(bold=True, size=15, color=NAVY)
S_SUB = X.Style(color=MUTED, italic=True)
S_HEAD = X.Style(bold=True, color=NAVY, fill=HEAD_FILL, border="bottom", align="center", valign="center", wrap=True)
S_HEAD_L = S_HEAD.but(align="left")
S_SECTION = X.Style(bold=True, color=NAVY, fill=SECTION_FILL)
S_LABEL = X.Style(color=INK)
S_LABEL_B = X.Style(bold=True, color=INK)
S_WORKED = X.Style(color=INK, italic=True)
S_UNIT = X.Style(color=MUTED, align="center")
S_NOTE = X.Style(color=MUTED, wrap=True, valign="top")
S_TEXT = X.Style(color=INK, wrap=True)
S_MISSING = X.Style(fill=MISSING_FILL)
S_STATE = X.Style(color=MUTED, italic=True, align="right")
S_INPUT = X.Style(color=INPUT_BLUE, fill=INPUT_FILL, bold=True, border="bottom")
S_OUT = X.Style(bold=True, fill=OUT_FILL, border="top")


def fit(sh: X.Sheet, row: int, text: str, width: float) -> None:
    """The row's height for `text` wrapped in a column `width` characters wide (about 1.1 characters of text a width unit), never lower
    than another cell of the row already asked for."""
    lines = max(1, -(-len(text) // max(10, int(width * 1.1))))
    if lines > 1:
        sh.heights[row] = max(sh.heights.get(row, 0), min(409, 15 * lines + 2))
