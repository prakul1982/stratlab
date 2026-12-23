"""C: the families' baselines for "What most investors miss" (company plan 5.2): for every compared measure of rules.json, the family's
median, p10 and p90 over the companies of the family, with n and the period it is of.

- What: each family company's measures are worked out by the checks' own `flags.rules.statement_measures` over its statements, built
  from its stored page facts (and its kept long piece when there is one) by the same `figures/long.statements` the company's model uses,
  so the company and its family are measured alike (X4). Only companies whose window ends within 15 months of the family's most common
  end are kept, so a family's figure is of one period basis.
- Rules: fewer than rules.json's baseline_min_n companies (8) is no comparison: the entry is kept with its n and no median (the flag says
  "no industry comparison"). The median is the theme engine's one writer of a median (model/aggregates.median), its p10 and p90 that
  module's own percentile rule.
- When: weekly, in the theme re-check job's idle turn (intel/theme_recheck.Job.tick, leader only, inside the memory guard's turn), one
  family of one market a turn (`tick`). Its members are the stored screens index's companies whose industry places them in the family
  (family.by_industry, industries.json), the largest MAX_MEMBERS by market value, each read from the stored public page (never a source).
- Where: the shared store, kind "company:baselines", one entry a market ({"families": {family: {"measures", "built_at", "members"}}}),
  a few KB. `stored(region)` reads it for a build; nothing is kept in memory between builds.
Nothing raises: a family that cannot be built keeps its last entry."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Callable

KIND = "company:baselines"
STATE_KEY = "company:baselines:state"
EVERY_DAYS = 7
MAX_MEMBERS = 150
MARKETS = ("IN", "US")
SAME_BASIS_DAYS = 456
COMPARED = ("cfo_to_profit_5y", "receivable_days_change_3y", "inventory_days_change_3y", "other_income_share_5y", "tax_rate_5y", "cwip_share",
            "share_count_growth_5y")
# cdeck5b (phase 5): the measures the annual report's read gives (flags/rules.annual_measures over flags/annual/extract.stored), for the
# family companies whose report is read
COMPARED_ANNUAL = ("contingent_share_of_net_worth", "capitalised_share_of_borrowing_costs", "cwip_over_3y_share")


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(timezone.utc)


def member_measures(region: str, sym: str, facts: dict | None, piece: dict | None = None, family: str = "", annual=None) -> dict[str, tuple]:
    """{measure: (value, end date, end label)} of one family company, from its stored page facts (and kept long piece), and from its
    annual report's read when there is one (`annual`, an AnnualReport: its measures on the same statements, cdeck5b)."""
    from .. import family as F
    from ..figures import long as L
    from ..flags import rules as RL
    from . import ratios as R
    if not isinstance(facts, dict) and not isinstance(piece, dict):
        return {}
    inputs = {"region": region, "symbol": sym, "page_facts": facts if isinstance(facts, dict) else None}
    if isinstance(piece, dict):
        inputs["long_piece"] = piece
    lender = F.is_lender(family, facts if isinstance(facts, dict) else None)
    try:
        st, _g = L.statements(inputs, lender, [])
        ms = RL.statement_measures(st, R.compute(st, lender), lender)
        if annual is not None:
            ms = {**ms, **RL.annual_measures(annual, st)}
    except Exception as e:                           # a page that cannot be read is left out, never a failed family
        print("company baselines: measures not read:", region, sym, type(e).__name__, str(e)[:100])
        return {}
    return {k: (m.value, m.end_date, m.end) for k, m in ms.items() if (k in COMPARED or k in COMPARED_ANNUAL) and m.value is not None}


def _apart(a: str | None, b: str | None) -> int:
    from datetime import date
    try:
        return abs((date.fromisoformat(str(a)[:10]) - date.fromisoformat(str(b)[:10])).days)
    except (TypeError, ValueError):
        return 10 ** 6


def aggregate(family: str, per: dict[str, dict[str, tuple]], min_n: int | None = None) -> dict[str, dict]:
    """{measure: {measure, median, p10, p90, n, end, end_label, members}} over the family companies' measures (`per`: symbol -> their
    member_measures), on one period basis (the most common end, those within 15 months of it); n under min_n keeps no figure."""
    from ...theme_engine.contracts import FigureValue
    from ...theme_engine.model import aggregates
    from ..flags import rules as RL
    min_n = min_n if min_n is not None else int(RL.load().get("baseline_min_n") or 8)
    out = {}
    for mid in COMPARED + COMPARED_ANNUAL:
        got = {s: v[mid] for s, v in per.items() if mid in v and v[mid][1]}
        if not got:
            continue
        ends: dict[str, int] = {}
        for _v, end, _l in got.values():
            ends[end] = ends.get(end, 0) + 1
        mode = max(ends.items(), key=lambda kv: (kv[1], kv[0]))[0]
        keep = {s: x for s, x in got.items() if _apart(x[1], mode) <= SAME_BASIS_DAYS}
        label = next((x[2] for x in keep.values() if x[1] == mode), "")
        row = {"measure": mid, "n": len(keep), "end": mode, "end_label": label, "members": sorted(keep)[:MAX_MEMBERS], "source": "page"}
        if len(keep) >= min_n:
            vals = {s: FigureValue(key=mid, value=float(x[0]), state="ok") for s, x in keep.items()}
            a = aggregates.median(f"family:{family}", mid, vals)
            xs = sorted(float(x[0]) for x in keep.values())
            row.update(median=a.value, p10=aggregates._pct(xs, 0.10), p90=aggregates._pct(xs, 0.90))
        out[mid] = row
    return out


def members(region: str, family: str, rows: list[dict] | None = None, most: int = MAX_MEMBERS) -> list[str]:
    """The stored screens index's companies placed in the family by their industry, largest market value first."""
    from .. import family as F
    if rows is None:
        from ...intel import routes
        rows = routes.index_rows(region) or []
    got = []
    for r in rows:
        if not isinstance(r, dict) or not r.get("symbol"):
            continue
        fam = F.by_industry([x for x in (r.get("sector"), r.get("industry")) if x], region)
        if fam and fam[0] == family:
            got.append((-(float(r.get("market_cap") or 0)), str(r["symbol"])))
    return [s for _c, s in sorted(got)[:most]]


def build_family(region: str, family: str, rows: list[dict] | None = None, read_facts: Callable[[str], dict | None] | None = None,
                 read_piece: Callable[[str], dict | None] | None = None, now: datetime | None = None,
                 read_annual: Callable[[str], object] | None = None) -> dict:
    """One family's baseline entry ({"measures", "built_at", "members", "region"}), from the stored pages of its companies (and, cdeck5b,
    their annual reports' reads: `read_annual(sym)`, by default the stored read of an Indian company)."""
    if read_annual is None and region == "IN" and read_facts is None:
        from ..flags.annual import extract as AR

        def read_annual(sym):
            return AR.stored(region, sym)
    if read_facts is None:
        from ...intel import routes

        def read_facts(sym):
            f = routes.public_facts(region, sym) if callable(routes.public_facts) else None
            return f if isinstance(f, dict) else None
    per = {}
    syms = members(region, family, rows)
    for sym in syms:
        try:
            facts = read_facts(sym)
            piece = read_piece(sym) if callable(read_piece) else None
            annual = read_annual(sym) if callable(read_annual) else None
        except Exception as e:
            print("company baselines: page not read:", region, sym, type(e).__name__, str(e)[:100])
            continue
        got = member_measures(region, sym, facts, piece, family, annual)
        if got:
            per[sym] = got
    return {"region": region, "measures": aggregate(family, per), "members": len(per), "listed": len(syms),
            "built_at": _now(now).isoformat(timespec="minutes")}


def stored(region: str) -> dict | None:
    """The market's baselines as stored ({"families": {...}}); None when none is stored or the store cannot be read."""
    try:
        from ... import computed
        got = computed.get(KIND, [region], count=False)
        v = (got or {}).get("value") if isinstance(got, dict) and "value" in got else got
        return v if isinstance(v, dict) and isinstance(v.get("families"), dict) else None
    except Exception as e:
        print("company baselines: not read:", region, type(e).__name__, str(e)[:100])
        return None


def keep(region: str, family: str, entry: dict, get=None, put=None) -> bool:
    from ... import computed
    cur = (get or stored)(region) or {"families": {}}
    fams = dict(cur.get("families") or {})
    fams[family] = entry
    return (put or (lambda v: computed.put(KIND, [region], v, label=f"{region}: family baselines", region=region) is not None))(
        {"families": dict(sorted(fams.items()))})


def _families(region: str = "IN") -> list[str]:
    from ...theme_engine.lens import library
    return sorted(library.load_us() if region == "US" else library.load())             # R211: a US company's families are the US lenses'


def _load_state() -> dict:
    try:
        from ... import db
        v = json.loads(db.get_setting(STATE_KEY) or "null")
    except Exception:
        v = None
    return v if isinstance(v, dict) else {}


def _save_state(st: dict) -> None:
    from ... import db
    db.set_setting(STATE_KEY, json.dumps(st, separators=(",", ":")))


def next_due(st: dict, now: datetime, families: list[str] | None = None) -> tuple[str, str] | None:
    """The (market, family) whose baseline is oldest and more than EVERY_DAYS old (never built first); None when all are fresh."""
    done = st.get("done") or {}
    cut = now - timedelta(days=EVERY_DAYS)
    best = None
    for region in MARKETS:
        for fam in families if families is not None else _families(region):
            at = done.get(f"{region}:{fam}")
            try:
                when = datetime.fromisoformat(at) if at else None
            except ValueError:
                when = None
            if when is not None and when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            if when is not None and when > cut:
                continue
            k = (when.isoformat() if when else "", region, fam)
            if best is None or k < best:
                best = k
    return (best[1], best[2]) if best else None


def due(now: datetime | None = None) -> bool:
    return next_due(_load_state(), _now(now)) is not None


def tick(now: datetime | None = None, rows_of=None, read_facts=None) -> dict:
    """One idle turn: one family of one market built and kept ({"built": "IN:cement", "n": members}); {} when none is due. Never raises."""
    now = _now(now)
    try:
        st = _load_state()
        got = next_due(st, now)
        if not got:
            return {}
        region, fam = got
        rows = rows_of(region) if callable(rows_of) else None
        entry = build_family(region, fam, rows, read_facts, now=now)
        keep(region, fam, entry)
        done = dict(st.get("done") or {})
        done[f"{region}:{fam}"] = now.isoformat(timespec="minutes")
        st["done"] = done
        _save_state(st)
        return {"built": f"{region}:{fam}", "n": entry.get("members", 0)}
    except Exception as e:
        print("company baselines: not built:", type(e).__name__, str(e)[:120])
        return {}
