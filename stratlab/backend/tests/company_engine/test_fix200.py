"""fix200: a company page's title states its own chart's figures (the MSFT cash page said the five years added up, 131.0%, over a chart
whose latest point read 136.8%), and W7 holds a title to its chart."""
from __future__ import annotations

import copy

from app.company_engine import serve
from app.company_engine.gates import reading as R
from app.company_engine.model import build as MB
from app.theme_engine.contracts import to_json
from tests.company_engine import cdeck1a_fixtures as FX
from tests.company_engine.test_sweep198 import BUILT_AT


def _built(slug):
    inp = FX.golden(slug)
    return serve.build(inp["region"], inp["symbol"], built_at=BUILT_AT, inputs=inp, readers=MB.Readers())


def test_the_cash_title_states_the_charts_latest_and_first_points():
    for slug in ("msft", "tcs"):
        b = _built(slug)
        js = to_json(b.spec)
        cash = next(s for s in js["sections"] if s["id"] == "cash")
        pts = next(bl for bl in cash["blocks"] if bl["id"] == "cfo_to_profit")["meta"]["points"]
        refs = [sp["ref"] for sp in cash["headline_spans"] if sp.get("ref")]
        assert refs == [pts[-1]["cell"]["ref"], pts[0]["cell"]["ref"]], (slug, cash["headline"])
        assert pts[-1]["cell"]["text"] in cash["headline"] and "over five years" not in cash["headline"]
        assert R.w7(js, b.model) == []
        if slug == "msft":
            assert cash["headline"] == "Cash from operations was 136.8% of net profit in Jun 2026, from 122.4% in Jun 2022"


def test_w7_finds_a_title_whose_figure_its_chart_does_not_draw_and_holds_the_grade():
    b = _built("msft")
    js = copy.deepcopy(to_json(b.spec))
    cash = next(s for s in js["sections"] if s["id"] == "cash")
    # the title as it was: the five years added up
    cash["headline_spans"] = [{"text": "Cash from operations was "}, {"text": "131.0%", "ref": "co:MSFT:cfo_to_profit_5y", "value": 131.0241,
                                                                       "kind": "pct", "state": "ok"},
                              {"text": " of net profit over five years"}]
    got = R.w7(js, b.model)
    assert [f.code for f in got] == ["W7"] and "cfo_to_profit" in got[0].message and got[0].severity == "P1"
    assert "W7" in R.READER_CODES
    # a peer's or a median's figure is never the company's own measure
    assert R._own_measure("co:peers:roce", "MSFT") is None and R._own_measure("rs:roce@Jun 2026", "MSFT") == "roce"
    assert R._own_measure("co:MSFT:sales_cagr_5y", "MSFT") == "sales_cagr"


def test_every_golden_company_deck_passes_w7():
    for slug in FX.slugs():
        b = _built(slug)
        assert R.w7(to_json(b.spec), b.model) == [], slug
