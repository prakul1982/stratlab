"""Design round 1 (the owner's "no issues" acceptance): the design checks D1-D7 (gates/design.py) each fire on a page or a document made to
break them and stay quiet on the golden documents; company lines that are a biography, a name or boilerplate are never printed; the design
tokens are the new design's (ui197: the v1 decks' warm paper and serif titles again, one accent, one sans family for text)."""
import pytest

from app.theme_engine.contracts import to_json
from app.theme_engine.docs import web
from app.theme_engine.gates import design as D
from app.theme_engine.gates import layout as GL
from app.theme_engine.layout import measure as ms
from app.theme_engine.layout import tokens as tk
from app.theme_engine.layout.paginate import LayoutBlock, SectionSpec, compose, paginate
from app.theme_engine.narrative import blurbs as BL
from tests.theme_engine import r2a_fixtures as fx
from tests.theme_engine import r2b_fixtures as F
from tests.depth210_expect import others


def codes(found):
    return sorted({f.code for f in found})


def test_the_tokens_are_the_new_designs():
    # (changed on purpose, ui197: the owner, of round 1's white pages, "the previous ones had good design": the v1 decks' warm paper,
    # ink and serif titles again, on the same checks: one accent outside the palette, a colour-blind-safe palette, one sans family for
    # text)
    c = tk.C
    assert c["paper"] == "F5F1E8" and c["ink"] == "1D1B17" and c["accent"] not in tk.CATEGORICAL
    assert tk.palette_report()["ok"]
    faces = tk.TYPE["faces"]
    assert faces["sans"].startswith("IBMPlexSans") and faces["sans_bold"].startswith("IBMPlexSans") and faces["serif"].startswith("Fraunces")
    assert set(tk.TYPE["pptx_families"]) == {"sans", "serif"}
    # a head line (a title, a big figure) is set in the serif; a bold line in the sans family's SemiBold
    assert ms.face("Hospitals", head=True) == "TE-Serif" and ms.face("Hospitals", bold=True) == "TE-SansBold"


def test_d1_to_d4_fire_on_pages_made_to_break_them():
    thin = SectionSpec("a", "A", "A thin page.", [LayoutBlock("v", priority=1, min_h=1.0, max_h=1.0, build=fx.VISUALS["share_bars"])])
    same = SectionSpec("b", "B", "Bars again.", [LayoutBlock("w", priority=1, min_h=4.6, max_h=4.6, build=fx.VISUALS["share_bars"],
                                                             vkind="share_bars")])
    same2 = SectionSpec("c", "C", "And bars.", [LayoutBlock("x", priority=1, min_h=4.6, max_h=4.6, build=fx.VISUALS["share_bars"],
                                                            vkind="layer_bars")])
    pg = paginate([thin, same, same2])
    got = D.page_checks("analysis", compose(pg), pg)
    assert "D1" in codes(got) and any(f.code == "D3" and "bar chart" in f.message for f in got)
    # a page a section could not fit on one: a continuation, "continued"
    pg.pages[1].kind = "continuation"
    assert "D2" in codes(D.page_checks("analysis", compose(pg), pg))
    # more pages than the deck's ceiling
    many = [SectionSpec(f"s{i}", "S", "S.", [LayoutBlock(f"v{i}", priority=1, min_h=4.6, max_h=4.6, build=fx.VISUALS["icons"])])
            for i in range(D.MAX_PAGES["guide"] + 1)]
    pg = paginate(many)
    assert "D4" in codes(D.page_checks("guide", compose(pg), pg))


def test_d5_to_d7_fire_on_documents_made_to_break_them():
    model, about = F.golden("hospitals")
    docs = {k: to_json(v) for k, v in web.all_three(model, about).items()}
    assert others(D.doc_checks(model, docs)) == []        # (changed on purpose, depth210: D24 lists a sector page with figures for under half of its measures; all else as before)
    bad = to_json(web.all_three(model, about)["analysis"])
    sec = next(s for s in bad["sections"] if s["kind"] == "economics")
    sec["headline_spans"] = [{"text": "How the parts earn"}]
    sec["headline"] = "How the parts earn"
    lay = next(s for s in bad["sections"] if s["kind"] == "layer")
    # (changed on purpose, deck241: a part's page is its largest company against the others, and the companies' own lines are on its rows)
    row = next(r for b in lay["blocks"] if b["id"].startswith("part:") for r in b["meta"]["rows"] if r.get("does"))
    row["does"] = {**row["does"], "text": "Prathap C Reddy, renowned architect of modern healthcare in India."}
    val = next(s for s in bad["sections"] if s["kind"] == "size_valuation")
    val["blocks"] = [b for b in val["blocks"] if b["kind"] == "text"]
    got = D.doc_checks(model, {"analysis": bad})
    assert {"D5", "D6", "D7"} <= set(codes(got)), got


@pytest.mark.parametrize("line,why", [
    ("Prathap C Reddy, renowned architect of modern healthcare in India.", "biography"),
    ("Mr. Shah founded the company in his town.", "biography"),
    ("Medical equipment, testing kits, instruments etc.", "a name or a list"),
    ("AppSoft Technologies, Inc.", "a name or a list"),
    ("Broach Lifecare Hospital Ltd is in the business of providing health care services.", "boilerplate"),
    ("The company has a presence across India and offers banking products and services.", "whose"),
])
def test_weak_company_lines_are_named_for_what_they_are(line, why):
    assert why in BL.weak(line, "Some Company Ltd")


def test_a_plain_company_line_is_not_weak_and_a_company_name_with_an_honorific_is_its_name():
    assert BL.weak("Fortis Healthcare runs multi-speciality hospitals and diagnostic centres across India.", "Fortis Healthcare Ltd") == ""
    assert BL.weak("Dr. Agarwal’s Health Care offers eye care services through its hospitals.", "Dr Agarwals Health Care Ltd") == ""


def test_no_golden_document_prints_a_weak_company_line_and_apollos_is_not_a_biography():
    model, about = F.golden("hospitals")
    lines = BL.blurbs(model, about)
    # (changed on purpose, ov r1's one gate: none of its stored sentences proves itself, so it prints none; its biography never)
    assert lines["APOLLOHOSP"] == ""
    assert all(not BL.weak(t, model.companies[s].company.name) for s, t in lines.items() if t)


def test_the_hospitals_deck_has_no_continued_page_and_no_empty_part():
    model, about = F.golden("hospitals")
    d = to_json(web.all_three(model, about)["analysis"])
    pages, pg, _req, _apx = GL.laid_out(d)
    assert not [p for p in pg.pages if p.kind == "continuation" or "continued" in (p.title + p.headline).lower()]
    shown = {s["id"] for s in d["sections"]}
    assert not [x for x in model.layers if not x.members and f"layer:{x.def_.id}" in shown]
    assert all(sc.meta["fill"] >= D.MIN_FILL for sc in pages), [round(sc.meta["fill"], 2) for sc in pages]
    assert len(pages) <= D.MAX_PAGES["analysis"]


def test_a_guide_with_its_primer_states_a_finding_on_every_page_and_has_no_continued_page():
    name, model = F.synthetic()[0]
    docs = {k: to_json(v) for k, v in web.all_three(model, None, None, F.primer_for(model)).items()}
    assert others(D.doc_checks(model, docs)) == [], name  # (changed on purpose, depth210: D24 lists a sector page with figures for under half of its measures; all else as before)
    found = GL.check_doc("guide", docs["guide"])
    assert not [f for f in found if f.code in ("D1", "D2", "D3", "D4") or f.severity == "P0"], [(f.code, f.subject, f.message) for f in found]
    assert 12 <= len(GL.laid_out(docs["guide"])[0]) <= D.MAX_PAGES["guide"]
