"""The Results page's five boxes (the redesign, 30 Dec 2026): how many companies stand in each, whatever is chosen or filtered."""
from datetime import date

from app import results


def test_the_five_boxes_count_every_company_once_a_day():
    row = lambda s, d, out=None: {"symbol": s, "date": d, "out": out}          # noqa: E731
    rows = [row("OLD", "2026-10-20"), row("A", "2026-10-26"), row("B", "2026-10-28", {"at": "2026-10-28"}), row("C", "2026-10-28"), row("D", "2026-11-03"), row("E", "2026-11-09"), row("F", "2026-12-01")]
    got = results.groups_of(rows, {"C", "F", "OLD"}, date(2026, 10, 26), date(2026, 10, 28))
    assert got == {"this": 3, "next": 1, "later": 2, "mine": 2, "held": 2}
