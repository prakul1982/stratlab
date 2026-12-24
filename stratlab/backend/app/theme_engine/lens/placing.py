"""R217: the lens family of a theme's part, settled once by the companies in it, never by a word of its description.

Why (the owner, 24 Dec, on the Paper theme): its mills were read through the telecom lens (ARPU, subscribers, churn: "15 of the 18 measures are
not disclosed") because their part's description said "Margins rest on owning fibre supply". Read over every live theme, each part placed by
a word of its description alone was wrong (packaging converters as power: "pricing power"), and some placed by a loose word of their name
were too: "Clinical-stage platform developers" as real estate, "TV channels and news broadcasting" as auto parts ("casting"), makers of
transformers and cables as power generators.

The rule, for every theme and both markets, in order:
1. a family most of the part's companies are officially filed under (VOTES_MIN companies or more, and SHARE_OVER of those whose industry is
   known): it is the part's, whatever its name says, unless the name says a family related to it (a "Diagnostic chains" part of companies filed
   as healthcare providers stays with its name) or the filed industry is too broad to say a business (COARSE);
2. the family the part's name says (the lens files' `names`, less their vetoes);
3. a family at least half of its companies are filed under, two or more;
4. the family the theme's name says, unless its companies are filed under other businesses (THEME_SHARE of those with a known industry must be
   filed under that family or a related one).
Otherwise none: the part is shown on the measures every company files (revenue, margins, returns, debt, valuation) and no industry's own.

A US company's family is the US one (company_engine/us_family); a theme reads the lens it belongs to (US_PARENT). Pure: the industries are the
members' own, as the membership holds them."""
from __future__ import annotations

import re
from collections import Counter

from ..contracts import Company, LayerDef, Membership
from . import library as L

VOTES_MIN = 3
SHARE_OVER = 0.6
SHARE_SOME = 0.5
THEME_SHARE = 1 / 3
# an industry name given to unlike businesses: it says nothing against a part's own name (a contract maker of electronics, a drone maker)
UNSAID = "?"
COARSE = frozenset({"explosives", "industrial products", "other industrial products", "industrial manufacturing", "engineering services", "diversified",
                    "commercial services & supplies", "diversified commercial services", "trading & distributors", "distributors",
                    "investment company", "holding company", "services-business services, nec", "blank checks",
                    "services-computer processing & data preparation"})
# a US filing's software and computer-service names hold card processors, exchanges and drug designers: they never overrule a part's own name
SOFT = {"US": frozenset({"software", "it_services"})}
# a US family -> the theme lens it is read through ("" none: the measures every company files)
US_PARENT = {"life_insurance": "insurance", "mortgage_insurance": "insurance", "insurance_brokers": "insurance", "managed_care": "insurance",
             "exchanges": "capital_markets", "power_producers": "power", "tower_reits": "reits", "mortgage_reits": "reits",
             "homebuilders": "real_estate", "oil_majors": "oil_gas", "refiners": "oil_gas", "oil_services": "oil_gas", "midstream": "oil_gas",
             "life_science_tools": "medtech", "healthcare_services": "hospitals", "internet": "software", "games": "software",
             "railroads": "logistics", "trucking": "logistics", "casinos": "hotels", "defense": "capital_goods"}

# a US description whose own family is wider than a theme's lens ("Chemicals, packaging and materials")
US_SAYS = ((re.compile(r"\bpapers?\b|paperboard|\bpulp\b|containers? & boxes|packaging", re.I), "paper"),)


def filed_family(path, region: str) -> str | None:
    """The theme lens a company's official industry gives: a family, "" for an industry no lens reads, UNSAID for one too broad to say
    (COARSE), None when its industry is not known."""
    from ...company_engine import family as FA
    names = [str(p) for p in path or [] if p]
    if not names:
        return None
    if FA.norm(names[-1]) in COARSE:
        return UNSAID
    got = FA.by_industry(names, region)
    fam = (FA.part_industries().get(FA.norm(names[-1])) if region != "US" else None) or (got[0] if got else "")
    if region == "US":
        fam = next((f for rx, f in US_SAYS if rx.search(names[-1])), fam)
    fam = US_PARENT.get(fam, fam)
    return fam if fam in L.load() else ""


def _related(a: str, b: str) -> bool:
    from ...company_engine import family as FA
    return a == b or FA.related(a, b)


def settle(layer: LayerDef, theme: str, filed: list[str | None], region: str = "IN") -> tuple[str, str, str]:
    """(family, "companies" | "name" | "theme" | "none", the evidence in words) of one part, from its companies' filed families."""
    known = [f for f in filed if f is not None and f != UNSAID]
    votes = Counter(f for f in known if f)
    top, n = max(votes.items(), key=lambda kv: (kv[1], -L.load()[kv[0]].precedence)) if votes else ("", 0)
    by_name, says = L.named_family(layer.name, theme)
    if n >= VOTES_MIN and n >= SHARE_OVER * len(known) and not (by_name and (_related(by_name, top) or top in SOFT.get(region, ()))):
        return top, "companies", f"{n} of its {len(known)} companies with a known industry are filed as {L.load()[top].name}"
    if by_name:
        return by_name, "name", f"its name says {says!r}"
    if n >= 2 and n >= SHARE_SOME * len(known):
        return top, "companies", f"{n} of its {len(known)} companies with a known industry are filed as {L.load()[top].name}"
    by_theme, says = L.theme_family(theme, layer.name)
    said = [f for f in filed if f is not None]
    own = sum(1 for f in said if f == UNSAID and by_theme == "capital_goods" or f and f != UNSAID and _related(f, by_theme)) if by_theme else 0
    if by_theme and own >= THEME_SHARE * len(said):
        return by_theme, "theme", f"the theme's name says {says!r}"
    return "", "none", "neither its companies' industries nor its name says one industry's business"


def settled(mem: Membership, comps: dict[str, Company]) -> Membership:
    """The membership with each part's family settled (the module's note): read by library.family_for wherever a part is placed."""
    from .. import hashing
    if not mem.layers:
        return mem
    who: dict[str, list[str]] = {}
    for d in mem.decisions:
        if d.layer_id and d.role in ("core", "adjacent"):
            who.setdefault(d.layer_id, []).append(d.symbol)
    out = []
    for x in mem.layers:
        filed = [filed_family(comps[s].industry_path if s in comps else None, mem.region) for s in who.get(x.id, [])]
        fam, by, why = settle(x, mem.name, filed, mem.region)
        out.append(x.model_copy(update={"family": fam, "family_by": by, "family_why": why}))
    new = mem.model_copy(update={"layers": out, "hash": ""})
    return new.model_copy(update={"hash": hashing.content_hash(new)})
