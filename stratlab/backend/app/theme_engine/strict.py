"""The stricter rebuild (release 3, builder C: switch-over): a theme whose v2 build fails the switch's rule gets one rebuild with industry
layers only (switch.py). Stage A's membership is kept, but its layers are replaced by the counted members' official industries:

- each official industry (the last step of a company's industry path) with at least MIN_MEMBERS counted members becomes a layer of its own,
  named after the industry, with the lens family most of its members had;
- a counted member whose industry has fewer is no longer counted: it is listed as "unconfirmed", with the reason, never put in "Other";
- a conglomerate's segment is counted only when its own industry makes a layer (else listed, with the reason): stricter, never looser;
- a member that was not counted keeps its role, in its industry's layer when there is one, else in none.

Pure: the same membership and companies give the same result, and nothing is asked of the AI."""
from __future__ import annotations

from collections import Counter, defaultdict

from . import hashing
from .contracts import Company, LayerDef, Membership

MIN_MEMBERS = 3
NAME_WORDS = 6
WHY_PLACED = "strict rebuild: placed by its official industry"
LAYER_PREFIX = "industry-"


def _industry(c: Company | None) -> str:
    path = [str(x).strip() for x in ((c.industry_path if c is not None else None) or []) if str(x).strip()]
    return path[-1] if path else ""


def _id(ind: str) -> str:
    import re
    return LAYER_PREFIX + (re.sub(r"[^a-z0-9]+", "-", ind.lower()).strip("-") or "layer")


def _name(ind: str, theme: str) -> str:
    from .universe.layers import shorter_name
    out = shorter_name(" ".join(ind.replace("&", " & ").split()))
    try:
        from .universe.layers import clean_name
        return clean_name(out, theme)
    except ImportError:
        return out[:1].upper() + out[1:]


def industry_layers_only(mem: Membership, comps: dict[str, Company]) -> Membership:
    """The membership with its layers replaced by its counted members' official industries (see the module's note)."""
    old_family = {x.id: x.family for x in mem.layers}
    counts: Counter = Counter()
    families: dict[str, Counter] = defaultdict(Counter)
    for d in mem.decisions:
        if d.counted():
            ind = _industry(comps.get(d.symbol))
            if ind:
                counts[ind] += 1
                if old_family.get(d.layer_id or ""):
                    families[ind][old_family[d.layer_id or ""]] += 1
    kept = [ind for ind, n in counts.items() if n >= MIN_MEMBERS]
    kept.sort(key=lambda i: (-counts[i], i.lower()))
    layers = [LayerDef(id=_id(ind), name=_name(ind, mem.name), role="core", family=(families[ind].most_common(1) or [("", 0)])[0][0],
                       definition=f"Companies whose official industry is {ind}.", order=i, min_members=MIN_MEMBERS)
              for i, ind in enumerate(kept)]
    layer_of = {ind: _id(ind) for ind in kept}
    decisions = []
    for d in mem.decisions:
        ind = _industry(comps.get(d.symbol))
        lid = layer_of.get(ind)
        if d.counted() or d.role == "conglomerate_segment":
            if lid:
                decisions.append(d.model_copy(update={"layer_id": lid, "reasons": list(d.reasons) + [WHY_PLACED]}))
            else:
                why = (f"strict rebuild: its official industry ({ind}) has fewer than {MIN_MEMBERS} counted members" if ind
                       else "strict rebuild: no official industry is stored for it")
                decisions.append(d.model_copy(update={"role": "unconfirmed", "layer_id": None, "reasons": list(d.reasons) + [why]}))
        else:
            decisions.append(d.model_copy(update={"layer_id": lid}))
    out = mem.model_copy(update={"layers": layers, "decisions": decisions, "hash": ""})
    from .lens import placing
    return placing.settled(out.model_copy(update={"hash": hashing.content_hash(out)}), comps)
