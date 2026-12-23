"""R211: a US company's own industry measures: the ones its US lens asks (theme_engine/lens/us.json), worked out from the lines it files with the SEC
(figures/us_lines, no AI) and read from its earnings release (intel/us_release), each with its source and period.

- `worked(inputs, family)`: every measure with a `calc`, for each stored quarter its lines allow, in worked.Work's shape (its arithmetic said by the
  same pages and the same rules as an Indian company's). `calc`: {"how", "a", "b", "words"}:
  share (a over b, the quarter's), ttm (the last four quarters' a over b), ttm_x (as a multiple), ttm_sum, year (the year's, as a 10-K states them),
  growth (against the same quarter a year before), rate (four times the quarter's a over the average of b at its two ends), days (a over a day of b),
  turns (four times a over b), minus, level, stock (one balance over another), stock_x, cover (a over the last four quarters' b), and `of` / `over`,
  worked out from a figure of the release (its growth on its own year-ago figure; revenue over it).
- `with_release(fig, inputs, family)`: the release's figures into the company's own (CompanyFigures.ops.kpis), as FigureValues dated and sourced.
- a figure the company states comes before one worked out here for the same quarter (worked.applied's rule).

A formula one of whose lines is not filed for the period gives nothing. Pure: the inputs passed in only."""
from __future__ import annotations

from datetime import date

from ...theme_engine.contracts import CompanyFigures, FigureValue, Period, SourceRef
from ...theme_engine.lens import library as lens
from . import worked as W

STALE_DAYS = 200                 # a worked-out measure whose last quarter is this far behind the company's latest is not its latest figure
# a line made of others: name -> how it is had from a quarter's record
MADE = {
    "gross": lambda f: f.q("gross_profit") if f.q("gross_profit") is not None else _less(f.q("revenue"), f.q("cost_of_sales")),
    "operating_costs": lambda f: _less(f.q("revenue"), f.q("operating_income")),
    "fcf": lambda f: _less(f.q("cfo"), abs(f.q("capex"))) if f.q("capex") is not None else None,
    "returned": lambda f: _plus(f.q("dividends"), f.q("buybacks")),
    "bank_revenue": lambda f: W._sum(f.q("net_interest"), f.q("other_income_bank")),
    "uw_costs": lambda f: W._sum(f.q("dac"), f.q("uw_other")),
    "claims_costs": lambda f: W._sum(f.q("claims"), f.q("dac"), f.q("uw_other")),
    "liquid": lambda f: f.b("cash") + (f.b("current_investments") or 0.0) if f.b("cash") is not None else None,
    "capital": lambda f: W._sum(f.b("equity"), f.b("debt")),
    "loans": lambda f: f.b("loans_gross") if f.b("loans_gross") is not None else f.b("advances"),
    "loans_gross": lambda f: f.b("loans_gross") if f.b("loans_gross") is not None else _plus_if(f.b("advances"), f.b("allowance")),
    # an insurer files its general costs as "general and administrative"; the running costs of any other company are selling and administrative
    "sga": lambda f: f.q("sga") if f.q("sga") is not None else _plus_if(f.q("ga"), f.q("sm")) if f.q("sm") is not None else f.q("ga"),
    "ad_revenue": lambda f: None, "content": lambda f: None, "rental_revenue": lambda f: None,
}


def _less(a, b):
    return a - b if a is not None and b is not None else None


def _plus(a, b):
    return (a or 0.0) + (b or 0.0) if a is not None or b is not None else None


def _plus_if(a, b):
    return a + b if a is not None and b is not None else None


def value(f: "W.Filing", name: str) -> float | None:
    """A line, a balance, a count or one made of them, of one stored quarter."""
    if name in MADE:
        return MADE[name](f)
    for got in (f.q(name), f.b(name), W._n((f.d.get("count") or {}).get(name))):
        if got is not None:
            return got
    return None


def _four(rows: dict[str, "W.Filing"], f: "W.Filing", name: str) -> float | None:
    """A flow's last four quarters to `f`'s end, or None when one is not filed."""
    got = [f] + [W._before(rows, f, n) for n in (1, 2, 3)]
    vs = [value(g, name) if g is not None else None for g in got]
    return sum(vs) if all(v is not None for v in vs) else None


def _point(f: "W.Filing", v: float, months: int | None, words: tuple, parts: tuple) -> "W.Point":
    return W.Point(v, f.end, months, words, parts, f.source, f.basis)


def calc(c: dict, f: "W.Filing", rows: dict[str, "W.Filing"], unit: str) -> "W.Point | None":
    """One quarter's figure by a measure's `calc`, with its arithmetic, or None."""
    how, a, b = c["how"], c.get("a"), c.get("b")
    say = [str(x) for x in c.get("words") or []]
    first = say[0] if say else ""
    second = say[1] if len(say) > 1 else ""
    m = f.money

    def ratio(x, y, k, of, months, tail=""):
        return _point(f, x / y * k, months, (f"{first} ", f" over {of} ", tail), ((first, x, m), (of, y, m))) if x is not None and y and y > 0 else None
    if how == "share":
        return ratio(value(f, a), value(f, b), 100, second, 3)
    if how == "stock":
        return ratio(value(f, a), value(f, b), 100, second, None)
    if how == "stock_x":
        return ratio(value(f, a), value(f, b), 1, second, None)
    if how in ("ttm", "ttm_x"):
        return ratio(_four(rows, f, a), _four(rows, f, b), 100 if how == "ttm" else 1, second, 12, " (four quarters)")
    if how == "ttm_sum":
        x = _four(rows, f, a)
        return _point(f, x, 12, (f"{first} ", ""), ((first, x, m),)) if x is not None else None
    if how == "year":
        x, y = f.year(a), f.year(b)
        return _point(f, x / y * 100, 12, (f"The year's {first[:1].lower() + first[1:]} ", " over its revenue ", ""), ((first, x, m), ("Revenue", y, m))) if x and y else None
    if how == "growth":
        was = W._before(rows, f, 4)
        x, y = value(f, a), value(was, a) if was else None
        return _point(f, (x / y - 1) * 100, 3, (f"{first} ", ", against ", " a year before"), ((first, x, m), ("A year before", y, m))) if x is not None and y and y > 0 else None
    if how == "rate":
        was = W._before(rows, f, 1)
        x, y0, y1 = value(f, a), value(was, b) if was else None, value(f, b)
        return _point(f, x * 4 / ((y0 + y1) / 2) * 100, 3, (f"{first} ", f" over {second} (opening ", ", closing ", "), a year's rate"),
                      ((first, x, m), ("Opening balance", y0, m), ("Closing balance", y1, m))) if x is not None and y0 and y1 else None
    if how == "days":
        x, y = value(f, a), value(f, b)
        return _point(f, x / (y * 4) * 365, None, (f"{first} ", f" over {second} (the quarter's ", ")"), ((first, x, m), (second, y, m))) if x is not None and y and y > 0 else None
    if how == "turns":
        x, y = value(f, a), value(f, b)
        return _point(f, x * 4 / y, None, (f"{first} ", f" a quarter, four times over, over {second} ", ""), ((first, x, m), (second, y, m))) if x and y and y > 0 else None
    if how == "cover":
        x, y = value(f, a), _four(rows, f, b)
        return ratio(x, y, 1, second, None)
    if how == "minus":
        x, y = value(f, a), value(f, b)
        return _point(f, x - y, None, (f"{first} ", f" less {second} ", ""), ((first, x, m), (second, y, m))) if x is not None and y is not None else None
    if how == "level":
        x = value(f, a)
        return _point(f, x, None, (f"{first} ", ""), ((first, x, m if unit.startswith("$") else unit),)) if x is not None else None
    return None


def _release_points(inputs: dict, key: str) -> list[dict]:
    kc = inputs.get("kpi_collect") if isinstance(inputs.get("kpi_collect"), dict) else {}
    return [p for p in (kc.get("series") or {}).get(key) or [] if isinstance(p, dict) and W._n(p.get("v")) is not None and p.get("end")]


def _from_release(c: dict, inputs: dict, rows: dict[str, "W.Filing"], unit: str) -> list["W.Point"]:
    """`of`: a release figure's change on its own year-ago figure; `over`: a line of the quarter over a release figure of the same quarter."""
    ms = lens.us_data()["measures"]
    pts = {str(p["end"])[:10]: p for p in _release_points(inputs, c["b"] if c["how"] == "over" else c["a"])}
    out = []
    for e, p in sorted(pts.items()):
        d = date.fromisoformat(e)
        src = SourceRef(kind="document_read", ref=str((p.get("source") or {}).get("url") or ""), as_of=str((p.get("source") or {}).get("at") or "")[:10] or None)
        if c["how"] == "of":
            m = ms[c["a"]]
            was = next((x for k, x in pts.items() if abs((d - date.fromisoformat(k)).days - 365) <= 8), None)
            if was and was["v"] > 0:
                out.append(W.Point((p["v"] / was["v"] - 1) * 100, e, 3, (f"{m['name']} ", ", against ", " a year before"),
                                   ((m["name"], p["v"], m["unit"]), ("A year before", was["v"], m["unit"])), src))
        else:
            f = next((g for k, g in rows.items() if abs((date.fromisoformat(k) - d).days) <= 27), None)
            x = value(f, c["a"]) if f is not None else None
            if x is not None and p["v"] > 0:
                out.append(W.Point(x / p["v"] * 100, f.end, 3, (f"{c['words'][0]} ", f" over {c['words'][1]} ", ""),
                                   ((c["words"][0], x, f.money), (ms[c["b"]]["name"], p["v"], ms[c["b"]]["unit"])), src))
    return out


def worked(inputs: dict, family: str) -> dict[str, "W.Work"]:
    """{measure: Work} of the family's measures its filed lines allow, each point within the measure's plausible range. Never raises."""
    out: dict[str, W.Work] = {}
    try:
        d = lens.us_data()
        fam = d["families"].get(family) or {}
        rows = W._basis(W.filings(inputs), "main")
        for key in [*fam.get("core", []), *fam.get("more", [])]:
            m = d["measures"][key]
            c = m.get("calc")
            if not c:
                continue
            pts = _from_release(c, inputs, rows, m["unit"]) if c["how"] in ("of", "over") else \
                [p for _e, f in sorted(rows.items()) if (p := calc(c, f, rows, m["unit"])) is not None]
            lo, hi = m["range"]
            pts = [p for p in pts if lo <= p.value <= hi]
            if pts:
                out[key] = W.Work(key, m["unit"], pts)
        # a line the company stopped filing leaves a measure of long ago (GE's cost of sales ends in 2024): not its latest figure
        last = max([*rows, str((inputs.get("kpi_collect") or {}).get("own") or "")[:10]], default="")
        out = {k: w for k, w in out.items() if not last or (date.fromisoformat(last) - date.fromisoformat(w.points[-1].end)).days <= STALE_DAYS}
    except Exception as e:                      # a measure that can't be worked out is a gap, never a failed build
        print("us measures: not worked out:", inputs.get("symbol"), type(e).__name__, str(e)[:120])
    return out


def points(sym: str, stored: dict, family: str) -> dict[str, dict[str, float]]:
    """{measure: {"YYYY-MM": value}} of one company's stored lines and release, for the family's median quarter by quarter (figures/sector.peer_history):
    as its release states it, else worked out. {} when neither is stored."""
    inputs = {"region": "US", "symbol": sym, "filed": stored.get("filed"), "kpi_collect": stored.get("kpi_collect")}
    out = {k: {p.end[:7]: round(p.value, 4) for p in w.points} for k, w in worked(inputs, family).items()}
    ms = lens.us_data()["measures"]
    for k in (lens.us_data()["families"].get(family) or {}).get("core", []) + (lens.us_data()["families"].get(family) or {}).get("more", []):
        lo, hi = ms[k]["range"]
        for p in _release_points(inputs, k):
            if lo <= p["v"] <= hi:
                out.setdefault(k, {})[str(p["end"])[:7]] = float(p["v"])
    return out


def with_release(fig: CompanyFigures, inputs: dict, family: str) -> CompanyFigures:
    """`fig` with the measures the company's earnings release states, each dated by its quarter's end and sourced to the release."""
    kc = inputs.get("kpi_collect") if isinstance(inputs.get("kpi_collect"), dict) else {}
    fam = lens.us_data()["families"].get(family) or {}
    asked = {*fam.get("core", []), *fam.get("more", [])}
    ops = dict(fig.ops.kpis)
    for m in kc.get("measures") or []:
        if not isinstance(m, dict) or m.get("key") not in asked or W._n(m.get("v")) is None or not m.get("end"):
            continue
        src = m.get("source") or {}
        months = {"quarter": 3, "year": 12}.get(str(m.get("span")))
        ops[m["key"]] = FigureValue(key=m["key"], value=float(m["v"]), unit=str(m.get("unit") or ""), period=Period(label=str(m.get("label") or ""), end=str(m["end"])[:10], months=months),
                                    source=SourceRef(kind="document_read", ref=str(src.get("url") or ""), as_of=str(src.get("at") or "")[:10] or None),
                                    flags=[f"from its earnings release filed on {str(src.get('at') or '')[:10]}", f"as stated: {m.get('quote') or m.get('stated') or ''}"[:300]])
    return fig.model_copy(update={"ops": fig.ops.model_copy(update={"kpis": dict(sorted(ops.items()))})})
