"""Release 3 (builder A): the stored operating measures a company files, in one shape, and the KPI each one is.

Three stored sources, none read from the network here:
- business updates (biz_updates, through theme_routes.business_reader's row: the headline figure and the latest of each measure, each read
  from the company's exchange filing with its quote checked against the document): rank 0, a filed figure;
- the sector operating measures read from the companies' presentations in the filings index (sector_ops: rule-read, the dive's "ops"): rank 1;
- the measures of the company's document read (deepdive.stored(sym)["business"]["measures"]: the AI's copy of the industry measures its
  investor presentation or calls state, each kept only when its quote is in the document): rank 2.

Each becomes a Measure with its value as a number, its unit as filed, its period end (the period's last day, from the period the filing names,
never its filing date: F8) and span, and its source. `pick(kpi, measures)` chooses the KPI's figure: the newest period that states it, the
company's own total before a segment's, a filed figure before a read one, the sector collector's read of the KPI itself (its "key") before a
figure matched by its name (gold196: Bharti Airtel's "Total customer base (consolidated)", homes and Africa in it, was taken over the
collector's "Mobile subscribers" of the same quarter for the mobile-subscribers KPI); two different figures for the same period and rank,
neither called the total, are kept in state "check" with both said, never one guessed."""
from __future__ import annotations

import math
import re
from calendar import monthrange
from datetime import date, datetime
from typing import NamedTuple

from ..contracts import FigureValue, Period, SourceRef
from . import kpi_catalog as K

RANK_WORDS = {0: "the business update filed with the exchange", 1: "the investor presentation (sector measures)", 2: "the company's document read"}


class Measure(NamedTuple):
    name: str
    segment: str | None
    value: float
    unit: str                   # as filed ("units", "₹ crore", "%", "₹", "million", "MW"...)
    end: date | None            # the period's last day
    span: str                   # "month" | "quarter" | "half" | "nine_months" | "year" | "point"
    source: SourceRef
    quote: str = ""
    own: bool = True
    rank: int = 0
    change: float | None = None  # its change on the same period a year earlier, in %, as the filing or the read states it
    key: str = ""               # gold196: the KPI the sector collector read it for (intel/kpi_collect's "key"), "" for a measure read by name


SPAN_MONTHS = {"month": 1, "quarter": 3, "half": 6, "nine_months": 9, "year": 12}


def month_end(y: int, m: int) -> date:
    return date(y, m, monthrange(y, m)[1])


def period_of(m: Measure) -> Period:
    if m.end is None:
        return Period(label="")
    mon = m.end.strftime("%b %Y")
    if m.span == "quarter" and m.end.month % 3:          # depth210 (DMart's store count of November, "Quarter to Nov 2026"): no quarter ends there
        return Period(label=mon, end=m.end.isoformat())
    label = {"quarter": f"Quarter to {mon}", "half": f"Six months to {mon}", "nine_months": f"Nine months to {mon}", "year": f"Year to {mon}"}.get(
        m.span, mon)
    return Period(label=label, end=m.end.isoformat(), months=SPAN_MONTHS.get(m.span))


def _f(v) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return None if math.isnan(float(v)) else float(v)
    try:
        return float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


# ---------- business updates ----------
def _ym(period) -> date | None:
    try:
        d = datetime.strptime(str(period or "")[:7], "%Y-%m").date()
    except ValueError:
        return None
    return month_end(d.year, d.month)


def from_business_row(row: dict | None) -> list[Measure]:
    """A business-update row (theme_routes.business_reader's shape) as measures: the headline first, then each measure's latest."""
    if not isinstance(row, dict):
        return []
    out = []
    items = [{"metric": row.get("metric"), "segment": None, "unit": row.get("unit"), "span": row.get("span"), "period": row.get("period"),
              "value": row.get("value"), "filed": row.get("filed"), "url": row.get("url"), "page": row.get("page"), "quote": "", "own": None,
              "_headline": True}] + list(row.get("measures") or [])
    # depth210: the measures past the first twelve too, and each one's own change on the year (biz_updates.row_of's "series")
    key = lambda x: (x.get("metric"), x.get("segment"), x.get("unit"), x.get("period"), x.get("span"))      # noqa: E731
    every = {key(x): x for x in row.get("series") or [] if isinstance(x, dict)}
    items += [x for k, x in every.items() if k not in {key(m) for m in items[1:]}]
    for m in items:
        v, end = _f(m.get("value")), _ym(m.get("period"))
        if v is None or not m.get("metric"):
            continue
        span = "quarter" if m.get("span") == "quarter" else "month"
        src = SourceRef(kind="business_update", ref=str(m.get("url") or ""), as_of=str(m.get("filed") or "")[:10] or None)
        own = m.get("own")
        if m.get("_headline"):
            twin = next((x for x in row.get("measures") or [] if x.get("metric") == m["metric"] and x.get("period") == m.get("period")), None)
            own = (twin or {}).get("own")
        chg = _f(row.get("change_year")) if m.get("_headline") else _f((every.get(key(m)) or {}).get("change_year"))
        out.append(Measure(str(m["metric"]), m.get("segment") or None, v, str(m.get("unit") or ""), end, span, src, str(m.get("quote") or ""),
                           own is not False, 0, chg))
    return out


# ---------- sector_ops figures (the dive's operating measures) ----------
_SPAN_WORDS = (("Quarter to", "quarter"), ("Six months to", "half"), ("Nine months to", "nine_months"), ("Year to", "year"))


def from_ops_figs(figs: dict | None) -> dict[str, Measure]:
    """{measure id: Measure} from sector_ops' figures of one company ({id: {"v", "period", "as_of", "source", "quote", "url"}})."""
    from ...intel import metric_registry as registry
    out = {}
    for k, f in (figs or {}).items():
        if not isinstance(f, dict) or _f(f.get("v")) is None:
            continue
        words = str(f.get("period") or f.get("as_of") or "")
        e = registry.period_end(words)
        span = next((s for w, s in _SPAN_WORDS if words.startswith(w)), "point")
        src = SourceRef(kind="sector_ops", ref=str(f.get("url") or f.get("source") or ""), as_of=e and month_end(e.year, e.month).isoformat())
        out[k] = Measure(k, None, _f(f["v"]), "", month_end(e.year, e.month) if e else None, span, src, str(f.get("quote") or ""), True, 1)
    return out


# ---------- the document read's measures (deepdive) ----------
_MON3 = (r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|"
         r"dec(?:ember)?)(?![a-z])")
# live206: a period's last day written out ("Sep 30, 2026", "September 30th 2026", "Sep-30-2026", "30.09.2026"): the day is never the year
_DAY_FIRST = re.compile(r"\b" + _MON3 + r"\.?[\s-]+([0-3]?\d)(?:st|nd|rd|th)?\s*[,\s-]\s*(20\d{2})\b", re.I)
_DAY_DIGITS = re.compile(r"\b[0-3]?\d[./-]([01]?\d)[./-](20\d{2})\b")
_MONTH_YEAR = re.compile(r"\b" + _MON3 + r"\.?\s*['’-]?\s*(\d{4}|\d{2})\b", re.I)
_ENDED = ((re.compile(r"\b(?:half[\s-]?year|six months)\b", re.I), "half"), (re.compile(r"\bnine months\b", re.I), "nine_months"),
          (re.compile(r"\b(?:quarter|three months)\b", re.I), "quarter"), (re.compile(r"\byear ended\b", re.I), "year"))


def _doc_period(text: str) -> tuple[date | None, str]:
    from ...intel import sector_ops
    t = str(text or "")
    m = sector_ops.PERIOD.search(t)
    got = sector_ops.period_of(m) if m else None
    if not got:
        e = None
        if mm := _DAY_FIRST.search(t):
            e = month_end(int(mm.group(3)), sector_ops._MON[mm.group(1)[:3].lower()])
        elif (md := _DAY_DIGITS.search(t)) and 1 <= int(md.group(1)) <= 12:
            e = month_end(int(md.group(2)), int(md.group(1)))
        elif mm := _MONTH_YEAR.search(t):
            y = int(mm.group(2)) + (2000 if len(mm.group(2)) == 2 else 0)
            e = month_end(y, sector_ops._MON[mm.group(1)[:3].lower()])
        fy = re.search(r"\bFY\s?['’]?(\d{2}|\d{4})\b", t, re.I)
        if e is None and fy:
            y = int(fy.group(1)[-2:]) + 2000
            return month_end(y, 3), "year"
        return e, next((s for rx, s in _ENDED if e is not None and rx.search(t)), "point")
    d, span = got
    return month_end(d.year, d.month), {"Q": "quarter", "H": "half", "9M": "nine_months", "Y": "year"}.get(span, "point")


def _by_filing(end: date | None, at: str | None) -> date | None:
    """`end`, unless it is after the month its document is dated: a stated figure's period has ended by then, so a later one was misread
    (live206: "Sep 30" read as Sep 2030) and is no period at all."""
    try:
        d = date.fromisoformat(str(at or "")[:10])
    except ValueError:
        return end
    return None if end is not None and end > month_end(d.year, d.month) else end


def parse_value(text) -> tuple[float | None, str]:
    """(number, unit as written, with "₹" for any rupee mark) from a stated value ("₹ 245", "Rs 1,050 per tonne", "52.3%", "433 million")."""
    t = " ".join(str(text or "").replace("−", "-").split())
    m = re.search(r"(₹|rs\.?|inr|us\$|\$|usd)?\s*(-?\d[\d,]*(?:\.\d+)?)\s*([^\d]*)", t, re.I)
    if not m:
        return None, ""
    v = _f(m.group(2))
    cur = m.group(1) or ""
    unit = m.group(3).strip(" .;,()")
    cur = "₹" if cur and cur.lower().rstrip(".") in ("₹", "rs", "inr") else ("$" if cur else "")
    if not cur and re.match(r"(?:₹|rs\.?|inr)\b", unit, re.I):
        cur, unit = "₹", re.sub(r"^(?:₹|rs\.?|inr)\s*", "", unit, flags=re.I)
    return v, (f"{cur} {unit}".strip() if cur else unit)


_DOWN = re.compile(r"\b(?:down|declin\w*|fell|lower|decrease\w*|drop\w*)\b", re.I)


def change_of(text) -> float | None:
    """A stated change on a year earlier in % ("+12% YoY", "up 8%", "down 3.5% y-o-y"); None for one in points, another base (on the quarter)
    or none."""
    t = " ".join(str(text or "").replace("−", "-").split())
    m = re.search(r"([+-]?)\s*(\d+(?:\.\d+)?)\s*%", t)
    if not m or re.search(r"\b(?:bps|basis points|points|pp|q-?o-?q|qoq|sequential\w*|on the quarter)\b", t, re.I):
        return None
    v = float(m.group(2))
    return -v if m.group(1) == "-" or _DOWN.search(t) else v


def from_document(business: dict | None) -> list[Measure]:
    """The document read's measures ({"name", "value", "period", "quote", "source": {title, at, url, kind}}) as measures (rank 2). A measure
    whose period the read does not name keeps no period end (it is never placed by its document's filing date)."""
    out = []
    for m in (business or {}).get("measures") or []:
        if not isinstance(m, dict) or not m.get("name"):
            continue
        v, unit = parse_value(m.get("value"))
        if v is None:
            continue
        end, span = _doc_period(m.get("period") or "")
        s = m.get("source") or {}
        end = _by_filing(end, s.get("at"))
        src = SourceRef(kind="document_read", ref=str(s.get("url") or s.get("title") or ""), as_of=str(s.get("at") or "")[:10] or None)
        out.append(Measure(str(m["name"]), None, v, unit, end, span, src, str(m.get("quote") or ""), True, 2, change_of(m.get("change")),
                           str(m.get("key") or "")))
    return out


# ---------- a measure's value in a KPI's unit ----------
_SCALE = ((r"lakh crores?|lakh crs?\b", 1e12), (r"crores?|\bcr\b", 1e7), (r"lakhs?|\blacs?\b", 1e5), (r"billions?|\bbn\b", 1e9), (r"millions?|\bmn\b|\bmio\b", 1e6),
          (r"thousands?|\b000s\b|\bk\b", 1e3))


def _scale(unit: str) -> float:
    for rx, k in _SCALE:
        if re.search(rx, unit, re.I):
            return k
    return 1.0


def in_unit(kpi: K.Kpi, m: Measure) -> float | None:
    """The measure's value in the KPI's unit, or None when its unit is not the KPI's kind (a count is never read as money, a share never as a
    count)."""
    u = m.unit or ""
    pct = "%" in u or re.search(r"\bper ?cent\b|\bpct\b", u, re.I)
    rupee = u.startswith("₹") or re.search(r"\b(?:rs|inr)\b", u, re.I)
    if kpi.kind == "pct" or kpi.unit == "%":
        return m.value if pct else None
    if pct:
        return None
    if kpi.kind == "count":
        if rupee or "$" in u:
            return None
        n = m.value * _scale(u)
        return n / 1e6 if kpi.unit == "million" else n
    if kpi.kind == "money":
        if not rupee:
            return None
        return m.value * _scale(u) / 1e7                # ₹ crore
    if kpi.kind == "rate_in":
        if not rupee or _scale(u) != 1.0:
            return None
        return m.value
    if kpi.kind == "lakh":                              # lens174: ₹ lakh (a bed's EBITDA, a medical representative's sales)
        if not rupee or _scale(u) == 1.0:
            return None
        return m.value * _scale(u) / 1e5
    if kpi.kind == "years":
        return m.value if re.search(r"\byears?\b|\byrs?\b", u, re.I) else None
    if kpi.kind == "mw":
        if re.search(r"\bGW\b", u, re.I):
            return m.value * 1000
        return m.value if re.search(r"\bMW\b", u, re.I) else None
    if kpi.kind == "usd_rate":                          # lens200: US dollars a unit (a refiner's margin a barrel), never a scaled amount
        if "$" not in u and not re.search(r"\busd\b", u, re.I):
            return None
        return m.value if _scale(u) == 1.0 else None
    if kpi.kind == "mmscmd":                            # lens200: gas a day, million standard cubic metres
        return m.value if re.search(r"mmscmd|mmscm\s*/\s*d|million standard cubic met(?:re|er)s? (?:per|a) day", u, re.I) else None
    if kpi.kind == "usd_m":
        if "$" not in u and not re.search(r"\busd\b", u, re.I):
            return None
        return m.value * _scale(u) / 1e6
    if kpi.kind == "x":
        return m.value if re.fullmatch(r"\s*(?:x|times|×)?\s*", u, re.I) else None
    if kpi.kind == "gb":
        return m.value if re.search(r"\bGB\b", u, re.I) else None
    if kpi.kind == "days":
        return m.value if re.search(r"\bdays?\b", u, re.I) else None
    if kpi.kind == "mtonnes":
        if re.search(r"(?:million|mn|mio)\s*(?:metric\s*)?(?:tonnes?|tons?|t)\b|\bmnt\b|\bmmt\b", u, re.I):
            return m.value
        if re.search(r"lakh\s*(?:tonnes?|t)\b", u, re.I):
            return m.value / 10
        if re.search(r"\btmt\b|(?:thousand|000['’]?s?)\s*(?:metric\s*)?(?:tonnes?|tons?|mt)\b|\bkt\b", u, re.I):    # depth210: thousand tonnes
            return m.value / 1000
        return None
    if kpi.kind == "msqft":
        if not re.search(r"sq\.?\s*f(?:ee)?t|square feet|\bsft\b|\bmsf\b", u, re.I):
            return None
        return m.value if re.search(r"million|\bmn\b|\bmsf\b", u, re.I) else m.value * _scale(u) / 1e6 if _scale(u) != 1.0 else None
    return None


def _says(kpi: K.Kpi, m: Measure) -> bool:
    name = f"{m.name}"
    return bool(kpi.names and re.search(kpi.names, name, re.I) and not (kpi.not_names and re.search(kpi.not_names, name, re.I)))


_TOTAL = re.compile(r"\b(?:total|overall|consolidated|company|reported)\b", re.I)


def _net(kpi: K.Kpi, m: Measure, v: float) -> float:
    """depth210 (DLF's "Net cash position ₹15,200 crore" read as a net debt of the same size): a measure of net debt filed as net cash is a
    net debt below zero."""
    return -abs(v) if kpi.key == "net_debt" and re.search(r"net cash", m.name, re.I) and not re.search(r"\bdebt\b", m.name, re.I) else v


def pick(kpi: K.Kpi, measures: list[Measure]) -> FigureValue | None:
    """The KPI's figure from a company's measures (see the module's rule); None when none of them states it. A growth KPI (kpi.of) also
    takes the change on a year earlier filed beside the measure it is the growth of."""
    got = [(m, _net(kpi, m, v)) for m in measures if _says(kpi, m) and m.own and (v := in_unit(kpi, m)) is not None]
    if kpi.of:
        got += [(m._replace(name=f"{m.name}: change on a year earlier"), m.change) for m in measures if m.own and m.change is not None
                and re.search(kpi.of, m.name, re.I) and not (kpi.not_names and re.search(kpi.not_names, m.name, re.I))]
    if not got:
        return None
    dated = [x for x in got if x[0].end is not None]
    if not dated:
        m, v = min(got, key=lambda x: x[0].rank)
        return K.checked(FigureValue(key=kpi.key, value=v, unit=kpi.unit, period=Period(label=""), state="check", source=m.source,
                                     flags=[f"the period is not stated: read from {RANK_WORDS[m.rank]}"]))
    end = max(m.end for m, _ in dated)
    at = [x for x in dated if x[0].end == end]
    if any(not x[0].segment for x in at):                 # the company's own total before a segment's
        at = [x for x in at if not x[0].segment]
    top = min(x[0].rank for x in at)                       # a filed figure before a presentation's, before a document read's
    at = [x for x in at if x[0].rank == top]
    if any(x[0].key == kpi.key for x in at):              # gold196: the collector's read of this very KPI before a name's match
        at = [x for x in at if x[0].key == kpi.key]
    if any(_TOTAL.search(x[0].name) for x in at):          # a figure called the total before the others
        at = [x for x in at if _TOTAL.search(x[0].name)]
    if kpi.key == "gas_volume" and any("transmi" in x[0].name.lower() for x in at):      # depth210: GAIL files the gas it carried and the gas it sold
        at = [x for x in at if "transmi" in x[0].name.lower()]
    vals = sorted({round(v, 6) for _, v in at})
    m, v = at[0]
    flags = [f"from {RANK_WORDS[m.rank]}" + (f" filed on {m.source.as_of}" if m.source.as_of and m.rank != 1 else "")]
    state = "ok"
    if len(vals) > 1:
        state = "check"
        flags.append("the sources state " + " and ".join(f"{x:g}" for x in vals) + f" for {period_of(m).label}: none is called the total")
    return K.checked(FigureValue(key=kpi.key, value=round(v, 6), unit=kpi.unit, period=period_of(m), state=state, flags=flags,
                                 basis="segment" if m.segment else "consolidated", source=m.source))
