"""r2c: the documents' gates on hand-made DocSpecs (plan 5): consistency C1-C6, parity P1-P2, the layout gates' wiring (L1-L9 are builder
A's layout/checks.py), and the grade (score = 100 - 3 x P1 - P2; A >= 95, B >= 85, C >= 70; any P0 is an F)."""
import copy
import sys
import types

from app.theme_engine.contracts import DocSpec, Finding
from app.theme_engine.gates import consistency as C
from app.theme_engine.gates import layout as L
from app.theme_engine.gates import parity as P
from app.theme_engine.gates import run
from tests.theme_engine.r2c_fixtures import FakeRefs, analysis, cell, guide, model, web
from tests.depth210_expect import but_for, others

RES = C.Resolver(FakeRefs)


def codes(fs):
    return sorted((f.code, f.severity) for f in fs)


def docs():
    return {"web": web(), "analysis": analysis(), "guide": guide()}


def test_three_documents_that_agree_with_their_model_pass_with_an_a():
    m = model()
    assert C.check(m, docs(), RES) == [] and P.check(m, docs(), RES) == []
    r = run.run_docs(m, docs(), resolver=RES)
    assert r.passed and r.grade == "A" and r.score == 100 and r.stage == "docs" and r.input_hash.startswith("sha256:")


def test_printed_reads_spans_cells_tiles_and_meta_whatever_the_block():
    got = {(p.ref, p.text, p.headline) for p in C.printed(web())}
    assert ("theme:pe:series@Mar 2026", "38.2x", True) in got
    assert ("co:B:revenue", "120.0", False) in got and ("layer:rac:revenue:sum", "300.0", False) in got
    # a contract works as well as its JSON (only the fields this checkout's DocSpec has)
    spec = DocSpec(kind="web", theme_id="t", sections=[])
    assert C.printed(spec) == []


def test_c1_a_number_that_its_id_does_not_reproduce_or_with_no_id_is_a_p0():
    m, w = model(), web()
    w["sections"][1]["blocks"][1]["rows"][0]["rev"] = cell("101.0", "co:A:revenue")         # the model prints 100.0
    w["sections"][1]["blocks"][1]["rows"][1]["rev"] = "120.0"                                # a numeric cell with no id
    w["sections"][0]["headline_spans"].append({"text": " and 14% growth"})                   # a figure in plain text
    w["sections"][0]["headline_spans"].append({"text": ", prices to 11 Dec 2026, FY26 and Q3"})   # dates and periods are not figures
    w["sections"][0]["blocks"][0]["rows"].append({"label": "x", "value": cell("1.0", "theme:nothing:median")})   # an id not in the model
    fs = C.c1(m, "web", w, RES)
    msgs = " | ".join(f.message for f in fs)
    assert codes(fs) == [("C1", "P0")] * 4, msgs
    assert "'101.0' where co:A:revenue prints '100.0'" in msgs and "'120.0' is printed with no model id" in msgs
    assert "14% growth" in msgs and "theme:nothing:median, which is not in the model" in msgs and "Dec" not in msgs


def test_c2_the_same_id_printed_two_ways_in_one_document():
    w = web()
    w["sections"][1]["headline_spans"][1] = cell("300", "layer:rac:revenue:sum")
    fs = C.c2("web", w)
    assert codes(fs) == [("C2", "P0")] and "'300' at layer-rac/headline" in fs[0].message and "'300.0' at" in fs[0].message


def test_c3_a_series_headline_is_the_series_last_point():
    m, w = model(), web()
    w["sections"][0]["headline_spans"][3] = cell("30.1x", "theme:pe:series@Mar 2025")
    fs = C.c3(m, "web", w)
    assert codes(fs) == [("C3", "P0")] and "not its last point (Mar 2026)" in fs[0].message
    # the same point off the headline (a chart's own axis label) is not a headline
    w = web()
    w["sections"][0]["blocks"][0]["rows"].append({"label": "P/E a year ago", "value": cell("30.1x", "theme:pe:series@Mar 2025")})
    assert C.c3(m, "web", w) == []
    # a block's meta headline is a headline too
    w["sections"][0]["blocks"][0]["meta"] = {"headline": cell("30.1x", "theme:pe:series@Mar 2025")}
    assert codes(C.c3(m, "web", w)) == [("C3", "P0")]


def test_c4_counts_are_the_models():
    m, w = model(), web()
    w["counts"].update({"members": 7, "tailwinds": 3, "layers": 2, "something_else": 9})
    fs = C.c4(m, "web", w, RES)
    assert codes(fs) == [("C4", "P0")] * 2
    assert {f.subject for f in fs} == {"web:counts:members", "web:counts:tailwinds"}
    # without the resolver the claim counts cannot be read: they are not checked (and the report says it is incomplete)
    assert {f.subject for f in C.c4(m, "web", w, C.Resolver(False))} == {"web:counts:members"}


def test_c5_a_charts_members_are_its_tables_minus_declared_exclusions():
    from tests.theme_engine import r2c_fixtures as X
    w = web()
    w["sections"][1]["blocks"][0] = X._chart(members=("A", "B"))
    assert "leaves out C with no declared exclusion" in C.c5("web", w)[0].message
    w["sections"][1]["blocks"][0] = X._chart(members=("A", "B"), excluded=[{"symbol": "C", "why": "no revenue filed"}])
    assert C.c5("web", w) == []
    w["sections"][1]["blocks"][0] = X._chart(members=("A", "B"), excluded=["C"])
    assert "exclusion with no reason: C" in C.c5("web", w)[0].message
    w["sections"][1]["blocks"][0] = X._chart(members=("A", "B", "C", "D"))
    assert "chart shows D, not in its table rac-table" in C.c5("web", w)[0].message
    w["sections"][1]["blocks"][0] = X._chart(members=("A", "B", "C"), excluded=[{"symbol": "C", "why": "x"}])
    assert "both shows and excludes C" in C.c5("web", w)[0].message


def test_c6_the_guides_family_is_chosen_by_revenue_not_by_company_count():
    m, g = model(), guide()
    assert C.family_by_revenue(m) == "components" and C.c6(m, g) == []
    g["header"]["family"] = "durables"          # 3 companies each, but components hold 500 of revenue to 300
    fs = C.c6(m, g)
    assert codes(fs) == [("C6", "P1")] and "by revenue the theme is components" in fs[0].message


def test_p1_a_shared_id_or_count_that_differs_between_documents_is_a_p0():
    m, d = model(), docs()
    d["analysis"]["sections"][0]["headline_spans"][1] = cell("12.30", "theme:ebitda:median")
    d["analysis"]["sections"][0]["blocks"][0]["rows"][0]["value"] = cell("12.30", "theme:ebitda:median")
    d["guide"]["counts"]["members"] = 5
    fs = P.p1(d)
    assert codes(fs) == [("P1", "P0")] * 2
    by = {f.subject: f.message for f in fs}
    assert "web '12.3'" in by["theme:ebitda:median"] and "analysis '12.30'" in by["theme:ebitda:median"] and "guide '12.3'" in by["theme:ebitda:median"]
    assert by["counts:members"] == "the documents count members differently: web 6, analysis 6, guide 5"
    # an id printed by one document only is not parity's (the guide prints no company's revenue)
    d = docs()
    del d["analysis"]
    d["web"]["sections"][1]["blocks"][1]["rows"][0]["rev"] = cell("100", "co:A:revenue")
    assert P.p1(d) == []


def test_p2_the_guides_figures_are_a_subset_of_the_models():
    m, g = model(), guide()
    g["sections"][0]["blocks"][0]["rows"].append({"label": "Room AC units", "value": cell("8.1", "lens:units:2026")})
    g["sections"][0]["blocks"][0]["columns"] = [{"id": "label"}, {"id": "plain", "numeric": True}]
    g["sections"][0]["blocks"][0]["rows"].append({"label": "Share", "plain": "40%"})
    fs = P.p2(m, g, RES)
    assert codes(fs) == [("P2", "P1")] * 2
    assert "lens:units:2026, which the model does not hold" in fs[0].message and "'40%' is a figure the model does not hold" in fs[1].message


def test_the_grade_is_100_less_3_per_p1_less_1_per_p2_and_any_p0_is_an_f():
    def g(p0=0, p1=0, p2=0):
        fs = [Finding(code="X", severity=s) for s, n in (("P0", p0), ("P1", p1), ("P2", p2)) for _ in range(n)]
        r = run.grade(fs)
        return r.score, r.grade, r.passed
    assert g() == (100, "A", True) and g(p1=1) == (97, "A", True) and g(p1=1, p2=2) == (95, "A", True)
    assert g(p1=2) == (94, "B", True) and g(p1=5) == (85, "B", True) and g(p1=5, p2=1) == (84, "C", True)
    assert g(p1=10) == (70, "C", True) and g(p1=10, p2=1) == (69, "F", True)
    assert g(p0=1) == (100, "F", False)


def test_run_docs_grades_the_documents_and_combined_grades_model_and_documents_together():
    m, d = model(), docs()
    d["guide"]["header"]["family"] = "durables"                              # C6 (P1)
    d["guide"]["sections"][0]["blocks"][0]["rows"].append({"label": "u", "value": cell("8.1", "lens:units:2026")})   # P2 (P1) and C1 (P0)
    r = run.run_docs(m, d, resolver=RES)
    assert not r.passed and r.grade == "F" and r.counts == {"P0": 1, "P1": 2, "P2": 0}
    assert [f.code for f in r.findings] == ["C1", "C6", "P2"]                # P0s first
    d = docs()
    d["guide"]["header"]["family"] = "durables"
    r = run.run_docs(m, d, resolver=RES)
    assert r.passed and r.score == 97 and r.grade == "A"
    from app.theme_engine.contracts import GateReport
    model_report = run.grade([Finding(code="F4", severity="P1"), Finding(code="M9", severity="P1")])
    both = run.combined(model_report.model_copy(update={"input_hash": r.input_hash}), r)
    assert both.score == 91 and both.grade == "B" and both.stage == "combined" and both.input_hash == r.input_hash
    assert isinstance(both, GateReport)


def test_without_the_resolver_the_report_says_it_is_incomplete_and_unknown_ids_still_fail():
    m, d = model(), docs()
    r = run.run_docs(m, d, resolver=C.Resolver(False))
    assert r.passed and r.grade == "incomplete" and "C1's reproduce check" in r.incomplete[0]
    d["web"]["sections"][1]["blocks"][1]["rows"][0]["rev"] = cell("999.0", "co:A:revenue")   # not reproduced without the resolver
    d["web"]["sections"][1]["blocks"][1]["rows"][1]["rev"] = cell("1.0", "co:Z:revenue")      # but Z is in no model
    fs = C.c1(m, "web", d["web"], C.Resolver(False))
    assert [f.message for f in fs] == ["'1.0' names co:Z:revenue, which is not in the model"]


def _fake_layout(monkeypatch, calls):
    pkg = types.ModuleType("app.theme_engine.layout")
    checks = types.ModuleType("app.theme_engine.layout.checks")
    scene = types.ModuleType("app.theme_engine.layout.scene")

    class Scene:
        def __init__(self, d):
            self.d = d

        @classmethod
        def from_dict(cls, d):
            return cls(d)

    def check(pages, pagination, required):
        calls.append(("check", len(pages), tuple(required)))
        return [Finding(code="L8", severity="P1", subject="appendix", message="required section missing")]

    def check_scene(sc, subject):
        calls.append(("scene", subject, sc.d["id"]))
        return [Finding(code="L1", severity="P0", subject=subject, message="x")] if sc.d.get("bad") else []
    scene.Scene, checks.check, checks.check_scene = Scene, check, check_scene
    pkg.checks, pkg.scene = checks, scene
    monkeypatch.setitem(sys.modules, "app.theme_engine.layout", pkg)
    monkeypatch.setitem(sys.modules, "app.theme_engine.layout.checks", checks)
    monkeypatch.setitem(sys.modules, "app.theme_engine.layout.scene", scene)


def test_the_layout_gate_runs_builder_as_checks_on_pages_and_on_each_web_width_class(monkeypatch):
    calls = []
    _fake_layout(monkeypatch, calls)
    assert L.available() and L.incomplete_notes() == []
    sc = {"w": 5.0, "h": 3.0, "items": [], "id": "s"}
    fs = L.check(pages=[sc, sc], required=["appendix"], scenes={"rac-share": {"wide": sc, "narrow": {**sc, "bad": True}}})
    assert calls == [("check", 2, ("appendix",)), ("scene", "web:rac-share:wide", "s"), ("scene", "web:rac-share:narrow", "s")]
    assert codes(fs) == [("L1", "P0"), ("L8", "P1")]
    assert [f.subject for f in fs if f.code == "L1"] == ["web:rac-share:narrow"]
    r = run.run_docs(model(), docs(), scenes={"rac-share": {"wide": sc, "narrow": {**sc, "bad": True}}}, resolver=RES)
    assert r.grade == "F" and [f.code for f in r.findings] == ["L1"]


def test_without_layout_the_gate_runs_nothing_and_says_so(monkeypatch):
    monkeypatch.setitem(sys.modules, "app.theme_engine.layout", None)       # an import of it fails, as in a checkout without layout/
    assert not L.available() and L.check(pages=[{}]) == [] and "L1-L9 were not run" in L.incomplete_notes()[0]
    r = run.run_docs(model(), docs(), scenes={"x": {"wide": {}}}, resolver=RES)
    assert r.grade == "incomplete" and r.passed


def test_the_real_layout_checks_when_this_build_has_them():
    """With builder A's layout/ merged, a planted text under the 11 pt floor in a web scene is an L2; before, the gate says it is incomplete."""
    sc = {"w": 5.0, "h": 2.0, "kind": "share_bars", "id": "v", "title": "", "how_to_read": "", "dropped": [], "collisions": [], "overflow": [],
          "meta": {}, "bg": None,
          "items": [{"t": "text", "x": 0.1, "y": 0.1, "w": 4.0, "h": 0.3, "lines": ["Tiny"], "size": 8, "color": "1D1B17", "bold": False,
                     "head": False, "align": "left", "role": "label", "group": "", "widths": [0.3]}]}
    if L.available():
        assert ("L2", "P0") in codes(L.check(scenes={"v": {"wide": sc}}))
    else:
        assert L.check(scenes={"v": {"wide": sc}}) == [] and L.incomplete_notes()
    assert copy.deepcopy(sc) == sc


def test_on_builder_bs_documents_the_gates_run_bs_checks_and_add_parity_c2_and_c6():
    """B's three documents for a synthetic theme (docs/web.all_three) pass every gate; a KPI tile the analysis deck prints differently from
    the page is P1, C1 (B's) and C2 (the same id twice in the deck), and a guide reading the wrong family is C6."""
    from app.theme_engine.contracts import to_json
    from app.theme_engine.docs import web
    from tests.theme_engine import r2b_fixtures as F
    _name, m = F.synthetic()[0]
    docs = {k: to_json(v) for k, v in web.all_three(m, None, None, F.primer_for(m)).items()}
    r = but_for(run.run_docs(m, docs))   # (changed on purpose, depth210: D24 lists a sector page with figures for under half of its measures; all else as before)
    assert r.passed and r.counts == {"P0": 0, "P1": 0, "P2": 0}, [(f.code, f.subject, f.message) for f in r.findings]
    assert C.guide_family(docs["guide"]) == m.lens.family
    bad = copy.deepcopy(docs)
    sec = next(s for s in bad["analysis"]["sections"] if s["id"] == "cover")
    tile = sec["blocks"][0]["meta"]["tiles"][0]["value"]
    tile["text"] = tile["text"] + "0"
    fs = run.run_docs(m, bad).findings
    assert {"P1", "C1", "C2"} <= {f.code for f in fs} and any(f.code == "P1" and f.subject == tile["ref"] for f in fs)
    # B's walk reads the tile's value cell since 69a7848c: its C1 names it, and this module's reproduce check adds no second finding
    # (changed on purpose, ov252: B's C1 names its document first, as this module's do, so "no second finding" is counted, not read from the subject)
    got = [f for f in fs if f.code == "C1" and tile["ref"] in f.refs]
    assert len(got) == 1 and got[0].subject.startswith("analysis:cover")
    bad = copy.deepcopy(docs)
    other = next(x.def_.family for x in m.layers if x.def_.family and x.def_.family != C.family_by_revenue(m)) if \
        len({x.def_.family for x in m.layers if x.def_.family}) > 1 else "elsewhere"
    bad["guide"]["header"]["family"] = other
    assert [f.code for f in others(run.run_docs(m, bad).findings)] == ["C6"]
