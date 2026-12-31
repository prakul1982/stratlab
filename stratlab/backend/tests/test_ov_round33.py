"""ov r1, round 33: what a page-by-page reading found, one rule each."""
import json

from app.company_engine.compare import doc as D
from app.theme_engine import files
from app.theme_engine.contracts import to_json
from app.theme_engine.gates import layout as GL
from tests.company_engine import compare_fixtures as CF


def _moved(m, months: int):
    """The model with every year's end moved back by some months, and its prices a day older."""
    from datetime import date
    ys = []
    for y in m.statements.years:
        e = date.fromisoformat(y.end)
        k = e.year * 12 + e.month - 1 - months
        ys.append(y.model_copy(update={"end": date(k // 12, k % 12 + 1, 28).isoformat()}))
    return m.model_copy(update={"statements": m.statements.model_copy(update={"years": ys}),
                                "header": m.header.model_copy(update={"prices_as_of": "2026-12-01"})})


def test_a_year_that_is_filed_and_not_held_is_named_as_the_companys_own():
    """Broadcom beside NVIDIA and AMD: "Not filed for Dec 2025 / Jan 2026", of a balance sheet filed for Oct 2025."""
    cs = CF.compare_set("hindunilvr", "itc")
    m = cs.members["ITC"]
    lines = {**m.statements.lines, "net_worth": m.statements.lines["net_worth"][:-1] + [None]}
    cs.members["ITC"] = m.model_copy(update={"statements": m.statements.model_copy(update={"lines": lines})})
    cmp = D.Cmp(cs)
    c = D.year_cols(cmp, "st:net_worth", None, most=60)[-1]
    assert "ITC" not in c["of"] and D.own_year(cmp, "ITC", c) == c["label"]
    # no year of its own in the column: not filed for it
    st = m.statements
    short = m.model_copy(update={"statements": st.model_copy(update={"years": st.years[:-1], "lines": {k: v[:-1] for k, v in st.lines.items()}})})
    cs.members["ITC"] = short
    cmp = D.Cmp(cs)
    c = D.year_cols(cmp, "st:net_worth", None, most=60)[-1]
    assert D.own_year(cmp, "ITC", c) == ""


def test_closes_of_more_than_one_day_run_to_the_last():
    """NVIDIA's price of 23 Dec under "Prices at the close of 24 Dec 2026", the day of the two beside it."""
    cs = CF.compare_set("hindunilvr", "itc")
    same = D.build(cs)
    line = GL.source_line(same)
    day = cs.members["ITC"].header.prices_as_of
    for s in cs.members:
        cs.members[s] = cs.members[s].model_copy(update={"header": cs.members[s].header.model_copy(update={"prices_as_of": day})})
    assert "prices_to" not in D.header_of(D.Cmp(cs))
    cs.members["ITC"] = cs.members["ITC"].model_copy(update={"header": cs.members["ITC"].header.model_copy(update={"prices_as_of": "2020-01-01"})})
    spec = D.build(cs)
    assert "exchange closes to " in GL.source_line(spec) and "exchange closes" in line
    words = " ".join(" ".join(getattr(x, "lines", []) or []) for x in files.pages_of(to_json(spec), None)[0].items)
    assert "Prices to the close of" in words and "Prices at the close of" not in words


# ---------- a year's profit from outside the business, on every page that prints it ----------
def _outside():
    from tests.test_ov_round1 import with_lines
    return with_lines(CF.golden("voltas"), sales=1000.0, ebitda=-50.0, other_income=900.0, pbt=600.0, profit=590.0)


def test_a_page_of_its_own_says_again_where_the_years_profit_came_from():
    """Tata Motors Passenger Vehicles: "The net margin was 24.6% in Mar 2026" on the page after the one that says the profit was not the business's; and the
    web page, whose first block is not the deck's picture, said it nowhere."""
    from app.company_engine.docs import deck, web
    from app.company_engine.docs.sections import one_offs
    from app.company_engine.docs.sections.base import Ctx
    from app.theme_engine import bridge
    m = _outside()
    spec = deck.build(m)
    said = 0
    for sec in to_json(spec)["sections"]:
        t = one_offs.note(Ctx(m), sec["kind"])
        for b in sec["blocks"]:
            if t and (b["meta"] or {}).get("own_page") and one_offs._ABOUT.search(json.dumps(b)):
                assert t in bridge.any_block(b).excluded_note and t not in b["excluded_note"]
                said += 1
    assert said, "no page of its own to try the rule on"
    for sec in web.build(m, spec=spec).sections:
        t = one_offs.note(Ctx(m), sec.kind)
        words = " ".join(f"{b.excluded_note} {b.how_to_read}" for b in sec.blocks)
        if t and sec.kind in ("financials", "margins"):
            assert words.count(t) == 1
        assert not any(k in b.meta for b in sec.blocks for k in ("again", "web_note"))


def test_blocks_with_no_name_are_not_called_narrow():
    from app.theme_engine.viz import bold
    c = lambda v, s: {"value": v, "text": s}          # noqa: E731
    p = lambda n, s, m, e, sh: {"name": n, "sales": c(s, str(s)), "margin": c(m, f"{m}%"), "profit": c(e, str(e)), "share": sh}          # noqa: E731
    parts = [p("A", 100, 30, 30, "60.0%"), p("B", 80, 18, 15, "38.0%"), p("A part with a long name of its own", 3, 20, 0.6, "2.0%")]
    words = " ".join(" ".join(getattr(x, "lines", []) or []) for x in bold.profit_pool(parts, w=12, h=5).items)
    assert "with no name on" in words and "narrow" not in words


def test_a_scale_of_figures_above_zero_has_no_step_below_it():
    """NVIDIA's peers: a step of "-200" on a scale of P/E."""
    from app.theme_engine.viz.bold_company import _domain
    _, _, ticks = _domain([12.0, 30.0, 45.0, 1100.0], [0.4, 0.5, 0.6, 0.3], 5.0)
    assert ticks and min(ticks) >= 0
    assert min(_domain([-300.0, 30.0, 400.0], [0.2] * 3, 5.0)[2]) < 0


def test_a_note_on_a_peers_figure_names_the_figure():
    """Marathon Bancorp under "As filed": "moved +19.2 pts on the year", with no word of what moved."""
    from app.company_engine.docs import workbook as W
    m = CF.golden("voltas")
    fv = m.statements.lines["sales"][-1]
    fv = fv.model_copy(update={"key": "net_margin", "value": 9.1, "unit": "%", "note": "moved +19.2 pts on the year", "source": fv.source.model_copy(update={"ref": ""})})
    p = m.peers.members[0]
    p = p.model_copy(update={"figures": {"pe": fv.model_copy(update={"key": "pe", "value": 20.0, "unit": "x", "note": ""}), "net_margin": fv}})
    m = m.model_copy(update={"peers": m.peers.model_copy(update={"members": [p, *m.peers.members[1:]]})})
    sh = W.build(m).get("Sources")
    words = [str(c.value) for c in sh.cells.values() if c.value]
    assert "Net margin moved +19.2 pts on the year" in " ".join(words) and "As filed" not in words, words
