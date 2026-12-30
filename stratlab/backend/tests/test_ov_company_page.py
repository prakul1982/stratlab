"""ov252: what reading the finished company decks and comparisons as pictures found, each a rule with its test: accounts in yuan printed as dollars, a peer's bar in
the company's colour, a reason of another multiple, costs said to be part of smaller sales, "from −64.1% to −64.1%", a tax rate on a loss."""
import functools
import re

import pytest

from app.company_engine.compare import doc as CD, refs as CR
from app.company_engine.docs import deck, refs as R
from app.company_engine.docs.sections import closing, market
from app.company_engine.figures.long import accounts_in
from app.company_engine.gates import run
from app.company_engine.model import ratios
from app.company_engine.narrative import headlines as H
from app.theme_engine.contracts import to_json
from app.theme_engine.docs import fmt
from app.theme_engine.gates import money
from app.theme_engine.narrative.text import short_name
from app.theme_engine.viz import base
from tests.company_engine import compare_fixtures as CF
from tests.company_engine import fake_company as F


def _in(m, cur: str):
    return m.model_copy(update={"header": m.header.model_copy(update={"unit": f"{cur} million", "currency": cur})})


@functools.lru_cache(maxsize=None)
def _yuan():
    m = _in(CF.model("msft"), "CNY")
    return m, to_json(deck.build(m))


def _cells(x, out):
    if isinstance(x, dict):
        if isinstance(x.get("text"), str) and x.get("ref"):
            out.append((x["ref"], x["text"]))
        for v in x.values():
            _cells(v, out)
    elif isinstance(x, list):
        for v in x:
            _cells(v, out)
    return out


# ---------- the money the accounts are in ----------
def test_the_currency_of_the_accounts_is_the_one_their_unit_names():
    assert accounts_in("CNY million", "US", "USD") == "CNY"             # a stored page's `currency` is what its share trades in
    assert accounts_in("$ million", "US", "USD") == "USD"
    assert accounts_in("₹ crore", "IN", None) == "INR"
    assert accounts_in(None, "US") == "USD"
    assert [fmt.other_money(u) for u in ("CNY million", "CAD million", "$ million", "₹ crore", "USD million", None)] == ["CNY", "CAD", "", "", "", ""]
    assert fmt.amount(112600.0, "CNY million") == "CNY 112.6 bn"


def test_a_filer_in_another_currency_has_its_accounts_in_it_and_its_market_value_in_dollars():
    m, spec = _yuan()
    got = _cells(spec, [])
    accounts = [t for r, t in got if r.startswith(("st:sales@", "st:profit@", "per100:"))]
    assert accounts and not [t for t in accounts if "$" in t] and any("CNY" in t for t in accounts)
    assert {t[0] for r, t in got if r == f"co:{m.header.symbol}:cap"} == {"$"}
    assert not [f for f in run.docs(m, spec, laid=False).findings if f.code == "N10"]


def test_a_dollar_sign_on_an_amount_filed_in_another_currency_is_held_back():
    _m, spec = _yuan()
    bad = {"sections": [{"id": "size", "blocks": [{"id": "b", "cells": [{"text": "$112.6 bn", "ref": "st:sales@Dec 2025"}, {"text": "$70.7 bn", "ref": "co:X:cap"}]}]}]}
    got = money.check(bad, "US", "company_deck", "CNY million")
    assert [(f.code, f.severity) for f in got] == [("N10", "P0")] and "$112.6 bn" in got[0].message
    assert money.check(bad, "US", "company_deck", "$ million") == []


def test_an_axis_of_another_currency_says_it():
    assert base.money_unit([{"value": 112600.0, "display": "CNY 112.6 bn"}, {"value": 90000.0, "display": "CNY 90.0 bn"}]) == "CNY million"
    assert base.is_money("CNY million") and base.is_money("$ million") and not base.is_money("%")


def test_companies_that_file_in_different_currencies_are_not_set_on_one_scale():
    a, b = CF.model("msft"), _in(CF.model("USCO"), "CNY")
    cs = CR.CompareSet({m.header.symbol: m for m in (a, b)}, [a.header.symbol, b.header.symbol])
    spec = to_json(CD.build(cs))
    blocks = {x["id"]: x for s in spec["sections"] for x in s["blocks"]}
    assert not {"sales_years", "profit_years", "sales_latest", "net_worth_now", "net_worth", "fcf_years"} & set(blocks)
    row = {r["key"]: r["cells"] for r in blocks["growth"]["rows"]}                       # each in its own money, side by side in words
    assert row[a.header.symbol]["sales"]["text"].startswith("$") and row[b.header.symbol]["sales"]["text"].startswith("CNY ")
    assert "different currencies" in str(blocks["not_compared"])
    # one currency: compared as before
    same = {x["id"] for s in to_json(CD.build(CF.compare_set(*CF.US_PAIR)))["sections"] for x in s["blocks"]}
    assert "sales_years" in same and "sales" not in {c["id"] for s in to_json(CD.build(CF.compare_set(*CF.US_PAIR)))["sections"]
                                                     for x in s["blocks"] if x["id"] == "growth" for c in x["columns"]}


# ---------- words that fit the figures ----------
def test_costs_above_the_sales_are_not_said_to_be_part_of_them(monkeypatch):
    m = F.cement()
    y = m.statements.years[-1].label
    said = H.joined(H.business(m, m.header.symbol, y))
    assert said.startswith("Operating costs took ") and " of the " in said
    was = R.value
    monkeypatch.setattr(R, "value", lambda mm, rid: 2 * was(mm, f"st:sales@{y}") if rid == f"st:expenses@{y}" else was(mm, rid))
    said = H.joined(H.business(m, m.header.symbol, y))
    assert said.startswith("Operating costs were ") and ", more than the " in said and " took " not in said


def test_a_figure_that_prints_as_it_did_is_said_to_be_the_same():
    m = F.cement()
    a, b = m.statements.years[-2].label, m.statements.years[-1].label
    one = H.first(m, ["Sales were ", H.Ref(f"st:sales@{b}"), " in ", b, ", from ", H.Ref(f"st:sales@{b}"), " in ", a])
    assert H.joined(one).endswith(f" in {b}, the same as in {a}")
    two = H.first(m, ["Sales were ", H.Ref(f"st:sales@{b}"), " in ", b, ", from ", H.Ref(f"st:sales@{a}"), " in ", a])
    assert ", from " in H.joined(two)


def test_tax_on_a_loss_is_no_rate_of_a_profit():
    m = F.cement()
    i = len(m.statements.years) - 1
    assert "effective_tax" in ratios.compute(m.statements).series
    lines = dict(m.statements.lines)
    for k, v in (("pbt", -1960.0), ("tax_pct", 22.0)):
        vals = list(lines[k])
        vals[i] = vals[i].model_copy(update={"value": v, "state": "ok"})
        lines[k] = vals
    got = ratios.compute(m.statements.model_copy(update={"lines": lines})).series["effective_tax"][i]
    assert got.value is None and got.state == "not_meaningful"


def test_each_multiple_has_its_own_reason_for_a_peer_without_it():
    assert "earnings" in market.SHORT_WHY["pe"] and "net worth" in market.SHORT_WHY["pb"] and "earnings" not in market.SHORT_WHY["pb"]


def test_a_multiple_no_peer_has_is_said_in_plain_grammar():
    from app.company_engine.docs.sections.base import Ctx
    m = F.cement()
    m = m.model_copy(update={"peers": m.peers.model_copy(update={"aggregates": {}, "members": []})})
    assert " peers has an EV/EBITDA (an operating loss" in market._short_of(Ctx(m), "ev_ebitda", [], 7)
    assert " peers has a P/B (a net worth" in market._short_of(Ctx(m), "pb", [], 7)


def test_a_company_whose_part_is_not_stored_is_named_by_its_theme_alone():
    assert closing._said("theme 'Affordable housing finance', layer ''") == " (“Affordable housing finance”)"
    assert closing._said("theme 'Insurance', layer 'Life insurance underwriters'") == " (“Insurance”, its part “Life insurance underwriters”)"


@pytest.mark.parametrize("name,short", [("CEAT Ltd", "CEAT"), ("IFCI Ltd", "IFCI"), ("Voltas Ltd", "Voltas")])
def test_initials_filed_in_capitals_stay_in_capitals(name, short):
    assert short_name(name) == short


def test_a_non_bank_lender_is_no_bank():
    from app.theme_engine.lens import library as L
    for words in ("Non-bank lenders", "Non bank lenders", "Non-banking finance companies"):
        assert L.theme_family(words)[0] == "nbfc" and L.named_family(words)[0] == "nbfc", words
        # a company of such a theme whose part is not stored has the theme's name alone to go by
        assert not L.says(L.load()["banks"].theme, words), words
    assert L.theme_family("Private banks")[0] == "banks" == L.theme_family("Regional banking")[0]


def test_a_reader_is_never_given_why_no_build_passes():
    from app.intel import theme_routes as T
    out = T.for_page({"theme": "X", "engine_not_ready": {"codes": ["F10"]}, "engine_fallback": "not_ready"})
    assert "engine_not_ready" not in out and out["engine_fallback"] == "not_ready"


def test_the_company_s_own_bar_is_the_marked_one():
    from app.theme_engine.viz import bars

    def drawn(own):
        items = [{"name": n, "value": v, "display": str(v), **({"own": True} if n == own else {})} for n, v in (("Aco", 9.0), ("Bco", 5.0), ("Cco", 1.0))]
        return repr(bars.share_bars(items, w=6, h=3))
    # the largest is marked when nobody is the page's own; the company's bar when it is
    assert drawn("") == drawn("Aco") != drawn("Bco") != drawn("Cco")


def test_the_workbook_of_a_filer_in_another_currency_says_which_money_each_figure_is_in():
    import io

    import openpyxl
    from app.company_engine.docs import workbook as W
    m, _spec = _yuan()
    book = openpyxl.load_workbook(io.BytesIO(W.to_bytes(m, "")))
    v = {str(r[0].value): r[2].value for r in book["Valuation"].iter_rows(max_col=3) if r[0].value}
    assert (v["Last close"], v["Market value"]) == ("$", "$ million")
    assert v.get("Earnings a share", "CNY") == "CNY" and v.get("Borrowings", "CNY million") == "CNY million"
    # its price in dollars is never set against accounts in yuan: the models ask for both in the accounts' money
    said = [str(c.value) for ws in book for row in ws.iter_rows() for c in row if isinstance(c.value, str) and not c.value.startswith("=")]
    assert "Today's price (CNY)" in said and not [t for t in said if "Today's price ($)" in t]
    dcf = book["DCF (full)"]
    at = next(r[0].row for r in dcf.iter_rows(max_col=1) if str(r[0].value).startswith("Today's price"))
    assert dcf.cell(at, 2).value in (None, "")


def test_a_loss_of_more_than_twice_the_sales_is_no_margin():
    m = F.cement()
    i = len(m.statements.years) - 1
    was = ratios.compute(m.statements).series
    assert was["ebitda_margin"][i].state == "ok"
    lines = dict(m.statements.lines)
    for k in ("ebitda", "profit"):
        vals = list(lines[k])
        vals[i] = vals[i].model_copy(update={"value": -55.0 * lines["sales"][i].value, "state": "ok"})
        lines[k] = vals
    got = ratios.compute(m.statements.model_copy(update={"lines": lines})).series
    for k in ("ebitda_margin", "net_margin"):
        assert got[k][i].state == "not_meaningful" and got[k][i].value is None, k


def test_a_line_on_the_company_s_law_or_offices_is_not_what_it_does():
    from app.theme_engine.narrative.blurbs import not_business
    assert not_business("We are a sociedade anônima organized under the laws of Brazil.", "Bank Bradesco")
    assert not not_business("Bank Bradesco takes deposits and lends to people and companies in Brazil.", "Bank Bradesco")
    assert not not_business("It earns mainly from interest on loans.", "Bank Bradesco")


def test_a_small_currency_s_rate_is_read_the_way_round_that_has_all_its_figures():
    import pytest
    from app import pricing
    from app.intel import theme_data as D
    quotes = {"EURUSD=X": 1.0677, "CLPUSD=X": 0.001, "USDCLP=X": 929.4, "COPUSD=X": 0.0003, "JPYUSD=X": 0.0062, "USDKRW=X": 1451.2}

    def quote(pair):
        if pair not in quotes:
            raise OSError("no such pair")
        return quotes[pair]
    assert pricing.usd_per("EUR", quote) == 1.0677
    assert abs(pricing.usd_per("CLP", quote) * 929.4 - 1) < 1e-9 and abs(pricing.usd_per("KRW", quote) * 1451.2 - 1) < 1e-9
    assert pricing.usd_per("COP", quote) is None               # only the coarse quote: no rate, never one off by a fifth
    assert pricing.usd_per("JPY", quote) == 0.0062
    with pytest.raises(OSError):
        pricing.usd_per("ARS", quote)
    # a page stored before the rule, with the cut rate: the theme doesn't convert with it
    page = {"unit": "CLP million", "report_currency": "CLP", "fx": {"rate": 0.001, "at": "2026-12-22"}}
    assert D.report_fx(page, "US")[1] is None
    assert D.report_fx({**page, "fx": {"rate": 1 / 929.4, "at": "2026-12-22"}}, "US")[1] == 1 / 929.4


def test_a_price_to_book_that_would_print_as_nil_is_held():
    from app.intel import theme_data as D
    base = {"years": [], "revenue": 1.1, "cap": 2.4, "profit": -66.8}
    assert D.validate_row({**base, "pb": 0.0}, {}, None)["pb"] is None
    assert D.validate_row({**base, "pb": 0.1}, {}, None)["pb"] == 0.1


def test_the_peers_page_has_a_finding_with_no_close_stored():
    m = F.cement()
    m = m.model_copy(update={"header": m.header.model_copy(update={"prices_as_of": None}), "peers": m.peers.model_copy(update={"enough": True})})
    said = lambda spans: "".join(str(s.get("text") or s.get("name") or "") for s in spans)      # noqa: E731
    # the table's own page, behind the circles
    sec = next(s for s in to_json(deck.build(m))["sections"] if s["id"] == "peers")
    behind = said(next(b for b in sec["blocks"] if b["id"] == "peer_table")["meta"]["headline_spans"])
    assert behind.startswith("Its ") and "against a peer median of" in behind
    # none of its own: the peers' median
    own = m.model_copy(update={"valuation": type(m.valuation)(), "ratios": type(m.ratios)()})
    assert said(H.peers(own, own.header.symbol, "pe", "earnings", [("roe", "ROE")])).startswith(("Its ROE was", "The median ROE of its peers was"))


def test_a_page_left_out_says_once_that_nothing_is_stored():
    m = CF.golden("maruti")
    m = m.model_copy(update={"quarters": []})
    sec = next(s for s in to_json(deck.build(m))["sections"] if s["id"] == "method")
    rows = next(b for b in sec["blocks"] if b["id"] == "gaps")["rows"]
    words = [str(r["cells"]["what"].get("text")) for r in rows]
    left = [w for w in words if w.startswith("Not drawn: ")]
    assert left and not any(w.endswith((": not read yet.", ": its source could not be read.")) for w in left)


def test_a_heading_run_into_a_company_s_text_is_not_printed():
    from app.theme_engine.narrative.blurbs import unheaded
    assert unheaded("Dhunseri operates as an investment company Business Overview: Dhunseri is an NBFC.") == "Dhunseri operates as an investment company. Dhunseri is an NBFC."
    assert unheaded("It makes tubes. Business Overview : It sells them.") == "It makes tubes. It sells them."
    assert unheaded("It gives a business overview to its clients.") == "It gives a business overview to its clients."


def test_a_peer_that_prints_the_same_multiple_is_priced_neither_higher_nor_lower():
    m = F.cement()
    sym, own = m.header.symbol, R.value(m, f"co:{m.header.symbol}:pe")
    peers = [p.symbol for p in m.peers.members]

    def at(values):
        mem = [p.model_copy(update={"figures": {**p.figures, "pe": p.figures["roe"].model_copy(update={"key": "pe", "unit": "x", "value": v, "state": "ok"})}})
               for p, v in zip(m.peers.members, values)]
        got = m.model_copy(update={"peers": m.peers.model_copy(update={"members": mem})})
        return "".join(str(s.get("text") or s.get("name") or "") for s in H.peers_drawn(got, sym, "roe", "pe", peers))
    assert "every peer is priced higher" in at([own + 5] * len(peers))
    assert "no peer is priced lower" in at([own, *[own + 5] * (len(peers) - 1)])
    assert "no peer is priced higher" in at([own, *[own - 5] * (len(peers) - 1)])


def test_a_page_s_mark_up_in_a_company_s_text_is_not_printed():
    from app.theme_engine.narrative import blurbs as B
    raw = "{# https://www.suranasolar.com: 'Incorporated in 2006, Surana Solar Ltd makes solar cells'"
    assert B.not_business(raw, "Surana Solar") and B.weak(raw, "Surana Solar")
    assert not B.not_business("Surana Solar makes solar cells.", "Surana Solar")


def test_a_peer_s_margin_beyond_its_sales_is_not_printed():
    from app.company_engine.model import peers as P
    facts = {"name": "Camp4", "region": "US", "symbol": "CAMP", "currency": "USD", "unit": "$ million", "industry": ["Manufacturing", "Pharmaceutical Preparations"],
             "years": [{"year": "Dec 2025", "sales": 3.5, "profit": -80.4, "opm": None}], "net_margin": -2297.1, "market_cap": 259.0, "price": 5.0,
             "price_at": "2026-12-24", "built_at": "2026-12-24", "quarters": [], "growth": {}}
    got = P._member("CAMP", "Camp4", "US", facts).figures["net_margin"]
    assert got.value is None and not got.usable()


def test_a_company_with_no_price_figure_has_a_cover_of_its_filed_ones():
    from app.company_engine.model import ratios as R
    m = F.cement()
    st = F.statements(1)
    st = st.model_copy(update={"lines": {k: v for k, v in st.lines.items() if k in ("sales", "profit")}})
    bare = m.model_copy(update={"valuation": type(m.valuation)(), "statements": st, "ratios": R.compute(st)})
    cover = next((s for s in to_json(deck.build(bare))["sections"] if s["id"] == "cover"), None)
    assert cover, "no cover, so no deck"
    tiles = next(b for b in cover["blocks"] if b["id"] == "cover_tiles")
    assert [x["label"] for x in (tiles.get("meta") or tiles)["tiles"]] == ["Sales", "Net profit", "Net margin"]


def test_a_bank_in_a_theme_of_other_lenders_is_still_a_bank():
    from app.company_engine import family
    of = lambda ind, theme: family.pick({"region": "IN", "symbol": "X", "page_facts": {"industry": ind}, "themes": [{"theme": theme, "layer": "NBFCs"}]}).family  # noqa: E731
    assert family.industry_path({"page_facts": {"industry": ["Banks", "Private Sector Bank"]}})
    assert of(["Banks", "Private Sector Bank"], "Non-bank lenders") == "banks"
    assert of(["Insurance", "Life Insurance"], "Non-bank lenders") == "insurance"
    assert of(["Finance", "Non Banking Financial Company (NBFC)"], "Non-bank lenders") == "nbfc"


def test_cash_of_more_than_ten_times_the_profit_is_no_share_of_it():
    from app.company_engine.model import ratios as R
    st = F.statements(3)
    years = [y.label for y in st.years]
    st = st.model_copy(update={"lines": {**st.lines, "cfo": F.line("cfo", [120.0, 1200.0, -500.0], years=years), "profit": F.line("profit", [100.0, 100.0, 10.0], years=years)}})
    got = {v.period.label: v for v in R.compute(st).series["cfo_to_profit"]}
    assert [got[y].state for y in years] == ["ok", "not_meaningful", "not_meaningful"] and got[years[0]].value == 120.0


def test_a_small_word_typed_twice_is_printed_once_and_a_trailing_heading_goes():
    from app.theme_engine.narrative import blurbs as B
    said = "Consolidated Construction Limited is is an integrated turnkey construction company."
    assert "is an integrated" in B.unheaded(said) and "is is" not in B.unheaded(said)
    assert B.undoubled("engaged in In Vitro Fertilization") == "engaged in In Vitro Fertilization"
    line = B.from_words("GTL Infrastructure Ltd provides telecom towers to to the mobile networks of India.", "GTL Infrastructure Ltd")
    assert line and "to the mobile" in line and "to to" not in line
    # the theme's own rule (tel182) stands beside the company page's: a heading at the end of a description with no full stop is cut
    gtl = B.from_words("GTL Infrastructure Ltd provides passive telecom infrastructure sharing and energy management solutions Business", "GTL Infrastructure Ltd")
    assert gtl and "Business" not in gtl


def test_a_heading_or_a_list_run_into_a_company_s_text_is_not_printed():
    from app.theme_engine.narrative.blurbs import unheaded
    said = {
        "X gives pathology and Radiology Services Business Overview: a) X provides tests b) X sells kits": "X gives pathology and Radiology Services.",
        "X offers clinical research solutions Services Offered: a) Trials: Patient care": "X offers clinical research solutions.",
        "X makes tiles. X is in the business of: a) Tiles b) Glass": "X makes tiles.",
        "X serves health care organizations Business. The company is a partner.": "X serves health care organizations. The company is a partner.",
        "X makes tiles. Business. X Granito is a tile company.": "X makes tiles. X Granito is a tile company.",
        "X dyes fancy Yarns Business Overview: : X is a dyer.": "X dyes fancy Yarns. X is a dyer.",
        "X makes pipes. Business Profile & Market Position: X is a pipe maker.": "X makes pipes. X is a pipe maker.",
        "X gives energy management solutions Business": "X gives energy management solutions",
        # and what is no heading stays
        "X is in the Chemical Business. The company sells acids.": "X is in the Chemical Business. The company sells acids.",
        "X is a Non-Banking Financial Company.": "X is a Non-Banking Financial Company.",
        "X is a next generation IT solutions & services Company. It has offices.": "X is a next generation IT solutions & services Company. It has offices.",
        "X runs FMCG, Paperboards and Agri Business.": "X runs FMCG, Paperboards and Agri Business."}
    assert {t: unheaded(t) for t in said} == said


def test_a_business_page_with_no_margin_to_state_says_the_two_amounts():
    from app.company_engine.model import ratios as R
    from app.company_engine.narrative import headlines as H
    m = F.cement()
    # (changed on purpose, ov r1: a profit above the whole year's sales is said to be above them, not "on" them; both amounts still stand in the title)
    for profit, says, on in ((168.0, "Net profit of", "above the year's sales of"), (12.0, "Net profit was", "on sales of"), (-400.0, "The net loss was", "on sales of")):
        st = F.statements(1)
        Y = st.years[0].label
        st = st.model_copy(update={"lines": {"sales": F.line("sales", [42.0], years=[Y]), "profit": F.line("profit", [profit], years=[Y])}})
        got = H.business(m.model_copy(update={"statements": st, "ratios": R.compute(st)}), m.header.symbol, Y)
        assert got and str(got).count(says) == 1 and on in str(got)


def test_other_income_of_more_than_ten_times_the_profit_is_no_share_of_it_in_the_deck_and_the_workbook():
    from app import xlsx_book as X
    from app.company_engine.docs import workbook as W
    from app.company_engine.model import ratios as R
    st = F.statements(3)
    years = [y.label for y in st.years]
    st = st.model_copy(update={"lines": {**st.lines, "other_income": F.line("other_income", [30.0, 230.0, -900.0], years=years), "pbt": F.line("pbt", [100.0, 20.0, 10.0], years=years)}})
    got = {v.period.label: v for v in R.compute(st).series["other_income_share_of_pbt"]}
    assert [got[y].state for y in years] == ["ok", "not_meaningful", "not_meaningful"] and got[years[0]].value == 30.0
    book = X.Book()
    sh = book.sheet("a")
    for i, (a, b) in enumerate(((30.0, 100.0), (230.0, 20.0), (-900.0, 10.0), (5.0, 0.0))):
        sh.set(i + 1, 1, a)
        sh.set(i + 1, 2, b)
    ev = X.Evaluator(book)
    at = lambda i, *lim: ev.ev(X.parse(W._div_f(f"A{i}", f"B{i}", *lim)), "a")          # noqa: E731
    ten = (-R.TIMES_PROFIT, R.TIMES_PROFIT)
    assert [at(i, *ten) for i in (1, 2, 3, 4)] == [0.3, "n.m.", "n.m.", "n.m."] and at(2) == 11.5
    assert at(3, -R.LOSS_MAX) == "n.m." and at(1, -R.LOSS_MAX, R.MARGIN_MAX) == 0.3


def test_the_line_on_ai_says_ai_wrote_a_description_only_where_one_is_printed():
    from app.company_engine.contracts import AiText, Business, Quoted
    from app.company_engine.docs.sections import base
    m = F.cement()
    of = lambda **kw: base.ai_use(m.model_copy(update={"business": Business(**kw)}))          # noqa: E731
    assert of(summary=AiText(text="It makes cement and sells it to builders.")).startswith(base.AI_USE)
    assert of().startswith(base.AI_NONE) and "wrote the description" not in of()
    assert of(risks_named=[Quoted(text="Fuel prices")]).startswith(base.AI_READ)
    # one with a figure in it is not printed, so nothing says that it was written
    assert of(summary=AiText(text="It earned 40% more in 2025.")).startswith(base.AI_NONE)
