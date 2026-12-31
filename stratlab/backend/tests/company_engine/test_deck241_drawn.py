"""deck241 (the owner, 25 Dec, of the new deck pictures: "Just check every data point is present there and no data point is left out"):
the drawn slides of the company deck (cover, a hundred coins, the peers' circles) and of the comparison deck (cover, face to face). For each,
every figure the slide it took the place of printed is still printed in the same deck, on golden and made-up data, Indian and US."""
from __future__ import annotations

import io
import random
import re

import pytest

from app.company_engine.compare import doc
from app.company_engine.docs import deck, per100, web
from app.company_engine.docs import refs as R
from app.company_engine.docs.sections.base import Ctx
from app.company_engine.gates import run as GR
from app.theme_engine import files
from app.theme_engine.contracts import to_json
from app.theme_engine.docs import spec as S
from app.theme_engine.gates.consistency import printed
from app.theme_engine.layout import tokens as tk
from app.theme_engine.layout.checks import check_scene
from app.theme_engine.layout.scene import Text
from app.theme_engine.viz import bold_company as B
from tests.company_engine import compare_fixtures as CF
from tests.company_engine import deck241_fixtures as FX
from tests.company_engine import fake_company as F

MODELS = {"tcs": FX.tcs, "msft": FX.us, "hdfcbank": lambda: CF.model("hdfcbank"), "cement": F.cement, "bank": F.bank, "thin": F.thin}
SETS = {"pair": CF.PAIR, "us": CF.US_PAIR, "mixed": CF.MIXED, "three": CF.BANK_TRIO, "four": CF.FOUR, "financials": CF.FINANCIALS,
        "loss": ("gensoleng", "tatapower")}
_specs: dict = {}


def spec_of(key: str):
    if key not in _specs:
        m = MODELS[key]()
        _specs[key] = (m, deck.build(m))
    return _specs[key]


def compare_of(key: str):
    if key not in _specs:
        cs = CF.compare_set(*SETS[key])
        _specs[key] = (cs, doc.build(cs))
    return _specs[key]


def words_of(pages, ticks: bool = True) -> str:
    """Every word drawn, one line; without `ticks`, an axis's own marks (rel247: they are a scale, not a figure of the company)."""
    return " ".join(" ".join(" ".join(t.lines).split()) for p in pages for t, *_ in p.walk() if isinstance(t, Text) and (ticks or t.role != "tick"))


def clean(pages) -> list:
    out = []
    for p in pages:
        scenes = [p] + [g.scene for g in p.items if getattr(g, "t", "") == "group"]
        out += [x for sc in scenes for x in list(sc.overflow) + list(sc.cut)]
        out += [f"{t.size} pt: {t.lines}" for t, *_ in p.walk() if isinstance(t, Text) and t.size < tk.FLOOR]
    return out


def plain(monkeypatch, build):
    """The deck as it was: no coins, the peers' scatter and title as the web page has them, no face to face, the plain cover."""
    d = build()
    old = d.model_copy(update={"sections": S.web_sections(d.sections)})
    monkeypatch.setattr(files, "COVERS", {})
    pages = files.pages_of(to_json(old))
    monkeypatch.undo()
    return pages


FIGURE = re.compile(r"[−+]?[₹$]?\d[\d,]*(?:\.\d+)?(?:%|x| lakh cr| cr| tn| bn| mn)?")


@pytest.mark.parametrize("key", list(MODELS))
def test_company_deck_prints_every_figure_it_printed(key, monkeypatch):
    m, d = spec_of(key)
    now = files.pages_of(to_json(d))
    assert clean(now) == []
    before = set(FIGURE.findall(words_of(plain(monkeypatch, lambda: d), ticks=False)))
    # the page numbers of the foot ("3 / 28") are the only figures that may differ
    gone = {x for x in before - set(FIGURE.findall(words_of(now))) if not re.fullmatch(r"\d{1,2}", x)}
    assert not gone, gone
    # and by id: every id the web page (the sections as they were) prints is printed in the deck
    ids = {p.ref for p in printed(to_json(web.build(m, spec=d)))}
    assert ids <= {p.ref for p in printed(to_json(d))}


@pytest.mark.parametrize("key", list(SETS))
def test_comparison_deck_prints_every_figure_it_printed(key, monkeypatch):
    cs, d = compare_of(key)
    now = files.pages_of(to_json(d))
    assert clean(now) == []
    gone = {x for x in set(FIGURE.findall(words_of(plain(monkeypatch, lambda: d)))) - set(FIGURE.findall(words_of(now))) if not re.fullmatch(r"\d{1,2}", x)}
    assert not gone, gone
    face = next(s for s in d.sections if s.id == "face")
    said = words_of([p for p in now if p.meta["section"] == "face"])
    for x in face.blocks[0].meta["measures"]:                  # every bar's own figure and measure is beside it
        assert x["name"] in said
        assert all(c["text"] in said for c in x["cells"].values())
    assert not doc.check(d, cs)


@pytest.mark.parametrize("key", list(MODELS))
def test_the_checks_hold_on_the_drawn_deck_and_its_page(key):
    m, d = spec_of(key)
    page = web.build(m, spec=d)
    assert [f for f in S.check(d, m, R) if f.severity == "P0"] == [] and [f for f in S.check(page, m, R) if f.severity == "P0"] == []
    assert GR.parity(m, {"company": d, web.KIND: page}) == []
    # and the whole gate on the laid-out pages: nothing covered, cut or out of its place (a P0 here would keep the deck from its readers)
    got = GR.docs(m, d)
    assert [(f.code, f.subject, f.message) for f in got.findings if f.severity == "P0" or f.code.startswith("L") or f.code in ("D2", "D3", "D12")] == []


@pytest.mark.parametrize("n", [4, 6, 9, 12])
def test_no_peers_picture_has_a_name_over_a_circle(n):
    """Crowded peers, the layout gate's own measure (L5), many arrangements."""
    from app.theme_engine.layout import checks
    for seed in range(12):
        rnd = random.Random(seed * 100 + n)
        pts = [{"name": rnd.choice(["Shree Cement", "HCL Technologies", "The Ramco Cements", "LTM", "Procter and Gamble Hygiene"]) + f" {chr(65 + i)}",
                "x": rnd.uniform(10, 24), "y": rnd.uniform(12, 24), "display_x": "1.0%", "display_y": "1.0x", "size": rnd.uniform(1, 100) ** 2,
                "me": i == 0} for i in range(n)]
        sc = B.peer_circles(pts, w=tk.CONTENT_W, h=5.28, x_label="ROCE", y_label="EV/EBITDA", unit="%", y_word="EV/EBITDA", sub="Up.", how="x")
        assert checks.check_scene(sc) == [], (seed, [f.message for f in checks.check_scene(sc)])


def test_parity_still_names_a_fact_the_page_lost():
    m, d = spec_of("tcs")
    page = web.build(m, spec=d)
    cut = page.model_copy(update={"sections": [s for s in page.sections if s.id != "ownership"]})
    assert any(f.severity == "P1" for f in GR.parity(m, {"company": d, web.KIND: cut}))


# ---------- 34: a hundred of sales ----------
@pytest.mark.parametrize("slug,sign", [("tcs", "₹"), ("msft", "$"), ("hdfcbank", "₹"), ("itc", "₹"), ("hdfclife", "₹")])
def test_the_parts_add_to_a_hundred_and_the_profit_is_the_net_margin(slug, sign):
    m = CF.model(slug)
    Y = Ctx(m).Y
    ps = per100.parts(m, Y)
    assert abs(sum(p["value"] for p in ps) - 100) < 0.05 and ps[0]["key"] == "costs" and ps[-1]["key"] == "profit"
    assert R.display(m, f"per100:all@{Y}") == f"{sign}100"
    assert R.display(m, f"per100:profit@{Y}").startswith(sign)
    assert abs(ps[-1]["value"] - R.value(m, f"st:profit@{Y}") / R.value(m, f"st:sales@{Y}") * 100) < 1e-9
    assert sum(B.halves([p["value"] for p in ps])) == 200


def _with_line(m, line, value):
    st = m.statements.model_copy(deep=True)
    fv = getattr(st, line)[-1] if hasattr(st, line) else st.lines[line][-1]
    fv.value = value
    return m.model_copy(update={"statements": st})


def test_a_loss_keeps_no_coins_and_keeps_its_bridge():
    """(changed on purpose, rel247: a loss year has the coins it spends past the hundred it takes in, test_rel247_drawn.py; none is ever "kept")"""
    m = F.cement()
    Y = Ctx(m).Y
    assert per100.parts(m, Y)
    import unittest.mock as um
    real = per100._line
    with um.patch.object(per100, "_line", lambda mm, k, y: -50.0 if k == "profit" else real(mm, k, y)):
        assert per100.parts(m, Y) == [] and all(p["key"] != "profit" for p in per100.spent(m, Y))
    from tests.company_engine import rel247_fixtures as I
    biz = next(s for s in deck.build(I.indigo()).sections if s.id == "business")
    assert biz.blocks[0].kind == "coins_over" and "keeps" not in biz.headline and any(b.kind == "waterfall" for b in biz.blocks)


def test_a_middle_peer_that_keeps_nothing_has_no_words_on_the_coins():
    """ov252: "The middle of its peers keeps ₹0.00" took the whole page out of a deck."""
    import unittest.mock as um
    from app.company_engine.docs import refs
    from app.company_engine.docs.sections import opening
    m = spec_of("tcs")[0]
    real = refs.value
    for v, said in ((0.0, False), (-3.0, False), (0.004, False), (12.6, True)):
        with um.patch.object(opening.R, "value", lambda mm, r: v if r == "per100:peers" else real(mm, r)):
            assert ("peer" in opening._coins(Ctx(m)).meta) is said


def test_the_coins_page_is_followed_by_the_bridge_under_its_own_title():
    m, d = spec_of("tcs")
    pages = [p for p in files.pages_of(to_json(d)) if p.meta["section"] == "business"]
    assert len(pages) >= 2 and pages[0].meta["headline"].startswith("Of every ₹100 ") and pages[1].meta["headline"].startswith("Operating costs took")
    assert "The middle one of its peers keeps ₹12.60" in words_of(pages[:1])
    page = web.build(m, spec=d)
    biz = next(s for s in page.sections if s.id == "business")
    assert biz.blocks[0].id == "where_sales_went" and biz.headline.startswith("Operating costs took")
    assert not any(b.meta.get("deck_only") for s in page.sections for b in s.blocks)
    # Release 246: a section's own title is said once on the web page, never again by the block the deck gives a page behind the picture
    assert not [s.id for s in page.sections for b in s.blocks if s.headline_spans and b.meta.get("headline_spans") == s.headline_spans]


# ---------- 35: the peers ----------
def test_the_peers_circles_are_followed_by_their_table():
    m, d = spec_of("tcs")
    pages = [p for p in files.pages_of(to_json(d)) if p.meta["section"] == "peers"]
    assert pages[0].meta["headline"] == "Tata Consultancy Services earns the most on its capital, yet only two peers are priced lower on P/E"
    first, second = words_of(pages[:1]), words_of(pages[1:2])
    for s in ("TCS", *FX.TCS_PEERS):
        name = S.ref_cell and next(b for sec in d.sections if sec.id == "peers" for b in sec.blocks if b.id == "peer_table")
        row = next(r for r in name.rows if r["key"] == s)
        assert row["cells"]["name"]["text"] in " ".join(first.split()) and row["cells"]["pe"]["text"] in first
        assert all(c["text"] in second for c in row["cells"].values())
    page = web.build(m, spec=d)
    sec = next(s for s in page.sections if s.id == "peers")
    assert sec.headline.startswith("Tata Consultancy Services is valued at 17.8x earnings against a peer median of 23.3x")
    assert sec.blocks[0].kind == "scatter"


@pytest.mark.parametrize("n", [3, 12, 40, 80])
def test_circles_for_few_and_many_peers_with_long_names(n):
    pts = [{"name": f"The Very Long Named Industrial Company of Region {chr(65 + i % 26)}{chr(65 + i // 26)}", "x": 5 + (i * 37) % 60 + i / 10,
            "y": 8 + (i * 53) % 45, "display_x": f"{5 + (i * 37) % 60 + i / 10:.1f}%", "display_y": f"{8 + (i * 53) % 45}.0x",
            "size": 1000.0 * (1 + (i * 7) % 30), "me": i == 0} for i in range(n)]
    sc = B.peer_circles(pts, w=tk.CONTENT_W, h=5.28, x_label="Return on capital employed", y_label="P/E", unit="%", y_word="P/E", sub="Up.", how="x")
    assert sc.overflow == [] and sc.cut == []
    said = words_of([sc])
    assert all(p["name"] in said for p in pts) if n <= 12 else pts[0]["name"] in said


def test_a_peer_with_no_market_value_or_no_return_is_said():
    rows = dict(FX.TCS_PEERS)
    rows["WIPRO"] = (181000.0, None, 14.1, 14.8)
    rows["LTM"] = (None, 29.6, 23.3, 12.6)
    m = FX.with_peers(CF.model("tcs"), rows)
    pages = [p for p in files.pages_of(to_json(deck.build(m))) if p.meta["section"] == "peers"]
    assert "Not drawn, with no ROCE or no P/E: Wipro." in words_of(pages[:1]) and "Drawn at the smallest size, with no market value stored: " in words_of(pages[:1])
    # (changed on purpose, 30 Dec 2026, ov r1: the ones with none are named; "the smallest" was also said of small ones that have one)
    assert clean(pages) == []


# ---------- 33 and 36: the covers ----------
@pytest.mark.parametrize("key", ["tcs", "msft", "hdfcbank"])
def test_the_company_cover_draws_its_price_and_keeps_every_word(key):
    _m, d = spec_of(key)
    j = to_json(d)
    sc, f = files.cover_page(j), files.cover_facts(j)
    assert any(getattr(i, "role", "") == "ridge" for i in sc.items) and sc.overflow == [] and sc.cut == [] and check_scene(sc) == []
    said = words_of([sc])
    for x in (f["name"], f["kicker"], f["about"], f["foot"], *(y for t in f["tiles"] for y in t)):
        assert x in said, x
    pts = B.price_line(j)
    assert max(pts, key=lambda p: p[1])[2] in said and pts[-1][2] in said


def test_a_company_with_no_price_line_and_no_years_keeps_the_plain_cover():
    """(changed on purpose, rel247: with no closes the cover draws its yearly sales, else its quarters or its net worth)"""
    _m, d = spec_of("cement")
    j = to_json(d)
    for s in j["sections"]:
        s["blocks"] = [b for b in s["blocks"] if b["id"] != "price_line"]
    assert "a building a year" in words_of([files.cover_page(j)])
    for s in j["sections"]:
        s["blocks"] = [b for b in s["blocks"] if b["kind"] != "ground"]
    assert B.company_cover(j, files.cover_facts(j)) is None
    assert files.cover_facts(j)["name"] in words_of([files.cover_page(j)])


@pytest.mark.parametrize("key", list(SETS))
def test_the_comparison_cover_has_every_company_and_its_market_value(key):
    cs, d = compare_of(key)
    j = to_json(d)
    sc = files.cover_page(j)
    assert sum(1 for i in sc.items if getattr(i, "role", "") == "panel") == len(cs.order)
    assert sc.overflow == [] and sc.cut == [] and check_scene(sc) == []
    said, f = words_of([sc]), files.cover_facts(j)
    for x in (f["kicker"], f["foot"], *(y for t in f["tiles"] for y in t)):
        assert x in said, x


def test_long_names_on_the_comparison_cover():
    cs, d = compare_of("four")
    j = to_json(d)
    tiles = next(b for s in j["sections"] for b in s["blocks"] if b["id"] == "cover_tiles")["meta"]["tiles"]
    for t in tiles:
        t["label"] = "Procter and Gamble Hygiene and Health Care"
    sc = B.split_cover(j, files.cover_facts(j))
    assert sc.overflow == [] and sc.cut == [] and check_scene(sc) == []


# ---------- 37: face to face ----------
def test_the_face_title_counts_what_the_bars_show():
    cs, d = compare_of("pair")
    face = next(s for s in d.sections if s.id == "face")
    assert face.headline == "ITC has the larger figure on five of these eight"
    ms_ = face.blocks[0].meta["measures"]
    assert sum(1 for m in ms_ if m["cells"]["ITC"]["value"] > m["cells"]["HINDUNILVR"]["value"]) == 5


def test_the_comparison_page_keeps_its_sections_and_shares_every_string():
    cs, _d = compare_of("pair")
    both = doc.both(cs)
    assert [s.id for s in both["compare"].sections if s.id != "face"] == [s.id for s in both["compare_web"].sections]
    assert S.parity([both["compare"], both["compare_web"]]) == []


@pytest.mark.parametrize("k", [2, 3, 4])
def test_bars_for_a_loss_and_a_missing_figure(k):
    names = ["Procter and Gamble Hygiene and Health Care", "Beta", "Gamma", "Delta"][:k]
    row = [{"value": -159.0, "display": "−₹159 cr"}, {"value": None, "display": "n.a."}, {"value": 20.0, "display": "₹20 cr"}, {"value": 10.0, "display": "₹10 cr"}][:k]
    all_down = [{"value": -5.0 - i, "display": f"−{5 + i}.0%"} for i in range(k)]
    sc = B.face_bars([{"name": "Net profit", "cells": row}, {"name": "Return on equity", "cells": all_down}], names, w=tk.CONTENT_W, h=5.28, how="x")
    assert sc.overflow == [] and sc.cut == []
    said = words_of([sc])
    assert all(c["display"] in said for c in row + all_down)
    assert all(0 <= i.x and i.x + i.w <= sc.w + 1e-6 for i in sc.items if getattr(i, "role", "") == "bar")


@pytest.mark.parametrize("key", ["tcs", "msft"])
def test_the_powerpoint_has_the_same_words(key):
    from pptx import Presentation
    _m, d = spec_of(key)
    pages = files.pages_of(to_json(d))
    ppt = Presentation(io.BytesIO(files.draw(pages, "pptx", "x")))
    assert len(ppt.slides) == len(pages)
    for i in (0, 3):
        said = re.sub(r"\s+", "", " ".join(sh.text_frame.text for sh in _shapes(ppt.slides[i].shapes) if sh.has_text_frame))
        for t, *_ in pages[i].walk():
            if isinstance(t, Text):
                assert re.sub(r"\s+", "", "".join(t.lines)) in said


def _shapes(xs):
    for x in xs:
        if x.shape_type == 6:
            yield from _shapes(x.shapes)
        else:
            yield x
