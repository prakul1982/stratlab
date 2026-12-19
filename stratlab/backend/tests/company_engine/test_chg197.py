"""chg197: the "What changed since the last deck" page counts only changes a reader can see. A market multiple is dated by each day's
close, so a later day is never a later figure of the industry's own measures, and a measure read the same as last time is no change
(HDFCBANK's 19 Dec deck drew a page for "P/B 2.2x in Dec 2026; the last deck had 2.2x in Dec 2026")."""
from __future__ import annotations

import copy

from app.company_engine import changes as C
from app.company_engine.model import build as MB
from tests.company_engine import cdeck1a_fixtures as FX

BUILT_AT = "2026-12-19T06:00:00+00:00"


def _prev(m, shift):
    snap = copy.deepcopy(C.snapshot(m))
    for k in snap["lens"]:
        shift(k)
    return snap


def test_a_market_multiple_a_day_later_is_no_change():
    m = MB.build(FX.golden("hdfcbank"), BUILT_AT)
    assert any(k["id"] == "pb" for k in C.snapshot(m)["lens"])

    def day_before(k):
        if k["id"] == "pb":
            k["end"] = "2026-12-17"
    assert [b["id"] for b in C._business(m, _prev(m, day_before))] == []


def test_a_measure_read_the_same_is_no_change_but_a_later_quarter_is():
    m = MB.build(FX.golden("hdfcbank"), BUILT_AT)

    def same_label_older_end(k):
        if k["id"] == "gnpa":
            k["end"] = "2026-09-29"                    # same month and reading: nothing a reader sees
    assert [b["id"] for b in C._business(m, _prev(m, same_label_older_end))] == []

    def last_quarter(k):
        if k["id"] == "gnpa":
            k["end"], k["label"], k["value"] = "2026-06-30", "Jun 2026", 1.17
    assert [b["id"] for b in C._business(m, _prev(m, last_quarter))] == ["gnpa"]
