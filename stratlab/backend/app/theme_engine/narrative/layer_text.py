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

from ...intel.theme_kinds import NOT_A_PART
from ..contracts import ThemeModel
from . import text as T

LIMIT = 220


# round 4: a part's words that say it is empty or speak of one company describe no part (intel/theme_kinds.NOT_A_PART, the pages' rule too)


# ov r1 (Railroads and trucking: "What sets this layer apart is terminal density", "...; this layer differs from the insurance layer in selling physical equipment"): a
# clause that tells one part of the map from another is for the map's maker, and "layer" is the map's own word: a reader's page says "part"
_LAYER = r"(?:this|that|the|other|each)(?: other)?(?: \w+)? layers?\b(?! of)"
_TOLD_APART = re.compile(r"\b(?:sets? (?:\w+ ){1,4}apart|(?:is|are) (?:set apart|distinguished|distinct from|separate from)|differs? (?:\w+ )?from|stands? (?:apart|out)|distinguish\w*|separates? (?:it|this|the|them)|unlike)\b", re.I)
_CLAUSES = re.compile(r"; |,? and (?=what (?:sets|makes)\b)|, and (?=(?:this|the|it)\b(?: layer)? (?:is|are|differs?|stands?)\b)|, (?=which (?:sets|differs|separates)\b)|, (?=setting\b)|, (?=unlike\b)", re.I)


def _said_of_it(s: str) -> str:
    """A sentence without its clauses that set one part of the map apart from another, "layer" said as "part"; "" when nothing else is in it."""
    if not re.search(_LAYER, s, re.I):
        return s
    keep = [p for p in _CLAUSES.split(s.rstrip(".")) if p and not _TOLD_APART.search(p)]
    return re.sub(_LAYER, lambda m: re.sub("layer", "part", m.group(0)), "; ".join(keep), flags=re.I)


def _ok(s: str, model: ThemeModel) -> bool:
    return bool(s) and not NOT_A_PART.search(s) and not T.problems(s, model, theme=model.header.name)


def _sentences(t: str, model: ThemeModel, limit: int = LIMIT) -> str:
    out = ""
    for s in T.split_sentences(t):
        s = s.strip()
        s = _said_of_it(s)
        if not s:
            continue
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
    inc = _list([x for x in d.includes or [] if f" {_plain(str(x))} " not in f" {_plain(d.name)} "])          # (its name again says nothing more)
    if inc:
        line = f"Companies whose business is {inc}."
        return line if _ok(line, model) else ""
    return ""


def _plain(t: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", str(t or "").lower()))


def scope(model: ThemeModel, layer_id: str) -> str:
    d = _def(model, layer_id)
    if d is None:
        return ""
    parts = []
    # ov r1 (Hotels and casinos: "Companies whose business is healthcare REITs. Includes healthcare REITs.", of the part "Residential and healthcare REITs"): what its
    # name has said isn't said again
    said = f" {_plain(d.name)} "
    inc, exc = _list([x for x in d.includes or [] if f" {_plain(str(x))} " not in said]), _list(d.excludes)
    if inc:
        parts.append(f"Includes {inc}.")
    if exc:
        parts.append(f"Leaves out {exc}.")
    out = " ".join(p for p in parts if _ok(p, model))
    return out


WHOLE = "counted whole"


def counted_whole(model, lid: str | None = None) -> str:
    """ov266 (a coal miner's whole sales called "the theme's sales"): how the sales of a theme's companies, or of a part's, are said wherever they stand as a total or under
    a share. Every company's are its own, whatever else it sells: "counted whole", and for a group counted by one business of its own, "but for" it. A template's words."""
    from ..model.build import by_segment
    some = [s for s in sorted(by_segment(model)) if lid is None or model.companies[s].decision.layer_id == lid]
    return WHOLE + ("" if not some else " but for {name:" + some[0] + "}" if len(some) == 1 else " but for a few")


def no_median(model: ThemeModel, of: str = "its totals") -> str:
    """The parts with no median of their own, said under every table of the parts."""
    several = [x.def_.name for x in model.layers if x.def_.no_business() and x.members]
    return f"A part of fewer than three companies has {of} and no median" + "".join(f"; nor has “{n}”, which holds several businesses" for n in several[:1]) + "."


def role_line(model: ThemeModel, layer_id: str) -> str:
    """A template (slots filled by the documents): how the layer's members are counted."""
    d = _def(model, layer_id)
    if d is None:
        return ""
    a = model.aggregates.get(f"layer:{layer_id}:members:count")
    if d.no_business() and a is not None and a.value:
        return "Companies of several businesses, in none of the parts above: they are in the theme's totals and medians, and this part has no median, share or rank of its own."
    if a is not None and a.extra.get("list_only"):
        return (f"Fewer than {T.number_word(d.min_members)} companies are counted here, so the part has totals and no median of its own: "
                "its companies are in the whole theme's medians.")
    if d.no_business():
        return "Listed here, never counted in the theme's totals; why is beside each name at the back."
    if d.role == "adjacent" and not (a is not None and a.value):         # (one that has a company counted is no part of listed ones only)
        return "Adjacent to the theme: its companies are listed, never counted in the theme's totals."
    return "Counted in the theme's totals: confirmed members at high or medium confidence."


def layer_text(model: ThemeModel) -> dict[str, str]:
    return {x.def_.id: what(model, x.def_.id) for x in model.layers}
