"""A: every library theme re-validated by the engine, with a per-theme diff report (builder A item 5). It changes no live theme: it builds
each theme's membership, compares it with the membership v1 serves today, and keeps the report for Admin -> Decks and library.

- The library is the shared store's kind "theme" (computed.py): built-in and user-made themes alike, each entry's stored read (`payload`)
  holding the checked map v1 serves.
- v1's membership is read from that map (`v1_membership`): the companies of its AI layers and its official groups as v1 places them, each
  core when the map's check confirmed it (v1's "verified"), else unconfirmed. It is the baseline the diff is against.
- The report per theme: the counts, who joins and leaves the counted members and why (the new decision's reasons and quote), who moves
  layer, every role change, churn (joined + left over v1's counted), whether the owner should review it (churn above REVIEW_CHURN, owner
  decision 6), the membership gate's findings (gates.membership), the recall gaps and data gaps, and the AI calls made.
- Reports are kept in the store (stage "membership", key ["revalidate", region, theme id]) and summarised under one settings key
  (INDEX_SETTING) for Admin's list. A run is bounded (`limit` themes) and uses the AI only when asked (`ask`)."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from ..contracts import Evidence, LayerDef, Membership, MembershipDecision, to_json
from . import build as build_universe
from . import recall as RC
from .layers import GRAB_BAG, layer_id

REVIEW_CHURN = 0.20
INDEX_SETTING = "theme_engine:revalidate"
RUN_MAX = 60


def v1_membership(region: str, theme: str, m: dict) -> Membership:
    """v1's membership as the map serves it (see the module's note)."""
    from . import theme_id
    layers, decisions, seen = [], [], set()
    for v in m.get("value_chain") or []:
        name = str(v.get("layer") or "")
        if not name:
            continue
        lid = layer_id(name)
        layers.append(LayerDef(id=lid, name=name, order=len(layers)))
        for c in v.get("companies") or []:
            s = str((c or {}).get("ticker") or "").upper()
            if not s or s in seen:
                continue
            seen.add(s)
            ok = bool(c.get("verified")) or c.get("verified") is None and c.get("base") is None
            other = bool(GRAB_BAG.search(name)) and not c.get("what")
            decisions.append(MembershipDecision(symbol=s, role="core" if ok and not other else "unconfirmed", layer_id=lid,
                                                confidence="medium" if ok else "low", decided_by="rule:v1-map",
                                                evidence=[Evidence(kind="description_quote", text=str(c["what"]))] if c.get("what") else []))
    return Membership(theme_id=theme_id(theme, m), region=region, name=str(m.get("sector") or theme), layers=layers, decisions=decisions)


def _counted(mem: Membership) -> dict[str, MembershipDecision]:
    return {d.symbol: d for d in mem.decisions if d.counted() or (d.role == "conglomerate_segment" and d.confidence in ("high", "medium"))}


def diff(before: Membership, after: Membership) -> dict:
    """Joined, left, moved and role changes between two memberships, each with the new decision's reasons and quote."""
    b, a = _counted(before), _counted(after)
    all_a = {d.symbol: d for d in after.decisions}
    all_b = {d.symbol: d for d in before.decisions}
    lname_a = {x.id: x.name for x in after.layers}
    lname_b = {x.id: x.name for x in before.layers}

    def said(d: MembershipDecision | None) -> dict:
        if d is None:
            return {"role": "not a candidate", "why": "not read by the engine (not in the map, its industries or recall)"}
        q = next((e.text for e in d.evidence if e.kind == "description_quote"), "")
        return {"role": d.role, "confidence": d.confidence, "layer": lname_a.get(d.layer_id or "", d.layer_id), "why": "; ".join(d.reasons),
                **({"quote": q} if q else {})}
    joined = [{"symbol": s, **said(all_a[s])} for s in sorted(set(a) - set(b))]
    left = [{"symbol": s, "was": lname_b.get(b[s].layer_id or "", ""), **said(all_a.get(s))} for s in sorted(set(b) - set(a))]
    moved = [{"symbol": s, "from": lname_b.get(b[s].layer_id or "", ""), "to": lname_a.get(a[s].layer_id or "", "")}
             for s in sorted(set(a) & set(b)) if lname_b.get(b[s].layer_id or "", "").lower() != lname_a.get(a[s].layer_id or "", "").lower()]
    roles = [{"symbol": s, "from": all_b[s].role, "to": all_a[s].role, "why": "; ".join(all_a[s].reasons)}
             for s in sorted(set(all_a) & set(all_b)) if all_a[s].role != all_b[s].role]
    churn = (len(joined) + len(left)) / max(1, len(b))
    return {"joined": joined, "left": left, "moved": moved, "role_changes": roles, "churn": round(churn, 3),
            "counted_before": len(b), "counted_after": len(a)}


def report(region: str, theme: str, m: dict, src=None, now: str | None = None, **readers) -> dict:
    """One theme's re-validation report (see the module's note)."""
    from ..gates import membership as GM
    b = build_universe(region, theme, m, src, **readers)
    mem = b.membership
    before = v1_membership(region, theme, m)
    d = diff(before, mem)
    desc = {s: c.about for s, c in b.candidates.items() if c.about}
    findings = [to_json(f) for f in GM.check(mem, None, desc)]
    return {"theme_id": mem.theme_id, "region": region, "name": mem.name, "at": now or datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "membership_hash": mem.hash, "layers": [x.name for x in mem.layers], "concept_terms": mem.concept_terms,
            "counts": {"candidates": mem.candidates.total, "by_source": mem.candidates.by_source,
                       "by_role": {r: sum(1 for x in mem.decisions if x.role == r) for r in sorted({x.role for x in mem.decisions})},
                       "counted": d["counted_after"]},
            "diff": d, "review": d["churn"] > REVIEW_CHURN, "findings": findings,
            "recall_gaps": [to_json(r) for r in mem.recall_report if r.outcome == "gap"], "data_gaps": [to_json(g) for g in mem.data_gaps],
            "layers_how": {k: v for k, v in b.layers_how.items() if k != "hash"},
            "ai": {"calls": b.asker.calls, "replayed": b.asker.replayed, "skipped": len(b.asker.skipped)}}


def keep(rep: dict, store, get_setting=None, set_setting=None) -> None:
    """Keep a report (the store) and its line in Admin's index (one settings key)."""
    if store is not None:
        store.put("membership", ["revalidate", rep["region"], rep["theme_id"]], rep, label=rep["name"], region=rep["region"])
    if get_setting is None or set_setting is None:
        from ... import db
        get_setting, set_setting = db.get_setting, db.set_setting
    try:
        idx = json.loads(get_setting(INDEX_SETTING) or "{}")
    except Exception:
        idx = {}
    idx = idx if isinstance(idx, dict) else {}
    idx[f"{rep['region']}:{rep['theme_id']}"] = {"name": rep["name"], "at": rep["at"], "churn": rep["diff"]["churn"], "review": rep["review"],
                                                  "counted": rep["counts"]["counted"], "joined": len(rep["diff"]["joined"]),
                                                  "left": len(rep["diff"]["left"]), "p0": sum(1 for f in rep["findings"] if f["severity"] == "P0")}
    set_setting(INDEX_SETTING, json.dumps(idx, ensure_ascii=False, sort_keys=True))


def kept(region: str, theme_id: str, store) -> dict | None:
    return store.get("membership", ["revalidate", region, theme_id]) if store is not None else None


def library(region: str | None = None) -> list[dict]:
    """[{region, q, payload}] of the library's themes (the shared store's kind "theme")."""
    from ... import computed
    out = []
    for e in computed.entries("theme", region=region or "", limit=1000):
        got = computed.get_hk("theme", e["id"]) or {}
        payload = (got.get("value") or {}).get("payload")
        if isinstance(payload, dict) and payload.get("value_chain"):
            out.append({"region": e.get("region") or "IN", "q": (got.get("value") or {}).get("q") or e.get("label") or "", "payload": payload})
    return out


def run(region: str | None = None, limit: int = RUN_MAX, ask=None, store=None, entries=None, src_of=None, keep_reports: bool = True,
        get_setting=None, set_setting=None, readers_of=None) -> list[dict]:
    """Re-validate up to `limit` library themes (see the module's note); returns their reports. `src_of(region, theme)`: the stored readers
    (theme_routes.sources in production, whose own readers of descriptions and segments the build then uses); `readers_of(region, theme)`:
    any further readers for universe.build (tests)."""
    if store is None:
        from ..store import Store
        store = Store()
    if src_of is None:
        from ...intel import theme_routes
        src_of = theme_routes.sources
    out = []
    todo = (entries if entries is not None else library(region))[:limit]
    if entries is None:                 # the market's description index (recall.nightly), built when none is kept yet
        for r in sorted({e["region"] for e in todo}):
            if RC.kept_index(r, store) is None:
                try:
                    RC.nightly(r, store)
                except Exception as ex:
                    print("theme engine: description index not built:", r, type(ex).__name__, str(ex)[:120])
    for e in todo:
        theme = e["payload"].get("sector") or e["q"]
        try:
            more = readers_of(e["region"], theme) if readers_of else {}
            rep = report(e["region"], theme, e["payload"], src_of(e["region"], theme), ask=ask, store=store, **more)
        except Exception as ex:                 # one theme's failure never stops the run
            print("theme engine: not re-validated:", str(theme)[:60], type(ex).__name__, str(ex)[:120])
            continue
        if keep_reports:
            keep(rep, store, get_setting, set_setting)
        out.append(rep)
    return out
