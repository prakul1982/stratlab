"""Admin → Library's engine comparison (release 2, builder C): one theme's v1 dive beside the engine's, for the owner to read before a theme
is switched (plan 9: a theme switches on zero P0s, a grade of B or better and a reasoned membership diff).

GET /admin/theme-engine/compare?region=&q=&label= (owner only) reads only what is kept, never builds:
- v1: the newest dive kept for the theme (theme_routes.latest_dive);
- v2: the theme's published engine model (the publish pointer), else the last shadow build's, as compat.model_to_dive makes its dive, with
  the gate grade it was kept with; and its web page's documents' gates (serve_web.page, when docs/ has the web builder);
- rows: the figures both dives carry, side by side, "same" when they agree to the third decimal; layers: each layer's companies and
  revenue in both;
- switch (release 3, switch.py): the mode the theme is served in and why, v1's and v2's grades and their last findings, the streak towards
  v2, whether it is held or built strictly.
Nothing is published, served or changed from here."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

FIGURES: list[tuple[str, str, tuple]] = [
    ("members", "Companies counted", ("members",)),
    ("with_figures", "Companies with figures", ("with_figures",)),
    ("cap", "Market value, total", ("sections", "size", "total_cap")),
    ("top3", "Top three, share of market value", ("sections", "size", "top3_share")),
    ("ebitda", "EBITDA margin, median", ("sections", "medians", "ebitda", "median")),
    ("net", "Net margin, median", ("sections", "medians", "net", "median")),
    ("roce", "ROCE, median", ("sections", "medians", "roce", "median")),
    ("pe", "P/E, median", ("sections", "valuation", "pe", "median")),
    ("debt_equity", "Debt / equity, median", ("sections", "balance", "debt_equity", "median")),
]


def _at(d: dict | None, path: tuple) -> Any:
    x: Any = d or {}
    for k in path:
        if not isinstance(x, dict):
            return None
        x = x.get(k)
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def _same(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(float(a) - float(b)) < 1e-3


def compare(v1: dict | None, v2: dict | None) -> list[dict]:
    out = []
    for key, label, path in FIGURES:
        a, b = _at(v1, path), _at(v2, path)
        out.append({"key": key, "label": label, "v1": a, "v2": b, "same": _same(a, b)})
    return out


def _layers(d: dict | None) -> dict[str, dict]:
    out = {}
    for row in ((d or {}).get("chain") or {}).get("rows") or []:
        if isinstance(row, dict) and row.get("layer"):
            out[str(row["layer"])] = {"n": row.get("n"), "revenue": row.get("revenue")}
    return out


def layers(v1: dict | None, v2: dict | None) -> list[dict]:
    a, b = _layers(v1), _layers(v2)
    names = list(a) + [n for n in b if n not in a]
    return [{"layer": n, "v1_n": (a.get(n) or {}).get("n"), "v2_n": (b.get(n) or {}).get("n"), "v1_revenue": (a.get(n) or {}).get("revenue"),
             "v2_revenue": (b.get(n) or {}).get("revenue"), "only": "v1" if n not in b else "v2" if n not in a else ""} for n in names]


def engine_model(store, r: str, tid: str):
    """(model, how it was kept, grade) from the publish pointer, else the last shadow build; (None, "", None) when none is kept."""
    from .contracts import ThemeModel
    ptr = store.published(r, tid)
    if ptr and (got := store.get_model(ptr["model_key"])) is not None:
        return ThemeModel.model_validate(got), "published", ptr.get("grade")
    sh = store.get("gates", [f"shadow:{r}:{tid}"])
    if sh and (got := store.get_model(sh.get("model_key") or "")) is not None:
        return ThemeModel.model_validate(got), "shadow", ((sh.get("report") or {}).get("grade"))
    return None, "", None


def web_summary(model, builders=None) -> dict:
    from . import serve_web
    try:
        got = serve_web.page(model, builders)
    except serve_web.NotReady as e:
        return {"state": "not_ready", "missing": str(e)}
    except Exception as e:                       # an admin read never fails on the page
        return {"state": "error", "error": f"{type(e).__name__}: {str(e)[:160]}"}
    rep = got["report"]
    return {"state": "built", "grade": rep.grade, "score": rep.score, "counts": rep.counts, "incomplete": rep.incomplete,
            "findings": [f.model_dump() for f in rep.findings[:40]], "sections": len(got["docspec_web"].get("sections") or []),
            "scenes": len(got["scenes"])}


def switch_of(r: str, tid: str, store) -> dict | None:
    """r3c: the theme's switch-over line (switch.py): the mode served and why, v1's and v2's grades, the streak towards v2 and the last
    findings of each (the store's full lists, else the state's short ones); None when it cannot be read."""
    from . import switch
    try:
        cfg, st = switch.stored(), switch.states()
        out = switch.row(f"{r}:{tid}", st.get(f"{r}:{tid}"), cfg, None, st)
        for side in ("v1", "v2"):
            full = switch.kept_findings(store, r, tid, side)
            if full and out.get(side):
                out[side] = {**out[side], "findings": full.get("findings") or []}
        return out
    except Exception as e:
        print("theme engine: switch line not read:", type(e).__name__, str(e)[:120])
        return None


def view(r: str, q: str, label: str = "", store=None, v1_reader=None, builders=None) -> dict:
    from . import compat, serve
    from .store import Store
    store = store if store is not None else Store()
    tid = serve.theme_id(q, {"_library": q})
    if v1_reader is None:
        from ..intel import theme_routes
        v1_reader = theme_routes.latest_dive
    kept = v1_reader(r, q, label) or {}
    v1 = kept.get("dive") if isinstance(kept.get("dive"), dict) else None
    model, how, grade = engine_model(store, r, tid)
    v2 = compat.model_to_dive(model, r, v1) if model is not None else None
    return {"region": r, "q": q, "theme_id": tid, "mode": serve.served_mode(r, tid), "switch": switch_of(r, tid, store),
            "v1": {"at": kept.get("at"), "as_of": (v1 or {}).get("as_of")} if v1 else None,
            "v2": {"kept": how, "grade": grade, "engine_version": model.header.engine_version, "built_at": model.header.built_at,
                   "prices_as_of": model.header.prices_as_of} if model is not None else None,
            "rows": compare(v1, v2), "layers": layers(v1, v2),
            "web": web_summary(model, builders) if model is not None else {"state": "no_model"}}


router = APIRouter(prefix="/admin/theme-engine", tags=["admin"])


def _admin():
    from ..admin import admin_profile
    return admin_profile


@router.get("/compare")
def compare_route(region: str, q: str, label: str = "", _=Depends(_admin())):
    return view(region.upper(), q, label)
