"""A: the theme's candidates (plan 3.3: v1's industries_for, curated, words_pick, subset_pick, size_band, in_band and with_base, reused as
they are, called not copied, as the sources of candidates; the placement passes are not ported).

Sources a candidate can come from (`Cand.sources`; recall.py adds its own):
- "map": the checked map's companies (the AI map v1 holds, each with the layer the map put it in and its line); r3m: and the companies its
  AI named in a layer that v1's check left out (placements.dropped), in that layer when the map still has it;
- "industry": the market's companies of the theme's official industries (the map's pick, `placements.industries`, else the curated table,
  else the industries whose names share a word with the theme), largest first, at most INDUSTRY_MAX, of the theme's size band if it names one;
- "must_list": the curated table's named members (theme_base.named_lists) and the map's own must-consider additions.

`enrich` then reads each candidate's stored facts, description, segments, page status and listing (stored reads only)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from . import text as T

INDUSTRY_MAX = 120


@dataclass
class Cand:
    symbol: str
    name: str = ""
    sources: set = field(default_factory=set)
    why: dict = field(default_factory=dict)            # source -> why it is a candidate from there
    industry: list = field(default_factory=list)       # the official industry, as a path
    cap: float | None = None
    revenue: float | None = None
    map_layer: str = ""                                 # the map's layer for it ("" when the map did not place it)
    map_official: bool = False                          # that layer is an official-industry or "Other" group, not an AI layer
    map_what: str = ""                                  # the map's line for it
    map_verified: bool = False                          # v1's check confirmed the map's placement on its own words
    map_model: str = ""                                 # the map's read of how it earns (theme_check.MODELS id) and that read's confidence
    map_model_confidence: str = ""
    map_model_tags: list = field(default_factory=list)  # place187: the map's read of the other ways it earns besides (theme_check.MODELS ids)
    about: str | None = None                            # its whole stored description
    about_from: str = "description"                     # description | map_line (no description stored: the map's quoted line)
    segments: list = field(default_factory=list)       # [{name, share_pct}]
    page: str = "ok"                                    # ok | 404 | missing
    listed: bool | None = True                          # False: no longer on its market's list
    gone_why: str = ""                                  # why it is taken for no longer listed (theme_listed.gone)
    facts: dict | None = None
    former_names: list = field(default_factory=list)
    annual_form: str = ""                               # a US filer's annual report form (10-K; 20-F or 40-F: a foreign issuer's)
    abroad: str = ""                                    # rel236: why a US-listed company is one based abroad (theme_data.abroad_why)
    kind_out: str = ""                                  # rel225: why it is not of the theme at all (intel/theme_kinds.outside)
    kind_moved: bool = False                       # ov266: the part is the one its kind allows, not the map's own placement (kinds_settled)
    curated: bool = False                               # r3m: named in the theme's curated list (theme_base.named_lists), not only the map's

    def add(self, source: str, why: str = "") -> None:
        self.sources.add(source)
        if why and source not in self.why:
            self.why[source] = why


def _num(x) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v else None


def map_companies(m: dict) -> list[tuple[dict, dict]]:
    """[(layer, company)] of the checked map, its sub-themes' companies after its layers'."""
    out = []
    for v in m.get("value_chain") or []:
        for c in v.get("companies") or []:
            if isinstance(c, dict) and c.get("ticker"):
                out.append((v, c))
    for v in m.get("sub_themes") or []:
        for c in v.get("companies") or []:
            if isinstance(c, dict) and c.get("ticker"):
                out.append(({"layer": "", "official": True}, c))
    return out


def theme_industries(region: str, theme: str, m: dict, rows: list[dict]) -> tuple[list[str], str]:
    """(the theme's official industries, how they were chosen): the map's own pick, else v1's curated table (narrowed by subset_pick), else
    the industries whose names share a word with the theme (words_pick). No AI call here: the map's pick already is the AI's."""
    from ...intel import theme_base as B
    pl = m.get("placements") or {}
    picked = [str(x) for x in (pl.get("industries") or []) if x]
    if picked and pl.get("industries_by") == "words":
        # r3m (the old Air conditioners map: "Auto Components & Equipments" picked by words on the bracket's "components"): a pick made by
        # words, not by the AI, is read again with v1's words rule as it is now (p0ac: never on generic words, the theme's head first);
        # an industry it no longer picks is not the theme's
        again = set(B.words_pick(theme, {B.key(i): i for i in picked}))
        picked = [i for i in picked if i in again]
        return picked, "words"
    if picked:
        return picked, "map"
    known = B.known_industries(rows)
    if not known:
        return [], "none"
    cur = B.curated(region, theme, known)
    if cur:
        keep, _drop = B.subset_pick(theme, cur)
        return keep, "list"
    exact = known.get(B.key(theme))
    if exact:
        return [exact], "words"
    return B.words_pick(theme, known), "words"


def gather(region: str, theme: str, m: dict, rows: list[dict]) -> tuple[dict[str, Cand], dict]:
    """({symbol: Cand}, {"industries", "industries_by", "band"}) from the map, the theme's industries and the curated named members."""
    from ...intel import theme_base as B
    out: dict[str, Cand] = {}

    def cand(sym: str) -> Cand:
        sym = str(sym).upper()
        if sym not in out:
            out[sym] = Cand(symbol=sym)
        return out[sym]
    for v, c in map_companies(m):
        x = cand(c["ticker"])
        x.name = x.name or str(c.get("name") or "")
        official = bool(v.get("official")) or not v.get("layer")
        if not x.map_layer or (x.map_official and not official):
            x.map_layer, x.map_official = str(v.get("layer") or ""), official
            x.map_what = str(c.get("what") or "")
            x.map_verified = bool(c.get("verified"))
            x.map_model, x.map_model_confidence = str(c.get("model") or ""), str(c.get("model_confidence") or "")
            x.map_model_tags = [str(t) for t in c.get("model_tags") or [] if t]
        x.add("map", f"the theme's map lists it in “{v.get('layer')}”" if v.get("layer") else "the theme's map names it")
        if c.get("must"):
            x.add("must_list", str(c["must"]))
        if c.get("industry") and not x.industry:
            x.industry = T.industry_path(c["industry"])
    # r3m: a company the map's AI named in one of its layers that v1's check left out (placements.dropped) is the map's company too: it is
    # decided here on its own words like any other, in the layer the map named it for when that layer is still the map's
    names = {}
    for v in m.get("value_chain") or []:
        if v.get("layer") and not v.get("official"):
            for n in [v.get("layer"), v.get("was")] + list(v.get("aka") or []):
                if n:
                    names.setdefault(T.norm(n), str(v["layer"]))
    for dr in (m.get("placements") or {}).get("dropped") or []:
        if not isinstance(dr, dict) or not dr.get("ticker") or not dr.get("groups"):
            continue
        x = cand(dr["ticker"])
        if "map" in x.sources:
            continue
        x.name = x.name or str(dr.get("name") or "")
        lay = next((names[T.norm(g)] for g in dr.get("groups") or [] if T.norm(g) in names), "")
        x.map_layer, x.map_official = lay, False
        x.add("map", f"the theme's map named it in “{(dr.get('groups') or [''])[0]}”; v1's check left it out ({dr.get('said') or 'not said'})")
    industries, how = theme_industries(region, theme, m, rows)
    keys = {B.key(i) for i in industries}
    band = B.size_band(theme)
    sized = B.in_band(region, band, rows)
    inds = [r for r in rows or [] if isinstance(r, dict) and r.get("symbol") and B.key(r.get("industry")) in keys
            and (sized is None or r["symbol"] in sized)]
    inds.sort(key=lambda r: (-(_num(r.get("market_cap")) or 0), str(r["symbol"])))
    for r in inds[:INDUSTRY_MAX]:
        cand(r["symbol"]).add("industry", f"of the theme's official industry “{r.get('industry')}”")
    named, _out = B.named_lists(region, theme)
    for s in named:
        cand(s).add("must_list", "named in the theme's curated list")
        cand(s).curated = True
    return out, {"industries": industries, "industries_by": how, "band": band}


def enrich(cands: dict[str, Cand], src: Any, rows_by: dict[str, dict], page_status=None, listed: dict | None = None, region: str = "") -> None:
    """Fill each candidate from stored reads: its facts (name, industry, market value, latest revenue), description, segments, page status
    (`page_status(symbol)` when given, else "missing" with no stored facts) and listing (`listed`: the market's current list as
    theme_listed gives it, when read: v1's theme_listed.gone decides, so a company that traded lately is never taken for gone)."""
    facts_of = getattr(src, "facts", None)
    about_of = getattr(src, "about", None)
    segs_of = getattr(src, "segments", None)
    form_of = getattr(src, "annual_form", None)          # a reader of the stored report's form, where the facts don't hold it
    for s, c in cands.items():
        f = None
        if callable(facts_of):
            try:
                f = facts_of(s)
            except Exception as e:
                print("theme engine: facts not read:", s, type(e).__name__, str(e)[:100])
        c.facts = f if isinstance(f, dict) and f else None
        row = rows_by.get(s) or {}
        if c.facts:
            c.name = str(c.facts.get("name") or c.name or row.get("name") or s)
            c.industry = T.industry_path(c.facts.get("industry")) or c.industry or T.industry_path(row.get("industry"))
            c.cap = _num(c.facts.get("market_cap")) if _num(c.facts.get("market_cap")) is not None else _num(row.get("market_cap"))
            years = [y for y in c.facts.get("years") or [] if isinstance(y, dict) and _num(y.get("sales")) is not None]
            c.revenue = _num(years[-1]["sales"]) if years else _num(c.facts.get("revenue"))
            c.former_names = [str(x) for x in c.facts.get("former_names") or [] if x]
            c.annual_form = str(c.facts.get("annual_form") or "")
        else:
            c.name = c.name or str(row.get("name") or s)
            c.industry = c.industry or T.industry_path(row.get("industry"))
            c.cap = _num(row.get("market_cap"))
        if callable(about_of):
            try:
                a = about_of(s)
            except Exception:
                a = None
            c.about = str(a) if a and str(a).strip() else None
        if not c.annual_form and callable(form_of):
            try:
                c.annual_form = str(form_of(s) or "")
            except Exception:
                c.annual_form = ""
        if callable(segs_of):
            try:
                c.segments = [x for x in (segs_of(s) or []) if isinstance(x, dict) and x.get("name")]
            except Exception:
                c.segments = []
        st = None
        if callable(page_status):
            try:
                st = page_status(s)
            except Exception:
                st = None
        c.page = st if st in ("ok", "404", "missing") else ("ok" if c.facts else "missing")
        if listed:
            from ...intel import theme_listed
            try:
                g = theme_listed.gone(region, s, (c.facts or {}).get("price_at"), listed, [c.name])
            except Exception:
                g = None
            c.listed, c.gone_why = (False, g["why"]) if g else (True, "")
