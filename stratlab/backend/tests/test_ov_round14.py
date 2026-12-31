"""ov r1, round 14: the engine's decks read as pictures (Indian Pharma, US Space, MeiraGTx, GrowHub, GMR Power & Urban Infra, three US railroads, ...); a rule each."""
import json
from types import SimpleNamespace as NS

import pytest


def test_the_line_of_a_margin_together_counts_who_the_table_counts():
    from app.theme_engine.model import build as B
    fig = lambda ok: NS(usable=lambda: ok)          # noqa: E731
    figs = {"A": NS(figures={"ebitda": fig(True)}, history={"ebitda": [1]}), "N": NS(figures={"ebitda": fig(False)}, history={"ebitda": [-218]}),
            "O": NS(figures={}, history={"ebitda": [3]})}
    assert B._own_margins(figs, ["A", "N", "O", "gone"], "ebitda") == {"A": [1], "O": [3]}


@pytest.mark.parametrize("sentence,before,name,theirs", [
    ("GMR Group is an Indian multinational conglomerate headquartered in New Delhi.", "GMR Power develops power projects.", "GMR Power & Urban Infra Ltd", True),
    ("The group was founded in 1978.", "GMR Power is part of GMR Group. ", "GMR Power & Urban Infra Ltd", True),
    ("The group was founded in 1978.", "Acme makes pumps. ", "Acme Ltd", False),
    ("Vodafone Group is a telecom operator.", "It is large. ", "Vodafone Group Plc", False),
    ("Acme makes pumps for the Tata Group.", "Acme is a maker. ", "Acme Ltd", False)])
def test_a_sentence_on_the_group_is_not_of_the_company(sentence, before, name, theirs):
    from app.theme_engine.narrative import blurbs as B
    assert B.of_its_group(sentence, before, name) is theirs


@pytest.mark.parametrize("line,out", [
    ("is trusted by many government and commercial organizations around the world", True),
    ("is trusted by banks, and develops software for payments", False)])
def test_a_line_on_who_trusts_it_is_no_business(line, out):
    from app.theme_engine.narrative import blurbs as B
    assert bool(B._NOT_BUSINESS.search(line)) is out


def test_a_space_follows_a_comma():
    from app.theme_engine.narrative import blurbs as B
    assert "2000, Tejas" in B.tidy("Incorporated in 2000,Tejas Networks Ltd designs products.")
    assert "1,00,000" in B.tidy("Acme sells 1,00,000 pumps.")


def test_the_bars_of_peers_alone_take_what_most_of_them_have():
    from app.company_engine.docs.sections.market import _barred
    has = {"roce": ["A", "B", "C"], "ebitda_margin": ["A", "B", "C", "D", "E", "F"], "pe": ["A", "B"]}
    assert _barred(["roce", "ebitda_margin", "pe"], has, "ME") == ["ebitda_margin", "roce", "pe"]
    assert _barred(["roce", "ebitda_margin", "pe"], {**has, "roce": ["ME", "B", "C"]}, "ME")[0] == "roce"


def test_bars_of_its_peers_alone_wear_none_of_the_companys_colour():
    from app.theme_engine.viz import bars
    fills = lambda items: [i.role for i in bars.share_bars(items, w=6, h=3, keep_order=True).items if type(i).__name__ == "Rect"]          # noqa: E731
    peers = [{"name": n, "value": v, "own": False} for n, v in (("Alpha", 9.0), ("Beta", 5.0), ("Gamma", 2.0))]
    a, b = fills(peers), fills([{**peers[0], "own": True}, *peers[1:]])
    assert len(set(a)) == 1 and b[0] != b[1] == a[0], (a, b)


def test_a_peers_loss_is_bounded_as_the_companys_own(monkeypatch):
    from app.company_engine.model import peers as P
    from app.theme_engine.figures import company as FC
    from app.theme_engine.contracts import FigureValue
    src = {"kind": "page", "ref": "US:X"}
    for v, state in ((-155.0, "ok"), (-240.0, "not_meaningful"), (150.0, "not_meaningful"), (-40.0, "ok")):
        f = FigureValue(key="net", value=v, unit="%", state="ok" if abs(v) <= 100 else "not_meaningful", source=src)
        monkeypatch.setattr(FC, "company_figures", lambda *a, _f=f, **k: NS(figures={"net": _f}))
        got = P._member("X", "X Bio", "US", {"industry": ["Biotechnology"], "name": "X Bio"}).figures["net_margin"]
        assert got.state == state, (v, got.state)


def test_what_not_meaningful_means_is_the_rule_that_makes_it():
    from app.company_engine.model import ratios as R
    from app.company_engine.docs import deck
    from tests.company_engine.compare_fixtures import golden
    d = json.dumps(deck.build(golden("voltas"), audience="pro").model_dump(mode="json"), ensure_ascii=False)
    assert R.LOSS_MAX == 200 and "a loss of more than twice the sales" in d and "a loss above the sales" not in d


def test_a_part_too_small_for_a_share_says_so_and_losses_are_out_of_the_shares():
    from app.theme_engine.viz import bold
    txt = lambda sc: " ".join(" ".join(getattr(i, "lines", [])) for i in sc.items)          # noqa: E731
    c = lambda v, s: {"value": v, "text": s}          # noqa: E731
    g = lambda n, s, v: {"name": n, "share": s, "items": [{"name": n + " Co", "value": v, "display": f"${v} bn"}]}          # noqa: E731
    sc = bold.value_map([g("Makers", "98.7%", 900.0), g("Imagery", "1.2%", 11.0), g("Components", "0.0%", 0.05), g("Unknown", "", 0.04)], w=12, h=5)
    assert "Components under 0.1%" in txt(sc) and "Unknown under" not in txt(sc), txt(sc)
    p = lambda n, s, m, e, sh=None: {"name": n, "sales": c(s, str(s)), "margin": c(m, f"{m}%"), "profit": c(e, str(e)), **({"share": sh} if sh else {})}          # noqa: E731
    sc = bold.profit_pool([p("A", 100, 10, 10, "60.0%"), p("B", 80, 8, 6.6, "40.0%"), p("C", 5, -20, -1)], w=12, h=5)
    assert "Each share is of the parts drawn." in txt(sc)


def test_a_heading_on_the_parent_run_into_the_text_ends_it():
    from app.theme_engine.narrative import blurbs as B
    t = ("Nila Spaces Ltd does development of real estate comprising of residential and commercial projects Parent Organisation NSL is a part of Ahmedabad-based "
         "Sambhaav Group , which is in the construction and development business")
    got = B.lines_of(t, "Nila Spaces Ltd", None, 240)
    assert got and got[0].rstrip(".").endswith("commercial projects"), got
    assert B.unheaded("It is a unit of the Parent Company Acme is listed.") == "It is a unit of the Parent Company Acme is listed."
