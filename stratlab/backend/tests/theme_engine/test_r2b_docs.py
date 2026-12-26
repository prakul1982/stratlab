"""Release 2 builder B: the three DocSpecs (analysis deck, guide, web page) from one model.

On every golden theme and every synthetic theme (with eight quarters, holdings, events, claims and a primer added so every section has
data): every check a DocSpec answers to passes (C1 reproduce, C3, C4, C5, N1-N7, a lead visual for each section), the three agree (C2, the
same counts), every count each prints is the model's, and a section with nothing to show is left out with why. Then each check is shown
to fire on a DocSpec broken on purpose."""
import pytest

from app.theme_engine.contracts import DocSpec
from app.theme_engine.docs import analysis, guide, refs, spec as S, web
from app.theme_engine.lens import claims as CL
from tests.theme_engine import r2b_fixtures as F

GOLDEN = F.golden_slugs()
SYNTH = range(len(F.synthetic()))


def three(model, about=None, primer=None):
    return web.all_three(model, about, None, primer)


def _all_problems(model, docs):
    out = []
    for sp in docs.values():
        out += [(sp.kind, f.code, f.subject, f.message) for f in S.check(sp, model) if f.severity in ("P0", "P1")]
    out += [("parity", f.code, f.subject, f.message) for f in S.parity(list(docs.values()))]
    return out


@pytest.mark.parametrize("slug", GOLDEN)
def test_every_golden_theme_makes_three_documents_that_pass_every_check(slug):
    model, about = F.golden(slug)
    docs = three(model, about)
    assert _all_problems(model, docs) == []
    assert [s.id for s in docs["analysis"].sections] == [s.id for s in docs["web"].sections]
    assert docs["analysis"].sections[0].kind == "cover" and docs["guide"].sections[0].kind == "cover"


@pytest.mark.parametrize("i", SYNTH)
def test_every_synthetic_theme_shows_every_section_and_passes_every_check(i):
    name, model = F.synthetic()[i]
    docs = three(model, None, F.primer_for(model))
    assert _all_problems(model, docs) == [], name
    kinds = {s.kind for s in docs["analysis"].sections}
    # (changed on purpose, design, 13 Dec: the findings open the deck on the cover, the legend is in the appendix and the questions are with
    # the claims, so there is no how-to-read or findings page; a part has a page of its own from OWN_MIN companies counted)
    from app.theme_engine.docs.sections.chain import OWN_MIN
    want = {"cover", "value_chain", "sector_lens", "economics", "size_valuation", "quarter", "balance", "price", "ownership", "claims", "events",
            "appendix"} | ({"layer"} if any(len(x.members) >= OWN_MIN for x in model.layers) else set())
    assert want <= kinds, (name, docs["analysis"].omitted)
    # (changed on purpose, deck241: the deck opens on the map of its companies' value, each finding beside the page it is about; the web
    # page opens on the findings as before, and the deck prints every one of them)
    assert {b.id for b in docs["analysis"].sections[0].blocks} == {"value_map"}
    assert "findings" in {b.id for b in docs["web"].sections[0].blocks}
    assert any(b.id.startswith("finding:") for s in docs["analysis"].sections for b in s.blocks), name
    # (changed on purpose, design, 13 Dec, round 2: the guide at 12-15 chart-led pages: the rules are on the drivers' page, the glossary
    # on the questions' page, each still shown)
    assert {"cover", "money_flow", "lanes", "earns", "numbers", "costs", "drivers", "industry_figures", "claims", "questions"} <= \
        {s.kind for s in docs["guide"].sections}, (name, docs["guide"].omitted)
    assert {"rules", "glossary"} <= {b.id for s in docs["guide"].sections for b in s.blocks}, name


@pytest.mark.parametrize("src", ["golden", "synthetic"])
def test_every_count_is_the_same_on_the_deck_the_guide_and_the_page(src):
    cases = [F.golden(s) for s in GOLDEN] if src == "golden" else [(m, None) for _, m in F.synthetic()]
    for model, about in cases:
        docs = three(model, about, F.primer_for(model) if src == "synthetic" else None)
        counts = [d.counts for d in docs.values()]
        assert counts[0] == counts[1] == counts[2]
        assert counts[0]["members"]["value"] == model.aggregates["theme:members:count"].value
        tw, rk = CL.select(model.claims, CL.day_of(model), model.header.region)
        assert (counts[0]["tailwinds"]["value"], counts[0]["risks"]["value"]) == (len(tw), len(rk))
        # every count any of them prints (a ref'd count, anywhere) prints one string
        seen: dict = {}
        for d in docs.values():
            for where, text, ref, _ in S.printed(d):
                if ref and ref != "name:" and refs.resolve(model, ref).kind == "count":
                    assert seen.setdefault(ref, text) == text, (ref, where)
        # the claims shown are the same claims on every surface that shows them
        shown = []
        for d in docs.values():
            for s in d.sections:
                for b in s.blocks:
                    if b.meta.get("claims"):
                        shown.append([i["claim"]["text"] for i in b.meta["items"]])
        assert all(x == shown[0] for x in shown)


@pytest.mark.parametrize("i", SYNTH)
def test_a_section_leads_with_a_visual_and_every_visual_says_how_to_read_it(i):
    _, model = F.synthetic()[i]
    for d in three(model, None, F.primer_for(model)).values():
        for s in d.sections:
            assert s.headline and s.blocks
            if s.kind not in S.NO_LEAD_VISUAL:
                assert s.blocks[0].visual and s.blocks[0].kind in S.VISUAL_KINDS, (d.kind, s.id)
            for b in s.blocks:
                if b.visual:
                    assert b.how_to_read and not S.numbers_in(b.how_to_read), (s.id, b.id)


def test_a_part_without_figures_and_a_document_without_a_primer_say_what_they_left_out():
    model, about = F.golden(GOLDEN[0])
    g = guide.build(model, None, about)
    left = {o["kind"] for o in g.omitted}
    # (changed on purpose, design, 13 Dec, round 2: where the money goes and what moves the industry lead with the model's own charts, the
    # margin bridge and five years of revenue, so without a primer they are left out only when the model has no such chart either)
    assert {"money_flow", "earns", "rules", "glossary"} <= left
    shown = {s.kind for s in g.sections}
    assert all(k in shown or k in left for k in ("costs", "drivers"))
    assert all(o["why"] for o in g.omitted)


def test_the_guide_reads_the_family_by_revenue():
    for _, model in F.synthetic():
        g = guide.build(model, F.primer_for(model))
        tiles = next(b for s in g.sections if s.kind == "numbers" for b in s.blocks if b.kind == "kpi_tiles")
        assert tiles.meta["family"] == model.lens.family


# ---------- each check fires on a document broken on purpose ----------
def _doc():
    _, model = F.synthetic()[0]
    return model, analysis.build(model, None)


def _first(spec: DocSpec, pred):
    for s in spec.sections:
        for b in s.blocks:
            if pred(b):
                return s, b
    raise AssertionError("no such block")


def codes(model, spec):
    return {f.code for f in S.check(spec, model)}


def test_c1_catches_a_cell_that_does_not_reproduce_and_a_number_with_no_id():
    model, spec = _doc()
    assert codes(model, spec) == set()
    bad = spec.model_copy(deep=True)
    _, b = _first(bad, lambda b: b.kind == "table" and b.rows)
    cell = next(c for c in b.rows[0]["cells"].values() if c.get("ref"))
    cell["text"] = cell["text"] + "0"
    assert "C1" in codes(model, bad)
    bad = spec.model_copy(deep=True)
    bad.sections[0].blocks[0].how_to_read += " About 40 companies."
    assert "C1" in codes(model, bad)


def test_c3_catches_a_series_headline_that_is_not_the_last_point():
    model, spec = _doc()
    bad = spec.model_copy(deep=True)
    sec = next(s for s in bad.sections if s.kind == "economics")
    first = model.series["theme:ebitda:series"].points[0]
    sec.headline_spans = [{"text": refs.display(model, f"theme:ebitda:series@{first.label}"), "ref": f"theme:ebitda:series@{first.label}"}]
    assert "C3" in codes(model, bad)


def test_c4_catches_counts_that_differ_and_c2_a_string_that_differs_between_surfaces():
    model, spec = _doc()
    bad = spec.model_copy(deep=True)
    bad.counts["members"]["text"] = "99"
    assert "C4" in codes(model, bad)
    w = web.build(model).model_copy(deep=True)
    _, b = _first(w, lambda b: b.kind == "table" and b.rows)
    next(c for c in b.rows[0]["cells"].values() if c.get("ref"))["text"] = "x"
    assert "C2" in {f.code for f in S.parity([spec, w])}


def test_c5_catches_a_chart_whose_members_are_not_its_tables_less_its_drops():
    model, spec = _doc()
    bad = spec.model_copy(deep=True)
    _, b = _first(bad, lambda b: b.visual and b.meta.get("table") and b.meta.get("members"))
    b.meta["members"] = b.meta["members"][1:]
    assert "C5" in codes(model, bad)


def test_n1_n2_n3_catch_figures_in_ai_words_a_former_name_and_cut_text():
    model, spec = _doc()
    bad = spec.model_copy(deep=True)
    _, b = _first(bad, lambda b: b.kind == "icons")
    b.meta["items"].append({"key": "x", "text": S.text_cell("Margins rose for two-thirds of the companies.", ai=True)})
    assert "N1" in codes(model, bad)
    sym = sorted(model.companies)[0]
    renamed = model.model_copy(deep=True)
    renamed.companies[sym].company.former_names = ["Oldco Dyestuffs"]
    bad = spec.model_copy(deep=True)
    bad.sections[1].blocks[-1].rows[0]["spans"] = [{"text": "Oldco Dyestuffs leads the part."}]
    assert "N2" in codes(renamed, bad)
    bad.sections[1].blocks[-1].rows[0]["spans"] = [{"text": "It leads the part and the"}]
    assert "N3" in codes(model, bad)


def test_n5_and_n7_catch_an_unlisted_source_and_unbalanced_claims_and_l6_a_section_with_no_lead_visual():
    model, spec = _doc()
    bad = spec.model_copy(deep=True)
    _, b = _first(bad, lambda b: b.meta.get("claims"))
    b.meta["items"][0]["source"] = {"outlet": "LinkedIn", "url": "https://linkedin.com/x"}
    assert "N5" in codes(model, bad)
    b.meta["items"] = [i for i in b.meta["items"] if i["side"] == "tailwind"]
    assert "C4" in codes(model, bad)
    bad = spec.model_copy(deep=True)
    sec = next(s for s in bad.sections if s.kind == "economics")
    # (changed on purpose, design, 13 Dec: the economics page may end on a picture; its table is put first to make it lead without one)
    sec.blocks = [b for b in sec.blocks if not b.visual] + [b for b in sec.blocks if b.visual]
    assert "L6" in codes(model, bad)
    assert CL.balance_problem([1, 2, 3], [1], {"tailwinds": 6, "risks": 5})
