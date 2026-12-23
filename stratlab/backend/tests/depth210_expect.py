"""depth210: W8 (company) and D24 (theme) say when an industry page has figures for under half of the measures it lists. The golden captures hold
the inputs of 19 Dec, before the measures were read, so many of them have one now. A test of the other checks reads a report through `but_for`:
its W8 or D24 findings (each P1, one a document, never a P0) set aside, and everything else graded as before, to the same expectation."""
from __future__ import annotations

CODES = ("W8", "D24")


def others(findings) -> list:
    """The findings but W8's and D24's, which are P1 and say how many measures have a figure."""
    for f in findings:
        if f.code in CODES:
            assert f.severity == "P1" and ("measures it lists" in f.message or "measures looked for" in f.message), f         # (R211: a page with none is left out)
    return [f for f in findings if f.code not in CODES]


def but_for(r):
    """The report graded without its W8 or D24 findings."""
    from app.company_engine.gates.run import held_under_a
    from app.theme_engine.gates.run import grade
    return held_under_a(grade(others(r.findings), r.incomplete))
