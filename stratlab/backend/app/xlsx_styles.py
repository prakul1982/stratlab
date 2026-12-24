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

# rel217 (a company's workbook): the band across a sheet's top, an answer first in words, a total ruled above and below, a subtotal, a share
# of sales under its amount, a block's own small heading
TOTAL_FILL, SAY_FILL = "EEF3F9", "FFF9E8"
S_BAND = X.Style(bold=True, size=14, color="FFFFFF", fill=NAVY)
S_BAND_SUB = X.Style(color=MUTED, fill=SECTION_FILL, size=10)
S_SAY = X.Style(color=INK, fill=SAY_FILL, wrap=True, valign="center")
S_TOTAL = X.Style(bold=True, color=INK, fill=TOTAL_FILL, border="total")
S_SUBTOTAL = X.Style(bold=True, color=INK, border="top")
S_SHARE = X.Style(color=MUTED, italic=True, size=10)
S_FOOT = X.Style(color=MUTED, size=10, wrap=True, valign="top")
S_MARK = X.Style(color=MUTED, size=9, align="center")
S_LINK = X.Style(color="1F5FBF", bold=True)
S_YOURS = X.Style(color=INPUT_BLUE, fill=INPUT_FILL, bold=True, border="bottom", align="right")


def fit(sh: X.Sheet, row: int, text: str, width: float) -> None:
    """The row's height for `text` wrapped in a column `width` characters wide (about 1.1 characters of text a width unit), never lower
    than another cell of the row already asked for."""
    lines = max(1, -(-len(text) // max(10, int(width * 1.1))))
    if lines > 1:
        sh.heights[row] = max(sh.heights.get(row, 0), min(409, 15 * lines + 2))
