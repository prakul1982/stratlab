"""A: the company's lens family, with its evidence (company plan 3.5 and owner decision 1).

The family decides what a company's deck shows (its lens KPIs, valuation basis, the pages a lender or insurer gets, the peers it is set
against). It is chosen, in order:
1. the family of the theme layer the company is listed in: the published engine model's layer family when the reader passes one
   (`family` on a theme link), else the lens library's own rule on the layer's and the theme's names (lens.library.family_for, the rule
   the theme engine places that layer by). Two links that disagree go to the family most of them name, then the first listed;
2. the exchange or Screener industry path mapped through industries.json (the most specific name first);
3. the lens `names` pattern on the company's own words (its stored description, then its document read's summary), the first family by
   lens precedence that matches.

A conglomerate (reported segments in 2 or more families, none above CONGLOMERATE_MAX of revenue) gets its largest segment's family and the
`diversified` mark (header.diversified), which turns off the family KPIs that need one business. Segments with no stated share decide
nothing: a company is never marked diversified on names alone.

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
LENDER_FAMILIES = ("banks", "nbfc", "insurance")
CONGLOMERATE_MAX = 60.0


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
    out = [f"{k}: {v} is not a lens family" for k, v in (d.get("map") or {}).items() if v not in fams]
    out += [f"{k}: not written as it is read (lower case, single spaces)" for k in (d.get("map") or {}) if k != norm(k)]
    return out


def by_industry(path) -> tuple[str, str] | None:
    """(family, the industry name that placed it) from an industry path, the most specific name first; None when none is mapped."""
    m = industries()
    for name in reversed([p for p in path or [] if p]):
        fam = m.get(norm(name))
        if fam:
            return fam, str(name)
    return None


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
        fam, ev = lens.family_for(LayerDef(id=norm(layer).replace(" ", "_")[:40] or "layer", name=layer), theme)
        if fam:
            says = ", ".join(f"{e['source']} says {e['says']!r}" for e in ev)
            out.append((fam, f"theme {theme!r}, layer {layer!r} ({says})"))
    return out


def segment_families(segments: list[dict] | None) -> list[tuple[str, float, str]]:
    """[(family, share %, segment name)] of the segments with a stated share whose name or description places them in a family."""
    out = []
    for s in segments or []:
        if not isinstance(s, dict) or not isinstance(s.get("share_pct"), (int, float)):
            continue
        got = by_words(f"{s.get('name') or ''}. {s.get('what') or ''}")
        if got:
            out.append((got[0], float(s["share_pct"]), str(s.get("name") or "")))
    return out


def conglomerate(segments: list[dict] | None) -> tuple[str, str] | None:
    """(the largest segment's family, why) when the segments fall in 2 or more families with none above CONGLOMERATE_MAX; else None."""
    fams = segment_families(segments)
    by: dict[str, float] = {}
    for f, share, _n in fams:
        by[f] = by.get(f, 0.0) + share
    if len(by) < 2 or max(by.values()) > CONGLOMERATE_MAX:
        return None
    fam = max(sorted(by), key=lambda f: by[f])
    parts = ", ".join(f"{f} {by[f]:g}%" for f in sorted(by, key=lambda f: -by[f]))
    return fam, f"segments in {len(by)} families, none above {CONGLOMERATE_MAX:g}% ({parts}): the largest segment's family"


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
        return seg
    kc = inputs.get("kpi_collect") if isinstance(inputs.get("kpi_collect"), dict) else {}
    return list(kc.get("segments") or [])


def pick(inputs: dict) -> FamilyPick:
    """The company's family and its evidence from its inputs (the capture shape, company-inputs/1). Pure."""
    region, sym = str(inputs.get("region") or ""), str(inputs.get("symbol") or "")
    found: list[tuple[str, FamilyEvidence]] = []
    for fam, text in by_theme_layers(inputs.get("themes") or []):
        found.append((fam, FamilyEvidence(kind="theme_layer", text=text, source_ref=SourceRef(kind="themes", ref=f"{region}:{sym}"))))
    ind = by_industry(industry_path(inputs))
    if ind:
        found.append((ind[0], FamilyEvidence(kind="industry", text=f"industry {ind[1]!r} (industries.json)",
                                             source_ref=SourceRef(kind="page", ref=f"{region}:{sym}:industry"))))
    words = by_words(own_words(inputs))
    if words:
        found.append((words[0], FamilyEvidence(kind="words", text=f"its own description says {words[1]!r}",
                                               source_ref=SourceRef(kind="description", ref=f"{region}:{sym}"))))
    family = ""
    layer_fams = [f for f, e in found if e.kind == "theme_layer"]
    if layer_fams:
        counts = Counter(layer_fams)
        top = max(counts.values())
        family = next(f for f in layer_fams if counts[f] == top)
    elif ind:
        family = ind[0]
    elif words:
        family = words[0]
    diversified = False
    cong = conglomerate(segments_of(inputs))
    if cong:
        family, diversified = cong[0], True
        found.insert(0, (family, FamilyEvidence(kind="words", text=cong[1], source_ref=SourceRef(kind="segments", ref=f"{region}:{sym}"))))
    evidence = [e for f, e in found if f == family]
    return FamilyPick(family=family, evidence=evidence, diversified=diversified)


def is_lender(family: str, page_facts: dict | None = None) -> bool:
    """A bank, a lender or an insurer (K7): by its family, or the stored page reading it as one."""
    return family in LENDER_FAMILIES or bool((page_facts or {}).get("bank"))
