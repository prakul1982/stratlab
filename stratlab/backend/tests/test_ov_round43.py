"""Round 43 of the engine overhaul: a bank's revenue in a period whose whole is below nil, and one basis of price on a page while the market is open."""
import json
import time

import pytest

from app import company_tables, screens, stock_pages
from app.company_engine import identity, reads, serve
from app.company_engine.model import peers as company_peers
from app.intel import sec, theme_data


def _of(end, val, start, form="10-K", fy=2023):
    return {"end": end, "start": start, "val": val, "form": form, "fy": fy, "fp": "FY", "filed": "2023-11-29", "accn": "0000-23-1"}


def _facts(**tags):
    return {"us-gaap": {k: {"units": {"USD": v}} for k, v in tags.items()}}


# ---------- a bank's revenue below nil ----------
def test_a_part_of_a_banks_revenue_is_never_its_revenue_when_the_whole_is_below_nil():
    """Capitol Federal's year to Sep 2023: net interest income $150.6 m, other income -$171.4 m (a loss on securities sold), and "revenue" of $17.6 m, its
    fees from customers, so the next year stood as +850% and the three years to 2026 as +137.4% a year."""
    f = _facts(InterestIncomeExpenseNet=[_of("2023-09-30", 150_600_000, "2022-10-01"), _of("2024-09-30", 161_000_000, "2023-10-01", fy=2024)],
               NoninterestIncome=[_of("2023-09-30", -171_400_000, "2022-10-01"), _of("2024-09-30", 6_300_000, "2023-10-01", fy=2024)],
               RevenueFromContractWithCustomerExcludingAssessedTax=[_of("2023-09-30", 17_600_000, "2022-10-01")])
    got = sec.revenue(f, "annual")
    assert "2023-09-30" not in got and got["2024-09-30"] == 167_300_000


def test_a_bank_with_no_other_income_line_or_a_total_above_nil_keeps_its_revenue():
    f = _facts(InterestIncomeExpenseNet=[_of("2023-09-30", 150_600_000, "2022-10-01")], NoninterestIncome=[_of("2023-09-30", -20_000_000, "2022-10-01")])
    assert sec.revenue(f, "annual")["2023-09-30"] == 130_600_000
    assert sec.sector_below_nil(lambda tags: {}) == {}


def _insurer(total, **more):
    y = lambda v: [_of("2022-12-31", v, "2022-01-01")]          # noqa: E731
    return _facts(Revenues=y(total), PremiumsEarnedNet=y(7_225_000_000), NetInvestmentIncome=y(781_000_000), **{k: y(v) for k, v in more.items()})


PBT = "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest"


def test_an_insurers_filed_total_is_its_revenue_though_its_investment_losses_take_it_under_its_premiums():
    """Cincinnati Financial's 2022: $6,563 m of revenue filed, $7,257 m of costs and a loss of $694 m before tax; the page had $8,006 m, its premiums and
    investment income, between years on the filed total."""
    got = lambda f: sec.revenue(f, "annual").get("2022-12-31")          # noqa: E731
    assert got(_insurer(6_563_000_000, BenefitsLossesAndExpenses=7_257_000_000, **{PBT: -694_000_000})) == 6_563_000_000
    assert got(_insurer(3_000_000_000)) == 3_000_000_000          # its costs not filed: the total it states
    # one the statement's own arithmetic says is a part (Erie Indemnity's before 2016): the premiums and what they earned, as before
    assert got(_insurer(1_407_000_000, BenefitsLossesAndExpenses=7_700_000_000, **{PBT: 251_000_000})) == 8_006_000_000


def test_an_insurers_total_below_nil_is_no_revenue_and_the_page_says_so():
    """Jackson Financial's Jun 2025 quarter: a filed total of -$471 m printed as $758 m."""
    f = _insurer(-471_000_000, CostsAndExpenses=681_000_000, **{PBT: 189_000_000})
    assert "2022-12-31" not in sec.revenue(f, "annual")
    assert set(sec.sector_below_nil(lambda tags: sec.flows(f, tags, "annual"))) == {"2022-12-31"}
    assert "loss on investments" in sec.below_nil_note(["Dec 2022"], insurer=True)


def test_a_total_that_is_no_periods_is_not_printed_and_nothing_is_said_of_it():
    """AIG's Dec 2022 quarter, worked out from a year restated for a business since sold: -$12,609 m of revenue over a profit of $552 m. Jackson's Jun 2025
    quarter stands in its filing, a profit beside it or not."""
    nil = {"2022-12-31": -12_609.0, "2025-06-30": -471.0, "2025-09-30": -27.0}
    assert set(sec.said_below_nil(nil, {"2022-12-31": 552.0, "2025-06-30": 179.0, "2025-09-30": -150.0}, {"2025-06-30": -471.0})) == {"2025-06-30", "2025-09-30"}


# ---------- a lender's total and its parts ----------
def _lender(end="2025-12-31", **lines):
    return _facts(**{k: [_of(e, v * M, f"{e[:4]}-01-01", fy=int(e[:4])) for e, v in (lines[k] if isinstance(lines[k], list) else [(end, lines[k])])] for k in lines})


M, LOSSES = 1_000_000, "FinancingReceivableExcludingAccruedInterestCreditLossExpenseReversal"


def test_a_lenders_filed_total_net_revenue_is_its_revenue():
    """Ally Financial's 2025: $7,914 m filed, and $6,027 m printed, its interest read from its loans alone (its leases and securities left out)."""
    parts = dict(InterestAndFeeIncomeLoansAndLeasesHeldInPortfolio=10_697, InterestExpenseOperating=6_408, NoninterestIncome=1_738)
    f = _lender(**parts, Revenues=7_914, NoninterestExpense=5_386, **{PBT: 1_051, LOSSES: 1_477})
    assert sec.revenue(f, "annual")["2025-12-31"] == 7_914 * M
    assert sec.revenue_parts(f, "2025-12-31", 7_914 * M)["words"] == "total net revenue, as filed"
    # a "Revenues" line the statement's arithmetic doesn't come to (interest before its cost, a segment's) is not the total: the two parts are
    f = _lender(**parts, Revenues=12_435, NoninterestExpense=5_386, **{PBT: 1_051, LOSSES: 1_477})
    assert sec.revenue(f, "annual")["2025-12-31"] == 6_027 * M


def test_a_total_filed_as_noninterest_income_has_no_interest_added_to_it_again():
    """Blackstone Mortgage Trust: $552.8 m of total net revenue for 2025 tagged as noninterest income, $367.5 m of net interest income in it; $920.3 m printed."""
    two = lambda a, b: [("2024-12-31", a), ("2025-12-31", b)]          # noqa: E731
    f = _lender(InterestAndFeeIncomeLoansAndLeases=two(1769, 1356.4), InterestExpenseOperating=two(1290, 988.9), NoninterestIncome=two(498.5, 552.8),
                NoninterestExpense=two(156.4, 335.3), **{PBT: two(-199.5, 105.0), LOSSES: [("2025-12-31", 112.5)]})
    got = sec.revenue(f, "annual")
    assert got["2025-12-31"] == 552.8 * M
    assert got["2024-12-31"] == 498.5 * M          # (no provision filed for it under a name known: as the year beside it)
    # an ordinary bank whose other income is the larger part keeps both
    f = _lender(InterestIncomeExpenseNet=2_960, NoninterestIncome=10_980, NoninterestExpense=9_900, **{PBT: 4_000, LOSSES: 40})
    assert sec.revenue(f, "annual")["2025-12-31"] == 13_940 * M


def test_a_lenders_rent_is_not_its_revenue_beside_a_larger_interest_income():
    """KKR Real Estate Finance Trust's 2025: $13.6 m of rent printed as its sales beside $435.6 m of interest on its loans."""
    f = _lender(OperatingLeaseLeaseIncome=13.6, InterestAndFeeIncomeLoansAndLeases=435.6, InterestIncomeExpenseNet=112.6)
    assert sec.revenue(f, "annual")["2025-12-31"] == 435.6 * M
    assert sec.revenue_parts(f, "2025-12-31", 435.6 * M)["words"].startswith("interest income, as filed")
    f = _lender(OperatingLeaseLeaseIncome=1_573.5, InterestAndFeeIncomeLoansAndLeases=4.0)          # a landlord with a loan or two
    assert sec.revenue(f, "annual")["2025-12-31"] == 1_573.5 * M


def test_a_lenders_page_built_before_is_built_again_once():
    old = {"region": "US", "bank": True, "years": [{"year": "Dec 2025", "sales": 300.0, "profit": 40.0}]}
    for rb in ({"key": "bank_interest_net"}, {"key": "line", "concept": "OperatingLeaseLeaseIncome"}):
        assert stock_pages.revenue_part_due({**old, "revenue_basis": rb}) and not stock_pages.revenue_part_due({**old, "revenue_basis": rb, "rev_rule": sec.PRINCIPAL_RULE})
    assert not stock_pages.revenue_part_due({**old, "revenue_basis": {"key": "bank_nii"}})


def test_an_insurers_page_built_before_is_built_again_once():
    old = {"region": "US", "bank": True, "revenue_basis": {"filer": "insurer"}, "years": [{"year": "Dec 2025", "sales": 300.0, "profit": 40.0}]}
    assert stock_pages.revenue_part_due(old) and not stock_pages.revenue_part_due({**old, "rev_rule": sec.PRINCIPAL_RULE})
    assert not stock_pages.revenue_part_due({**old, "revenue_basis": {"filer": "bank"}})


def test_the_page_says_why_a_period_has_no_revenue():
    note = sec.below_nil_note(["Sep 2023", "the Sep 2025 quarter"])
    assert note.startswith("Revenue isn't shown for Sep 2023, the Sep 2025 quarter: ") and "less than nothing" in note
    assert sec.below_nil_note([]) == "" and not any(c.isdigit() for c in sec.BELOW_NIL_PLAIN)


def test_a_us_bank_page_built_before_with_a_loss_is_built_again_once():
    old = {"region": "US", "bank": True, "years": [{"year": "Dec 2025", "sales": 300.0, "profit": 40.0}], "quarters": [{"q": "Sep 2025", "sales": 12.0, "profit": -222.0}]}
    assert stock_pages.revenue_part_due(old)
    assert not stock_pages.revenue_part_due({**old, "rev_rule": sec.PRINCIPAL_RULE})
    assert not stock_pages.revenue_part_due({**old, "bank": False})
    assert not stock_pages.revenue_part_due({**old, "quarters": [{"q": "Sep 2025", "sales": 80.0, "profit": 20.0}]})


# ---------- one basis of price ----------
LAST = {"symbol": "TINY", "name": "Tiny Ltd", "price": 12.0, "price_at": "2026-10-28", "price_basis": "last", "market_cap": 40.0, "pe": 11.0, "exchange": "BSE"}


def test_a_last_trade_is_never_called_a_days_close(monkeypatch):
    """One company priced at the source's last trade, dated today, made a whole theme "prices to the 28 Oct close" at eleven in the morning."""
    assert stock_pages.close_day(LAST) is None and stock_pages.close_day({**LAST, "price_basis": "close"}) == "2026-10-28"
    assert stock_pages.close_day({"price_at": "2026-10-27"}) == "2026-10-27" and stock_pages.close_day(None) is None
    row = screens.row("IN", "TINY", LAST)
    assert row["price"] == 12.0 and row["price_last"] is True          # the screener says "Price on 28 Oct, not a close" (rx260)
    monkeypatch.setattr(screens, "load_index", lambda region: {"rows": [{"symbol": "A", "price_at": "2026-10-27"}, {"symbol": "B", "price_at": "2026-10-27"}, row]})
    others = screens.close_rows("IN")
    assert [r["price_at"] for r in others] == ["2026-10-27", "2026-10-27", None] and row["price_at"] == "2026-10-28"
    from app.intel import routes
    assert [r["price_at"] for r in routes.index_rows("IN")] == ["2026-10-27", "2026-10-27", None]
    assert theme_data.price_day(others) == ("2026-10-27", 0) and screens.rows_as_of(others, None) == ("2026-10-27", "2026-10-27")


def test_a_company_priced_at_a_last_trade_says_so_and_names_no_close():
    from app.company_engine.figures import sector
    from app.theme_engine.figures import facts as piece
    p = piece.read_piece("IN", "TINY", lambda s: LAST)
    assert p.close == {"price": 12.0, "date": None}
    cf = sector.company_figures({"region": "IN", "symbol": "TINY", "page_facts": LAST}, "general")
    assert cf.close.date is None
    import inspect
    assert "close_day(facts)" in inspect.getsource(company_peers) and "stock_pages.LAST_TRADE" in inspect.getsource(identity.header)
    assert not any(c.isdigit() for c in stock_pages.LAST_TRADE)


def test_the_peers_table_says_the_close_it_stands_on():
    rows = [{"symbol": s, "name": s, "industry": "IT", "market_cap": c, "pe": 20.0, "price_at": d}
            for s, c, d in (("INFY", 615000, "2026-10-27"), ("WIPRO", 256000, "2026-10-27"), ("HCLTECH", 393000, "2026-10-26"))]
    see = {"full": True, "export": True}
    got = company_tables.peers_view("IN", "INFY", rows, {"price_at": "2026-10-27", "price_basis": "close", "market_cap": 615000}, see)
    assert got["closes"] == ["2026-10-26", "2026-10-27"]
    assert company_tables.peers_view("IN", "INFY", [{k: v for k, v in r.items() if k != "price_at"} for r in rows], None, see)["closes"] == []
    assert company_tables.peers_view("IN", "NONE", rows, None, see)["closes"] == []


def test_a_themes_prices_end_at_the_last_settled_close(monkeypatch):
    from types import SimpleNamespace

    from app import main, rotation, universes
    from app.intel import theme_routes
    day = stock_pages.last_close("IN")[0].isoformat()
    bars = [{"t": "2020-01-02", "c": 90.0}, {"t": day, "c": 100.0}, {"t": "2999-01-01", "c": 120.0}]          # the last one: a session not over
    prov = SimpleNamespace(history=lambda inst, tf, days: list(bars))
    monkeypatch.setattr(main, "markets", SimpleNamespace(resolve=lambda i: (prov, {"id": i})))
    monkeypatch.setattr(universes, "resolve", lambda reg, region, rows: (["x"], []))
    monkeypatch.setattr(rotation, "benchmark_id", lambda reg, region: ("b", "NIFTY 500"))
    assert [b["t"] for b in theme_routes.bars_loader("IN")("SAIL")] == ["2020-01-02", day]
    assert [b["t"] for b in theme_routes.bench_loader("IN")()[1]] == ["2020-01-02", day]


# ---------- the company's own page before anything is made from it ----------
@pytest.fixture
def clean():
    reads.forget()
    yield
    reads.forget()


def test_the_excel_model_reads_the_companys_page_first_when_none_is_stored(monkeypatch, clean):
    """The Excel model of a company whose page wasn't stored said its price was "Not stored just now" beside the page's own answer at that price: only the
    deck's click asked for the page."""
    asked = []
    monkeypatch.setattr(reads, "page_missing", lambda r, s: True)
    monkeypatch.setattr(reads, "read_page", lambda r, s, *a, **k: asked.append(s) or time.sleep(0.3) or True)
    monkeypatch.setattr(serve, "_want_measures", lambda r, s: None)
    monkeypatch.setattr(serve, "_want_history", lambda r, s: None)
    got = serve.v2_workbook("IN", "ACME", "Acme Ltd", store=object(), wait=0.0)
    assert isinstance(got, dict) and got.get("preparing") and asked == ["ACME"]


def test_a_page_read_first_never_keeps_the_decks_click_from_its_documents(clean):
    done = []
    assert reads.start("IN", "ACME", {"page": lambda: done.append("page")}) == "started"
    reads.wait("IN", "ACME", 5, 0.02)
    assert reads.start("IN", "ACME", {"page": lambda: done.append("page")}) == "read recently"
    assert reads.start("IN", "ACME", {"page": lambda: done.append("page"), "documents": lambda: done.append("documents")}) == "started"
    reads.wait("IN", "ACME", 5, 0.02)
    assert done == ["page", "documents"] and reads.not_read("IN", "ACME") == [] and json.dumps(reads.status("IN", "ACME"))


# ---------- a figure too small to print is not nil ----------
def test_a_median_too_small_for_two_decimals_is_not_nil():
    from app.intel import theme_data
    from app.theme_engine.docs import fmt
    from app.theme_engine.model import aggregates
    assert fmt.times(aggregates._two(0.0014)) == "<0.01x" and aggregates._two(0.0) == 0.0 and aggregates._two(0.034) == 0.03
    assert fmt.times(0.0014, 2) == "<0.01x" and fmt.times(0.034, 2) == "0.03x" and fmt.times(0.0, 2) == "0.00x"          # (a comparison's debt ratios)
    assert theme_data.stat([0.0, 0.0014, 0.5]) == {"n": 3, "median": 0.0014, "min": 0.0, "max": 0.5}


def test_a_workbook_s_cell_prints_it_as_the_deck_does():
    from app import xlsx_book as X
    from app.theme_engine.docs import fmt
    from app.theme_engine.docs.workbook import TIMES as one
    from app.xlsx_styles import TIMES as two
    for code in (one, two):
        b = X.Book()
        sh = b.sheet("A")
        vals = (0.0014, 0.034, 0.0, 1.25, "n.m.")
        for i, v in enumerate(vals):
            sh.set(1 + i, 1, v, X.PLAIN.but(fmt=code))
        sh.set(9, 1, None, X.PLAIN.but(fmt=code), formula="A1*2")          # a worked figure too
        b.to_bytes()
        said = [X.shown(sh.cells[(1 + i, 1)].value, sh.cells[(1 + i, 1)].style.fmt) for i in range(len(vals))]
        assert said[:2] == [fmt.times(0.0014), fmt.times(0.034)] == ["<0.01x", "0.03x"] and said[2] in ("0.0x", "0.00x") and said[4] == "n.m."
        assert X.shown(sh.cells[(9, 1)].value, sh.cells[(9, 1)].style.fmt) == "<0.01x"


# ---------- two amounts in place of a change ----------
def _q(ref, text, value):
    return {"text": text, "ref": ref, "value": value, "kind": "amt", "state": "ok"}


def _against(now, was):
    from app import adds_up as A
    title = [{"text": "Sales in the Sep 2026 quarter were "}, now, {"text": ", against "}, was, {"text": " a year before"}]
    spec = {"header": {"symbol": "ME", "region": "US"}, "sections": [{"id": "q", "title": "Quarters", "headline_spans": title, "blocks": []}]}
    return [f.what for f in A.faults("company", spec)]


def test_a_quarter_against_the_year_before_is_worked_out_again():
    now, was = _q("q:sales@Sep 2026", "$13 m", 13.0), _q("q:sales@Sep 2025", "$0.9 m", 0.9)
    assert _against(now, was) == []
    assert "said to be a year before" in _against(now, _q("q:sales@Jun 2025", "$0.9 m", 0.9))[0]          # another quarter's
    assert "against q:profit" in _against(now, _q("q:profit@Sep 2025", "$0.9 m", 0.9))[0]          # another measure's
    assert "prints $0.9 m" in _against(now, _q("q:sales@Sep 2025", "$0.9 m", 0.7))[0]          # not the figure it stands on
    assert "a change of 62.5%" in _against(now, _q("q:sales@Sep 2025", "$8 m", 8.0))[0]          # a change that should have been given
    assert any("Sep 2025 in a sentence on" in x for x in _against(_q("q:sales@Sep 2025", "$0.9 m", 0.9), was))          # the first figure is still held to its months


# ---------- what a company does ----------
def test_a_kind_of_investor_is_not_what_a_company_does():
    from app import what_it_does as W
    e = {"title": "Royalty Pharma", "url": "https://en.wikipedia.org/wiki/Royalty_Pharma",
         "extract": "Royalty Pharma is a private equity investor firm founded in 1996. It purchases the rights to royalties on future drug sales. It claims to own partial rights."}
    assert W.of_entry(e, "Royalty Pharma plc", "RPRX", "Royalty Pharma")["text"] == "Royalty Pharma purchases the rights to royalties on future drug sales."
    assert W.of_entry({**e, "extract": "Royalty Pharma is a private equity investor firm founded in 1996."}, "Royalty Pharma plc", "RPRX", "Royalty Pharma") is None
    kept = {**e, "title": "KKR", "extract": "KKR is an American global private equity and investment company that manages multiple alternative asset classes."}
    assert W.of_entry(kept, "KKR & Co. Inc.", "KKR", "KKR")["text"].startswith("KKR is an American global private equity")
