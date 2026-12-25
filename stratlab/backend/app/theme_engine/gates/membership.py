"""H: membership invariants (plan 5, M1-M10; M11 is the golden set's, builder C). Each check returns Findings; P0 blocks publishing."""
from __future__ import annotations

import re

from ..contracts import Finding, Membership, ThemeModel

OTHER_MAX = 0.10             # M3: "Other" at most this share of members and of revenue
NAME_WORDS = 6               # M10
ONE_LAYER_MAX = 0.50         # M6
_OTHER = re.compile(r"^\s*other\b", re.I)


def _norm(t: str) -> str:
    return " ".join(re.sub(r"[^\w%₹$.]+", " ", str(t or "").lower()).split())


def m1(mem: Membership, descriptions: dict[str, str] | None = None) -> list[Finding]:
    """Every counted member is core at high or medium confidence with evidence; a description quote appears verbatim (case and spacing
    aside) in the company's stored description when it is given."""
    out = []
    for d in mem.decisions:
        if not d.counted():
            continue
        if not d.evidence:
            out.append(Finding(code="M1", severity="P0", subject=d.symbol, message="counted with no evidence"))
            continue
        text = (descriptions or {}).get(d.symbol)
        for e in d.evidence:
            if e.kind == "description_quote" and text is not None and _norm(e.text) not in _norm(text):
                out.append(Finding(code="M1", severity="P0", subject=d.symbol, message=f"quote not in its stored description: “{e.text[:80]}”"))
    return out


def m2(mem: Membership) -> list[Finding]:
    """Each member is in a layer that exists, and none of its evidence names what its layer excludes."""
    ids = {x.id: x for x in mem.layers}
    out = []
    for d in mem.decisions:
        if not (d.counted() or d.role == "conglomerate_segment"):
            continue
        if d.layer_id not in ids:
            out.append(Finding(code="M2", severity="P0", subject=d.symbol, message=f"in no layer of the theme ({d.layer_id!r})"))
            continue
        ex = [w for w in ids[d.layer_id].excludes if w]
        hit = next((w for w in ex for e in d.evidence if e.kind == "description_quote" and _norm(w) in _norm(e.text)), None)
        if hit and d.counted():
            out.append(Finding(code="M2", severity="P0", subject=d.symbol, message=f"its quote names what its layer excludes: {hit}"))
    return out


def m3(mem: Membership, model: ThemeModel | None) -> list[Finding]:
    others = [x for x in mem.layers if _OTHER.match(x.name) or x.id == "other"]
    if not others:
        return []
    counted = [d for d in mem.decisions if d.counted()]
    in_other = [d for d in counted if d.layer_id in {x.id for x in others}]
    out = []
    if counted and len(in_other) / len(counted) > OTHER_MAX:
        out.append(Finding(code="M3", severity="P0", subject="other", message=f"“Other” holds {len(in_other)} of {len(counted)} counted members"))
    if model is not None:
        tot = (model.aggregates.get("theme:revenue:sum") or None)
        part = sum((model.aggregates.get(f"layer:{x.id}:revenue:sum").value or 0) for x in others if model.aggregates.get(f"layer:{x.id}:revenue:sum"))
        if tot is not None and tot.value and part / tot.value > OTHER_MAX:
            out.append(Finding(code="M3", severity="P0", subject="other", message=f"“Other” holds {part / tot.value:.0%} of revenue"))
    for d in in_other:
        if not d.reasons:
            out.append(Finding(code="M3", severity="P0", subject=d.symbol, message="in “Other” with no reason"))
    return out


def m4(mem: Membership) -> list[Finding]:
    seen, out = {}, []
    for x in mem.layers:
        key = tuple(sorted(_norm(w) for w in x.includes if w))
        if key and key in seen:
            out.append(Finding(code="M4", severity="P1", subject=x.id, message=f"covers the same business as {seen[key]}"))
        seen.setdefault(key, x.id)
    return out


def m5(mem: Membership, model: ThemeModel | None) -> list[Finding]:
    """A layer below its floor is a list: no median or series of it (its totals are sums, true of any number of companies)."""
    if model is None:
        return []
    out = []
    for ml in model.layers:
        n = len(ml.members)
        if n < ml.def_.min_members and any(not a.endswith((":members:count", ":revenue:sum", ":cap:sum")) for a in ml.aggregate_ids):
            out.append(Finding(code="M5", severity="P0", subject=ml.def_.id, message=f"{n} members, under its floor of {ml.def_.min_members}, with figures"))
    return out


def m6(mem: Membership, model: ThemeModel | None) -> list[Finding]:
    if model is None or model.lens.family_ratios.get("one_layer_justified"):
        return []
    tot = model.aggregates.get("theme:revenue:sum")
    out = []
    for ml in model.layers:
        a = model.aggregates.get(f"layer:{ml.def_.id}:revenue:sum")
        if tot and tot.value and a and a.value and a.value / tot.value > ONE_LAYER_MAX and len(model.layers) > 1:
            out.append(Finding(code="M6", severity="P1", subject=ml.def_.id, message=f"one layer holds {a.value / tot.value:.0%} of revenue"))
    return out


def m7(mem: Membership) -> list[Finding]:
    """Every must-consider company (recall sources must_list and index_list) is a member or has a stated exclusion reason."""
    decided = {d.symbol for d in mem.decisions}
    out = []
    for r in mem.recall_report:
        if r.source in ("must_list", "index_list", "segment_recall", "description_recall") and r.symbol not in decided and not r.why:
            out.append(Finding(code="M7", severity="P0", subject=r.symbol, message=f"must-consider ({r.source}) with no member decision or reason"))
        if r.outcome in ("excluded", "gap") and not r.why:
            out.append(Finding(code="M7", severity="P0", subject=r.symbol, message=f"{r.outcome} with no reason"))
    return out


def m8(mem: Membership) -> list[Finding]:
    """No supplier, customer or whole conglomerate in totals (counted() is core only; a conglomerate counts by segment: F5)."""
    return [Finding(code="M8", severity="P0", subject=d.symbol, message=f"a {d.role} counted in totals")
            for d in mem.decisions if d.role in ("supplier", "customer") and d.counted()]


def m9(mem: Membership, previous: Membership | None) -> list[Finding]:
    if previous is None:
        return []
    before = {d.symbol: d for d in previous.decisions if d.counted()}
    now = {d.symbol: d for d in mem.decisions if d.counted()}
    out = []
    for s in sorted(set(before) ^ set(now)):
        d = now.get(s) or next((x for x in mem.decisions if x.symbol == s), None)
        if d is None or not d.reasons:
            out.append(Finding(code="M9", severity="P1", subject=s, message="joined or left the counted members with no reason"))
    return out


def m10(mem: Membership) -> list[Finding]:
    acronyms = set(re.findall(r"\b[A-Z][A-Z0-9&]{1,5}\b", mem.name))
    out = []
    for x in mem.layers:
        words = x.name.split()
        if len(words) > NAME_WORDS:
            out.append(Finding(code="M10", severity="P1", subject=x.id, message=f"layer name of {len(words)} words: {x.name}"))
        for a in acronyms:
            if re.search(rf"\b{re.escape(a)}\b", x.name, re.I) and not re.search(rf"\b{re.escape(a)}\b", x.name):
                out.append(Finding(code="M10", severity="P1", subject=x.id, message=f"the theme's acronym {a} lost its case: {x.name}"))
    return out


def check(mem: Membership, model: ThemeModel | None = None, descriptions: dict | None = None, previous: Membership | None = None) -> list[Finding]:
    return m1(mem, descriptions) + m2(mem) + m3(mem, model) + m4(mem) + m5(mem, model) + m6(mem, model) + m7(mem) + m8(mem) + m9(mem, previous) + m10(mem)
