"""deck241: the approved pictures of the theme deck (slides 26 to 32) and of the industry guide (38, 39), drawn by the real engine on golden
themes. The owner's condition is the first test: nothing the deck printed before is missing from the one with the pictures."""
from __future__ import annotations

import math
import re
from datetime import date
from functools import lru_cache, partial

import pytest

from app.theme_engine import files, market
from app.theme_engine.docs import derived, refs
from app.theme_engine.docs import spec as S
from app.theme_engine.docs.sections import pictures
from app.theme_engine.gates import run
from app.theme_engine.gates.layout import laid_out
from app.theme_engine.layout import checks
from app.theme_engine.layout import tokens as tk
from app.theme_engine.layout.scene import Text
from app.theme_engine.viz import bold

from .golden_model import golden_model

THEMES = ("defence", "private-banks", "us-semiconductors")          # an Indian theme, lenders, a US theme
DAY = "2026-12-14"


def made_prices(model):
    """market.read's shape with made-up prices: a year's change for ten companies in eleven, month ends of eleven years for those drawn."""
    def read(region, counted, drawn):
        out = {"day": DAY, "ret": {}, "bench": {"name": "NIFTY 500" if region == "IN" else "S&P 500 fund SPY", "ret": 5.1}, "px": {}}
        out["ret"] = {s: round(-45 + (i * 37) % 120 + 0.3 * i, 1) for i, s in enumerate(sorted(counted)) if i % 11 != 10}
        ends = [date(2016 + k // 12, k % 12 + 1, 28).isoformat() for k in range(131)]
        for j, s in enumerate(drawn):
            c = derived.fig(model, s, "close") or 100.0
            out["px"][s] = [(e, round(c * (0.2 + 0.8 * (k / 131) ** 1.6) * (1 + 0.14 * math.sin(k / 5 + j)), 2)) for k, e in enumerate(ends)] + [(DAY, c)]
        return out
    return read


@lru_cache(maxsize=None)
def theme(slug: str):
    d, _mem, model, _figs, about = golden_model(slug)
    return model, market.priced(model, made_prices(model)), about, d.get("primer")


@lru_cache(maxsize=None)
def made(slug: str, kind: str, how: str) -> tuple[dict, list]:
    """(document, pages): `how` "old" (no pictures: the deck as it was), "plain" (no prices kept), "priced"."""
    model, priced, about, primer = theme(slug)
    keep = pictures.on
    if how == "old":
        pictures.on = lambda *a: False
    try:
        doc = files.document(priced if how == "priced" else model, kind, about, primer)
    finally:
        pictures.on = keep
    return doc, files.pages_of(doc)


def blocks(doc: dict, kind: str) -> list[dict]:
    return [b for s in doc["sections"] for b in s["blocks"] if b["kind"] == kind]


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def printed(pages) -> str:
    return flat(" | ".join(files.page_text(p) for p in pages))


def cells(doc: dict) -> set[tuple[str, str]]:
    """(id, what it prints) of every figure and name of the document."""
    out = set()
    for s in doc["sections"]:
        for x in [s["headline_spans"]] + [[b["rows"], b["meta"]] for b in s["blocks"]]:
            out |= {(r, text) for _w, text, r in S._walk(x, "") if r}
    return out


def sentences(node) -> list[str]:
    """Every text of spans under `node`, joined."""
    if isinstance(node, list) and node and all(isinstance(x, dict) and isinstance(x.get("text"), str) for x in node):
        return ["".join(x["text"] for x in node)]
    if isinstance(node, dict) and isinstance(node.get("text"), str):
        return [node["text"]]
    return [y for x in (node.values() if isinstance(node, dict) else node if isinstance(node, list) else []) for y in sentences(x)]


# ---------- every figure kept ----------
@pytest.mark.parametrize("how", ["plain", "priced"])
@pytest.mark.parametrize("kind", ["analysis", "guide"])
@pytest.mark.parametrize("slug", THEMES)
def test_every_figure_the_deck_printed_is_still_printed(slug, kind, how):
    old, old_pages = made(slug, kind, "old")
    new, new_pages = made(slug, kind, how)
    before, after, have = printed(old_pages), printed(new_pages), cells(new)
    was = {(r, text) for r, text in cells(old) if flat(text) in before}
    assert len(was) > 90          # a document of figures, not an empty one
    # "name:" is a name written inside a company's own line, with no id of its own: its words are checked below
    assert sorted(x for x in was if x not in have and not x[0].startswith("name:")) == []
    ticks = {flat(" ".join(it.lines)) for p in old_pages for it, *_ in p.walk() if isinstance(it, Text) and it.role in ("tick", "axis")}
    assert sorted({text for _r, text in was if flat(text) not in after} - ticks) == []


def test_a_parts_page_keeps_the_measures_its_old_chart_drew():
    """A US software part was drawn by net margin against ROE, neither of them a column of the new picture: both stay on the part's page."""
    (old, old_pages), (new, new_pages) = made("us-software", "analysis", "old"), made("us-software", "analysis", "plain")
    parts = blocks(new, "part_share")
    drawn = [r for b in parts for r, _t in cells({"sections": [{"headline_spans": [], "blocks": [b]}]}) if r.endswith((":roe", ":net_margin"))]
    assert parts and drawn
    before, after = printed(old_pages), printed(new_pages)
    was = {(r, text) for r, text in cells(old) if flat(text) in before and r.endswith((":roe", ":net_margin"))}
    assert was and sorted(was - cells(new)) == []
    assert sorted({text for _r, text in was if flat(text) not in after}) == []


@pytest.mark.parametrize("slug", THEMES)
def test_every_sentence_of_the_old_pages_is_kept_or_said_again(slug):
    """The companies' own lines, the notes on who is counted and the dated risks: whole texts, not figures."""
    new = re.sub(r"\W+", " ", printed(made(slug, "analysis", "priced")[1]))
    old = made(slug, "analysis", "old")[0]
    lines = [x for s in old["sections"] for b in s["blocks"] if b["id"].split(":")[0] in ("does", "what", "profile_does", "findings", "claims", "questions_raised")
             for x in sentences([b["rows"], b["meta"]])]
    shown = re.sub(r"\W+", " ", printed(made(slug, "analysis", "old")[1]))
    lines = [x for x in (re.sub(r"\W+", " ", y).strip() for y in lines) if x in shown]
    assert lines and [x for x in lines if x not in new] == []


@pytest.mark.parametrize("slug", THEMES)
def test_the_cover_keeps_every_tile(slug):
    doc, pages = made(slug, "analysis", "plain")
    assert pages[0].meta["page_kind"] == "cover"
    cover = printed(pages[:1])
    tiles = files.cover_facts(doc)["tiles"]
    assert tiles and all(flat(str(x)) in cover for label, value, *_ in tiles for x in (label, value))
    assert theme(slug)[0].header.name.split(" (")[0] in cover


# ---------- the pictures, and the page as it was where one can't be drawn ----------
WANT = {"defence": {"value_map", "parts_flow", "part_share", "profit_pool", "year_bubbles", "price_profit"},
        "private-banks": {"value_map", "parts_flow", "part_share", "year_bubbles", "price_profit"},          # a lender has no operating profit
        "us-semiconductors": {"value_map", "parts_flow", "part_share", "profit_pool", "year_bubbles", "price_profit"}}


@pytest.mark.parametrize("slug", THEMES)
def test_the_deck_draws_the_approved_pictures(slug):
    got = {k for k in WANT["defence"] if blocks(made(slug, "analysis", "priced")[0], k)}
    assert got == WANT[slug]
    plain = {k for k in WANT["defence"] if blocks(made(slug, "analysis", "plain")[0], k)}
    assert plain == WANT[slug] - {"year_bubbles", "price_profit"}          # no kept prices: the pages the deck had
    assert made(slug, "analysis", "priced")[1][1].meta["section"] == "cover"          # the map is the first page after the cover


def test_a_company_with_no_kept_closes_has_its_filed_years_drawn():
    """rel247 (the owner: IndusInd Bank and IDFC First Bank on old small charts, beside pages with the picture): those pages lead with the companies'
    filed years; every page of the largest companies then has a drawing, and the gates find nothing in it."""
    model, _p, about, primer = theme("private-banks")
    gone = ("INDUSINDBK", "IDFCFIRSTB")

    def some(region, counted, drawn):
        out = made_prices(model)(region, counted, drawn)
        return {**out, "px": {s: v for s, v in out["px"].items() if s not in gone}}
    priced = market.priced(model, some)
    doc = files.document(priced, "analysis", about, primer)
    lead = {s["id"].split(":")[1]: s["blocks"][0] for s in doc["sections"] if s["id"].startswith("profile:")}
    assert set(gone) < set(lead) and {b["kind"] for b in lead.values()} == {"price_profit"}
    assert {k for k, b in lead.items() if b["id"].startswith("years_profit:")} == set(gone)
    said = printed([p for p in files.pages_of(doc) if p.meta["section"].startswith("profile")])
    assert "₹46,251 cr" in said and "₹889 cr" in said          # IndusInd Bank's latest year
    was = {(f.code, f.subject) for f in run.run_docs(model, {"analysis": made("private-banks", "analysis", "old")[0]}).findings}
    assert [(f.code, f.message) for f in run.run_docs(priced, {"analysis": doc}).findings if (f.code, f.subject) not in was and f.severity in ("P0", "P1")] == []


def test_the_guide_draws_its_two_pictures():
    guide = made("defence", "guide", "plain")[0]
    assert blocks(guide, "hundred_note") and blocks(guide, "year_dial")
    lender = made("private-banks", "guide", "plain")[0]
    assert not blocks(lender, "hundred_note")          # a bank's income has no running costs to cut


@pytest.mark.parametrize("how", ["plain", "priced"])
@pytest.mark.parametrize("slug", THEMES)
def test_the_gates_find_nothing_new(slug, how):
    model, priced, *_ = theme(slug)
    docs = {k: made(slug, k, how)[0] for k in ("analysis", "guide")}
    old = {k: made(slug, k, "old")[0] for k in ("analysis", "guide")}
    was = {(f.code, f.subject) for f in run.run_docs(model, old).findings}
    now = run.run_docs(priced if how == "priced" else model, docs).findings
    assert [(f.code, f.subject, f.message) for f in now if f.severity in ("P0", "P1") and (f.code, f.subject) not in was] == []


@pytest.mark.parametrize("slug", THEMES)
def test_no_page_is_cut_and_no_words_are_small(slug):
    for kind in ("analysis", "guide"):
        for i, p in enumerate(made(slug, kind, "priced")[1]):
            assert [f.message for f in checks.check_scene(p) if f.code in ("L1", "L5")] == [], i
            assert all(it.size >= 11 for it, *_ in p.walk() if isinstance(it, Text) and " ".join(it.lines).strip()), i


def test_the_web_pages_keep_their_blocks():
    from app.theme_engine import serve_web
    model, _p, about, primer = theme("defence")
    web = serve_web._json(serve_web.doc_builders(about, primer)["web"](model)) if "web" in serve_web.doc_builders(about, primer) else None
    if web is None:
        pytest.skip("no web document is built here")
    kinds = {b["kind"] for s in web["sections"] for b in s["blocks"]}
    assert not kinds & {"value_map", "profit_pool", "year_bubbles", "part_share", "price_profit", "parts_flow", "hundred_note", "year_dial"}


# ---------- the figures behind them ----------
def test_a_parts_operating_profit_is_its_companies_sales_times_margin():
    model = theme("defence")[0]
    lid = "electronics-and-sub-systems"
    x = derived.layer_of(model, lid)
    both = [(derived.fig(model, s, "revenue"), derived.fig(model, s, "ebitda")) for s in x.members]
    want = sum(r * m / 100 for r, m in both if r is not None and m is not None)
    assert refs.value(model, f"pic:op:{lid}") == pytest.approx(want)
    shares = [refs.value(model, f"pic:opshare:{i}") for i in derived.pools(model) if refs.usable(model, f"pic:opshare:{i}")]
    assert sum(shares) == pytest.approx(100.0)
    assert refs.value(model, f"pic:capshare:{lid}") == pytest.approx(
        100 * model.aggregates[f"layer:{lid}:cap:sum"].value / model.aggregates["theme:cap:sum"].value)


def test_the_past_years_counts_are_of_the_kept_changes():
    model, priced, *_ = theme("defence")
    ret = {s: v for s, v in derived.returns(priced).items() if (derived.fig(priced, s, "cap") or 0) > 0}
    assert refs.value(priced, "mkt:n") == len(ret) and refs.value(priced, "mkt:beat") == sum(v > 5.1 for v in ret.values())
    assert refs.resolve(priced, "mkt:day").value == DAY
    for ref in ("mkt:n", "mkt:ret:HAL", "mkt:last:HAL", "pic:nothing"):
        with pytest.raises(refs.UnknownRef):
            refs.resolve(model, ref)


# ---------- the prices beside the model ----------
def test_prices_are_attached_to_a_copy_and_a_wrong_line_is_left_out():
    model, priced, *_ = theme("defence")
    assert not hasattr(model, "market") and priced.companies == model.companies and priced.header == model.header
    own = derived.fig(model, "HAL", "close")
    kept = market.attach(model, {"ret": {"HAL": 4.0}, "px": {"HAL": [("2026-12-01", own)], "BEL": [("2026-12-01", 99 * derived.fig(model, "BEL", "close"))]}})
    assert set(kept.market["px"]) == {"HAL"}
    assert market.attach(model, {}) is model and market.attach(model, None) is model
    assert market.priced(model, lambda *a: 1 / 0) is model


def test_the_kept_prices_are_read_from_the_servers_own_stores(monkeypatch):
    """The heatmap's daily rows, the breadth run's index and the company pages' closes: no reader of an outside source is called."""
    from app.company_engine.figures import kept
    from app.deckkit import market as kit
    from app.intel import theme_routes
    monkeypatch.setattr(theme_routes, "daily_rows", lambda r: ({"HAL": [100, 0, 0, 0, 0, 0, 12.5]}, DAY, {theme_routes.BENCH_GROUP["US"]: [0, 0, 0, 0, 0, 7.5]}))
    monkeypatch.setattr(kept, "stored", lambda kind, r, s: {"rows": [["2026-11-30", 90.0], ["bad", 5], ["2026-10-31", None]], "daily": [[DAY, 100.0]]}
                        if s == "HAL" else None)
    monkeypatch.setattr(kit, "bars_from_cache", lambda s, r: [{"t": "2026-12-11T00:00:00", "c": 50.0}] if s == "BEL" else None)
    got = market.read("US", ["HAL", "BEL"], ["HAL", "BEL", "BDL"])
    assert got["ret"] == {"HAL": 12.5} and got["day"] == DAY and got["bench"] == {"name": "S&P 500 fund SPY", "ret": 7.5}
    assert got["px"] == {"HAL": [("2026-11-30", 90.0), (DAY, 100.0)], "BEL": [("2026-12-11", 50.0)]}


def test_a_priced_deck_that_fails_its_gates_is_not_the_one_downloaded(monkeypatch):
    from types import SimpleNamespace as NS
    model, _p, about, primer = theme("defence")
    good = files.deck_document(model, "analysis", about, primer, made_prices(model))
    assert blocks(good, "year_bubbles")
    monkeypatch.setattr(run, "run_docs", lambda m, docs: NS(findings=[NS(severity="P0", code="C1", subject="x", message="y")]))
    assert not blocks(files.deck_document(model, "analysis", about, primer, made_prices(model)), "year_bubbles")
    monkeypatch.setattr(run, "run_docs", lambda m, docs: 1 / 0)
    assert blocks(files.deck_document(model, "analysis", about, primer, made_prices(model)), "value_map")


# ---------- the drawings on unusual figures ----------
def f(v, text="") -> dict:
    return {"value": v, "text": text or (f"{v:,.1f}" if v is not None else "")}


LONG = "The Consolidated Hindustan Shipbuilding, Engineering and Technical Services Company"


def words(sc) -> str:
    return flat(files.page_text(sc))


def clean(sc) -> list[str]:
    return [x.code + " " + x.message for x in checks.check_scene(sc)]


@pytest.mark.parametrize("w", sorted(tk.WIDTH_CLASSES.values()))
@pytest.mark.parametrize("n", [1, 2, 7, 80])
def test_the_map_draws_one_company_or_eighty(n, w):
    items = [{"name": LONG if i == 1 else f"Company {i}", "value": 1000 / (i + 1) ** 1.3, "display": f"₹{1000 / (i + 1) ** 1.3:.0f} cr"} for i in range(n)]
    groups = [{"name": "Shipyards", "share": "70.0%", "items": items[::2]}] + ([{"name": "Everything else that floats", "share": "30.0%", "items": items[1::2]}] if n > 1 else [])
    sc = bold.value_map(groups, w=w, h=4.9)
    assert clean(sc) == [] and "Company 0" in words(sc)


@pytest.mark.parametrize("n", [1, 2, 9])
def test_the_part_draws_a_loss_one_company_and_long_names(n):
    rows = [{"name": LONG if i % 2 else f"Company {i}", "sales": f(900 / (i + 1)), "share": "", "does": "It makes ships, engines and other heavy equipment for navies.",
             "cells": {"m": f(-12.0 if i == 1 else 20.0), "pe": f(None)}} for i in range(n)]
    sc = bold.part_share(rows, cols=[{"id": "m", "label": "EBITDA margin", "max": 50.0}, {"id": "pe", "label": "P/E"}], whole=f(5000), w=12.1, h=5.2,
                         others="Light ring: the others" if n > 1 else "")
    assert clean(sc) == [] and "Company 0" in words(sc) and (n == 1 or LONG in words(sc))


def test_a_loss_is_said_and_never_drawn_as_a_block():
    parts = [{"name": n, "sales": f(s), "margin": f(m), "profit": f(s * m / 100), "share": f(1)} for n, s, m in (("A", 100, 20.0), ("B", 80, 10.0), ("Losses", 60, -5.0))]
    sc = bold.profit_pool(parts, w=12.1, h=5.0)
    assert [d.member for d in sc.dropped] == ["Losses"] and "Losses" in words(sc) and clean(sc) == []
    line = [{"date": f"202{y}-03-31", "value": 100.0 + y} for y in range(2, 7)]
    bars = [{"label": f"Mar 202{y}", "end": f"202{y}-03-31", "value": v, "display": f"₹{v} cr"} for y, v in zip(range(2, 7), (-50, -20, 0, 30, -10))]
    sc = bold.price_profit(line, bars, last={"text": "₹106.00", "on": "31 Mar 2026"}, high={"text": "₹106.00", "date": "2026-03-31"}, w=12.1, h=5.0)
    assert clean(sc) == [] and all(b["display"] in words(sc) for b in bars)


@pytest.mark.parametrize("n", [1, 2, 40, 90])
def test_the_past_year_keeps_its_circles_apart(n):
    items = [{"name": f"Company {i}", "value": -60 + (i * 53) % 260, "display": f"{-60 + (i * 53) % 260:+d}.0%", "size": 5000 / (i + 1)} for i in range(n)]
    sc = bold.year_bubbles(items, bench=f(5.0, "+5.0%"), bench_name="NIFTY 500", w=12.1, h=5.0)
    assert clean(sc) == [] and "NIFTY 500" in words(sc)


@pytest.mark.parametrize("draw", [partial(bold.value_map, []), partial(bold.profit_pool, []), partial(bold.year_bubbles, []), partial(bold.part_share, []),
                                  partial(bold.price_profit, [], []), partial(bold.parts_flow, []), partial(bold.hundred_note, []), partial(bold.year_dial, [])])
def test_nothing_to_draw_is_an_empty_scene_never_an_error(draw):
    assert draw(w=12.1, h=4.0).kind


def test_a_city_of_one_company_and_none():
    spec = {"kind": "analysis", "header": {"name": LONG, "region": "IN", "built_at": {"text": "11 Dec 2026"}}, "sections": []}
    facts = {"name": LONG, "tiles": [("Companies counted", "1")]}
    assert bold.skyline(spec, facts) is None          # no companies to build: the plain cover


# ---------- the tables right behind their pictures ----------
@pytest.mark.parametrize("slug", THEMES)
def test_a_pictures_table_is_the_page_right_behind_it(slug):
    """The owner: "just check every data point is present there". The margins, the largest companies' prices and the pictured companies' filed
    years each stand on the page after their picture, under a title of their own; the list of every company's price is at the back."""
    doc, _pages = made(slug, "analysis", "priced")
    _sc, pg, _r, _a = laid_out(doc)
    own = [b["id"] for s in doc["sections"] for b in s["blocks"] if b["meta"].get("own_page")]
    assert "closes_top" in own and any(i.startswith("company_years") for i in own)
    kinds = {b["id"]: b["kind"] for s in doc["sections"] for b in s["blocks"]}
    for i in own:
        at = next(k for k, p in enumerate(pg.pages) if any(x.block == i for x in p.placements))
        page, before = pg.pages[at], pg.pages[at - 1]
        assert page.kind == "section" and page.headline and page.placements[0].block == i and page.fill() >= 0.6, i
        assert before.section == page.section and kinds[before.placements[0].block] in WANT[slug], i
    rows = {b["id"]: {r["key"] for r in b["rows"]} for s in doc["sections"] for b in s["blocks"] if b["id"] in ("closes_top", "closes")}
    assert rows["closes_top"] <= rows.get("closes", rows["closes_top"])
    assert sum(p.kind != "appendix" for p in pg.pages) <= 30


def test_powerpoint_draws_flat():
    """Each rule and shape of the PowerPoint file had the template's shadow, a blurred grey band under every row of a table."""
    import io

    from pptx import Presentation

    from app.theme_engine.render import pptx as R
    prs = Presentation(io.BytesIO(R.render(made("defence", "guide", "plain")[1][:3])))
    shapes = [e for s in prs.slides for e in s.shapes._spTree.iter() if e.tag.endswith(("}sp", "}cxnSp"))]
    assert len(shapes) > 50
    assert not [e for e in shapes for c in e if c.tag.endswith("}style")]


def test_a_blocks_words_stand_inside_it_or_over_it():
    """The profit pool (slide 28): words never run across the top of their block, and no line of the scale runs through them; a block with no
    room for its words is said in full under the axis."""
    def part(name, sales, margin):
        e = sales * margin / 100
        return {"name": name, "sales": {"value": sales, "text": f"₹{sales:,} cr"}, "margin": {"value": margin, "text": f"{margin}%"},
                "profit": {"value": e, "text": f"₹{e:,.0f} cr"}, "share": {"value": 9.8, "text": "9.8%"}}
    sets = [[part("Large hospital networks", 65604, 20.2), part("Regional hospital groups", 20433, 21.7), part("Speciality hospitals", 9171, 23.5),
             part("Diagnostic lab chains", 8732, 24.6)],
            [part("Chip design", 430, 43.2), part("Memory chips", 153, 78.9), part("Analog", 70, 30.7)],
            [part("Aluminium and copper mining and smelting", 365, 19.0), part("Zinc", 40, 54.1), part("Primary steel", 439, 14.0)]]
    for parts in sets:
        for h in (2.6, 3.2, 4.0, 5.0):
            sc = bold.profit_pool(parts, w=12.1, h=h)
            assert not sc.overflow
            items = [i for i, *_ in sc.walk()]
            blocks, behind = [i for i in items if i.role == "block"], [i for i in items if i.role == "behind"]
            for t in (i for i in items if i.role in ("part", "amount", "share")):
                b = next(b for b in blocks if b.x - 0.05 <= t.x <= b.x + b.w)
                assert t.y >= b.y or t.y + t.h <= b.y + 0.02, (h, t.lines)
                if t.y < b.y:
                    assert any(r.y <= t.y + 0.01 and r.x <= t.x and t.y + t.h <= r.y + r.h + 0.03 for r in behind), (h, t.lines)
            assert clean(sc) == []
            whole = words(sc)
            assert all(p["name"] in whole and p["margin"]["text"] in whole and p["sales"]["text"] in whole for p in parts)


# ---------- what the figures say ----------
@pytest.mark.parametrize("slug", ["us-semiconductors", "defence", "us-software"])
def test_five_years_are_drawn_only_for_companies_that_stand_for_their_part(slug):
    """Release 246: "Memory chip makers" ended five years at $244 m, one small company's, with Micron's $133 bn in the part's total."""
    model = theme(slug)[0]
    doc = made(slug, "analysis", "plain")[0]
    drawn = {b["id"]: b["meta"] for b in blocks(doc, "small_multiples") if b["id"] in ("trend_revenue", "trend_margin")}
    parts = {x.def_.id for x in model.layers}
    for meta in drawn.values():
        for g in meta["groups"]:
            if g["key"] in parts:
                last = [p.value for p in model.series[f"layer:{g['key']}:sales:series"].points if p.value is not None][-1]
                assert last >= 0.5 * model.aggregates[f"layer:{g['key']}:revenue:sum"].value, g["name"]
    if slug == "us-semiconductors":
        assert all("Memory chip makers" not in [g["name"] for g in meta["groups"]] for meta in drawn.values())
        assert any("less than half its revenue" in d["why"] for d in drawn["trend_revenue"]["dropped"])


def test_the_smaller_parts_lane_never_says_there_is_no_revenue_when_its_parts_have_one():
    text = printed(made("us-semiconductors", "guide", "plain")[1])
    assert "The smaller parts" in text and "no revenue total" not in text
