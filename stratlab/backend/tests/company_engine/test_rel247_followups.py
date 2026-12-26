"""rel247 follow-ups (the coordinator's reading of the new IndiGo deck): one price to book in a deck; months far beyond the rest left out of a multiple's
history and named; cash and profit as two amounts when a year made a loss; no "earned more on its equity" of a company that lost money; and a page of
working capital only where more than the customers' days is filed."""
import copy
import gzip
import json
from datetime import date
from pathlib import Path

import pytest

from app.company_engine.compare import doc as D
from app.company_engine.contracts import Newest
from app.company_engine.docs import deck, refs as R
from app.company_engine.flags import rules as RL
from app.company_engine.flags import wording as W
from app.company_engine.gates import run as GR
from app.company_engine.model import build as MB
from app.company_engine.model import valuation as V
from app.company_engine.narrative import findings as FI
from app.theme_engine.viz import events
from tests.company_engine import compare_fixtures as CF
from tests.company_engine import rel247_fixtures as F

GOLDEN = Path(__file__).parents[1] / "golden_company"


@pytest.fixture(scope="module")
def indigo():
    return F.built(True, 10)


def golden(slug):
    with gzip.open(GOLDEN / slug / "inputs.json.gz") as f:
        return json.load(f)


def words(spans):
    return "".join(str(x.get("text") or "") for x in spans or [])


def sec(spec, sid):
    return next((s for s in spec.sections if s.id == sid), None)


# ---------- 1. one price to book a deck ----------
@pytest.mark.parametrize("slug", ["apollohosp", "bajfinance", "bhartiartl", "hdfcbank", "hdfclife", "hindunilvr", "itc", "maruti", "sunpharma", "tatapower",
                                  "tcs", "ultracemco", "voltas"])
def test_the_latest_month_stands_on_the_covers_balance_sheet(slug):
    """The last month end's multiple is the cover's, moved by the share price alone (EV/EBITDA by less, its debt being the same)."""
    inp = golden(slug)
    m = MB.build(inp, "x", MB.Readers())
    closes = dict(V.month_closes(inp, m.price.closes_month_end)[0])
    for k in ("pb", "ev_ebitda"):
        now, b = getattr(m.valuation, k), m.valuation.history.get(k)
        if now is None or not now.usable() or b is None or b.current is None:
            continue
        moved = closes[b.current.period.end] / m.valuation.close.price
        if k == "pb":
            assert b.current.value == pytest.approx(now.value * moved, abs=0.06 * moved + 0.01), slug          # the cover's is held to one decimal
        else:
            assert min(1, moved) - 0.02 <= b.current.value / now.value <= max(1, moved) + 0.02, (slug, k)


def test_the_deck_says_one_price_to_book(indigo):
    spec, v = indigo.spec, sec(indigo.spec, "valuation")
    assert R.display(indigo.model, "co:INDIGO:pb") == R.display(indigo.model, "val:pb@close") == "41.1x"
    assert words(v.headline_spans) == "The P/B was 41.1x at the close of 24 Dec 2026, against a median of 10.6x since May 2017"
    line = v.blocks[0].meta["line"]
    assert line[-1]["date"] == "2026-12-24" and line[-1]["cell"]["text"] == "41.1x" and line[-2]["date"] == "2026-11-30"
    assert v.blocks[1].meta["tiles"][0]["value"]["text"] == "41.1x"
    printed = json.dumps(spec.model_dump(mode="json"), ensure_ascii=False)
    assert "29.4x" not in printed


def test_the_newest_book_value_is_dated_by_the_page_the_table_or_the_half_year(indigo):
    st, qs = indigo.model.statements, indigo.model.quarterly.quarters
    inp = F.inputs(True, 10)
    b = V.newest_book(inp, Newest(), st, qs)                                  # neither names a date: the half-year's, in India
    assert (b.end, b.bvps, b.lag) == (date(2026, 9, 30), 129.0, V.QUARTER_LAG_DAYS)
    to_june = [q for q in qs if q.period_end <= "2026-06-30"]
    assert V.newest_book(inp, Newest(), st, to_june).end == date(2026, 3, 31)          # no balance sheet is filed for June
    us = copy.deepcopy(inp)
    us["region"] = "US"
    assert V.newest_book(us, Newest(), st, to_june).end == date(2026, 6, 30)
    assert V.newest_book(inp, Newest(at="Sep 2026", debt=100.0, cash=30.0, equity=258.0), st, qs) == V.Book(date(2026, 9, 30), 45, 129.0, 2.0, 70.0)
    inp["page_facts"]["book_as_of"] = "Jun 2026"
    assert V.newest_book(inp, Newest(), st, qs).end == date(2026, 6, 30)
    inp["page_facts"].update(book_value=None)
    assert V.newest_book(inp, Newest(), st, qs) is None
    # and it is used from the day it is out, never before
    assert V.per_share(st, qs, date(2026, 11, 13), b)["bvps"] != 129.0 and V.per_share(st, qs, date(2026, 11, 14), b)["bvps"] == 129.0


def test_a_groups_shares_are_its_own_shareholders_profit_over_eps():
    m = MB.build(golden("tatapower"), "x", MB.Readers())
    pf = golden("tatapower")["page_facts"]
    assert m.statements.lines["shares"][-1].value == pytest.approx(pf["market_cap"] / pf["price"], rel=0.005)
    # Bharti's profit of Mar 2018 and Mar 2023 is held whole, minorities included: 880 and 821 crore shares beside 444 and 565
    airtel = MB.build(golden("bhartiartl"), "x", MB.Readers()).statements
    held = dict(zip((y.label for y in airtel.years), (fv.value for fv in airtel.lines["shares"])))
    assert held["Mar 2018"] == pytest.approx(444, abs=2) and held["Mar 2023"] == pytest.approx(562, abs=5)


# ---------- 2. months far beyond the rest ----------
def test_far_is_over_five_times_the_median_and_apart():
    assert V.far_from([10, 11, 12, 13, 80, 700]) == 80
    assert V.far_from([10.0] * 5 + [30, 45, 52, 62.0, 62.4]) is None                    # a range without a break is one range
    assert V.far_from([10, 11, 12, 40]) is None and V.far_from([]) is None
    assert V._spans([("Jan", ""), ("Feb", "nil"), ("Mar", "nil"), ("Apr", "far"), ("May", ""), ("Jun", "far")]) == [
        V.LeftOut(first="Feb", last="Mar", why="nil"), V.LeftOut(first="Apr", last="Apr", why="far"), V.LeftOut(first="Jun", last="Jun", why="far")]


def test_the_months_left_out_are_named_and_the_median_is_of_the_rest(indigo):
    b = indigo.model.valuation.history["pb"]
    vals = sorted(p.value for p in b.series)
    assert vals[-1] < 5 * b.median.value and b.months == len(vals) and b.median.value == pytest.approx(vals[len(vals) // 2], abs=0.01)
    assert V.left_words(b) == ("Not drawn: May 2022 to Apr 2024, when its net worth was nil or below; May 2021 to Apr 2022 and May 2024 to Apr 2025, when the "
                               "multiple was over five times its median and far above every other month. The median and the percentiles are of the months drawn.")
    assert sec(indigo.spec, "valuation").blocks[0].excluded_note == V.left_words(b)
    whole = MB.build(golden("hindunilvr"), "x", MB.Readers()).valuation.history["pb"]
    assert whole.months == 120 and not whole.left_out and V.left_words(whole) == ""


def test_a_month_end_line_stops_where_months_are_left_out():
    line = [{"date": d, "value": v, "display": f"{v}x"} for d, v in (("2020-01-31", 10), ("2020-02-29", 11), ("2022-01-31", 12), ("2022-02-28", 13))]
    strokes = lambda **kw: sum(1 for p in events.price_events(line, w=10, h=4, **kw).items if getattr(p, "role", "") == "series")            # noqa: E731
    assert strokes(monthly=True) == 2 and strokes() == 3
    # a month alone between two gaps is a dot, never left off
    alone = [{"date": d, "value": v, "display": f"{v}x"} for d, v in (("2020-01-31", 10), ("2020-02-29", 11), ("2021-01-31", 12), ("2022-01-31", 13), ("2022-02-28", 14))]
    dots = lambda **kw: sum(1 for p in events.price_events(alone, w=10, h=4, **kw).items if getattr(p, "role", "") == "mark")                 # noqa: E731
    assert dots(monthly=True) == dots() + 1


# ---------- 3. cash against profit with a loss in the years ----------
def test_cash_and_profit_are_two_amounts_when_a_year_made_a_loss(indigo):
    m = indigo.model
    assert m.ratios.values["cfo_to_profit_5y"].state == "not_meaningful"
    said = next(f["text"] for f in FI.items(m) if f["key"] == "cash")
    assert words(said) == "Cash from operations was ₹83,658 cr against a net profit of ₹6,568 cr over five years"
    assert R.value(m, "sum:profit@5y") == sum(fv.value for fv in m.statements.lines["profit"][-5:])
    with pytest.raises(R.UnknownRef):
        R.resolve(m, "sum:profit@4y")
    lines = {**m.statements.lines, "profit": [fv.model_copy(update={"value": -100.0}) for fv in m.statements.lines["profit"]]}
    lost = m.model_copy(update={"statements": m.statements.model_copy(update={"lines": lines})})
    assert words(next(f["text"] for f in FI.items(lost) if f["key"] == "cash")).endswith("against a net loss of ₹500 cr over five years")
    clean = MB.build(golden("tcs"), "x", MB.Readers())
    assert "of net profit over five years" in words(next(f["text"] for f in FI.items(clean) if f["key"] == "cash"))
    assert "1,273.7%" not in json.dumps(indigo.spec.model_dump(mode="json"), ensure_ascii=False)


def test_the_filings_check_says_the_two_amounts_too(indigo):
    m = indigo.model
    ms = RL.statement_measures(m.statements, m.ratios)
    rule = {"threshold": {"conversion_below": 60, "negative_years": 9}}
    got = RL._c_cfo(rule, m, ms)
    assert got.facts[0].text_template_id == "cfo_to_profit.amounts" and got.facts[0].slots["n"] == 5
    assert got.facts[0].slots["profit"] == pytest.approx(R.value(m, "sum:profit@5y"))
    assert "cfo_to_profit.amounts" in W.TEMPLATES


# ---------- 4. a comparison's titles where a company made a loss ----------
class _Cmp(D.Cmp):
    """Two or three companies whose figure of one measure is set."""
    def __init__(self, figs):
        super().__init__(CF.compare_set(*(("hdfcbank", "itc", "tcs")[:len(figs)])))
        self.figs = dict(zip(self.syms, figs))

    def ok(self, s, inner):
        return True

    def raw(self, s, inner):
        return self.figs[s]

    def cell(self, s, inner):
        v = abs(self.figs[s]) if inner.endswith("#size") else self.figs[s]
        return {"text": ("−" if v < 0 else "") + f"{abs(v):.1f}%", "ref": inner, "value": v, "kind": "pct"}


@pytest.mark.parametrize("key,figs,want", [
    ("roe", (12.0, -29.3), "{0} earned 12.0% on its equity; {1} lost money on its own, −29.3%"),
    ("roe", (-5.0, -29.3), "Both lost money on their equity: {0} −5.0%, {1} −29.3%"),
    ("roe", (12.0, 9.0), "{0} earned more on its equity, 12.0%, than {1}, 9.0%"),
    ("roa", (12.0, -1.0, 3.0), "{0} earned the most on its assets, 12.0%; {1} lost money on its assets, −1.0%"),
    ("net_margin", (-2.8, -9.0, -4.0), "{0} lost the least of its {top}, a net loss of 2.8%; {1} the most, 9.0%"),
    ("fcf", (5.0, -9.0), "{0} generated 5.0% of free cash; {1} spent 9.0% more than its operations brought in"),
    ("ebitda_margin", (15.0, -9.0), "{0}'s EBITDA margin was 15.0%; {1}'s was below nil, −9.0%"),
])
def test_no_title_says_a_loss_earned_more(key, figs, want):
    cmp = _Cmp(figs)
    got = words(D.finding(cmp, key, lambda s: "x"))
    assert got == want.format(*[cmp.short(s) for s in cmp.syms], top=cmp.top_word().lower())


# ---------- 5. working capital with only the customers' days ----------
def test_customers_days_alone_are_a_line_of_the_cash_page(indigo):
    spec = indigo.spec
    assert sec(spec, "working_capital") is None
    cash = sec(spec, "cash")
    assert words(cash.blocks[-1].rows[0]["spans"]) == "Customers paid after 3 days of sales in the year to Mar 2026, against 3 in the year to Mar 2017."
    table = next(b for b in cash.blocks if b.id == "cash_years")
    row = next(r for r in table.rows if r["key"] == "st:receivable_days")                 # and every year of them, in the table
    assert sum(1 for k, v in row["cells"].items() if k.startswith("y") and v.get("state") == "ok") == 10
    assert any(o["id"] == "working_capital" and "Profit into cash" in o["why"] for o in spec.omitted)
    more = copy.deepcopy(F.inputs(True, 10))
    n = len(more["long_piece"]["tables"]["ratios_table"]["cols"])
    more["long_piece"]["tables"]["ratios_table"]["rows"]["Inventory Days"] = [20.0] * n
    assert sec(deck.build(MB.build(more, "x", MB.Readers())), "working_capital") is not None


def test_the_deck_still_passes_its_checks(indigo):
    r = GR.whole(indigo, indigo.spec)
    assert not [f for f in r.findings if f.severity == "P0"] and r.grade in ("A", "B")
