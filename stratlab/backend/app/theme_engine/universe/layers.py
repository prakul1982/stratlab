"""A: the theme's layers (plan 3.3 and builder A item 2). The AI proposes them, the layer contract validates the proposal, the AI repairs it
once with the problems named, and the rules repair whatever is left, so the result always meets the contract:

1. distinct: no two layers of the same name or of mostly the same includes (M4);
2. a single business: a name joins no two kinds of company ("makers and distributors"), at most NAME_WORDS words (M10);
3. at least MIN_MEMBERS expected members (M5): a smaller layer is merged into the layer nearest to it (same role, most words alike);
4. no grab-bag: no "Other ...", "Miscellaneous" or "Named in the theme's list" layer (M3: a company that fits no layer is listed with its
   reason, never put in a group of leftovers);
5. acronyms kept: an acronym of the theme's name is written in capitals in a layer's name ("AC", never "Ac") (M10).

With no AI answer the proposal is the map's own layers (its AI layers; an official industry's group as a layer of that industry's name;
never its "Other" group), validated and repaired by the same rules.

The family of each layer (LayerDef.family, which builder B's figures read for the operating profile) comes from rules.json "families"."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .. import hashing
from ..contracts import LayerDef
from . import text as T

NAME_WORDS = 6
MIN_MEMBERS = 3
MAX_LAYERS = 8
RULES = json.loads(Path(__file__).with_name("rules.json").read_text(encoding="utf-8"))
GRAB_BAG = re.compile(RULES["grab_bag"], re.I)
ROLE_NOUNS = re.compile(r"\b(?:" + RULES["role_nouns"] + r")\b", re.I)

LAYER_SYSTEM = """You design the layers of a stock-market theme: the distinct businesses its listed companies run, in the order money
flows through them. Rules for every layer:
- one single business (never two kinds of company joined by "and"), named in at most 6 words, keeping the theme's acronyms in capitals;
- distinct from every other layer;
- at least 3 of the companies given belong in it (list them in "expected" by symbol);
- never a grab-bag ("Other ...", "Miscellaneous", "Diversified ...");
- role "core" when it is the theme's own business, "adjacent" when it serves or sells to it.
Give a one-sentence definition, what it includes and what it excludes (short noun phrases). At most 8 layers.
Reply with ONLY this JSON: {"layers": [{"name": "", "role": "core", "definition": "", "includes": [""], "excludes": [""],
"expected": ["<symbol>"]}]}"""

REPAIR_SYSTEM = LAYER_SYSTEM + """
Your earlier proposal broke these rules (PROBLEMS); give the whole proposal again with every problem fixed."""


def layer_id(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(name or "").lower()).strip("-") or "layer"


def family_of(name: str, definition: str = "", theme: str = "") -> str:
    """A layer's lens family by rules.json "families" (its name, then its definition, then the theme's name); "" when none fits."""
    for t in (name, definition, theme):
        for fam, rx in RULES["families"]:
            if said(rx, t):
                return fam
    return ""


def said(rx: str, t) -> bool:
    """Whether text `t` says one of the alternatives of `rx`: an alternative holding an acronym (two capitals or more) in its own case,
    any other in any case ("\\bAC\\b" never matches "ac" of a word, "air condition" matches "Air conditioners")."""
    t = str(t or "")
    alts, depth, cur, esc = [], 0, "", False
    for ch in rx:                       # the top-level alternatives (a group's own "|" stays in its alternative)
        if esc:
            cur, esc = cur + ch, False
            continue
        if ch == "\\":
            cur, esc = cur + ch, True
            continue
        depth += (ch == "(") - (ch == ")")
        if ch == "|" and depth == 0:
            alts.append(cur)
            cur = ""
        else:
            cur += ch
    alts.append(cur)
    for alt in alts:
        if alt and re.search(alt, t, 0 if re.search(r"[A-Z]{2,}", alt) else re.I):
            return True
    return False


def clean_name(name: str, theme: str) -> str:
    """A layer's name with the theme's acronyms in capitals ("Room ac brands" -> "Room AC brands"), one space, first letter capital."""
    out = " ".join(str(name or "").split())
    for a in T.theme_acronyms(theme):
        out = re.sub(rf"\b{re.escape(a)}(s?)\b", lambda m: a + m.group(1), out, flags=re.I)
    return out[:1].upper() + out[1:]


def _two_businesses(name: str) -> bool:
    """Whether a name joins two kinds of company: role nouns ("makers", "distributors", ...) on both sides of "and", "&", "/" or ","."""
    parts = [p for p in re.split(r"\s+(?:and|&|/)\s+|,\s*", str(name or "")) if p.strip()]
    return len(parts) >= 2 and sum(1 for p in parts if ROLE_NOUNS.search(p)) >= 2


def _words(x: LayerDef) -> set:
    return T.word_set(" ".join([x.name, x.definition] + list(x.includes)))


def problems(layers: list[LayerDef], expected: dict[str, list[str]], theme: str) -> list[str]:
    """The layer contract's problems with a proposal, as sentences the repair prompt quotes (empty when it meets the contract)."""
    out = []
    seen: dict = {}
    for x in layers:
        if GRAB_BAG.search(x.name):
            out.append(f"“{x.name}” is a grab-bag of leftovers, not a business")
        if len(x.name.split()) > NAME_WORDS:
            out.append(f"“{x.name}” has more than {NAME_WORDS} words")
        if _two_businesses(x.name):
            out.append(f"“{x.name}” joins two kinds of company")
        if clean_name(x.name, theme) != x.name:
            out.append(f"“{x.name}” does not keep the theme's acronyms in capitals")
        if len(expected.get(x.id, [])) < MIN_MEMBERS:
            out.append(f"“{x.name}” has fewer than {MIN_MEMBERS} expected companies")
        k = T.norm(x.name)
        if k in seen:
            out.append(f"“{x.name}” repeats “{seen[k]}”")
        seen.setdefault(k, x.name)
    for i, a in enumerate(layers):
        for b in layers[i + 1:]:
            ia, ib = {T.norm(w) for w in a.includes if w}, {T.norm(w) for w in b.includes if w}
            if ia and ib and len(ia & ib) * 2 >= min(len(ia), len(ib)):
                out.append(f"“{a.name}” and “{b.name}” cover the same business")
    return out


def parse(raw, theme: str, known: set[str]) -> tuple[list[LayerDef], dict[str, list[str]]]:
    """(layers, {layer id: expected symbols}) from an AI proposal; anything malformed is dropped."""
    layers, expected = [], {}
    for i, x in enumerate((raw.get("layers") if isinstance(raw, dict) else None) or []):
        if not isinstance(x, dict) or not str(x.get("name") or "").strip():
            continue
        name = " ".join(str(x["name"]).split())
        lid = layer_id(name)
        if lid in expected:
            lid = f"{lid}-{i}"
        role = x.get("role") if x.get("role") in ("core", "adjacent") else "core"
        inc = [str(w).strip() for w in x.get("includes") or [] if str(w or "").strip()][:12]
        exc = [str(w).strip() for w in x.get("excludes") or [] if str(w or "").strip()][:12]
        d = str(x.get("definition") or "").strip()
        layers.append(LayerDef(id=lid, name=name, role=role, family=family_of(name, d, theme), definition=d, includes=inc, excludes=exc,
                               order=len(layers), min_members=MIN_MEMBERS))
        expected[lid] = [str(s).upper() for s in x.get("expected") or [] if str(s or "").upper() in known]
    return layers[:MAX_LAYERS], expected


def from_map(m: dict, theme: str, known: set[str]) -> tuple[list[LayerDef], dict[str, list[str]]]:
    """The map's own layers as a proposal (the rule path): its AI layers by name and description, each official industry's group as a layer
    of that industry, never a grab-bag group; expected members are the companies the map put there."""
    layers, expected = [], {}
    for v in m.get("value_chain") or []:
        name = " ".join(str(v.get("layer") or "").split())
        if not name or GRAB_BAG.search(name):
            continue
        lid = layer_id(name)
        if lid in expected:
            continue
        d = str(v.get("description") or "").strip()
        inc = [p["said"] for p in T.product_phrases("", [name]) if p["words"]] if not v.get("official") else [name]
        layers.append(LayerDef(id=lid, name=name, role="core", family=family_of(name, d, theme), definition=d, includes=inc,
                               order=len(layers), min_members=MIN_MEMBERS))
        expected[lid] = [str(c.get("ticker")).upper() for c in v.get("companies") or [] if isinstance(c, dict)
                         and str(c.get("ticker") or "").upper() in known]
    return layers, expected


def _content(x: LayerDef) -> set:
    """The words of a layer's name and includes that say its business (generic words aside)."""
    return T.word_set(" ".join([x.name] + list(x.includes)))


def _merge_into(x: LayerDef, layers: list[LayerDef]) -> LayerDef | None:
    others = [y for y in layers if y.id != x.id]
    if not others:
        return None
    wx = _words(x)
    return max(others, key=lambda y: ((y.role == x.role), len(wx & _words(y)), -y.order))


def rule_repair(layers: list[LayerDef], expected: dict[str, list[str]], theme: str) -> tuple[list[LayerDef], dict[str, list[str]], list[str]]:
    """Repair what is left of the contract's problems by rule: grab-bags dropped, acronyms cased, long names cut to their first words, a name
    joining two kinds named by its first, repeats and small layers merged into their nearest layer. Returns (layers, expected, what was done)."""
    done = []
    out: list[LayerDef] = []
    exp = {k: list(v) for k, v in expected.items()}
    for x in layers:
        if GRAB_BAG.search(x.name):
            done.append(f"dropped the grab-bag “{x.name}”")
            exp.pop(x.id, None)
            continue
        name = clean_name(x.name, theme)
        if _two_businesses(name):
            first = re.split(r"\s+(?:and|&|/)\s+|,\s*", name)[0]
            done.append(f"“{name}” named by its first business, “{first}” (the other in its includes)")
            x = x.model_copy(update={"includes": list(x.includes) + [p for p in re.split(r"\s+(?:and|&|/)\s+|,\s*", name)[1:]]})
            name = first
        words = name.split()
        if len(words) > NAME_WORDS:
            name = " ".join(words[:NAME_WORDS])
            done.append(f"“{x.name}” cut to “{name}”")
        if name != x.name:
            x = x.model_copy(update={"name": name})
        out.append(x)
    # repeats: the later one merged into the first
    by_name: dict = {}
    for x in list(out):
        k = T.norm(x.name)
        if k in by_name:
            keep = by_name[k]
            exp[keep.id] = sorted(set(exp.get(keep.id, [])) | set(exp.pop(x.id, [])))
            out.remove(x)
            done.append(f"“{x.name}” merged into its repeat")
        else:
            by_name[k] = x
    # small layers merged into the nearest one that shares a word of its business, smallest first, while more than one layer is left
    kept_small: set = set()
    while len(out) > 1:
        small = sorted((x for x in out if len(set(exp.get(x.id, []))) < MIN_MEMBERS and x.id not in kept_small),
                       key=lambda x: (len(exp.get(x.id, [])), x.order))
        if not small:
            break
        x = small[0]
        into = _merge_into(x, out)
        if into is None or not (_content(x) & _content(into)):
            kept_small.add(x.id)          # nothing near it: kept, and shown as a list while under its floor (M5)
            done.append(f"“{x.name}” kept with fewer than {MIN_MEMBERS} expected companies: no layer near it to merge into")
            continue
        exp[into.id] = sorted(set(exp.get(into.id, [])) | set(exp.pop(x.id, [])))
        i = out.index(into)
        out[i] = into.model_copy(update={"includes": list(dict.fromkeys(list(into.includes) + list(x.includes) + [x.name]))})
        out.remove(x)
        done.append(f"“{x.name}” (fewer than {MIN_MEMBERS} companies) merged into “{into.name}”")
    out = [x.model_copy(update={"order": i}) for i, x in enumerate(out)]
    return out, exp, done


def design(theme: str, m: dict, cands: dict, asker, terms=()) -> tuple[list[LayerDef], dict[str, list[str]], dict]:
    """(layers, expected members, how: {"by": "ai" | "map", "problems": [...], "repaired": [...], "hash"}) for the theme (see the module)."""
    known = set(cands)
    sample = sorted(cands.values(), key=lambda c: (not c.map_layer, -(c.cap or 0), c.symbol))[:40]
    lines = [{"symbol": c.symbol, "name": c.name, "industry": " > ".join(c.industry), "says": str(c.about or c.map_what or "")[:160]}
             for c in sample]
    text = (f"THEME: {theme}\nCONCEPT TERMS: {json.dumps(list(terms), ensure_ascii=False)}\n"
            f"MAP LAYERS: {json.dumps([v.get('layer') for v in m.get('value_chain') or [] if v.get('layer')], ensure_ascii=False)}\n"
            f"COMPANIES: {json.dumps(lines, ensure_ascii=False)}")
    how = {"by": "map", "problems": [], "repaired": []}
    raw = asker("layers", LAYER_SYSTEM, text)
    layers, expected = parse(raw, theme, known) if raw is not None else ([], {})
    if layers:
        how["by"] = "ai"
        found = problems(layers, expected, theme)
        how["problems"] = found
        if found:
            raw2 = asker("layers_repair", REPAIR_SYSTEM, text + "\nYOUR PROPOSAL: " + json.dumps(raw, ensure_ascii=False, sort_keys=True)
                         + "\nPROBLEMS: " + json.dumps(found, ensure_ascii=False))
            l2, e2 = parse(raw2, theme, known) if raw2 is not None else ([], {})
            if l2:
                layers, expected = l2, e2
                how["problems_after_repair"] = problems(layers, expected, theme)
    if not layers:
        layers, expected = from_map(m, theme, known)
        how["problems"] = problems(layers, expected, theme)
    layers, expected, done = rule_repair(layers, expected, theme)
    how["repaired"] = done
    how["hash"] = hashing.content_hash([x.model_dump() for x in layers])
    return layers, expected, how
