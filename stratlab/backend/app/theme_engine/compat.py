"""The release 1 bridge between the engine and today's renderers (plan 8, builder B item 4).

- `model_to_dive(model, region, v1=None)`: the dive JSON (theme_data.build's shape, every top-level key it carries) made from a ThemeModel.
  Every count, median, total, share, growth and series in it is the model's aggregate (C1: a printed number maps to a model id); company
  rows are the figures stage's validated rows, each figure the model refuses blanked. `company_wide` is empty: a conglomerate is counted by
  its theme segment (F5). Parts the model does not hold in release 1 (the market's peers, prices' stage counts, ownership, events, management,
  the sector and operating sections, audit notes) pass through from the v1 dive when one is given, else they are empty.
- `model_to_view(model, region, m, extra=None, v1=None)`: what deck.theme_plan and guide_deck.guide_plan read (theme_routes.deck_view's
  shape), made from that dive and the map.
- `membership_from_v1(region, theme, m, dive)`: until builder A's universe/ lands, the v1 checked map and dive stand in as stage A's output
  (decided_by "rule:v1-map"), so v2data and shadow run end to end. A conglomerate (v1's company_wide) becomes a conglomerate_segment member.
"""
from __future__ import annotations

import copy
import re

from . import versions
from .contracts import (Aggregate, Company, Evidence, LayerDef, Listing, Membership, MembershipDecision, Parent, Segment, SourceRef, ThemeModel)
from .model.build import theme_id_of

STAT_KEYS = ("ebitda", "net", "roce", "roe", "nii_assets", "roa", "gnpa", "nnpa", "nii_growth", "deposit_growth", "pb")
DIVE_KEYS = ("region", "sector", "as_of", "as_of_older", "ebitda_whole", "unit", "basis", "layers", "chain", "subs", "company_wide", "members",
             "sections", "growth_basis_n", "membership", "membership_evidence", "evidence", "status", "with_figures", "without_figures",
             "duplicates", "too_small", "too_small_period", "core_kind", "off_layer", "must_missing", "figures_pending", "figures_basis",
             "population_rule", "adjacent", "developers", "distress", "parents", "metrics_pending", "metrics_families", "checks", "notable")
# what the routes add to a dive after theme_data.build (theme_routes.dive_of): membership and map facts, passed through
ROUTE_KEYS = ("placements", "figures", "coverage", "data_gaps", "membership_check", "evidence_down", "tally", "tally_at", "population_change")
# sections the model does not hold in release 1: passed through from the v1 dive
PASS_SECTIONS = ("price", "market", "ownership", "events", "management", "margin_drivers", "quarter", "sector", "ops")
EMPTY_SECTIONS = {"price": {}, "market": {}, "ownership": {"holdings": [], "promoter_up": 0, "promoter_down": 0, "promoter_median": None,
                                                           "insider_buys": [], "pledges": [], "red_flags": [], "fund_raises": []},
                  "events": {"results_due": [], "results_filed": [], "actions": []},
                  "management": {"companies": [], "met": 0, "missed": 0, "with_card": 0}, "margin_drivers": None,
                  "quarter": {"companies": [], "quarter": None, "earlier": [], "fiscal": 0, "sales_up": 0, "sales_down": 0, "profit_up": 0,
                              "profit_down": 0, "sales": None, "profit": None}, "sector": {}, "ops": {}}


# ---------- the dive ----------
def _stat(a: Aggregate | None) -> dict | None:
    """An aggregate median in v1's stat() shape ({"n", "median", "min", "max"}, p10/p90 when computed)."""
    if a is None or a.value is None:
        return None
    return {"n": a.n, "median": a.value, "min": a.extra.get("min"), "max": a.extra.get("max"),
            **{k: a.extra[k] for k in ("p10", "p90") if k in a.extra}}


def _agg(model: ThemeModel, scope: str, metric: str, method: str) -> Aggregate | None:
    return model.aggregates.get(f"{scope}:{metric}:{method}")


def _row(model: ThemeModel, sym: str, counted: bool, layer_name: str) -> dict | None:
    mc = model.companies.get(sym)
    if mc is None:
        return None
    f = mc.figures
    row = copy.deepcopy(f.legacy_row) if f is not None and f.legacy_row else {"symbol": sym, "name": mc.company.name, "revenue": None, "cap": None,
                                                                              "years": [], "industry": mc.company.industry_path, "no_figures": True}
    row["name"] = mc.company.name or row.get("name") or sym
    if f is not None:
        for k, fv in f.figures.items():
            # a figure the engine's bounds refuse is never printed as a figure (F3): v1's own n.m. rules stay as they print
            if fv.state == "not_meaningful" and any(x.startswith("outside the") for x in fv.flags):
                row[k] = None
            if k == "cap" and fv.state == "ok" and row.get("cap") is None:
                row["cap"] = fv.value          # the market value's fallback (market_value.with_fallback)
    d = mc.decision
    ev = {"description_quote": "description_verified", "segment": "description_verified", "industry_code": "industry_code_supported",
          "index_list": "list_supported", "filing": "description_verified", "owner": "list_supported"}
    state = next((ev[e.kind] for e in d.evidence if e.kind in ev), "membership_unverified")
    row["status"] = "core" if counted else "unverified"
    row["evidence"] = state if counted else ("not_confirmed" if d.role in ("excluded", "unconfirmed") else state)
    row["theme"] = {**(row.get("theme") if isinstance(row.get("theme"), dict) else {}), "why": "; ".join(d.reasons) or "", "evidence": row["evidence"]}
    if d.role == "conglomerate_segment":
        att = next((a for a in [model.aggregates.get(f"theme:revenue:sum")] if a), None)
        seg = (att.extra.get("attributed") or {}).get(sym) if att else None
        if seg:
            row["segment"] = {"name": seg}
    has = row.get("revenue") is not None or any(row.get(k) is not None for k in STAT_KEYS)
    row["calc"] = {"in": True, "why": ""} if counted and has else {
        "in": False, "why": "no revenue figure" if counted else "not confirmed",
        "kind": "no figure stored" if counted else "not confirmed in the theme",
        "label": "no figure stored" if counted else "not confirmed in the theme",
        "detail": "no revenue or other figure of it is stored" if counted else (d.reasons[0] if d.reasons else "its membership is not confirmed")}
    return row


def _history(model: ThemeModel, scope: str) -> dict | None:
    e = model.series.get(f"{scope}:ebitda:series")
    n = model.series.get(f"{scope}:net:series")
    if e is None or not e.points:
        return None
    net = {p.label: p.value for p in (n.points if n else [])}
    return {"years": [p.label for p in e.points], "ebitda": [p.value for p in e.points], "net": [net.get(p.label) for p in e.points],
            "n": e.n, "net_n": n.n if n else 0, "companies": e.members, "one_off": []}


def _block(model: ThemeModel, ml, v1_block: dict | None) -> dict:
    x = ml.def_
    scope = f"layer:{x.id}"
    rows = [r for r in (_row(model, s, True, x.name) for s in ml.members) if r]
    rows += [r for r in (_row(model, s, False, x.name) for s in ml.adjacent) if r]
    rows.sort(key=lambda r: (not r["calc"]["in"], -(r.get("cap") or 0), r["symbol"]))
    stats = {k: _stat(_agg(model, scope, k, "median")) for k in STAT_KEYS}
    med = lambda k: _agg(model, scope, k, "median")        # noqa: E731
    in_stats = {k: [model.companies[s].company.name for s in (med(k).members if med(k) else [])] for k in ("ebitda", "net", "roce", "roe")}
    rev = _agg(model, scope, "revenue", "sum")
    figs = {s: model.companies[s].figures for s in ml.members if model.companies[s].figures}
    one_off = sorted(s for s, f in figs.items() if f.figures.get("net") is not None and f.figures["net"].state == "one_off")
    flagged = lambda word: [model.companies[s].company.name for s, f in figs.items()       # noqa: E731
                            if any(word in fl for fv in (f.figures.get("ebitda"), f.figures.get("net")) if fv for fl in fv.flags)]
    ebitdas = [f.figures["ebitda"].value for f in figs.values() if f.figures.get("ebitda") is not None and f.figures["ebitda"].usable()]
    v1b = v1_block or {}
    n_in = sum(1 for r in rows if r["calc"]["in"])
    return {"layer": x.name, "companies": rows, "stats": stats, "n": n_in, "listed": len(rows), "net_all": _stat(med("net_all")),
            "one_off": one_off, "revenue": rev.value if rev else None,
            "double": [n for n in (rev.extra.get("netted") if rev else []) or []], "double_elsewhere": [], "company_wide": [],
            "unverified": sorted(r["symbol"] for r in rows if r.get("status") == "unverified"), "model_out": [], "stats_over": "own",
            "left_out": 0, "intensity": None, "intensity_n": 0, "intensity_missing": [], "in_stats": in_stats,
            "developers": flagged("spending ahead"), "distress": flagged("distress"),
            "aggregate": (_agg(model, scope, "ebitda", "weighted") or Aggregate(id="", metric="", method="weighted")).value,
            "description": x.definition or v1b.get("description") or "", "placed": len(ml.members) + len(ml.adjacent),
            "policy": v1b.get("policy"), "official": bool(v1b.get("official")), "basis": v1b.get("basis") or ("industry" if v1b.get("official") else None),
            "by_industry": bool(v1b.get("by_industry")), "model": v1b.get("model"), "line": v1b.get("line"),
            "ebitda_whole": bool(ebitdas) and all(float(v).is_integer() for v in ebitdas), "history": _history(model, scope),
            **({"list_only": True} if (model.aggregates.get(ml.aggregate_ids[0]) if ml.aggregate_ids else None) and
               model.aggregates[ml.aggregate_ids[0]].extra.get("list_only") else {})}


def _chain(blocks: list[dict]) -> dict:
    from ..intel import theme_data as D
    try:
        return D.chain_table(blocks)
    except Exception as e:          # the v1 ranking helper on a shape it never saw: the rows alone, no ranking
        print("theme engine: chain table not ranked:", type(e).__name__, str(e)[:100])
        return {"rows": [D.chain_row(b) for b in blocks], "line": None, "highest": None, "lowest": None, "measure": "ebitda", "compared": [],
                "gap": None, "unranked": []}


def _size(model: ThemeModel) -> dict:
    cap = _agg(model, "theme", "cap", "sum")
    top = model.aggregates.get("theme:cap:top3")
    if cap is None:
        return {"companies": 0, "with_value": 0, "total_cap": None, "biggest": [], "top3_share": None}
    vals = {s: model.companies[s].figures.figures["cap"].value for s in cap.members if model.companies[s].figures}
    tot = cap.value or 0
    biggest = sorted(vals.items(), key=lambda t: (-(t[1] or 0), t[0]))[:5]
    no_value = [{"symbol": s, "name": model.companies[s].company.name} for s in sorted(set(cap_of(model)) - set(cap.members))]
    return {"companies": cap.of, "with_value": cap.n, "total_cap": cap.value,
            "biggest": [{"symbol": s, "name": model.companies[s].company.name, "cap": v, "share": round(v / tot * 100, 1)} for s, v in biggest] if tot else [],
            "top3_share": top.value if top else None, "complete": cap.complete, **({"missing_top": cap.extra.get("missing_top")} if not cap.complete else {}),
            **({"no_value": no_value[:12], "no_value_n": len(no_value)} if no_value else {})}


def cap_of(model: ThemeModel) -> list[str]:
    a = _agg(model, "theme", "members", "count")
    return list(a.members) if a else []


def _growth(model: ThemeModel) -> dict:
    out = {"aggregate": {}, "median": {}}
    for metric in ("revenue", "profit"):
        for back in (1, 3):
            a = model.aggregates.get(f"theme:{metric}_{back}y:growth")
            if a is not None and a.value is not None:
                out["aggregate"][f"{metric}_{back}y"] = {"value": a.value, "n": a.n, "year": a.extra.get("year"), "cover": a.extra.get("cover"), "of": a.of}
        src = "sales" if metric == "revenue" else "profit"
        for tag in ("1y", "3y", "5y"):
            s = _stat(_agg(model, "theme", f"{src}_{tag}", "median"))
            if s:
                out["median"][f"{metric}_{tag}"] = s
    return out


def _by_layer(model: ThemeModel) -> list[dict]:
    out = []
    for ml in model.layers:
        pe = _agg(model, f"layer:{ml.def_.id}", "pe", "median")
        if pe is not None and pe.value is not None:
            out.append({"layer": ml.def_.name, "n": pe.n, "median": pe.value, "min": pe.extra.get("min"), "max": pe.extra.get("max"), "of": pe.of})
    return out


def model_to_dive(model: ThemeModel, region: str, v1: dict | None = None) -> dict:
    """The dive JSON from the model (see the module's note)."""
    from ..intel import theme_data as D
    v1 = v1 or {}
    v1_blocks = {b.get("layer"): b for b in v1.get("layers") or [] if isinstance(b, dict)}
    blocks = [_block(model, ml, v1_blocks.get(ml.def_.name)) for ml in model.layers if ml.members or ml.adjacent]
    counted = cap_of(model)
    rows_all = [r for b in blocks for r in b["companies"]]
    in_rows = [r for r in rows_all if r["calc"]["in"]]
    as_of = model.header.prices_as_of
    older = sum(1 for s in counted if (f := model.companies[s].figures) and f.close.date and as_of and f.close.date < as_of)
    ebitdas = [r.get("ebitda") for r in in_rows if r.get("ebitda") is not None]
    t = "theme"
    sections = {
        "size": _size(model),
        "medians": {k: _stat(_agg(model, t, k, "median")) for k in ("ebitda", "net", "roce", "roe")} | {"net_all": _stat(_agg(model, t, "net_all", "median"))},
        "growth": _growth(model),
        "margins": _history(model, t),
        "valuation": {"pe": _stat(_agg(model, t, "pe", "median")), "market_pe": None, "market_n": 0, "pb": _stat(_agg(model, t, "pb", "median")),
                      "market_pb": None, "ev_ebitda": _stat(_agg(model, t, "ev_ebitda", "median")),
                      "ev_missing": int((_agg(model, t, "ev_missing", "count") or Aggregate(id="", metric="", method="count")).n),
                      "losses": int((_agg(model, t, "pe_losses", "count") or Aggregate(id="", metric="", method="count")).n), "no_pe_profit": 0,
                      "peers": {}, "n": (_agg(model, t, "pe", "median") or Aggregate(id="", metric="", method="median")).n,
                      "by_layer": _by_layer(model), "history": [], "own_5y": None},
        "balance": {"debt_equity": _stat(_agg(model, t, "debt_equity", "median")),
                    "above_1": (_agg(model, t, "debt_equity_above_1", "count") or Aggregate(id="", metric="", method="count")).n,
                    "with_debt_equity": (_agg(model, t, "debt_equity_above_1", "count") or Aggregate(id="", metric="", method="count")).of,
                    "cfo_to_profit": _stat(_agg(model, t, "cfo_to_profit", "median")),
                    "cfo_n": (_agg(model, t, "cfo_to_profit", "median") or Aggregate(id="", metric="", method="median")).n,
                    "interest_cover": _stat(_agg(model, t, "interest_cover", "median")),
                    "cover_under_2": (_agg(model, t, "interest_cover_under_2", "count") or Aggregate(id="", metric="", method="count")).n},
        "leaders": sorted(in_rows, key=lambda r: (-(r.get("cap") or 0), r["symbol"]))[:12],
    }
    v1s = v1.get("sections") or {}
    for k in PASS_SECTIONS:
        sections[k] = copy.deepcopy(v1s[k]) if k in v1s else copy.deepcopy(EMPTY_SECTIONS[k])
    # the latest quarter against the same quarter a year before, from the model's quarters (labelled from their period ends, F8), in place of
    # v1's section (RC7: labelled by the filing date); v1's is kept only when no counted member has two such quarters
    q_rows = _quarter_rows(model, counted)
    if q_rows:
        sections["quarter"] = D.quarter_section(q_rows, (sections.get("events") or {}).get("results_filed"))
    # the market's peers (v1 valuation_section, read from the screens' index): passed through until the model holds the market
    for k in ("market_pe", "market_n", "market_pb", "peers", "history", "own_5y"):
        if k in (v1s.get("valuation") or {}):
            sections["valuation"][k] = copy.deepcopy(v1s["valuation"][k])
    dive = {
        "region": region, "sector": model.header.name, "as_of": as_of, "as_of_older": older, "ebitda_whole": bool(ebitdas) and all(float(v).is_integer() for v in ebitdas),
        "unit": next((a.unit for a in [_agg(model, t, "revenue", "sum")] if a and a.unit), None) or v1.get("unit"),
        "basis": D.basis_text(in_rows, region) if in_rows else v1.get("basis") or "",
        "layers": blocks, "chain": _chain(blocks), "subs": copy.deepcopy(v1.get("subs") or []), "company_wide": [],
        "members": len(counted), "sections": sections, "growth_basis_n": len(in_rows),
        "membership": {"placed": len(model.companies), "confirmed": len(counted), "not_confirmed": len(model.companies) - len(counted)},
        "membership_evidence": {k: sum(1 for r in rows_all if r.get("evidence") == k) for k in
                                ("description_verified", "industry_code_supported", "list_supported", "not_confirmed", "membership_unverified")},
        "evidence": {r["symbol"]: r.get("evidence") for r in rows_all}, "status": {r["symbol"]: r.get("status") for r in rows_all},
        "with_figures": len(in_rows), "without_figures": [{"symbol": r["symbol"], "name": r.get("name")} for r in rows_all if r["status"] == "core" and not r["calc"]["in"]],
        "adjacent": [], "developers": sum(len(b["developers"]) for b in blocks), "distress": [], "parents": [],
        "engine": {"version": versions.ENGINE_VERSION, "model": model.header.theme_id, "aggregates": len(model.aggregates),
                   "quarter": "model" if q_rows else "v1"},
    }
    # membership and audit facts v1 worked out (and the routes added): passed through until builder A's membership states them
    for k in DIVE_KEYS + ROUTE_KEYS:
        if k not in dive:
            dive[k] = copy.deepcopy(v1[k]) if k in v1 else _EMPTY.get(k)
    return dive


YEAR_AGO_DAYS = (330, 400)        # a quarter ending this many days before the latest one is its year-ago quarter


def _quarter_rows(model: ThemeModel, counted: list[str]) -> list[dict]:
    """v1's row["quarter"] shape ({"of", "sales", "profit", "sales_now", "sales_base"}, the company page's "Latest YoY": growth only on a positive
    base) for each counted core member whose kept quarters hold its latest one and the same quarter a year before, both with a period end."""
    from datetime import date

    from ..intel import theme_data as D
    grow = lambda now, prev: (now / prev - 1) * 100 if now is not None and prev is not None and prev > 0 else None     # noqa: E731
    out = []
    for s in counted:
        mc = model.companies.get(s)
        if mc is None or mc.decision.role != "core":       # a conglomerate's quarters are the whole company's (F5)
            continue
        qs = [q for q in ((mc.figures.quarters if mc.figures else None) or []) if q.state == "ok" and q.period_end]
        if not qs:
            continue
        now = qs[-1]
        end = date.fromisoformat(now.period_end)
        base = next((q for q in reversed(qs[:-1]) if YEAR_AGO_DAYS[0] <= (end - date.fromisoformat(q.period_end)).days <= YEAR_AGO_DAYS[1]), None)
        if base is None:
            continue
        sales = grow(now.sales, base.sales)
        sales = sales if sales is not None else now.sales_yoy
        profit = grow(now.profit, base.profit)
        if sales is None and profit is None:
            continue
        out.append({"symbol": s, "name": mc.company.name or s,
                    "quarter": {"of": f"{now.label} vs {base.label}", "sales": D.r1(sales), "profit": D.r1(profit),
                                **({"sales_now": now.sales, "sales_base": base.sales} if now.sales is not None and base.sales is not None else {})}})
    return out


_EMPTY = {"duplicates": [], "too_small": [], "too_small_period": None, "core_kind": "", "off_layer": [], "must_missing": [], "figures_pending": [],
          "figures_basis": {"stored_on": None, "rows": []}, "population_rule": None, "metrics_pending": [], "metrics_families": {},
          "checks": {"states": [], "one_off": [], "held": [], "verified": [], "net_with": None, "net_without": None, "series": [], "unverified": [],
                     "unchecked": [], "earlier_quarter": [], "quarter": None, "n": {}, "lenders": 0, "currency": [], "whole_points": 0,
                     "with_ebitda": 0, "cohort": []},
          "notable": [], "placements": None, "figures": None, "coverage": None, "data_gaps": [], "membership_check": {}, "evidence_down": [],
          "tally": None, "tally_at": None, "population_change": None}


def model_to_view(model: ThemeModel, region: str, m: dict, extra: dict | None = None, v1: dict | None = None) -> dict:
    """What the v1 deck and guide read (theme_routes.deck_view), from the model's dive and the map."""
    from ..intel import theme_routes
    return theme_routes.deck_view(region, m, model_to_dive(model, region, v1), extra)


# ---------- the v1 map and dive as stage A's output (until universe/ lands) ----------
FAMILY_WORDS = (("hospitals", r"hospital"), ("airlines", r"airline|aviation"), ("cement", r"\bcement"), ("hotels", r"\bhotel|hospitality"),
                ("power", r"\bpower\b|generation|renewable|utilit"), ("payments", r"payment"), ("it_services", r"\bIT services|software services"),
                ("real_estate", r"real estate|realty|developer"), ("capital_goods", r"\bEPC\b|contractor|capital goods|defen[cs]e|engineering"),
                ("banks", r"\bbanks?\b"), ("nbfc", r"non-?bank|NBFC|lender|housing finance"), ("insurance", r"insur"))


def family_of_layer(name: str, theme: str = "") -> str:
    """A layer's lens family from its name (then the theme's), by FAMILY_WORDS; "" when none fits (no operating profile is read)."""
    for text in (name, theme):
        for fam, rx in FAMILY_WORDS:
            if re.search(rx, str(text or ""), re.I):
                return fam
    return ""


def layer_id(name: str) -> str:
    return theme_id_of(name)


def membership_from_v1(region: str, theme: str, m: dict, dive: dict | None) -> tuple[Membership, dict[str, Company]]:
    """(Membership, companies) from the v1 checked map and its dive: each company the dive lists in a layer, with its v1 status as role
    (core / unconfirmed; adjacent; v1's whole-company members as conglomerate_segment; the floor's too-small as excluded) and confidence
    (high on its own verified words, medium on its official industry or list, low otherwise)."""
    dive = dive or {}
    name = dive.get("sector") or m.get("sector") or theme
    layers, decisions, comps = [], [], {}
    seen: set = set()
    wide = {str(s) for b in dive.get("layers") or [] for s in b.get("company_wide") or []} | {str(x.get("symbol") if isinstance(x, dict) else x)
                                                                                             for x in dive.get("company_wide") or []}
    for i, b in enumerate(dive.get("layers") or []):
        lname = str(b.get("layer") or "Other")
        lid = layer_id(lname)
        layers.append(LayerDef(id=lid, name=lname, role="core", family=family_of_layer(lname, name), definition=str(b.get("description") or ""), order=i))
        for r in b.get("companies") or []:
            s = str(r.get("symbol") or "")
            if not s or s in seen:
                continue
            seen.add(s)
            ev = str(r.get("evidence") or (r.get("theme") or {}).get("evidence") or "")
            words = str(r.get("what") or "")
            evidence = [Evidence(kind="description_quote", text=words)] if ev == "description_verified" and words else \
                [Evidence(kind="industry_code", text=" / ".join(r.get("industry") or []))] if ev == "industry_code_supported" else \
                [Evidence(kind="index_list", text="named in the theme's list")] if ev == "list_supported" else []
            if r.get("adjacent"):
                role = "adjacent"
            elif s in wide:
                role = "conglomerate_segment"
            elif r.get("status") == "unverified" or r.get("off_layer") or r.get("layer_other"):
                role = "unconfirmed"
            else:
                role = "core"
            conf = "high" if ev == "description_verified" else "medium" if ev in ("industry_code_supported", "list_supported") else "low"
            why = str((r.get("theme") or {}).get("why") or "")
            decisions.append(MembershipDecision(symbol=s, role=role, layer_id=lid, confidence=conf, evidence=evidence, reasons=[why] if why else [],
                                                decided_by="rule:v1-map", stage_version=versions.version("membership")))
            p = r.get("parent") if isinstance(r.get("parent"), dict) else None
            comps[s] = Company(symbol=s, region=region, name=str(r.get("name") or s), industry_path=[str(x) for x in r.get("industry") or []],
                               listing=Listing(status="delisted" if r.get("delisted") else "listed"),
                               parent=Parent(symbol=str(p["parent"]), pct=p.get("pct")) if p and p.get("parent") else None)
    for x in dive.get("too_small") or []:
        s = str(x.get("symbol") or "") if isinstance(x, dict) else ""
        if s and s not in seen:
            seen.add(s)
            decisions.append(MembershipDecision(symbol=s, role="excluded", confidence="high", reasons=[str(x.get("why") or "under the size floor")],
                                                decided_by="rule:v1-map"))
            comps[s] = Company(symbol=s, region=region, name=str(x.get("name") or s))
    mem = Membership(theme_id=theme_id_of(m.get("_library") or name), region=region, name=name, layers=layers, decisions=decisions)
    from .hashing import content_hash
    return mem.model_copy(update={"hash": content_hash(mem)}), comps


def segments_from(seg_list) -> list[Segment]:
    """A company's stored segments (theme_data Sources.segments: [{name, share_pct}] or names) as contract Segments."""
    out = []
    for x in seg_list or []:
        if isinstance(x, dict) and x.get("name"):
            v = x.get("share_pct")
            out.append(Segment(name=str(x["name"]), share_pct=float(v) if isinstance(v, (int, float)) else None, source_ref=SourceRef(kind="deepdive")))
        elif isinstance(x, str) and x.strip():
            out.append(Segment(name=x.strip()))
    return out
