"""E: the industry primer, v2 (plan 3.3: guide_primer moves here, "with any-to-any flows and dated rules"; RC14: the guide's money flowed
only to and from the hub).

The primer is education only, from general knowledge, asked of the AI once per theme map (the asking and keeping stay with v1's
guide_primer until release 3: `ask` here only builds the prompt). What is new in v2:
- money flows any to any: a flow between two actors neither of which is the industry's own companies is kept (v1 kept flows only when
  most touched the centre); every actor named in a flow is kept, at most ACTORS, and the map is kept when it has MIN_FLOWS flows or more,
  whoever they join;
- rules in force on the document's day: a rule the answer marks as ended, whose own words say it ended (guide_primer.rule_ended), or that
  names a scheme in lens/superseded.json ended before that day, is left out (N6);
- products and segments: what each part sells (`products`: [{"part", "product", "line"}]) and the industry's usual segments (`segments`:
  [{"name", "means"}]), for the guide's "how each part earns" and the sector lens;
- the parts are the model's layers, matched by name (guide_primer.norm), so every part the guide shows is a layer of the model.
Every word passes v1's primer rules (guide_primer.label / plain: no figure, no advice, no inferred cause) and the narrative checks (N1-N4).

`validate(raw, model)` takes the AI's answer (names in flows) or a primer v1 kept (indices in flows) and returns the primer the guide uses,
or None when nothing usable is left."""
from __future__ import annotations

from datetime import date

from ..contracts import ThemeModel
from . import text as T

ACTORS = (3, 8)
MIN_FLOWS = 3
MAX_FLOWS = 12
LIMITS = {"kpis": 8, "costs": 6, "drivers": 8, "rules": 6, "questions": 6, "glossary": 15, "products": 16, "segments": 8}


def _P():
    from ...deckkit import primer as guide_primer
    return guide_primer


def _label(t, chars: int, words: int, dropped: list) -> str:
    got = _P().label(t, chars, words, dropped)
    return got if got and not T.problems(got) else ""


def _plain(t, limit: int, dropped: list) -> str:
    got = _P().plain(t, limit, dropped)
    return got if got and not T.problems(got) else ""


def _money_flow(mf, dropped: list) -> dict | None:
    if not isinstance(mf, dict):
        return None
    actors, seen = [], {}
    for a in mf.get("actors") or []:
        if not isinstance(a, dict):
            continue
        name = _label(a.get("name"), 26, 4, dropped)
        if name and name.lower() not in seen:
            seen[name.lower()] = len(actors)
            actors.append({"name": name, "role": _plain(a.get("role"), 90, dropped)})

    def at(x):
        if isinstance(x, int) and not isinstance(x, bool):
            return x if 0 <= x < len(actors) else None
        return seen.get(str(x or "").strip().lower())
    flows, pairs = [], set()
    for f in mf.get("flows") or []:
        if not isinstance(f, dict):
            continue
        a, b = at(f.get("from")), at(f.get("to"))
        what = _label(f.get("for"), 34, 5, dropped)
        if a is None or b is None or a == b or not what or (a, b, what.lower()) in pairs:
            continue
        pairs.add((a, b, what.lower()))
        flows.append({"from": a, "to": b, "for": what})
    flows = flows[:MAX_FLOWS]
    used = sorted({i for f in flows for i in (f["from"], f["to"])})
    if 0 in used:                                    # the industry's own companies first, as the guide draws them
        used = [0] + [i for i in used if i != 0]
    keep = used[:ACTORS[1]]
    idx = {old: new for new, old in enumerate(keep)}
    actors = [actors[i] for i in keep]
    flows = [{**f, "from": idx[f["from"]], "to": idx[f["to"]]} for f in flows if f["from"] in idx and f["to"] in idx]
    if len(actors) < ACTORS[0] or len(flows) < MIN_FLOWS:
        return None
    return {"actors": actors, "flows": flows, "any_to_any": any(0 not in (f["from"], f["to"]) for f in flows)}


def rule_in_force(name: str, line: str, in_force, today: date, region: str = "") -> str | None:
    """Why a rule is not in force on `today` (N6), or None when it is."""
    from ..lens import claims
    P = _P()
    if str(in_force if in_force is not None else "").strip().lower() not in P.IN_FORCE:
        return "the answer marks it as ended"
    words = f"{name or ''}. {line or ''}"
    if P.rule_ended(words, today):
        return "its words say it has ended"
    s = claims.ended_scheme(words, today, region)
    if s:
        return f"{s['name']} ended on {s['ended']}" + (f"; replaced by {s['replaced_by']}" if s.get("replaced_by") else "")
    return None


def _items(raw, key: str) -> list:
    v = raw.get(key)
    return [x for x in v if isinstance(x, (dict, str))] if isinstance(v, list) else []


def validate(raw, model: ThemeModel, today: date | None = None, figure_ids=()) -> dict | None:
    if not isinstance(raw, dict):
        return None
    from ..lens.claims import day_of
    P = _P()
    today = today or day_of(model)
    region = model.header.region
    dropped: list = []
    layers = {P.norm(x.def_.name): x.def_ for x in model.layers}
    out: dict = {"money_flow": _money_flow(raw.get("money_flow"), dropped), "parts": {}, "kpis": [], "costs": [], "drivers": [], "rules": [],
                 "questions": [], "glossary": [], "products": [], "segments": [], "as_of": today.isoformat()}
    # how each part earns: a v1 kept primer has {norm name: {"part", "what", "steps"}}; an answer has [{"part", "what", "steps": [...]}]
    parts = raw.get("parts")
    items = list(parts.values()) if isinstance(parts, dict) else parts if isinstance(parts, list) else []
    for p in items:
        if not isinstance(p, dict) or P.norm(p.get("part")) not in layers:
            continue
        d = layers[P.norm(p.get("part"))]
        if d.id in out["parts"] and out["parts"][d.id]["steps"]:
            continue
        steps = []
        for st in p.get("steps") or []:
            if not isinstance(st, dict):
                continue
            t = _label(st.get("step") or st.get("title"), P.STEP_CHARS, P.STEP_WORDS, dropped)
            x = _plain(st.get("line") or st.get("text"), P.LINE_CHARS, dropped)
            if t and x and not any(t.lower() == y["title"].lower() for y in steps):
                steps.append({"title": t, "text": x})
        lo, hi = P.LIMITS["steps"]
        out["parts"][d.id] = {"layer": d.id, "part": d.name, "what": _plain(p.get("what"), 130, dropped),
                              "steps": steps[:hi] if len(steps) >= lo else []}
    # guide201: steps that would fit any business, or the same steps as another part's, are left out (the guide says the part is not
    # covered rather than repeat one generic chain across parts)
    seen: list = []
    for p in out["parts"].values():
        names = {x["title"].lower() for x in p["steps"]}
        if p["steps"] and P.generic_steps(p["steps"]):
            dropped.append({"text": ", ".join(x["title"] for x in p["steps"])[:200], "why": "steps that would fit any business"})
            p["steps"] = []
        elif names and any(len(names & o) * 3 >= 2 * min(len(names), len(o)) for o in seen):
            dropped.append({"text": ", ".join(x["title"] for x in p["steps"])[:200], "why": "the same steps as another part"})
            p["steps"] = []
        elif names:
            seen.append(names)
    ids = set(figure_ids or ())
    for k in _items(raw, "kpis"):
        if not isinstance(k, dict):
            continue
        name, means = _label(k.get("name"), 34, 5, dropped), _plain(k.get("means"), 150, dropped)
        if not name or not means or any(name.lower() == x["name"].lower() for x in out["kpis"]):
            continue
        d = layers.get(P.norm(k.get("part")))
        fig = str(k.get("figure") or "")
        out["kpis"].append({"name": name, "means": means, "how": _plain(k.get("worked_out") or k.get("how"), 130, dropped),
                            "layer": d.id if d else "", "figure": fig if fig in ids else ""})
    for key, nk, tk, chars, words, limit in (("costs", "cost", "line", 30, 5, 110), ("drivers", "driver", "line", 30, 5, 110),
                                            ("rules", "name", "line", 48, 7, 140)):
        for c in _items(raw, key):
            if not isinstance(c, dict):
                continue
            name, line = c.get(nk) or c.get("title"), c.get(tk) or c.get("text")
            if key == "rules":
                why = rule_in_force(str(name or ""), str(line or ""), c.get("in_force", ""), today, region)
                if why:
                    dropped.append({"text": str(name or "")[:200], "why": why})
                    continue
            t, x = _label(name, chars, words, dropped), _plain(line, limit, dropped)
            if t and x and not any(t.lower() == y["title"].lower() for y in out[key]):
                item = {"title": t, "text": x}
                if key == "drivers":
                    kind = str(c.get("kind") or "").strip().lower()
                    item["kind"] = kind if kind in P.DRIVER_KINDS else ""
                if key in ("drivers", "costs"):          # guide201: the item's drawn icon, and a cost line's stored measure
                    item["icon"] = P.icon_key(c.get("icon"))
                    if key == "costs" and c.get("figure") and (not ids or str(c["figure"]) in ids):
                        item["figure"] = str(c["figure"])
                out[key].append(item)
    for q in _items(raw, "questions"):
        q = _plain(q if isinstance(q, str) else q.get("question"), 150, dropped)
        if q and q.endswith("?") and q not in out["questions"]:
            out["questions"].append(q)
    out["glossary"] = [g for g in P.glossary_of(_items(raw, "glossary"), dropped) if not T.problems(g["term"]) and not T.problems(g["means"])]
    # guide201: the beginner's explainer: what it makes and who buys it, how it is made, its types, the questions with what good looks like
    ex = P.explainer(raw, ids, dropped)
    for k, v in ex.items():
        out[k] = [x for x in v if not any(T.problems(str(x.get(f) or "")) for f in ("title", "text", "question", "good") if x.get(f))]
    for p in _items(raw, "products"):
        if isinstance(p, dict) and (d := layers.get(P.norm(p.get("part")))):
            t, x = _label(p.get("product"), 34, 5, dropped), _plain(p.get("line"), 120, dropped)
            if t and not any(t.lower() == y["product"].lower() and y["layer"] == d.id for y in out["products"]):
                out["products"].append({"layer": d.id, "product": t, "line": x})
    for s in _items(raw, "segments"):
        if isinstance(s, dict):
            t, x = _label(s.get("name"), 34, 5, dropped), _plain(s.get("means"), 130, dropped)
            if t and x and not any(t.lower() == y["name"].lower() for y in out["segments"]):
                out["segments"].append({"name": t, "means": x})
    for key, n in LIMITS.items():
        out[key] = out[key][:n]
    for key in ("costs", "drivers", "questions"):           # a list of one says too little for a page of its own
        if len(out[key]) < 2:
            out[key] = []
    out["dropped"] = dropped
    usable = (out["money_flow"] or any(p["steps"] for p in out["parts"].values()) or out["kpis"] or out["rules"] or out["drivers"]
              or out.get("making") or out.get("makes"))
    return out if usable else None


def prompt(model: ThemeModel, today: date | None = None) -> tuple[str, str]:
    """(system, user) for the v2 primer: v1's prompt, with flows any to any, rules in force on the day, products and segments."""
    from ..lens.claims import day_of
    P = _P()
    today = today or day_of(model)
    system = P.system_prompt(model.header.region, today)
    system = system.replace("and 4-9 flows, most of them to or from the centre", "and 4-12 flows between any two actors (who pays whom, "
                            "including flows that do not touch the centre)")
    system += ('\nAlso return "products": [{"part": "a PART\'s exact name", "product": "1-4 words: what it sells", "line": "one sentence"}] '
               '(2-4 a part) and "segments": [{"name": "1-4 words: a usual segment of this industry", "means": "one sentence"}] (3-6).')
    lines = [f"INDUSTRY: {model.header.name}", f"MARKET: {'United States' if model.header.region == 'US' else 'India'}", "PARTS:"]
    lines += [f"- {x.def_.name}: {x.def_.definition}".rstrip(": ") for x in model.layers]
    return system, "\n".join(lines)
