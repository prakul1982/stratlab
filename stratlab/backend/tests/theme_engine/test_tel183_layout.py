"""tel183 (live Telecom after Release 182 graded B 88: D3 on analysis pages 7 and 8, D1 on page 26): the part pages choose their picture
knowing which parts can draw a scatter (docs/sections/chain.alternate); a section's page that would lead with the picture the page before
leads with leads with another row of its own of another kind (layout/paginate leads); an appendix page of whole blocks under the fill
rule takes a block from a fuller one (layout/paginate rebalance)."""
from app.theme_engine.docs.sections.chain import alternate
from app.theme_engine.gates import design as D
from app.theme_engine.layout import tokens as tk
from app.theme_engine.layout.grid import CONTENT
from app.theme_engine.layout.paginate import LayoutBlock, SectionSpec, compose, lead_kind, paginate
from tests.theme_engine import r2a_fixtures as fx

PLAN = [False, True, False, True, False, True]          # six part pages: bars, scatter, ... ending on the scatter


def repeats(seq):
    return sum(1 for a, b in zip(seq, seq[1:]) if a == b)


def test_a_plan_every_part_can_draw_is_kept():
    assert alternate(PLAN, [True] * 6) == PLAN
    assert alternate([], []) == []
    assert alternate([True], [False]) == [False]


def test_a_part_that_cannot_draw_its_scatter_turns_the_alternation_not_a_repeat():
    # live Telecom: the Enterprise part (fourth page) had two of its three companies with a pair of measures
    got = alternate(PLAN, [True, True, True, False, True, True])
    assert got[3] is False and repeats(got) == 0
    assert got == [not x for x in PLAN]
    # one at the end: the alternation shifts by one page at most where it has to
    got = alternate(PLAN, [True, True, True, True, True, False])
    assert got[5] is False and repeats(got) == 0
    # two in a row that cannot: one repeat is unavoidable, and only one
    got = alternate(PLAN, [True, True, True, False, False, True])
    assert got[3] is False and got[4] is False and repeats(got) == 1


def _bars(i, h=2.6):
    return LayoutBlock(f"bars{i}", priority=1, span="half", min_h=h, max_h=h, build=fx.VISUALS["share_bars"], vkind="share_bars")


def _part(i):
    """A part's page: its bars beside its table, then what the largest do (word cards)."""
    return SectionSpec(f"p{i}", "P", f"Part {i}.", [_bars(i), LayoutBlock(f"t{i}", kind="table", span="half", table=fx.table(5)),
                                                    LayoutBlock(f"does{i}", priority=2, min_h=1.2, max_h=1.2, build=fx.VISUALS["icons"],
                                                                vkind="icons")])


def test_a_page_leading_with_the_kind_the_page_before_leads_with_leads_with_another_row():
    pg = paginate([_part(1), _part(2), _part(3)])
    leads = [lead_kind(pg.blocks[p.placements[0].block]) for p in pg.pages]
    assert leads == ["bar chart", "icons", "bar chart"]
    assert not [f for f in D.page_checks("analysis", compose(pg), pg) if f.code == "D3"]
    p = pg.pages[1]
    assert p.rows[0] == ["does2"] and p.rows[1] == ["bars2", "t2"]
    # the rows keep their heights and stay inside the page, the word cards on top, the bars and table under them
    box = {pl.block: pl.box for pl in p.placements}
    assert abs(box["does2"].y - pg.pages[0].placements[0].box.y) < 1e-6
    assert box["bars2"].y >= box["does2"].bottom - 1e-6 and abs(box["bars2"].y - box["t2"].y) < 1e-6
    assert max(b.bottom for b in box.values()) <= CONTENT.bottom + 1e-6
    assert any(m["action"] == "lead" for m in pg.moves)


def test_a_page_with_no_row_of_another_kind_is_left_for_the_gate():
    one = [SectionSpec(f"s{i}", "S", "S.", [LayoutBlock(f"v{i}", priority=1, min_h=4.6, max_h=4.6, build=fx.VISUALS["share_bars"],
                                                         vkind="share_bars")]) for i in range(2)]
    pg = paginate(one)
    assert any(f.code == "D3" for f in D.page_checks("analysis", compose(pg), pg))


def test_a_thin_appendix_page_takes_a_block_from_a_fuller_one():
    # first fit, tallest first: 2.4 + 1.65 + 0.77 on the first appendix page (over 90%), 1.33 + 0.77 + 0.77 on the second (about 55%)
    # (changed on purpose, ov252: notes, since loose lines of words at the back are one table now)
    hs = {"years:note": 2.4, "growth:note": 1.65, "m1:note": 0.77, "listed:note": 1.33, "m2:note": 0.77, "m3:note": 0.77}
    blocks = [LayoutBlock(k, kind="text", paras=["x"], min_h=h, appendix=True) for k, h in hs.items()]
    for b in blocks:
        b.need = (lambda h: (lambda w, table=None: h))(hs[b.id])
    pg = paginate([SectionSpec("s", "S", "S.", [LayoutBlock("v", priority=1, min_h=4.6, build=fx.VISUALS["icons"], vkind="icons")] + blocks)])
    apx = [p for p in pg.pages if p.kind == "appendix"]
    assert len(apx) == 2 and all(p.fill() >= tk.TARGET_FILL for p in apx)
    assert sorted(b for p in apx for r in p.rows for b in r) == sorted(hs)
    assert any(m["action"] == "rebalance" for m in pg.moves)
    assert not [f for f in D.page_checks("analysis", compose(pg), pg) if f.code == "D1"]
    for p in apx:                                   # rows stacked top down, none overlapping, inside the page
        bs = sorted((pl.box for pl in p.placements), key=lambda b: b.y)
        assert all(a.bottom <= b.y + 1e-6 for a, b in zip(bs, bs[1:])) and bs[-1].bottom <= CONTENT.bottom + 1e-6
