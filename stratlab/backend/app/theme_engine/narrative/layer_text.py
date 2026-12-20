"""E: what each layer is, in words, from its contract (LayerDef: definition, includes, excludes; plan release 2 builder B "layer text from
contracts"), never from a heuristic pick of member descriptions.

- `what(model, layer_id)`: the layer's definition as whole sentences, figure-free (N1), whole (N3), grammatical (N4), naming no former
  company name (N2); when the definition fails, a line built from its includes ("Companies that make cells and packs."); "" with neither.
- `scope(model, layer_id)`: what it includes and leaves out ("Includes: room ACs, chillers. Leaves out: compressors."), the same checks.
- `role_line(model, layer_id)`: whether its members are counted (core) or listed (adjacent), and its floor (M5): words only, the counts
  are slots the documents fill ({agg:layer:<id>:members:count}).
`layer_text(model)` -> {layer id: what} is the Narrative.layer_text every document reads."""
from __future__ import annotations

import re

from ..contracts import ThemeModel
from . import text as T

LIMIT = 220


# round 4: a part's words that say it is empty ("No companies are placed here.", printed on a page of seven banks) or speak of one company
# ("This company makes cement ...", on a page of four) describe no part
_NOT_A_PART = re.compile(r"^(?:No|Not any|There (?:are|is) no)\s+(?:companies|company|members?)\b|^(?:This|The) (?:company|firm)\b|\bplaced here\b", re.I)


def _ok(s: str, model: ThemeModel) -> bool:
    return bool(s) and not _NOT_A_PART.search(s) and not T.problems(s, model, theme=model.header.name)


def _sentences(t: str, model: ThemeModel, limit: int = LIMIT) -> str:
    out = ""
    for s in T.split_sentences(t):
        s = s.strip()
        s = s if s[-1:] in ".!?" else s + "."
        s = s[:1].upper() + s[1:]
        if not _ok(s, model) or (not out and re.match(r"^(?:It|Its)\b", s)):
            continue                         # round 4: a first line leaning on one left out ("It is set apart by ...") says nothing
        nxt = (out + " " + s).strip()
        if len(nxt) > limit:
            break
        out = nxt
    return out


def _list(xs, n: int = 4) -> str:
    xs = [re.sub(r"\s+", " ", str(x)).strip(" .;,") for x in xs or [] if str(x or "").strip()]
    xs = [x for x in xs if T.figure_free(x) and not T.placeholder(x)][:n]
    if not xs:
        return ""
    return T.join_and(xs)          # int199: an item holding its own "and" is set apart with semicolons


def _def(model: ThemeModel, layer_id: str):
    return next((x.def_ for x in model.layers if x.def_.id == layer_id), None)


def what(model: ThemeModel, layer_id: str) -> str:
    d = _def(model, layer_id)
    if d is None:
        return ""
    got = _sentences(d.definition, model)
    if got:
        return got
    inc = _list(d.includes)
    if inc:
        line = f"Companies whose business is {inc}."
        return line if _ok(line, model) else ""
    return ""


def scope(model: ThemeModel, layer_id: str) -> str:
    d = _def(model, layer_id)
    if d is None:
        return ""
    parts = []
    inc, exc = _list(d.includes), _list(d.excludes)
    if inc:
        parts.append(f"Includes {inc}.")
    if exc:
        parts.append(f"Leaves out {exc}.")
    out = " ".join(p for p in parts if _ok(p, model))
    return out


def role_line(model: ThemeModel, layer_id: str) -> str:
    """A template (slots filled by the documents): how the layer's members are counted."""
    d = _def(model, layer_id)
    if d is None:
        return ""
    a = model.aggregates.get(f"layer:{layer_id}:members:count")
    if a is not None and a.extra.get("list_only"):
        return (f"Fewer than {T.number_word(d.min_members)} companies are counted here, so the part is shown as a list: its companies count in "
                "the theme's totals, and it has no median of its own.")
    if d.role == "adjacent":
        return "Adjacent to the theme: its companies are listed, never counted in the theme's totals."
    return "Counted in the theme's totals: confirmed members at high or medium confidence."


def layer_text(model: ThemeModel) -> dict[str, str]:
    return {x.def_.id: what(model, x.def_.id) for x in model.layers}
