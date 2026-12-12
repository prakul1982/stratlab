"""B: sector operating KPIs, the profile chosen by the lens family (F7; lens185: sector_ops.profile_of picks the cement, realty or EPC profile
for chemicals, pharma and textiles, which is where implausible operating figures such as a 29,000 ARPOB came in).

The readers stay sector_ops' (read_profile over the filings index, never a network read); only the choice of profile is the family's, from
FAMILY_PROFILE (data). A family with no profile gets none, and no operating KPI is read for it. Each value is checked against its rule's
plausible range (sector_ops.RULES lo..hi): outside, state "check" (F7, P1)."""
from __future__ import annotations

from ..contracts import FigureValue, Ops, Period, SourceRef

FAMILY_PROFILE = {
    "airlines": "airline", "aviation": "airline",
    "hospitals": "hospital", "healthcare_services": "hospital",
    "cement": "cement", "building_materials_cement": "cement",
    "power": "power", "utilities": "power", "renewables": "power", "power_generation": "power",
    "payments": "payments",
    "hotels": "hotel", "hospitality": "hotel",
    "capital_goods": "epc", "epc": "epc", "defence": "epc", "construction": "epc", "engineering": "epc",
    "real_estate": "realty", "realty": "realty",
    "it_services": "it",
}


def profile_for(family: str) -> str | None:
    return FAMILY_PROFILE.get(str(family or "").strip().lower())


def kpi_value(key: str, fig: dict, region: str) -> FigureValue:
    from ...intel import metric_registry as registry
    from ...intel import sector_ops
    m = registry.BY_ID.get(key)
    v = fig.get("v")
    v = float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    rule = sector_ops.RULES.get(key)
    state, flags = ("ok" if v is not None else "unavailable"), []
    if v is not None and rule is not None and not (rule.lo <= v <= rule.hi):
        state, flags = "check", [f"F7: outside the measure's range {rule.lo:g} to {rule.hi:g}"]
    end = registry.period_end(fig.get("period")) or registry.period_end(fig.get("as_of"))
    # r3a (F8): the period's last day, never the first day of its last month; and its months where the period's words say them
    from .measures import SPAN_MONTHS, month_end
    end = month_end(end.year, end.month) if end else None
    words = str(fig.get("period") or "")
    months = next((SPAN_MONTHS[s] for w, s in (("Quarter to", "quarter"), ("Six months to", "half"), ("Nine months to", "nine_months"),
                                                 ("Year to", "year")) if words.startswith(w)), None)
    return FigureValue(key=key, value=v, unit={"pct": "%", "chg": "%", "x": "x"}.get(m.unit, m.unit) if m else "", period=Period(
        label=str(fig.get("period") or fig.get("as_of") or ""), end=end.isoformat() if end else None, months=months), state=state, flags=flags,
        source=SourceRef(kind="sector_ops", ref=str(fig.get("url") or fig.get("source") or ""), as_of=end.isoformat() if end else None))


def ops_for(family: str, symbols: list[str], region: str, passages) -> dict[str, Ops]:
    """{symbol: Ops} for the members of one family. `passages(symbols, query)`: the filings index reader (sector_ops.passages_reader)."""
    pid = profile_for(family)
    if pid is None or not symbols:
        return {s: Ops(profile=None, family=family or "") for s in symbols}
    from ...intel import sector_ops
    try:
        figs, _held = sector_ops.read_profile(pid, list(symbols), region, passages)
    except Exception as e:                    # a reader down is a data gap, never a build failure
        print("theme engine: operating figures not read:", pid, type(e).__name__, str(e)[:100])
        figs = {}
    return {s: Ops(profile=pid, family=family or "", kpis={k: kpi_value(k, f, region) for k, f in (figs.get(s) or {}).items() if isinstance(f, dict)})
            for s in symbols}
