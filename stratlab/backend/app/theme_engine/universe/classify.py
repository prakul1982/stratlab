"""A: each candidate's verdict {role, layer, confidence, quote} (builder A item 3).

- The AI classifies candidates in batches of BATCH against the theme's layers. Its answers are replayed from the recorded answers (tests,
  golden runs) or the store when kept, so a build asks only for what it has not seen. A verdict is also kept per company in the decision
  cache (plan 6), keyed by (theme, symbol, the layers' hash, the company's evidence hash, CLASSIFIER_VERSION): a company whose words and the
  theme's layers did not change is never asked again.
- Every candidate also gets a rule verdict from its features (`features`: v1's predicates and depth184's, read as features): the rule
  verdict stands where the AI gave none (no provider, budget spent, a malformed answer), and verify.py reads the features either way.

A verdict is never final here: verify.py checks it (the quote verbatim, vetoes, listing, supplier and conglomerate rules) and roles.py
states it as a MembershipDecision."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from .. import hashing
from ..contracts import LayerDef
from . import text as T
from .candidates import Cand
from .layers import RULES, said

BATCH = 20
CLASSIFIER_VERSION = 1
RESERVE = 2                   # calls of the build's budget classification leaves for the second pass
SEGMENT_MAIN = 50.0           # a segment of at least this share of revenue is the company's principal business (the conglomerate rule)
SEGMENT_MIN = 25.0            # a theme segment below this share is too small to count the company by it
ROLES = ("core", "adjacent", "supplier", "customer", "conglomerate_segment", "excluded", "unconfirmed")
CONF = ("high", "medium", "low")
MATERIALS = re.compile(r"\b(?:" + "|".join(re.escape(x) for x in RULES["materials"]) + r")\b", re.I)
SUPPLIER_SAYS = re.compile(RULES["supplier_says"], re.I)
CUSTOMER_SAYS = re.compile(RULES["customer_says"], re.I)


@dataclass
class Ctx:
    """What every verdict of one theme build reads."""
    region: str
    theme: str
    theme_id: str
    layers: list[LayerDef]
    phrases: list[dict]                       # the product phrases (theme, layer and concept terms)
    theme_industries: list[str] = field(default_factory=list)
    kin: list = field(default_factory=list)   # industries of the companies whose own words name the product (industry_far's kin)
    asker: Any = None
    store: Any = None
    layers_hash: str = ""

    @property
    def evidence_phrases(self) -> list[dict]:
        """The phrases a quote may name to show the theme's product: the theme's and its layers' own, and a concept term only when it carries
        a word of the theme's name (four letters or more) or the theme's acronym ("split AC", "room air conditioner"; never "home
        appliances", a wider category, or "chillers" alone)."""
        own = T.word_set(re.split(r"\(", self.theme)[0]) | {w for w in T.word_set(self.theme)}
        acr = T.theme_acronyms(self.theme)
        return [p for p in self.phrases if p["of"] != "term" or (set(p["words"]) & own)
                or (p.get("acronym") and p["acronym"].rstrip("s") in acr)]

    @property
    def layer_names(self) -> list[str]:
        return [x.name for x in self.layers]

    def layer(self, lid) -> LayerDef | None:
        return next((x for x in self.layers if x.id == lid), None)


@dataclass
class Verdict:
    symbol: str
    role: str
    layer: str | None = None
    confidence: str = "low"
    quote: str = ""
    by: str = "rule"
    reasons: list = field(default_factory=list)
    vetoes: list = field(default_factory=list)
    evidence: list = field(default_factory=list)      # [(kind, text)] beyond the quote
    gaps: list = field(default_factory=list)          # data gaps found (no_description | page_404 | no_segments | no_figures)

    def to_json(self) -> dict:
        return {"symbol": self.symbol, "role": self.role, "layer": self.layer, "confidence": self.confidence, "quote": self.quote, "by": self.by,
                "reasons": list(self.reasons), "vetoes": list(self.vetoes), "evidence": [list(e) for e in self.evidence], "gaps": list(self.gaps)}

    @classmethod
    def from_json(cls, d: dict) -> "Verdict":
        return cls(symbol=d["symbol"], role=d["role"], layer=d.get("layer"), confidence=d.get("confidence") or "low", quote=d.get("quote") or "",
                   by=d.get("by") or "rule", reasons=list(d.get("reasons") or []), vetoes=list(d.get("vetoes") or []),
                   evidence=[tuple(e) for e in d.get("evidence") or []], gaps=list(d.get("gaps") or []))


# ---------- features ----------
def theme_segment(c: Cand, ctx: Ctx) -> dict | None:
    """The company's reported segment that names the theme's product (a product phrase, or a word of the theme's name), with its share."""
    words = T.word_set(re.split(r"\(", ctx.theme)[0]) | {w for p in ctx.phrases if p["of"] != "term" for w in p["words"] if len(w) >= 4}
    best = None
    for x in c.segments or []:
        nm = str(x.get("name") or "")
        try:
            sh = float(x.get("share_pct")) if x.get("share_pct") is not None else None
        except (TypeError, ValueError):
            sh = None
        if T.find_phrase(nm, ctx.phrases, 300) or (T.word_set(nm) & words):
            if best is None or (sh or 0) > (best["pct"] or 0):
                best = {"name": nm, "pct": sh}
    return best


def largest_segment(c: Cand) -> dict | None:
    best = None
    for x in c.segments or []:
        try:
            sh = float(x.get("share_pct"))
        except (TypeError, ValueError):
            continue
        if best is None or sh > best["pct"]:
            best = {"name": str(x.get("name") or ""), "pct": sh}
    return best


def best_layer(c: Cand, ctx: Ctx, quote: str = "") -> str | None:
    """The layer a company's words fit best: the most words of its quote (then its description's opening) shared with a layer's name,
    definition and includes; the map's own layer for it on a tie (by name); the first core layer when nothing is shared."""
    if not ctx.layers:
        return None
    qw = T.word_set(quote) | T.word_set(str(c.about or c.map_what or "")[:400])
    mapped = next((x.id for x in ctx.layers if c.map_layer and (T.norm(x.name) == T.norm(c.map_layer)
                                                                  or T.norm(c.map_layer) in {T.norm(w) for w in x.includes})), None)

    def score(x: LayerDef):
        lw = T.word_set(" ".join([x.name, x.definition] + list(x.includes)))
        return (len(qw & lw), x.id == mapped, x.role == "core", -x.order)
    best = max(ctx.layers, key=score)
    if mapped and score(best)[0] - score(ctx.layer(mapped))[0] < 2:
        return mapped                   # the map's own placement, unless its words fit another layer clearly better
    return best.id


def features(c: Cand, ctx: Ctx) -> dict:
    """A company's features, the inputs of its rule verdict and of verify.py (each read from its own stored words and data)."""
    about = c.about or ""
    hit = (T.find_phrase(about, ctx.evidence_phrases) or T.find_phrase(about, ctx.phrases)) if about else None
    f: dict = {"hit": None, "quote": "", "principal": False, "term_only": False}
    if hit:
        p, a, b = hit
        f.update(hit=about[a:b], quote=T.quote_around(about, a, b), principal=not T.list_item(about, a), term_only=p not in ctx.evidence_phrases)
    f["seg"] = theme_segment(c, ctx)
    f["largest"] = largest_segment(c)
    ind = (c.industry or [""])[-1]
    f["industry"] = " > ".join(c.industry)
    f["industry_theme"] = bool(ind) and any(T.norm(ind) == T.norm(i) for i in ctx.theme_industries)
    f["far"] = bool(c.industry) and T.industry_far(c.industry, ctx.theme, ctx.layer_names, ctx.kin)
    opening = T.quote_around(about, 0, 1, 400) if about else ""
    mat = MATERIALS.search(about[:T.DESCRIBED_HEAD]) if about else None
    f["material"] = mat.group(0) if mat else ""
    f["material_quote"] = T.quote_around(about, mat.start(), mat.end()) if mat else ""
    f["supplier_says"] = bool(SUPPLIER_SAYS.search(about[:T.DESCRIBED_HEAD])) if about else False
    f["opening"] = opening
    f["map_placed"] = bool(c.map_layer) and not c.map_official
    # the map layer's work said in its own words: a word (four letters or more, generic words aside) of the layer's name, definition or
    # includes in the opening of its description
    f["layer_work"], f["layer_work_quote"] = "", ""
    mx = next((x for x in ctx.layers if c.map_layer and T.norm(x.name) == T.norm(c.map_layer)), None)
    f["mapped_layer"] = mx.id if mx is not None and f["map_placed"] else None
    if f["map_placed"] and mx is not None and about:
        lw = T.word_set(" ".join([mx.name, mx.definition] + list(mx.includes)))
        for mm in re.finditer(r"[A-Za-z]{4,}", about[:T.DESCRIBED_HEAD]):
            w = mm.group(0)
            if w.lower() not in T.GENERIC and T.stem(w) in lw:
                f["layer_work"], f["layer_work_quote"] = w, T.quote_around(about, mm.start(), mm.end())
                break
    f["kin_only"] = c.sources <= {"industry_kin", "description_index"} and "industry_kin" in c.sources
    return f


# ---------- the rule verdict ----------
def rule_verdict(c: Cand, f: dict, ctx: Ctx) -> Verdict:
    v = Verdict(symbol=c.symbol, role="unconfirmed", by="rule")
    product = next((p["said"] for p in ctx.phrases if p["of"] == "theme"), ctx.theme)
    if c.listed is False:
        v.role, v.confidence = "excluded", "high"
        v.reasons.append("no longer on its market's list of companies")
        return v
    if c.page == "404" or (c.facts is None and not c.about):
        v.gaps.append("page_404" if c.page == "404" else "no_figures")
        if not c.about:
            v.gaps.append("no_description")
        v.reasons.append("its page can't be read (not found), so no figure of it is stored" if c.page == "404"
                         else "no stored page or description of it")
        if f["hit"]:
            v.quote, v.layer = f["quote"], best_layer(c, ctx, f["quote"])
        return v
    seg = f["seg"]
    if f["hit"] and CUSTOMER_SAYS.search(f["quote"]) and not f["term_only"]:
        v.role, v.confidence, v.quote = "customer", "medium", f["quote"]
        v.reasons.append(f"its own words say it sells others' “{f['hit']}” (a retailer or distributor): a customer of the theme's makers")
    elif f["hit"] and f["principal"] and not f["term_only"]:
        v.role, v.confidence, v.quote = "core", "high", f["quote"]
        v.layer = best_layer(c, ctx, f["quote"])
        v.reasons.append(f"its own description names “{f['hit']}” as its business")
    elif f["hit"]:
        v.quote = f["quote"]
        v.layer = best_layer(c, ctx, f["quote"])
        if seg and seg["pct"] is not None and seg["pct"] >= SEGMENT_MAIN:
            v.role, v.confidence = "core", "medium"
            v.evidence.append(("segment", f"{seg['name']}: {seg['pct']:g}% of revenue"))
            v.reasons.append(f"its “{seg['name']}” segment, {seg['pct']:g}% of revenue, is the theme's business")
        elif seg and seg["pct"] is not None and seg["pct"] >= SEGMENT_MIN:
            v.role, v.confidence = "conglomerate_segment", "medium"
            v.evidence.append(("segment", f"{seg['name']}: {seg['pct']:g}% of revenue"))
            v.reasons.append(f"counted by its “{seg['name']}” segment ({seg['pct']:g}% of revenue) only")
        elif f["map_placed"] and not f["term_only"]:
            v.role, v.confidence = "core", "medium"
            v.reasons.append(f"its own description names “{f['hit']}” and the theme's map places it in “{c.map_layer}”")
        elif f["term_only"]:
            v.quote, v.layer = "", None
            v.reasons.append(f"its own description names “{f['hit']}”, a wider term of the theme's, but never “{product}”")
        else:
            v.role, v.confidence = "adjacent", "medium"
            v.reasons.append(f"its own description names “{f['hit']}” as one product among others; its principal business is another")
    elif seg and seg["pct"] is not None and seg["pct"] >= SEGMENT_MIN:
        v.layer = best_layer(c, ctx, seg["name"])
        v.evidence.append(("segment", f"{seg['name']}: {seg['pct']:g}% of revenue"))
        if seg["pct"] >= SEGMENT_MAIN:
            v.role, v.confidence = "core", "medium"
            v.reasons.append(f"its “{seg['name']}” segment, {seg['pct']:g}% of revenue, is the theme's business")
        else:
            v.role, v.confidence = "conglomerate_segment", "medium"
            v.reasons.append(f"counted by its “{seg['name']}” segment ({seg['pct']:g}% of revenue) only")
    elif f["industry_theme"]:
        v.role, v.confidence = "core", "medium"
        v.layer = best_layer(c, ctx, f["industry"])
        v.evidence.append(("industry_code", f["industry"]))
        v.reasons.append(f"of the theme's official industry “{(c.industry or [''])[-1]}”")
    elif f["far"] and (f["material"] or f["supplier_says"]):
        v.role, v.confidence = "supplier", "medium"
        v.quote = f["material_quote"] or f["opening"]
        what = f"names {f['material']}, an input" if f["material"] else "says it supplies others"
        v.reasons.append(f"its official industry ({f['industry']}) is far from the theme's work and its own description {what}: a supplier")
    elif not c.about:
        v.gaps.append("no_description")
        v.reasons.append("no description of its own is stored, so its business can't be confirmed from its own words")
        if f["far"]:
            v.reasons.append(f"and its official industry ({f['industry']}) is far from the theme's work")
    elif f["kin_only"]:
        v.gaps.append("no_segments" if not c.segments else "no_description")
        v.reasons.append(f"of the official industry most of the theme's companies share, but its stored description never names “{product}”"
                         + (" and no segment of it is stored" if not c.segments else ""))
    elif f["map_placed"] and (f["layer_work"] or c.map_verified):
        v.role, v.confidence = "core", "medium"
        v.layer = best_layer(c, ctx, f["layer_work_quote"])
        v.quote = f["layer_work_quote"] or (T.quote_around(c.about, 0, 1) if c.about else "")
        v.reasons.append(f"the theme's map places it in “{c.map_layer}” and its own words say that layer's work (“{f['layer_work']}”)"
                         if f["layer_work"] else f"the theme's map places it in “{c.map_layer}”, confirmed on its own words by the map's check")
    elif f["map_placed"]:
        v.reasons.append(f"the theme's map places it in “{c.map_layer}”, but its own description never names “{product}”")
    else:
        v.role, v.confidence = "excluded", "medium"
        v.reasons.append(f"its stored description never names “{product}”"
                         + (f"; its official industry ({f['industry']}) is far from the theme's work" if f["far"] else ""))
    return v


# ---------- the AI's verdicts ----------
CLASSIFY_SYSTEM = """You place listed companies in the layers of a stock-market theme, from each company's own words only.
For each company give:
- role: "core" (its principal business is the theme's, in that layer), "adjacent" (it sells the theme's product as one line of a wider
  business), "supplier" (it sells inputs to the theme's companies), "customer" (it buys from them), "conglomerate_segment" (one segment of
  a group of unrelated businesses is the theme's), "excluded" (not of the theme), or "unconfirmed" (its words don't say);
- layer: the id of its layer (core, adjacent and conglomerate_segment only);
- confidence: "high", "medium" or "low";
- quote: the sentence of its own words, copied exactly, that shows it ("" when none does).
Reply with ONLY this JSON: {"answers": [{"symbol": "", "role": "", "layer": "", "confidence": "", "quote": ""}]}"""


def evidence_hash(c: Cand) -> str:
    return hashing.content_hash({"about": str(c.about or "")[:2000], "segments": c.segments, "industry": c.industry, "map": [c.map_layer, c.map_what],
                                 "name": c.name, "page": c.page, "listed": c.listed})


def _cache_key(ctx: Ctx, c: Cand) -> list[str]:
    return ["decision", ctx.region, ctx.theme_id, c.symbol, ctx.layers_hash, evidence_hash(c), f"classifier:{CLASSIFIER_VERSION}"]


def _line(c: Cand) -> dict:
    return {"symbol": c.symbol, "name": c.name, "industry": " > ".join(c.industry),
            "words": str(c.about or c.map_what or "")[:700],
            "segments": [{"name": x.get("name"), "share_pct": x.get("share_pct")} for x in (c.segments or [])[:6]]}


def parse_answers(raw, ctx: Ctx, batch: list[Cand]) -> dict[str, Verdict]:
    ids = {x.id for x in ctx.layers}
    want = {c.symbol for c in batch}
    out = {}
    for a in (raw.get("answers") if isinstance(raw, dict) else None) or []:
        if not isinstance(a, dict):
            continue
        s = str(a.get("symbol") or "").upper()
        role = a.get("role")
        if s not in want or role not in ROLES:
            continue
        lid = a.get("layer") if a.get("layer") in ids else None          # a layer the theme has not: verify.py places it by its words
        conf = a.get("confidence") if a.get("confidence") in CONF else "low"
        out[s] = Verdict(symbol=s, role=role, layer=lid, confidence=conf, quote=str(a.get("quote") or "").strip(), by=ctx.asker.model if ctx.asker else "ai",
                         reasons=[f"the AI's verdict: {role}" + (f" in “{ctx.layer(lid).name}”" if lid and ctx.layer(lid) else "")])
    return out


def classify(cands: dict[str, Cand], feats: dict[str, dict], ctx: Ctx, order: list[str]) -> dict[str, Verdict]:
    """{symbol: verdict}: the decision cache's, else the AI's (batches of BATCH, `order` first), else the rule's."""
    out: dict[str, Verdict] = {}
    todo: list[Cand] = []
    for s in order:
        c = cands[s]
        kept = ctx.store.get("membership", _cache_key(ctx, c)) if ctx.store is not None else None
        if isinstance(kept, dict) and kept.get("symbol") == s:
            out[s] = Verdict.from_json(kept)
        else:
            todo.append(c)
    layer_lines = [{"id": x.id, "name": x.name, "role": x.role, "definition": x.definition, "includes": x.includes, "excludes": x.excludes}
                   for x in ctx.layers]
    head = f"THEME: {ctx.theme}\nLAYERS: {json.dumps(layer_lines, ensure_ascii=False)}\n"
    for i in range(0, len(todo), BATCH):
        batch = todo[i:i + BATCH]
        text = head + "COMPANIES: " + json.dumps([_line(c) for c in batch], ensure_ascii=False)
        live_left = ctx.asker is not None and (ctx.asker.ask is None or ctx.asker.calls < ctx.asker.budget - RESERVE)
        raw = ctx.asker("classify", CLASSIFY_SYSTEM, text) if ctx.asker is not None and (live_left or ctx.asker.has(
            "classify", CLASSIFY_SYSTEM, text)) else None
        got = parse_answers(raw, ctx, batch) if raw is not None else {}
        for c in batch:
            v = got.get(c.symbol)
            if v is not None:
                out[c.symbol] = v
                if ctx.store is not None:
                    ctx.store.put("membership", _cache_key(ctx, c), v.to_json(), label=f"{ctx.theme_id}:{c.symbol}", region=ctx.region)
    for s in order:
        if s not in out:
            out[s] = rule_verdict(cands[s], feats[s], ctx)
    return out
