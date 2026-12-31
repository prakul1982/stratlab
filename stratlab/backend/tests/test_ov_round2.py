"""The engine's review, round 2 (30 Dec 2026): what a reader found in eighteen more decks and two workbooks, each as one rule of the shared engine."""
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import deals, report_card as RC, shareholders, stock_pages as SP
from app.company_engine.docs import drawn as DR
from app.company_engine.docs import refs as R
from app.company_engine.docs.sections import base, closing, lens, management as MG, market, one_offs, risks
from app.company_engine.figures import ownership
from app.company_engine.model import valuation as V
from app.deckkit import text as DT
from app.intel import filings, theme_data
from app.theme_engine.contracts import FigureValue
from app.theme_engine.docs.sections import depth
from app.theme_engine.lens import library
from app.theme_engine.viz import bold_account
from tests.company_engine import compare_fixtures as CF


def ctx(slug):
    return base.Ctx(model=CF.golden(slug))


# ---------- the figure and the years behind it ----------
def test_a_growth_stands_on_the_years_its_sentence_names():
    c = ctx("maruti")
    for rid, n in (("sales_cagr_10y", 11), ("sales_cagr_5y", 6), ("profit_cagr_3y", 4)):
        assert base.years_behind(c, rid) == c.years[-n:]
    ref = f"co:{c.sym}:sales_cagr_10y"
    got = DR.findings(c, [{"key": "growth", "text": [{"text": "Sales grew "}, base.cell(c, ref), {"text": " a year over ten years"}]}])
    card = next(iter(v for k, v in got.meta.items() if isinstance(v, list)))[0]
    assert [p["label"] for p in card["series"]] == c.years[-11:] and card["all_years"]
    assert bold_account.MOST_YEARS == 11


def test_a_percentage_filed_in_whole_points_has_no_decimal():
    m = CF.golden("maruti")
    Y = m.statements.years[-1].label
    q = m.quarterly.quarters[-1]
    assert R.display(m, f"st:tax_pct@{Y}") == "23%" and R.display(m, f"q:opm@{q.label}") == f"{q.opm:.0f}%"
    assert "." in R.display(m, f"rs:ebitda_margin@{Y}") and "." in R.display(m, f"rs:net_margin@{Y}")          # worked out from the lines: a decimal
    us = CF.golden("msft")
    assert not R.filed_in_points(us, "tax_pct") and R.filed_in_points(m, "tax_pct") and not R.filed_in_points(m, "net_margin")


def test_other_income_that_grew_with_the_business_lifts_no_year():
    steady = [("Mar 2021", 3046, 4389), ("Mar 2022", 1861, 3880), ("Mar 2023", 2415, 8264), ("Mar 2024", 4248, 13488), ("Mar 2025", 5199, 14500), ("Mar 2026", 4569, 14680)]
    assert one_offs._lifted(steady) == []
    gain = [("Mar 2022", 200, 1000), ("Mar 2023", 210, 1100), ("Mar 2024", 230, 1200), ("Mar 2025", 1500, 2400)]
    assert one_offs._lifted(gain) == ["Mar 2025"]


def test_a_year_of_loss_has_no_multiple_and_nothing_left_unread():
    m = CF.golden("voltas")
    val = m.valuation.model_copy(update={"pe": FigureValue(key="pe", unit="x", state="n.a.", flags=["loss"])})
    got = V.assumes(val, "consumer", False, m.statements, m.ratios, m.peers, {})
    assert got.state == "not_meaningful" and got.why == "a year of loss has no P/E"


def test_six_years_stand_in_one_table():
    ys = [f"Mar {y}" for y in range(2016, 2027)]
    assert closing.spans_of_years(ys[-6:]) == [ys[-6:]] and closing.spans_of_years([]) == []
    for n in range(7, 12):
        a, b = closing.spans_of_years(ys[-n:])
        assert a + b == ys[-n:] and abs(len(a) - len(b)) <= 1 or len(b) == closing.CHUNK


# ---------- the peers ----------
def fv(**kw):
    return FigureValue(key="net_margin", value=12.0, unit="%", **kw)


def test_a_peer_left_out_is_named_with_its_own_reason():
    assert market._out_why(fv()) == ""
    assert "gain from outside" not in market._out_why(fv(state="check", flags=["not reconciled: " + theme_data.NO_EBITDA]))


def test_an_industry_from_the_sec_reads_as_words():
    class C:
        model = CF.golden("msft")
    assert "Nec" not in market._industry(C, "Commercial Banks, Nec")
    C.model = CF.golden("maruti")
    assert market._industry(C, "Passenger Cars & Utility Vehicles") == "Passenger Cars & Utility Vehicles"


# ---------- what management said ----------
def test_a_figure_told_as_done_is_no_promise():
    for w in ("done", "did", "clocked", "registered", "recorded"):
        assert RC._PAST_VERB.search(f"we {w} 11% growth last year")
    assert not RC._PAST_VERB.search("we expect 11% growth this year")


def test_dollars_named_by_a_rupee_filer_stay_dollars():
    g = {"unit": "crore", "what": "Additional investment of about US$ 100 million (amount is in US dollars, not crore)", "quote": "about US$100 million", "value": "100"}
    assert RC._ASIDE.sub("", g["what"]) == "Additional investment of about US$ 100 million"
    assert RC.in_dollars({"unit": "million", "what": g["what"]}) and not RC.in_dollars({"unit": "crore", "what": g["what"]}) and not RC.in_dollars({"unit": "million", "what": "tonnes"})


def test_a_promise_with_no_figure_says_so():
    assert MG.NO_TARGET == "No figure named" and MG.NO_FIGURE == "Not checked"


def test_a_share_on_the_segments_page_is_not_said_to_be_missing():
    class P:
        label = ""

    class Val:
        basis, period = "segment", P

        def usable(self):
            return True

    class K:
        history, values = [], [Val()]
    assert lens._of_the_split(K) and not lens._of_the_split(None)


# ---------- names and words ----------
def test_names_are_written_as_words_and_never_cut():
    assert deals.letters_in_capitals("Life Insurance Corporation Of India") == "Life Insurance Corporation of India"
    assert deals.letters_in_capitals("The Bank Of New York Mellon") == "The Bank of New York Mellon"
    assert deals.tidy_party("LIFE INSURANCE CORPORATION OF INDIA - ULIF00320091") == "Life Insurance Corporation of India"
    cut = ["KOTAK MAHINDRA TRUSTEE CO LTD A/C KOTAK CONSUMPTIO", "SUZUKI MOTOR CORPORATION"]
    assert len(cut[0]) == deals.CUT and deals.whole_words(cut[0], cut) == "KOTAK MAHINDRA TRUSTEE CO LTD A/C KOTAK"
    whole = cut + ["Pilani Investment and Industries Corporation Limited"]          # a longer name beside it: this filing cuts nothing
    assert deals.whole_words(cut[0], whole) == cut[0] and deals.whole_words(cut[1], cut) == cut[1]
    rows = {"rows": [[n, "Mutual fund", "public", 10, 1.2] for n in cut]}
    assert [h.holder for h in ownership.named_holders({"q": {"2026-09-30": rows}})[0]][0].endswith("Account Kotak")
    assert shareholders._rows(rows)[0]["name"].endswith("A/C KOTAK") and shareholders._rows(rows)[0]["key"] == shareholders.norm(cut[0])


def test_a_company_name_keeps_its_small_words():
    assert SP.proper_name("SOCIEDAD QUIMICA Y MINERA DE CHILE S.A.", "SQM").count(" y ") == 1
    assert "Fund (I)" in DT.clean_name("Investment Fund(I) Ltd")


def test_an_esg_rating_is_no_credit_rating():
    assert filings.classify("General Updates", "ESG rating by SES ESG Research Private Limited")[0] == "esg_rating"
    assert filings.classify("Credit Rating", "CRISIL has reaffirmed its rating")[0] == "rating"
    assert filings.classify("Credit Rating", "ICRA has downgraded the rating")[0] == "rating_down"


def test_the_results_table_heads_start_in_capitals():
    import inspect
    assert '"Against the close of"' in inspect.getsource(risks)


# ---------- themes ----------
def test_the_measure_says_its_period_and_not_a_month():
    raw = json.loads((Path(library.__file__).parent / "lenses" / "autos.json").read_text(encoding="utf-8"))
    words = json.dumps(raw)
    assert "latest month" not in words and "in the period" in words


@pytest.mark.parametrize("n,said", [(2, "Of the two parts drawn, "), (4, "")])
def test_a_part_leads_only_the_parts_drawn(monkeypatch, n, said):
    monkeypatch.setattr(depth, "sized_layers", lambda _c: list("abcd"))          # ov r35: a part of one or two companies too
    got = depth._of_drawn(None, [{}] * n)
    assert "".join(s["text"] for s in got) == said


def test_growth_a_year_is_said_once():
    assert all("years a year" not in c[2] for c in depth.MAKER_COLS + depth.LENDER_COLS)


@pytest.mark.parametrize("back,where", [(True, ["appendix"]), (False, ["section"])])
def test_a_pages_own_line_goes_to_the_appendix_and_never_under_another_title(back, where):
    from app.theme_engine.layout.paginate import LayoutBlock, SectionSpec, paginate
    from tests.theme_engine import r2a_fixtures as fx
    line = LayoutBlock("own_line", kind="text", priority=2, paras=["Not found in the documents read so far: Electric share of units."], min_h=0.2)
    first = SectionSpec("sales", "Sales", "H.", [LayoutBlock("v", priority=1, min_h=5.0, build=fx.VISUALS["icons"]), line])
    nxt = SectionSpec("profit", "Profit", "H.", [LayoutBlock("w", priority=1, min_h=2.5, build=fx.VISUALS["seasonality"])])
    if back:
        nxt.blocks.append(LayoutBlock("t", kind="table", table=fx.table(24), appendix=True))
    got = [p.kind for p in paginate([first, nxt]).pages for x in p.placements if x.block.startswith("own_line")]
    assert got == where          # a guide, a document of no appendix, gets none for a line


# ---------- round 3 ----------
def test_a_small_amount_has_two_decimals_and_no_sign_before_a_sign():
    from app.theme_engine.docs import fmt
    assert [fmt.inr_cr(x) for x in (0.04, -0.04, 0.05, -0.002, 0.002)] == ["₹0.04 cr", "−₹0.04 cr", "₹0.1 cr", "−<₹0.01 cr", "under ₹0.01 cr"]
    assert fmt.usd_m(-0.04) == "−$0.04 m" and fmt.amount(0.04, "EUR million") == "EUR 0.04 m"


def test_a_price_is_never_nil_times_anything():
    from app.theme_engine.figures import bounds
    assert bounds.outside("pb", 0.0) and bounds.outside("pe", 0.0, "banks") and not bounds.outside("pb", 0.3) and not bounds.outside("debt_equity", 0.0)


def test_a_measure_inside_a_sentence_reads_as_one():
    assert [market._in_words(x) for x in ("Sales growth, five years", "ROCE", "Return on equity")] == ["five-year sales growth", "ROCE", "return on equity"]


def test_the_peers_with_no_market_value_are_named_and_the_company_always_is():
    from app.theme_engine.viz import bold_company as BC
    pts = [{"name": "Big Peer", "x": 19.0, "y": 3.8, "display_x": "19.0%", "display_y": "3.8x", "size": 24000}, {"name": "Second Peer", "x": 14.7, "y": 6.0, "display_y": "6.0x", "size": 11300},
           {"name": "Far Peer", "x": -190.0, "y": 28.9, "display_y": "28.9x", "size": 16600}, {"name": "Own Company", "x": 13.2, "y": 0.3, "display_y": "0.3x", "size": 77, "me": True}]
    sc = BC.peer_circles(pts, w=9.0, h=4.0, y_word="P/B")
    assert "Own Company" in sc.meta["named"]


def test_a_year_with_no_profit_stored_has_a_dash_beside_a_loss_too():
    rows = [{"label": f"Dec {y}", "top": {"text": "$60 m", "value": 60}, "low": {"text": "–"} if y < 2025 else {"text": "−$4 m", "value": -4}} for y in range(2021, 2026)]
    sc = bold_account.ground(rows, w=9.0, h=4.0, names=["Revenue", "", "Net income"])
    assert sum(1 for t in sc.items if getattr(t, "role", "") == "value" and "–" in str(t)) == 4


def test_one_finding_is_no_page():
    from app.company_engine.docs.sections import opening
    c = ctx("maruti")
    from app.company_engine.narrative import findings as FI
    real, cols = FI.items, opening.SCORE_COLS
    try:
        FI.items, opening.SCORE_COLS = (lambda *a, **k: real(*a, **k)[:1]), []
        assert opening.findings(c) is None and c.omitted[-1]["id"] == "findings"
    finally:
        FI.items, opening.SCORE_COLS = real, cols


def test_a_limited_partnership_of_a_member_is_kept_once_and_its_revenue_counted_once():
    from app.intel.theme_data import same_company
    from app.theme_engine.contracts import Company
    from app.theme_engine.figures import consolidation as K
    corp = {"symbol": "QSR", "name": "Restaurant Brands International Inc.", "year": "Dec 2025", "revenue": 9434.0, "profit": 773.6, "cap": 28017.0}
    lp = {**corp, "symbol": "QSP", "name": "Restaurant Brands International Limited Partnership", "profit": 1075.5, "cap": None}
    other = {**corp, "symbol": "RBF", "name": "Restaurant Brands Foods Inc.", "profit": 3.0}
    assert same_company([corp, lp, other], about=lambda s: "") == {"QSP": "QSR"}
    assert same_company([corp, {**lp, "revenue": 5000.0}], about=lambda s: "") == {}
    fig = lambda rev, cap: SimpleNamespace(figures={k: SimpleNamespace(value=v, period="Dec 2025", usable=lambda v=v: v is not None) for k, v in (("revenue", rev), ("cap", cap))})          # noqa: E731
    comps = {s: Company(symbol=s, region="US", name=n) for s, n in (("PAA", "Plains All American Pipeline LP"), ("PAGP", "Plains GP Holdings LP"), ("PEP", "PepsiCo"))}
    figs = {"PAA": fig(44262.0, 14000.0), "PAGP": fig(44262.0, 4000.0), "PEP": fig(44262.0, 1.0)}
    link = K.links(comps, set(comps), figs)
    assert set(link) == {"PAGP"} and K.netted({s: 44262.0 for s in comps}, "revenue", link)[0] == {"PAA": 44262.0, "PEP": 44262.0}
    figs["PAGP"] = fig(44262.5, 4000.0)
    assert K.links(comps, set(comps), figs) == {}


def test_a_line_in_the_speakers_own_words_is_no_line_of_the_company():
    from app.theme_engine.narrative import blurbs
    assert blurbs.from_words("Sadot Group is our parent company.", "Sadot Group Inc.") == ""
    assert blurbs.from_words("GMRI, Inc. and certain other of our subsidiaries own and operate our restaurants.", "Darden Restaurants, Inc.") == ""


def test_a_companys_own_name_is_no_banned_word_and_ours_still_is():
    from app.company_engine.gates import advice
    doc = lambda t: {"header": {"name": "Target Hospitality Corp."}, "sections": [{"id": "cover", "kind": "cover", "title": "Target Hospitality Corp.", "blocks": [{"id": "x", "title": t}]}]}          # noqa: E731
    assert not advice.s1(doc("Target Hospitality in figures"))
    assert advice.s1(doc("A target for Target Hospitality")) and advice.s1(doc("Buy it"))


def test_a_multiple_is_of_the_latest_close_and_no_us_measure_speaks_of_india():
    import json
    from app.theme_engine.lens import library as LIB
    assert LIB.period_text({"id": "pe", "source_kind": "page", "period": "year"}) == "Latest close" and LIB.period_text({"id": "roce", "source_kind": "page", "period": "year"}) == "Year"
    for f in LIB.LENS_DIR.glob("*.json"):
        for k in json.loads(f.read_text(encoding="utf-8"))["kpis"]:
            assert "IN" in (k.get("markets") or []) or not re.search(r"\bIndian?\b", k["name"] + k["definition"]), (f.name, k["id"])


def test_the_three_largest_are_told_only_when_the_third_has_a_market_value():
    from app.theme_engine.figures.market_value import top_known
    rev = {"INDUS": 32493.0, "ALTIUS": 24165.0, "DFIT": 18568.0, "RAILTEL": 4277.0}
    caps = {"INDUS": 95581.0, "ALTIUS": 52720.0, "DFIT": None, "RAILTEL": 7540.0}
    assert not top_known(caps, rev)
    assert top_known({**caps, "DFIT": 1.0, "RAILTEL": None}, rev)


def test_a_wide_figure_is_printed_smaller_and_never_left_out():
    from app.theme_engine.viz import diagram
    items = [{"title": f"Finding {k}", "text": "", "figure": f} for k, f in enumerate(("₹12.54 lakh cr", "50.0%", "₹4.14 lakh cr"))]
    said = " ".join(str(getattr(i, "lines", "")) for i in diagram.icons(items, w=9, h=3, cols=2, beside=True).items)
    assert all(it["figure"] in said for it in items)


def test_lanes_over_two_pages_keep_one_scale():
    from app.theme_engine import bridge
    from app.theme_engine.viz import diagram
    cell = lambda v: {"text": f"${v} bn", "value": v}          # noqa: E731
    lanes = [{"name": {"text": n}, "items": [{"text": "A Co"}], "sub": {"text": "2 companies"}, "revenue": cell(v)} for n, v in (("Studios", 145.6), ("Radio", 8.6), ("Live events", 35.6))]
    _k, items, _m = bridge.adapt("lanes", {"lanes": lanes}, "")
    wide = lambda some: {i.tip.split(":")[0]: i.w for i in diagram.lanes(some, w=9, h=3).items if getattr(i, "role", "") == "cat:0"}          # noqa: E731
    whole, second = wide(items), wide(items[1:])
    assert abs(whole["Live events"] / whole["Studios"] - 35.6 / 145.6) < 0.01 and second["Live events"] < 0.5 * whole["Studios"]


def test_connecting_people_is_no_connected_tv():
    from app.theme_engine.universe import classify as CL
    assert CL._NOT_WORK.match("connects") and CL._NOT_WORK.match("Connected") and not CL._NOT_WORK.match("connectivity") and not CL._NOT_WORK.match("connectors")


@pytest.mark.parametrize("filed,said", [("E.w. Scripps Co", "E.W. Scripps"), ("AMERICA MOVIL SAB DE CV/", "America Movil"), ("GRUPO TELEVISA, S.A.B.", "Grupo Televisa"),
                                        ("Cemex S.A.B. de C.V.", "Cemex"), ("TAKE TWO INTERACTIVE SOFTWARE INC", "Take-Two Interactive Software")])
def test_initials_and_the_mexican_legal_form(filed, said):
    from app.theme_engine.narrative.text import short_name
    assert short_name(filed) == said


@pytest.mark.parametrize("sentence,name,other", [
    ("Incorporated in 2003, Steelcom Telecom Ltd deals in contractual maintenance work.", "Steelman Telecom Ltd", True),
    ("Dr. Reddy's Laboratories Limited makes medicines.", "Dr Reddys Laboratories Ltd", False),
    ("KEI Industries Ltd makes cables.", "K E I Industries Ltd", False),
    ("Business Profile Justo Realfintech Limited is a mandate company.", "Justo Realfintech Ltd", False),
    ("The Indian Hotels Company Limited runs hotels.", "Indian Hotels Co Ltd", False)])
def test_a_sentence_of_another_whole_name_is_of_another_company(sentence, name, other):
    from app.theme_engine.narrative import blurbs
    assert blurbs._names_someone_else(sentence, name) is other


def test_being_a_parent_is_no_business():
    from app.theme_engine.narrative import blurbs
    assert blurbs.from_words("Warner Music Group Corp. is the direct parent of WMG Holdings Corp.", "Warner Music Group Corp.") == ""


def test_panels_whose_ticks_have_no_unit_say_it_once():
    from app.theme_engine.viz import multiples
    pts = lambda a, b: [{"label": "Mar 2022", "value": a, "display": f"₹{a / 1e5:.2f} lakh cr"}, {"label": "Mar 2026", "value": b, "display": f"₹{b / 1e5:.2f} lakh cr"}]          # noqa: E731
    sc = multiples.small_multiples([{"name": n, "points": pts(252000.0, 414000.0)} for n in "abc"], w=9, h=3, shared=False)
    said = [" ".join(i.lines) for i in sc.items if hasattr(i, "lines")]
    ticks = [" ".join(i.lines) for i in sc.items if getattr(i, "role", "") == "tick" and "2" not in " ".join(i.lines)[:1]]
    assert any("₹" in t for t in ticks) or said.count("Amounts in ₹ crore") == 1


def test_a_family_is_said_in_words_a_sentence_can_hold():
    from app.theme_engine.docs.sections.lens import family_companies as c
    assert (c("banks"), c("pharma"), c("it_services"), c("software"), c("medtech")) == ("banks", "pharmaceutical companies", "IT services companies", "software companies", "medical device companies")


def test_the_comparison_names_ties_together_and_explains_only_its_columns():
    from app.company_engine.compare import doc
    assert "ROCE" not in doc._glance_note({"sales", "roe", "pe"}) and "ROCE return on capital employed" in doc._glance_note({"roe", "roce"})
    assert "P/B" not in doc._glance_note({"pe"})


def test_a_dropped_note_reads_as_sentences(monkeypatch):
    from app.theme_engine.docs.sections import figures
    monkeypatch.setattr(figures, "layer_name", lambda ctx, lid: lid)
    got = figures.dropped_note(None, [{"member": "Radio", "why": "no median P/E"}, {"member": "Studios", "why": "too few companies for a median P/E"},
                                      {"member": "Games", "why": "too few companies for a median P/E"}])
    assert got == "Radio: no median P/E. Too few companies for a median P/E: Studios and Games."


# ---------- round 4 ----------
def words(spans):
    return "".join(s.get("text", "") for s in spans or [])


def test_two_amounts_that_print_the_same_are_said_once():
    from app.company_engine.narrative import headlines as H
    from tests.test_ov_round1 import with_lines
    m = CF.golden("tatapower")
    Y = m.statements.years[-1].label
    s = next(v.value for y, v in zip(m.statements.years, m.statements.lines["sales"]) if y.label == Y)
    for cost, said in ((s + 0.1, "more than all"), (s, "all of"), (s - 0.1, "nearly all")):
        got = words(H.business(with_lines(m, expenses=cost, other_income=0.0), m.header.symbol, Y))          # (its real one is over half of its profit before tax, and is said instead)
        assert said in got and got.count(R.display(m, f"st:sales@{Y}")) == 1
    assert "Operating costs were" in words(H.business(with_lines(m, expenses=2 * s, other_income=0.0), m.header.symbol, Y))


def test_a_profit_far_above_the_profit_before_tax_is_not_the_operations_alone():
    from app.company_engine.docs import per100
    from app.company_engine.narrative import headlines as H
    from tests.test_ov_round1 import with_lines
    m = CF.golden("maruti")
    Y, sym = m.statements.years[-1].label, m.header.symbol
    assert per100.outside(m, Y) == ""
    more = with_lines(m, pbt=149.0, profit=317.0, other_income=73.0, tax_pct=20.0)
    assert per100.outside(more, Y) == "after_tax" and per100.parts(more, Y) == []
    assert "not from its operations alone" in words(H.cover(more, sym, Y)) and "above the profit before tax of" in words(H.business(more, sym, Y))
    assert "associates" in per100.credit(more, Y) and per100.credit(with_lines(m, tax_pct=-12.0), Y) == "a tax credit"
    assert per100.outside(with_lines(m, pbt=290.0, profit=317.0, other_income=73.0), Y) == ""          # a small tax credit
    bare = with_lines(m, pbt=None, other_income=None, ebitda=None, sales=11.6, profit=143.2)
    assert per100.outside(bare, Y) == "sales" and "above the year's sales of" in words(H.business(bare, sym, Y))


def test_a_description_is_tidy_and_never_says_we():
    from app.theme_engine.narrative import blurbs as B
    assert B.tidy("It owns a bank.It has branches.") == "It owns a bank. It has branches."
    assert B.tidy("a Non Banking Finance Company(NBFC)") == "a Non Banking Finance Company (NBFC)"
    assert B.tidy("Triumph Financial, Inc. (“we,” “Triumph Financial” or the “Company”) is a holding company.") == "Triumph Financial, Inc. is a holding company."
    assert B.by_name("We are a maker of ice cream.", "Bon Natural Life Ltd").startswith("Bon Natural Life is")
    assert B.by_name("We initially served gamers.", "DouYu") == "" and B.by_name("It sells chips in the US.", "X Corp") == "It sells chips in the US."


@pytest.mark.parametrize("said,name,got", [
    ("We offer a variety of home styles at base prices ranging from $182,000 to $1,191,000 nationwide.", "Hovnanian Enterprises Inc", "Hovnanian Enterprises offers a variety of home styles"),
    ("We acquire and develop land and build homes across the country.", "Green Brick Partners", "Green Brick Partners acquires and develops land and builds homes across the country."),
    ("We design software that helps customers plan and build homes.", "X Corp", "X Corp designs software that helps customers plan and build homes.")])
def test_a_sentence_cut_at_a_figure_or_with_a_later_verb_stays_a_sentence(said, name, got):
    from app.theme_engine.narrative import blurbs as B
    assert B.rewrite(said, name) == got


def test_a_law_or_a_listed_parent_is_no_business():
    from app.theme_engine.narrative import blurbs as B
    assert B.not_business("We are the publicly traded indirect parent of United Wholesale Mortgage, LLC.", "UWM Holdings Corp")
    assert B.not_business("The company operates pursuant to the Companies Act, 2013.", "X Ltd")


def test_a_balance_is_of_a_day():
    from app.company_engine.narrative import findings
    m = CF.golden("maruti")
    assert "in the year to" not in next(words(x["text"]) for x in findings.items(m) if x["key"] == "debt")


def test_a_family_is_named_once():
    assert lens.in_family("drug and biotech companies") == "drug and biotech" and lens.in_family("banks") == "banks"


def test_a_promise_met_within_the_tolerance_says_so():
    c = ctx("bajfinance")
    near = [p for p in c.model.management.promises if p.near]
    assert near and all(p.result == "met" for p in near) and {MG.result_words(c, p) for p in near} == {MG.NEAR}
    roe = R.display(c.model, f"rs:roe@{c.Y}")
    assert any(p.actual == roe for p in near)                       # the deck's own return on equity, not the stored page's


@pytest.mark.parametrize("filed,said", [("RAJEEV JAIN", "Rajeev Jain"), ("BFL EMPLOYEE WELFARE TRUST", "BFL Employee Welfare Trust"), ("RAM KUMAR", "Ram Kumar"),
                                        ("S K ROY", "S K Roy"), ("ABC HOLDINGS PVT LTD", "ABC Holdings Pvt Ltd"), ("Rajeev Jain", "Rajeev Jain")])
def test_a_trader_s_name_is_written_as_a_name(filed, said):
    assert deals.tidy_who(filed) == said


@pytest.mark.parametrize("filed,said", [("HORTON D R INC /DE/", "D.R. Horton Inc"), ("Hunt J B Transport Services Inc", "J.B. Hunt Transport Services Inc"),
                                        ("Telefonica S A", "Telefonica S A"), ("Adyen Nv-Unspon ADR", "Adyen NV"), ("M/i Homes, Inc.", "M/I Homes, Inc.")])
def test_initials_stand_before_the_surname(filed, said):
    assert SP.proper_name(filed) == said


def test_one_side_of_a_balance_sheet_is_no_pair_of_towers():
    c = ctx("maruti")
    assert DR.balance(c, [("Net worth", "net_worth"), ("Borrowings", "borrowings")], []) is None


def test_two_names_beside_circles_keep_apart():
    from app.theme_engine.viz import bold_company as V
    pts = [{"name": n, "x": x, "y": 20.0, "display_x": f"{x}%", "display_y": "20.0x", "size": 1.0} for n, x in
           (("Chemical Mining Company", 10.0), ("Knife River Holding", 13.4), ("Third One", 20.0), ("Fourth One", 25.0))]
    sc = V.peer_circles(pts, w=9, h=4)
    tags = [i.ink() for i in sc.items if getattr(i, "role", "") == "label"]
    for i, a in enumerate(tags):
        for b in tags[i + 1:]:
            if min(a.bottom, b.bottom) - max(a.y, b.y) > 0.05:
                assert a.right + 0.05 <= b.x or b.right + 0.05 <= a.x


def test_a_builder_of_homes_is_no_maker_of_their_parts():
    from app.intel import theme_kinds as K
    parts = ["Production homebuilding (larger)", "Luxury and custom homebuilding", "Residential building products makers", "Mortgage origination"]
    at = lambda words, lay=parts[2]: (K._builder_home(lay, words, parts) or ("",))[0]          # noqa: E731
    assert at("PulteGroup is an American residential home-construction company based in Atlanta.") == parts[0]
    assert at("We design, build, market, sell, and arrange financing for an array of luxury residential single-family homes.") == parts[1]
    assert at("We offer a variety of home styles at base prices ranging from $182,000.", parts[3]) == parts[0]
    assert at("Masco designs, makes and sells products for new homes.") == "" and at("We are a supplier to homebuilders.") == ""
    assert at("UWM is the largest home mortgage lender.", parts[3]) == ""
    assert K._builder_home(parts[2], "It is a homebuilder.", parts[2:]) is None                     # the theme has no part for it


def test_few_is_said_as_the_rule_makes_it():
    from app.theme_engine.figures import marks
    assert "small part of their group" in dict(marks.STATES)["few"]


def test_every_golden_theme_names_all_its_parts_and_leaves_no_cell_blank():
    from app.theme_engine.docs import refs as TR
    from app.theme_engine.docs.sections import base as TB, figures as TF
    from app.theme_engine.lens import insights
    from tests.theme_engine import r2b_fixtures as F
    small_seen = 0
    for slug in F.golden_slugs():
        m, _about = F.golden(slug)
        c = TB.Ctx(m, "analysis")
        small = TF.small_parts(c)
        for sec in (TF.economics(c), TF.size_valuation(c), TF.balance(c)):
            for b in sec.blocks if sec else []:
                if b.kind == "table" and b.columns and b.columns[0]["id"] == "part":
                    assert all(set(r["cells"]) == {x["id"] for x in b.columns} for r in b.rows), (slug, b.id)
                if b.id in ("margins", "debt_bars") and small and b.id == "margins":
                    assert set(small) <= {d["member"] for d in b.meta["dropped"]}, slug
        val = next((b for b in TF.size_valuation(c).blocks if b.id == "valuation_table"), None)
        assert {x.def_.id for x in m.layers if TR.usable(m, f"layer:{x.def_.id}:cap:sum")} <= {r["key"] for r in val.rows}, slug
        small_seen += len(small)
        for i in insights._family_rankings(m):
            assert not any(TR.thin(m, m.aggregates[r]) for r in i.data_refs), (slug, i.id)
        price = TF.price(c)
        assert not any(b.kind == "visual" and b.visual == "valuation_dots" and not b.meta["dots"] for b in price.blocks) if price else True
    assert small_seen


def test_a_step_just_under_zero_has_its_amount_below_it_not_through_the_line():
    from app.theme_engine.viz import waterfall
    steps = [{"name": n, "value": v, "kind": k, "display": d} for n, v, k, d in (
        ("Sales", 19.0, "total", "$19 m"), ("Operating costs", -19.5, "delta", "$19 m"), ("EBITDA", -0.5, "total", "\u2212$0.5 m"),
        ("Depreciation", -1.1, "delta", "$1.1 m"), ("Interest", -0.4, "delta", "$0.4 m"), ("Net profit", -2.0, "total", "\u2212$2.0 m"))]
    sc = waterfall.margin_waterfall(steps, w=11, h=2.4, unit="$ m")
    zero = next(i for i in sc.items if getattr(i, "role", "") == "zero")
    for i in sc.items:
        if getattr(i, "role", "") == "value":
            b = i.ink()
            assert not b.y + 0.02 < zero.y1 < b.bottom - 0.02, i.lines


def test_a_held_multiple_of_nil_is_no_multiple():
    from app.theme_engine.contracts import FigureValue
    from app.theme_engine.figures import bounds
    held = lambda v: bounds.apply({"pb": FigureValue(key="pb", value=v, unit="x", state="check", flags=["not_reconciled"])})["pb"].state          # noqa: E731
    assert held(0.0) == "not_meaningful" and held(0.4) == "check"


def test_the_two_medians_of_one_measure_are_told_apart(monkeypatch):
    says = "A family median is of those among them whose business is of its own kind"
    row = lambda: [r["cells"]["text"]["text"] for b in closing.method(ctx("hdfcbank")).blocks if b.kind == "table" for r in b.rows if r["key"] == "peers"][0]          # noqa: E731
    assert says not in row()                             # no measure of the industry prints beside its family's median
    monkeypatch.setattr(closing, "_family_median", lambda c: True)
    assert says in row()


# ---------- round 5 ----------
def test_a_name_is_not_cut_at_its_and():
    said = ("Jornay PM is a central nervous system stimulant prescription medicine that contains methylphenidate, which was approved by the U.S. Food and Drug Administration "
            "in August for the treatment of people six years of age and older and currently the only such medicine dosed in the evening")
    got = DT.whole_clause(said, 170)
    assert not got.endswith("Food") and got.startswith("Jornay PM is a central")
    assert DT.whole_clause("It makes and sells cables and wires and allied products of many kinds for homes", 45).startswith("It makes and sells cables")


def test_every_verb_after_we_is_said_of_the_company():
    from app.theme_engine.narrative import blurbs as B
    assert B.rewrite("We are vertically integrated and control or manage all aspects of insurance underwriting.", "Heritage Insurance Holdings, Inc.") == \
        "Heritage Insurance Holdings is vertically integrated and controls or manages all aspects of insurance underwriting."


def test_a_deck_opens_on_its_company_s_name():
    from app.company_engine.docs.sections import opening
    c = ctx("maruti")
    m = c.model
    summary = m.business.summary.model_copy(update={"text": "The Company is an owner of open-air shopping centres. The Company has many tenants."})
    c.model = m.model_copy(update={"business": m.business.model_copy(update={"summary": summary})})
    assert opening._about(c).startswith(f"{opening.H.short_name(m, m.header.symbol)} is an owner of open-air shopping centres.")          # (changed on purpose: "the leading" is a rank, which the one gate refuses)


def test_a_figure_with_no_meaning_says_so_in_the_peers_table():
    c = ctx("maruti")
    ser = dict(c.model.ratios.series)
    ser["net_margin"] = [*ser["net_margin"][:-1], ser["net_margin"][-1].model_copy(update={"value": None, "state": "not_meaningful"})]
    ser["roce"] = [*ser["roce"][:-1], ser["roce"][-1].model_copy(update={"value": None, "state": "unavailable"})]
    c.model = c.model.model_copy(update={"ratios": c.model.ratios.model_copy(update={"series": ser})})
    assert base.stated(c, f"co:{c.sym}:net_margin") == {"text": "n.m."} and base.stated(c, f"co:{c.sym}:roce") == {"text": "–"}
    assert base.stated(c, f"co:{c.sym}:roe")["ref"]


def test_a_gain_among_the_costs_is_said_by_its_size():
    from app.company_engine.docs.sections import opening
    from tests.test_ov_round1 import with_lines
    m = CF.golden("msft")
    Y = m.statements.years[-1].label
    c = base.Ctx(model=with_lines(m, sales=444.0, expenses=405.0, ebitda=39.0, dep=28.0, after_ebitda=-12.0, profit=23.0))
    step = next(s for s in opening._us_steps(c) if s["name"].startswith("Interest, tax"))
    assert step["name"].endswith(", a net gain") and step["value"] == 12.0 and "−" not in step["cell"]["text"] and step["cell"]["ref"] == f"st:after_ebitda@{Y}#size"


def test_a_sheet_and_a_deck_write_a_bracket_in_a_name_alike():
    from app.deckkit.text import clean_name
    assert clean_name("First Custodian Fund(I) Ltd") == "First Custodian Fund (I) Ltd"
