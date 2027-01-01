"""Release 225, the company's figures (the investor's and the analyst's reviews of 24 Dec 2026): one meaning a figure, on every page. The numbers are
the reviews' own."""
from datetime import date

import pytest

from app import results as R
from app import results_react as RR
from app import stock_pages as SP
from app.intel import screener as SCR


# ---------- one return on equity: the shareholders' profit over their average equity ----------
def _page(cols, net, eps, cap, res, basis="consolidated"):
    return {"basis": basis, "ratios": {"ROE": "13.6"}, "pl": {"cols": cols, "rows": {"Revenue": [100.0] * len(cols), "Net Profit": net, "EPS in Rs": eps}},
            "balance": {"cols": [c for c in cols if c != "TTM"], "rows": {"Equity Capital": cap, "Reserves": res}}}


HDFC = _page(["Mar 2025", "Mar 2026", "TTM"], [73440.0, 79219.0, 83685.0], [46.26, 49.39, 52.02], [765.0, 1539.0], [521024.0, 584520.0])
HDFC_ALONE = _page(["Mar 2025", "Mar 2026", "TTM"], [67347.0, 74671.0, 78000.0], [44.0, 48.52, 50.6], [765.0, 1539.0], [500000.0, 560000.0], "standalone")


def test_the_return_on_equity_divides_the_shareholders_profit():
    p = SCR.with_owners_profit(HDFC, HDFC_ALONE)
    own = p["pl"]["rows"][SCR.OWNERS_ROW]
    assert own[1] == pytest.approx(76010, abs=30) and own[1] < 79219                          # 49.39 a share x 1,539 crore shares
    roe = SCR.roe_by_year(p)
    assert round(roe["Mar 2026"], 1) == 13.7 and "TTM" not in roe                               # not 14.3 (the other owners' profit in it)
    assert round(SCR.roe_by_year(HDFC)["Mar 2026"], 1) == 14.3                                    # the old figure: what the fix is about
    assert SCR.summary(p)["roe"] == 13.7                                                           # the Overview says the same


def test_every_surface_reads_the_years_own_return_on_equity():
    from app import deepdive
    p = SCR.with_owners_profit(HDFC, HDFC_ALONE)
    y = deepdive.numbers(p)["years"][-1]
    assert y["roe"] == 13.7 and y["owners"] == pytest.approx(76010, abs=30)
    assert SP.shown_roe({"roe": 13.6, "years": [y]}) == 13.7                                     # never the source's other figure beside it
    assert SP.shown_roe({"roe": 13.6, "years": [{"year": "Mar 2026"}]}) == 13.6                  # a page stored before the years held one
    assert SP.shown_roe({"roe": 9.0, "years": [{"year": "Mar 2026", "roe": None, "worth": -5.0}]}) is None


def test_the_engine_works_the_same_return_out_from_a_piece_kept_before():
    from app.company_engine.figures import long as L
    from app.company_engine.model import ratios
    piece = {"basis": "consolidated", "unit": "₹ crore", "tables": {k: HDFC[k] for k in ("pl", "balance")},
             "other": {"basis": "standalone", "tables": {k: HDFC_ALONE[k] for k in ("pl", "balance")}}}
    st = L.from_tables(piece, "IN", "HDFCBANK", True, [], "company:long")
    assert st.lines["profit"][-1].value == 79219.0 and st.lines["profit_owners"][-1].value == pytest.approx(76010, abs=30)
    assert round(ratios.compute(st, True).series["roe"][-1].value, 1) == 13.7


def test_a_company_with_no_other_owners_has_no_second_profit():
    std = _page(["Mar 2026"], [14500.0], [461.2], [157.0], [100000.0], "standalone")
    con = _page(["Mar 2026"], [14680.0], [466.9], [157.0], [106999.0])
    assert SCR.with_owners_profit(con, std) is con and SCR.minority_part(con) is None             # Maruti: apart only by the figures' rounding


def test_a_us_company_s_return_is_over_its_average_equity_too():
    from app.intel import sec
    p = {"pl": {"cols": ["Jun 2025", "Jun 2026"], "rows": {"Net Profit": [101832.0, 133749.0]}}, "region": "US",
         "balance": {"cols": ["Jun 2025", "Jun 2026"], "rows": {"Equity": [343479.0, 442387.0], "Borrowings": [1.0, 1.0]}}}
    assert sec.ratios(p, 460.0)["ROE"] == 34.0                                                     # Microsoft: 34.0% on its own page, 30.2% on Apple's


def test_the_public_page_shows_the_profit_its_pe_is_on():
    f = {"region": "IN", "pe": 16.5, "market_cap": 1327000.0, "profit_ttm": 83685.0, "owners_ttm": 80247.0, "unit": "₹ crore", "currency": "INR", "price": 860.0}
    assert SP.owners_profit(f) == 80247.0                                                          # 4% apart: said, not only beyond 10%
    assert SP.owners_profit({**f, "owners_ttm": 83400.0, "pe": 15.9}) is None


# ---------- the results-day move: the session that answered the results ----------
MSFT = [("2026-07-28", 393.3), ("2026-07-29", 390.54), ("2026-07-30", 451.10), ("2026-07-31", 449.0)]


def test_results_out_after_the_close_are_answered_by_the_next_session():
    assert RR.react(MSFT, "2026-07-29", "after the close") == {"pct": 15.51, "from": "2026-07-29", "to": "2026-07-30"}
    assert RR.react(MSFT, "2026-07-29", "bmo") == {"pct": -0.7, "from": "2026-07-28", "to": "2026-07-29"}
    assert RR.react(MSFT, "2026-07-29", None)["to"] == "2026-07-30" and RR.react(MSFT, "2026-07-29")["from"] == "2026-07-28"
    assert RR.react([("2026-08-26", 209.66), ("2026-08-27", 227.98)], "2026-08-26", "amc")["pct"] == 8.74       # NVIDIA
    assert RR.react(MSFT[:2], "2026-07-29", "amc") is None                                         # the session that answers them hasn't traded


def test_the_time_a_filing_was_taken_says_which_session_answers_it():
    assert RR.session_at("US", "2026-07-29T20:05:12.000Z") == "amc" and RR.session_at("US", "2026-07-14T10:45:00.000Z") == "bmo"
    assert RR.session_at("IN", "2026-10-08T15:40") == "amc" and RR.session_at("IN", "2026-10-08T14:10") == "dmh" and RR.session_at("IN", "2026-10-08") is None
    assert RR.session_on("US", "2026-07-29T22:10:00.000Z", "2026-07-30") == "bmo"                  # taken after 17:30: dated the next day, out before it opens
    rows = [{"at": "2026-05-21T15:54", "category": "results"}, {"at": "2026-05-21T15:22", "category": "results"}, {"at": "2026-05-21T09:00", "category": "other"}]
    assert RR.times_of("IN", rows) == {"2026-05-21": "dmh"}                                        # ITC, while the market traded


def test_the_deck_and_the_results_page_give_one_move_for_one_day():
    from app.company_engine.figures import price as P
    bars = [{"t": d, "c": c} for d, c in MSFT]
    pr, _ = P.price({"region": "US", "page_facts": {}, "prices": {"bars": bars}, "long_piece": {"results_days": ["2026-07-29"], "results_when": {"2026-07-29": "amc"}}})
    m = pr.results_moves[0]
    assert (m.move_pct, m.when, m.measured_from, m.measured_to) == (15.51, "amc", "2026-07-29", "2026-07-30")
    assert R.reaction(bars, date(2026, 7, 29), "amc") == 15.51
    # a move kept by the earlier rule (the day's own close) is never shown beside it
    assert P.results_moves({"moves": {"moves": [["2026-07-29", -0.7]]}}) == []
    assert P.results_moves({"moves": {"moves": [["2026-07-29", 15.51, "amc"]], "rule": RR.RULE}})[0].when == "amc"


# ---------- a US page carries no rupee sign, crore or lakh ----------
@pytest.mark.parametrize("slug", ["us-software", "us-semiconductors", "us-reits"])
def test_a_us_theme_s_documents_say_no_rupees(slug):
    from app.theme_engine import serve_web
    from app.theme_engine.contracts import to_json
    from app.theme_engine.gates import money
    from tests.theme_engine import r2b_fixtures as F
    model, _about = F.golden(slug)
    for kind, build in serve_web.doc_builders().items():
        got = money.check(to_json(build(model)), "US", kind)
        assert not got, [f.message for f in got[:5]]


def test_a_us_company_s_documents_say_no_rupees_and_one_that_did_is_not_served():
    from app.company_engine.docs import deck
    from app.company_engine.gates import run
    from app.theme_engine.contracts import to_json
    from app.theme_engine.gates import money
    from tests.test_usdata211 import deere
    from app.company_engine.figures import keep, us_long
    from app.company_engine.model import build as MB
    m = MB.build({"region": "US", "symbol": "DE", "as_of": "2026-12-23", "long_piece": keep.piece_of(us_long.page_of(deere()), "US", "DE"),
                  "page_facts": {"region": "US", "symbol": "DE", "name": "DEERE & CO", "price": 500.0, "price_at": "2026-12-22", "years": [], "currency": "USD",
                                 "unit": "$ million", "market_cap": 140000.0}})
    js = to_json(deck.build(m))
    assert js["header"]["unit"] == "$ million" and not money.check(js, "US", "company")
    js["sections"][0].setdefault("blocks", []).append({"id": "x", "kind": "table", "title": "Dividends paid, ₹ crore"})
    bad = [f for f in run.docs(m, js, laid=False).findings if f.code == "N10"]
    assert bad and bad[0].severity == "P0"                                       # a P0: the page keeps its last passing version
    assert not money.check(js, "IN") and not money.check(js, "US", unit="INR million")


# ---------- a US page's ratios are its filings' ----------
def _quarters(sales):
    names = ["Dec 2024", "Mar 2025", "Jun 2025", "Sep 2025", "Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"]
    return [{"quarter": q, "sales": s} for q, s in zip(names, sales)]


def _items(c):
    return {i["label"]: i["value"] for g in c["metrics"] for i in g["items"]}


def test_a_us_page_s_ratios_are_worked_out_from_its_filings(monkeypatch):
    from app.intel import routes
    page = {"symbol": "JPM", "market_cap": 800e9, "quote": {"price": 300.0}, "metrics": [
        {"title": "Valuation", "items": [{"label": "P/S", "value": 2.9, "unit": "x"}, {"label": "P/B", "value": 2.5, "unit": "x"}]},
        {"title": "Growth", "items": [{"label": "Revenue 3Y", "value": 3.4, "unit": "%±"}]},
        {"title": "Financial health", "items": [{"label": "Interest coverage", "value": 892.0, "unit": "x"}]}]}
    facts = {"region": "US", "bank": True, "unit": "$ million", "price": 300.0, "pb": 2.4, "interest_cover": None, "growth": {"sales_cagr_3y": 12.3},
             "years": [{"year": "Dec 2025", "roe": 16.0}], "quarters": _quarters([44000.0] * 4 + [48800.0] * 4)}
    monkeypatch.setattr(routes, "public_facts", lambda *a: facts)
    monkeypatch.setattr(SP, "figures_stale", lambda f: False)
    got = _items(routes.with_filed_ratios("US", page))
    assert got["Revenue 3Y"] == 12.3 and got["P/S"] == 4.1 and got["Revenue YoY"] == 10.9          # JPMorgan
    assert "Interest coverage" not in got                                                          # the filings give none: the market data's 892 isn't left there
    assert got["P/B"] == 2.5                                                                       # a page stored before its book value was dated keeps it
    facts.update(interest_cover=55.4, book_as_of="Sep 2026")
    got = _items(routes.with_filed_ratios("US", page))
    assert got["Interest coverage"] == 55.4 and got["P/B"] == 2.4                                   # Microsoft
    assert routes.with_filed_ratios("IN", page) is page


# ---------- a US company's EBITDA and its operating income ----------
def test_a_us_company_s_operating_income_is_a_row_of_its_own():
    from app import company_tables as CT
    rows = [{"label": "Revenue", "kind": "amount", "values": [281724.0, 331200.0]}, {"label": "Operating Profit", "kind": "amount", "values": [162000.0, 189115.0]},
            {"label": "OPM %", "kind": "pct", "values": [57.5, 57.1]}, {"label": "Operating Income", "kind": "amount", "values": [128528.0, 155000.0]}]
    got = {r["label"]: r["values"] for r in CT.us_rows(rows)}
    assert got["EBITDA"][-1] == 189115.0 and got["EBITDA margin %"][-1] == 57.1 and got["Operating margin %"][-1] == 46.8
    assert "Operating Profit" not in got and "OPM %" not in got


# ---------- the newest balance sheet ----------
def test_the_calculator_starts_from_the_newest_balance_sheet_and_four_quarters():
    from app import latest_figures as LF
    p = {"region": "US", "balance_now": {"at": "Sep 2026", "debt": 40300.0, "cash": 20900.0, "short_term_investments": 55900.0, "equity": 400000.0},
         "pl": {"cols": ["Jan 2025", "Jan 2026", "TTM"], "rows": {"Sales": [130497.0, 215938.0, 362000.0], "Operating Profit": [1.0, 2.0, 3.0]}},
         "quarters": {"cols": ["Jul 2026", "Oct 2026"], "rows": {}}}
    assert LF.cash_in_hand(LF.balance_now(p)) == 76800.0                                              # Microsoft: more cash than debt, not the other way round
    assert LF.twelve_months(p) == {"sales": 362000.0, "ebitda": 3.0, "to": "Oct 2026"}                # NVIDIA: not sales eleven months old
    p["quarters"]["cols"] = ["Oct 2025", "Jan 2026"]
    assert LF.twelve_months(p) is None                                                              # the year is the last four quarters
    ind = {"balance": {"cols": ["Mar 2026", "Sep 2026"], "rows": {"Borrowings": [300.0, 100.0], "Cash Equivalents": [50.0, None], "Equity Capital": [10.0, 10.0], "Reserves": [90.0, 95.0]}}}
    assert LF.balance_now(ind) == {"at": "Mar 2026", "debt": 300.0, "cash": 50.0, "short_term_investments": None, "equity": 100.0}    # one date for all


def test_a_newest_balance_sheet_is_never_an_old_one():
    from app.intel import sec
    from app import latest_figures as LF
    facts = {"us-gaap": {}}
    eq, cash, debt = {"2017-12-31": 28244e6}, {"2017-12-31": 4500e6, "2025-12-31": 9000e6}, {"2025-12-31": 5e9}
    assert sec.newest_balance(facts, "USD", debt, cash, eq, "2025-12-31") is None                      # Brookfield: its owners' equity last stated in 2017
    old = {"balance": {"cols": ["Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026"], "rows": {"Borrowings": [1.0, 1.0, 1.0, 1.0], "Cash Equivalents": [5.0, None, None, None]}}}
    assert LF.balance_now(old) is None


# ---------- the investor's roundings, dates and headings ----------
def test_a_small_ratio_is_never_a_nil_and_its_balance_sheet_is_dated():
    from app.theme_engine.docs import fmt
    assert fmt.times(0.03) == "0.03x" and fmt.times(0.004) == "<0.01x" and fmt.times(0) == "0.0x" and fmt.times(1.25) == "1.3x"
    assert fmt.times(0.0954) == "0.1x" and fmt.times(0.0949) == "0.09x" and fmt.times(-0.097) == "\u22120.1x"      # one that rounds up to a tenth is a tenth
    itc = {"region": "IN", "debt_equity": 0.01, "debt_as_of": "Sep 2026", "years": [{"year": "Mar 2026", "debt": 2200.0, "worth": 73000.0}]}
    assert SP.debt_when(itc) == " (Sep 2026)" and SP.debt_when({**itc, "debt_as_of": "Mar 2026"}) == ""
    assert SP.debt_when({k: v for k, v in itc.items() if k != "debt_as_of"}) == " (latest balance sheet)"


def test_an_indian_company_s_shareholders_are_counted_in_lakh():
    from app.theme_engine.docs import fmt
    assert fmt.count_in(3648989) == "36,48,989" and fmt.count_in(180593555) == "18,05,93,555" and fmt.count_in(1234) == "1,234" and fmt.count_in(12) == "12"


def test_one_margin_and_one_pe_on_every_page():
    p = {"quarters": {"cols": ["Mar 2026"], "rows": {"Sales": [13203.0], "Operating Profit": [2045.0], "OPM %": [15]}}}
    assert SCR.real_margins(p)["quarters"]["rows"]["OPM %"] == [15.5]                                 # ABB
    odd = {"pl": {"cols": ["Mar 2026"], "rows": {"Sales": [100.0], "Operating Profit": [40.0], "OPM %": [15]}}}
    assert SCR.real_margins(odd)["pl"]["rows"]["OPM %"] == [15]                                       # the two don't bear it out: as given
    itc = {"region": "IN", "pl": {"cols": ["Mar 2026", "TTM"], "rows": {"EPS in Rs": [16.0, 15.08]}}}
    assert SCR.pe_eps(itc, 19.7, 297.0) == 15.08 and SCR.pe_eps(itc, 25.0, 297.0) is None


def test_a_loan_mix_is_not_headed_share_of_revenue():
    from app import deepdive as DD
    loans = {"segments": [{"name": "Retail loans", "share_pct": 52.0, "explain": "share is of AUM mix"}, {"name": "Corporate loans", "share_pct": 26.0, "explain": "share of the loan book"}]}
    assert "revenue" not in DD.share_head(loans, True)
    assert "revenue" in DD.share_head({"segments": [{"name": "Cigarettes", "share_pct": 40.0}, {"name": "Hotels", "share_pct": 4.0}]}, False)
    assert DD.share_head({"segments": [{"name": "Cigarettes"}]}, False) is None


def test_a_quoted_growth_far_from_the_filed_one_says_so():
    from app import deepdive as DD
    nums = {"fye": 3, "quarters": [{"quarter": "Sep 2026", "sales_yoy": 3.9}]}
    m = {"name": "Consolidated Revenue", "value": "₹ 23,000 crore", "period": "Q2 FY27", "change": "up 19% YoY"}
    assert "+3.9%" in DD.against_filed([m], nums)[0]["filed_note"]                                    # ITC
    for other in ({**m, "name": "Hotels segment revenue"}, {**m, "change": "up 5% YoY"}, {**m, "period": "Q1 FY27"}, {**m, "name": "Organic revenue"}):
        assert "filed_note" not in DD.against_filed([other], nums)[0]
    assert "filed_note" in DD.against_filed([{**m, "change": "down 4% YoY"}], nums)[0]


def test_a_lender_s_blank_financing_profit_says_why():
    from app import company_tables as CT
    assert "Mar 2024, Mar 2025" in CT.financing_note({"financing_left_out": ["Mar 2024", "Mar 2025", "Mar 2001"]}, ["Mar 2024", "Mar 2025", "Mar 2026"])
    assert CT.financing_note({}, ["Mar 2024"]) is None


# ---------- holders, families ----------
def test_a_stake_filed_before_a_split_is_put_on_today_s_shares_and_an_old_one_is_marked():
    from app.company_engine.contracts import NamedHolder
    from app.company_engine.figures import us_owners as O
    got = O.as_of_today([NamedHolder(holder="BlackRock", pct=7.3, shares=180593555, filed="2024-01-31"), NamedHolder(holder="Vanguard", pct=7.3, shares=1777408252, filed="2026-01-31"),
                         NamedHolder(holder="Odd", pct=7.3, shares=700000000, filed="2026-01-31")], 24.3e9, "2026-12-24")
    assert got[0].shares == 1805935550 and got[0].split == "10 for one" and got[0].stale               # NVIDIA, before June 2024's split
    assert got[1].shares == 1777408252 and not got[1].split and not got[1].stale
    assert got[2].shares == 700000000 and not got[2].split                                           # no whole split apart: as filed


def test_a_maker_of_computers_is_not_software_for_one_word():
    from app.company_engine import us_family as UF
    line = next(k for k in ("Electronic Computers", ["Electronic Computers"], ["Technology", "Electronic Computers"]) if UF.line_of(k))
    words = "The company designs, manufactures and markets smartphones, personal computers, tablets, wearables and accessories, and sells software and services."
    assert UF.place(line, words)[0] != "software"                                                  # Apple


# ---------- a one-off carried into the full analysis ----------
def _deck(slug):
    from app.company_engine import serve
    from app.company_engine.model import build as MB
    from tests.company_engine import cdeck1a_fixtures as FX
    c = FX.companies()[slug]
    return serve.build(c["region"], c["symbol"], built_at="2026-12-16T00:00:00+00:00", inputs=FX.golden(slug), readers=MB.Readers())


def test_a_one_off_is_said_on_every_page_that_prints_the_profit():
    spec = _deck("itc").spec
    said = {s.kind: " ".join(f"{b.excluded_note or ''} {b.how_to_read or ''}" for b in s.blocks) for s in spec.sections}
    for kind in ("financials", "margins", "cash"):
        assert "Mar 2025 was far above its other years" in said[kind], kind                       # ITC: 48.5% of return on equity, with no note
    dated = next(b for s in spec.sections if s.kind == "risks" for b in s.blocks if b.id == "price_dates")
    assert "px:month_to" in dated.data_refs                                                         # the last close drawn, not the page's price date


def test_a_lender_s_other_income_is_its_business():
    spec = _deck("hdfcbank").spec
    assert not any("Other income in the" in f"{b.excluded_note or ''} {b.how_to_read or ''}" for s in spec.sections for b in s.blocks)


def test_a_check_beyond_the_tenth_that_does_not_stand_out_says_why():
    from app.company_engine.docs.sections import flags as FL
    from app.company_engine.flags import rules as RL
    f = next(f for f in _deck("itc").model.flags if f.measure is not None and f.state == "shown" and (RL.by_id().get(f.id) or {}).get("bad") == "high"
             and (RL.by_id().get(f.id) or {}).get("kind") not in ("event", "own", "positive"))
    low = f.model_copy(update={"standing": "below_p10"})
    assert not RL.stands_out(low) and FL._standing_text(low) == "Below the family's bottom tenth, which isn't the side this check tests"
    assert FL._standing_text(f.model_copy(update={"standing": "within_range"})) == "Within the family's range"


def test_a_small_ratio_beside_a_larger_one_is_no_mix_of_decimals():
    from app.theme_engine.layout import checks
    forms = {t: checks.unit_form(t) for t in ("0.03x", "<0.01x", "0.4x", "12.3x", "0.0x", "0.03x n=3", "4.1x n=3")}
    assert forms["0.03x"] == forms["<0.01x"] == "x<0.1" and forms["0.03x n=3"] != forms["4.1x n=3"] and forms["0.4x"] == forms["12.3x"] == forms["0.0x"] == "x"
