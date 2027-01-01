"""A: verified verdicts stated as MembershipDecisions (builder A item 4), the owner's overrides applied last, and the recall report.

- A decision carries its role, layer (for core, adjacent and conglomerate_segment), confidence, evidence (the verbatim quote as a
  description_quote with its source, a segment, the official industry, a stored list, the owner's reason), reasons, vetoes, who decided
  (rule, ai:<model>, owner), its input hash and the membership stage's version.
- An override (overrides.py) replaces the verdict: decided_by "owner", an "owner" evidence item with the override's reason, high confidence.
- Layers no decision is placed in are dropped; a layer under its floor stays (the model shows it as a list, M5).
- The recall report states every recall hit's outcome: "in" (counted), "gap" (a data gap: its page can't be read, or its words and segments
  don't say), or "excluded" with the decision's reasons (M7).
- v1's role predicates (theme_data.supplier_of, adjacent_of, scope_adjacent) are read as features in `v1_role_hint`, and only add a reason
  for review to a counted decision they contradict; they never move it (the plan's "useful predicates become features")."""
from __future__ import annotations

from ...intel.theme_data import ABROAD_COUNTED
from .. import hashing, versions
from ..contracts import DataGap, Evidence, LayerDef, MembershipDecision, RecallItem, SourceRef
from .candidates import Cand
from . import text as T
from .classify import Ctx, Verdict, best_layer, evidence_hash

LAYERED = ("core", "adjacent", "conglomerate_segment")
EVIDENCE_KIND = {"segment": "segment", "industry_code": "industry_code", "index_list": "index_list", "filing": "filing"}


def v1_role_hint(c: Cand, theme: str) -> str:
    """A reason from v1's predicates when they read the company's principal business as another kind than the theme's ("" when none)."""
    try:
        from ...intel import theme_data as D
        kind = D.theme_kind(theme)
        if not kind:
            return ""
        got = D.adjacent_of({"name": c.name, "industry": " > ".join(c.industry), "what": c.map_what}, kind, c.about, c.segments or None)
        if got:
            return f"v1's rules read its principal business as {got.get('kind')} ({got.get('where')}), not {kind}"
    except Exception as e:
        print("theme engine: v1 role hint not read:", c.symbol, type(e).__name__, str(e)[:100])
    return ""


def decision_of(v: Verdict, c: Cand, ctx: Ctx) -> MembershipDecision:
    ev = []
    if v.quote:
        ev.append(Evidence(kind="description_quote", text=v.quote,
                           source_ref=SourceRef(kind=c.about_from, ref=f"{ctx.region}:{c.symbol}", hash=hashing.content_hash(str(c.about or ""))),
                           hash=hashing.content_hash(v.quote)))
    for kind, text in v.evidence:
        ev.append(Evidence(kind=EVIDENCE_KIND.get(kind, "filing"), text=str(text), hash=hashing.content_hash(str(text))))
    if v.quote and not v.of_part:          # ov266 (an electrical engineer under fuel retail, "checked in its own words"): its place rests on what else placed it
        ind = (c.industry or [""])[-1]
        ev = (ev[1:] or [Evidence(kind="industry_code", text=ind) if ind and any(T.norm(ind) == T.norm(i) for i in ctx.theme_industries)
                         else Evidence(kind="index_list", text="the theme's map places it in this part")]) + ev[:1]
    layer = v.layer if v.role in LAYERED else None
    if v.role in LAYERED and ctx.layer(layer) is None:
        layer = best_layer(c, ctx, v.quote)
    return MembershipDecision(symbol=c.symbol, role=v.role, layer_id=layer, confidence=v.confidence, evidence=ev,
                              reasons=[r for r in dict.fromkeys(v.reasons) if r], vetoes=list(dict.fromkeys(v.vetoes)), decided_by=v.by,
                              input_hash=evidence_hash(c), stage_version=versions.version("membership"))


def apply_override(d: MembershipDecision, ov: dict, ctx: Ctx, c: Cand) -> MembershipDecision:
    role = ov["role"]
    layer = ov.get("layer") if ctx.layer(ov.get("layer")) else (d.layer_id if role in LAYERED else None)
    if role in LAYERED and layer is None:
        layer = best_layer(c, ctx, "")
    ev = [e for e in d.evidence] + [Evidence(kind="owner", text=str(ov["reason"]), hash=hashing.content_hash(str(ov["reason"])))]
    return d.model_copy(update={"role": role, "layer_id": layer if role in LAYERED else None, "confidence": "high", "evidence": ev,
                                "reasons": [f"the owner's override: {ov['reason']}"] + list(d.reasons), "decided_by": "owner"})


def decide(cands: dict[str, Cand], verdicts: dict[str, Verdict], ctx: Ctx, overrides: dict | None = None) -> list[MembershipDecision]:
    out = []
    for s in sorted(verdicts):
        c = cands[s]
        d = decision_of(verdicts[s], c, ctx)
        if d.counted():
            hint = v1_role_hint(c, ctx.theme)
            if hint:
                d = d.model_copy(update={"reasons": list(d.reasons) + [f"for review: {hint}"]})
        ov = (overrides or {}).get(s)
        if ov and ov.get("reason") and ov.get("role"):
            d = apply_override(d, ov, ctx, c)
        if d.counted() and c.abroad:             # said beside the count on every surface (docs/refs "model:abroad")
            d = d.model_copy(update={"reasons": list(d.reasons) + [f"{ABROAD_COUNTED} ({c.abroad}): counted like the others, its figures in dollars"]})
        out.append(d)
    return out


def used_layers(layers: list[LayerDef], decisions: list[MembershipDecision]) -> list[LayerDef]:
    """The layers some decision is placed in, in order, renumbered."""
    used = {d.layer_id for d in decisions if d.layer_id}
    return [x.model_copy(update={"order": i}) for i, x in enumerate(y for y in layers if y.id in used)]


def recall_report(items: list[dict], decisions: list[MembershipDecision], verdicts: dict[str, Verdict]) -> list[RecallItem]:
    """Each recall hit's outcome (see the module's note), one entry per (symbol, source)."""
    by = {d.symbol: d for d in decisions}
    out, seen = [], set()
    for x in items:
        k = (x["symbol"], x["source"])
        if k in seen:
            continue
        seen.add(k)
        d = by.get(x["symbol"])
        v = verdicts.get(x["symbol"])
        if d is None:
            out.append(RecallItem(symbol=x["symbol"], source=x["source"], outcome="gap", why=f"{x['why']}; not read on this build"))
            continue
        why = "; ".join(d.reasons) or x["why"]
        if d.counted() or (d.role == "conglomerate_segment" and d.confidence in ("high", "medium")):
            out.append(RecallItem(symbol=d.symbol, source=x["source"], outcome="in", why=f"{x['why']}; {why}"))
        elif v is not None and v.gaps:
            out.append(RecallItem(symbol=d.symbol, source=x["source"], outcome="gap", why=f"{x['why']}; data gap ({', '.join(v.gaps)}): {why}"))
        else:
            out.append(RecallItem(symbol=d.symbol, source=x["source"], outcome="excluded", why=f"{x['why']}; {d.role}: {why}"))
    return out


def data_gaps(verdicts: dict[str, Verdict], decisions: list[MembershipDecision], cands: dict[str, Cand] | None = None) -> list[DataGap]:
    """The data gaps of the companies that matter: every candidate whose verdict found one, except those excluded on their own words, and
    every counted member with no stored page ("no_figures": listed in its layer, in no figure until its page is read)."""
    by = {d.symbol: d for d in decisions}
    out = []
    for s in sorted(verdicts):
        d = by.get(s)
        if d is not None and d.role == "excluded" and d.confidence != "low" and "page_404" not in verdicts[s].gaps:
            continue
        gaps = list(dict.fromkeys(verdicts[s].gaps))
        if d is not None and d.counted() and cands and s in cands and cands[s].facts is None and "no_figures" not in gaps:
            gaps.append("no_figures")
        for g in gaps:
            out.append(DataGap(symbol=s, gap=g))
    return out


# ---------- v1's size and quality floor (f4 round 2: the coordinator's decision) ----------
FLOOR_ROLES = ("core", "conglomerate_segment")
FLOOR_SAYS = "under the theme's size and quality floor"


def floor_row(region: str, c: Cand | None) -> dict | None:
    """The v1 row the floor is judged on (theme_data.company_row on the stored page facts, as v1's dive reads a company), or, for facts that
    are not a stored page (a public capture's {market_cap, revenue}), those two figures; None with no facts."""
    import copy

    from ...intel import theme_data as D
    f = c.facts if c is not None else None
    if not isinstance(f, dict) or not f:
        return None
    if f.get("years"):
        try:
            r = D.company_row(region, c.symbol, copy.deepcopy(f))
        except Exception as e:                       # a page the v1 row cannot be read from: judged on nothing (kept)
            print("theme engine: floor row not read:", c.symbol, type(e).__name__, str(e)[:100])
            return None
        if r is not None and r.get("cap") is None and c.cap is not None:
            r = {**r, "cap": c.cap}
        return r
    rev, cap = D.num(f.get("revenue")), D.num(f.get("market_cap"))
    return {"symbol": c.symbol, "revenue": rev, "cap": cap if cap is not None else c.cap, "year": None} if (rev or cap) else None


def size_floor(decisions: list[MembershipDecision], cands: dict[str, Cand], region: str) -> list[MembershipDecision]:
    """v1's one size and quality floor (theme_data e89: dust_of, DUST_REVENUE, DUST_CAP, DUST_NO_CAP, STALE_MONTHS, theme_period; called,
    not re-derived): a member whose revenue and market value are both under its market's floor (₹15 crore and ₹250 crore; $2 million and
    $30 million), or with no market value and revenue under ten times the revenue floor, or whose latest full year ends a year or more
    before the theme's own year, is in no table, median or total. It is left out ("excluded", as compat.membership_from_v1 states v1's
    too_small) with v1's reason, so the appendix lists it with why and no gate reads its figures as counted. The owner's decisions stand."""
    from ...intel import theme_data as D
    rows = {d.symbol: r for d in decisions if d.role in FLOOR_ROLES + ("adjacent",) and (r := floor_row(region, cands.get(d.symbol))) is not None}
    period = D.theme_period([rows[d.symbol] for d in decisions if d.counted() and d.symbol in rows])
    out = []
    for d in decisions:
        why = D.dust_of(region, rows[d.symbol], period) if d.symbol in rows and d.decided_by != "owner" else ""
        if why and d.role == "adjacent":
            # vet round 2: an adjacent participant under the same floor stays listed with its layer, said so, and the appendix names
            # it in one compact line with the others under the floor (it never pads the lists)
            d = d.model_copy(update={"reasons": list(d.reasons) + [f"{FLOOR_SAYS}: {why}"]})
        elif why:
            d = d.model_copy(update={"role": "excluded", "layer_id": None,
                                     "reasons": [f"under the theme's size and quality floor: {why}"] + list(d.reasons)})
        out.append(d)
    return out
