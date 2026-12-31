"""Overhaul of the deck engine, round 37 of reading (31 December 2026): a rule each, for both markets."""
from app.company_engine.contracts import CompanyQuarter
from app.company_engine.docs import drawn as DR
from app.company_engine.docs.sections import base, closing
from app.company_engine.model import ratios as RT
from app.theme_engine.layout.scene import Circle, Line, Scene, Text, mark_overlaps, seg_hits_box
from app.theme_engine.viz import bold_company
from tests.company_engine import compare_fixtures as CF


def test_a_change_that_says_nothing_is_marked_under_its_column_and_in_the_table():
    """Nimbus Projects: ₹218 cr against ₹0.8 cr the year before, a change of +26,192.8%, had nothing under its column and "–" ("not stored") in the table."""
    m = CF.golden("tcs")
    ends = [("2025-06-30", "Jun 2025", 10.0, -5.0), ("2025-09-30", "Sep 2025", 0.83, 4.0), ("2026-06-30", "Jun 2026", 12.0, 6.0), ("2026-09-30", "Sep 2026", 218.23, 5.0)]
    qs = RT.quarter_changes([CompanyQuarter(period_end=e, label=n, sales=s, profit=p) for e, n, s, p in ends])
    ctx = base.Ctx(model=m.model_copy(update={"quarterly": m.quarterly.model_copy(update={"quarters": qs})}))
    said = {r["label"]: (r["mid"] or {}).get("text") for r in DR.quarters(ctx, [x[1] for x in ends], "Sales").meta["rows"]}
    assert said == {"Jun 2025": None, "Sep 2025": None, "Jun 2026": "+20.0%", "Sep 2026": "n.m."}
    table = next(b for b in closing.appendix(ctx).blocks if b.id == "app:quarters")
    rows = {r["key"]: [r["cells"][f"q{i}"]["text"] for i in range(4)] for r in table.rows}
    assert rows["sales_yoy"] == ["–", "–", "+20.0%", "n.m."] and rows["profit_yoy"] == ["–", "–", "n.m.", "+25.0%"]


WHEELERS = [("Zelio E-Mobility", 25.4, 18.8, 2656), ("Wardwizard Innovations & Mobility", 1.5, 0.6, 85), ("Supertech EV", 11.6, 0.6, 32), ("Gulf Oil Lubricants India", 24.1, 3.2, 5302),
            ("Ola Electric Mobility", -43.2, 4.1, 14896), ("Ather Energy", -19.9, 20.4, 85811), ("Hero MotoCorp", 28.1, 4.5, 105000), ("TVS Motor", 33.6, 17.8, 203000),
            ("Eicher Motors", 24.0, 8.8, 227000), ("Bajaj Auto", 29.2, 7.8, 284000)]


def test_no_line_runs_through_a_name_written_inside_a_circle():
    """Zelio E-Mobility's peers: the line to Hero MotoCorp struck out "P/B 8.8x" inside Eicher Motors' circle, and the check of the page read only the names beside."""
    pts = [{"name": n, "x": x, "y": y, "size": s, "display_x": f"{x}%", "display_y": f"{y}x", "me": not i} for i, (n, x, y, s) in enumerate(WHEELERS)]
    seen = 0
    for w, h in ((12.133, 4.4), (12.133, 5.0), (12.133, 5.2), (12.133, 5.4), (9.0, 4.0)):
        sc = bold_company.peer_circles(pts, w=w, h=h, x_label="Return on equity", y_label="P/B", unit="%", y_word="P/B", missing="Not drawn, with no ROE or no P/B: Ebix.", sub="A bigger circle is worth more.")
        lines = [it for it in sc.items if isinstance(it, Line) and it.role == "leader"]
        names = [it for it in sc.items if isinstance(it, Text) and it.role == "inside"]
        seen += len(names)
        assert not [(" ".join(t.lines), w, h) for t in names for ln in lines if seg_hits_box(ln.x1, ln.y1, ln.x2, ln.y2, t.ink())]
        assert mark_overlaps(sc) == []
    assert seen


BANKS = [("South Plains Financial", 11.8, 1.4, 686), ("First Community Bankshares", 9.7, 1.4, 694), ("Financial Institutions", 11.9, 1.1, 678), ("SmartFinancial", 9.1, 1.2, 670),
         ("Orrstown Financial Services", 13.7, 1.2, 714), ("Peapack Gladstone Financial", 5.7, 1.0, 656), ("Great Southern Bancorp", 11.2, 1.1, 721), ("Alerus Financial", 3.1, 1.3, 723),
         ("Shore Bancshares", 10.1, 1.1, 638), ("Southern Missouri Bancorp", 12.2, 1.1, 635), ("Mid Penn Bancorp", 6.9, 0.9, 741)]


def test_a_line_keeps_off_the_names_it_passes():
    """South Plains Financial's peers: the line to Southern Missouri Bancorp stood on the first letter of "Financial Institutions"."""
    pts = [{"name": n, "x": x, "y": y, "size": s, "display_x": f"{x}%", "display_y": f"{y}x", "me": not i} for i, (n, x, y, s) in enumerate(BANKS)]
    drawn = 0
    for h in (4.4, 4.6, 4.8, 5.0, 5.2):
        sc = bold_company.peer_circles(pts, w=12.133, h=h, x_label="Return on equity", y_label="P/B", unit="%", y_word="P/B", sub="A bigger circle is worth more.")
        names = [t.ink() for t in sc.items if isinstance(t, Text) and t.role in ("inside", "label")]
        for ln in (it for it in sc.items if isinstance(it, Line) and it.role == "leader"):
            drawn += 1
            own = lambda b: abs(min(max(ln.x2, b.x), b.right) - ln.x2) < 0.02 and abs(min(max(ln.y2, b.y), b.bottom) - ln.y2) < 0.02          # noqa: E731
            assert not [b for b in names if seg_hits_box(ln.x1, ln.y1, ln.x2, ln.y2, b, -0.02) and not own(b)]
    assert drawn


def test_the_page_s_check_reads_the_names_inside_too():
    sc = Scene(4, 3)
    sc.circle(2, 1.5, 0.8, "AFC0E6", role="circle")
    sc.text(1.6, 1.4, 0.8, "P/B 8.8x", 10, role="inside")
    sc.line(0.5, 1.48, 3.5, 1.48, "888888", 0.5, role="leader")
    assert any("runs through label 'P/B 8.8x'" in x for x in mark_overlaps(sc)) and any(isinstance(it, Circle) for it in sc.items)


def test_a_part_s_growth_of_two_companies_is_few_not_missing():
    """US Cybersecurity's parts side by side: "–", not stored, for the growth of Cloud security, whose Zscaler and Cloudflare print theirs four pages on."""
    from datetime import date

    from app import xlsx_book as X
    from app.theme_engine import files
    from app.theme_engine.docs import refs
    from app.theme_engine.docs import workbook as W
    from tests.theme_engine import r2b_fixtures as TF
    m, about = TF.golden(next(s for s in TF.golden_slugs() if "defence" in s))
    ref = next(r for r, a in m.aggregates.items() if r.startswith("layer:") and r.endswith(":revenue_3y:growth") and a.value is not None)
    lid = ref.split(":")[1]

    def cell(n: int) -> tuple[str, bool]:
        left = m.model_copy(update={"aggregates": {**m.aggregates, ref: m.aggregates[ref].model_copy(update={"value": None, "n": n, "complete": False})}})
        assert not refs.usable(left, ref)
        spec = files.document(left, "analysis", about, None)
        card = next(b for s in spec["sections"] for b in s["blocks"] if b["id"] == "scorecard")
        book = W._Builder(left, date(2026, 12, 30)).build()
        sh, top = next((s, r) for s in book.sheets for (r, _c), c in s.cells.items() if str(c.value).startswith("Growth of the companies together"))
        block = [c.value for (r, _c), c in sh.cells.items() if top < r <= top + 1 + len(m.layers)]
        return next(r for r in card["meta"]["rows"] if r["key"] == lid)["cells"]["revenue_3y"]["text"], "few" in block
    assert cell(2) == ("few", True) and cell(0) == ("–", False)


def test_a_half_year_s_sales_are_no_claim():
    from app import adds_up as A
    assert not A._CLAIMING.search("Sales in the half-year to Sep 2026 were <0>, <1> on a year before") and A._CLAIMING.search("half of its peers are priced lower")


def test_the_workbook_says_why_a_margin_is_not_meaningful():
    """Nimbus Projects' quarters: ₹53 cr of profit on ₹2 cr of sales is n.m., and the note under them spoke of sales of nil only."""
    from app.company_engine.docs import workbook as CWB
    from tests.company_engine import test_gold196 as T
    said = " ".join(str(c.value) for s in CWB.build(T._built("tatapower").model).sheets if s.name in ("Quarters", "Ratios", "Cover") for c in s.cells.values() if c.value)
    assert said.count("the profit is above the sales or a loss is more than twice the sales") == 2 and "a loss of more than twice them" in said
