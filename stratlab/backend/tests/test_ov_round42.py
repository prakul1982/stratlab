"""ov r1, round 42 (31 Dec 2026): the Non-bank lenders deck and a comparison of three chip makers: a "highest of the six largest" that left larger companies
out, a title of a figure its page does not hold, days of stock not stored for lenders, a large box with no name, and two words of a comparison."""
from __future__ import annotations

import json

from app.company_engine.compare import doc, refs as R
from app.theme_engine.docs import refs
from app.theme_engine.docs.sections import depth, lens
from app.theme_engine.docs.sections.base import Ctx
from app.theme_engine.narrative import headlines as H
from app.theme_engine.viz import bold
from tests.company_engine import compare_fixtures as CF
from tests.theme_engine import r2b_fixtures as FX


def _said(spans) -> str:
    return "".join(s["text"] for s in spans or [])


def test_the_highest_of_the_largest_says_it_is_of_those_with_the_figure():
    secs = [s for slug in ("private-banks", "us-software") for s in depth.family_kpis(Ctx(FX.golden(slug)[0], "analysis")) or []]
    of = [_said(s.headline_spans) for s in secs if "largest" in _said(s.headline_spans)]
    assert of and all(" largest by revenue with a figure for it, " in t for t in of), of


def test_a_page_of_the_return_on_assets_is_not_titled_by_a_net_margin(monkeypatch):
    m = FX.golden("private-banks")[0]
    monkeypatch.setattr(H, "chart_margin", lambda model: "roa")
    real = refs.usable
    # the theme's own median is of too few companies; one part has its own
    monkeypatch.setattr(refs, "usable", lambda model, ref: ref != "theme:roa:median" and real(model, ref))
    t = _said(H.for_section("economics", m))
    assert "return on assets" in t and "net margin" not in t


def test_lenders_have_no_working_capital_days_to_miss():
    def say(slug):
        return json.dumps([b.model_dump() for sec in lens.sector_lens(Ctx(FX.golden(slug)[0], "analysis")) or [] for b in sec.blocks], default=str)
    lenders = [say(x) for x in ("private-banks", "nbfcs")]
    assert all(len(t) > 200 and "Working-capital days" not in t for t in lenders)
    assert "Working-capital days are not stored yet" in say("cement")


def _map(names, h=4.2):
    items = [{"name": n, "value": v, "display": f"₹{v:,.0f} cr"} for n, v in names]
    groups = [{"name": "Lenders", "share": "80%", "items": items}, {"name": "Others", "share": "20%", "items": [{"name": "Tiny", "value": 300.0, "display": "₹300 cr"}]}]
    sc = bold.value_map(groups, w=6.0, h=h)
    return {i.role: [" ".join(x.lines) for x in sc.items if x.role == i.role and getattr(x, "lines", None)] for i in sc.items}


def test_a_large_box_with_no_room_for_a_long_word_is_named_under_the_map():
    long = "Pneumonoultramicroscopicsilico Finance"
    small = [(f"Co {k}", 60.0) for k in range(4)]
    got = _map([("Alpha", 700.0), (long, 260.0), ("Beta", 120.0), *small])
    assert not any("Pneumono" in t for t in got["named"])
    assert "Too narrow for its name: Pneumonoultramicroscopicsilico Finance ₹260 cr." in " ".join(got["note"])
    # a box as small as the smallest is only counted, as before
    got = _map([("Alpha", 700.0), ("Gamma", 260.0), ("Beta", 120.0), *small, (long, 9.0)])
    assert "Too narrow" not in " ".join(got.get("note", []))


def _cmp(*keys):
    return doc.Cmp(CF.compare_set(*keys))


def test_the_bars_say_a_growth_rate_runs_to_each_ones_latest_year(monkeypatch):
    cmp = _cmp(*CF.PAIR)
    sub = lambda: doc.face(cmp).blocks[0].meta["sub"]          # noqa: E731
    assert "Growth:" not in sub()
    monkeypatch.setattr(doc, "cagr_ends", lambda c: " (Acme's to Oct 2026)")
    assert sub().endswith("Growth: to each one's latest year.")


def test_two_companies_with_other_year_ends_are_said_as_two():
    a = CF.golden("msft")

    def why(*ends):
        ms = []
        for k, end in enumerate(ends):
            st = a.statements.model_copy(deep=True)
            st.years[-1].end = end
            ms.append(CF.renamed(a, f"CO{k}", f"Company {k}").model_copy(update={"statements": st}))
        rows = doc.not_compared(doc.Cmp(R.CompareSet({m.header.symbol: m for m in ms}, [m.header.symbol for m in ms])))
        return next((len(r[2]), r[3]) for r in rows if r[0] == "years")
    n, one = why("2026-06-30", "2026-06-30", "2026-03-31")
    assert n == 1 and one.startswith("Its year ends in another month")
    n, two = why("2026-06-30", "2026-03-31", "2025-12-31")
    assert n == 2 and two.startswith("Their years end in other months") and "Its " not in two
