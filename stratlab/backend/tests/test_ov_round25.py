"""The twenty-fifth reading round (small companies, banks and lenders, insurers, Telecom, a guide and a comparison)."""
from types import SimpleNamespace as NS

from app import adds_up as A


def _spans(net, other, words):
    c = lambda t, v, r: {"text": t, "ref": r, "value": v, "kind": "amt", "state": "ok"}          # noqa: E731
    return [{"text": "Net profit of "}, c(*net, "st:profit@Mar 2026"), {"text": f" in Mar 2026 is above {words}"}] + (
        [{"text": " of "}, c(*other, "st:ebitda@Mar 2026")] if other else [])


def test_two_amounts_that_print_the_same_are_never_set_one_above_the_other(monkeypatch):
    """Eastern Treads: "that is why net profit of ₹0.1 cr is above profit before tax of ₹0.1 cr"; Amj Land: "Net profit of ₹15 cr ... is above the operating
    profit (EBITDA) of ₹15 cr"."""
    from app.company_engine.docs.sections import opening as O
    from app.company_engine.narrative import headlines as H
    for shown, want in (({"st:profit@Mar 2026": "₹15 cr", "st:ebitda@Mar 2026": "₹15 cr"}, 1), ({"st:profit@Mar 2026": "₹15 cr", "st:ebitda@Mar 2026": "₹14 cr"}, 2)):
        monkeypatch.setattr(H.R, "display", lambda m, r, shown=shown: shown[r])
        assert sum(isinstance(x, H.Ref) for x in H._above(None, "Mar 2026", "the operating profit (EBITDA)", "st:ebitda@Mar 2026")) == want
    v = {"st:pbt@Mar 2026": 0.05, "rs:effective_tax@Mar 2026": -50.0, "st:profit@Mar 2026": 0.08}
    monkeypatch.setattr(O, "usable", lambda c, r: r in v)
    monkeypatch.setattr(O, "raw", lambda c, r: v[r])
    monkeypatch.setattr(O, "cell", lambda c, r: {"text": "−50%" if "tax" in r else "₹0.1 cr", "ref": r})
    text = "".join(s["text"] for s in O._after_tax(NS(Y="Mar 2026")))
    assert text == "Tax was a credit in the year, at a stated rate of −50%: that is why net profit of ₹0.1 cr is above profit before tax."


def test_the_last_check_reads_the_shorter_sentence_and_refuses_the_longer_one():
    def said(spans, **v):
        ln = A.Line(spans)
        d = NS(v=lambda r: v.get(r.split(":")[1].split("@")[0]))
        return [w for rx, fn in A.CLAIMS for m in rx.finditer(ln.text) if (w := fn(d, ln, m))]
    ebitda = "the operating profit (EBITDA)"
    assert said(_spans(("₹15 cr", 15.4), ("₹15 cr", 15.1), ebitda), profit=15.4, ebitda=15.1)
    assert not said(_spans(("₹15 cr", 15.4), None, ebitda), profit=15.4, ebitda=15.1)
    assert said(_spans(("₹15 cr", 15.0), None, ebitda), profit=15.0, ebitda=15.1)
    assert not said(_spans(("₹16 cr", 16.0), ("₹15 cr", 15.1), ebitda), profit=16.0, ebitda=15.1)


def test_a_measure_another_familys_company_has_is_not_missing_for_any_company_counted(monkeypatch):
    """Capital markets: "Not stored for any company counted: ROE, P/E", with two companies of another family that have both."""
    from app.theme_engine.docs.sections import lens as L
    kpi = lambda i: NS(id=i)                                                                                       # noqa: E731
    monkeypatch.setattr(L.LIB, "get", lambda f: NS(name="Exchanges and brokers", kpis=[kpi("roe"), kpi("aum")]))
    monkeypatch.setattr(L.LIB, "figure_of", lambda figures, k: figures.get(k.id))
    has = NS(usable=lambda: True)
    m = NS(lens=NS(family="capital_markets"), companies={"A": NS(figures={}, decision=NS(counted=lambda: True)), "B": NS(figures={"roe": has}, decision=NS(counted=lambda: True)),
                                                         "C": NS(figures={"aum": has}, decision=NS(counted=lambda: False))})
    assert L.any_company(m, [{"id": "roe"}, {"id": "aum"}]) == "any of the theme's exchanges and brokers"
    assert L.any_company(m, [{"id": "aum"}]) == "any company counted"
