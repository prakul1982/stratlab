"""A: the company's lens family, with its evidence (company plan 3.5 and owner decision 1).

The family decides what a company's deck shows (its lens KPIs, valuation basis, the pages a lender or insurer gets, the peers it is set
against). It is chosen, in order:
1. the family of the theme layer the company is listed in: the published engine model's layer family when the reader passes one
   (`family` on a theme link), else the lens library's own rule on the layer's and the theme's names (lens.library.family_for, the rule
   the theme engine places that layer by). Two links that disagree go to the family most of them name, then the first listed;
2. the exchange or Screener industry path mapped through industries.json (the most specific name first);
3. the lens `names` pattern on the company's own words (its stored description, then its document read's summary), the first family by
   lens precedence that matches.

A conglomerate (reported segments in 2 or more families, none above CONGLOMERATE_MAX of revenue; cdeck2a: related families, RELATED, count
as one) gets its largest segment's family and the
`diversified` mark (header.diversified), which turns off the family KPIs that need one business. Segments with no stated share decide
nothing: a company is never marked diversified on names alone.

cdeck2a (phase 2, the owner's open questions settled by rule, for every company):
- Revenue decides between a company's family and another one (`by_revenue`): each stated segment is placed first by the company's own
  family's taxonomy (lens segments, theme_engine/lens/mapping.match; a match to the taxonomy's "other businesses" segment is not the
  family's own business), then by the lens names on its words. When a family unrelated to the company's (RELATED groups: banks, NBFCs,
  insurers and payments; software and IT services; carmakers and parts; developers and REITs; hospitals and pharma; lens200: ports and
  logistics; exchanges and brokers, asset managers and non-bank lenders) holds more than
  REVENUE_MAJORITY of the stated revenue, that family is the company's. With no stated split the theme layer and industry stand: GENSOL's
  only stored evidence (its theme layer and its "Electrical Equipment" industry, with no segment split stored) keeps it in capital goods,
  where its revenue as an EPC contractor (solar plants built for others) sits; power's own measures (generation, CUF, MW installed) are
  an operator's.
- A diversified company whose own family still leads (`outside_share`): more than OUTSIDE_MIN of the stated segment revenue outside its
  family and the families related to it (another family, the taxonomy's "other businesses", or a segment no family's words place),
  (a segment is the family's own when the lens names place it there or in a related family, or its own names and taxonomy say more of
  its words than the other family's names do; `place`),
  with the split stated for at least SPLIT_WHOLE of revenue, marks it diversified and keeps its family (ITC: cigarettes and other FMCG
  are FMCG's; agri business and paperboards are other businesses). Until a split with shares is stored, nothing marks it.

Every step's answer is kept as evidence (kind theme_layer | industry | words, the words that matched); the chosen family's evidence comes
first. "" when nothing places the company: its deck then shows the standard pages and no family KPIs, and says so."""
from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from ..theme_engine.contracts import LayerDef, SourceRef
from ..theme_engine.lens import library as lens
from .contracts import FamilyEvidence

INDUSTRIES = Path(__file__).with_name("industries.json")
INSURER_FAMILIES = ("insurance", "life_insurance", "mortgage_insurance")      # R211: the last two are US families (us_industries.json)
LENDER_FAMILIES = ("banks", "nbfc") + INSURER_FAMILIES
# a bank or an insurer (not one that sells others' policies) is one by its licence and its accounts: the exchange's own industry says so, and no
# theme it is listed in changes it; ov r28: nor a fund house (SBI Funds Management, filed as an asset management company, in the Capital markets theme:
# "A company of the exchanges and brokers family", looking for its daily turnover, its family's median without one other fund house)
STATED_FAMILIES = ("banks", "asset_managers") + INSURER_FAMILIES
CONGLOMERATE_MAX = 60.0
OUTSIDE_MIN = 30.0                  # cdeck2a: more than this % of stated segment revenue outside the company's family marks it diversified
REVENUE_MAJORITY = 50.0             # cdeck2a: % of stated segment revenue in one unrelated family that makes it the company's family
SPLIT_WHOLE = 80.0                  # cdeck2a: the stated shares must cover this much of revenue before they decide anything
RELATED = (frozenset({"banks", "nbfc", "insurance", "payments"}), frozenset({"software", "it_services"}),
           frozenset({"autos", "auto_components"}), frozenset({"real_estate", "reits"}), frozenset({"hospitals", "pharma", "medtech"}),
           # lens200: a port's own rail and trucking arm is one business with it; so are an exchange's or broker's fund business and its
           # margin lending (a broker's or a depository's official industry is often filed as a non-bank lender's: "Other Financial Services")
           frozenset({"ports", "logistics"}), frozenset({"capital_markets", "asset_managers", "nbfc"}))
OUTSIDE = "other businesses"


@dataclass
class FamilyPick:
    family: str = ""
    evidence: list[FamilyEvidence] = field(default_factory=list)
    diversified: bool = False


def norm(name) -> str:
    return re.sub(r"\s+", " ", str(name or "")).strip().lower()


@lru_cache(maxsize=1)
def industries() -> dict[str, str]:
    """industries.json's map (a file read once; data, never company data)."""
    d = json.loads(INDUSTRIES.read_text(encoding="utf-8"))
    return {norm(k): str(v) for k, v in (d.get("map") or {}).items()}


def problems() -> list[str]:
    """What is wrong with industries.json: a family that is not a lens family, a name that is not lower-case and collapsed."""
    fams = set(lens.load())
    d = json.loads(INDUSTRIES.read_text(encoding="utf-8"))
    both = {**(d.get("map") or {}), **(d.get("parts") or {})}
    out = [f"{k}: {v} is not a lens family" for k, v in both.items() if v not in fams]
    out += [f"{k}: not written as it is read (lower case, single spaces)" for k in [*both, *(d.get("no_lens") or [])] if k != norm(k)]
    out += [f"{k}: listed twice" for k in both if k in (d.get("no_lens") or []) or k in (d.get("map") or {}) and k in (d.get("parts") or {})]
    return out


@lru_cache(maxsize=1)
def part_industries() -> dict[str, str]:
    """R217: industries.json's `parts`: names read only to settle a theme part's industry by its companies (theme_engine/lens/placing)."""
    return {norm(k): str(v) for k, v in (json.loads(INDUSTRIES.read_text(encoding="utf-8")).get("parts") or {}).items()}


def by_industry(path, region: str | None = "", words: str = "") -> tuple[str, str] | None:
    """(family, the industry name that placed it) from an industry path, the most specific name first; None when none is mapped. R211: a US
    company's (`region` "US") by the SEC's description of it and its own `words` (us_family), never by its division's name."""
    if str(region or "").upper() == "US":
        from . import us_family
        got = us_family.place(path, words)
        return (got[0], str([p for p in path or [] if p][-1])) if got else None
    m = industries()
    if no_lens(path):
        return None
    for name in reversed([p for p in path or [] if p]):
        fam = m.get(norm(name))
        if fam:
            return fam, str(name)
    return None


@lru_cache(maxsize=1)
def _no_lens() -> frozenset:
    return frozenset(norm(n) for n in json.loads(INDUSTRIES.read_text(encoding="utf-8")).get("no_lens") or [])


def no_lens(path) -> bool:
    """R211 (IRCTC, filed as "Tour, Travel Related Services" under "Leisure Services", was read as a hotel owner: rooms, occupancy): whether the
    most specific name of its path the file knows is one no lens family reads: neither a broader name nor its words place it then."""
    m, none = industries(), _no_lens()
    return next((norm(n) in none for n in reversed([p for p in path or [] if p]) if norm(n) in none or norm(n) in m), False)


def by_words(text: str) -> tuple[str, str] | None:
    """(family, the words that matched) from the lens names patterns on a text, the first family by lens precedence; None."""
    if not text:
        return None
    for fam, sp in sorted(lens.load().items(), key=lambda kv: (kv[1].precedence, kv[0])):
        if any(lens.says(v.says, text) for v in sp.vetoes):
            continue
        w = lens.says(sp.names, text)
        if w:
            return fam, w
    return None


def of_unlike(layer) -> bool:
    """ov r1 (Coal India, a miner, read as a chemicals company because its theme part is "Steel, coal and chemicals suppliers"): whether a theme part's name
    lists businesses of families that have nothing to do with each other, so that it says of no one company in it which it is."""
    fams = {w[0] for x in re.split(r"\s*(?:,|/|&|\band\b)\s*", str(layer or "")) if len(x) > 3 and (w := by_words(x))}
    return any(a != b and not related(a, b) for a in fams for b in fams)


def by_theme_layers(links: list[dict]) -> list[tuple[str, str]]:
    """[(family, what placed it)] for each theme link (theme, layer, and the published model's layer family when given)."""
    out = []
    for t in links or []:
        if not isinstance(t, dict):
            continue
        layer, theme = str(t.get("layer") or ""), str(t.get("theme") or "")
        if t.get("family"):
            out.append((str(t["family"]), f"theme {theme!r}, layer {layer!r}: the published model's layer family"))
            continue
        fam, ev = lens.family_for(LayerDef(id=norm(layer).replace(" ", "_")[:40] or "layer", name=layer), theme, company=True)
        if fam:
            says = ", ".join(f"{e['source']} says {e['says']!r}" for e in ev)
            out.append((fam, f"theme {theme!r}, layer {layer!r} ({says})"))
    return out


def segment_families(segments: list[dict] | None, family: str = "") -> list[tuple[str, float, str]]:
    """[(family, share %, segment name)] of the segments with a stated share whose name or description places them in a family.
    cfix192: with the company's own family (theme layer, industry, own words) known, each segment is placed the way the revenue rules
    place it (`place`: the own family's names and taxonomy weighed against the other family's names, the own family winning a tie), not
    by the first lens family its words name. A lender's loan book described by what it lends against ("auto/two-wheeler" loans) is still
    the lender's business; read by its words alone it put a bank in the carmakers' family."""
    out = []
    for s in segments or []:
        if not isinstance(s, dict) or not isinstance(s.get("share_pct"), (int, float)):
            continue
        if family:
            f = place(s, family)
            got = (f, "") if f != OUTSIDE else None
        else:
            got = by_words(f"{s.get('name') or ''}. {s.get('what') or ''}")
        if got:
            out.append((got[0], float(s["share_pct"]), str(s.get("name") or "")))
    return out


def conglomerate(segments: list[dict] | None, family: str = "") -> tuple[str, str] | None:
    """(the largest segment's family, why) when the segments fall in 2 or more families with none above CONGLOMERATE_MAX; else None.
    `family`: the company's family from its theme layer, industry or own words (cfix192: segments placed against it, `segment_families`)."""
    fams = segment_families(segments, family)
    by: dict[str, float] = {}
    for f, share, _n in fams:
        by[f] = by.get(f, 0.0) + share
    for f in sorted(by, key=lambda f: (-by[f], f)):           # cdeck2a: related families are one business (hospitals and pharmacies)
        if f in by:
            for g in [g for g in by if g != f and related(f, g)]:
                by[f] += by.pop(g)
    if len(by) < 2 or max(by.values()) > CONGLOMERATE_MAX:
        return None
    fam = max(sorted(by), key=lambda f: by[f])
    parts = ", ".join(f"{f} {by[f]:g}%" for f in sorted(by, key=lambda f: -by[f]))
    return fam, f"segments in {len(by)} families, none above {CONGLOMERATE_MAX:g}% ({parts}): the largest segment's family"


def related(a: str, b: str) -> bool:
    return a == b or any(a in g and b in g for g in RELATED)


def shares_of(segments: list[dict] | None) -> list[tuple[dict, float]]:
    """[(segment, share %)] of the segments whose share is stated, or worked out from stated revenues when every segment states one."""
    segs = [x for x in segments or [] if isinstance(x, dict) and str(x.get("name") or "").strip()]
    if segs and all(isinstance(x.get("share_pct"), (int, float)) for x in segs):
        return [(x, float(x["share_pct"])) for x in segs]
    revs = [x.get("revenue") for x in segs]
    if segs and all(isinstance(r, (int, float)) and r >= 0 for r in revs) and sum(revs) > 0:
        return [(x, float(x["revenue"]) / sum(revs) * 100) for x in segs]
    return [(x, float(x["share_pct"])) for x in segs if isinstance(x.get("share_pct"), (int, float))]


def _hits(patterns, text: str) -> int:
    """How many of the patterns (each a lens regex: its top-level alternatives counted one by one) the text says."""
    return sum(1 for p in patterns for c in lens._compiled(p) if c.search(text))


def place(seg: dict, family: str) -> str:
    """The family a stated segment's business is in, for the revenue rules. The company's own family when the lens names place the segment
    in it or a related family; else the words are weighed: the own family's lens names and its taxonomy's segments (not "other
    businesses") against the names of the family the lens names place it in, the own family winning a tie; OUTSIDE when neither says
    any of its words (a segment only the taxonomy's "other businesses" claims, or none at all)."""
    name = str(seg.get("name") or "")
    text = f"{name}. {seg.get('what') or ''}"
    spec = lens.get(family) if family else None
    got = by_words(text)
    if family and got and related(got[0], family):
        return family
    own = 0
    if spec is not None:
        own = _hits([spec.names], text) + _hits([w for g in spec.segments if "other" not in g.id for w in g.words], name)
    other = _hits([lens.get(got[0]).names], text) if got and lens.get(got[0]) is not None else 0
    if own == 0 and other == 0:
        return OUTSIDE
    return family if own >= other else got[0]


def revenue_buckets(segments: list[dict] | None, family: str) -> tuple[dict[str, float], float]:
    """({family or OUTSIDE: share %}, the stated total %) of the segments with a stated share, related families counted as the company's."""
    by: dict[str, float] = {}
    total = 0.0
    for seg, share in shares_of(segments):
        f = place(seg, family)
        f = family if family and f != OUTSIDE and related(f, family) else f
        by[f] = by.get(f, 0.0) + share
        total += share
    return by, total


def by_revenue(segments: list[dict] | None, family: str) -> tuple[str, str] | None:
    """(another family, why) when an unrelated family holds more than REVENUE_MAJORITY of the stated segment revenue; else None."""
    by, total = revenue_buckets(segments, family)
    if total < SPLIT_WHOLE:
        return None
    for f, share in sorted(by.items(), key=lambda kv: (-kv[1], kv[0])):
        if f not in (OUTSIDE, family) and share / total * 100 > REVENUE_MAJORITY:
            return f, f"{share / total * 100:.0f}% of its stated segment revenue is in {f}'s business: revenue decides the family"
    return None


def outside_share(segments: list[dict] | None, family: str) -> tuple[float, str] | None:
    """(the % of stated segment revenue outside the company's family, why) when it is more than OUTSIDE_MIN and the family still leads."""
    if not family:
        return None
    by, total = revenue_buckets(segments, family)
    if total < SPLIT_WHOLE or by.get(family, 0.0) / total * 100 < REVENUE_MAJORITY - 1e-9:
        return None
    out = 100.0 - by.get(family, 0.0) / total * 100
    if out <= OUTSIDE_MIN + 1e-9:
        return None
    parts = ", ".join(f"{f} {v / total * 100:.0f}%" for f, v in sorted(by.items(), key=lambda kv: -kv[1]))
    return out, (f"{out:.0f}% of its stated segment revenue is outside {family} ({parts}), more than {OUTSIDE_MIN:g}%: diversified, "
                 f"its family kept")


def own_words(inputs: dict) -> str:
    """The company's own description: the long piece's (the source's profile), else the document read's summary."""
    lp = inputs.get("long_piece") if isinstance(inputs.get("long_piece"), dict) else {}
    page = ((inputs.get("long") or {}).get("page") or {}) if isinstance(inputs.get("long"), dict) else {}
    read = ((inputs.get("business") or {}).get("read") or {}) if isinstance(inputs.get("business"), dict) else {}
    biz = read.get("business") if isinstance(read.get("business"), dict) else {}
    return str(lp.get("about") or page.get("about") or biz.get("summary") or "")


def industry_path(inputs: dict) -> list[str]:
    pf = inputs.get("page_facts") if isinstance(inputs.get("page_facts"), dict) else {}
    lp = inputs.get("long_piece") if isinstance(inputs.get("long_piece"), dict) else {}
    return [str(x) for x in (pf.get("industry") or lp.get("industry_path") or []) if x]


def segments_of(inputs: dict) -> list[dict]:
    seg = inputs.get("segments")
    if isinstance(seg, list) and seg:
        return without_subtotals(seg)
    kc = inputs.get("kpi_collect") if isinstance(inputs.get("kpi_collect"), dict) else {}
    return without_subtotals(list(kc.get("segments") or []))


_TOTAL = re.compile(r"\(\s*total\s*\)|\btotal\b", re.I)
SUBTOTAL_TOL = 0.6                  # points of share (or 1% of a revenue) a subtotal may differ from its parts' sum by, for rounding


def _num(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _stem(name: str) -> str:
    return re.sub(r"[\s\-–—:,()]+$", "", _TOTAL.sub("", name)).strip().lower()


def without_subtotals(segments: list | None) -> list:
    """gold196 (the recaptured APOLLOHOSP, 19 Dec: "Apollo HealthCo (total)" 30.1% listed beside its two parts, offline 26.5% and online
    3.7%, so a third of its revenue was counted twice, the shares summed over it, and the double count, placed in no family of the
    company's, marked it diversified): a row whose name says it is a total and whose share (else revenue) is the sum of two or more other
    rows, those its name leads when any (else all the others), is a subtotal of rows already listed and is left out. Shares that summed to
    the whole with it counted (shares of the listed segments) are restated over the rows left, their own sum, rounded to 0.1. Shares that
    add up to more than the whole, and to the whole without one row alone, are two cuts: that row is left out. Pure."""
    segs = [x for x in segments or [] if isinstance(x, dict)]
    drop = set()
    for i, s in enumerate(segs):
        name = str(s.get("name") or "")
        if not _TOTAL.search(name):
            continue
        stem = _stem(name)
        others = [j for j, x in enumerate(segs) if j != i and j not in drop]
        parts = [j for j in others if stem and str(segs[j].get("name") or "").strip().lower().startswith(stem)] or others
        for key, tol in (("share_pct", SUBTOTAL_TOL), ("revenue", None)):
            own, got = _num(s.get(key)), [_num(segs[j].get(key)) for j in parts]
            if own is None or len(got) < 2 or any(v is None for v in got):
                continue
            if abs(sum(got) - own) <= (tol if tol is not None else max(0.01 * abs(own), 0.5)):
                drop.add(i)
            break
    shares = [_num(s.get("share_pct")) for i, s in enumerate(segs) if i not in drop]
    if not drop and len(shares) >= 3 and all(v is not None for v in shares) and sum(shares) > 100.0 + 1.0:
        # gold196 (the recaptured MARUTI: its domestic models' shares of domestic volume, 100% between them, and "Exports 15.5% of total
        # sales volume" beside them, a mix of 115.5%): shares over the whole where leaving out one row alone makes them the whole again
        # are two cuts of the company, and that row, another cut, is left out of the split
        one = [i for i in range(len(segs)) if abs(sum(shares) - shares[i] - 100.0) <= SUBTOTAL_TOL]
        if len(one) == 1:
            drop.add(one[0])
            return [s for i, s in enumerate(segs) if i not in drop]
    if not drop:
        return list(segments or [])
    kept = [s for i, s in enumerate(segs) if i not in drop]
    shares = [_num(s.get("share_pct")) for s in segs]
    if all(v is not None for v in shares) and abs(sum(shares) - 100.0) <= 1.0:
        tot = sum(_num(s["share_pct"]) for s in kept)
        if tot > 0:
            kept = [{**s, "share_pct": round(_num(s["share_pct"]) / tot * 100, 1)} for s in kept]
    return kept


def pick(inputs: dict) -> FamilyPick:
    """The company's family and its evidence from its inputs (the capture shape, company-inputs/1). Pure."""
    region, sym = str(inputs.get("region") or ""), str(inputs.get("symbol") or "")
    if region == "US":
        return pick_us(inputs)
    found: list[tuple[str, FamilyEvidence]] = []
    ind = by_industry(industry_path(inputs))
    # (a part of unlike businesses still speaks where the filed industry says the same: Reliance's)
    told = lambda t: not (ind and isinstance(t, dict) and of_unlike(t.get("layer"))) or {f for f, _x in by_theme_layers([t])} == {ind[0]}          # noqa: E731
    for fam, text in by_theme_layers([t for t in inputs.get("themes") or [] if told(t)]):
        found.append((fam, FamilyEvidence(kind="theme_layer", text=text, source_ref=SourceRef(kind="themes", ref=f"{region}:{sym}"))))
    if ind:
        found.append((ind[0], FamilyEvidence(kind="industry", text=f"industry {ind[1]!r} (industries.json)",
                                             source_ref=SourceRef(kind="page", ref=f"{region}:{sym}:industry"))))
    words = None if no_lens(industry_path(inputs)) else by_words(own_words(inputs))
    if words:
        found.append((words[0], FamilyEvidence(kind="words", text=f"its own description says {words[1]!r}",
                                               source_ref=SourceRef(kind="description", ref=f"{region}:{sym}"))))
    family = ""
    layer_fams = [f for f, e in found if e.kind == "theme_layer"]
    if ind and ind[0] in STATED_FAMILIES and not re.search(r"agent|broker|distributor", ind[1], re.I):       # ov252 (IndusInd Bank, in a theme of non-bank lenders: "a company of the non-bank lenders family")
        family = ind[0]
    elif ind and is_lender(ind[0]) and (inputs.get("page_facts") or {}).get("bank") and layer_fams and not any(related(ind[0], f) for f in layer_fams):
        # ov r27 (ISF, a lender with "consumer durable loans", in the Consumer durables theme: "A company of the consumer durables family", its page looking for
        # a maker's import content): what a lender lends for is no business of its own; its filed industry and its accounts say what it is
        family = ind[0]
    elif layer_fams:
        counts = Counter(layer_fams)
        top = max(counts.values())
        family = next(f for f in layer_fams if counts[f] == top)
    elif ind:
        family = ind[0]
    elif words:
        family = words[0]
    diversified = False
    segs = segments_of(inputs)
    cong = conglomerate(segs, family)
    seg_ref = SourceRef(kind="segments", ref=f"{region}:{sym}")
    if cong:
        family, diversified = cong[0], True
        found.insert(0, (family, FamilyEvidence(kind="words", text=cong[1], source_ref=seg_ref)))
    else:
        rev = by_revenue(segs, family)
        if rev:
            family = rev[0]
            found.insert(0, (family, FamilyEvidence(kind="words", text=rev[1], source_ref=seg_ref)))
        out = outside_share(segs, family)
        if out:
            diversified = True
            found.insert(0, (family, FamilyEvidence(kind="words", text=out[1], source_ref=seg_ref)))
    evidence = [e for f, e in found if f == family]
    return FamilyPick(family=family, evidence=evidence, diversified=diversified)


def pick_us(inputs: dict) -> FamilyPick:
    """R211: a US company's family (us_family: the SEC's industry of it, and its own words where that name covers unlike businesses). Its theme
    layers and the lens files' names, written for Indian layers and industries, and the conglomerate rules read through them (Apple's "Services", a
    health insurer's "Employer & Individual"), decide nothing. None is said when the SEC names no industry the lenses know."""
    from . import us_family
    sym = str(inputs.get("symbol") or "")
    got = us_family.place(industry_path(inputs), us_family.words_of(inputs))
    if got is None:
        return FamilyPick()
    basis = ((inputs.get("page_facts") or {}).get("revenue_basis") or {}).get("key") or ""
    if got[0] == "reits" and (basis == "interest_income" or basis.startswith("bank_")):
        # ov 260 (Blackstone Mortgage Trust: "EBITDA margin 211.8%"): no words of its own stored, but what it is paid in is interest
        got = "mortgage_reits", f"{got[1]}, and its revenue is interest on what it lends"
    return FamilyPick(family=got[0], evidence=[FamilyEvidence(kind="industry", text=got[1], source_ref=SourceRef(kind="page", ref=f"US:{sym}:industry"))])


def is_lender(family: str, page_facts: dict | None = None) -> bool:
    """A bank, a lender or an insurer (K7): by its family, or the stored page reading it as one. A mortgage REIT lends: its interest is no cost to add back."""
    return family in (*LENDER_FAMILIES, "mortgage_reits") or bool((page_facts or {}).get("bank"))
