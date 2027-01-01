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

from ...intel.theme_kinds import HALF_LINE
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
    """A layer's lens family by rules.json "families" (its name, then the theme's name); "" when none fits. R217: never a word of its description
    (`definition`, kept in the signature): a mill whose margins "rest on owning fibre supply" is no telecom operator (lens/placing, which
    settles the family by the layer's companies once they are known)."""
    for t in (name, theme):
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
    return out if re.match(r"[a-z][A-Z]", out) else out[:1].upper() + out[1:]          # ov r1: "eVTOL", never "EVTOL"


_JOINS = re.compile(r"(?:and|or|of|for|in|to|with|the|&|,)[,]?", re.I)
_CLAUSE = re.compile(r"(?:selling|earning|making|serving|owning|building|running|using|that|which)", re.I)
_VAGUE = re.compile(r"\s+(?:and|&)\s+(?:other|misc\.?|miscellaneous|various)\b.*$", re.I)
# ov266: the last words of a name that say other companies are in the part: who is in it, so never cut
_WHO_ELSE = re.compile(r"\s(?:and|&|plus|with)\s+(?:unrelated|(?:shell|blank[- ]che(?:ck|que)))\b", re.I)


def shorter_name(name: str) -> str:
    """A name of at most NAME_WORDS words. What the limit breaks in two goes whole where it says nothing without its end: a clause ("eVTOL and drone
    makers selling own [aircraft]") and a vague last item; a list keeps its "and". ov266: what says who else is in it is never cut ("Quantum processor makers
    and unrelated product firms" is not "Quantum processor makers"). The words that say what the companies
    sell stay: they are placed by them (ov r1: REITs' "niche property" cut off, and its timberland went to mortgage trusts)."""
    words = str(name or "").split()
    if len(words) <= NAME_WORDS or _WHO_ELSE.search(str(name)):
        return str(name or "")
    cut = words[:NAME_WORDS]
    while len(cut) > 1 and _JOINS.fullmatch(cut[-1]):
        cut.pop()                  # r3m: never a name ending in a joining word ("Hotels and resorts and education and")
    at = next((i for i, w in enumerate(cut) if i >= 2 and _CLAUSE.fullmatch(w)), None)
    out = _VAGUE.sub("", " ".join(cut[:at])).rstrip(",")
    if "," in out and not re.search(r"\s(?:and|or|&)\s", out):
        out = " and ".join(out.rsplit(", ", 1))          # "Store retailers of home, auto [and beauty goods]"
    return out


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


def from_map(m: dict, theme: str, known: set[str], roles: dict | None = None) -> tuple[list[LayerDef], dict[str, list[str]]]:
    """The map's own layers as a proposal (the rule path): its AI layers by name and description, each official industry's group as a layer
    of that industry, never a grab-bag group; expected members are the companies the map put there. r1m: a layer the map marks adjacent
    (`roles`, map_roles) keeps that role."""
    layers, expected = [], {}
    roles = roles or {}
    for v in m.get("value_chain") or []:
        name = " ".join(str(v.get("layer") or "").split())
        if not name or GRAB_BAG.search(name):
            continue
        lid = layer_id(name)
        if lid in expected:
            continue
        d = str(v.get("description") or "").strip()
        inc = [p["said"] for p in T.product_phrases("", [name]) if p["words"]] if not v.get("official") else [name]
        layers.append(LayerDef(id=lid, name=name, role="adjacent" if lid in roles else "core", family=family_of(name, d, theme), definition=d,
                               includes=inc, order=len(layers), min_members=MIN_MEMBERS))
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


def rule_repair(layers: list[LayerDef], expected: dict[str, list[str]], theme: str, merge_small: bool = True
                ) -> tuple[list[LayerDef], dict[str, list[str]], list[str]]:
    """Repair what is left of the contract's problems by rule: grab-bags dropped, acronyms cased, long names cut to their first words, a name
    joining two kinds named by its first, repeats and small layers merged into their nearest layer. Returns (layers, expected, what was done).
    r1m: with `merge_small` False (the map's own layers: the map's placement is kept) a small layer is kept and shown as a list (M5), never
    merged into another business ("Health insurance underwriting" is not "Life insurance underwriting")."""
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
            name = shorter_name(name)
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
    if not merge_small:
        for x in out:
            if len(set(exp.get(x.id, []))) < MIN_MEMBERS:
                done.append(f"“{x.name}” kept with fewer than {MIN_MEMBERS} expected companies, as the map placed them: shown as a list")
    while merge_small and len(out) > 1:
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
        roles = map_roles(m, theme, lambda s: cands[s].about if s in cands else None, lambda s: cands[s].segments if s in cands else None)
        layers, expected = from_map(m, theme, known, roles)
        how["problems"] = problems(layers, expected, theme)
        how["adjacent"] = {k: v["why"] for k, v in roles.items()}
    layers, expected, done = rule_repair(layers, expected, theme, merge_small=how["by"] == "ai")
    how["repaired"] = done
    how["hash"] = hashing.content_hash([x.model_dump() for x in layers])
    return layers, expected, how


# ---------- the map's halves of one group (gold190) ----------
HALF = re.compile(r"\s*\((?:larger|smaller)\)$")


def halves(m: dict) -> list[tuple[dict, dict]]:
    """The map's layers its check split into a larger and a smaller half by market value (theme_base: a layer of too many of the theme's
    companies, with no two ways of earning to split it by): [(larger, smaller)], both halves present."""
    vc = [v for v in (m or {}).get("value_chain") or [] if isinstance(v, dict)]
    out = []
    for v in vc:
        if v.get("scale") != "larger":
            continue
        sib = next((x for x in vc if x.get("scale") == "smaller" and x.get("layer") == v.get("sibling")), None)
        if sib is not None:
            out.append((v, sib))
    return out


def thin_halves(m: dict, shown: dict[str, int]) -> list[str]:
    """gold190 (live Air conditioners: "Metals and mixed AC-related makers (larger)" with 2 companies counted and "(smaller)" with 6, one
    business shown as two parts, M4): the larger halves' names of the map's size splits that the build leaves a half of showing fewer than
    MIN_MEMBERS companies (`shown`: {layer id: the companies it shows}: a core part's counted, an adjacent part's listed). A split by market
    value is no split of the business: it is kept only while each half holds the floor the split keeps for each part (theme_base.SPLIT_PART,
    as v1's unsplit_unshown undoes it, R40)."""
    return [a["layer"] for a, b in halves(m)
            if min(shown.get(layer_id(" ".join(str(x.get("layer") or "").split())), 0) for x in (a, b)) < MIN_MEMBERS]


def joined_halves(m: dict, larger: list[str]) -> dict:
    """The map with each named size split undone (`larger`: the larger halves' names, thin_halves): one layer of both halves' companies at
    the larger's place, the map's own name (no "(larger)"/"(smaller)"), the halves' description, and their line without the halves' words."""
    pairs = [(a, b) for a, b in halves(m) if a["layer"] in set(larger)]
    if not pairs:
        return m
    vc = list(m.get("value_chain") or [])
    for a, b in pairs:
        one = {k: x for k, x in a.items() if k not in ("scale", "sibling", "by_model")}
        one["layer"] = HALF.sub("", str(a["layer"]))
        one["description"] = a.get("description") or b.get("description") or ""
        one["companies"] = list(a.get("companies") or []) + list(b.get("companies") or [])
        md = a.get("model") if isinstance(a.get("model"), dict) else None
        if md:
            one["model"] = {**md, "line": HALF_LINE.sub("", str(md.get("line") or "")),
                            "known": (md.get("known") or 0) + ((b.get("model") or {}).get("known") or 0),
                            "of": (md.get("of") or 0) + ((b.get("model") or {}).get("of") or 0)}
        vc[vc.index(a)] = one
        vc.remove(b)
    return {**m, "value_chain": vc}


# ---------- the map's adjacent layers (r1m) ----------
def company_adjacency(c: dict, theme: str, sector: str, about: str | None, segments, layer: str, lwords: set, description: str = "") -> dict | None:
    """v1's reading of a map company as an adjacent participant (theme_data d53, c54, deck105: the theme's kind, the scope kinds, a
    supplier layer, a narrowed theme, a layer named for another business model), called as it is, as a feature: {"kind", "where", "text"}
    or None. `c` is the map's company (its name, official industry, line and way of earning); `lwords` the stems of the map's AI layers'
    names (v1's theme_business exception: a company of several businesses, one of them a layer's, stays the theme's)."""
    from ...intel import theme_data as D
    tkind = D.theme_kind(theme, sector)
    a = D.adjacent_of(c, tkind, about, segments) if tkind else None
    if not a:
        s = D.scope_adjacent(c, theme, sector, about, segments, c.get("model") or "", c.get("model_confidence") or "")
        if s:
            kind_rx = next((k[3] for k in D.SCOPE_KINDS if k[0] == s["kind"]), "")
            if D.theme_business(about or c.get("what"), segments, lwords, kind_rx) or D.own_layer_work(s, layer, about or c.get("what") or ""):
                s = None
        a = s
    if not a and tkind:
        a = D.supplier_layer(tkind, layer)
    # fix188: a layer whose own description says it sells to the theme's own industry (`description`, the map's words for `layer`)
    return a or D.narrowed_adjacent(theme, layer) or D.model_layer(theme, layer) or D.supplied_layer(theme, layer, description)


def map_roles(m: dict, theme: str, about=None, segments=None) -> dict[str, dict]:
    """{layer id: {"kind", "why"}} of the map's layers that are adjacent to the theme, as v1 marks them (theme_data d53): a layer most of
    whose companies are adjacent participants of one kind (a company based abroad aside: where a company is based is its own, never its
    layer's), or a layer whose own name states a supplier kind, the opposite of a narrowed theme or another business model. An official
    industry's group ("Other ...") is never an adjacent layer. `about(symbol)` and `segments(symbol)` are the stored reads."""
    from collections import Counter

    from ...intel import theme_data as D
    sector = str(m.get("sector") or "")
    name = sector or theme
    lwords = D._stems(" ".join(f"{v.get('layer') or ''} {v.get('was') or ''}" for v in m.get("value_chain") or [] if not v.get("official"))) \
        - D._stems("other companies group groups makers operators providers services products")
    out: dict[str, dict] = {}
    for v in m.get("value_chain") or []:
        lay = " ".join(str(v.get("layer") or "").split())
        if not lay or v.get("official") or GRAB_BAG.search(lay):
            continue
        kinds = []
        n = 0
        for c in v.get("companies") or []:
            if not isinstance(c, dict) or not c.get("ticker") or c.get("listed") is False:
                continue
            s = str(c["ticker"]).upper()
            ab = about(s) if callable(about) else None
            sg = segments(s) if callable(segments) else None
            try:
                a = company_adjacency(c, name, sector, ab, sg, lay, lwords, str(v.get("description") or ""))
            except Exception as e:              # a v1 predicate on a shape it never saw: no adjacency from it
                print("theme engine: v1 adjacency not read:", s, type(e).__name__, str(e)[:100])
                a = None
            n += 1
            if a:
                kinds.append(a["kind"])
        if n and len(kinds) * 2 > n:
            k = Counter(kinds).most_common(1)[0][0]
            out[layer_id(lay)] = {"kind": k, "why": f"the theme's map marks its layer “{lay}” adjacent: most of its companies are {k}"}
    return out
