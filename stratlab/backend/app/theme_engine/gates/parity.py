"""H: parity between the three documents one model makes (plan 5: P1, P2; plan 3.5: the page, the analysis deck and the guide agree).

P1 (P0) a model id printed in two or more of the documents (web, analysis, guide) prints the same display string in each; and a count two
        documents both print (their `counts`) is the same number.
P2 (P1) the guide's figures are a subset of the model's: every id the guide prints is a model id, and the guide prints no figure without one.

The documents are read as consistency.printed reads them (any {"ref", "text"} in headline spans, rows or meta), so parity holds whatever
the block kinds. P1 is about agreement between documents; whether each agrees with the model is C1's (consistency.py)."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from ..contracts import Finding, ThemeModel
from .consistency import Resolver, as_dict, count_value, printed, unmapped

KINDS = ("web", "analysis", "guide")


def p1(docs: dict[str, Any]) -> list[Finding]:
    by_ref: dict[str, dict[str, dict[str, str]]] = defaultdict(dict)       # ref -> kind -> text -> first place
    for kind in KINDS:
        if docs.get(kind) is None:
            continue
        for p in printed(docs[kind]):
            by_ref[p.ref].setdefault(kind, {}).setdefault(p.text, p.where)
    out = []
    for ref, kinds in sorted(by_ref.items()):
        if len(kinds) < 2:
            continue
        texts = {t for by in kinds.values() for t in by}
        if len(texts) > 1:
            said = "; ".join(f"{k} '{t}' ({w})" for k in KINDS if k in kinds for t, w in sorted(kinds[k].items()))
            out.append(Finding(code="P1", severity="P0", subject=ref, message=f"{ref} differs between the documents: {said}", refs=[ref]))
    counts: dict[str, dict[str, int]] = defaultdict(dict)
    for kind in KINDS:
        for key, v in (as_dict(docs.get(kind)).get("counts") or {}).items() if docs.get(kind) is not None else ():
            n = count_value(v)
            if n is not None:
                counts[key][kind] = n
    for key, by in sorted(counts.items()):
        if len(set(by.values())) > 1:
            said = ", ".join(f"{k} {by[k]}" for k in KINDS if k in by)
            out.append(Finding(code="P1", severity="P0", subject=f"counts:{key}", message=f"the documents count {key} differently: {said}"))
    return out


def p2(model: ThemeModel, guide: Any, resolver: Resolver) -> list[Finding]:
    out = []
    seen = set()
    for p in printed(guide):
        if p.ref in seen:
            continue
        seen.add(p.ref)
        if not resolver.known(model, p.ref):
            out.append(Finding(code="P2", severity="P1", subject=f"guide:{p.where}", message=f"'{p.text}' names {p.ref}, which the model does not hold",
                               refs=[p.ref]))
    for where, text in unmapped(guide):
        out.append(Finding(code="P2", severity="P1", subject=f"guide:{where}", message=f"'{text}' is a figure the model does not hold (no id)"))
    return out


def check(model: ThemeModel, docs: dict[str, Any], resolver: Resolver | None = None) -> list[Finding]:
    """P1 over whichever documents are given, P2 over the guide when it is given."""
    resolver = resolver or Resolver()
    out = p1(docs)
    if docs.get("guide") is not None:
        out += p2(model, docs["guide"], resolver)
    return out
