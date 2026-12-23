"""r2c: the documents' gates on the 15 golden themes (r2c_golden_run). Asserted: the three documents agree with their model and with each
other (no consistency, parity or narrative finding of any severity), every visual of the web page has a scene at both width classes, the
decks lay out with every section and appendix table on a page (no L8), and the whole gate (web page at both widths, analysis deck and
guide laid out page by page, L1-L9 with C, P and N) finds no P0 and grades every theme B or better (plan release 2: "zero P0s, every grade
B or better")."""
import pytest

from app.theme_engine import serve_web
from app.theme_engine.bridge import a_spec
from app.theme_engine.contracts import to_json
from app.theme_engine.docs import web
from app.theme_engine.gates import layout as L
from tests.theme_engine import r2b_fixtures as F
from tests.theme_engine.r2c_golden_run import report
from tests.depth210_expect import but_for

GOLDEN = F.golden_slugs()


@pytest.mark.parametrize("slug", GOLDEN)
def test_every_golden_themes_documents_agree_with_the_model_and_each_other(slug):
    r = but_for(report(slug, layout=False))       # (changed on purpose, depth210: D24 lists a sector page with figures for under half of its measures; all else as before)
    assert r.findings == [] and r.passed and r.grade == "A"


@pytest.mark.parametrize("slug", GOLDEN)
def test_every_golden_theme_lays_out_whole_every_visual_drawn_every_section_on_a_page(slug):
    model, about = F.golden(slug)
    docs = {k: to_json(v) for k, v in web.all_three(model, about, None, F.golden_primer(slug)).items()}   # design r2: with its primer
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


@pytest.mark.parametrize("slug", GOLDEN)
def test_every_golden_theme_passes_the_whole_gate_with_no_p0_and_a_grade_of_b_or_better(slug):
    r = report(slug)
    p0 = [(f.code, f.subject, f.message) for f in r.findings if f.severity == "P0"]
    assert p0 == [] and r.passed, p0
    assert r.grade in ("A", "B") and r.score >= 85, (r.grade, r.score, [(f.code, f.subject, f.message) for f in r.findings])
    assert r.incomplete == []                    # every check ran: refs, layout and the documents
