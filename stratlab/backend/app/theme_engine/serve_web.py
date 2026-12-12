"""The v2 web page of a theme (plan 3.5, release 2 builder C): what `/theme-dive` adds under the THEME_ENGINE mode "v2" (serve.py):
{"header", "docspec_web", "scenes"}, which the page's DocSpecView renders generically (frontend/src/components/theme/).

- docspec_web: the web DocSpec builder B's docs/web.py makes from the model (`build(model) -> DocSpec`), as JSON;
- scenes: each visual block's scene at the two width classes (tokens.json `width_classes`), {block id: {"wide": scene, "narrow": scene}},
  as builder A's layout/scene.py writes it (Scene.to_dict): the page draws them as inline SVG, never measuring or laying out itself;
- header: the model's header (name, region, dates, engine version), without its input hashes.

A visual block names its visual by its kind (VISUALS), or `meta["viz"]` ("<viz module>.<function>"), and carries the visual's data in
`meta["args"]` (the viz function's own keywords: share_bars {"items"}, layer_bars {"layers"}, seasonality {"quarters"}, kpi_tiles {"tiles"},
value_chain {"stages"}, money_flow {"items", "flows"}); its height in `meta["h"]` (inches) or `min_h`. A visual block with no args, or of a
kind no visual draws, gets no scene: the page shows its rows instead.

Before anything is served, the documents' gates run (gates/run.run_docs: C1-C6 on the web page, and with the analysis and guide documents
when docs/ has them, P1-P2; L1-L9 on the scenes). A page with a P0 is not served: the last page that passed is (kept under stage "docspec"),
else none, and the dive says why ("engine_web_fallback"), so the page shows the v1 cards. builder A's and B's modules are imported when a
page is built, so this module loads in a checkout without them (`NotReady`)."""
from __future__ import annotations

from typing import Any, Callable

from .contracts import Contract, ThemeModel, to_json

VISUALS = {
    "share_bars": ("bars", "share_bars"),
    "layer_bars": ("bars", "layer_bars"),
    "seasonality": ("bars", "seasonality"),
    "kpi_tiles": ("tiles", "kpi_tiles"),
    "value_chain": ("flow", "value_chain"),
    "money_flow": ("flow", "money_flow"),
}
DEFAULT_H = 3.0
WIDTH_CLASSES = {"wide": 12.133, "narrow": 5.0}      # tokens.json's, used only until layout/tokens.py is in the build


class NotReady(Exception):
    """A module the v2 page needs (docs/web.py, viz/, layout/) is not in this build."""


def _json(x: Any) -> dict:
    return to_json(x) if isinstance(x, Contract) else dict(x)


def doc_builders() -> dict[str, Callable[[ThemeModel], Any]]:
    """The DocSpec builders docs/ has ({"web" | "analysis" | "guide": build(model)}); the web one is required."""
    import importlib
    out = {}
    for kind in ("web", "analysis", "guide"):
        try:
            mod = importlib.import_module(f"{__package__}.docs.{kind}")
        except ImportError:
            continue
        fn = getattr(mod, "build", None)
        if callable(fn):
            out[kind] = fn
    return out


def width_classes() -> dict[str, float]:
    try:
        from .layout import tokens
        return dict(tokens.WIDTH_CLASSES)
    except ImportError:
        return dict(WIDTH_CLASSES)


def visual_of(block: dict) -> Callable | None:
    meta = block.get("meta") or {}
    name = meta.get("viz") or block.get("kind") or ""
    mod_fn = VISUALS.get(name) or (tuple(name.split(".", 1)) if "." in name else None)
    if mod_fn is None:
        return None
    import importlib
    try:
        mod = importlib.import_module(f"{__package__}.viz.{mod_fn[0]}")
    except ImportError as e:
        raise NotReady(f"viz.{mod_fn[0]}") from e
    return getattr(mod, mod_fn[1], None)


def scene_for(block: dict) -> dict | None:
    """The block's scene at each width class, or None when it is not a drawable visual."""
    meta = block.get("meta") or {}
    args = meta.get("args")
    if not block.get("visual") or not isinstance(args, dict):
        return None
    fn = visual_of(block)
    if fn is None:
        return None
    h = float(meta.get("h") or block.get("min_h") or DEFAULT_H)
    kw: dict[str, Any] = {"title": block.get("title") or "", "vid": block.get("id") or block.get("kind")}
    if block.get("how_to_read"):
        kw["how"] = block["how_to_read"]
    return {cls: fn(**args, w=w, h=h, **kw).to_dict() for cls, w in width_classes().items()}


def scenes_of(web: dict) -> dict[str, dict]:
    out = {}
    for sec in web.get("sections") or []:
        for b in sec.get("blocks") or []:
            got = scene_for(b)
            if got is not None:
                out[b.get("id") or f"{sec.get('id')}:{b.get('kind')}"] = got
    return out


def header_of(model: ThemeModel) -> dict:
    h = to_json(model.header)
    h.pop("input_hashes", None)
    return h


def page(model: ThemeModel, builders: dict | None = None, resolver=None) -> dict:
    """{"header", "docspec_web", "scenes", "report"} for the model; NotReady without docs/web.py. `report` is the documents' GateReport."""
    from .gates.run import run_docs
    builders = doc_builders() if builders is None else builders
    if "web" not in builders:
        raise NotReady("docs.web")
    docs = {k: _json(fn(model)) for k, fn in builders.items()}
    scenes = scenes_of(docs["web"])
    report = run_docs(model, docs, scenes=scenes, resolver=resolver)
    return {"header": header_of(model), "docspec_web": docs["web"], "scenes": scenes, "report": report}


def _lkg_key(r: str, tid: str) -> list[str]:
    return ["web-lkg", r, tid]


def with_page(dive: dict, model: ThemeModel, r: str, tid: str, store, builders: dict | None = None, resolver=None) -> dict:
    """The dive with the model's web page added when its gates pass; else the last page that passed for this theme; else the dive as it is,
    saying why ("engine_web_fallback": "gates" | "not_ready" | "error"). Never raises: the page then shows the v1 cards."""
    why = ""
    report = None
    try:
        got = page(model, builders, resolver)
        report = got.pop("report")
        if report.passed:
            store.put("docspec", _lkg_key(r, tid), {**got, "grade": report.grade}, label=tid, region=r)
            return {**dive, **got, "engine_mode": "v2", "web_grade": report.grade, "web_counts": report.counts}
        why = "gates"
    except NotReady as e:
        why = "not_ready"
        print("theme engine: no v2 page yet, missing", str(e)[:120])
    except Exception as e:                      # the page never breaks the dive
        why = "error"
        print("theme engine: v2 page not served:", type(e).__name__, str(e)[:160])
    try:
        kept = store.get("docspec", _lkg_key(r, tid))
    except Exception:
        kept = None
    extra = {"web_grade": report.grade, "web_counts": report.counts} if report is not None else {}
    if kept:
        return {**dive, "header": kept["header"], "docspec_web": kept["docspec_web"], "scenes": kept["scenes"], "engine_mode": "v2",
                "engine_web_fallback": "last_known_good", **extra}
    return {**dive, "engine_mode": "v2", "engine_web_fallback": why, **extra}
