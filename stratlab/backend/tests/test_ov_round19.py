"""ov r1, round 19 (31 Dec 2026): what the nineteenth reading found."""
from types import SimpleNamespace as N


def _fv(v):
    return N(value=v, usable=lambda: v is not None)


def _theme(members, net):
    figs = {s: N(figures=N(figures={"net": _fv(net.get(s))}, lender={}, insurer={}, us={})) for s in members}
    return N(layers=[N(def_=N(id="data"), members=members)], companies=figs, aggregates={})


def test_a_part_of_one_or_two_companies_is_few_and_not_missing():
    from app.theme_engine.docs import fmt, refs, spec as S
    ref = "layer:data:net:median"
    assert S.safe_cell(_theme(["A", "B"], {"A": 9.4, "B": 29.6}), ref) == {"text": fmt.TOO_FEW}
    assert S.safe_cell(_theme(["A", "B"], {}), ref) == {"text": fmt.DASH}                         # none has the figure: not stored
    assert S.safe_cell(_theme([], {}), ref) == {"text": fmt.DASH}
    assert not refs.of_few(_theme(["A", "B", "C"], {"A": 1.0, "B": 2.0, "C": 3.0}), ref)          # three are a median, not a few
    assert not refs.of_few(_theme(["A"], {"A": 1.0}), "layer:other:net:median")
    assert not refs.of_few(_theme(["A"], {"A": 1.0}), "theme:net:median")


def test_a_lenders_revenue_is_its_income_and_not_what_borrowers_pay(monkeypatch):
    from app.theme_engine.docs.sections import depth
    monkeypatch.setattr(depth, "usable", lambda ctx, ref: ref == "theme:revenue:sum")
    monkeypatch.setattr(depth, "_cell", lambda ctx, ref: [{"text": "$309.0 bn", "ref": ref}])
    monkeypatch.setattr(depth, "_on_arrow", lambda ctx, ref, *words: [{"text": words[0]}])
    monkeypatch.setattr(depth.S, "ref_cell", lambda m, ref, *_: {"text": "$309.0 bn", "ref": ref})
    items, _flows, head = depth._lender_flow(N(model=N(header=N(region="US"))))
    assert "".join(x["text"] for x in head) == "The lenders take in $309.0 bn of income a year"
    assert items[2]["title"]["text"] == "Borrowers and other customers"


def test_a_measure_named_inside_a_line_has_no_capital_unless_it_is_letters():
    from app.theme_engine.docs.sections.base import in_words
    assert [in_words(x) for x in ("Net margin", "EBITDA margin", "P/E", "ROCE", "Return on equity")] == \
        ["net margin", "EBITDA margin", "P/E", "ROCE", "return on equity"]


def test_a_quote_that_ends_with_its_own_stop_gets_no_second_one():
    from app.theme_engine.narrative import blurbs as BL
    from app.theme_engine.viz.bold_company import ended
    q = "In its own words: “We design and manufacture semiconductors that we sell to electronics designers and manufacturers all over the world.”"
    assert BL.short(q) == q and ended([q, "A line"]) == [q, "A line."]
    assert ended(["It sells pumps (made by Acme Ltd.)"]) == ["It sells pumps (made by Acme Ltd.)."]


def test_the_lines_the_pages_had_no_room_for_are_a_table_of_its_own_name():
    from app.theme_engine.layout.paginate import LayoutBlock, _Paginator
    p = _Paginator.__new__(_Paginator)
    line = LayoutBlock("lens_segment_mix", kind="text", paras=["Segment mix: not found for enough companies."])
    p.appendix, p.sections, p.blocks, p.moves = [(line, None)], [N(title="The measures that matter", blocks=[line])], {line.id: line}, []
    p.appendix_one_of_each()
    blk, table = p.appendix[0]
    assert blk.id == "lens_segment_mix_lines" and p.blocks["lens_segment_mix"] is line
    assert table.rows == [["The measures that matter", "Segment mix: not found for enough companies."]]
