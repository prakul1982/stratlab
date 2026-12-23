"""depth210 (the owner's RELIANCE: refining margin, throughput and capacity use "Not applicable", its telecom and retail businesses asked for
nothing): a conglomerate's own reported businesses, each asked its industry's measures.

- `reported(inputs)`: the segments the company itself files with its results (the latest results filing that states them, revenue and all), else
  the stored split with its shares.
- `businesses(inputs, family)`: the reported segments that are another industry's business, [(lens family, the segment's name)], the largest
  first: at least SHARE_MIN of the segments' revenue, at most MOST. A segment is placed by its own reported name (NAMES: what filers call such a
  segment); "Digital Services" is a telecom business only where the company's own words say so. A business related to the company's own
  (family.RELATED: a bank's insurer, a hospital's pharmacy) is the company's own business.
- `keys_of(family)`: the measures of an industry that can only be that business's (ARPU, stores, orders in hand): its lens file's core measures
  no other industry's file has, never one the whole group has too (net debt, capital spending). At most KEYS_MOST, in the lens file's order.

A group's own family's measures are asked too: figures/sector.lens_kpi prints one the company states (it is of that business: only a refinery has
a refining margin), and never one worked out here from the whole group's accounts (GROUP_WIDE aside).
Pure: the inputs and the lens files only."""
from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache

from ...theme_engine.lens import library as lens

SHARE_MIN = 8.0                  # % of the segments' revenue a business has at least
MOST = 2                         # other businesses whose measures a page lists
KEYS_MOST = 4                    # measures a business is asked for
GROUP_KEYS = frozenset({"net_debt", "capex_q", "rd_share", "ebit_margin", "usd_growth", "revenue_per_client"})
GROUP_WIDE = frozenset({"net_debt", "inflow_growth"})      # worked out without setting one business's figure against the whole group's accounts:
                                                           # printed for a diversified company too
NAMES = (
    ("oil_gas", r"oil (?:to|2) chemicals|\bO2C\b|\boil (?:and|&) gas\b|\bpetroleum\b|\brefin(?:ing|ery|eries)\b"),
    ("telecom", r"\btelecom\w*|\bmobile services\b|\bwireless\b"),
    ("retail", r"^(?:organi[sz]ed |lifestyle |fashion |consumer )?retail(?:ing)?(?: business| operations)?$|\bquick commerce\b"),
    ("hotels", r"\bhotels?\b|\bhospitality\b"),
    ("cement", r"\bcement\b"),
    ("ports", r"\bports?\b"),
    ("real_estate", r"\brealty\b|\breal estate\b|\bproperty development\b|\bresidential\b"),
    ("power", r"^(?:thermal |renewable )?(?:power|energy)(?: generation| business)?$|\bpower generation\b|\belectricity\b"),
    ("metals", r"\bsteel\b|\balumin\w+\b|\bcopper\b|\bzinc\b"),
    ("hospitals", r"\bhospitals?\b"),
    ("it_services", r"\bIT services\b|\binformation technology\b|\bIT (?:&|and) technology services\b"),
    ("nbfc", r"^financial services(?: business)?$|\bfinanc(?:e|ing) business\b|\blending\b"),
    ("capital_goods", r"\bEPC\b|\binfrastructure projects?\b|\bengineering (?:&|and) construction\b"),
)
_NAMES = tuple((f, re.compile(rx, re.I)) for f, rx in NAMES)
_DIGITAL = re.compile(r"^digital services\b", re.I)
_TELECOM = re.compile(r"\btelecom\w*|\bmobile (?:network|operator|subscribers?)\b|\b5G\b|\bbroadband\b|\bJio\b", re.I)


def reported(inputs: dict) -> list[dict]:
    """[{"name", "share_pct"}] of the company's reported segments, the largest first; [] when no split with revenue or shares is stored."""
    from .. import family as F
    docs = ((inputs.get("filed") or {}).get("docs") or {}) if isinstance(inputs.get("filed"), dict) else {}
    for d in sorted((d for d in docs.values() if isinstance(d, dict) and d.get("end")), key=lambda d: (str(d["end"]), d.get("basis") == "consolidated"), reverse=True):
        rows = [(str(g.get("name") or ""), g.get("revenue")) for g in d.get("segments") or [] if isinstance(g, dict)]
        rows = [(n, float(v)) for n, v in rows if n and isinstance(v, (int, float)) and v > 0]
        if len(rows) >= 2:
            total = sum(v for _n, v in rows)
            return [{"name": n, "share_pct": round(v / total * 100, 1)} for n, v in sorted(rows, key=lambda r: -r[1])]
    return sorted(({"name": str(x.get("name") or ""), "share_pct": round(sh, 1)} for x, sh in F.shares_of(F.segments_of(inputs))), key=lambda g: -g["share_pct"])


def placed(name: str, words: str) -> str:
    """The lens family a reported segment's own name puts it in, "" when it says none (`words`: the company's own words about itself)."""
    if _DIGITAL.search(name):
        return "telecom" if _TELECOM.search(f"{name} {words}") else ""
    return next((f for f, rx in _NAMES if rx.search(name)), "")


def businesses(inputs: dict, family: str) -> list[tuple[str, str]]:
    from .. import family as F
    if not family or str(inputs.get("region") or "") != "IN":
        return []
    stored = " ".join(f"{x.get('name') or ''} {x.get('what') or ''}" for x in F.segments_of(inputs) if isinstance(x, dict))
    words = f"{F.own_words(inputs)} {stored}"
    out: list[tuple[str, str]] = []
    for g in reported(inputs):
        f = placed(g["name"], words) if g["share_pct"] >= SHARE_MIN else ""
        if f and not F.related(f, family) and f not in {x for x, _n in out} and keys_of(f):
            out.append((f, g["name"]))
    return out[:MOST]


def asked_family(inputs: dict, family: str) -> str:
    """The family as the presentation collector is asked for it: the company's own, then its other businesses' ("oil_gas+retail+telecom")."""
    return "+".join([family, *(f for f, _n in businesses(inputs, family))])


@lru_cache(maxsize=64)
def keys_of(family: str) -> tuple[str, ...]:
    """The figure keys of `family`'s measures that can only be that business's (see the module's note)."""
    from .sector import ONE_BUSINESS_SOURCES
    n = Counter(k for sp in lens.load().values() for k in {f.key for kpi in sp.kpis for f in kpi.figure})
    spec = lens.get(family)
    got = [k.figure[0].key for k in (spec.kpis if spec else []) if k.core and k.source_kind in ONE_BUSINESS_SOURCES and k.in_market("IN")
           and k.figure and n[k.figure[0].key] == 1 and k.figure[0].key not in GROUP_KEYS]
    return tuple(got[:KEYS_MOST])
