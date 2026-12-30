"""ov252, step 5 (the finished US insurance and regional banks decks read as pictures): a theme of banks or insurers whose filings hold no lending ratios
is still one of earners of income, a column nobody has a figure for is not drawn, and a ratio is named only with its figure."""
import functools

import pytest

from app.theme_engine.contracts import to_json
from app.theme_engine.docs import web
from app.theme_engine.docs.sections import base, depth, pictures
from app.theme_engine.narrative import blurbs as BL, text as T
from app.theme_engine.viz import bold, multiples

GONE = ("roa", "gnpa", "nnpa", "nii_assets", "nim", "claims_ratio", "combined_ratio", "solvency", "ebitda", "roce")


@functools.lru_cache(maxsize=4)
def _as_us(slug):
    """A golden theme of lenders or insurers with what an SEC filer has no figure of taken away."""
    from tests.theme_engine import r2b_fixtures as F
    m, about = F.golden(slug)
    cos = {s: c.model_copy(update={"figures": c.figures.model_copy(update={"figures": {k: v for k, v in c.figures.figures.items() if k not in GONE}, "lender": {}, "insurer": {}, "us": {}})})
           for s, c in m.companies.items()}
    agg = {k: v for k, v in m.aggregates.items() if not any(f":{g}:" in k or k.endswith(f":{g}") for g in GONE)}
    return m.model_copy(update={"companies": cos, "aggregates": agg}), about


def _words(d):
    return " ".join(str(x.get("text") or "") for s in d["sections"] for x in _spans(s))


def _spans(o):
    if isinstance(o, dict):
        if "text" in o and not isinstance(o["text"], (list, dict)):
            yield o
        for v in o.values():
            yield from _spans(v)
    elif isinstance(o, list):
        for v in o:
            yield from _spans(v)


@pytest.mark.parametrize("slug", ["insurance", "private-banks"])
def test_banks_and_insurers_without_lending_ratios_still_earn_an_income(slug):
    m, about = _as_us(slug)
    ctx = base.ctx_for(m, "analysis", about)
    lids = [x.def_.id for x in m.layers if x.members]
    assert base.mostly_lenders(ctx, lids)
    said = _words(to_json(web.all_three(m, about)["analysis"]))
    for bad in ("ratio of stated", "ratio stated", "loans stated", "assets of a spread", "In the order goods", "Customers buy what"):
        assert bad not in said, bad


def test_a_column_nobody_has_a_figure_for_is_not_drawn():
    m, about = _as_us("private-banks")
    ctx = base.ctx_for(m, "analysis", about)
    syms = [s for x in m.layers for s in x.members]
    keys = pictures.part_keys(ctx, syms, True)
    assert keys[0] == "net" and keys[-1] == "cap" and not set(keys) & set(GONE)
    assert all(any(pictures.D.fig(m, s, k) is not None for s in syms) for k in keys)


def test_the_largest_are_called_so_only_when_they_are():
    from tests.theme_engine import r2b_fixtures as F
    m, about = F.golden("cement")
    big = base.by_revenue(base.ctx_for(m, "analysis", about), [s for x in m.layers for s in x.members])
    said = lambda mm: (lambda ctx: depth._company_groups(ctx) and depth.trend_revenue(ctx))(base.ctx_for(mm, "analysis", about))          # noqa: E731
    one = m.model_copy(update={"series": {}})                 # no part's own series: the companies' yearly figures are drawn instead
    head = lambda sec: sec.headline          # noqa: E731
    assert "largest companies over" in head(said(one))
    cos = dict(one.companies)
    c = cos[big[0]]
    cos[big[0]] = c.model_copy(update={"figures": c.figures.model_copy(update={"history": {}})})
    got = head(said(one.model_copy(update={"companies": cos})))
    assert "largest" not in got and "companies with yearly figures on file" in got


def test_the_line_in_the_leaders_circle_stays_inside_it():
    import math
    from app.theme_engine.layout import measure as ms
    c = lambda v: {"value": v, "text": f"${v:.1f} bn"}          # noqa: E731
    inside = 0
    for lead in range(2, 70):
        sc = bold.part_share([{"name": "M&T Bank", "sales": c(float(lead)), "cells": {}}], w=11.0, h=4.6, whole=c(100.0), noun="income")
        circle = next(s for s in sc.items if getattr(s, "role", "") == "leader")
        for s in sc.items:
            if getattr(s, "t", "") == "text" and any("in a year" in str(x) for x in getattr(s, "lines", [])) and s.y > circle.cy - circle.r:
                inside += 1
                half, low = ms.width("income in a year", bold.SMALL) / 2, s.y + ms.lh(bold.SMALL) - circle.cy
                assert half <= math.sqrt(max(circle.r ** 2 - low ** 2, 0)) + 0.01, lead
    assert inside > 10


def test_two_figures_printed_alike_have_one_shade():
    rows = [{"name": n, "cells": {"g": {"value": v, "display": f"{v:.1f}%"}}} for n, v in (("A", 1.14), ("B", 1.08), ("C", 2.3))]
    of = lambda v: multiples._shade(rows, {"id": "g"}, v)          # noqa: E731
    assert of(1.14) == of(1.08) != of(2.3)
    assert of(None) != of(2.3)
    assert multiples._shade(rows[:2], {"id": "g"}, 1.14) == multiples._shade(rows[:2], {"id": "g"}, 1.08) == multiples.tk.C["chip"]


@pytest.mark.parametrize("line, name, want", [
    ("Service Offerings Angel One is India's largest listed retail stock broking house.", "Angel One Ltd", "Angel One is India's largest listed retail stock broking house."),
    ("MOFSL Group Services: The company offers broking and wealth services.", "Motilal Oswal Financial Services Ltd", "The company offers broking and wealth services."),
    ("Angel One is a stock broker.", "Angel One Ltd", "Angel One is a stock broker."),
    ("Bank of Baroda is a public sector bank.", "Bank of Baroda", "Bank of Baroda is a public sector bank."),
])
def test_a_heading_run_into_a_line_goes(line, name, want):
    assert BL.headless(line, name) == want


@pytest.mark.parametrize("line, name", [
    ("Allstate brand is widely known through the \"You're In Good Hands With Allstate\" slogan.", "Allstate Corp"),
    ("Ally Financial is a Delaware corporation and is registered as a BHC.", "Ally Financial Inc"),
    ("Prudential Financial offers these products and services to individual.", "Prudential Financial Inc"),
    ("Progressive operates throughout the United States.", "Progressive Corp"),
    ("Lemon Tree Hotels is largest mid-priced and the third largest overall hotel chain in India.", "Lemon Tree Hotels Ltd"),
    ("Raymond James Financial has its executive offices in St.", "Raymond James Financial Inc"),
])
def test_a_line_that_does_not_say_what_a_company_does_is_not_printed(line, name):
    assert BL.weak(line, name)


def test_a_place_that_opens_on_saint_ends_no_sentence():
    assert len(T.split_sentences("It is based in St. Louis and lends to small firms. It has 20 offices.")) == 2


def test_a_short_word_of_a_long_name_has_ordinary_capitals():
    from app.theme_engine.narrative.text import _cased
    assert _cased("PAN AMERICAN SILVER") == "Pan American Silver" and _cased("MID PENN BANCORP") == "Mid Penn Bancorp"


def test_a_group_based_abroad_goes_to_the_part_kept_for_those():
    from app.intel import theme_kinds as K
    names = ["Regional retail banks", "Foreign banking groups earning loan interest"]
    assert K._abroad_home(names[0], {"abroad": True}, names)[0] == names[1]
    assert K._abroad_home(names[0], {"abroad": False}, names) is None and K._abroad_home(names[1], {"abroad": True}, names) is None
    assert K._abroad_home(names[0], {"abroad": True}, names[:1]) is None
