"""D: segment names (a company's reported segments, a layer's name) mapped onto a family's segment taxonomy (lens/lenses/<family>.json),
each mapping with its evidence.

1. The rules first (`match`): a name that is the segment's own name is "exact" (high); else the taxonomy words it says, the segment with
   the most distinct words winning ("words", medium; a tie between segments is "ambiguous", mapped nowhere); "Others", "Unallocated",
   "Eliminations" and the like are "unallocated" (mapped nowhere, never asked about). A layer with no word in its name is tried on its
   definition ("definition", low).
2. The AI only as a fallback (`map_names`), for the names the rules leave unmapped: one call per family with the taxonomy and the names
   (the asker is injected: universe.answers.Asker in production, a fake in tests; no network here). Its answer is validated: the name must
   be one asked, the segment one of the taxonomy's ids (or "none"), and the words it quotes must be in the name; anything else is
   unmapped with why. A valid answer is kept in the store (stage "lens", keyed by family, taxonomy hash and name), so a name is asked
   about once.
A mapping: {"name", "segment": id | None, "method": exact | words | definition | ai | ambiguous | unallocated | none, "confidence",
"evidence": [{"source", "says"}], "why"?}."""
from __future__ import annotations

import json
import re

from .. import hashing
from ..contracts import LayerDef
from .library import LensSpec, get, says

# a name made only of these words is no business: "Others", "Unallocated", "Inter-segment eliminations", "Corporate and others"
UNALLOCATED_WORDS = frozenset({"other", "others", "unallocated", "unallocable", "elimination", "eliminations", "inter", "intersegment",
                               "segment", "segments", "corporate", "and", "reconciling", "reconciliation", "adjustment", "adjustments", "items",
                               "expenses", "income", "head", "office", "operations", "businesses", "net", "less"})
PURPOSE = "lens_segments"
SYSTEM = """You map business segment names onto one industry's fixed segment taxonomy.
For each name in NAMES pick the one taxonomy id it is (TAXONOMY), or "none" when no id fits or it spans several.
Quote, in "words", the words of the name itself that decide it (copied exactly from the name).
Reply with ONLY this JSON: {"map": [{"name": "", "segment": "<id or none>", "words": ""}]}"""


def norm(t: str) -> str:
    t = str(t or "").lower().replace("&", " and ")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", t)).strip()


def _mapping(name: str, segment: str | None, method: str, confidence: str, evidence: list[dict], why: str = "") -> dict:
    d = {"name": name, "segment": segment, "method": method, "confidence": confidence, "evidence": evidence}
    if why:
        d["why"] = why
    return d


def match(spec: LensSpec, name: str) -> dict:
    """The rules' mapping of one name onto the taxonomy."""
    n = norm(name)
    if not n:
        return _mapping(name, None, "none", "low", [], "no name")
    if set(n.split()) <= UNALLOCATED_WORDS:
        return _mapping(name, None, "unallocated", "high", [{"source": "rule", "says": name}], "unallocated or other: in no segment")
    for g in spec.segments:
        if n in (norm(g.name), norm(g.id.replace("_", " "))):
            return _mapping(name, g.id, "exact", "high", [{"source": "name", "says": name}])
    hits: dict[str, list[str]] = {}
    for g in spec.segments:
        ws = [w for w in (says(p, name) for p in g.words) if w]
        if ws:
            hits[g.id] = sorted({w.lower() for w in ws})
    if not hits:
        return _mapping(name, None, "none", "low", [], "no taxonomy word in the name")
    top = max(len(v) for v in hits.values())
    best = [g for g in hits if len(hits[g]) == top]
    if len(best) > 1:
        return _mapping(name, None, "ambiguous", "low", [{"source": "words", "says": ", ".join(hits[g]), "segment": g} for g in best],
                        "the name says the words of several segments")
    return _mapping(name, best[0], "words", "medium", [{"source": "words", "says": ", ".join(hits[best[0]])}])


def match_layer(spec: LensSpec, layer: LayerDef) -> dict:
    """A layer's segment: its name by the rules, else its definition and includes (low confidence)."""
    m = match(spec, layer.name)
    if m["segment"] or m["method"] == "ambiguous":
        return m
    text = " ".join([layer.definition or ""] + list(layer.includes or []))
    if text.strip():
        d = match(spec, text)
        if d["segment"]:
            return _mapping(layer.name, d["segment"], "definition", "low", [{"source": "definition", "says": e["says"]} for e in d["evidence"]])
    return m


def taxonomy_hash(spec: LensSpec) -> str:
    return hashing.content_hash({"family": spec.family, "segments": [[g.id, g.name, g.means, list(g.words)] for g in spec.segments]})


def prompt(spec: LensSpec, names: list[str]) -> str:
    return json.dumps({"FAMILY": spec.name, "TAXONOMY": [{"id": g.id, "name": g.name, "means": g.means} for g in spec.segments],
                       "NAMES": list(names)}, ensure_ascii=False, sort_keys=True)


def parse(raw, spec: LensSpec, names: list[str], by: str = "ai") -> dict[str, dict]:
    """The AI answer validated, {name: mapping} for the names it answers well; a bad answer for a name is an unmapped mapping with why."""
    ids = {g.id for g in spec.segments}
    asked = {n: n for n in names}
    out: dict[str, dict] = {}
    items = (raw or {}).get("map") if isinstance(raw, dict) else None
    for a in items if isinstance(items, list) else []:
        if not isinstance(a, dict) or a.get("name") not in asked or a["name"] in out:
            continue
        name, seg, words = a["name"], str(a.get("segment") or "").strip(), str(a.get("words") or "").strip()
        if seg.lower() == "none":
            out[name] = _mapping(name, None, "ai", "medium", [{"source": by, "says": words}], "the AI found no segment of the taxonomy")
        elif seg not in ids:
            out[name] = _mapping(name, None, "none", "low", [], f"the AI answered a segment not in the taxonomy: {seg[:40]}")
        elif not words or words.lower() not in name.lower():
            out[name] = _mapping(name, None, "none", "low", [], "the AI's words are not in the name")
        else:
            out[name] = _mapping(name, seg, "ai", "medium", [{"source": by, "says": words}])
    return out


def map_names(spec: LensSpec, names, asker=None, store=None) -> dict[str, dict]:
    """{name: mapping} for every name: the rules', else a kept AI answer, else (with an asker) the AI's, validated and kept."""
    out: dict[str, dict] = {}
    left: list[str] = []
    for n in sorted({str(x) for x in names if str(x or "").strip()}):
        m = match(spec, n)
        if m["segment"] or m["method"] == "unallocated":
            out[n] = m
        else:
            out[n] = m
            left.append(n)
    th = taxonomy_hash(spec)
    if store is not None:
        for n in list(left):
            kept = store.get("lens", ["segmap", spec.family, th, norm(n)])
            if kept is not None and kept.get("segment") in {g.id for g in spec.segments} | {None}:
                out[n] = {**kept, "name": n, "kept": True}
                left.remove(n)
    if left and asker is not None:
        raw = asker(PURPOSE, SYSTEM, prompt(spec, left))
        got = parse(raw, spec, left, getattr(asker, "model", "ai"))
        for n in left:
            m = got.get(n)
            if m is None:
                out[n] = {**out[n], "why": "the AI gave no valid answer for it" if raw is not None else out[n].get("why", "")}
                continue
            out[n] = m
            if store is not None and m["method"] == "ai":
                store.put("lens", ["segmap", spec.family, th, norm(n)], m, label=f"{spec.family}:{n[:40]}")
    return out


def maps_for(membership, companies: dict, theme: str, asker=None, store=None) -> dict[str, dict[str, dict]]:
    """{family: {name: mapping}} for every reported segment name of the counted members and every layer name, each family's names
    mapped onto its own taxonomy (pipeline.run passes this to the model build; the build itself never asks)."""
    from .library import family_for
    fam_of = {x.id: family_for(x, theme)[0] for x in membership.layers}
    names: dict[str, set[str]] = {}
    for x in membership.layers:
        if fam_of[x.id]:
            names.setdefault(fam_of[x.id], set()).add(x.name)
    for d in membership.decisions:
        fam = fam_of.get(d.layer_id or "")
        c = companies.get(d.symbol)
        if fam and c is not None and d.role in ("core", "conglomerate_segment"):
            names.setdefault(fam, set()).update(g.name for g in c.segments if g.name)
    out = {}
    for fam, ns in sorted(names.items()):
        sp = get(fam)
        if sp is not None:
            out[fam] = map_names(sp, ns, asker, store)
    return out
