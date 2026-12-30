"""The engine's review, round 2 (30 Dec 2026): what a reader found in eighteen more decks and two workbooks, each as one rule of the shared engine."""
import json
from pathlib import Path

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
    monkeypatch.setattr(depth, "counted_layers", lambda _c: list("abcd"))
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
