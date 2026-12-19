"""r2c: Admin → Library's engine comparison reads what is kept (the v1 dive, the published or shadow model) and never builds or publishes."""
import copy

from app.theme_engine import compare_view as V
from app.theme_engine import compat, serve, store
from tests.theme_engine.test_r1b_engine import built, theme


def kept_model():
    mem, comps, pages = theme()
    st = store.Store(store.MemoryBackend())
    b = built(mem, comps, pages, st)
    serve.keep(b, st, "IN", "batteries")
    return st, b


def test_the_comparison_sets_the_v1_dive_beside_the_engines_figure_by_figure_and_layer_by_layer():
    st, b = kept_model()
    v1 = copy.deepcopy(compat.model_to_dive(b.model, "IN"))
    v1["members"] = 7
    v1["sections"]["medians"]["ebitda"] = {"median": 99.0, "n": 6}
    v1["chain"]["rows"].append({"layer": "Old layer", "n": 2, "revenue": 10.0})
    got = V.view("IN", "Batteries", "", st, v1_reader=lambda r, q, label: {"dive": v1, "at": 1.0}, builders={})
    rows = {x["key"]: x for x in got["rows"]}
    # (changed on purpose, rm199: v2 is the default mode)
    assert got["theme_id"] == "batteries" and got["mode"] == "v2" and got["v1"]["at"] == 1.0
    assert got["v2"]["kept"] == "published" and got["v2"]["grade"] == b.report.grade
    assert rows["members"] == {"key": "members", "label": "Companies counted", "v1": 7, "v2": 6, "same": False}
    assert rows["ebitda"]["v1"] == 99.0 and not rows["ebitda"]["same"] and rows["with_figures"]["same"]
    assert {x["layer"]: x["only"] for x in got["layers"]}["Old layer"] == "v1"
    assert all(x["only"] == "" for x in got["layers"] if x["layer"] != "Old layer")
    assert got["web"] == {"state": "not_ready", "missing": "docs.web"}


def test_with_no_kept_model_or_dive_the_comparison_says_so_and_builds_nothing():
    got = V.view("IN", "Batteries", "", store.Store(store.MemoryBackend()), v1_reader=lambda *a: None, builders={})
    assert got["v1"] is None and got["v2"] is None and got["web"] == {"state": "no_model"}
    assert all(x["v1"] is None and x["v2"] is None and x["same"] for x in got["rows"])


def test_the_web_pages_gates_are_summarised_when_docs_can_build_it():
    st, b = kept_model()
    web = {"kind": "web", "theme_id": "batteries", "sections": [{"id": "s", "headline_spans": [{"text": "Up 14% on the year"}], "blocks": []}]}
    got = V.view("IN", "Batteries", "", st, v1_reader=lambda *a: None, builders={"web": lambda m: web})
    w = got["web"]
    # builder B's checks: the figure with no id (C1) and the counts the page does not print (C4)
    assert w["state"] == "built" and w["grade"] == "F" and w["sections"] == 1
    assert {f["code"] for f in w["findings"] if f["severity"] == "P0"} == {"C1", "C4"} and w["counts"]["P0"] == 2


def test_the_route_is_the_owners_and_registered():
    assert [r.path for r in V.router.routes] == ["/admin/theme-engine/compare"]
    src = open("app/main.py", encoding="utf-8").read()
    assert "app.include_router(_engine_compare.router)" in src
