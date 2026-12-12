"""r2c: the documents' gates on the 15 golden themes (r2c_golden_run). What holds now, asserted: the three documents agree with their model
and with each other (no consistency, parity or narrative finding of any severity), every visual of the web page has a scene at both width
classes, and the decks lay out with every section and appendix table on a page (no L8). The layout findings builder A's checks still
report on B's real documents are listed in the r2c report with their failing cases (they sit in layout/ and docs/, not in this glue)."""
import pytest

from app.theme_engine import serve_web
from app.theme_engine.bridge import a_spec
from app.theme_engine.contracts import to_json
from app.theme_engine.docs import web
from app.theme_engine.gates import layout as L
from tests.theme_engine import r2b_fixtures as F
from tests.theme_engine.r2c_golden_run import report

GOLDEN = F.golden_slugs()


@pytest.mark.parametrize("slug", GOLDEN)
def test_every_golden_themes_documents_agree_with_the_model_and_each_other(slug):
    r = report(slug, layout=False)
    assert r.findings == [] and r.passed and r.grade == "A"


@pytest.mark.parametrize("slug", GOLDEN)
def test_every_golden_theme_lays_out_whole_every_visual_drawn_every_section_on_a_page(slug):
    model, about = F.golden(slug)
    docs = {k: to_json(v) for k, v in web.all_three(model, about).items()}
    scenes = serve_web.scenes_of(docs["web"])
    visuals = {b["id"] for s in docs["web"]["sections"] for b in s["blocks"] if b["visual"]}
    assert set(scenes) == visuals and all(set(v) == {"wide", "narrow"} for v in scenes.values())
    for kind in ("analysis", "guide"):
        found = L.check_doc(kind, docs[kind])
        assert not [f for f in found if f.code == "L8"], kind
        pages, pg, required, _app = L.laid_out(docs[kind])
        placed = {p.block for pp in pg.pages for p in pp.placements}
        # every block of every section is on a page (a tall lanes/icons visual in parts)
        for s in a_spec(docs[kind]).sections:
            for b in s.blocks:
                assert b.id in placed, (kind, b.id)
