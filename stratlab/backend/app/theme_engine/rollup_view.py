"""Admin → Decks and library → A theme's companies (cdeck4a, company plan 5.4, phase 4): a kept theme's "which companies in this theme carry these" and
its hidden trends, for COMPANY_FLAGS_AUDIENCE (admin only until the owner widens it after a lawyer's read). Nothing is published,
switched or kept here, and no served document changes: users' theme decks and pages are built from the model alone, as before.

- GET /admin/theme-engine/rollup?region=&q=: the theme's engine model (the publish pointer, else the last shadow build), its counted
  members' stored company flag sets (company_engine/flagsets: never a filing), the roll-up and trends as JSON (`summary`), and the admin
  variant's gate grade (the analysis deck laid out and the web page, gates/run.run_docs on the overlaid model).
- GET /admin/theme-engine/rollup/deck?region=&q=&format=pdf|pptx: the admin variant of the analysis deck, with the roll-up's pages."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from .. import engine_watch
from .contracts import to_json

PART = "companies' checks (Admin)"            # its name in engine_watch


def company_url(region: str, sym: str) -> str:
    from .docs.sections.rollup import company_url as cu
    return cu(region, sym)


def summary(model, sets: dict, trends=None) -> dict[str, Any]:
    """The roll-up as plain data from the overlaid model (model/rollup.overlay): what the panel and the X-ray read. Pure."""
    from .docs import refs
    from .lens.insights import counted_of
    from .narrative import text as T
    from .narrative.text import short_name
    where = counted_of(model)
    r = model.header.region
    layers = {x.def_.id: x.def_.name for x in model.layers}
    agg = model.aggregates

    def name(s):
        mc = model.companies.get(s)
        return short_name(mc.company.name) if mc else s

    def co(s):
        return {"symbol": s, "name": name(s), "url": company_url(r, s), "layer": where.get(s, ""), "layer_name": layers.get(where.get(s, ""), "")}
    checks = []
    for k, a in sorted(agg.items()):
        if k.startswith("rollup:check:") and k.endswith(":companies:count"):
            cid = k.split(":")[2]
            checks.append({"id": cid, "name": a.extra.get("name") or cid, "count": int(a.value or 0), "of": a.of,
                           "companies": [co(s) for s in a.members],
                           "by_layer": {lid: int(agg[f"rollup:check:{cid}:layer:{lid}"].value or 0) for lid in layers
                                        if f"rollup:check:{cid}:layer:{lid}" in agg}})
    checks.sort(key=lambda c: (-c["count"], c["name"]))
    pos = [{"id": k.split(":")[2], "name": a.extra.get("name") or k.split(":")[2], "count": int(a.value or 0), "companies": [co(s) for s in a.members]}
           for k, a in sorted(agg.items()) if k.startswith("rollup:positive:") and k.endswith(":companies:count")]
    lrows = [{"id": lid, "name": layers[lid], "decks": int(agg[f"rollup:layer:{lid}:decks"].value or 0),
              "counted": agg[f"rollup:layer:{lid}:decks"].of, "carry": int(agg[f"rollup:layer:{lid}:carry"].value or 0)}
             for lid in layers if f"rollup:layer:{lid}:decks" in agg]
    comps = []
    for s in sorted(sets, key=lambda s: (-len([f for f in sets[s].get("flags") or [] if f.get("stands_out")]), name(s))):
        if s not in where:
            continue
        fs = sets[s]
        comps.append({**co(s), "built_at": fs.get("built_at") or "", "checks_run": fs.get("checks_run") or 0,
                      "stand_out": [{"id": f["id"], "name": f.get("name") or f["id"], "period": f.get("period") or ""}
                                    for f in fs.get("flags") or [] if f.get("stands_out")],
                      "positives": [{"id": p["id"], "name": p.get("name") or p["id"]} for p in fs.get("positives") or []]})
    tr = []
    for ins in (getattr(trends, "insights", None) or []):
        spans = T.fill(ins.text, model)
        if spans:
            tr.append({"id": ins.id, "text": T.joined(spans) + ".", "refs": list(ins.data_refs),
                       "companies": [co(s) for s in (getattr(trends, "named", {}) or {}).get(ins.id) or []]})
    dk = agg.get("rollup:decks")
    return {"region": r, "theme_id": model.header.theme_id, "name": model.header.name,
            "counted": dk.of if dk is not None else len(where), "decks": int(dk.value or 0) if dk is not None else 0,
            "carry": int((agg.get("rollup:carry").value or 0)) if agg.get("rollup:carry") is not None else 0,
            "checks": checks, "positives": pos, "layers": lrows, "companies": comps, "trends": tr,
            "display": {k: refs.display(model, k) for k in ("rollup:decks", "rollup:carry") if k in agg}}


def engine_model(store, r: str, tid: str):
    """(model, how it was kept, grade) from the publish pointer, else the last background build's; (None, "", None) when none is kept.
    (admin209: moved here from compare_view.py, the retired comparison with v1, whose only other reader is this roll-up.)"""
    from .contracts import model_from_json
    ptr = store.published(r, tid)
    if ptr and (got := store.get_model(ptr["model_key"])) is not None:
        return model_from_json(got), "published", ptr.get("grade")
    sh = store.get("gates", [f"shadow:{r}:{tid}"])
    if sh and (got := store.get_model(sh.get("model_key") or "")) is not None:
        return model_from_json(got), "shadow", ((sh.get("report") or {}).get("grade"))
    return None, "", None


def _model(store, r: str, q: str):
    from . import serve
    tid = serve.theme_id(q, {"_library": q})
    model, how, grade = engine_model(store, r, tid)
    return tid, model, how, grade


def _about(r: str, q: str, model) -> dict:
    try:
        from . import serve
        about, _primer = serve.words_for(r, q, {"_library": q}, model, serve._readers(r, q))
        return about
    except Exception as e:                  # the companies' blurbs are words only: the roll-up is drawn without them
        print("theme roll-up: companies' words not read:", type(e).__name__, str(e)[:120])
        return {}


def view(r: str, q: str, store=None, reader=None, about: dict | None = None, gate: bool = True, audience: str = "admin") -> dict:
    from .model import rollup
    if store is None:
        from .store import Store
        store = Store()
    tid, model, how, grade = _model(store, r, q)
    if model is None:
        return {"state": "no_model", "region": r, "q": q, "theme_id": tid}
    sets = rollup.read_sets(model, reader, store)
    docs = rollup.documents(model, sets, about if about is not None else _about(r, q, model), audience=audience)
    if docs.get("trends") is None:
        return {"state": "not_allowed", "region": r, "q": q, "theme_id": tid}
    out = {"state": "built", "q": q, "kept": how, "grade": grade, **summary(docs["model"], sets, docs["trends"]),
           "omitted": [o for o in to_json(docs["analysis"]).get("omitted") or [] if o.get("kind") in ("carriers", "member_trends")]}
    if gate:
        try:
            from . import serve_web
            from .gates import run
            js = {"analysis": to_json(docs["analysis"]), "web": to_json(docs["web"])}
            rep = run.run_docs(docs["model"], js, scenes=serve_web.scenes_of(js["web"]), paged=("analysis",))
            out["gate"] = {"grade": rep.grade, "score": rep.score, "counts": rep.counts,
                           "findings": [f.model_dump() for f in rep.findings][:40]}
            engine_watch.graded("theme", r, tid, model.header.name, {**engine_watch.of_findings(rep.findings), "passed": rep.passed}, part=PART)
        except Exception as e:
            out["gate"] = {"error": f"{type(e).__name__}: {str(e)[:160]}"}
            engine_watch.crashed("theme", r, tid, model.header.name, e, part=PART)
    return out


def deck(r: str, q: str, fmt: str, store=None, reader=None, about: dict | None = None) -> bytes | None:
    from . import files
    from .model import rollup
    if store is None:
        from .store import Store
        store = Store()
    tid, model, _how, _grade = _model(store, r, q)
    if model is None:
        return None
    try:
        sets = rollup.read_sets(model, reader, store)
        docs = rollup.documents(model, sets, about if about is not None else _about(r, q, model))
        from .. import engine_door as D
        try:
            pages, _left = files.checked_pages(docs["model"], "analysis", to_json(docs["analysis"]), None)
        except D.Refused as e:
            D.tell("theme", r, tid, model.header.name, e.findings, PART)
            raise HTTPException(503, "The roll-up deck is being checked: it did not pass the last check. Its reasons are in Admin.") from e
        return D.checked(files.draw(pages, fmt, f"{model.header.name}: theme deep dive, with the companies' checks"))
    except HTTPException:
        raise
    except Exception as e:
        engine_watch.crashed("theme", r, tid, model.header.name, e, part=PART)
        raise


router = APIRouter(prefix="/admin/theme-engine", tags=["admin"])


def _admin():
    from ..admin import admin_profile
    return admin_profile


@router.get("/rollup")
def rollup_route(region: str, q: str, _=Depends(_admin())):
    return view(region.upper(), q)


@router.get("/rollup/deck")
def rollup_deck_route(region: str, q: str, format: str = "pdf", _=Depends(_admin())):
    if format not in ("pdf", "pptx"):
        raise HTTPException(400, "format is pdf or pptx")
    body = deck(region.upper(), q, format)
    if body is None:
        raise HTTPException(404, "No engine model is kept for this theme.")
    from .files import MIME
    name = f"{q.replace(' ', '-').lower()}-rollup.{format}"
    from ..engine_door import answer
    return answer(body, MIME[format], name)
