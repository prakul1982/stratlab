"""The stored company flag sets (company plan 5.4, phase 4; research pick 3): a few KB a company, read by the theme roll-up ("which
companies in this theme carry these", theme_engine/model/rollup.py) and the Portfolio X-ray (xray.flags_and_themes), so neither ever reads
a filing or builds a company model.

- What a set holds (`flag_set`): the company's published model's checks of the filings (every check run and printable: its id, name,
  group, period, standing, and whether it stands out, flags/rules.stands_out, the company deck's own rule), the positives that fired, a
  few figures over its last years for the theme's trends (EBITDA margin, sales, receivable, inventory and working-capital days, capital work
  in progress against fixed assets), and its "what changed" card(s) where the model carries them (CompanyModel.changes, phase 4).
- Where: the shared store (app/computed.py), kind KIND, key [region, symbol]: one entry a company, replaced when the company's publish
  pointer moves to another model. Never a held check (held checks never reach the model, X9).
- When: on a read (`stored`): the entry is used when it is of the model the publish pointer names; else the set is made from that
  stored model (the store's "engine:model" entry, never a source or a filing) and kept. A company with no published model has no set.
Never raises: a set that cannot be read or made is None, and its reader says the company has no deck built yet."""
from __future__ import annotations

from typing import Any, Callable

KIND = "company:flagset"
VERSION = 1
TREND_YEARS = 5
SUBJECT = "company"
TREND_LINES = ("sales", "receivable_days", "inventory_days", "wc_days", "ccc", "fixed_assets", "cwip")
TREND_RATIOS = ("ebitda_margin", "cwip_share")


def _points(xs) -> list[list]:
    """[[label, end, value], ...] of the last TREND_YEARS stated points (a blank year kept as a None value, so a window stays whole)."""
    out = []
    for p in list(xs)[-TREND_YEARS:]:
        out.append([p.label, p.end, round(float(p.value), 4)] if p is not None else None)
    while out and out[0] is None:
        out.pop(0)
    return [x if x is not None else [None, None, None] for x in out]


def trends_of(model) -> dict[str, list[list]]:
    """The company's own figures over its last years, as its checks read them (flags/rules.series, ratio_series: a part year or a year
    not comparable is a gap, never a value)."""
    from .flags import rules as RL
    st = model.statements
    out: dict[str, list[list]] = {}
    if not st.years:
        return out
    for line in TREND_LINES:
        pts = _points(RL.series(st, line))
        if any(p[2] is not None for p in pts):
            out[line] = pts
    for rid in TREND_RATIOS:
        pts = _points(RL.ratio_series(model.ratios, rid, st))
        if any(p[2] is not None for p in pts):
            out[rid] = pts
    return out


def flag_set(model, model_key: str = "") -> dict[str, Any]:
    """One company's flag set from its model (pure)."""
    from .flags import rules as RL
    rules = RL.by_id()
    h = model.header
    flags = []
    for f in model.flags:
        if f.state != "shown":
            continue
        r = rules.get(f.id) or {}
        flags.append({"id": f.id, "name": r.get("name") or f.id.replace("_", " "), "group": f.group, "kind": r.get("kind") or "",
                      "stands_out": bool(RL.stands_out(f, r)), "standing": f.standing, "period": f.period.label or "",
                      "end": f.period.end, "latest": RL.latest_fact(f)})
    positives = []
    for f in model.positives:
        r = rules.get(f.id) or {}
        if f.state == "shown" and RL.fired(f):
            positives.append({"id": f.id, "name": r.get("name") or f.id.replace("_", " "), "period": f.period.label or "",
                              "latest": RL.latest_fact(f)})
    return {"v": VERSION, "symbol": h.symbol, "region": h.region, "name": h.name, "family": h.family or model.lens.family or "",
            "unit": h.unit or "", "lender": bool(RL._lender(model)), "model_key": model_key, "built_at": h.built_at or "",
            "figures_as_of": h.figures_as_of, "checks_run": len(flags), "flags": flags, "positives": positives,
            "trends": trends_of(model), "changes": model.changes if isinstance(model.changes, dict) else None}


def standing_out(fs: dict | None) -> list[dict]:
    """The checks of a set that stand out (the company deck's headline rule)."""
    return [f for f in (fs or {}).get("flags") or [] if f.get("stands_out")]


# ---------- the store ----------
def _computed():
    from .. import computed
    return computed


def published_key(r: str, sym: str, store=None) -> str | None:
    """The model key the company's publish pointer names (its last build whose gates passed), or None."""
    from ..theme_engine import best
    if store is None:
        from ..theme_engine.store import Store
        store = Store()
    ptr = store.published(r, best._sid(sym, SUBJECT))
    return (ptr or {}).get("model_key") or None


def stored(r: str, sym: str, store=None, get: Callable | None = None, put: Callable | None = None) -> dict | None:
    """The company's flag set: the kept one when it is of the published model; else made from that stored model and kept; None when the
    company has no published model (no deck built yet) or it cannot be read. `get(region, sym)` / `put(region, sym, value)` stand in for
    the shared store (tests)."""
    try:
        sym = str(sym or "").upper()
        if store is None:
            from ..theme_engine.store import Store
            store = Store()
        key = published_key(r, sym, store)
        if not key:
            return None
        if get is None:
            def get(region, s):
                e = _computed().get(KIND, [region, s], count=False)
                return (e or {}).get("value") if isinstance(e, dict) else None
        got = get(r, sym)
        if isinstance(got, dict) and got.get("model_key") == key and got.get("v") == VERSION:
            return got
        raw = store.get_model(key)
        if raw is None:
            return None
        from .contracts import CompanyModel
        fs = flag_set(CompanyModel.model_validate(raw), key)
        if put is None:
            def put(region, s, v):
                _computed().put(KIND, [region, s], v, label=f"{s}: checks of the filings (flag set)", region=region)
        put(r, sym, fs)
        return fs
    except Exception as e:
        print("company flag set: not read:", r, sym, type(e).__name__, str(e)[:120])
        return None


def many(r: str, syms, store=None, get: Callable | None = None, put: Callable | None = None, most: int = 400) -> dict[str, dict]:
    """{symbol: flag set} of the companies that have one (at most `most` read, the order given)."""
    out: dict[str, dict] = {}
    if store is None:
        from ..theme_engine.store import Store
        store = Store()
    for s in list(dict.fromkeys(str(x).upper() for x in syms if x))[:most]:
        fs = stored(r, s, store, get, put)
        if fs is not None:
            out[s] = fs
    return out
