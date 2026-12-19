"""cfix192: the live shadow builds of five golden companies (18 Dec) failed A on layout. Each class is fixed for every company:

- HDFCBANK, its "Profit into cash" page 22% full and not led by a visual: the bank was read as a carmaker. Its stored segments name what
  it lends against ("Retail loans ... auto/two-wheeler, payments, agri"), and the conglomerate rule placed each segment by the first lens
  family its words name (family.segment_families), so "autos 53%, banks 21%" outvoted its theme layer, industry and own words. A
  lender's deck draws no cash page (a lender's cash from operations moves with its loan book and deposits, so the page is not drawn for
  banks, NBFCs or insurers); the defect was the family. Segments are now placed against the company's own family, as the revenue rules
  already placed them (family.place).
- ULTRACEMCO and HDFCBANK, a cover half empty: the "About this deck" table (with a rating-letter AI line of three lines and a two-line
  description) needed 2.80 in where the cover has 2.66, so the whole table, the disclaimer and the AI line with it, went to the
  appendix. The family and the theme are now one "Read as" row.
- APOLLOHOSP and ULTRACEMCO, "'A' collides with 'R'" under the price line: a rating action and a results day a few days apart. Markers
  whose letters would touch share one label (viz/events.mark_keys).
- ULTRACEMCO, a capex plan named in 150 characters took 3 lines beside a half-empty "When" column: the name column may pass 45% of the
  table when the other text columns keep their whole one-line width (layout/table.text_widths).
- APOLLOHOSP, BAJFINANCE, HDFCLIFE, HDFCBANK, two appendix pages 55-60% full: a table taller than a page split in even parts with no
  page holding five of its rows first. An appendix page with a part on it now takes a whole block from a page that stays over the rule
  (layout/paginate._Paginator.fill_parts)."""
from __future__ import annotations

import pytest

from app.company_engine import family as F
from app.company_engine import serve
from app.company_engine.contracts import AiText, Rating
from app.company_engine.docs import deck
from app.company_engine.docs.sections import base
from app.company_engine.gates import run
from app.company_engine.model import build as MB
from app.theme_engine.contracts import SourceRef, to_json
from app.theme_engine.gates.layout import laid_out
from app.theme_engine.layout import tokens as tk
from app.theme_engine.layout.checks import check_scene
from app.theme_engine.layout.grid import CONTENT
from app.theme_engine.layout.paginate import LayoutBlock, SectionSpec, paginate
from app.theme_engine.layout.table import TableSpec, measure_table
from app.theme_engine.viz import events
from tests.company_engine import cdeck1a_fixtures as FX

BUILT_AT = "2026-12-16T00:00:00+00:00"
BANK_LAYER = {"theme": "Private banks", "layer": "Large deposit-led universal banks", "url": "/themes/in/private-banks"}
LOAN_BOOK = [  # the shape of live HDFCBANK's stored segments (18 Dec 2026): a loan book by borrower, its share of AUM
    {"name": "Retail loans", "share_pct": 53.0,
     "what": "Mortgages and retail assets (personal loans, auto/two-wheeler, payments, agri); share is of AUM mix"},
    {"name": "Small and mid-market", "share_pct": 21.0, "what": "Business banking and commercial transportation loans"},
    {"name": "Corporate & other wholesale", "share_pct": 26.0, "what": "Loans to large corporates and other wholesale borrowers"},
]


# ---------- the family: a bank's loan book is a bank's business ----------
def _bank(segments):
    inp = FX.capture(symbol="BANKX", themes=[BANK_LAYER], industry=("Banks", "Private Sector Bank"))
    inp["segments"] = segments
    return inp


def test_a_bank_whose_loans_are_named_by_what_they_lend_against_stays_a_bank():
    p = F.pick(_bank(LOAN_BOOK))
    assert p.family == "banks" and not p.diversified
    assert p.evidence[0].kind == "theme_layer"


def test_its_segments_are_placed_against_its_own_family():
    assert {f for f, _s, _n in F.segment_families(LOAN_BOOK, "banks")} == {"banks"}
    assert "autos" in {f for f, _s, _n in F.segment_families(LOAN_BOOK)}          # by its words alone, as before


def test_a_true_conglomerate_is_still_one():
    # segments whose own words name another family and nothing of the company's own stay in that family
    segs = [{"name": "Hotels", "share_pct": 40.0, "what": "Luxury hotels and resorts"},
            {"name": "Cement", "share_pct": 35.0, "what": "Grey cement plants"},
            {"name": "Software services", "share_pct": 25.0, "what": "IT outsourcing for banks"}]
    assert F.conglomerate(segs) is not None


def test_a_bank_read_from_its_loan_book_draws_no_cash_page():
    m = MB.build(_bank(LOAN_BOOK), BUILT_AT, MB.Readers())
    assert m.header.family == "banks"
    spec = deck.build(m)
    assert "cash" not in [s.kind for s in spec.sections]


# ---------- the cover keeps its "About this deck" table ----------
@pytest.fixture(scope="module")
def long_cover():
    """Golden HDFC Bank with a rating read from the agency's letter (a three-line AI row) and a two-line description of the business."""
    c = FX.companies()["hdfcbank"]
    b = serve.build(c["region"], c["symbol"], built_at=BUILT_AT, inputs=FX.golden("hdfcbank"), readers=MB.Readers())
    r = Rating(date="2026-08-20", agency="CRISIL", rating="CRISIL AAA", action="reaffirm",
               source_ref=SourceRef(kind=base.LETTER_KIND, ref="https://x/letter.pdf", as_of="2026-08-20"))
    words = ("HDFC Bank is India's largest private sector bank. It takes deposits from retail, small business and corporate customers "
             "and lends them out as mortgages, retail assets, small and mid-market loans and corporate loans.")
    biz = b.model.business.model_copy(update={"summary": AiText(text=words)})
    m = b.model.model_copy(update={"ratings": list(b.model.ratings) + [r], "business": biz})
    return to_json(deck.build(m))


def test_the_cover_keeps_its_table_with_a_three_line_ai_row(long_cover):
    pages, pg, _req, _app = laid_out(long_cover)
    first = pg.pages[0]
    assert [pl.block for pl in first.placements] == ["cover_tiles", "about"]
    assert first.fill() >= tk.TARGET_FILL
    cover = next(s for s in long_cover["sections"] if s["kind"] == "cover")
    rows = next(b for b in cover["blocks"] if b["id"] == "about")["rows"]
    said = " ".join(str(p.get("text")) for r in rows for p in (r["cells"]["text"] if isinstance(r["cells"]["text"], list)
                                                                else [r["cells"]["text"]]))
    assert "rating letter" in said and "Private banks theme" in said and "banks family" in said
    assert [r["key"] for r in rows if r["key"] == "theme"] == []           # said in the "Read as" row


# ---------- the price line's markers ----------
def test_markers_a_few_days_apart_share_one_label():
    got = events.mark_keys([(5.0, "A", "2026-02-01"), (5.03, "R", "2026-02-04"), (6.0, "R", "2026-05-20"), (6.02, "R", "2026-05-22")],
                           tk.SMALL)
    assert [k for _a, _b, k, _d in got] == [["A", "R"], ["R"]]
    assert events.mark_keys([(1.0, "R", "2025-01-01"), (2.0, "A", "2025-06-01")], tk.SMALL) == [
        (1.0, 1.0, ["R"], "2025-01-01"), (2.0, 2.0, ["A"], "2025-06-01")]


def test_a_price_line_with_close_markers_has_no_label_collision():
    line = [{"date": f"{2017 + i // 12}-{i % 12 + 1:02d}-28", "value": 100.0 + i, "display": f"₹{100 + i}"} for i in range(118)]
    marks = [{"date": "2026-08-10", "key": "A", "name": "rating action"}, {"date": "2026-08-12", "key": "R", "name": "results day"},
             {"date": "2026-08-20", "key": "A", "name": "rating action"}, {"date": "2026-10-20", "key": "R", "name": "results day"}]
    sc = events.price_events(line, w=12.13, h=3.0, markers=marks, line_name="The share")
    assert [f for f in check_scene(sc) if f.code == "L5"] == []
    assert sc.meta["markers"] == 4


# ---------- a long name beside a short column ----------
def test_a_long_plan_takes_two_lines_when_the_other_columns_have_room():
    plan = ("Grey cement capacity addition planned for FY27 (greenfield at Visakhapatnam, Shahjahanpur, Petnikota; brownfield at Patratu, "
            "Pali; slag mills)")
    t = TableSpec(["Plan", "When", "Status"], [["Ultravolt wires and cables business investment",
                                                "balance to be spent in the next maybe 2 quarters", "under way"],
                                               [plan, "FY27", "under way"]], [False, False, False])
    lay = measure_table(t, CONTENT.w)
    assert not [p for p in lay.problems if p.startswith("name '")]


def test_a_name_that_fits_in_45_percent_keeps_its_width():
    t = TableSpec(["Name", "What"], [["Short name", "x " * 200]], [False, False])
    lay = measure_table(t, CONTENT.w)
    assert lay.widths[0] < CONTENT.w * 0.45


# ---------- an appendix page with a table's part on it ----------
def _table(bid, n, prio=3):
    t = TableSpec(["Measure", "Latest"], [[f"{bid} row {i}", f"{i}.0%"] for i in range(n)], [False, True])
    return LayoutBlock(bid, "table", priority=prio, table=t, appendix=True, splittable=n > 5)


def test_a_thin_page_of_a_split_table_takes_a_small_block(monkeypatch):
    # an 18-row table splits 9 + 9 (each part 55% of a page: no page had room for five of its rows); before cfix192 the two one-row
    # tables stayed on the page of the 11-row one (88%) and the parts' pages were left at 55%
    sec = SectionSpec("s", "A section", "A headline", [
        LayoutBlock("words", "text", priority=1, paras=["A finding."]),
        _table("big", 18), _table("mid", 11), _table("one", 1), _table("two", 1)])
    # (changed on purpose, ui197 round 2: a table a few rows over a page is now set closer onto one page, never a page and a part: the
    # 18-row table takes one page and no part is left thin; the cfix192 rule is checked below with that closer setting off)
    pg = paginate([sec])
    app = [p for p in pg.pages if p.kind == "appendix"]
    assert len(app) == 2 and not any(pl.part for p in app for pl in p.placements) and all(p.fill() >= tk.TARGET_FILL for p in app)
    from app.theme_engine.layout import paginate as PG
    from app.theme_engine.layout.table import PAD_Y
    monkeypatch.setattr(PG, "DENSE_PAD", PAD_Y)
    pg = paginate([sec])
    app = [p for p in pg.pages if p.kind == "appendix"]
    assert len(app) == 3 and sum(1 for p in app if any(pl.part for pl in p.placements)) == 2
    assert all(p.fill() >= tk.TARGET_FILL for p in app), [round(p.fill(), 3) for p in app]
    assert sorted(pl.block for p in app for pl in p.placements if pl.part is None) == ["mid", "one", "two"]


@pytest.mark.parametrize("slug", FX.slugs())
def test_no_golden_deck_has_a_page_under_the_fill_rule(slug):
    c = FX.companies()[slug]
    b = serve.build(c["region"], c["symbol"], built_at=BUILT_AT, inputs=FX.golden(slug), readers=MB.Readers())
    r = run.whole(b, b.spec)
    assert [f.message for f in r.findings if f.code in ("D1", "L4", "L5", "L1", "L3", "W6")] == []
