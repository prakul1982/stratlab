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

from .contracts import Contract, ThemeModel, to_json

DEFAULT_H = 3.0
WIDTH_CLASSES = {"wide": 12.133, "narrow": 5.0}      # tokens.json's, used only until layout/tokens.py is in the build


class NotReady(Exception):
    """A module the v2 page needs (docs/web.py, layout/blocks.py) is not in this build."""


def _json(x: Any) -> dict:
    return to_json(x) if isinstance(x, Contract) else dict(x)


def doc_builders() -> dict[str, Callable[[ThemeModel], Any]]:
    """The DocSpec builders docs/ has: {"web", "analysis", "guide"} from one model (docs/web.all_three, stages D and E run once), else
    each document's own build(model); the web one is required."""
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
                    memo[key] = web.all_three(model)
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


# ---------- builder B's visual blocks as builder A's (docs/spec.py meta shapes -> layout/blocks.py row shapes) ----------
def txt(x: Any) -> str:
    """The printed words of a cell ({"text"}), a list of spans (joined) or a plain value."""
    if x is None:
        return ""
    if isinstance(x, dict):
        return str(x.get("text") or x.get("display") or "")
    if isinstance(x, list):
        return "".join(txt(v) for v in x)
    return str(x)


def num(value: Any, cell: Any) -> dict:
    """A plotted value with the display string the model prints for it (never the visual's own format)."""
    return {"value": value, "text": txt(cell)} if isinstance(cell, dict) and cell.get("text") is not None else {"value": value}


def _range_rows(layers: list[dict]) -> list[dict]:
    return [{"name": txt(x.get("name")), "median": num(x.get("median"), (x.get("cells") or {}).get("median")), "lo": x.get("lo"),
             "hi": x.get("hi"), "n": x.get("n")} for x in layers]


BADGE_MAX = 2          # builder A's icons draw the badge in a small round mark: a number or a two-letter mark, never a word


def _badge(x: Any) -> str:
    t = txt(x).strip()
    return t if 0 < len(t) <= BADGE_MAX else ""


def _items_rows(items: list[dict]) -> list[dict]:
    """icons from any item list: a card's title, its words and a line under it; a short badge (else A numbers the cards). Claims: the tag
    (else the side) as the title, the claim, its citation under it."""
    out = []
    for i in items:
        title = i.get("title") if i.get("title") is not None else i.get("tag")
        if not txt(title) and i.get("side"):
            title = str(i["side"]).capitalize()
        out.append({"title": txt(title), "text": txt(i.get("text") if i.get("text") is not None else i.get("claim")),
                    "sub": txt(i.get("sub") if i.get("sub") is not None else i.get("cite")), "badge": _badge(i.get("badge"))})
    return out


def _adapt(kind: str, meta: dict, title: str) -> tuple[str, list[dict], dict]:
    """(builder A's kind, its rows, its meta) for builder B's visual kind and meta."""
    m = {k: v for k, v in meta.items() if k in ("top_n", "unit", "dp", "cols", "short")}
    if kind == "kpi_tiles":
        return kind, [{"label": txt(t.get("label")), "value": t.get("value"), "sub": txt(t.get("sub")), "series": t.get("series") or []}
                      for t in meta.get("tiles") or []], m
    if kind == "value_chain":
        return kind, [{"name": txt(x.get("name")), "text": txt(x.get("text")), "sub": txt(x.get("sub"))} for x in meta.get("stages") or []], m
    if kind == "share_bars":
        return kind, [{"name": txt(x.get("name")), "value": num(x.get("value"), x.get("cell"))} for x in meta.get("items") or []], m
    if kind == "layer_bars" or (kind == "valuation_dots" and meta.get("layers")):
        return "layer_bars", _range_rows(meta.get("layers") or []), m
    if kind == "valuation_dots":
        return kind, [{"group": "All", "name": txt(x.get("name")), "value": num(x.get("x"), x.get("cell"))} for x in meta.get("dots") or []], m
    if kind == "seasonality":
        return kind, [{"label": txt(q.get("label")), "q": q.get("q"), "value": num(q.get("value"), q.get("cell"))}
                      for q in meta.get("quarters") or []], m
    if kind == "time_line":
        return "time_lines", [{"series": title or "Series", "label": txt(p.get("label")), "value": num(p.get("value"), p.get("cell"))}
                              for p in meta.get("points") or []], m
    if kind == "money_flow":
        return kind, [{"title": txt(x.get("title")), "text": txt(x.get("text"))} for x in meta.get("items") or []], \
            {**m, "flows": [{"a": f.get("a"), "b": f.get("b"), "text": txt(f.get("text"))} for f in meta.get("flows") or []]}
    if kind == "ownership_bars":
        return "ownership", [{"company": txt(b.get("name")), "label": txt(p.get("label")), "value": num(p.get("value"), p.get("cell"))}
                             for b in meta.get("bars") or [] for p in b.get("parts") or []], m
    if kind == "lanes":
        return kind, [{"title": txt(x.get("name")), "sub": txt(x.get("text")), "steps": [{"title": txt(i), "text": ""} for i in x.get("items") or []]}
                      for x in meta.get("lanes") or []], m
    if kind == "nodes":
        return kind, [{"title": txt(x.get("name")), "text": txt(x.get("what")),
                       "sub": ", ".join(txt(p.get("title")) for p in x.get("products") or [])} for x in meta.get("parts") or []], m
    if kind == "event_line":
        return "icons", [{"title": txt(x.get("date")), "text": txt(x.get("name")), "sub": txt(x.get("kind")), "badge": ""}
                         for x in meta.get("items") or []], m
    if kind == "icons":
        return kind, _items_rows(meta.get("items") or []), m
    return kind, [], m


def a_block(block: dict):
    """A web block as builder A's layout/blocks.py reads one (attributes, its row shapes); a block that already has rows is passed as is."""
    from types import SimpleNamespace
    meta = dict(block.get("meta") or {})
    kind, rows, m = block.get("kind") or "", list(block.get("rows") or []), meta
    if not rows:
        kind, rows, m = _adapt(kind, meta, block.get("title") or "")
    return SimpleNamespace(kind=kind, id=block.get("id") or kind, rows=rows, meta=m, title=block.get("title") or "",
                           how_to_read=block.get("how_to_read") or "", excluded_note=block.get("excluded_note") or "",
                           min_h=block.get("min_h") or 0.0, priority=block.get("priority") or 0, span=block.get("span") or 12,
                           splittable=False, columns=list(block.get("columns") or []), visual=True)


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
