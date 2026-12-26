"""rel247 (the owner on the live Private banks guide: slides 8 and 11 half empty): the questions fill their page, three or five of them, and the measures that
matter stay on their page however many a theme has, in an Indian lender's guide, another Indian theme's and a US one's."""
from __future__ import annotations

import copy
from functools import lru_cache

import pytest

from app.theme_engine import files
from app.theme_engine.docs.sections.guide import QUESTIONS_MAX
from app.theme_engine.docs.sections.lens import LENS_TABLE_MAX, NUMBERS_IDS
from app.theme_engine.gates import layout as GL
from app.theme_engine.gates import run
from app.theme_engine.layout import fill
from app.theme_engine.viz import illustrate as IL

from .guide201_fixtures import PRIMERS
from .test_deck241_pictures import blocks, printed, theme

THEMES = ("private-banks", "nbfcs", "air-conditioners", "us-software")


@lru_cache(maxsize=None)
def guide(slug: str, every: bool):
    """(model, document, pages) of a theme's guide; `every`: three questions, and every core measure found for some companies (as live)."""
    _m, model, about, _p = theme(slug)
    primer = copy.deepcopy(PRIMERS.get(slug) or PRIMERS["private-banks"])
    if every:
        primer["questions"] = primer["questions"][:3]
        model = model.model_copy(deep=True)
        for k in model.lens.kpi_status[model.lens.family]:
            a = model.aggregates.get(k["ref"].split("@")[0])
            if k.get("core", True) and a is not None and a.value is None:
                a.value, a.n, k["status"] = 12.5, max(5, a.of // 4), "populated"
    doc = files.document(model, "guide", about, primer)
    return model, doc, files.pages_of(doc)


def fills(pages, section: str) -> list[float]:
    return [f.fill for _n, s, f in fill.review(pages) if s == section]


@pytest.mark.parametrize("every", [False, True])
@pytest.mark.parametrize("slug", THEMES)
def test_the_questions_fill_their_page_and_the_measures_stay_on_theirs(slug, every):
    model, doc, pages = guide(slug, every)
    sec = next(s for s in doc["sections"] if s["id"] == "questions")
    assert len(sec["blocks"][0]["meta"]["items"]) == (3 if every else 5)
    assert fills(pages, "questions")[0] >= 0.9 and fills(pages, "numbers")[0] >= 0.7
    assert not any(s.meta.get("page_kind") == "appendix" or s.meta.get("section") == "appendix" for s in pages)
    # every measure found is printed, and no gate finds anything of weight
    text = printed(pages)
    for k in model.lens.kpi_status[model.lens.family]:
        assert k["name"] in text or not k.get("core", True), k["name"]
    lead = next(i for i, s in enumerate(pages) if s.meta.get("section") == "questions")
    assert not [f for f in GL.check_doc("guide", doc) if f.code == "D3" and f.subject == f"guide:page {lead + 1}"]      # not the glossary's cards again
    assert [(f.code, f.subject, f.message) for f in run.run_docs(model, {"guide": doc}).findings if f.severity in ("P0", "P1")] == []


def test_a_long_list_of_measures_is_two_tables_side_by_side_in_one_size():
    _m, doc, pages = guide("private-banks", True)
    sec = next(s for s in doc["sections"] if s["id"] == "numbers")
    halves = [b for b in sec["blocks"] if b["id"].startswith(NUMBERS_IDS["kpis"])]
    assert [(len(b["rows"]), b["span"]) for b in halves] == [(6, 6), (6, 6)]
    keys = [r["key"] for b in halves for r in b["rows"]]
    assert len(set(keys)) == 12 and not set(keys) & {t["key"] for t in blocks(doc, "kpi_tiles")[1]["meta"]["tiles"]}
    # a short list stays one table across the page
    _m, short, _p = guide("private-banks", False)
    one = [b for s in short["sections"] for b in s["blocks"] if b["id"].startswith(NUMBERS_IDS["kpis"])]
    assert len(one) == 1 and len(one[0]["rows"]) <= LENS_TABLE_MAX


def test_side_by_side_tables_grow_together():
    from app.theme_engine.gates.layout import laid_out
    for slug in ("private-banks", "nbfcs"):
        _sc, pg, _r, _a = laid_out(guide(slug, True)[1])
        got = [pl for p in pg.pages for pl in p.placements if pl.block.startswith(NUMBERS_IDS["kpis"]) and not pl.block.endswith(":note")]
        assert len(got) == 2 and got[0].box.y == got[1].box.y and got[0].style == got[1].style, slug


def test_the_mix_takes_its_page_with_its_lines_under_it():
    _m, doc, pages = guide("nbfcs", False)
    sec = next(s for s in doc["sections"] if s["id"] == "numbers")
    mix = next(b for b in sec["blocks"] if b["id"] == "numbers_segment_mix")
    after = sec["blocks"][sec["blocks"].index(mix) + 1]
    assert mix["span"] == after["span"] == 12 and "Who sells what" in str(after["rows"])
    assert all(f >= 0.7 for f in fills(pages, "numbers"))


def test_the_sheet_of_questions_fills_its_height_with_every_word_whole():
    q = {"title": "How much of the loan book has gone bad?", "text": "What good looks like: Gross and net bad loans are low or falling, with healthy provision cover.",
         "sub": "Industry median 1.9%"}
    for n in range(1, QUESTIONS_MAX + 1):
        sc = IL.question_rows([q] * n, w=12.13, h=5.1)
        tiles = [x for x in sc.items if getattr(x, "role", "") == "tile"]
        assert not sc.overflow and len(tiles) == n and len({round(x.h, 4) for x in tiles}) == 1
        assert tiles[-1].y + tiles[-1].h - tiles[0].y > 4.4, n
        assert sum(1 for x in sc.items if getattr(x, "role", "") == "band") == 2 * n            # the answer's panel at the right
    # a question alone (the figures' own, or a primer with no answers) takes its whole row; the narrow class stacks the two
    alone = IL.question_rows([{"text": "Which lenders grow deposits as fast as loans?"}, {"title": "Who does it lend to?"}], w=12.13, h=5.1)
    assert not alone.overflow and not [x for x in alone.items if getattr(x, "role", "") == "band"]
    tall = IL.question_rows([q] * 3, w=4.5, h=9.0)
    assert not tall.overflow and not [x for x in tall.items if getattr(x, "role", "") == "band"]
