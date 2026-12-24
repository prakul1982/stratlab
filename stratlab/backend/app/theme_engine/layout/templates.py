"""Page templates (plan section 4) by name: full, 8/4, 6/6, tiles plus visual, visual over table, and appendix. The paginator places the
blocks itself; the names go to the layout report and the gates."""
from __future__ import annotations

# span names a block can ask for, as (first column, columns) pairs per template position
SPAN_COLS = {"full": 12, "wide": 8, "narrow": 4, "half": 6}


def row_template(spans: list[str]) -> str:
    """The template a row of blocks with these spans takes."""
    if len(spans) == 1:
        return "full"
    if sorted(spans) == ["narrow", "wide"]:
        return "split_8_4"
    if spans == ["half", "half"]:
        return "split_6_6"
    raise ValueError(f"no template for a row of {spans}")


def page_template(row_spans: list[list[str]], kinds: list[list[str]] | None = None, appendix: bool = False) -> str:
    """A page's template name from its rows (for the layout report and the gates)."""
    if appendix:
        return "appendix"
    kinds = kinds or [[""] * len(r) for r in row_spans]
    flat = [k for r in kinds for k in r]
    if len(row_spans) >= 2 and flat and flat[0] == "tiles":
        return "tiles_visual"
    if len(row_spans) >= 2 and "table" in flat[1:] and flat[0] == "visual":
        return "visual_table"
    if len(row_spans) == 1:
        return row_template(row_spans[0])
    return "full"
