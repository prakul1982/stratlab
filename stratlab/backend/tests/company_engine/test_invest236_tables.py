"""invest236 (a customer, 25 Dec 2026: on Infosys, HDFC Bank and Costco the years to Mar 2026 read under "Mar 2017 to Mar 2021"): every
table of years carries its own headings, in the document, on each page of the deck and the PDF, and in the Excel model. The web page's own
rule (docspec.ts sameColumn) is tested in frontend/unit/invest236-tables.test.mjs."""
from __future__ import annotations

import re

import pytest

from app.company_engine import serve
from app.company_engine.docs import workbook
from app.company_engine.model import build as MB
from app.theme_engine import files
from app.theme_engine.contracts import to_json
from tests.company_engine import cdeck1a_fixtures as FX

BUILT_AT = "2026-12-20T00:00:00+00:00"
SLUGS = ("hdfcbank", "tcs", "msft")


def _built(slug):
    inp = FX.golden(slug)
    return serve.build(inp["region"], inp["symbol"], built_at=BUILT_AT, inputs=inp, readers=MB.Readers())


@pytest.mark.parametrize("slug", SLUGS)
def test_a_table_of_years_names_each_years_figures_by_that_year(slug):
    """Each cell of the statements' tables is the figure of the year its own column is headed with."""
    js = to_json(_built(slug).spec)
    tables = [b for s in js["sections"] for b in s["blocks"] if str(b.get("id")).startswith("app:statements:")]
    assert tables
    seen = 0
    for t in tables:
        head = {c["id"]: c["label"] for c in t["columns"]}
        assert len(set(head.values())) == len(head)
        first, last = list(head.values())[1], list(head.values())[-1]
        assert first in t["title"] and last in t["title"]
        for r in t["rows"]:
            for cid, c in r["cells"].items():
                if cid != "line" and c.get("ref"):
                    assert c["ref"].split("@", 1)[1].split("@")[0] == head[cid], (r["cells"]["line"]["text"], cid)
                    seen += 1
    assert seen > 40


@pytest.mark.parametrize("slug", SLUGS)
def test_every_part_of_a_split_table_in_the_deck_has_its_headings_above_it(slug):
    js = to_json(_built(slug).spec)
    labels = {b["id"]: [c["label"] for c in b["columns"]] for s in js["sections"] for b in s["blocks"] if b["kind"] == "table"}
    checked = 0
    for page in files.pages_of(js, None):
        items = [(i, ox, oy) for i, ox, oy, _sc in page.walk()]
        heads = [(i, ox, oy) for i, ox, oy in items if getattr(i, "role", "") == "head"]
        for it, x0, y0 in items:
            m = re.fullmatch(r"(app:statements:\d+):col(\d+)(?::.*)?", str(getattr(it, "group", "") or ""))
            if not m:
                continue
            above = [(oy + h.y, h) for h, ox, oy in heads if oy + h.y < y0 + it.y and abs((ox + h.x + h.w) - (x0 + it.x + it.w)) < 0.02]
            assert above, (m.group(0), it.lines)
            near = max(above, key=lambda h: h[0])[1]
            assert " ".join(near.lines) == labels[m.group(1)][int(m.group(2))]
            checked += 1
    assert checked > 40


@pytest.mark.parametrize("slug", SLUGS)
def test_the_excel_model_has_every_year_side_by_side_under_one_row_of_years(slug):
    m = _built(slug).model
    book = workbook.build(m)
    years = [y.label for y in m.statements.years]
    for sh in book.sheets:
        rows = {}
        for (r, _c), cell in sh.cells.items():
            if cell.value in years:
                rows.setdefault(r, []).append(cell.value)
        if sh.name in ("Profit and loss", "Balance sheet", "Cash flow"):
            assert [got for got in rows.values() if len(got) == len(years)] and len(rows) == 1, (sh.name, rows)
        for got in rows.values():
            assert len(got) == len(set(got)), (sh.name, got)
