"""The engine's review, round 1 (30 Dec 2026): what a reader found in fifteen decks read page by page, each as one rule of the shared engine."""
import pytest

from app import report_card, stock_pages as SP
from app.company_engine.compare import doc as CMP
from app.company_engine.docs import per100
from app.company_engine.docs import refs as R
from app.company_engine.docs.sections import management as MG
from app.company_engine.docs.sections import one_offs
from app.company_engine.narrative import headlines as H
from app.theme_engine.docs import fmt
from app.theme_engine.docs.sections import depth
from app.theme_engine.layout import measure as ms
from app.theme_engine.viz import base, multiples
from tests.company_engine import compare_fixtures as CF


def text(spans):
    return "".join(s["text"] for s in spans or [])


def with_lines(m, **lines):
    """The model with the latest year's lines set: {line: value}, None for a line not stated."""
    st, at = m.statements, len(m.statements.years) - 1
    new = dict(st.lines)
    for k, v in lines.items():
        row = list(new.get(k) or [new["sales"][at].model_copy(update={"key": k})] * (at + 1))
        row[at] = row[at].model_copy(update={"value": v, "state": "ok" if v is not None else "unavailable"})
        new[k] = row
    return m.model_copy(update={"statements": st.model_copy(update={"lines": new})})


# ---------- a year whose profit came from outside the business ----------
def test_a_profit_from_outside_the_business_is_not_said_to_be_kept_from_sales():
    m = CF.golden("voltas")
    Y, sym = m.statements.years[-1].label, m.header.symbol
    assert per100.outside(m, Y) == "" and per100.parts(m, Y)
    own = with_lines(m, sales=1000.0, ebitda=-50.0, other_income=900.0, pbt=600.0, profit=590.0)
    assert per100.outside(own, Y) == "other_income" and per100.parts(own, Y) == []
    assert "came from other income and one-offs of" in text(H.cover(own, sym, Y)) and "came from other income and one-offs of" in text(H.business(own, sym, Y))
    bare = with_lines(m, sales=1000.0, ebitda=100.0, other_income=None, pbt=None, profit=300.0)
    assert per100.outside(bare, Y) == "ebitda" and "not from its operations alone" in text(H.cover(bare, sym, Y))
    lost = with_lines(m, sales=1000.0, ebitda=-50.0, other_income=900.0, pbt=600.0, profit=-10.0)
    assert per100.outside(lost, Y) == ""                                   # a loss is no profit from elsewhere


def test_a_lenders_other_income_is_its_business():
    m = CF.golden("hdfcbank")
    Y = m.statements.years[-1].label
    assert per100.outside(with_lines(m, other_income=9e5, pbt=1.0), Y) == ""


def test_every_page_that_prints_that_years_margin_says_so():
    class Ctx:
        model = with_lines(CF.golden("voltas"), sales=1000.0, ebitda=-50.0, other_income=900.0, pbt=600.0, profit=590.0)
        Y = model.statements.years[-1].label
    for page in one_offs.OUTSIDE_PAGES:
        assert "not from the business alone" in one_offs.note(Ctx, page)


# ---------- the peers a median is of ----------
@pytest.mark.parametrize("slug", ["voltas", "sunpharma", "tatapower"])
def test_the_peers_left_out_are_those_printed_and_not_in_the_median(slug):
    m = CF.golden(slug)
    for k in ("net_margin", "roe", "pe"):
        out, a = R.out_of_median(m, k), R.peer_aggregate(m, k)
        if a is not None:
            assert not set(out) & set(a.members) and all(R.usable(m, f"co:{s}:{k}") for s in out)


# ---------- a cycle without one of its parts ----------
def test_a_cash_cycle_of_a_year_without_its_parts_is_left_out():
    rows = {"receivable_days": [40, 41, 42, 43], "inventory_days": [30, None, 33, 31], "payable_days": [90, None, 95, 99], "ccc": [-20, 41, -20, -25]}
    assert SP.whole_cycles(rows) == [-20, None, -20, -25]
    never = {"receivable_days": [40, 41], "inventory_days": [None, None], "payable_days": [9, 8], "ccc": [31, 33]}
    assert SP.whole_cycles(never) == [31, 33]                              # a company with nothing to stock keeps its cycle


# ---------- words ----------
def test_a_plain_number_of_a_promise_says_what_it_counts():
    assert report_card.counted_in({"unit": "", "low": 2500.0, "what": "renewable capacity added", "quote": "we will add 2,500 megawatts this year"}) == "MW"


def test_the_same_change_of_officers_is_one_line_with_its_number():
    from types import SimpleNamespace as N
    ch = lambda who, date="2026-10-13": N(date=date, role="independent_director", kind="ended", reason_quote="", who=who, reason="", url="")   # noqa: E731
    def lines(*cs):
        return MG._alike(N(model=N(management=N(changes=list(cs)))), list(range(len(cs))))
    got = lines(ch("A Rao"), ch("B Sen"), ch("C Das"))
    assert len(got) == 1 and got[0][1].endswith("(three of them)")
    assert "of them" not in lines(ch("A Rao"), ch(""))[0][1]               # a name not read may be a second filing on the same person
    assert len(lines(ch("A Rao"), ch("A Rao", "2026-10-12"))) == 2


def test_a_balance_is_of_a_day():
    assert "net_worth" in CMP.BALANCES and "revenue" not in CMP.BALANCES


def test_a_small_amount_reads_in_a_sentence_and_a_small_loss_keeps_its_sign():
    assert fmt.usd_m(0.04) == "$0.04 m" and fmt.inr_cr(0.004) == "under ₹0.01 cr"          # (changed on purpose, 30 Dec 2026, round 3: two decimals, as a small multiple has)
    assert fmt.usd_m(-0.004) == "−<$0.01 m" and fmt.inr_cr(-0.04) == "−₹0.04 cr"


def test_one_minus_sign():
    assert base.fmt(-50, "%", 0) == "−50%" and base.fmt(50, "%", 0) == "50%"


def test_the_scorecard_says_where_lower_is_better():
    assert depth._lower(depth.MAKER_COLS) == " (for Debt / equity and P/E, the lower figure)" and depth._lower(depth.MAKER_COLS[:4]) == ""


# ---------- pictures ----------
def test_points_stand_by_their_date_where_a_period_is_missing():
    assert multiples.places(["Mar 2023", "Mar 2025", "Mar 2026"]) == pytest.approx([0, 2 / 3, 1])
    assert multiples.places(["Mar 2024", "Mar 2025", "Mar 2026"]) == [0, 0.5, 1] and multiples.places(["a", "b", "c"]) == [0, 0.5, 1]


def test_one_figure_columns_heading_stands_on_one_line():
    from app.theme_engine.layout import table as T
    t = T.TableSpec(head=["Line", "Dec 2025"], rows=[["Revenue", "$1.2 bn"], ["Net profit", "$0.3 bn"]], numeric=[False, True])
    assert ms.width("Dec 2025", t.size, True) <= T.measure_table(t, 6.0).widths[1]


# ---------- names ----------
@pytest.mark.parametrize("filed, written", [("DOMINOS PIZZA INC", "Domino's Pizza Inc"), ("NACCO INDUSTRIES INC", "NACCO Industries Inc"), ("SOUNDHOUND AI, INC.", "SoundHound AI, Inc."),
                                            ("1ST SOURCE CORP", "1st Source Corp"), ("CULLEN/FROST BANKERS, INC.", "Cullen/Frost Bankers, Inc."), ("NIOCORP DEVELOPMENTS LTD", "NioCorp Developments Ltd")])
def test_a_us_name_as_its_company_writes_it(filed, written):
    assert SP.proper_name(filed) == written


def test_an_indian_names_dash_has_its_space():
    assert SP.tidy_in_name("Property Share Investment Trust- Propshare Platina") == "Property Share Investment Trust - Propshare Platina"
    assert SP.tidy_in_name("Coca-Cola India") == "Coca-Cola India"


def test_the_companys_own_way_of_writing_a_word():
    from tools.own_names import written_as
    assert written_as("Dominos", "Domino’s is the largest pizza company. Domino’s sells pizza.") == "Domino's"
    assert written_as("Niocorp", "NioCorp is a company; www.niocorp.com") == "NioCorp"
    assert written_as("Niocorp", "NioCorp and Niocorp") == "" and written_as("Apple", "apple Apple") == ""


def test_one_promise_settled_reads_as_one():
    m = CF.golden("tatapower")
    one = [p.model_copy(update={"result": r}) for p, r in zip(m.management.promises, ["met"] + ["pending"] * 99)]
    if one:
        class Ctx:
            model = m.model_copy(update={"management": m.management.model_copy(update={"promises": one})})
        assert text(MG._headline(Ctx)).endswith("the one the filings can settle was met" if len(one) > 1 else "by the filings it was met")


@pytest.mark.parametrize("filed, shown", [
    ("Dsp Small Cap Fund", "DSP Small Cap Fund"), ("Icici Prudential Mutual Fund", "ICICI Prudential Mutual Fund"), ("Abakkus Growth Fund Iv Aif", "Abakkus Growth Fund IV AIF"),
    ("Xi Wang", "Xi Wang"), ("Amit Shah", "Amit Shah"), ("HDFC MUTUAL FUND", "HDFC MUTUAL FUND"), ("Sbi Life Insurance Co. Ltd", "SBI Life Insurance Co. Ltd")])
def test_a_holders_letters_are_capitals(filed, shown):
    from app.deals import letters_in_capitals, tidy_party
    assert letters_in_capitals(filed) == shown and (tidy_party(filed) == shown or filed.isupper())
