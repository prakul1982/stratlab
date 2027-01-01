"""A: universe and membership (plan rev 2, builder A). `build_membership(region, theme, m, src=...)` is what pipeline.membership_for
calls; it returns (Membership, {symbol: Company}).

The stages, in order (each its own module):
1. candidates.gather / enrich: the map's companies, the theme's official industries, the curated named members, read from stored data;
2. recall.run: description recall, segment recall, must lists, the TF-IDF index and industry kin, with the AI's concept terms;
3. layers.design: the AI's layer proposal, validated against the layer contract and repaired once, then by rule (or the map's layers);
4. classify.classify: the AI's verdicts in batches of 20 (recorded, kept, or the rule's from each company's features);
5. verify.verify, then verify.adversarial (the second pass) and verify again on what it changed;
6. roles.decide: decisions, the owner's overrides last, the recall report and the data gaps.

AI calls are bounded by answers.Asker (about 25 a build) and are made only when an `ask` is given: a page request (pipeline) passes none, so
it replays kept answers and decisions and otherwise uses the rules; revalidate.py (the admin's run) passes the provider. Nothing here keeps
theme data between builds."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from .. import hashing
from ..contracts import Company, LayerDef, Listing, Membership, Parent, Segment, SourceRef, CandidateCounts
from . import candidates as CA
from . import classify as CL
from . import layers as LA
from . import part_fit as PF
from . import recall as RC
from . import roles as RO
from . import text as T
from . import verify as VE
from . import vet as VT
from .answers import BUDGET, Asker

SOURCES = ("map", "must_list", "index_list", "segment_recall", "description_recall", "description_index", "industry_kin", "industry")


@dataclass
class Build:
    membership: Membership
    companies: dict[str, Company]
    layers_how: dict = field(default_factory=dict)
    asker: Any = None
    verdicts: dict = field(default_factory=dict)
    candidates: dict = field(default_factory=dict)
    terms: list = field(default_factory=list)


def theme_id(theme: str, m: dict) -> str:
    from ...intel import theme_data
    return theme_data.slug((m or {}).get("_library") or theme)


def _company(c: CA.Cand, region: str) -> Company:
    f = c.facts or {}
    p = f.get("parent") if isinstance(f.get("parent"), dict) else None
    segs = []
    for x in c.segments or []:
        try:
            sh = float(x["share_pct"]) if x.get("share_pct") is not None else None
        except (TypeError, ValueError):
            sh = None
        segs.append(Segment(name=str(x["name"]), share_pct=sh, source_ref=SourceRef(kind="deepdive")))
    return Company(symbol=c.symbol, region=region, name=c.name or c.symbol, former_names=list(c.former_names),
                   listing=Listing(exchange=str(f.get("exchange") or ""), status="listed" if c.listed is not False else "delisted",
                                   page_status=c.page if c.page in ("ok", "404", "missing") else "missing"),
                   industry_path=list(c.industry),
                   description_ref=SourceRef(kind="description", ref=f"{region}:{c.symbol}", hash=hashing.content_hash(str(c.about or ""))) if c.about else None,
                   segments=segs, parent=Parent(symbol=str(p.get("parent") or p.get("symbol")), pct=p.get("pct")) if p and (p.get("parent") or p.get("symbol")) else None)


def industry_layers(cands: dict[str, CA.Cand], ctx: CL.Ctx) -> dict[str, str]:
    """r1m: {official industry (normalised): layer id} where at least 2 of the map's companies of that industry are placed and more of them
    are in that layer than in any other: a company the map placed in no layer of its own goes where the map put its industry's companies."""
    from collections import Counter, defaultdict
    by: dict = defaultdict(Counter)
    for c in cands.values():
        lid = CL.mapped_layer(c, ctx)
        if lid and c.industry and lid not in ctx.mixed:               # ov266: never into a part the map itself says holds outsiders
            by[T.norm(c.industry[-1])][lid] += 1
    out = {}
    for ind, cnt in by.items():
        top = cnt.most_common(2)
        if top[0][1] >= 2 and (len(top) == 1 or top[0][1] > top[1][1]):
            out[ind] = top[0][0]
    return out


def layer_sales(cands: dict[str, CA.Cand], ctx: CL.Ctx) -> dict[str, float]:
    """rel216: {layer id: the median revenue of the companies the map placed in it}, in the theme's currency."""
    from collections import defaultdict
    from statistics import median
    by: dict = defaultdict(list)
    for c in cands.values():
        lid = CL.mapped_layer(c, ctx)
        if lid and (rev := CL.own_money(c, ctx.region)[0]) > 0:
            by[lid].append(rev)
    return {k: float(median(v)) for k, v in by.items()}


def Vetted_kept(v):
    """A vetted layer kept the theme's: every core layer of the theme read as another business, so none is made adjacent."""
    return VT.Vetted(layer=v.layer, kind=v.kind, evidence=v.evidence, adjacent=False,
                     why=v.why + "; every core layer of the theme read so, so none is made adjacent")


def kinds_settled(region: str, theme: str, m: dict, cands: dict[str, CA.Cand]) -> dict:
    """rel225: the map with every company in a part its kind allows (intel/theme_kinds, the rules the map's own placement ends on and the public
    page reads), so a map stored before them is read as one made today: each candidate's map part follows, and one that is not of the theme at all
    carries why (`kind_out`: verify leaves it out)."""
    from ...intel import theme_base as B
    from ...intel import theme_kinds as K
    say = lambda s: (cands[s].about if s in cands else None)      # noqa: E731
    money = lambda c: CL.own_money(cands[c["ticker"]], region) if c.get("ticker") in cands else None      # noqa: E731
    vc, rows = K.settle(m.get("value_chain") or [], say, theme, B.other_label(theme), money,
                       lambda s: cands[s].industry[-1] if s in cands and cands[s].industry else None)
    if rows:
        at = {c["ticker"]: (v, c) for v in vc for c in v["companies"] if c.get("ticker")}
        for r in rows:
            c, (v, row) = cands.get(str(r["ticker"]).upper()), at.get(r["ticker"], ({}, {}))
            if c is not None and v and not (row.get("kind_out") and not K.outside(CL.kind_row(c), c.about, theme, money, str(r.get("from") or ""))):
                # (one with no part for its kind keeps the map's placement as what the map said of it: its own words decide below whether it is
                # an adjacent participant, Centrum Capital by its small finance bank; it is never counted there, CL.kind_part)
                c.map_layer, c.map_official, c.kind_moved = str(v.get("layer") or ""), bool(v.get("official")), True
        m = {**m, "value_chain": vc}
    for c in cands.values():
        c.kind_out = c.kind_out or K.outside(CL.kind_row(c), c.about, theme, money, "" if c.map_official else c.map_layer)
    return m


def plain_named(theme: str, layers: list, decisions: list, cands: dict[str, CA.Cand]) -> tuple[list, list]:
    """rel236: the parts under the names a reader understands (intel/theme_kinds.plain_part: "Makers of their own products" is how its companies
    earn), their ids as they were, and the reasons that name one say the same name."""
    from ...intel import theme_kinds as K
    names, taken = {}, {x.name for x in layers}
    for x in layers:
        new = K.plain_part(x.name, theme, [cands[d.symbol].industry[-1] for d in decisions if d.layer_id == x.id and d.role in ("core", "conglomerate_segment", "adjacent") and d.symbol in cands
                                           and cands[d.symbol].industry])
        if new != x.name and new not in taken:
            names[x.name] = new
            taken.add(new)
    if not names:
        return layers, decisions
    pairs = sorted(names.items(), key=lambda t: -len(t[0]))
    return ([x.model_copy(update={"name": names.get(x.name, x.name)}) for x in layers],
            [d.model_copy(update={"reasons": K._renamed(list(d.reasons), pairs)}) if any(a in r for r in d.reasons for a in names) else d for d in decisions])


def _order(cands: dict[str, CA.Cand]) -> list[str]:
    rank = {s: i for i, s in enumerate(SOURCES)}
    return sorted(cands, key=lambda s: (min((rank.get(x, 99) for x in cands[s].sources), default=99), -(cands[s].cap or 0), s))


def build(region: str, theme: str, m: dict, src=None, **kw) -> Build:
    """The theme's membership with everything it was built from (see the module's note and `_build`). gold190: a size split of the map
    (a layer its check halved by market value) that leaves a half with fewer than its floor of companies counted is undone and the
    membership built again on the map with that layer whole (layers.thin_halves, joined_halves): one business is one part, M4."""
    b = _build(region, theme, m, src, **kw)
    # what each part shows: a core part its companies counted; an adjacent part (which counts no one) the companies listed with it
    adjacent = {x.id for x in b.membership.layers if x.role == "adjacent"}
    shown = Counter(d.layer_id for d in b.membership.decisions if d.layer_id and (
        d.role in ("adjacent", "conglomerate_segment") if d.layer_id in adjacent else d.counted()))
    thin = LA.thin_halves(m or {}, shown)
    if not thin:
        return b
    b2 = _build(region, theme, LA.joined_halves(m, thin), src, **kw)
    b2.layers_how["joined_halves"] = [LA.HALF.sub("", x) for x in thin]
    return b2


def _build(region: str, theme: str, m: dict, src=None, *, ask=None, answers: dict | None = None, record: bool = False, store=None,
           descriptions=None, segment_pool=None, must_lists=None, index=None, overrides: dict | None = None, page_status=None,
           rows: list | None = None, budget: int = BUDGET, model: str = "ai:quick") -> Build:
    """The theme's membership with everything it was built from (see the module's note). Readers not given are the live app's when `src` is
    the app's own (theme_routes.sources marks it with `pieces`), else empty."""
    m = m or {}
    name = str(m.get("sector") or theme)
    tid = theme_id(theme, m)
    live = src is not None and hasattr(src, "pieces")
    if store is None and live:
        from ..store import Store
        store = Store()
    asker = Asker(ask=ask, recorded=answers, record=record, budget=budget, store=store, model=model)
    if rows is None:
        try:
            rows = list((src.index_rows() if src is not None and callable(getattr(src, "index_rows", None)) else []) or [])
        except Exception:
            rows = []
    rows_by = {str(r.get("symbol") or "").upper(): r for r in rows if isinstance(r, dict) and r.get("symbol")}
    if live and index is None:
        index = RC.kept_index(region, store)
    if live and descriptions is None:
        descriptions = RC.live_descriptions(region, rows, name, m, index, getattr(src, "about", None))
    if live and segment_pool is None:
        segment_pool = list(RC.production_segments(region, [r.get("symbol") for r in rows if isinstance(r, dict)]))
    if overrides is None and live:
        from .. import overrides as OV
        overrides = OV.for_theme(region, tid)
    lst = None
    if src is not None and callable(getattr(src, "listed", None)):
        try:
            lst = src.listed()
        except Exception:
            lst = None
    # 1-2. candidates and recall
    cands, info = CA.gather(region, name, m, rows)
    CA.enrich(cands, src, rows_by, page_status, lst, region)
    rc = RC.run(region, name, m, cands, rows, asker, descriptions, segment_pool, index, must_lists, info["industries"])
    CA.enrich({s: c for s, c in cands.items() if c.facts is None and c.about is None and not c.industry}, src, rows_by, page_status, lst, region)
    pool_about = {str(s).upper(): a for s, _n, a, _c in descriptions or ()}
    for s, c in cands.items():
        if not c.about and pool_about.get(s):
            c.about = str(pool_about[s])
        if not c.about and c.map_what.strip():
            c.about, c.about_from = c.map_what, "map_line"      # the map's line is a quote of its own words (v1's quotable)
        if not c.industry and rows_by.get(s):
            c.industry = T.industry_path(rows_by[s].get("industry"))
    m = kinds_settled(region, name, m, cands)
    # 3. layers
    layers, expected, how = LA.design(name, m, cands, asker, rc.terms)
    if not layers:
        head = " ".join(name.split("(")[0].split()[:LA.NAME_WORDS]) or name
        layers = [LayerDef(id=LA.layer_id(head), name=LA.clean_name(head, name), family=LA.family_of(head, "", name), order=0)]
        how["repaired"] = list(how.get("repaired") or []) + ["one layer of the theme's own name (no layer was proposed)"]
    head_phrases = [p for p in rc.phrases if p["of"] != "term"]
    # industry_far's kin: the official industries of the companies whose own words name the product as their business, and of the map's
    # own layers' members its check confirmed
    kin = sorted({c.industry[-1] for c in cands.values() if c.industry and (
        (c.about and (h := T.own_phrase(T.own_words(c.about), head_phrases)) and not T.list_item(c.about, h[1]))
        or (c.map_layer and not c.map_official and c.map_verified))})
    from ...intel import theme_data as D
    ctx = CL.Ctx(region=region, theme=name, theme_id=tid, layers=layers, phrases=rc.phrases, theme_industries=list(info["industries"]),
                 kin=kin, asker=asker, store=store, layers_hash=how.get("hash", ""), layer_why=dict(how.get("adjacent") or {}),
                 theme_name=name, map_words=D._stems(" ".join(f"{v.get('layer') or ''} {v.get('was') or ''}" for v in m.get("value_chain") or []
                                                              if not v.get("official"))) - D._stems("other companies group groups makers "
                                                                                                    "operators providers services products"))
    ctx.home = CL.home_families(name, info["industries"])        # tel182: the theme's own lens families (classify.other_family)
    ctx.earns = VT.map_families(m)                                # tel182: how the map reads each layer's companies as earning
    ctx.home_earns = VT.home_family(m, ctx.earns)                 # place187: the theme's own way of earning (the map's, of most of its companies)
    ctx.unsaid = CL.unsaid_layers(m, cands, ctx)
    if ctx.unsaid and len(ctx.unsaid) < len(ctx.layers):
        ctx.layers = [x for x in ctx.layers if x.id not in ctx.unsaid]      # r3m: not of the theme's work: no one is placed there
        how["unsaid"] = dict(ctx.unsaid)
    else:
        ctx.unsaid = {}
    # vet: every theme's core layers judged for whose business they are (r3m's question for every theme): one of another business is
    # adjacent, its companies listed with it, in no total (vet.py); never all of them (a theme keeps a core layer)
    ctx.branded = VT.branded_theme(m)
    vetted = VT.vet(m, name, ctx.layers, cands, rc.phrases, info["industries"])
    adj = {k: v for k, v in vetted.items() if v.adjacent}
    if adj and any(x.role == "core" and x.id not in adj for x in ctx.layers):
        ctx.layers = [x.model_copy(update={"role": "adjacent"}) if x.id in adj else x for x in ctx.layers]
        layers = [x.model_copy(update={"role": "adjacent"}) if x.id in adj else x for x in layers]
        ctx.layer_why.update({k: v.why for k, v in adj.items()})
        ctx.vetted = {k: v.kind for k, v in adj.items()}
    elif adj:
        vetted = {k: Vetted_kept(v) for k, v in vetted.items()}
    if vetted:
        how["vetted"] = {k: {**v.evidence, "adjacent": v.adjacent, "why": v.why} for k, v in vetted.items()}
    ctx.mixed = PF.mixed(m, name)
    ctx.industry_layer = industry_layers(cands, ctx)
    ctx.layer_sales = layer_sales(cands, ctx)                     # rel216: classify.settled_part
    placed = [c for c in cands.values() if "map" in c.sources and c.industry]
    common = Counter(w for c in placed for w in CL.work_stems(CL.industry_says(c.industry[-1])))
    ctx.industry_common = {w for w, n in common.items() if placed and n * 3 >= len(placed)}
    feats = {s: CL.features(c, ctx) for s, c in cands.items()}
    # 4-5. classify, verify, the second pass, verify again on what it changed
    order = _order(cands)
    verdicts = CL.classify(cands, feats, ctx, order)
    verdicts = {s: VE.verify(v, cands[s], feats[s], ctx, cands[s].sources) for s, v in verdicts.items()}
    second = VE.adversarial(verdicts, cands, feats, ctx)
    for s, v in second.items():
        if v is not verdicts[s]:
            verdicts[s] = VE.verify(v, cands[s], feats[s], ctx, cands[s].sources)
    ruled: set = set()
    # rel216: a company the map placed in no layer of its own is never left in a part it can't be of (its official industry's part)
    for s, v in verdicts.items():
        if v.role in RO.LAYERED:
            v.layer = v.layer if ctx.layer(v.layer) else CL.best_layer(cands[s], ctx, v.quote)
            if (kind := CL.kind_part(cands[s], ctx, v.layer)) and kind[0] is None:
                if v.role == "adjacent":
                    continue
                v.role, v.confidence, v.layer = "excluded", "medium", None
                v.reasons = list(v.reasons) + [f"{kind[1]}: no part of the theme is for its kind, in no figure"]
                continue
            if kind:
                v.layer = kind[0]
                v.reasons = list(v.reasons) + [f"{kind[1]}: placed in “{ctx.layer(kind[0]).name}”"]
                if v.role == "core" and ctx.layer(kind[0]).role == "adjacent":      # ov252: listed there as the part's other companies are, never counted alone
                    v.role = "adjacent"
            if to := CL.settled_part(cands[s], ctx, v.layer, mapped=CL.mapped_layer(cands[s], ctx) is not None):
                v.layer = to[0]
                v.reasons = list(v.reasons) + [to[1]]
                ruled.add(s)
    at = {s: v.layer for s, v in verdicts.items()}
    CL.producers_home(verdicts, cands, ctx)                      # metal250: a producing miner is never left among the explorers
    # rel236: a size word in a part's name holds for each company in it: the halves cut again by the latest year's revenue
    CL.size_halves(verdicts, cands, ctx)
    CL.size_parts(verdicts, cands, ctx)
    ruled |= {s for s, v in verdicts.items() if v.layer != at[s]}
    # ov266: who is not of the theme, and who is not of the part it stands in
    if moved := PF.settle(verdicts, cands, ctx, ruled):
        how["part_fit"] = moved
    own = {x.id: x for x in ctx.layers}
    layers = [x.model_copy(update={"name": own[x.id].name, "min_members": own[x.id].min_members}) if x.id in own else x for x in layers] + [
        x for x in ctx.layers if x.id in (PF.OTHER, PF.OUTSIDE)]
    # 6. decisions
    decisions = RO.decide(cands, verdicts, ctx, overrides)
    decisions = RO.size_floor(decisions, cands, region)          # f4 round 2: v1's size and quality floor (e89)
    kept_layers, decisions = plain_named(name, RO.used_layers(layers, decisions), decisions, cands)
    by_source = {k: sum(1 for c in cands.values() if k in c.sources) for k in SOURCES}
    by_source = {k: v for k, v in by_source.items() if v}
    mem = Membership(theme_id=tid, region=region, name=name, concept_terms=list(rc.terms), layers=kept_layers, decisions=decisions,
                     candidates=CandidateCounts(total=len(cands), by_source=by_source),
                     recall_report=RO.recall_report(rc.items, decisions, verdicts), data_gaps=RO.data_gaps(verdicts, decisions, cands))
    mem = mem.model_copy(update={"hash": hashing.content_hash(mem)})
    comps = {s: _company(c, region) for s, c in cands.items()}
    return Build(membership=mem, companies=comps, layers_how=how, asker=asker, verdicts=verdicts, candidates=cands, terms=list(rc.terms))


def build_membership(region: str, theme: str, m: dict, src=None, **readers) -> tuple[Membership, dict[str, Company]]:
    """(Membership, {symbol: Company}): stage A's output for builder B's pipeline (see `build` for the readers it takes).

    On the live app (src from theme_routes.sources) with no readers given, the result is kept in the store for the day under the map's
    content hash and the stage versions (plan 6: re-validated when the map changes, and at least daily here), so a page request reads it
    instead of scanning the market's stored descriptions and segments again."""
    live = src is not None and hasattr(src, "pieces") and not readers
    key = None
    st = None
    if live:
        from datetime import datetime, timezone

        from ...intel import theme_metal
        from ..store import Store
        st = Store()
        mm = {k: v for k, v in (m or {}).items() if k not in ("generated_at", "refresh_state", "ai")}
        key = ["membership-build", region, theme_id(theme, m), hashing.content_hash(mm), datetime.now(timezone.utc).date().isoformat()]
        key += theme_metal.mark(str((m or {}).get("sector") or theme))          # metal250: none kept from before its rules is read
        got = st.get("membership", key)
        if isinstance(got, dict) and got.get("membership"):
            return (Membership.model_validate(got["membership"]), {s: Company.model_validate(c) for s, c in (got.get("companies") or {}).items()})
    b = build(region, theme, m, src, **({"store": st} if live else {}), **readers)
    if live and key is not None:
        from ..contracts import to_json
        st.put("membership", key, {"membership": to_json(b.membership), "companies": {s: to_json(c) for s, c in b.companies.items()}},
               label=b.membership.name, region=region)
    return b.membership, b.companies
