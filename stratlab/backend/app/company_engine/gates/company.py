"""H: the company model's own checks, K1 to K10 (company plan section 7). A P0 blocks publishing; the grade is the theme engine's
(gates/run.grade: score = 100 - 3 x P1 - P2, any P0 an F). These grade the document's making, never the company.

Each check reads the built model and, where it needs the source, the stored inputs the model was built from, read again here on their
own (never through the model's own reading), so a wrong reading is caught rather than repeated:
- K1 (P0) statements reproduce: every year's sales, net profit, net worth, borrowings and cash from operations the model holds as a
  figure equals the stored source's value for that year (the long piece's or in-memory page's tables, else the stored page's years).
- K2 (P0) one basis per series: every statement line on the statements' basis, the standalone lines standalone, the quarters and every
  ratio on the same basis as the years.
- K3 (P0) period labels from period ends: each year's and quarter's label is its period end's month and year; a part year is "not
  comparable" and never the end of a growth window.
- K4 (P0) ratios come from model/ratios.py: every ratio, growth rate, quarter change and the seasonality strip works out again from
  the statements and quarters to the same values, states and flags.
- K5 (P1) restated years are marked: each restated year's figure carries both values.
- K6 (P0) peer set: a median only from min_peers or more peers with the measure (us211: every peer listed with
  figures is counted, a peer filing the same kind of accounts), the company never among its peers, the basis named; with too few, no median.
- K7 (P0) family-only measures: no EBITDA, working-capital days, ROCE, capex, debt/equity, debt/EBITDA, interest cover or EV/EBITDA
  for a lender or an insurer (rows.NOT_FOR_LENDERS and the statement lines that follow it); a family KPI counted ("ok") is inside its lens
  range (F7).
- K8 (P1) holdings add up: each quarter's categories add to 100 +/- 0.5 where the whole split is stated.
- K9 (P0) freshness: figures that predate the latest results filing are said so (header.figures_before).
- K10 (P1) a demerger or merger year breaks a series: the year is "not comparable" and no growth window spans it as "ok"."""
from __future__ import annotations

from datetime import date

from ...theme_engine.contracts import Finding, GateReport
from ...theme_engine.figures.rows import NOT_FOR_LENDERS
from ...theme_engine.gates.run import grade
from ...theme_engine.lens import library as lens
from .. import family as F
from .. import identity
from ..contracts import CompanyModel
from ..figures import long as L
from ..model import ratios as R

K1_TOLERANCE = 1e-6
HOLDING_TOLERANCE = 0.5
HOLDING_SPLIT = ("promoter", "fii", "dii", "public")          # a quarter with these stated is a whole split (K8)
LENDER_RATIO_NA = R.LENDER_NA
VALUATION_NOT_FOR_LENDERS = ("ev_ebitda",)


def _f(code: str, sev: str, subject: str, message: str, refs=()) -> Finding:
    return Finding(code=code, severity=sev, subject=subject, message=message, refs=list(refs))


def _lender(m: CompanyModel, inputs: dict | None) -> bool:
    pf = (inputs or {}).get("page_facts") if isinstance((inputs or {}).get("page_facts"), dict) else None
    return F.is_lender(m.header.family, pf)


# ---------- K1 ----------
def source_values(inputs: dict) -> dict[tuple[str, str], float]:
    """{(year label, line): the stored source's value} of the K1 lines, read from the inputs on their own."""
    origin, piece = L.pick(inputs)
    out = {}
    if piece is not None:
        tables = piece.get("tables") if isinstance(piece.get("tables"), dict) else piece
        years, keys, _raw = L._years_and_keys(tables.get("pl"))
        vals, _labels = L.table_values(tables, keys)
        for line in L.K1_LINES:
            for y, v in zip(years, vals.get(line) or []):
                if v is not None:
                    out[(y.label, line)] = float(v)
        return out
    pf = inputs.get("page_facts") if isinstance(inputs.get("page_facts"), dict) else {}
    raw = {"sales": "sales", "profit": "profit", "net_worth": "worth", "borrowings": "debt", "cfo": "cfo"}
    for y in L.page_rows(pf)[0]:          # sweep198: the page's rows on one basis, as the statements read them
        yc = L.year_of(y.get("year"))
        if yc is None:
            continue
        for line, k in raw.items():
            v = y.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out[(yc.label, line)] = float(v)
    return out


def k1(m: CompanyModel, inputs: dict | None) -> list[Finding]:
    if inputs is None:
        return []
    src = source_values(inputs)
    out = []
    for line in L.K1_LINES:
        for fv in m.statements.lines.get(line) or []:
            if fv.value is None:
                continue
            want = src.get((fv.period.label, line))
            if want is None:
                out.append(_f("K1", "P0", m.header.symbol, f"{line} {fv.period.label}: {fv.value:g} is not in the stored source", [line]))
            elif abs(want - fv.value) > K1_TOLERANCE * max(1.0, abs(want)):
                out.append(_f("K1", "P0", m.header.symbol, f"{line} {fv.period.label}: {fv.value:g} where the stored source says {want:g}", [line]))
    return out


# ---------- K2 ----------
def k2(m: CompanyModel) -> list[Finding]:
    st, out = m.statements, []
    mixed = sorted({line for line, fvs in st.lines.items() for fv in fvs if fv.basis != st.basis})
    if mixed:
        out.append(_f("K2", "P0", m.header.symbol, f"lines not on the statements' {st.basis} basis: {', '.join(mixed)}", mixed))
    off = sorted({line for line, fvs in st.standalone.items() for fv in fvs if fv.basis != "standalone"})
    if off:
        out.append(_f("K2", "P0", m.header.symbol, f"standalone lines on another basis: {', '.join(off)}", off))
    if st.basis == "standalone" and st.standalone:
        out.append(_f("K2", "P0", m.header.symbol, "standalone statements with a second standalone series beside them"))
    if m.quarterly.quarters and st.years and m.quarterly.basis != st.basis:
        out.append(_f("K2", "P0", m.header.symbol, f"quarters on the {m.quarterly.basis} basis beside years on the {st.basis} basis"))
    rb = sorted({rid for rid, fv in m.ratios.values.items() if fv.basis != st.basis}
                | {rid for rid, fvs in m.ratios.series.items() for fv in fvs if fv.basis != st.basis and rid != "roa"})
    if rb:
        out.append(_f("K2", "P0", m.header.symbol, f"ratios on another basis than the statements: {', '.join(rb)}", rb))
    return out


# ---------- K3 ----------
def _label(end: str | None) -> str | None:
    try:
        return date.fromisoformat(str(end)).strftime("%b %Y")
    except (TypeError, ValueError):
        return None


def k3(m: CompanyModel) -> list[Finding]:
    st, out, sym = m.statements, [], m.header.symbol
    for y in st.years:
        if _label(y.end) != y.label:
            out.append(_f("K3", "P0", sym, f"year {y.label!r} is not its period end's month and year ({y.end})"))
    labels = [y.label for y in st.years]
    for line, fvs in st.lines.items():
        if [fv.period.label for fv in fvs] != labels[:len(fvs)] or len(fvs) != len(labels):
            out.append(_f("K3", "P0", sym, f"{line}: its years are not the statements' years", [line]))
    nc = {n.year for n in st.not_comparable}
    part = [y.label for y in st.years if y.months not in (None, 12) and y.label not in nc]
    if part:
        out.append(_f("K3", "P0", sym, f"part years not marked not comparable: {', '.join(part)}"))
    for rid, fv in m.ratios.values.items():
        if fv.usable() and any(lab in fv.period.label for lab in nc) and ("cagr" in rid or "growth" in rid):
            out.append(_f("K3", "P0", sym, f"{rid}: a growth window ending on a not-comparable year is counted", [rid]))
    for q in m.quarterly.quarters:
        if q.state == "ok" and _label(q.period_end) != q.label:
            out.append(_f("K3", "P0", sym, f"quarter {q.label!r} is not its period end's month and year ({q.period_end})"))
    return out


# ---------- K4 ----------
def k4(m: CompanyModel, inputs: dict | None = None) -> list[Finding]:
    from ...theme_engine import hashing
    lender = _lender(m, inputs)
    breaks = [m.header.demerger_on] if m.header.demerger_on else []
    roa = (m.ratios.series.get("roa") or [None])[0]
    again = R.compute(m.statements, lender, breaks, stated={"roa": roa} if roa is not None else None)
    out, sym = [], m.header.symbol
    for rid in sorted(set(again.values) | set(m.ratios.values)):
        a, b = again.values.get(rid), m.ratios.values.get(rid)
        if a is None or b is None or hashing.content_hash(a) != hashing.content_hash(b):
            out.append(_f("K4", "P0", sym, f"{rid} is not what model/ratios.py works out from the statements", [rid]))
    for rid in sorted(set(again.series) | set(m.ratios.series)):
        a, b = again.series.get(rid), m.ratios.series.get(rid)
        if a is None or b is None or hashing.content_hash(a) != hashing.content_hash(b):
            out.append(_f("K4", "P0", sym, f"{rid} by year is not what model/ratios.py works out from the statements", [rid]))
    qs = m.quarterly.quarters
    if hashing.content_hash(R.quarter_changes(qs)) != hashing.content_hash(qs):
        out.append(_f("K4", "P0", sym, "the quarters' changes on the year are not model/ratios.py's"))
    fye = m.header.fye_month or 3
    if hashing.content_hash(R.seasonality(qs, fye)) != hashing.content_hash(m.quarterly.seasonality):
        out.append(_f("K4", "P0", sym, "the seasonality strip is not model/ratios.py's"))
    return out


# ---------- K5 ----------
def k5(m: CompanyModel) -> list[Finding]:
    out = []
    for rs in m.statements.restated:
        fv = next((x for x in m.statements.lines.get(rs.line) or [] if x.period.label == rs.year), None)
        if fv is not None and not any(f.startswith("restated") for f in fv.flags):
            out.append(_f("K5", "P1", m.header.symbol, f"{rs.line} {rs.year} was restated and is not marked with both values", [rs.line]))
    return out


# ---------- K6 ----------
def k6(m: CompanyModel) -> list[Finding]:
    p, sym, out = m.peers, m.header.symbol, []
    if any(x.symbol == sym for x in p.members):
        out.append(_f("K6", "P0", sym, "the company is in its own peer set"))
    if (p.members or p.aggregates) and not p.basis:
        out.append(_f("K6", "P0", sym, "the peer set's basis is not named"))
    # us211: every peer listed is counted (model/peers): the set itself holds only companies that file the same kind of accounts
    with_figs = sorted(x.symbol for x in p.members if any(fv.usable() for fv in x.figures.values()))
    if p.aggregates and (not p.enough or len(with_figs) < p.min_peers):
        out.append(_f("K6", "P0", sym, f"a peer median from {len(with_figs)} peers with figures; {p.min_peers} are needed"))
    if p.enough and len(with_figs) < p.min_peers:
        out.append(_f("K6", "P0", sym, f"said enough peers with {len(with_figs)} of {p.min_peers}"))
    if p.family and p.family != m.header.family:
        out.append(_f("K6", "P0", sym, f"peers of the {p.family} family for a company of the {m.header.family or 'unplaced'} family"))
    for a in p.aggregates.values():
        bad = sorted(s for s in a.members if s == sym or s not in with_figs)
        if bad:
            out.append(_f("K6", "P0", sym, f"{a.id}: counts {', '.join(bad)}, not among the peers listed with figures", bad))
        if a.method == "median" and int(a.n or 0) < p.min_peers:
            out.append(_f("K6", "P0", sym, f"{a.id}: a median of {a.n} peers; {p.min_peers} are needed"))
    return out


# ---------- K7 ----------
LENDER_LINES = L.LENDER_NA_LINES


def k7(m: CompanyModel, inputs: dict | None = None) -> list[Finding]:
    out, sym = [], m.header.symbol
    if _lender(m, inputs):
        lines = sorted(line for line in LENDER_LINES for fv in m.statements.lines.get(line) or [] if fv.value is not None)
        if lines:
            out.append(_f("K7", "P0", sym, f"a lender with a value for {', '.join(sorted(set(lines)))}", sorted(set(lines))))
        rs = sorted({rid for rid in LENDER_RATIO_NA for fv in [m.ratios.values.get(rid), *(m.ratios.series.get(rid) or [])]
                     if fv is not None and fv.value is not None})
        if rs:
            out.append(_f("K7", "P0", sym, f"a lender with {', '.join(rs)} worked out", rs))
        vs = [k for k in VALUATION_NOT_FOR_LENDERS if (fv := getattr(m.valuation, k)) is not None and fv.value is not None]
        if vs:
            out.append(_f("K7", "P0", sym, f"a lender valued on {', '.join(vs)}", vs))
        ks = sorted(k.id for k in m.lens.kpis if k.status == "populated" and any(f.key in NOT_FOR_LENDERS for f in k.values))
        if ks:
            out.append(_f("K7", "P0", sym, f"a lender's lens shows {', '.join(ks)}", ks))
    spec = lens.get(m.lens.family, m.header.region)
    for k in m.lens.kpis:
        kd = spec.kpi(k.id) if spec else None
        if kd is None or not kd.range:
            continue
        lo, hi = kd.range
        for fv in k.values:
            if fv.usable() and not (lo <= fv.value <= hi):
                out.append(_f("K7", "P0", sym, f"{k.id} {fv.value:g} is outside its range {lo:g} to {hi:g} and counted", [k.id]))
    return out


# ---------- K8 ----------
def k8(m: CompanyModel) -> list[Finding]:
    out = []
    for q in m.ownership.quarters:
        parts = [getattr(q, k) for k in ("promoter", "fii", "dii", "govt", "public", "others")]
        if any(getattr(q, k) is None for k in HOLDING_SPLIT):
            continue                                            # not the whole split: nothing to add up
        total = sum(v for v in parts if v is not None)
        if abs(total - 100.0) > HOLDING_TOLERANCE:
            out.append(_f("K8", "P1", m.header.symbol, f"holdings at {q.period_end} add to {total:.2f}, not 100"))
    return out


# ---------- K9 ----------
def k9(m: CompanyModel, inputs: dict | None) -> list[Finding]:
    if inputs is None:
        return []
    due = identity.figures_before(inputs, m.quarterly, m.header.fye_month or 3)
    if due and not m.header.figures_before:
        return [_f("K9", "P0", m.header.symbol, f"the figures predate the {due} results and the cover does not say so")]
    return []


# ---------- K10 ----------
def k10(m: CompanyModel) -> list[Finding]:
    d = m.header.demerger_on
    if not d:
        return []
    out, st = [], m.statements
    nc = {n.year for n in st.not_comparable}
    for i, y in enumerate(st.years):
        start = st.years[i - 1].end if i > 0 else None
        if y.end and (start or "") < d <= y.end and y.label not in nc:
            out.append(_f("K10", "P1", m.header.symbol, f"{y.label}, the year of the {d} demerger or merger, is not marked not comparable"))
    for rid, fv in m.ratios.values.items():
        if fv.usable() and fv.period.months and fv.period.end and ("cagr" in rid or "growth" in rid):
            first = next((y.end for y in st.years if y.label == fv.period.label.split(" to ")[0]), None)
            if first and first < d <= fv.period.end:
                out.append(_f("K10", "P1", m.header.symbol, f"{rid} spans the {d} demerger or merger", [rid]))
    return out


def run(m: CompanyModel, inputs: dict | None = None) -> list[Finding]:
    """Every K finding of one model (inputs: the stored inputs it was built from; K1 and K9 need them and say nothing without)."""
    found = (k1(m, inputs) + k2(m) + k3(m) + k4(m, inputs) + k5(m) + k6(m) + k7(m, inputs) + k8(m) + k9(m, inputs) + k10(m))
    order = {"P0": 0, "P1": 1, "P2": 2}
    return sorted(found, key=lambda f: (order[f.severity], int(f.code[1:]), f.message))


def report(m: CompanyModel, inputs: dict | None = None) -> GateReport:
    """The K findings graded the theme engine's way (stage "company")."""
    from ...theme_engine import hashing
    r = grade(run(m, inputs), [] if inputs is not None else ["K1 and K9: the stored inputs were not given"])
    return r.model_copy(update={"stage": "company", "input_hash": hashing.model_hash(m)})
