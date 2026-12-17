"""vet (13 Dec 2026): before a map layer is counted, is its business the theme's own?

The FMCG golden deck counted a "Value retail supermarket chains" part (DMart), a "Hotels and resorts and education" part and an
"Agri-processing, edible oil and rice" part (its largest, AWL Agri) as the theme's own, while HUL, Nestle, Dabur and Marico were buried
under them. r3m's `classify.unsaid_layers` asked the question only for a theme no official industry is the core of; this asks it of every
theme's every core layer, and says why on each decision (`Vetted.evidence`, kept in the build's `layers_how["vetted"]`).

A layer is of another business, and so adjacent (its companies listed with it, in no total), when:
1. its name states another kind of business than the theme's, one the theme's own name does not state and its definition (the first
   sentence of the map's summary) does not name, it names none of the theme's product, and the map does not read its companies as earning
   the theme's own way (the map's model family of most of the theme's companies: "Retail and net lease landlords" are landlords): a retailer of the theme's goods (`retail`, supermarket chains), hotels, leisure and travel, education, media, contractors, and
   v1's own layer rules (theme_data: financiers, distributors and traders, advertising, payments, telecom operators; fix188's IT services
   and government contractors); or
2. (place187) its name says no work of its own, only how its companies earn (the map's grouping by how they earn: "Makers of their own
   products"), and the map reads them as earning another way than the theme's own (Software's "Makers of their own products": Broadcom,
   Cisco, Axon, Trade Desk, NerdWallet, an avionics maker and a quantum-chip fab, counted as software makers); or
3. in a theme whose definition says its companies earn on their brands, its name states processing (refining, crushing, milling, processors)
   and its own description says its economics are a commodity's (thin margins, commodity prices, bulk), while the theme's definition (the
   first sentence of the map's summary) names none of its work: a commodity processor beside a branded-goods theme;
and its companies do not say otherwise: a layer most of whose companies' own words name the theme's product as their principal business
stays the theme's (the evidence says so).

Its companies are then decided as every adjacent layer's are (verify.py): an adjacent participant, unless its own words name the theme's
product as its principal business (verify.strong_core), or its official industry says a core layer's work (classify.clear_move moves it
there: Marico, filed as personal care, out of FMCG's agri-processing part)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..contracts import LayerDef
from . import text as T
from .layers import layer_id

# (the kind of business, what a layer's name says it by, what a theme's own name says when it is the theme's)
OTHER_KINDS = (
    ("retailers of the theme's goods", r"\bretail\w*|\bsupermarkets?\b|\bhypermarkets?\b|\bdepartment stores?\b|\bstore chains?\b|"
     r"\be-?commerce\b|\bmarketplaces?\b", r"\bretail|\bstores?\b|\be-?commerce|\bmarketplace|\bshopping|\bconsumer discretionary"),
    ("hotels, leisure and travel businesses", r"\bhotels?\b|\bresorts?\b|\bhospitality\b|\brestaurants?\b|\bamusement\b|\bleisure\b|"
     r"\btravel\b|\btourism\b", r"\bhotel|\bresort|\bhospitality|\brestaurant|\bleisure|\btravel|\btouris|\bconsumer services"),
    ("education businesses", r"\beducation\b|\bcourses\b|\bschools?\b|\bcoaching\b", r"\beducat|\bschool|\blearning|\bedtech|\bcoaching"),
    ("media businesses", r"\bmedia\b|\bbroadcast\w*|\bpublishing\b|\bentertainment\b|\bcontent\b", r"\bmedia|\bbroadcast|\bentertain|"
     r"\bpublish|\bstreaming|\bcontent"),
    ("construction contractors", r"\bconstruction contract(?:s|ors?)?\b|\bcivil contractors?\b|\bEPC\b", r"\bconstruct|\binfrastructure|\bepc\b|\bengineering|"
     r"\bcapital goods|\bcontract"),
)
PROCESSING = re.compile(r"\bprocessing\b|\bprocessors?\b|\brefin(?:ing|ers?|eries|ery)\b|\bcrush\w*|\bmill(?:s|ing|ers?)\b", re.I)
COMMODITY_ECONOMICS = re.compile(r"\bcommodit(?:y|ies)\b[^.]{0,40}\b(?:prices?|cycles?|spreads?)\b|\bthin margins?\b|\bin bulk\b|\bbulk\b", re.I)
BRANDED_THEME = re.compile(r"\bearn\w*\s+(?:\w+\s+){0,3}on\s+(?:their\s+)?brands?\b|\bbrand (?:strength|equity|power|loyalty)\b|"
                           r"\bestablished brands\b", re.I)
COMMODITY = "commodity processors"
NO_WORK = "businesses that earn another way than the theme's"      # place187: rule 2's kind
OWN_WORDS_SHARE = 0.5
# vet round 2: a company's own principal words that say it processes or trades a commodity (flour, peanuts, edible oil, sugar, starch,
# cashew kernels, grains, fishmeal, fruit pulp), and those that say its business is branded consumer goods
COMMODITY_SAYS = re.compile(
    r"\broller flour mills?\b|\bflour mills?\b|\b(?:wheat|maize|rice|dal|pulses?) milling\b|\bwheat flour\b|\batta\b|\bsolvent extraction\b|"
    r"\b(?:edible |mustard |vegetable )?oil (?:extraction|refin\w*|mills?)\b|\brefin\w* (?:of )?(?:edible |vegetable )?oils?\b|\boilseeds?\b|"
    r"\bpeanuts?\b|\bgroundnuts?\b|\braw cashew\b|\bcashew kernels?\b|\bstarch(?:es)?\b|\bliquid glucose\b|\bfood ?grains?\b|"
    r"\bagri(?:cultural)? (?:produce|commodit\w*)\b|\bagro[- ]?(?:processing|commodit\w*)\b|\bagricultur\w* commodit\w*|\bsugar\b(?![- ]free)|"
    r"\bfishmeal\b|\bfish oil\b|\bfruit pulps?\b|\bdehydrated vegetables\b|\bbasmati\b", re.I)
BRANDED_SAYS = re.compile(r"\bbranded (?:consumer|packaged|foods?|products|snacks)\b|\bconsumer (?:products|goods|brands)\b|\bFMCG\b|\bfast[- ]moving consumer\b|"
                          r"\bpackaged (?:foods?|food products|snacks)\b|\bbiscuits?\b|\bsnacks?\b|\bconfectioner\w*", re.I)


def branded_theme(m: dict) -> bool:
    """Whether the theme's definition says its companies earn on their brands (the map's summary)."""
    return bool(BRANDED_THEME.search(" ".join(str((m or {}).get("summary") or "").split())))


def commodity_processor(name: str, about: str) -> str:
    """vet round 2: the words of a company's name or opening sentences that say it processes or trades a commodity, "" when none do or its
    own words name branded consumer goods as its business (Gujarat Peanut & Agri Products, "the processing and export of peanuts and other
    agricultural commodities"; Kovilpatti Lakshmi Roller Flour Mills, whose flour brand sells to hotels and restaurants: a brand of a
    commodity is no consumer brand; never Bikaji, "one of India's largest ethnic snacks" makers)."""
    text = " ".join(str(about or "").split())
    a, b = T.sentence_at(text, 0) if text else (0, 0)
    c, e = T.sentence_at(text, b + 1) if text and b < len(text) else (b, b)
    head = text[a:max(b, e)][:500]
    mm = COMMODITY_SAYS.search(f"{name or ''}. {head}")
    if not mm or BRANDED_SAYS.search(head):
        return ""
    return mm.group(0)        # more than this share of a layer's companies naming the theme's product as their business keeps it the theme's


@dataclass
class Vetted:
    """A map layer judged of another business than the theme's: adjacent, with the evidence."""
    layer: str
    kind: str
    why: str
    evidence: dict = field(default_factory=dict)
    adjacent: bool = True              # False: of another business by its name, kept the theme's on its companies' own words


def _definition(m: dict) -> str:
    """The theme's definition: the first sentence of the map's summary."""
    s = " ".join(str((m or {}).get("summary") or "").split())
    a, b = T.sentence_at(s, 0) if s else (0, 0)
    return s[a:b]


def _keys(text: str) -> set:
    return {T.stem(w)[:6] for w in re.findall(r"[A-Za-z]{4,}", str(text or "")) if w.lower() not in T.GENERIC}


def _kind_of_name(theme: str, sector: str, name: str, definition: str = "") -> tuple[str, str] | None:
    """(kind, the words that say it) when a layer's name states another kind of business than the theme's name does, else None: the
    kinds above, then v1's layer rules (theme_data.model_layer, services_layer: financiers, distributors, advertising, payments, telecom,
    IT services and government contractors), read as they are."""
    own = f"{theme} {sector}"
    for kind, says, home in OTHER_KINDS:
        mm = re.search(says, name, re.I)
        # the theme's own name states it, or its definition names it among the theme's businesses ("Home builders, landlords of offices
        # and malls, and building contractors"): the theme's own
        if mm and not re.search(home, own, re.I) and not (_keys(mm.group(0)) & _keys(definition)):
            return kind, mm.group(0)
    try:
        from ...intel import theme_data as D
        for fn in (D.model_layer, D.services_layer):
            got = fn(sector or theme, name)
            if got:
                return str(got.get("kind") or "another business"), str(got.get("text") or "")
    except Exception as e:                  # a v1 predicate on a shape it never saw: no kind read from it
        print("theme engine: v1 layer rule not read:", name, type(e).__name__, str(e)[:100])
    return None


def _commodity(m: dict, x: LayerDef, desc: str) -> str:
    """Why a layer is a commodity processor beside a branded-goods theme ("" when it is not; see the module's note, rule 2)."""
    summary = " ".join(str((m or {}).get("summary") or "").split())
    pm = PROCESSING.search(x.name)
    if not pm or not BRANDED_THEME.search(summary):
        return ""
    ce = COMMODITY_ECONOMICS.search(desc or "")
    if not ce:
        return ""
    work = {T.stem(w) for w in re.findall(r"[A-Za-z]{3,}", x.name) if w.lower() not in T.GENERIC} - {T.stem(pm.group(0))}
    if work & {T.stem(w) for w in re.findall(r"[A-Za-z]{3,}", _definition(m))}:
        return ""
    return (f"its name says “{pm.group(0)}” and its own description says its economics are a commodity's (“{ce.group(0)}”), while the "
            f"theme's companies earn on their brands and its definition names none of its work")


def _families(m: dict) -> dict[str, str]:
    """{layer id: the map's read of how the layer's companies earn (its model's family: making, resale, property, ...)}."""
    return {layer_id(v.get("layer")): str((v.get("model") or {}).get("family") or "") for v in (m or {}).get("value_chain") or []
            if v.get("layer") and isinstance(v.get("model"), dict) and (v.get("model") or {}).get("family")}


map_families = _families          # tel182: the public name classify's trust rule reads it by


def _home_family(m: dict, fam: dict) -> str:
    """The theme's own way of earning: the family of most of the companies the map placed in its AI layers ("" when the map reads none)."""
    from collections import Counter
    n: Counter = Counter()
    for v in (m or {}).get("value_chain") or []:
        f = fam.get(layer_id(v.get("layer"))) if v.get("layer") and not v.get("official") else None
        if f:
            n[f] += len(v.get("companies") or [])
    return n.most_common(1)[0][0] if n else ""


home_family = _home_family      # place187: the public name the build reads the theme's own way of earning by


def _no_work(m: dict, x: LayerDef, fam: dict, home: str) -> str:
    """place187: why a layer is of businesses that earn another way than the theme's (the module's note, rule 2), "" when it is not: its name
    and includes say no work of their own (classify.work_stems: none but generic and doing words), and the map reads its companies as earning
    another way (its model's family) than most of the theme's companies."""
    from .classify import work_stems
    f = fam.get(x.id) or ""
    if not f or not home or f == home or work_stems(" ".join([x.name] + list(x.includes))):
        return ""
    line = next((str((v.get("model") or {}).get("line") or "") for v in (m or {}).get("value_chain") or []
                 if v.get("layer") and layer_id(v["layer"]) == x.id and isinstance(v.get("model"), dict)), "")
    line = line.split(". ")[0].rstrip(".")
    return (f"its name says no work of its own, only how its companies earn (“{line}”)" if line else
            "its name says no work of its own, only how its companies earn") + ", not the theme's own way"


def _named_for_product(theme: str, x: LayerDef) -> bool:
    """Whether a layer's name names the theme's product: an item of it with a word of the theme's name, or the theme's own acronym (an
    acronym of another business, "IT" of "IT services and government contractors" in Software, never)."""
    tw = {T.stem(w) for w in re.findall(r"[A-Za-z]{3,}", re.split(r"\(", theme)[0]) if w.lower() not in T.GENERIC}
    acr = {a.rstrip("s") for a in T.theme_acronyms(theme)}
    for p in T.product_phrases(theme, [x.name] + list(x.includes)):
        if p["of"] == "layer" and ((set(p["words"]) & tw) or (p.get("acronym") and p["acronym"].rstrip("s") in acr)):
            return True
    return False


def _says_product(c, phrases: list[dict]) -> bool:
    """Whether a company's own words name the theme's product as its principal business (never as one item of a list)."""
    about = T.own_words(c.about or "") if c.about else ""
    hit = T.own_phrase(about, phrases) if about else None        # harness184: its first business sentence, never whom it serves
    return bool(hit) and not T.list_item(c.about or "", hit[1])


def vet(m: dict, theme: str, layers: list[LayerDef], cands: dict, phrases: list[dict], theme_industries=()) -> dict[str, Vetted]:
    """{layer id: Vetted} of the theme's core layers that read as another business (see the module's note), each adjacent unless its
    companies' own words keep it the theme's; {} when none does."""
    sector = str((m or {}).get("sector") or theme)
    desc = {layer_id(v.get("layer")): " ".join(str(v.get("description") or "").split())
            for v in (m or {}).get("value_chain") or [] if v.get("layer")}
    theme_ph = [p for p in phrases if p["of"] == "theme"]
    inds = {T.norm(i) for i in theme_industries or ()}
    fam = _families(m)
    home = _home_family(m, fam)
    out: dict[str, Vetted] = {}
    for x in layers:
        if x.role != "core":
            continue
        if _named_for_product(theme, x):
            continue                        # a layer named for the theme's product is the theme's ("Telecom infrastructure services and EPC")
        d = desc.get(x.id) or x.definition or ""
        got = _kind_of_name(theme, sector, x.name, _definition(m))
        if got and home and fam.get(x.id) == home:
            got = None                      # its way of earning is the theme's own: the kind word qualifies its work ("Retail ... landlords")
        if got:
            kind, said = got
            why = f"its name says “{said}”" if len(said) < 40 else said
        else:
            why = _commodity(m, x, d)
            kind = COMMODITY if why else ""
            if not kind:
                why = _no_work(m, x, fam, home)
                kind = NO_WORK if why else ""
        if not kind:
            continue
        mine = [c for c in cands.values() if c.map_layer and not c.map_official and layer_id(c.map_layer) == x.id and c.listed is not False]
        says = [c.symbol for c in mine if _says_product(c, theme_ph)]
        of_theme = [c.symbol for c in mine if c.industry and T.norm(c.industry[-1]) in inds]
        ev = {"layer": x.name, "kind": kind, "rule": why, "description": d[:200], "companies": len(mine), "own_words_name_the_product": says,
              "of_the_theme_industries": of_theme}
        if mine and len(says) > OWN_WORDS_SHARE * len(mine):
            out[x.id] = Vetted(layer=x.name, kind=kind, evidence=ev, adjacent=False,
                               why=(f"the theme's map layer “{x.name}” reads as {kind} ({why}), but the own words of {len(says)} of its "
                                    f"{len(mine)} companies name the theme's product as their business: the theme's own layer"))
            continue
        out[x.id] = Vetted(layer=x.name, kind=kind, evidence=ev,
                           why=(f"the theme's map layer “{x.name}” is of {kind}, not the theme's own business ({why}; the own words of "
                                f"{len(says)} of its {len(mine)} companies name the theme's product as their business)"))
    return out
