"""ov, round 28: one business filed twice is one company in every measure; a fund house is read as one; a loss on what a company holds is not spent; a
part's largest companies are ranked by what the bar beside them measures."""
from __future__ import annotations

from app.company_engine import family as F
from app.company_engine.docs import per100
from app.theme_engine.contracts import Company, CompanyFigures, FigureValue, Period
from app.theme_engine.figures import consolidation as C


def fig(v, unit="$ million"):
    return FigureValue(key="x", value=v, state="ok" if v is not None else "unavailable", unit=unit, period=Period(label="Dec 2025", end="2025-12-31"))


def _co(sym, name, rev, ebitda, net, cap):
    return Company(symbol=sym, region="US", name=name), CompanyFigures(symbol=sym, figures={"revenue": fig(rev), "ebitda": fig(ebitda, "%"), "net": fig(net, "%"),
                                                                                           **({"cap": fig(cap)} if cap else {})})


def test_a_holder_and_the_partnership_it_holds_are_one_company_in_every_measure():
    """US Restaurants: "Franchisors, sales of $64.0 bn" in the profit pool, $55.5 bn in the part's total; the partnership's margin in the medians twice."""
    rows = [_co("QSR", "Restaurant Brands International", 9434.2, 27.0, 8.1, 21000.0), _co("QSP", "Restaurant Brands International Limited Partnership", 9434.2, 27.0, 11.6, None),
            _co("MCD", "McDonald's Corporation", 26885.4, 54.0, 31.9, 210000.0), _co("REST", "Restaurant Row", 9434.0, 12.0, 3.0, 900.0)]
    comps, figs = {c.symbol: c for c, _ in rows}, {c.symbol: f for c, f in rows}
    assert C.same_accounts(set(figs), figs, comps) == {"QSP": "QSR"}
    assert C.same_accounts(set(figs), figs) == {}                       # with no names, only one set of margins says it


def test_a_fund_house_is_read_as_one_in_a_theme_of_brokers():
    """SBI Funds Management in the Capital markets theme: "a company of the exchanges and brokers family"."""
    theme = [{"theme": "Capital markets", "layer": ""}]
    got = F.pick({"region": "IN", "symbol": "SBIFUNDS", "page_facts": {"industry": ["Financial Services", "Capital Markets", "Asset Management Company"]}, "themes": theme})
    assert got.family == "asset_managers"
    # an exchange, and a broker filed as a non-bank lender's, stay what the theme says they are
    for ind in ("Exchange and Data Platform", "Other Financial Services"):
        assert F.pick({"region": "IN", "symbol": "X", "page_facts": {"industry": ["Financial Services", ind]}, "themes": theme}).family == "capital_markets"


def _lines(monkeypatch, **v):
    monkeypatch.setattr(per100, "_line", lambda m, k, y: v.get(k))
    monkeypatch.setattr(per100, "_fin", lambda m: False)


def test_a_loss_outside_the_running_costs_is_not_spent(monkeypatch):
    """Cannae Holdings: operating costs $531 m on $424 m of sales and a loss of $513 m: "it spends $221.20"."""
    _lines(monkeypatch, ebitda=-108.0, profit=-513.0)
    assert per100.lost_outside(None, "Dec 2025")
    _lines(monkeypatch, ebitda=-400.0, profit=-513.0)                    # a loss of its running costs
    assert not per100.lost_outside(None, "Dec 2025")
    _lines(monkeypatch, ebitda=180.0, profit=-240.0, dep=220.0, interest=200.0)          # and one of wear and interest: money spent
    assert not per100.lost_outside(None, "Mar 2026")
    _lines(monkeypatch, ebitda=180.0, profit=240.0)
    assert not per100.lost_outside(None, "Mar 2026")


def test_the_caption_of_a_loss_said_as_lost_is_one_the_last_check_knows():
    """"Costs and losses for every ₹100 billed": 312 of the lab's decks carried a line the check of claims did not know."""
    from app import adds_up as A
    assert all(A._HELD.search(f"{say} for every <0> billed") for say in ("Spent", "Costs and losses"))
