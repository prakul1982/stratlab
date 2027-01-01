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
from .layers import RULES, layer_id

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
RETAILER_SAYS = re.compile(r"\bretail(?:ers?|ing|s)?\b|\b(?:store|shop|showroom|outlet)s?\b", re.I)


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
    layer_why: dict = field(default_factory=dict)      # r1m: layer id -> why the map marks it adjacent
    industry_layer: dict = field(default_factory=dict)  # r1m: official industry -> the layer most of the map's companies of it are in
    industry_common: set = field(default_factory=set)   # r1m: industry words of a third or more of the map's companies (not distinctive)
    theme_name: str = ""                       # the name v1's predicates read (the map's own; theme_data.theme_name)
    map_words: set = field(default_factory=set)        # the stems of the map's AI layers' names (v1's theme_business)
    unsaid: dict = field(default_factory=dict)         # r3m: layer id -> why the map's layer is not of the theme's work (unsaid_layers)
    vetted: dict = field(default_factory=dict)         # vet: layer id -> the other business its layer is of (vet.py: its kind)
    mixed: dict = field(default_factory=dict)          # ov266: layer id -> the words in which the map says it holds companies outside the theme (part_fit)
    branded: bool = False                              # vet round 2: the theme's companies earn on their brands (vet.branded_theme)
    home: tuple = ()                                   # tel182: the theme's own lens families, its name's first (home_families)
    layer_sales: dict = field(default_factory=dict)    # rel216: layer id -> the median revenue of the companies the map placed in it
    earns: dict = field(default_factory=dict)          # tel182: layer id -> how the map reads its companies as earning (its model family)
    home_earns: str = ""                               # place187: the theme's own way of earning (vet: the map's family of most of its companies)

    @property
    def theme_words(self) -> set:
        return work_stems(self.theme)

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
    of_part: bool = True                              # ov266: its own words name the business of the part it stands in, not the theme's alone (part_fit)

    def to_json(self) -> dict:
        return {"symbol": self.symbol, "role": self.role, "layer": self.layer, "confidence": self.confidence, "quote": self.quote, "by": self.by,
                "reasons": list(self.reasons), "vetoes": list(self.vetoes), "evidence": [list(e) for e in self.evidence], "gaps": list(self.gaps)}

    @classmethod
    def from_json(cls, d: dict) -> "Verdict":
        return cls(symbol=d["symbol"], role=d["role"], layer=d.get("layer"), confidence=d.get("confidence") or "low", quote=d.get("quote") or "",
                   by=d.get("by") or "rule", reasons=list(d.get("reasons") or []), vetoes=list(d.get("vetoes") or []),
                   evidence=[tuple(e) for e in d.get("evidence") or []], gaps=list(d.get("gaps") or []))


# ---------- layers: the map's placement first (r1m) ----------
_TOKEN = re.compile(r"[A-Za-z]{3,}")
_HYPHENED = re.compile(r"\b([A-Za-z]{2,})-([A-Za-z]{3,})\b")
# words that say a company works, never which work ("manufactures", "sells", "provides", "engaged in"): no layer's own
_DOING = re.compile(r"^(?:manufactur|make|makes|making|made|sell|sells|selling|sold|sale|sales|produc|provid|offer|engag|deal|deals|earn|"
                    r"carr(?:y|ies)|run|runs|operat|leading|largest|wide|range|various|portfolio)", re.I)

# r3m: words a layer's name or definition holds that say no work of its own (a market, a sale, an export; "that", "through" of its prose):
# never the layer's work said in a company's words (Whirlpool's "marketers", Polycab's "manufacturers")
_NOT_WORK = re.compile(r"^(?:market(?:s|ers?|ing)?|exports?|export(?:ers?|ing)|trad(?:e|es|ers?|ing)|sales?|that|this|these|those|through|"
                       r"which|while|where|whose|also|such|into|than|then|when|each|more|most|over|under|about|across|within|without|"
                       r"including|leading|largest|major|"
                       # ov r1 (eBay, "a global commerce leader that connects people", in Media's "Connected-TV platforms"): a doing word, never a trade
                       r"connect(?:s|ed|ing)?)$", re.I)

def work_stems(text) -> set:
    """The words of a text's work, as keys of at most six letters of their stems ("distributors" and "distribution" one, "agrochemical" and
    "agrochemicals" one, "agro-chemicals" too), words of three letters or more (gas, oil, tea); generic, region and doing words aside."""
    t = _HYPHENED.sub(lambda m: f"{m.group(0)} {m.group(1)}{m.group(2)}", str(text or ""))
    return {T.stem(w)[:6] for w in _TOKEN.findall(t) if w.lower() not in T.GENERIC and w.lower() not in T.REGION_WORDS and not _DOING.match(w)}


def layer_work(x: LayerDef, ctx: "Ctx") -> set:
    """The words of a layer's work: its name's and includes', the theme's own words aside (every layer of Insurance is insurance)."""
    return work_stems(" ".join([x.name] + list(x.includes))) - ctx.theme_words


def mapped_layer(c: Cand, ctx: "Ctx") -> str | None:
    """The layer the theme's map placed the company in, when the build kept it (by its id, which a rename keeps, its name, or the name of
    a layer merged into it); None for a company the map placed in no AI layer of its own (an official industry's group, or not at all)."""
    x = map_layer_def(c, ctx)
    if x is None or x.id in ctx.unsaid:
        return None
    return form_layer(c, ctx, x) if not_of_form(c, x) else x.id


def map_layer_def(c: Cand, ctx: "Ctx") -> LayerDef | None:
    """The theme's layer the map's AI placed the company in, as the build kept it (by its id, its name, or the name of a layer merged
    into it); None for a company the map placed in no AI layer of its own."""
    if not c.map_layer or c.map_official:
        return None
    lid, k = layer_id(c.map_layer), T.norm(c.map_layer)
    return next((x for x in ctx.layers if x.id == lid or T.norm(x.name) == k or k in {T.norm(w) for w in x.includes}), None)


# place187: a layer named for a legal form of company (investment trusts: REITs, InvITs) holds only companies of that form
TRUST_LAYER = re.compile(r"\btrusts?\b|\bREITs?\b|\bInvITs?\b", re.I)
TRUST_SAYS = re.compile(r"\binvestment trusts?\b|\bREITs?\b|\bInvITs?\b|\b(?:business|real estate|property|infrastructure) trusts?\b", re.I)


def not_of_form(c: Cand, x: LayerDef) -> bool:
    """place187: whether the map placed the company in a layer named for investment trusts (REITs, InvITs: "Rent-yielding commercial
    property trusts") though it is no trust: neither its name, nor its official industry, nor its own opening says it is one (Coromandel
    Engineering, which "executes civil construction and property-development work", had been counted there). Its placement there is then
    no placement: it is placed by `form_layer`."""
    if not TRUST_LAYER.search(x.name):
        return False
    if TRUST.search(str(c.name or "")) or TRUST_SAYS.search(str(c.name or "")) or TRUST_LAYER.search(" ".join(c.industry or [])):
        return False
    if not c.about:
        return False                    # missing words never move a company
    return not TRUST_SAYS.search(T.opening(T.own_words(c.about), c.name))


def form_layer(c: Cand, ctx: "Ctx", x: LayerDef) -> str | None:
    """place187: the layer of a company the map placed in a layer of a legal form it is not of (`not_of_form`): the layer of the same way of
    earning (the map's model family) whose work its own opening says most (The Phoenix Mills, "operation & management of malls": "Mall
    owners"), else the layer most of the map's companies of its official industry are in (Coromandel Engineering, "Residential, Commercial
    Projects": a residential developer), else None (its own words and official industry place it, best_layer)."""
    fam = ctx.earns.get(x.id)
    words = work_stems(T.opening(T.own_words(c.about or ""), c.name)) - work_stems(c.name)
    best = None
    for y in ctx.layers:
        if y.id == x.id or y.id in ctx.unsaid or not fam or ctx.earns.get(y.id) != fam or TRUST_LAYER.search(y.name):
            continue
        hit = words & layer_work(y, ctx)
        if hit and (best is None or len(hit) > best[0]):
            best = (len(hit), y.id)
    if best:
        return best[1]
    lid = ctx.industry_layer.get(T.norm(c.industry[-1])) if c.industry else None
    return lid if lid and lid != x.id and ctx.layer(lid) is not None else None


def _unwide(text) -> str:
    """A name with the words any maker's goods are called by left out ("Auto Components & Equipments" -> "Auto &"), so they never make an
    industry near a theme ("cooling components")."""
    t = " > ".join(text) if isinstance(text, (list, tuple)) else str(text or "")
    return re.sub(r"[A-Za-z]+", lambda mm: "" if mm.group(0).lower() in T.WIDE_WORDS else mm.group(0), t)


LAYER_WORDS_MAP_ONLY = 2      # r3m: words of a map layer's work a company's own words must say, in a theme with no official industry
UNSAID_SHARE = 1 / 3          # r3m: the share of a map layer's companies whose own words must name the theme's product (a map-only theme)


def unsaid_layers(m: dict, cands: dict, ctx: "Ctx") -> dict[str, str]:
    """r3m: {layer id: why} of the map's layers that are not of the theme's work, in a theme no official industry is the core of (its
    companies are the map's, and words are all that says they belong: the old Air conditioners map's "Precision auto and engineered
    components makers", 57 auto-parts makers): neither the layer's name nor a name the map gave it before names the theme's product (an item
    of it with a word of the theme's name other than a word any maker's goods are called by, or an acronym the theme's name spells), and
    the own words of fewer than UNSAID_SHARE of the companies the map placed there name the theme's product, and the official industries of
    most of them are far from the theme's work (T.industry_far: no word of the theme's name, of a layer named for its product or of the
    industries of its companies that say the product, a word any maker's goods are called by aside). The layer is not one of the
    theme's (the build leaves it out), and the map's placement in it is no placement: its companies are decided on their own words. A name
    the map gave the layer before is not read: a layer renamed for the companies it holds says what they are ("Electronics manufacturing for
    AC controls" became "Precision auto and engineered components makers"). {} for a theme with an official industry."""
    if ctx.theme_industries:
        return {}
    theme_ph = [p for p in ctx.phrases if p["of"] == "theme"]
    named = [_unwide(x.name) for x in ctx.layers if any(p["of"] == "layer" for p in T.product_phrases(ctx.theme, [x.name] + list(x.includes)))]
    out = {}
    for x in ctx.layers:
        if x.role != "core":
            continue
        if any(p["of"] == "layer" for p in T.product_phrases(ctx.theme, [x.name] + list(x.includes))):
            continue
        mine = [c for c in cands.values() if c.map_layer and not c.map_official and layer_id(c.map_layer) == x.id]
        hits = [c for c in mine if c.about and T.own_phrase(T.own_words(c.about), theme_ph)]       # harness184: as its business
        far = [c for c in mine if c.industry and T.industry_far(_unwide(c.industry), _unwide(ctx.theme), named, ctx.kin)]
        if mine and len(hits) < UNSAID_SHARE * len(mine) and len(far) * 2 > len(mine):
            out[x.id] = (f"the theme's map layer “{x.name}” is named for other work than the theme's, and the own words of {len(hits)} of its "
                         f"{len(mine)} companies name the theme's product")
    return out


_NOT_THIS = re.compile(r",?\s*\((?:no|not|except|excluding)\b[^)]*\)", re.I)


def industry_says(industry) -> str:
    """rel216: an official industry's name without what it says it is not: "Biological Products, (No Diagnostic Substances)" named diagnostics,
    and Amgen went to "Research tools and diagnostics suppliers" by its official industry."""
    return _NOT_THIS.sub("", str(industry or ""))


def _principal_words(c: Cand, quote: str = "") -> tuple[set, set]:
    """(stems of its own principal words: its quote and its description's opening sentence; stems of its official industry)."""
    about = str(c.about or c.map_what or "")
    a, b = T.sentence_at(about, 0) if about else (0, 0)
    return work_stems(f"{quote} {about[a:b][:400]}"), work_stems(industry_says((c.industry or [""])[-1]))


def industry_heads(industry: str) -> set:
    """vet: the work-word keys of the head of each item of an official industry's name (the last word of each item split at "&", "and",
    commas, slashes and dashes): "Pesticides & Agrochemicals" -> pesticides, agrochemicals; "Computer Processing & Data Preparation" ->
    processing, preparation; "Heavy Electrical Equipment" -> equipment."""
    out = set()
    for item in re.split(r"\s*(?:&|\band\b|,|/|\s-\s|-)\s*", industry_says(industry)):
        ws = _TOKEN.findall(item)
        if ws:
            out |= work_stems(ws[-1])
    return out


VT_COMMODITY = "commodity processors"       # vet.py's kind of a commodity processors' layer beside a branded-goods theme


def words_move(c: Cand, ctx: "Ctx", x0: LayerDef, words: set, own: set) -> tuple[str, str] | None:
    """vet: (core layer id, why) for a company the map put in a layer vetted as commodity processors (vet.py) whose own principal words say a
    core layer's work and none of its map layer's: a branded maker among them (Marico, "one of India's leading consumer goods companies, operating across beauty,
    personal care, wellness and foods", in FMCG's agri-processing part: into "Branded home, personal care and FMCG"); the words of its own
    name aside. Never out of a layer of retailers, hotels, media or services: their words name the theme's goods as what they sell or
    serve (DMart's "Foods, Non-Foods (FMCG)"), which makes no maker of them. None else."""
    words = words - work_stems(c.name)
    if not words or words & own:
        return None
    best = None
    for x in ctx.layers:
        if x.role != "core" or x.id == x0.id:
            continue
        hit = words & (layer_work(x, ctx) - own)
        if hit and (best is None or len(hit) > best[0]):
            best = (len(hit), x.id, f"its own words say “{x.name}”'s work ({', '.join(sorted(hit))}), not its map layer “{x0.name}”'s, a "
                                    "layer of another business than the theme's: placed there")
    return (best[1], best[2]) if best else None


def clear_move(c: Cand, ctx: "Ctx", mapped: str, quote: str = "") -> tuple[str, str] | None:
    """(layer id, why) when the company's official industry clearly says another layer's work: a word of that layer's own work (none of its
    map layer's, and not a word most of the theme's companies' industries say, as "software" in IT services) that its own principal words
    say too, while they say none of its map layer's work ("Pesticides & Agrochemicals", "the business of agrochemicals", moved off
    "Specialty and performance chemicals"); or, its map layer being adjacent, a word of a core layer's work its industry says (a power
    producer the map put with the equipment makers). Its words alone never move it: sibling layers of one business ("Large multi-specialty
    hospital networks", "Regional hospital groups") share their words. None else: the map's placement stands."""
    x0 = ctx.layer(mapped)
    if x0 is None:
        return None
    own = layer_work(x0, ctx)
    words, ind = _principal_words(c, quote)
    if ctx.vetted.get(x0.id) == VT_COMMODITY:
        got = words_move(c, ctx, x0, words, own)
        if got:
            return got
    ind -= ctx.industry_common
    if not ind or ind & own:
        return None
    best = None
    # r3m: a company whose own words v1 reads as an adjacent participant's kind (a tea grower in FMCG's "Farming and plantations", v1's c54)
    # belongs in the adjacent layer the map put it in: its official industry alone ("Tea & Coffee") never moves it into a core layer
    # vet: a layer vetted as another business (universe/vet.py) holds its companies on their own words: its official industry alone never
    # moves one into a core layer (the Software map's government contractors, filed under "Computer Integrated Systems Design", into
    # "Design and engineering software licences"); its own words must say that layer's work too
    up = x0.role == "adjacent" and x0.id not in ctx.vetted and not v1_adjacency(c, ctx)
    heads = industry_heads((c.industry or [""])[-1])
    for x in ctx.layers:
        if x.id == mapped:
            continue
        w = layer_work(x, ctx) - own
        hit_w, hit_i = words & w, ind & w
        # vet: the industry must say the layer's work by the word it is named for, the head of one of its items, never by a word that
        # only qualifies it (ADP's "Computer Processing & Data Preparation" says no "Data and developer infrastructure software"; "Construction
        # Vehicles" no "Engineering and construction contracts")
        if not hit_i & heads:
            continue
        if not ((up and x.role == "core") or (hit_i & hit_w and not words & own)):
            continue
        n = len(hit_w | hit_i)
        if best is None or n > best[0]:
            best = (n, x.id, f"its official industry (“{(c.industry or [''])[-1]}”) says “{x.name}”'s work"
                             + (f" and so do its own words ({', '.join(sorted(hit_w))})" if hit_w else "")
                             + f", not its map layer “{x0.name}”'s: placed there")
    return (best[1], best[2]) if best else None


def best_layer(c: Cand, ctx: Ctx, quote: str = "") -> str | None:
    """The company's layer. r1m: the map's own placement (`mapped_layer`) unless its official industry clearly says another layer's work
    (`clear_move`); for a company the map placed in no layer of its own, the one layer whose work both its official industry and its own
    words say, else the layer holding most of the map's companies of its official industry (`Ctx.industry_layer`), else the layer whose work
    its words and official industry say most (its industry counted twice), else the first core layer."""
    if not ctx.layers:
        return None
    mapped = mapped_layer(c, ctx)
    if mapped:
        mv = clear_move(c, ctx, mapped, quote)
        return mv[0] if mv else mapped
    rent = trust_layer(c, ctx)
    if rent:
        return rent
    # r3m: its quote names the phrase of one layer's own name (an acronym the name states alone, or the words of an item of the name with
    # one of the theme's, all of them: "EPC" of "Telecom infrastructure services and EPC"; never the theme's own acronym alone, as "IT" of
    # "IT infrastructure"): that layer
    if quote:
        theirs = T.theme_acronyms(ctx.theme)

        def own(x):
            return [{**p, "acronym": ""} if p["words"] else p for p in T.product_phrases(ctx.theme, [x.name]) if p["of"] == "layer"
                    and (len(p["words"]) >= 2 or (not p["words"] and p["acronym"] and p["acronym"].rstrip("s") not in theirs))]
        named = [x.id for x in ctx.layers if T.find_phrase(quote, own(x), 10_000)]
        if len(named) == 1:
            return named[0]
    words, inds = _principal_words(c, quote)
    # its official industry and its own words both say a layer's work (a word most of the theme's companies' industries say aside)
    both = [(len((inds - ctx.industry_common) & words & layer_work(x, ctx)), x.role == "core", -x.order, x.id) for x in ctx.layers]
    top = max(both)
    if top[0] and sum(1 for b in both if b[0] == top[0]) == 1:
        return top[3]
    # r3m: its own principal words say the work only one layer is named for (two words or more of that layer's name or includes that no
    # other layer's says; one word, as "data" of a name or "health" of a claims administrator's, is not enough):
    # that layer, before the layer most of its official industry's companies are in ("contract research" of Jubilant Pharmova's three
    # businesses, "EPC" of a telecom contractor filed as telecom infrastructure)
    works = {x.id: layer_work(x, ctx) for x in ctx.layers}
    own = []
    for x in ctx.layers:
        alone = works[x.id] - set().union(*(w for k, w in works.items() if k != x.id))
        own.append((len(words & alone), x.role == "core", -x.order, x.id))
    top = max(own)
    if top[0] >= 2 and sum(1 for b in own if b[0] == top[0]) == 1:
        return top[3]
    ind = (c.industry or [""])[-1]
    if ind and T.norm(ind) in ctx.industry_layer and ctx.layer(ctx.industry_layer[T.norm(ind)]):
        return ctx.industry_layer[T.norm(ind)]
    ev = words | inds | work_stems(str(c.about or c.map_what or "")[:400])

    def score(x: LayerDef):          # its official industry naming a layer's work counts twice: the exchange's own classification
        w = layer_work(x, ctx)
        return (len(ev & w) + len(inds & w), len(ev & (work_stems(x.definition) - ctx.theme_words)), x.role == "core", -x.order)
    return max(ctx.layers, key=score).id


def own_money(c: Cand, region: str) -> tuple[float, float | None]:
    """rel216: (its latest filed year's revenue in the theme's currency, its operating margin that year, else its net margin): (0, None) with no revenue stored or no
    rate for the currency it reports in."""
    from ...intel import theme_data as D
    f = c.facts or {}
    years = [y for y in f.get("years") or [] if isinstance(y, dict) and D.num(y.get("sales")) is not None]
    rev = c.revenue or 0.0
    _cur, rate, _at = D.report_fx(f, region)
    margin = D.num(years[-1].get("opm")) if years else None
    if margin is None and years and D.num(years[-1].get("profit")) is not None and D.num(years[-1]["sales"]):
        margin = D.num(years[-1]["profit"]) / D.num(years[-1]["sales"]) * 100         # rel225: no operating profit filed: its net margin
    return (rev * rate if rate else 0.0), margin


def producers_home(verdicts: dict, cands: dict[str, Cand], ctx: Ctx) -> None:
    """metal250: in a theme named for one metal, a company with a producer's sales leaves a part named for exploration for the producers' part whose middle
    company is nearest in size (intel/theme_metal.producing_part)."""
    from ...intel import theme_base as B, theme_metal as TM
    if not TM.family(ctx.theme):
        return
    core = [x for x in ctx.layers if x.role == "core"]
    money = {s: own_money(cands[s], ctx.region) for s, v in verdicts.items() if v.role in ("core", "conglomerate_segment")}
    parts = [(x.name, [money[s][0] for s in money if verdicts[s].layer == x.id]) for x in core]
    ids = {x.name: x.id for x in core}
    for s, (rev, margin) in money.items():
        x = ctx.layer(verdicts[s].layer)
        to = TM.producing_part(x.name, rev, B.grown_sales(rev, margin), parts) if x else ""
        if to:
            verdicts[s].layer = ids[to]
            verdicts[s].reasons = list(verdicts[s].reasons) + [f"its latest filed year has a producer's sales, and “{x.name}” is named for exploration: placed in “{to}”"]


def size_halves(verdicts: dict, cands: dict[str, Cand], ctx: Ctx) -> None:
    """rel236: the companies of a part's "(larger)" and "(smaller)" halves cut by their latest year's revenue (intel/theme_kinds.halves_of, the
    map's own rule), whichever way each came to the part; a company listed with it stands on its own side of the same cut."""
    from ...intel import theme_kinds as K
    by_name = {x.name: x.id for x in ctx.layers}
    for name, big in by_name.items():
        small = by_name.get(name.replace("(larger)", "(smaller)")) if name.endswith("(larger)") else None
        if small is None:
            continue
        there = {s: v for s, v in verdicts.items() if v.layer in (big, small)}
        size = {s: (0.0, own_money(cands[s], ctx.region)[0], cands[s].cap or 0) for s in there}
        cut = K.halves_of([(s, *size[s][1:]) for s, v in there.items() if v.role != "adjacent"])
        if cut is None:
            continue
        floor = min(size[s][cut[2]] for s in cut[0])
        for s, v in there.items():
            v.layer = big if size[s][cut[2]] >= floor else small


def size_parts(verdicts: dict, cands: dict[str, Cand], ctx: Ctx) -> None:
    """The large banks of a part named for small ones moved to the part their own words say (intel/theme_kinds.misfit_sizes, the map's own
    rule), whichever way each came to the part."""
    from ...intel import theme_kinds as K
    names = {x.name: x.id for x in ctx.layers if x.role == "core"}
    inside: dict[str, list] = {n: [] for n in names}
    of = {i: n for n, i in names.items()}
    for s, v in verdicts.items():
        if v.role == "core" and v.layer in of:
            inside[of[v.layer]].append((s, float(cands[s].cap or 0)))
    for s, _frm, to, why in K.misfit_sizes(list(inside.items()), lambda s, n: K.words_say(cands[s].about or cands[s].map_what or "", n, ctx.theme)):
        verdicts[s].layer = names[to]
        verdicts[s].reasons = list(verdicts[s].reasons) + [f"{why}: placed in “{to}”"]


def kind_row(c: Cand) -> dict:
    """rel225: a company as the map's rows hold it, for intel/theme_kinds."""
    return {"ticker": c.symbol, "name": c.name, "what": c.map_what, "industry": (c.industry or [""])[-1], "cap": c.cap, "abroad": bool(c.abroad)}


def kind_part(c: Cand, ctx: Ctx, lid: str | None) -> tuple[str | None, str] | None:
    """rel225: (the part it belongs in, why) for a company in a part its licence or its own business can't be of (intel/theme_kinds.home: a lender
    in a banks' part, a memory maker among analog makers), (None, why) when the theme has no part for it, None when it stands."""
    from ...intel import theme_kinds as K
    x = ctx.layer(lid)
    if x is None:
        return None
    names = {y.name: y.id for y in ctx.layers}
    got = K.home(x.name, kind_row(c), c.about, ctx.theme, list(names), lambda _c: own_money(c, ctx.region))
    return None if got is None or got[0] == x.name else (names.get(got[0]) if got[0] else None, got[1])


def settled_part(c: Cand, ctx: Ctx, lid: str | None, mapped: bool = False) -> tuple[str, str] | None:
    """rel216: (the layer it belongs in instead, why) for a company the map placed in no layer of its own, whose layer here (most often the one
    most of its official industry's companies are in) is one it can't be of, by the two rules the map's own placement ends on (R214); None else:
    - a layer named by a development stage, for a company with a commercial business's sales (theme_base.grown_sales): the commercial-stage layer
      its words say the most of, the one of the largest companies on a tie. (The live Biotech deck of 24 Dec: the map had Eli Lilly, AbbVie, Novo
      Nordisk and Takeda in its "Other" group, and "Pharmaceutical Preparations" sent all four to "Clinical-stage platform developers".)
    - a layer of another part of the business (theme_base.PART_KINDS: Amgen among the suppliers of laboratory tools): the layer its words say the
      most of that bars it from nothing.
    rel217: a company the map did place (`mapped`) is moved by the second rule alone: the map's own reading of its stage stands."""
    from ...intel import theme_base as B
    x = ctx.layer(lid)
    if x is None or x.role != "core":
        return None
    as_map = lambda y: {"layer": y.name, "description": y.definition, "companies": []}      # noqa: E731
    who = {"name": c.name, "what": c.map_what, "industry": (c.industry or [""])[-1]}
    about = c.about or c.map_what or ""
    kinds = {"drugs"} if mapped else B.PART_KINDS                 # (a chip maker the map placed: theme_base.kind_bars has its own homes for it)

    def bar(y):
        got = B.kind_bar(y.name, who, about, ctx.theme)
        return got if got[1] in kinds else ("", "")
    barred = lambda y: bar(y)[0]      # noqa: E731
    rev, margin = own_money(c, ctx.region)
    young = lambda y: B.layer_stage(as_map(y)) == "development"      # noqa: E731
    grown = B.grown_sales(rev, margin)
    why, kind = bar(x)
    if not why and (mapped or not (young(x) and grown)):
        return None
    homes = [y for y in ctx.layers if y.role == "core" and y.id != x.id and not barred(y) and not (grown and young(y))]
    if kind == "maker":                    # as theme_base.kind_bars: the makers of their own products, else the integrated device makers
        homes = next((h for rx in (r"\bown products\b", r"\bintegrated device\b|\bIDMs?\b") if (h := [y for y in homes if re.search(rx, y.name, re.I)])), [])
    big = [y for y in homes if B.layer_stage(as_map(y)) == "commercial"]
    homes = big if grown and big else [] if not why else homes
    if not homes:
        return None
    text = f"{B.own_text(about)} . {B.plain_industry(who['industry'])}"
    to = max(homes, key=lambda y: (B.kind_score(as_map(y), B._kind_read(text), ctx.theme_words)[0], ctx.layer_sales.get(y.id, 0.0), -y.order))
    if not why:
        if B.sells_too(x.name) and rev < ctx.layer_sales.get(to.id, 0.0):
            return None
        why = f"its latest filed year has the revenue of a commercial business, and “{x.name}” is named by a development stage"
    return to.id, f"{why}: placed in “{to.name}”"


# tel182: an investment trust (an InvIT or a REIT, by its name) owns assets and earns rent on them: its official industry is the industry of
# what it owns ("Telecom - Equipment & Accessories" for a trust of fibre lines), never its business
TRUST = re.compile(r"\binfrastructure (?:investment )?trust\b|\bInvITs?\b|\binvestment trust\b|\bREITs?\b", re.I)


def trust_layer(c: Cand, ctx: Ctx) -> str | None:
    """tel182: for an investment trust the map placed in no layer of its own (Digital Fibre Infrastructure Trust, in Telecom's "Other"
    group, had gone by its official industry to "Network equipment makers"), the theme's one core layer whose companies the map reads as
    earning rent and leases on what they own (its model family "property"); None when it is no trust, or no single such layer is there."""
    if not TRUST.search(str(c.name or "")):
        return None
    rent = [x.id for x in ctx.layers if x.role == "core" and ctx.earns.get(x.id) == "property"]
    return rent[0] if len(rent) == 1 else None


def layer_moved_why(c: Cand, ctx: Ctx, quote: str = "") -> str:
    """Why a company is not in its map layer (a reason for its decision), "" when it is."""
    x0 = map_layer_def(c, ctx)
    if x0 is not None and x0.id not in ctx.unsaid and not_of_form(c, x0):
        return (f"the theme's map placed it in “{x0.name}”, a layer of investment trusts, but neither its name, its official industry nor "
                "its own words say it is one: placed by its own words and official industry")
    mapped = mapped_layer(c, ctx)
    mv = clear_move(c, ctx, mapped, quote) if mapped else None
    return mv[1] if mv else ""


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


def _other_industry(c: Cand, ctx: Ctx) -> bool:
    """harness184: whether the company's official industry is of a lens family unrelated to the theme's own (company_engine/industries.json,
    classify.home_families); False when either is not known."""
    if not ctx.home or not c.industry:
        return False
    from ...company_engine import family as FA
    ind = FA.by_industry(c.industry)
    return bool(ind) and not _home(ind[0], ctx.home)


def features(c: Cand, ctx: Ctx) -> dict:
    """A company's features, the inputs of its rule verdict and of verify.py (each read from its own stored words and data)."""
    raw = c.about or ""
    about = T.own_words(raw)    # design r2: a parent's or group's businesses are not its own words (quotes stay verbatim, from `raw`)
    # harness184 (read whole, as production reads it, a description named the theme's product in passing and placed the company: Info
    # Edge's "99acres.com (online real estate)" among its brands, IndusInd Bank's "It is also India's 2nd largest microfinance lender",
    # Jyoti CNC's "tools for companies in Aerospace, Defence ..."): the theme's product is the company's business as its opening states it
    # (T.own_phrase: its sentences up to its first business sentence, its history aside), never as whom it serves (T.for_whom). Said only
    # past that opening, or as whom it serves, it is a mention. Past the opening it is evidence only for a company of the theme's own
    # official industry, or of a theme with none (LG Electronics' "washing machines, refrigerators, panel televisions, inverter air
    # conditioners and microwaves" in Air conditioners): never for another's (Microchip's "TSS is a combination of hardware, software and
    # services ..." places no semiconductor maker in Software; Info Edge's brands no internet company in Real estate). As whom it serves it
    # is evidence only for the map's own placement (Entegris below). A mention is never its principal business, but in a theme with no
    # official industry, where its words are all that places it, a sentence past its opening that names the product as what it does, never
    # as one of a list, is (Blue Star's "the largest after-sales service provider for air conditioning"); of a company the map placed
    # nowhere, never when its official industry is of a lens family unrelated to the theme's (Axis Solutions, a software house, lists
    # "HVAC (Heating, ventilation, and air conditioning) systems" among what it monitors)
    map_placed = bool(c.map_layer) and not c.map_official and layer_id(c.map_layer) not in ctx.unsaid
    own_ind = not ctx.theme_industries or not c.industry or any(T.norm(c.industry[-1]) == T.norm(i) for i in ctx.theme_industries)
    hit = (T.own_phrase(about, ctx.evidence_phrases, name=c.name) or T.own_phrase(about, ctx.phrases, name=c.name)) if about else None
    served = past = False
    if not hit and about and map_placed:
        # its opening naming the theme's industry as whom it serves supports the map's placement in the theme's value chain (Entegris, "a
        # supplier of materials for the semiconductor and other high-tech industries", in Semiconductors' parts and materials makers)
        hit = (T.own_phrase(about, ctx.evidence_phrases, served=True, name=c.name)
               or T.own_phrase(about, ctx.phrases, served=True, name=c.name))
        served = bool(hit)
    far = bool(c.industry) and T.industry_far(c.industry, ctx.theme, ctx.layer_names, ctx.kin)
    if not hit and about and own_ind and (map_placed or not ctx.theme_industries) and not (not map_placed and _other_industry(c, ctx)):
        # (a company of the theme's own official industry the map placed nowhere is read by that industry, never by a passing word)
        hit = T.own_phrase(about, ctx.evidence_phrases, whole=True) or T.own_phrase(about, ctx.phrases, whole=True)
        past = bool(hit)
        if not hit and map_placed:
            hit = (T.own_phrase(about, ctx.evidence_phrases, whole=True, served=True)
                   or T.own_phrase(about, ctx.phrases, whole=True, served=True))
            served = past = bool(hit)
    mention = served or past
    f: dict = {"hit": None, "quote": "", "principal": False, "term_only": False, "mention": False}
    if hit:
        p, a, b = hit
        via = T.via_subsidiary(about, a)
        f.update(hit=about[a:b], quote=T.quote_around(raw, a, b),
                 principal=not served and not (past and ctx.theme_industries) and not T.list_item(raw, a) and not via,
                 term_only=p not in ctx.evidence_phrases, via=via, long_list=T.long_list_item(raw, a), mention=mention,
                 many=past and not served and T.list_item(raw, a) and T.list_size(raw, a) >= T.LONG_LIST)
    f["seg"] = theme_segment(c, ctx)
    f["largest"] = largest_segment(c)
    ind = (c.industry or [""])[-1]
    f["industry"] = " > ".join(c.industry)
    f["industry_theme"] = bool(ind) and any(T.norm(ind) == T.norm(i) for i in ctx.theme_industries)
    f["far"] = far
    opening = T.quote_around(raw, 0, 1, 400) if about else ""
    mat = MATERIALS.search(about[:T.DESCRIBED_HEAD]) if about else None
    f["material"] = mat.group(0) if mat else ""
    f["material_quote"] = T.quote_around(raw, mat.start(), mat.end()) if mat else ""
    f["supplier_says"] = bool(SUPPLIER_SAYS.search(about[:T.DESCRIBED_HEAD])) if about else False
    f["opening"] = opening
    f["map_placed"] = map_placed
    f["unsaid_why"] = ctx.unsaid.get(layer_id(c.map_layer), "") if c.map_layer and not c.map_official else ""
    # r1m: placed by v1 (the map lists it, in a layer of its own or an official industry's group, or a stored list names it); a company of
    # the theme's official industry v1 never placed enters only on its own words (item 4)
    f["v1_placed"] = "map" in c.sources or bool(set(c.sources) & {"must_list", "index_list"})
    # r1m: a US-listed company based abroad (its annual report a foreign issuer's: Form 20-F or 40-F), as v1 reads it (theme_data r69e)
    # or it files at home and not with the SEC (rel236: theme_data.abroad_why, one rule for both)
    from ...intel.theme_data import abroad_unfiled, abroad_why
    filed = {**(c.facts or {}), "annual_form": c.annual_form}
    c.abroad = abroad_why(c.symbol, filed) if ctx.region == "US" else ""
    f["foreign_unfiled"] = bool(c.abroad and abroad_unfiled(c.symbol, filed))      # the owner, December 2026: the others are counted
    f["conglomerate"] = conglomerate_of(c, ctx)
    if f["industry_theme"] and WHOLE_BANK.search(ind):
        # rel247: a bank of the theme's own official industry is counted whole. Every bank reports retail, corporate, treasury and often insurance or
        # broking as segments: they are how a bank runs, not other businesses, and splitting them left Kotak Mahindra Bank out of every Private banks total
        f["seg"] = f["largest"] = None
        f["conglomerate"] = ""
    f["v1_adjacent"] = v1_adjacency(c, ctx)
    # the map layer's work said in its own words: a word (four letters or more, generic words aside) of the layer's name, definition or
    # includes in the opening of its description
    f["layer_work"], f["layer_work_quote"] = "", ""
    f["mapped_layer"] = mapped_layer(c, ctx)
    mx = ctx.layer(f["mapped_layer"]) if f["mapped_layer"] else None
    if f["map_placed"] and mx is not None and about:
        lw = T.word_set(" ".join([mx.name, mx.definition] + list(mx.includes)))
        first, said = None, set()
        # vet: never a word of its own name where it says its name (Mold-Tek Packaging's "Packaging" is no "Branded packaged foods" work)
        head = _blank_name(about[:T.DESCRIBED_HEAD], c.name)
        lead_end = len(T.opening(about, c.name).rstrip())
        for_others = []
        in_lead = False
        for mm in re.finditer(r"[A-Za-z]{4,}", head):
            w = mm.group(0)
            if w.lower() not in T.GENERIC and w.lower() not in T.WIDE_WORDS and not _DOING.match(w) and not _NOT_WORK.match(w) and T.stem(w) in lw:
                if not f["industry_theme"] and _FOR_OTHERS.search(head[max(0, head.rfind(".", 0, mm.start()) + 1):mm.start()]):
                    # vet (Mold-Tek Packaging, "injection-molded containers for lubes, paints, food and other products", leading FMCG's
                    # "Branded packaged foods manufacturing (smaller)"): the layer's work said only as what its own goods are for is its
                    # customers' work: never its own, and it supplies them
                    for_others.append(mm)
                    continue
                first = first or mm
                said.add(T.stem(w))
                in_lead = in_lead or mm.start() < lead_end
        # r3m: in a theme no official industry is the core of, the map's word is all else that places a company, so one word of a layer's
        # prose is chance: two of its words say its work (an auto-seat maker's "complete" is no contract AC maker's work)
        # vet: so does one whose official industry is far from the theme's work (NCC, a builder filed as "Civil Construction", whose "end-to-end
        # infrastructure solutions" placed it in IT services' "IT infrastructure, cloud and systems integration")
        # harness184: a company of none of the theme's official industries says its layer's work in its opening (T.opening), never only
        # past it (a passing mention: Dynamatic's "They serve clients across Aerospace, automotive and hydraulic industries", RBL Bank's
        # "credit cards, microfinance, secured retail lending ...")
        if first is not None and (own_ind or in_lead) and len(said) >= (LAYER_WORDS_MAP_ONLY if not ctx.theme_industries or f["far"] else 1):
            f["layer_work"], f["layer_work_quote"] = first.group(0), T.quote_around(raw, first.start(), first.end())
        # harness184: its layer's work said only as what its goods are for, whatever other word of the layer's its words say but too few to
        # say its work (Mold-Tek's "rigid plastic packaging for paints, lubricants, food, FMCG ...", its "packaging" one word)
        f["for_others"] = T.quote_around(raw, for_others[0].start(), for_others[0].end()) if for_others and not f["layer_work"] else ""
    # vet round 2: a commodity processor in a branded-goods theme (its own name or opening words say flour, peanuts, edible oil, sugar ...)
    f["commodity"] = ""
    if ctx.branded:
        from .vet import commodity_processor
        f["commodity"] = commodity_processor(c.name, c.about or c.map_what or "")
    f["kin_only"] = c.sources <= {"industry_kin", "description_index"} and "industry_kin" in c.sources
    f["other_kind"] = other_kind(c, ctx)
    f["other_family"] = other_family(c, ctx)
    f["idle"] = idle(c)
    f["other_regulated"] = other_regulated(c, ctx)
    f["other_way"] = other_way(c, ctx, f)
    # r3m: a retailer: the map read its way of earning as retail (high or medium confidence) and its own opening sentence says so
    f["retailer"] = c.map_model == "retail" and c.map_model_confidence in ("high", "medium") and bool(RETAILER_SAYS.search(opening))
    return f


_FOR_OTHERS = re.compile(r"\b(?:containers?|packaging|packs?|bottles?|cans|closures|caps|labels?|cartons?|boxes|films?|machinery|machines|"
                         r"equipment|parts|components?|ingredients?|chemicals?|materials?)\b[^.;:]{0,30}\bfor\b(?:[^.;:]{0,80}|"
                         # R217: a long list of whom the goods are for, while no verb opens a clause of its own work (Jash Engineering's "equipment
                         # for Water Intake Systems, Water and Waste Water Pumping Stations ..., Power, Steel, Cement, Paper & Pulp": its water
                         # gates counted as a paper mill, the largest of its part, in the live Paper theme)
                         r"(?:(?!\b(?:makes?|manufactur\w+|produc\w+|operates?|sells?|is|are|has|have|also|owns?|offers?|provides?)\b)[^.;:]){80,600})$", re.I)
_LEGAL = re.compile(r"^(?:ltd|limited|inc|corp|corporation|co|company|plc|llc|pvt|private|the)\.?$", re.I)


def _blank_name(text: str, name: str, short: bool = False) -> str:
    """vet: `text` with each place it says the company's own name (its words, legal forms aside, in order) blanked to spaces, positions kept.
    harness184 (`short`): its name's first two words too, as a description calls it ("Solar Industries is ..." of Solar Industries India Ltd)."""
    ws = [w for w in re.findall(r"[A-Za-z0-9&'-]+", str(name or "")) if not _LEGAL.match(w)]
    if not ws:
        return text
    forms = [ws] + ([ws[:2]] if short and len(ws) > 2 else [])
    for f in forms:
        rx = re.compile(r"\b" + r"\W+".join(re.escape(w) for w in f) + r"\b", re.I)
        text = rx.sub(lambda mm: " " * len(mm.group(0)), text)
    return text


def principal_kind(line: str, kinds) -> tuple[tuple, re.Match] | None:
    """r3m: the kind of business (one of `kinds`, each (name, says, theme home, layer home) as theme_data.PRINCIPAL_KINDS) a company's own
    first business sentence states first as its principal business, read as v1's theme_data.principal_kind reads it (in the sentence's head,
    never the last of a list, never said as whom it sells to), over v1's reviewed kinds and stage A's own (rules.json "kinds").
    rel164: v1's reader itself (theme_data.principal_kind_of), so fix188's rules hold here too: a company's own name names no business of it
    (IREDA, a lender, is no renewable power producer), and what follows its first "is", "are" or "engaged" after a list is no principal
    business (NMDC's "... and generation and sale of Wind Power")."""
    from ...intel import theme_data as D
    return D.principal_kind_of(line, kinds)


def other_kind(c: Cand, ctx: Ctx) -> dict | None:
    """r3m: {"kind", "said", "line"} when the company's own first business sentence states a principal business of another kind than the
    theme's (`principal_kind` over v1's reviewed table, theme_data.PRINCIPAL_KINDS, and rules.json "kinds": a cable and wire maker in Air
    conditioners, a paper trader or a fast-moving consumer goods maker in Hospitals, a maker of chemicals and ethanol in FMCG): the theme's
    name says none of the kind's home words, and its sentence says no word of the theme's name beside the kind's words (v1's other_principal,
    "of" "theme"). The first sentence of its stored description is read, then the map's line for it (fix187: the line shown may be the one
    chosen for the theme's word); None when neither states one, and None with no words (missing words never remove a member)."""
    try:
        from ...intel import theme_data as D
        kinds = tuple(D.PRINCIPAL_KINDS) + tuple(tuple(k) for k in RULES.get("kinds") or [])
        theme = str(ctx.theme_name or ctx.theme)
        tw = {w for w in D._stems(theme) if w not in D._KIND_PLAIN}
        about = str(c.about or "")
        a, b = T.sentence_at(about, 0) if about.strip() else (0, 0)
        for line in (about[a:b], c.map_what):
            line = " ".join(str(line or "").split())
            got = principal_kind(line, kinds) if line else None
            if not got:
                continue
            k, m = got
            if re.search(k[2], theme, re.I):
                continue
            rest = line[:m.start()] + " " + line[m.end():]
            if tw and not any(x == w or x.startswith(w) for x in D._stems(rest) for w in tw):
                return {"kind": k[0], "said": m.group(0), "line": line}
    except Exception as e:                      # a v1 predicate on a shape it never saw: no kind read from it
        print("theme engine: principal kind not read:", c.symbol, type(e).__name__, str(e)[:100])
    return None


# ---------- place187: a business that has stopped; a bank among non-bank lenders ----------
# Harig Crankshafts, filed as "Residential, Commercial Projects", was counted a residential developer: "used to manufacture automotive crank
# shafts ..., but operations have been discontinued since FY11 ... with plans to diversify into real estate development". A company whose own
# opening says its business has stopped (discontinued, stopped, ceased, non-operational, dormant, under liquidation) is counted by nothing:
# not its official industry, not the map's placement, not a word of a plan (verify: excluded).
IDLE_SAYS = re.compile(
    r"\b(?:operations?|business(?:es)?|production|manufacturing|activit(?:y|ies))\s+(?:has|have|had|was|were)\s+(?:been\s+|remained\s+)?"
    r"(?:discontinued|ceased|suspended|stopped|closed)\b|\b(?:discontinued|ceased|suspended|stopped|closed)\s+(?:all\s+|its\s+)?"
    r"(?:business\s+)?(?:operations|production|manufacturing)\b|\bno (?:business )?operations\b|\b(?:near-?)?dormant\b|"
    r"\bnon-?operational\b|\bunder liquidation\b", re.I)


def idle(c: Cand) -> str:
    """place187: the words of a company's own opening (T.opening: its sentences up to its first business sentence, its history aside) that
    say its business has stopped ("operations have been discontinued since FY11", "reported no business operations", "stopped manufacturing
    ferro-manganese"); "" when none do, or no words are stored (missing words never remove a member)."""
    if not c.about:
        return ""
    op = T.opening(T.own_words(c.about), c.name)
    mm = IDLE_SAYS.search(op)
    return T.quote_around(c.about, mm.start(), mm.end()) if mm else ""


def other_regulated(c: Cand, ctx: "Ctx") -> dict | None:
    """place187: {"family", "industry"} when the company's official industry is of a regulated lender family (company_engine.family's
    LENDER_FAMILIES: banks, NBFCs, insurers) that none of the theme's own families is, in a theme of such a family. The lens families keep
    them related (a bank and an NBFC both lend), but each is a licence of its own: Union Bank of India, filed as a public sector bank, is
    no non-bank lender however the map placed it (it led Non-bank lenders' "Diversified consumer and SME lending"). None else."""
    from ...company_engine import family as FA
    regulated = set(FA.LENDER_FAMILIES)
    home = tuple(ctx.home or ())
    if not home or not regulated & set(home) or not c.industry:
        return None
    ind = FA.by_industry(c.industry)
    if not ind or ind[0] not in regulated or ind[0] in home:
        return None
    return {"family": ind[0], "industry": ind[1]}


# ---------- tel182: a main business of another lens family ----------
# The Telecom map counted makers of transmission towers, transformers, cables for power and chargers (its layer "Electrical and power
# equipment makers", and Apar Industries in its fibre and cable makers) as telecom companies, in its totals. The rule, for every theme,
# in the spirit of the company engine's family.by_revenue: a company whose stated segment revenue puts most of it in another, unrelated
# lens family's business, or (no split stated) whose official industry and own words both say another such family's business, is not
# the theme's: it is left out of the theme's layers and figures, with the reason.
_NOT_PROPERTY = re.compile(r"\bintellectual property\b", re.I)    # patents and designs, never a property business (the REITs lens's "property")


def home_families(theme: str, industries=()) -> tuple:
    """The theme's own lens families: the family its name says (rules.json "families", then the lens library's rule on its name), then the
    families of its official industries (company_engine/industries.json); the name's first. () when none is known."""
    from ...company_engine import family as FA
    from ..lens import library as lens
    from .layers import family_of
    out = [family_of(theme), lens.family_for(LayerDef(id="theme", name=theme), theme)[0]]
    for i in industries or ():
        got = FA.by_industry([i])
        out.append(got[0] if got else "")
    return tuple(dict.fromkeys(f for f in out if f))


def _home(fam: str, home) -> bool:
    from ...company_engine import family as FA
    return any(FA.related(fam, h) for h in home)


def words_family(text: str, home=()) -> tuple[str, list[str]] | None:
    """(family, the words that say it) of the lens family whose names a company's own words say most (each of a family's alternatives
    counted once; the theme's own family wins a tie, then the lens precedence); a lens whose veto the words say is out. None when no
    family's names are said."""
    from ...company_engine import family as FA
    from ..lens import library as lens
    text = _NOT_PROPERTY.sub(" ", str(text or ""))
    score: dict[str, int] = {}
    for fam, sp in lens.load().items():
        if any(lens.says(v.says, text) for v in sp.vetoes):
            continue
        n = FA._hits([sp.names], text)
        if n:
            score[fam] = n
    if not score:
        return None
    top = max(score.values())
    best = sorted((f for f in score if score[f] == top), key=lambda f: (not _home(f, home), lens.get(f).precedence, f))[0]
    said = [m.group(0) for c in lens._compiled(lens.get(best).names) for m in [c.search(text)] if m]
    return best, said


def other_family(c: Cand, ctx: Ctx) -> dict | None:
    """tel182: {"family", "by", "why"} when the company's main business is another lens family's than the theme's (see the note above):
    1. its segments state a split for at least SPLIT_WHOLE of revenue (company_engine.family.revenue_buckets, each segment placed by the
       theme's family's taxonomy, then the lens names): more than REVENUE_MAJORITY in one family unrelated to the theme's makes it that
       family's; a split that gives the theme's families a majority, or none to any, keeps it (the conglomerate rule reads the rest);
    2. no split stated: its official industry is of a family unrelated to the theme's (industries.json), and the lens family its own words
       say most (words_family, over the opening of its own description) is unrelated to the theme's too.
    None when the theme's families are not known, or either reading is missing (missing words never remove a member)."""
    home = tuple(ctx.home or ())
    if not home:
        return None
    from ...company_engine import family as FA
    from ..lens import library as lens

    def name(f):
        sp = lens.get(f)
        return sp.name if sp else f
    theme_fams = " or ".join(dict.fromkeys(name(h) for h in home))
    by, total = FA.revenue_buckets(c.segments or [], home[0]) if c.segments else ({}, 0.0)
    if total >= FA.SPLIT_WHOLE:
        own = sum(v for f, v in by.items() if f != FA.OUTSIDE and _home(f, home))
        if own / total * 100 >= FA.REVENUE_MAJORITY:
            return None
        for f, v in sorted(by.items(), key=lambda kv: (-kv[1], kv[0])):
            if f != FA.OUTSIDE and not _home(f, home) and v / total * 100 > FA.REVENUE_MAJORITY:
                return {"family": f, "by": "revenue",
                        "why": f"{v / total * 100:.0f}% of its stated segment revenue is in {name(f)}'s business, not {theme_fams}'s"}
        return None
    ind = FA.by_industry(c.industry)
    if not ind or _home(ind[0], home):
        return None
    # harness184: its own words about its own business, its opening first (T.opening: up to its first business sentence), never whom it
    # serves (Exicom's "serving customers across the telecom and data centre sectors" and "batteries for telecom and data centres" say no
    # telecom business of its own; Skipper's "serving utilities, telecom operators, ..." no power business): the whole opening of its
    # words only when its opening names no family's business
    own = T.own_words(c.about or "") if c.about else ""
    got = None
    # (its own name blanked: Solar Industries' "Solar" says no solar business of the explosives maker, fix188's rule)
    for words in (T.whom_blanked(_blank_name(T.opening(own, c.name), c.name, True)),
                  T.whom_blanked(_blank_name(own[:T.DESCRIBED_HEAD], c.name, True))):
        got = words_family(words, home) if words.strip() else None
        if got:
            break
    if not got or _home(got[0], home):
        return None
    said = ", ".join(f"“{w}”" for w in got[1][:3])
    return {"family": got[0], "by": "industry_words", "industry": ind[1],
            "why": (f"its official industry (“{ind[1]}”) is {name(ind[0])}'s and its own words say {name(got[0])}'s business most "
                    f"({said}), not {theme_fams}'s")}


# ---------- int198: a value-chain supplier of another family is adjacent, never left out ----------
# lens200's families made other_family (tel182) leave out the suppliers a theme's value chain names: Garden Reach (a shipyard) in Ports
# and shipping's "Shipbuilding and repair", PACCAR (a truck maker) in Railroads and trucking's "Rail and truck equipment makers", Lloyds
# Engineering in Oil and gas's "Oilfield services and equipment makers", and KEC (an EPC contractor that lays oil and gas pipelines). The
# owner's decision: a member that a supplier, equipment or value-chain layer places, or whose own opening says it is the contractor that
# builds the theme's plant, is an adjacent participant (listed with its layer, in no total), never excluded. Every other company of
# another family stays excluded.
# (a layer of contractors is not one: the theme's own work done for hire, where a company of another business is a slip of the map, The
# GEO Group's prisons in Homebuilders' "Specialty and commercial construction contractors"; a contractor is kept by its own words below)
SUPPLIER_LAYER = re.compile(r"\bequipment\b|\bsuppliers?\b|\bshipbuild\w*|\bshipyards?\b|\bcomponents?\b|\bmachinery\b", re.I)
CONTRACTOR_SAYS = re.compile(r"\bEPC\b|\bengineering,? procurement,? (?:and )?construction\b|\b(?:turnkey|engineering|EPC) contractors?\b",
                             re.I)


# rel225 (Nippon Telegraph & Telephone, "the largest provider of fixed and mobile voice related services", listed with the makers of chip
# equipment for the "telecommunications equipment" among what it sells): who runs a telephone network supplies no maker's plant
def _runs_network(text: str) -> bool:
    from ...intel.theme_kinds import RUNS_NETWORK
    return bool(RUNS_NETWORK.search(text))


def value_chain_supplier(c: Cand, ctx: Ctx, layer_id) -> str | None:
    """int198: why a company of another lens family stays in the theme as an adjacent participant (the note above), else None: the layer
    that places it supplies the theme's businesses by its name (equipment, suppliers, shipbuilding, components, machinery), or
    its own opening says it is an EPC or engineering contractor and a layer of the theme places it."""
    x = ctx.layer(layer_id) if layer_id else None
    if x is None:
        return None
    m = SUPPLIER_LAYER.search(x.name or "")
    if m and _runs_network(T.own_words(c.about or "")[:T.DESCRIBED_HEAD]):
        return None
    if m:
        return f"the theme's value chain places it in “{x.name}”, a layer that supplies the theme's businesses"
    own = T.opening(T.own_words(c.about or ""), c.name) if c.about else ""
    m = CONTRACTOR_SAYS.search(own)
    if m:
        return f"its own words say it is a contractor that builds the theme's plant (“{m.group(0)}”), placed in “{x.name}”"
    return None


# ---------- strict188: of the theme's official industry, but its own words say another business ----------
# Software's 3D printer maker, a robot maker and a maker of building interiors, and IT services' maker of engineering products, were counted
# core only because their official industry is the theme's ("Services-Prepackaged Software", "Computers - Software & Consulting"). Official
# industry alone never makes a company the theme's: one whose own words say it earns another way than the theme's companies do, and name
# none of the theme's own work, is no core member. The way it earns is read as the app reads it everywhere (theme_check.stated_model: making,
# trading, developing property, ... in so many words), in its opening, and checked against the theme's map, whose own reading of the company
# must be of the same family (two readings, as other_family's). A company whose words are silent keeps what its official industry says.
def theme_ways(ctx: Ctx) -> set[str]:
    """strict188: the theme's own ways of earning (theme_check's model families): the map's family of most of its companies, and that of each
    core layer (an adjacent layer's aside); the families of making (own products, parts, contract making) are one way here."""
    from ...intel import theme_check as TC
    out = {ctx.home_earns} | {ctx.earns.get(x.id) or "" for x in ctx.layers if x.role == "core"}
    out.discard("")
    return out | (set(TC.MAKING_FAMILIES) if out & set(TC.MAKING_FAMILIES) else set())


def _way_said(md: str, words: str) -> re.Match | None:
    """strict188: the words that say a way of earning (`md`, a theme_check model) in a company's words, for its quote."""
    from ...intel import theme_check as TC
    fam = TC.model_family(md)
    rxs = [TC.MODEL_SAYS.get(md), TC.OWN_SAYS.get(md), TC.MAKER_SAYS if fam in TC.MAKING_FAMILIES else None,
           TC.DISTRIBUTOR_SAYS if fam == "resale" else None, TC.TRADER_SAYS if fam == "resale" else None, TC.MAKING_ANY]
    for rx in rxs:
        mm = re.search(rx, words, re.I) if rx else None
        if mm:
            return mm
    return None


def other_way(c: Cand, ctx: Ctx, f: dict) -> dict | None:
    """strict188: {"model", "family", "quote", "why"} when a company of the theme's official industry earns another way than the theme's
    companies by its own words (the note above), else None:
    1. its own words name none of the theme's own work: no principal word of the theme's product (one item of a list, or a word past its
       opening, is none), no word of its map layer's work, no segment of the theme's business;
    2. its opening (T.opening: up to its first business sentence, its own name and whom it serves blanked) states a way of earning
       (theme_check.stated_model), or says it makes things with no word of trading (a maker's way); one the map placed in a layer of its own
       is read on to the head of its description (T.DESCRIBED_HEAD) when its opening states none, as other_family reads it;
    3. the words that state it are no item of a list of what it offers (T.list_item);
    4. that way's family is none of the theme's (theme_ways), and the map reads the company as earning the same family's way (c.map_model).
    None with no words stored, or words too vague to state a way (missing words never remove a member: its official industry still
    supports the map's placement)."""
    if not c.about or not f.get("industry_theme"):
        return None
    seg = f.get("seg")
    if (f.get("hit") and f.get("principal") and not f.get("term_only")) or f.get("layer_work") or (
            seg and seg.get("pct") is not None and seg["pct"] >= SEGMENT_MIN):
        return None
    from ...intel import theme_check as TC
    own = T.own_words(c.about)
    reads = [(T.opening(own, c.name), True)] + ([(own[:T.DESCRIBED_HEAD], False)] if f.get("map_placed") else [])
    md, said = "", None
    for words, lead in reads:
        words = T.whom_blanked(_blank_name(words, c.name, True))
        if not words.strip():
            continue
        md = TC.stated_model(words)
        if not md and lead and re.search(TC.MAKING_ANY, words, re.I) and not re.search(TC.TRADER_SAYS, words, re.I):
            md = "manufacturing"          # its opening says it makes things, and names no trading: a maker's way
        if md:
            said = _way_said(md, words)
            break
    if said is not None and T.list_item(c.about, said.start()):
        return None                       # one item of a list of what it offers is no way it earns ("..., Blockchain based Payment Networks")
    fam = TC.model_family(md)
    ways = theme_ways(ctx)
    if not fam or not ways or fam in ways:
        return None
    mf = TC.model_family(c.map_model)
    if not mf or not (mf == fam or {mf, fam} <= set(TC.MAKING_FAMILIES)):
        return None
    quote = T.quote_around(c.about, said.start(), said.end()) if said else f.get("opening") or ""
    what = TC.MODELS[md][1] if md in TC.MODELS else md
    return {"model": md, "family": fam, "quote": quote,
            "why": (f"its own words say it earns as one of “{what}” (“{quote[:140]}”), not as the theme's companies do, and name none of the "
                    f"theme's own work: its official industry (“{(c.industry or [''])[-1]}”) alone never makes it the theme's")}


WHOLE_BANK = re.compile(r"\bbanks?\b", re.I)


def conglomerate_of(c: Cand, ctx: Ctx) -> str:
    """r1m: why the company is a conglomerate (a group of several businesses whose figures are the whole group's), "" when it is not: v1's
    is_diversified read as a feature (its reported segments, an official industry of a conglomerate or of a diversified business other than
    the theme's own, its own words naming other businesses, else v1's list of groups known to run several)."""
    try:
        from ...intel import theme_data as D
        words = D._stems(" ".join([ctx.theme_name or ctx.theme] + list(ctx.theme_industries) + ctx.layer_names))
        if not D.is_diversified({"symbol": c.symbol, "industry": list(c.industry)}, c.segments or None, words, c.about):
            return ""
    except Exception as e:                      # a v1 predicate on a shape it never saw: not read as a conglomerate
        print("theme engine: v1 conglomerate rule not read:", c.symbol, type(e).__name__, str(e)[:100])
        return ""
    ind = " > ".join(c.industry)
    if c.segments:
        return "its reported segments are of several businesses"
    if c.symbol in D.DIVERSIFIED:
        return "a group known to run several businesses"
    if ind and re.search(r"conglomerate|diversified", ind, re.I):
        return f"its official industry is “{(c.industry or [''])[-1]}”"
    return "its own words name the other businesses it runs"


def v1_adjacency(c: Cand, ctx: Ctx) -> dict | None:
    """r1m: v1's reading of the company's own principal business as another kind than the theme's (layers.company_adjacency), or None."""
    from .layers import company_adjacency
    try:
        return company_adjacency({"name": c.name, "industry": (c.industry or [""])[-1], "what": c.map_what, "model": c.map_model,
                                  "model_confidence": c.map_model_confidence}, ctx.theme_name or ctx.theme, ctx.theme_name, c.about,
                                 c.segments or None, c.map_layer if not c.map_official else "", ctx.map_words)
    except Exception as e:                      # a v1 predicate on a shape it never saw: no adjacency from it
        print("theme engine: v1 adjacency not read:", c.symbol, type(e).__name__, str(e)[:100])
        return None


def own_work(said: str, ctx: Ctx) -> bool:
    """r1m: whether what a company's words say it does (retailing, dealing, distribution of ...) is the work a core layer of the theme is
    named for (an "Integrated power distribution" layer: a utility distributing electricity is the theme's own, never its customer)."""
    key = str(said or "").split()[0][:6].lower() if str(said or "").split() else ""
    return bool(key) and any(x.role == "core" and key in x.name.lower() for x in ctx.layers)


def one_word_only(c: Cand, f: dict, ctx: Ctx) -> bool:
    """word250: whether all that makes a company of the theme is one wide word of its description that isn't the theme's name ("power" in Utilities), when it is of
    another official industry and the theme's map never placed it."""
    hit = T.norm(f["hit"])
    return (len(hit.split()) == 1 and hit not in T.norm(ctx.theme.split("(")[0]).split() and bool(ctx.theme_industries) and bool(c.industry) and not f["industry_theme"]
            and not f["map_placed"] and not (f["seg"] and (f["seg"]["pct"] or 0) >= SEGMENT_MAIN) and "must_list" not in c.sources)


# ---------- the rule verdict ----------
def rule_verdict(c: Cand, f: dict, ctx: Ctx) -> Verdict:
    v = Verdict(symbol=c.symbol, role="unconfirmed", by="rule")
    product = next((p["said"] for p in ctx.phrases if p["of"] == "theme"), ctx.theme)
    if c.listed is False:
        v.role, v.confidence = "excluded", "high"
        v.reasons.append("no longer on its market's list of companies")
        return v
    if c.page == "404" or (c.facts is None and not c.about and not (f["industry_theme"] and f["map_placed"] and c.map_verified)):
        v.gaps.append("page_404" if c.page == "404" else "no_figures")
        if not c.about:
            v.gaps.append("no_description")
        v.reasons.append("its page can't be read (not found), so no figure of it is stored" if c.page == "404"
                         else "no stored page or description of it")
        if f["hit"]:
            v.quote, v.layer = f["quote"], best_layer(c, ctx, f["quote"])
        return v
    if c.facts is None and not c.about:
        # r1m: placed by the map in a layer of the theme's own official industry and confirmed there by v1's check, with nothing of its own
        # stored here yet: decided on that placement and industry below, its missing page and words reported as data gaps
        v.gaps += ["no_figures", "no_description"]
    seg = f["seg"]
    # harness184: whom it sells others' goods to only where the words that say so come before the theme's product (Kakatiya Cement's "deals
    # in all kinds of Portland Cement, sugar, generation and distribution of power" distributes power, never cement)
    cust = CUSTOMER_SAYS.search(f["quote"][:max(0, f["quote"].find(f["hit"]))] if f["hit"] in f["quote"] else f["quote"]) if f["hit"] else None
    # r3m: a retailer whose own words name the theme's product sells others' goods to consumers: a customer of the theme's makers, unless
    # retailing is a core layer's own work (FMCG's supermarket chains)
    shop = RETAILER_SAYS.search(f["opening"]) if f["hit"] and f.get("retailer") else None
    if (cust or shop) and not f["term_only"] and not own_work((cust or shop).group(0), ctx):
        v.role, v.confidence, v.quote = "customer", "medium", f["quote"]
        v.reasons.append(f"its own words say it sells others' “{f['hit']}” (a retailer or distributor): a customer of the theme's makers")
    elif f["hit"] and f["principal"] and not f["term_only"] and one_word_only(c, f, ctx):
        # word250 (the live Utilities, 27 Dec: Havells, a dye maker and a gearbox maker counted as utilities for the one word "power")
        v.role, v.confidence, v.quote = "adjacent", "medium", f["quote"]
        v.reasons.append(f"its own words name only the one word “{f['hit']}”, and its official industry (“{c.industry[-1]}”) is none of the theme's: an adjacent "
                         "participant, in no total")
    elif f["hit"] and f["principal"] and not f["term_only"]:
        v.role, v.confidence, v.quote = "core", "high", f["quote"]
        v.layer = best_layer(c, ctx, f["quote"])
        v.reasons.append(f"its own description names “{f['hit']}” as its business")
    elif f["hit"]:
        v.quote = f["quote"]
        # harness184: a mention is evidence for the map's own placement only: it never moves the company from its map layer
        v.layer = (f.get("mapped_layer") if f.get("mention") else None) or best_layer(c, ctx, f["quote"])
        if seg and seg["pct"] is not None and seg["pct"] >= SEGMENT_MAIN:
            v.role, v.confidence = "core", "medium"
            v.evidence.append(("segment", f"{seg['name']}: {seg['pct']:g}% of revenue"))
            v.reasons.append(f"its “{seg['name']}” segment, {seg['pct']:g}% of revenue, is the theme's business")
        elif seg and seg["pct"] is not None and seg["pct"] >= SEGMENT_MIN:
            v.role, v.confidence = "conglomerate_segment", "medium"
            v.evidence.append(("segment", f"{seg['name']}: {seg['pct']:g}% of revenue"))
            v.reasons.append(f"counted by its “{seg['name']}” segment ({seg['pct']:g}% of revenue) only")
        elif f.get("many") and not f["term_only"]:
            # harness184: named past its opening only as one of a long list of what it makes (Havells' "a wide spectrum of products,
            # including Industrial & Domestic Circuit Protection Devices, Cables & Wires, Motors, Fans, ..., Air Conditioners, ..."): one
            # product among many, however the map placed it: an adjacent participant
            v.role, v.confidence = "adjacent", "medium"
            v.reasons.append(f"its own words name “{f['hit']}” only past the sentence that says its business, as one of a long list of what "
                             "it makes: an adjacent participant, in no total")
        elif f["map_placed"] and not f["term_only"] and f.get("via"):
            # vet: a group that runs the theme's business through a company of its own (Centrum Capital's Unity Small Finance Bank) is
            # not of it: an adjacent participant, whatever its map layer
            v.role, v.confidence = "adjacent", "medium"
            v.reasons.append(f"its own words name “{f['hit']}” only as a company it runs its business through; its own business is "
                             "another: an adjacent participant, in no total")
        elif (f["map_placed"] and not f["term_only"] and f.get("long_list") and ctx.theme_industries and c.industry and not f["industry_theme"]
              and not f["conglomerate"]):
            # vet (NVIDIA among us-software's "Data and developer infrastructure software": "hardware, systems, software, algorithms ..."):
            # in a theme with official industries of its own, one item of a long list of what it brings together, from a company of none
            # of them, is no member however the map placed it: an adjacent participant (a group of several businesses lists them all, and
            # is read by the conglomerate rule instead)
            v.role, v.confidence = "adjacent", "medium"
            v.reasons.append(f"its own words name “{f['hit']}” only as one item of a long list, and its official industry "
                             f"(“{(c.industry or [''])[-1]}”) is none of the theme's: an adjacent participant, in no total")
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
    elif f["industry_theme"] and f["v1_placed"]:
        v.role, v.confidence = "core", "medium"
        v.layer = best_layer(c, ctx)
        v.evidence.append(("industry_code", f["industry"]))
        v.reasons.append(f"of the theme's official industry “{(c.industry or [''])[-1]}”")
    elif f["industry_theme"] and f["map_placed"] and f["layer_work"]:
        # r1m (item 4): one v1 never placed, its own words saying its map layer's work
        v.role, v.confidence = "core", "medium"
        v.layer = best_layer(c, ctx, f["layer_work_quote"])
        v.quote = f["layer_work_quote"]
        v.evidence.append(("industry_code", f["industry"]))
        v.reasons.append(f"of the theme's official industry “{(c.industry or [''])[-1]}”, and its own words say its map layer “{c.map_layer}”'s "
                         f"work (“{f['layer_work']}”)")
    elif f["industry_theme"]:
        # r1m (item 4): a company of the theme's official industry that v1 never placed enters only on its own words: listed, unconfirmed
        v.role, v.confidence = "unconfirmed", "low"
        if not c.about:
            v.gaps.append("no_description")
        v.reasons.append(f"of the theme's official industry “{(c.industry or [''])[-1]}”, but the theme's map never placed it and "
                         + (f"its own words never name “{product}”" if c.about else "no words of its own are stored")
                         + ": listed, unconfirmed, in no figure")
    elif f["map_placed"] and f.get("for_others"):
        v.role, v.confidence, v.quote = "supplier", "medium", f["for_others"]
        v.reasons.append(f"its own words name its map layer's work only as what its goods are for (“{f['for_others'][:120]}”): a supplier "
                         "of the theme's makers, never counted")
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
    elif f["map_placed"] and (f["layer_work"] or c.map_verified or c.curated):
        v.role, v.confidence = "core", "medium"
        v.layer = best_layer(c, ctx, f["layer_work_quote"])
        v.quote = f["layer_work_quote"] or (T.quote_around(c.about, 0, 1) if c.about and (c.map_verified or f["layer_work"]) else "")
        v.reasons.append(f"the theme's map places it in “{c.map_layer}” and its own words say that layer's work (“{f['layer_work']}”)"
                         if f["layer_work"] else f"the theme's map places it in “{c.map_layer}”, confirmed on its own words by the map's check"
                         if c.map_verified else f"the theme's map places it in “{c.map_layer}” and the theme's curated list names it")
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
