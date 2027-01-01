"""The v2 web page of a theme (plan 3.5, release 2 builder C): what `/theme-dive` adds under the THEME_ENGINE mode "v2" (serve.py):
{"header", "docspec_web", "scenes"}, which the page's DocSpecView renders generically (frontend/src/components/theme/).

- docspec_web: the web DocSpec builder B's docs/web.py makes from the model (all_three: web, analysis and guide from one run of stages D
  and E), as JSON;
- scenes: each visual block's scene at the two width classes (tokens.json `width_classes`), {block id: {"wide": scene, "narrow": scene}},
  made by builder A's layout/blocks.scene_for and written as layout/scene.py writes it (Scene.to_dict): the page draws them as inline SVG,
  never measuring or laying out itself;
- header: the model's header (name, region, dates, engine version), without its input hashes.

Builder B's visual blocks carry their items in `meta` (docs/spec.py: kpi_tiles {"tiles"}, value_chain {"stages"}, share_bars {"items"},
layer_bars and valuation_dots {"layers"} or {"dots"}, seasonality {"quarters"}, time_line {"points"}, money_flow {"items", "flows"},
ownership_bars {"bars"}, lanes {"lanes"}, nodes {"parts"}, icons and event_line {"items"}), each number beside its display cell; builder A's
layout/blocks.py reads rows in its own shapes. `a_block` maps one onto the other here, and every number a visual prints is the cell's text
(the model's display string), never the visual's own format.

Before anything is served, the documents' gates run (gates/run.run_docs: C1-C6 on the web page, and with the analysis and guide documents
when docs/ has them, P1-P2; L1-L9 on the scenes). A page with a P0 is not served: the last page that passed is (kept under stage "docspec"),
else none, and the dive says why ("engine_web_fallback"), so the page shows the v1 cards. builder A's and B's modules are imported when a
page is built, so this module loads in a checkout without them (`NotReady`)."""
from __future__ import annotations

from typing import Any, Callable

from .. import engine_door as D
from .. import engine_watch, refigured
from .bridge import a_block
from .bridge import adapt as _adapt  # noqa: F401  (the mapping, bridge.py)
from .contracts import Contract, ThemeModel, to_json

WIDTH_CLASSES = {"wide": 12.133, "narrow": 5.0}      # tokens.json's, used only until layout/tokens.py is in the build


class NotReady(Exception):
    """A module the v2 page needs (docs/web.py, layout/blocks.py) is not in this build."""


def _json(x: Any) -> dict:
    return to_json(x) if isinstance(x, Contract) else dict(x)


def doc_builders(about: dict | None = None, primer: dict | None = None) -> dict[str, Callable[[ThemeModel], Any]]:
    """The DocSpec builders docs/ has: {"web", "analysis", "guide"} from one model (docs/web.all_three, stages D and E run once), with the
    companies' stored descriptions (`about`: the company's own words for its blurb) and the guide's kept primer; else each document's own
    build(model); the web one is required."""
    import importlib
    try:
        web = importlib.import_module(f"{__package__}.docs.web")
    except ImportError:
        return {}
    if callable(getattr(web, "all_three", None)):
        memo: dict[int, dict] = {}

        def one(kind):
            def build(model):
                key = id(model)
                if key not in memo:
                    memo.clear()
                    memo[key] = web.all_three(model, about or None, None, primer)
                return memo[key][kind]
            return build
        return {k: one(k) for k in ("web", "analysis", "guide")}
    out = {}
    for kind in ("web", "analysis", "guide"):
        try:
            mod = importlib.import_module(f"{__package__}.docs.{kind}")
        except ImportError:
            continue
        if callable(getattr(mod, "build", None)):
            out[kind] = mod.build
    return out


def width_classes() -> dict[str, float]:
    try:
        from .layout import tokens
        return dict(tokens.WIDTH_CLASSES)
    except ImportError:
        return dict(WIDTH_CLASSES)


def scene_builder() -> Callable:
    """layout/blocks.scene_for(block, width_class) -> Scene (builder A's); NotReady without it."""
    try:
        from .layout import blocks
    except ImportError as e:
        raise NotReady("layout.blocks") from e
    return blocks.scene_for


def scene_for(block: dict, build: Callable | None = None) -> dict | None:
    """The block's scene at each width class (its height follows its content), or None when it is not a visual."""
    if not block.get("visual"):
        return None
    build = build or scene_builder()
    ab = a_block(block)
    return {cls: build(ab, cls).to_dict() for cls in width_classes()}


def scenes_of(web: dict) -> dict[str, dict]:
    out = {}
    build = None
    for sec in web.get("sections") or []:
        for b in sec.get("blocks") or []:
            if not b.get("visual"):
                continue
            build = build or scene_builder()
            got = scene_for(b, build)
            if got is not None:
                out[b.get("id") or f"{sec.get('id')}:{b.get('kind')}"] = got
    return out


def header_of(model: ThemeModel) -> dict:
    h = to_json(model.header)
    h.pop("input_hashes", None)
    return h


def cleared(model: ThemeModel, docs: dict, resolver=None, paged: tuple[str, ...] = ()):
    """ov252 (one door): (the documents as they may be served, the sections left out of each, their GateReport): a section whose figures or words
    fail is left out and said in the report (Z0), the rest checked again (engine_door.cleared); a document that can't be cleared is graded as it is."""
    from .. import engine_door as D
    from .gates.run import _sorted, grade, run_docs

    def look(ds: dict):
        rep = run_docs(model, ds, scenes=scenes_of(ds["web"]), resolver=resolver, paged=paged)
        more = [f for k, d in ds.items() for f in D.spec_faults(k, d)]
        return grade(_sorted(list(rep.findings) + more), rep.incomplete).model_copy(update={"stage": rep.stage, "input_hash": rep.input_hash}) if more else rep
    last: dict = {}

    def check(ds: dict) -> list:
        last["rep"] = look(ds)
        last.setdefault("first", last["rep"])
        return last["rep"].findings
    try:
        got = D.cleared(docs, check)
    except D.Refused:
        return docs, {}, last["first"]
    rep = last["rep"]
    if got.left:
        rep = grade(_sorted(list(rep.findings) + D.note_left(got.left)), rep.incomplete).model_copy(update={"stage": rep.stage, "input_hash": rep.input_hash})
    return got.docs, got.left, rep


def page(model: ThemeModel, builders: dict | None = None, resolver=None) -> dict:
    """{"header", "docspec_web", "scenes", "report", "left"} for the model; NotReady without docs/web.py. `report` is the documents' GateReport,
    `left` the page's sections left out."""
    builders = doc_builders() if builders is None else builders
    if "web" not in builders:
        raise NotReady("docs.web")
    docs = {k: _json(fn(model)) for k, fn in builders.items()}
    docs, left, report = cleared(model, docs, resolver)
    return {"header": header_of(model), "docspec_web": docs["web"], "scenes": scenes_of(docs["web"]), "report": report, "left": left.get("web") or []}


def _lkg_key(r: str, tid: str, variant: str = "all") -> list[str]:
    return ["web-lkg", r, tid] + ([variant] if variant != "all" else [])


def with_page(dive: dict, model: ThemeModel, r: str, tid: str, store, builders: dict | None = None, resolver=None, variant: str = "all") -> dict:
    """The dive with the model's web page added when its gates pass; else the last page that passed for this theme and this plan variant
    ("all", or "gated": made from plan_gate's model, so a viewer never gets a page kept for a plan with more), if today's checks passed it; else the dive as it is,
    saying why ("engine_web_fallback": "gates" | "not_ready" | "error"). Never raises: the page then shows the v1 cards."""
    why = ""
    report = None
    try:
        got = page(model, builders, resolver)
        report, left = got.pop("report"), got.pop("left")
        engine_watch.graded("theme", r, tid, model.header.name, {"counts": report.counts, "passed": report.passed,
                                                                 **engine_watch.of_findings(report.findings)}, part="web page")
        if report.passed:
            store.put("docspec", _lkg_key(r, tid, variant), {**got, "grade": report.grade, "check": D.check_key(), refigured.RULE_KEY: refigured.rule()}, label=tid, region=r)
            if left:
                D.tell("theme", r, tid, model.header.name, [f for f in report.findings if f.code == "Z0"], "web page", left=True)
                got["known_issues"] = D.said(dive.get("known_issues"), left, "web")
            else:
                engine_watch.passed("theme", r, tid, part="web page, a page left out")
            return {**dive, **got, "engine_mode": "v2", "web_grade": report.grade, "web_counts": report.counts}
        why = "gates"
    except NotReady as e:
        why = "not_ready"
        print("theme engine: no v2 page yet, missing", str(e)[:120])
    except Exception as e:                      # the page never breaks the dive
        why = "error"
        engine_watch.crashed("theme", r, tid, model.header.name, e, part="web page")
    try:
        kept = store.get("docspec", _lkg_key(r, tid, variant))
    except Exception:
        kept = None
    kept = kept if (kept or {}).get("check") == D.check_key() else None          # ov252: one an earlier release's checks passed is not served
    kept = None if kept and refigured.outdated(r, kept.get(refigured.RULE_KEY), model.companies) else kept
    extra = {"web_grade": report.grade, "web_counts": report.counts} if report is not None else {}
    if kept:
        return {**dive, "header": kept["header"], "docspec_web": kept["docspec_web"], "scenes": kept["scenes"], "engine_mode": "v2",
                "engine_web_fallback": "last_known_good", **extra}
    return {**dive, "engine_mode": "v2", "engine_web_fallback": why, **extra}
