"""D: the lens library (plan section 7, release 3 builder B): one data file per business family (lenses/<family>.json; JSON because CI has
no PyYAML), and the pure step that reads a built model through its families' lenses.

A lens file holds:
- family, name, precedence (the order ties are broken in), the layer-name, theme-name and veto patterns that place a layer in the family;
- kpis: the family's measures, each with an id, a name, a definition, a unit (UNIT_KIND), a direction (higher | lower | neutral), a period
  (quarter | year | month | ttm), a source kind (SOURCE_KINDS), a plausible range (F7) and `figure`, the FigureValue keys it is read from;
  lens174: and `core` (optional, true or false): the family's core measures, listed first, which the sector page and the guide show first;
  the extended ones after them (an analyst's wider set: shown where disclosed, else named in one line, every definition in the appendix);
- segments: the family's segment taxonomy (id, name, what it means, the words that say it), onto which reported segment names and layer
  names are mapped (lens/mapping.py).

THE READER INTERFACE (KPI id -> FigureValue key). Each KPI names, in `figure`, where in a company's CompanyFigures its value is read, as
[{"bucket", "key"}] tried in order: bucket "figures" | "lender" | "insurer" | "us" | "working_capital" is CompanyFigures.<bucket>[key],
bucket "ops" is CompanyFigures.ops.kpis[key]. A reader (release 3 builder A: the Ratios table, segment splits, monthly unit sales, telecom
ARPU and subscribers, durables and FMCG measures, bank CASA and NIM, insurer VNB and APE, cement EBITDA per tonne; `reader` in the file
names which) fills a KPI by writing FigureValue(key=<key>, value, unit, period, state, source) under that bucket and key. Nothing else
is needed: the lens reads whatever the model carries. A value outside the KPI's range is left out of the median (state "check", F7); a
KPI that no company of the family has is "not disclosed", printed as such, never a blank and never a stand-in figure.
`readers()` lists every (reader, bucket, key) the library waits on; `interface()` the whole table.

`apply(model, segment_maps)` is pure: it places each layer in a family (family_for: the one its companies settled, lens/placing; else layer name,
builder A's LayerDef.family, the theme's name; a veto puts a family out), picks the theme's family by revenue (C6), computes each family's KPI
medians over the family's counted whole-company members (aggregates.median, scope "family:<family>"; never pooled across families),
the counts of KPIs disclosed and not disclosed (C4: every surface prints them), the segment mix (reported segment splits mapped onto
the taxonomy, else the revenue of the parts mapped onto it) and the who-sells-what matrix, each mapping with its evidence.

cdeck0 (company plan 3.2 and 3.6, additive): a lens file may hold a "company" block, what a company deck of the family shows: its
valuation basis, the family's own pages, the standard pages it skips, the filings checks it skips and adds, and its peer scatter's axes.
`problems` checks the block when there is one; `company_block(family)` gives it with the defaults (a manufacturer's) filled in. The theme
engine never reads it."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from ...intel.metric_registry import multiple_means
from ..contracts import Aggregate, CompanyFigures, FigureValue, LayerDef, ThemeModel

LENS_DIR = Path(__file__).with_name("lenses")

# unit -> how it prints (docs/fmt.kind_of reads the same table): a share, a change, a multiple, an amount, a whole number or one decimal
UNIT_KIND = {"%": "pct", "% chg": "chg", "x": "x", "₹ crore": "amt", "$ million": "amt", "days": "whole", "₹ a day": "whole",
             "₹ a tonne": "whole", "₹ a month": "whole", "₹": "whole", "units": "whole", "count": "whole", "beds": "whole", "rooms": "whole",
             "MW": "whole", "GWh": "whole", "million": "num", "billion": "num", "million tonnes": "num", "MTPA": "num", "GB a month": "num",
             "million sq ft": "num",
             # lens174: the wider measures' units (a rupee figure that needs its decimal, a lakh, a lease term in years)
             "₹ lakh": "num", "₹ lakh a year": "num", "₹ a seat km": "num", "₹ a km": "num", "₹ a kWh": "num", "₹ a kg": "num", "₹ a sq ft": "whole",
             "years": "num",
             # lens200: a refiner's margin and a producer's realisation, in US dollars a barrel
             "$ a barrel": "num", "mmscmd": "num",
             # R211: a US company's own units ("num2": two decimals, a figure of cents)
             "cents": "num2", "$ a gallon": "num2", "$ a share": "num2", "$ an account": "num2", "$": "whole", "$ a day": "whole", "$ a boe": "num2", "$ a pound": "num2",
             "$ a contract": "num2", "$ a parcel": "num2", "$ a hundredweight": "num2", "$ a night": "whole", "$ a year": "whole", "$ a square foot": "whole",
             "$ a ton": "whole", "$ an ounce": "whole", "thousand": "num", "thousand tons": "whole", "thousand boe a day": "whole",
             "thousand barrels a day": "whole", "billion cubic feet a day": "num"}
DIRECTIONS = ("higher", "lower", "neutral")
PERIODS = ("quarter", "year", "month", "ttm")
SOURCE_KINDS = {"page": "Filed accounts", "sector_metrics": "Filed sector figures", "sector_ops": "Filings (operating figures)",
                "results": "Quarterly results", "annual_report": "Annual report", "presentation": "Investor presentation",
                "monthly_filing": "Monthly sales filing", "regulator": "Regulator's data", "sec_filing": "SEC filing",
                # lens200: a figure worked out from the filed accounts that the family's own page shows (EBITDA margin, asset turns,
                # inventory days): read from the stored page like "page", which the company's industry page leaves to the financial pages
                "accounts": "Worked out from the filed accounts",
                "release": "Earnings release"}          # R211: a US company's earnings release (its 8-K's exhibit 99)
BUCKETS = ("figures", "lender", "insurer", "us", "working_capital", "ops")
KPI_FIELDS = frozenset({"id", "name", "definition", "unit", "direction", "period", "source_kind", "figure", "reader", "range", "core",
                        "markets"})
MARKETS = frozenset({"IN", "US"})          # deep206deck: a measure only one market's filings state ("markets": ["IN"]: an Indian bank's CASA)
PERIOD_TEXT = {"quarter": "Quarter", "year": "Year", "month": "Month", "ttm": "Last twelve months"}
PRICED = frozenset({"pe", "pb", "ev_ebitda", "p_ev", "p_ffo", "div_yield"})


def period_text(k: dict) -> str:
    """The period a measure's figure is of, as a table prints it. ov r1 ("P/E ... Year ... Filed accounts"): a multiple is the latest close's."""
    return "Latest close" if k.get("id") in PRICED and k.get("source_kind") == "page" else PERIOD_TEXT.get(k["period"], k["period"])


def source_text(k: dict) -> str:
    """Where its figure comes from, as a table prints it."""
    return "Exchange closes, filed accounts" if k.get("id") in PRICED and k.get("source_kind") == "page" else SOURCE_KINDS.get(k["source_kind"], k["source_kind"])

# how strongly each source of evidence places a layer in a family (a tie keeps builder A's LayerDef.family, then the lens precedence). R217: a
# layer's description never does (lens/placing: a mill's "fibre supply" read it as a telecom operator)
WEIGHT = {"name": 4, "layer_family": 3, "theme": 3}
MIX_MIN_SHARE = 50.0          # a mix built from the parts is shown only when the parts mapped hold this share of the family's revenue
MATRIX_ROWS = 12              # the who-sells-what matrix shows this many companies, the largest by revenue


@dataclass(frozen=True)
class Figure:
    bucket: str
    key: str


@dataclass(frozen=True)
class KPI:
    id: str
    name: str
    definition: str
    unit: str
    direction: str
    period: str
    source_kind: str
    figure: tuple[Figure, ...]
    reader: str | None = None
    range: tuple[float, float] | None = None
    core: bool = False          # lens174: one of the family's core measures (the sector page shows them first); else an extended one
    markets: tuple[str, ...] = ()   # deep206deck: the markets whose filings state it ("IN": an Indian bank's CASA); () every market

    def in_market(self, region: str | None) -> bool:
        """deep206deck: whether the measure is one a company of `region` is read by (a US bank has no CASA ratio or gross NPA to state)."""
        return not self.markets or not region or region in self.markets

    def to_json(self) -> dict:
        return {"id": self.id, "name": self.name, "definition": self.definition, "unit": self.unit, "direction": self.direction,
                "period": self.period, "source_kind": self.source_kind, "figure": [{"bucket": f.bucket, "key": f.key} for f in self.figure],
                "reader": self.reader, "range": list(self.range) if self.range else None, "core": self.core}


@dataclass(frozen=True)
class Seg:
    id: str
    name: str
    means: str
    words: tuple[str, ...]


@dataclass(frozen=True)
class Veto:
    says: str
    why: str


@dataclass(frozen=True)
class LensSpec:
    family: str
    name: str
    precedence: int
    names: str
    theme: str
    vetoes: tuple[Veto, ...]
    kpis: tuple[KPI, ...]
    segments: tuple[Seg, ...]
    # deep206deck: a company's placement only (company_engine/family, through family_for(company=True)): more names a theme layer's name
    # places a company by, and vetoes on a layer's name; the theme engine's layers and members are read as before
    place_names: str = ""
    place_vetoes: tuple[Veto, ...] = ()
    # R217: a theme part's name (named_family, family_for) is read by `part_names` where the file has them, and by these vetoes too; `names` read a
    # company's own words, where a loose word is one of many ("casting", "developer"), and stay as they were
    part_names: str = ""
    part_vetoes: tuple[Veto, ...] = ()

    @property
    def part_rx(self) -> str:
        return self.part_names or self.names

    def not_part(self, name: str, company: bool = False) -> bool:
        """Whether a part's name says this lens is not its (a company's placement reads place_vetoes too)."""
        return any(says(v.says, name) for v in self.vetoes + self.part_vetoes + (self.place_vetoes if company else ()))

    def kpi(self, kid: str) -> KPI | None:
        return next((k for k in self.kpis if k.id == kid), None)

    def seg(self, sid: str) -> Seg | None:
        return next((s for s in self.segments if s.id == sid), None)


# ---------- loading and validating the files ----------
# cdeck0: the "company" block (company plan 3.6)
VALUATION_BASES = ("pe", "pb", "ev_ebitda", "p_ev")
COMPANY_SECTIONS = ("cover", "findings", "business", "segments", "stakes", "lens", "financials", "margins", "cash", "working_capital", "balance",
                    "lenders", "lenders_quality", "lenders_funding", "lenders_capital", "insurers", "quarters", "peers", "valuation",
                    "assumes", "management", "ownership", "trades", "risks", "events", "flags", "positives", "changes", "method", "appendix",
                    "capex")             # "capex": the capex parts of the cash and balance pages (the plan's lender example skips them)
COMPANY_DEFAULT = {"valuation_basis": "pe", "pages": [], "skip": [], "flags_skip": [], "flags_extra": [],
                   "peer_scatter": ["ev_ebitda", "sales_growth"]}
_ID_WORD = re.compile(r"^[a-z][a-z0-9_]{0,40}$")


def company_problems(c, where: str = "") -> list[str]:
    """What is wrong with a lens file's "company" block (empty when it is whole, or when there is none)."""
    if c is None:
        return []
    if not isinstance(c, dict):
        return [f"{where}: the company block is not an object"]
    out = []
    for k in c:
        if k not in COMPANY_DEFAULT:
            out.append(f"{where}.company: unknown key {k!r}")
    if "valuation_basis" in c and c["valuation_basis"] not in VALUATION_BASES:
        out.append(f"{where}.company: valuation basis {c['valuation_basis']!r} not one of {VALUATION_BASES}")
    for k in ("pages", "skip"):
        v = c.get(k, [])
        if not isinstance(v, list) or any(x not in COMPANY_SECTIONS for x in v):
            out.append(f"{where}.company: {k} must list company deck sections, got {v!r}")
    for k in ("flags_skip", "flags_extra"):
        v = c.get(k, [])
        if not isinstance(v, list) or any(not isinstance(x, str) or not _ID_WORD.match(x) for x in v):
            out.append(f"{where}.company: {k} must list check ids, got {v!r}")
    if set(c.get("pages") or []) & set(c.get("skip") or []):
        out.append(f"{where}.company: a page both shown and skipped")
    ps = c.get("peer_scatter", COMPANY_DEFAULT["peer_scatter"])
    if not (isinstance(ps, list) and len(ps) == 2 and all(isinstance(x, str) and _ID_WORD.match(x) for x in ps) and ps[0] != ps[1]):
        out.append(f"{where}.company: peer scatter must name two different measures, got {ps!r}")
    return out


def company_block(family: str, region: str | None = "") -> dict:
    """The family's "company" block with the defaults filled in (the defaults alone for a family without one, or not in the library); R211:
    with `region` "US", the US lens's own."""
    d = raw(family, region)
    c = d.get("company") if isinstance(d.get("company"), dict) else {}
    return {k: (list(c[k]) if isinstance(c.get(k), list) else c[k]) if k in c else (list(v) if isinstance(v, list) else v)
            for k, v in COMPANY_DEFAULT.items()}


def problems(d: dict, fname: str = "") -> list[str]:
    """What is wrong with one lens file's data (empty when it is whole)."""
    out = []
    where = d.get("family") or fname
    for f in ("family", "name", "names", "theme", "kpis", "segments"):
        if not d.get(f):
            out.append(f"{where}: no {f}")
    if fname and d.get("family") and fname != f"{d['family']}.json":
        out.append(f"{where}: file {fname} is not named after its family")
    for rx in [d.get("names") or "", d.get("theme") or "", d.get("place_names") or "", d.get("part_names") or ""] + [
            v.get("says") or "" for v in list(d.get("vetoes") or []) + list(d.get("place_vetoes") or []) + list(d.get("part_vetoes") or [])]:
        try:
            re.compile(rx)
        except re.error as e:
            out.append(f"{where}: bad pattern {rx!r}: {e}")
    ids = set()
    for k in d.get("kpis") or []:
        kid = k.get("id")
        if not kid or kid in ids:
            out.append(f"{where}: KPI id missing or twice: {kid!r}")
        ids.add(kid)
        for f in ("name", "definition"):
            if not str(k.get(f) or "").strip():
                out.append(f"{where}.{kid}: no {f}")
        if k.get("unit") not in UNIT_KIND:
            out.append(f"{where}.{kid}: unit {k.get('unit')!r} not one of {sorted(UNIT_KIND)}")
        if k.get("direction") not in DIRECTIONS:
            out.append(f"{where}.{kid}: direction {k.get('direction')!r}")
        if k.get("period") not in PERIODS:
            out.append(f"{where}.{kid}: period {k.get('period')!r}")
        if k.get("source_kind") not in SOURCE_KINDS:
            out.append(f"{where}.{kid}: source kind {k.get('source_kind')!r}")
        figs = k.get("figure") or []
        if not figs:
            out.append(f"{where}.{kid}: no figure key (the reader interface)")
        for f in figs:
            if f.get("bucket") not in BUCKETS or not f.get("key"):
                out.append(f"{where}.{kid}: bad figure {f}")
        r = k.get("range")
        if r is not None and not (isinstance(r, list) and len(r) == 2 and r[0] < r[1]):
            out.append(f"{where}.{kid}: bad range {r}")
        if "markets" in k and not (isinstance(k["markets"], list) and k["markets"] and set(k["markets"]) <= MARKETS):
            out.append(f"{where}.{kid}: markets must be a list of {sorted(MARKETS)}, got {k['markets']!r}")   # deep206deck: optional
        if "core" in k and not isinstance(k["core"], bool):        # lens174: additive, optional
            out.append(f"{where}.{kid}: core must be true or false, got {k['core']!r}")
        for f in set(k) - KPI_FIELDS:
            out.append(f"{where}.{kid}: unknown field {f!r}")
    kp = d.get("kpis") or []
    if kp and not any(k.get("core") for k in kp if isinstance(k, dict)) and any("core" in k for k in kp if isinstance(k, dict)):
        out.append(f"{where}: no core measure")
    seen_ext = False
    for k in kp:
        if not isinstance(k, dict) or "core" not in k:
            continue
        if not k["core"]:
            seen_ext = True
        elif seen_ext:                     # the file lists its core measures first (the order the pages show them in)
            out.append(f"{where}.{k.get('id')}: a core measure after an extended one")
    sids = set()
    for s in d.get("segments") or []:
        sid = s.get("id")
        if not sid or sid in sids or sid == "unmapped":
            out.append(f"{where}: segment id missing, twice or reserved: {sid!r}")
        sids.add(sid)
        if not s.get("name") or not s.get("means") or not s.get("words"):
            out.append(f"{where}.{sid}: a segment needs a name, what it means and its words")
        for w in s.get("words") or []:
            try:
                re.compile(w)
            except re.error as e:
                out.append(f"{where}.{sid}: bad word pattern {w!r}: {e}")
    out += company_problems(d.get("company"), where)            # cdeck0: the additive company block, when there is one
    return out


def _spec(d: dict) -> LensSpec:
    return LensSpec(
        family=d["family"], name=d["name"], precedence=int(d.get("precedence", 99)), names=d["names"], theme=d["theme"],
        vetoes=tuple(Veto(v["says"], v.get("why", "")) for v in d.get("vetoes") or []),
        kpis=tuple(KPI(id=k["id"], name=k["name"], definition=k["definition"], unit=k["unit"], direction=k["direction"], period=k["period"],
                       source_kind=k["source_kind"], figure=tuple(Figure(f["bucket"], f["key"]) for f in k["figure"]), reader=k.get("reader"),
                       range=tuple(k["range"]) if k.get("range") else None, core=bool(k.get("core")),
                       markets=tuple(k.get("markets") or ())) for k in d["kpis"]),
        segments=tuple(Seg(s["id"], s["name"], s["means"], tuple(s["words"])) for s in d["segments"]),
        place_names=str(d.get("place_names") or ""),
        place_vetoes=tuple(Veto(v["says"], v.get("why", "")) for v in d.get("place_vetoes") or []),
        part_names=str(d.get("part_names") or ""), part_vetoes=tuple(Veto(v["says"], v.get("why", "")) for v in d.get("part_vetoes") or []))


def load_raw() -> dict[str, dict]:
    out = {p.name: json.loads(p.read_text(encoding="utf-8")) for p in sorted(LENS_DIR.glob("*.json"))}
    for d in out.values():
        for k in d.get("kpis") or []:
            k["definition"] = means(k)
    return out


def means(k: dict) -> str:
    """Release 236: a measure's definition: a multiple's from the one place that says what it is worked out on (metric_registry)."""
    fig = k.get("figure")
    f = fig[0] if isinstance(fig, list) and fig else fig
    own = isinstance(f, dict) and f.get("bucket") == "figures" and f.get("key") or ""
    return multiple_means(str(own), str(k.get("definition") or ""))


@lru_cache(maxsize=1)
def load() -> dict[str, LensSpec]:
    """{family: LensSpec} for every lens file; a file with a problem is an error (the library is data the engine trusts)."""
    raw = load_raw()
    probs = [p for f, d in raw.items() for p in problems(d, f)]
    if probs:
        raise ValueError("lens library: " + "; ".join(probs[:10]))
    return {d["family"]: _spec(d) for d in raw.values()}


def get(family: str, region: str | None = "") -> LensSpec | None:
    """The family's lens; R211: with `region` "US", as a US company of it is read (us.json), whose measures, names and pages are its own."""
    if str(region or "").upper() == "US":
        return load_us().get(str(family or ""))
    return load().get(str(family or ""))


def raw(family: str, region: str | None = "") -> dict:
    """The family's lens file as data ({} for none); R211: a US company's from us.json, in a lens file's shape."""
    if str(region or "").upper() == "US":
        return us_raw().get(str(family or "")) or {}
    return next((x for x in load_raw().values() if x.get("family") == family), None) or {}


# ---------- R211: how a US company is read ----------
# The lens files were written for India: a US airline was asked its RASK in rupees a kilometre, a utility its PLF, a drinks company its modern trade,
# a drug company its ANDAs. us.json holds, for each family a US company can be of, the measures US companies file or state in their earnings
# releases, by their US names, units and definitions. The theme engine's layers, members and decks read the lens files as before.
US_FILE = Path(__file__).with_name("us.json")
# a measure -> the fiscal year's figure of it in the stored sector piece (intel/sector_metrics), shown while the filed quarters are not read yet
US_YEARLY = {**{k: k for k in ("sbc_share", "fcf_margin", "capex_share", "rd_share")}, "inventory_days_q": "inventory_days", "deferred_growth_q": "deferred_growth",
             "rpo_growth_q": "rpo_growth", "rpo_cover_q": "rpo_cover"}
NOBODY = "(?!)"                             # a names pattern that matches nothing: a US-only family places no theme layer


@lru_cache(maxsize=1)
def us_data() -> dict:
    return json.loads(US_FILE.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def us_raw() -> dict[str, dict]:
    """{family: a lens file's data} for every family of us.json."""
    d, own = us_data(), {x["family"]: x for x in load_raw().values()}
    page, ms = d["page"], d["measures"]
    out = {}
    for fam, x in d["families"].items():
        base = own.get(fam) or {}
        kpis = []
        for key, core in [(k, True) for k in x["core"]] + [(k, False) for k in x["more"]]:
            m = ms[key]
            kpis.append({"id": key, **{f: m[f] for f in ("name", "definition", "unit", "direction", "range")}, "period": m["period"] if m["period"] in PERIODS else "quarter",
                         "source_kind": "release" if m.get("read") else "sec_filing", "core": core,
                         "figure": [{"bucket": "ops", "key": key}, *([{"bucket": "us", "key": US_YEARLY[key]}] if key in US_YEARLY else [])]})
        for k in x["page"]:
            kpis.insert(len(x["core"]), {"id": k, **page[k], "definition": multiple_means(k, page[k]["definition"]), "source_kind": "page", "figure": [{"bucket": "figures", "key": k}], "core": True})
        out[fam] = {"family": fam, "precedence": base.get("precedence", 99), "name": x["name"], "names": base.get("names") or NOBODY, "theme": base.get("theme") or NOBODY,
                    "vetoes": base.get("vetoes") or [], "kpis": kpis, "segments": base.get("segments") or [], **({"company": x["company"]} if x.get("company") else {})}
    return out


def us_problems() -> list[str]:
    """What is wrong with us.json (empty when it is whole): a lens file's own rules, and each measure found some way."""
    d, out = us_data(), []
    for fam, x in us_raw().items():
        out += [p for p in problems(x) if not p.endswith("no segments")]
    for k, m in d["measures"].items():
        if not (m.get("calc") or m.get("read")):
            out.append(f"{k}: neither worked out nor read")
        if m["name"] != m["name"].strip() or any(c.isdigit() for c in m["definition"]):
            out.append(f"{k}: its name or its meaning is not as it is printed")
        rd = m.get("read") or {}
        for rx in [rd.get("say"), rd.get("words")] + [a.get(f) for a in rd.get("at") or [] for f in ("row", "sect", "head", "top")]:
            try:
                re.compile(rx or "")
            except re.error as e:
                out.append(f"{k}: bad pattern {rx!r}: {e}")
    return out


@lru_cache(maxsize=1)
def load_us() -> dict[str, LensSpec]:
    return {fam: _spec(d) for fam, d in us_raw().items()}


# int199: a lens measure's money unit follows the company's market. The lens files are written in rupees ("₹", "₹ crore", "₹ a sq ft");
# a US company or theme says the same measure in dollars ("$", "$ million", "$ a sq ft"), never "Average order value (₹)" on a US deck.
# The figure readers take a rupee measure only from a rupee amount (figures/measures.in_unit), so a US value is never a converted one.
US_UNITS = (("₹ crore", "$ million"), ("₹ lakh", "$ thousand"), ("₹", "$"))


def local_unit(unit: str, region: str | None) -> str:
    """`unit` as the market of `region` says it: a rupee unit is in dollars for "US"; every other unit, and every Indian one, as it is."""
    u = str(unit or "")
    if str(region or "").upper() != "US" or "₹" not in u:
        return u
    return next((to + u[len(fr):] for fr, to in US_UNITS if u.startswith(fr)), u.replace("₹", "$"))


def rupee_unit(unit: str) -> str:
    """The lens file's own (rupee) unit of a unit local_unit gave ("$ a sq ft" -> "₹ a sq ft"), so it prints as UNIT_KIND says; "$ million"
    and "$ a barrel", units the lens files hold in dollars themselves, stay."""
    u = str(unit or "")
    if not u.startswith("$") or u in UNIT_KIND:
        return u
    return next((fr + u[len(to):] for fr, to in US_UNITS if to != "$" and u.startswith(to)), "₹" + u[1:])


def local_kpi(k: "KPI", region: str | None) -> "KPI":
    """The KPI with its unit as the market of `region` says it (local_unit)."""
    from dataclasses import replace
    u = local_unit(k.unit, region)
    return k if u == k.unit else replace(k, unit=u)


def interface() -> list[dict]:
    """The reader interface as a table: one row per (family, KPI), with the FigureValue keys it reads and the reader that fills it."""
    return [{"family": fam, "kpi": k.id, "name": k.name, "unit": k.unit, "period": k.period, "source_kind": k.source_kind,
             "figure": [f"{f.bucket}:{f.key}" for f in k.figure], "reader": k.reader}
            for fam, sp in sorted(load().items()) for k in sp.kpis]


def readers() -> dict[str, list[str]]:
    """{reader: ["bucket:key", ...]}: what each release 3 reader is to fill for the lenses to show it."""
    out: dict[str, set[str]] = {}
    for fam, sp in load().items():
        for k in sp.kpis:
            if k.reader:
                out.setdefault(k.reader, set()).update(f"{f.bucket}:{f.key}" for f in k.figure)
    return {r: sorted(v) for r, v in sorted(out.items())}


# ---------- words: one way to say whether a pattern is in a text ----------
def _alternatives(rx: str) -> list[str]:
    alts, depth, cur, esc = [], 0, "", False
    for ch in rx:
        if esc:
            cur, esc = cur + ch, False
            continue
        if ch == "\\":
            cur, esc = cur + ch, True
            continue
        depth += (ch == "(") - (ch == ")")
        if ch == "|" and depth == 0:
            alts.append(cur)
            cur = ""
            continue
        cur += ch
    return alts + [cur]


@lru_cache(maxsize=4096)
def _compiled(rx: str) -> tuple:
    """Each top-level alternative compiled: one holding an acronym (two capitals or more) in its own case, any other in any case
    (universe.layers.said's rule, so "\\bAC\\b" never matches the "ac" of a word)."""
    return tuple(re.compile(a, 0 if re.search(r"[A-Z]{2,}", a) else re.I) for a in _alternatives(rx) if a)


def says(rx: str, text: str) -> str | None:
    """The words of `text` that `rx` matches (the evidence), or None."""
    for c in _compiled(rx):
        m = c.search(str(text or ""))
        if m:
            return m.group(0)
    return None


# ---------- a layer's family ----------
def named_family(name: str, theme: str = "", company: bool = False) -> tuple[str, str]:
    """(family, the words that say it) a layer's own name says: of the lenses whose names it says and whose vetoes it does not, the one the
    theme's name says too ("Investment banking" in Capital markets), else the first by precedence."""
    for fam, sp in sorted(load().items(), key=lambda kv: (0 if theme and says(kv[1].theme, theme) else 1, kv[1].precedence, kv[0])):
        if sp.not_part(name, company):
            continue
        w = says(sp.part_rx, name) or (says(sp.place_names, name) if company and sp.place_names else None)
        if w:
            return fam, w
    return "", ""


def theme_family(theme: str, layer_name: str = "") -> tuple[str, str]:
    """(family, the words that say it) a theme's name says, less the lenses the layer's own name vetoes."""
    for fam, sp in sorted(load().items(), key=lambda kv: (kv[1].precedence, kv[0])):
        if sp.not_part(layer_name):
            continue
        if (w := says(sp.theme, theme)):
            return fam, w
    return "", ""


def family_for(layer: LayerDef, theme: str = "", company: bool = False) -> tuple[str, list[dict]]:
    """(family, evidence): the lens a layer is read through. R217: the family its companies settled (lens/placing, on every membership built
    since), when it has one. Else each lens scores its pattern's hits in the layer's name (WEIGHT name), builder A's LayerDef.family
    (layer_family) and the theme's name (theme); a veto in the layer's name puts the lens out. The best score wins; a tie keeps
    LayerDef.family, then the lens precedence. "" when nothing fits. The layer's description is never read (placing's note says why).
    deep206deck: `company`, a company's placement by its theme layer (company_engine/family): each lens's place_names count as its names
    and its place_vetoes as vetoes too (an equipment maker's layer is no power generator's for its deck); the theme engine calls without."""
    lib = load()
    if layer.family_by:
        return (layer.family if layer.family in lib else ""), [{"source": layer.family_by, "says": layer.family_why}]
    best: tuple | None = None
    for fam, sp in lib.items():
        ev = []
        if sp.not_part(layer.name, company):
            continue
        if (w := says(sp.part_rx, layer.name) or (says(sp.place_names, layer.name) if company and sp.place_names else None)):
            ev.append({"source": "name", "says": w})
        if layer.family == fam:
            ev.append({"source": "layer_family", "says": fam})
        if (w := says(sp.theme, theme)):
            ev.append({"source": "theme", "says": w})
        score = sum(WEIGHT[e["source"]] for e in ev)
        if not score:
            continue
        rank = (-score, 0 if layer.family == fam else 1, sp.precedence)
        if best is None or rank < best[0]:
            best = (rank, fam, ev)
    if best is None:
        return "", []
    return best[1], best[2]


# ---------- a company's KPI value ----------
def figure_of(cf: CompanyFigures | None, kpi: KPI) -> FigureValue | None:
    """The FigureValue a KPI reads for one company: the first of its `figure` keys the company carries (the reader interface)."""
    if cf is None:
        return None
    for f in kpi.figure:
        d = cf.ops.kpis if f.bucket == "ops" else getattr(cf, f.bucket)
        fv = d.get(f.key)
        if fv is not None:
            return fv
    return None


def in_range(kpi: KPI, fv: FigureValue | None) -> FigureValue | None:
    """F7: a value outside the KPI's plausible range is kept for display under check, never in a median."""
    if fv is None or kpi.range is None or not fv.usable():
        return fv
    lo, hi = kpi.range
    if lo <= float(fv.value) <= hi:
        return fv
    return fv.model_copy(update={"state": "check", "flags": list(fv.flags) + [f"F7: outside the {kpi.name} range"]})


# ---------- the step: a built model read through its lenses ----------
def _whole(model: ThemeModel, syms) -> list[str]:
    """Members counted as whole companies (a conglomerate counted by its segment has no whole-company KPI)."""
    return sorted(s for s in syms if s in model.companies and model.companies[s].decision.role == "core")


def _revenue(model: ThemeModel, sym: str) -> float | None:
    mc = model.companies.get(sym)
    fv = mc.figures.figures.get("revenue") if mc and mc.figures else None
    return float(fv.value) if fv is not None and fv.usable() else None


def kpi_agg_id(family: str, kid: str) -> str:
    return f"family:{family}:{kid}:median"


COUNT_POPULATED = "lens:kpis_populated:count"
COUNT_NOT_DISCLOSED = "lens:kpis_not_disclosed:count"


def apply(model: ThemeModel, segment_maps: dict | None = None) -> ThemeModel:
    """The model with its lens read through the library (pure). `segment_maps`: {family: {name: mapping}} from lens/mapping.maps_for (the
    AI fallback's validated answers, kept in the store); a name not in it is mapped by the rules."""
    from ..model import aggregates as A
    from . import mapping as M
    if not load():
        return model
    theme = model.header.name
    fams: dict[str, dict] = {}
    for x in model.layers:
        fam, ev = family_for(x.def_, theme)
        fams[x.def_.id] = {"family": fam, "evidence": ev, "layer_family": x.def_.family}
    # the theme's family by revenue (C6), over the families the parts are read through
    rev: dict[str, float] = {}
    cnt: dict[str, int] = {}
    for x in model.layers:
        f = fams[x.def_.id]["family"]
        if not f:
            continue
        a = model.aggregates.get(f"layer:{x.def_.id}:revenue:sum")
        rev[f] = rev.get(f, 0.0) + ((a.value or 0.0) if a else 0.0)
        cnt[f] = cnt.get(f, 0) + len(x.members)
    present = sorted(f for f in rev if cnt.get(f))
    if present:
        family = min(present, key=lambda f: (-rev[f], -cnt[f], load()[f].precedence))
    else:
        family = model.lens.family if get(model.lens.family) else ""
    aggs: dict[str, Aggregate] = {}
    status: dict[str, list[dict]] = {}
    for fam in present:
        sp = load()[fam]
        members = _whole(model, [s for x in model.layers if fams[x.def_.id]["family"] == fam for s in x.members])
        rows = []
        for k in (local_kpi(x, model.header.region) for x in sp.kpis if x.in_market(model.header.region)):   # int199: in dollars; deep206deck: its market's
            vals = {s: in_range(k, figure_of(model.companies[s].figures, k)) for s in members}
            a = A.median(f"family:{fam}", k.id, vals, unit=k.unit)
            aggs[a.id] = a
            rows.append({**k.to_json(), "ref": a.id, "status": "populated" if a.n else "not_disclosed", "n": a.n, "of": a.of})
        status[fam] = rows
    segments: dict = {}
    if family:
        rows = status.get(family) or []
        pop = [r["id"] for r in rows if r["status"] == "populated"]
        nd = [r["id"] for r in rows if r["status"] != "populated"]
        main = [r for r in rows if r.get("core", True)]          # ov266: the ones its page lists, so its title counts its own table
        for a in (A.count("lens", "kpis_populated", pop, of=len(rows)), A.count("lens", "kpis_not_disclosed", nd, of=len(rows)),
                  A.count("lens", "kpis_main", [r["id"] for r in main if r["status"] == "populated"], of=len(main)),
                  A.count("lens", "kpis_main_not", [r["id"] for r in main if r["status"] != "populated"], of=len(main))):
            aggs[a.id] = a
        segments, seg_aggs = _segments(model, family, fams, (segment_maps or {}).get(family) or {}, M)
        aggs.update(seg_aggs)
    lens = model.lens.model_copy(update={
        "family": family, "kpis": [r["id"] for r in status.get(family) or []], "segments": segments,
        "layer_families": {lid: v for lid, v in fams.items()}, "kpi_status": status})
    return model.model_copy(update={"lens": lens, "aggregates": dict(sorted({**model.aggregates, **aggs}.items()))})


def _segments(model: ThemeModel, family: str, fams: dict, maps: dict, M) -> tuple[dict, dict[str, Aggregate]]:
    """The family's segment mix and who-sells-what matrix, with every mapping's evidence."""
    from ..model import aggregates as A
    sp = load()[family]
    layers = [x for x in model.layers if fams[x.def_.id]["family"] == family]
    members = sorted({s for x in layers for s in x.members})
    whole = _whole(model, members)
    layer_map = {}
    for x in layers:
        lm = M.match_layer(sp, x.def_)
        if not lm["segment"] and (maps.get(x.def_.name) or {}).get("segment") in {g.id for g in sp.segments}:
            lm = maps[x.def_.name]
        layer_map[x.def_.id] = lm

    def layer_seg(lid: str) -> str | None:
        """A part's segment, for the mix and the matrix: only a mapping of its name (by the rules or the AI), never one read from its
        definition alone (low confidence: kept as evidence only)."""
        lm = layer_map.get(lid or "")
        return lm["segment"] if lm and lm["confidence"] in ("high", "medium") else None

    def seg_map(name: str) -> dict:
        got = maps.get(name)
        return got if got and got.get("segment") in {s.id for s in sp.segments} | {None} else M.match(sp, name)

    company_maps = {s: [{**seg_map(g.name), "share_pct": g.share_pct, "revenue": g.revenue, "period_end": g.period_end}
                        for g in model.companies[s].company.segments if g.name] for s in members}
    aggs: dict[str, Aggregate] = {}
    # reported basis: each company's own segment split, its amounts mapped onto the taxonomy
    amounts: dict[str, dict[str, float]] = {}
    for s in whole:
        r = _revenue(model, s)
        for g in company_maps.get(s) or []:
            amt = g["revenue"] if g["revenue"] is not None else (r * g["share_pct"] / 100 if r is not None and g["share_pct"] is not None else None)
            if amt is None or amt <= 0:
                continue
            tid = g["segment"] or "unmapped"
            amounts.setdefault(tid, {})[s] = amounts.get(tid, {}).get(s, 0.0) + amt
    reporters = sorted({s for d in amounts.values() for s in d})
    basis, mix, part_names = "none", [], {}
    if reporters:
        basis = "reported"
        tot_by = {s: sum(d.get(s, 0.0) for d in amounts.values()) for s in reporters}
        whole_a = A.total(f"family:{family}:seg", "revenue", tot_by, of=len(whole))
    else:
        # the parts' basis: each counted company's revenue under the taxonomy segment its part maps onto
        # ov r1 (non-bank lenders: "31.4% of the revenue of 304 companies" beside "303 companies"): the revenue that is in the theme's total
        total = model.aggregates.get("theme:revenue:sum")
        for x in layers:
            # ov r1 (Capital goods (India): Cables, transformers and electrical equipment makers, the second-largest part at 19.2%, drawn as "The
            # other parts"): a part placed in no segment is an area by its own name
            tid = layer_seg(x.def_.id) or f"part:{x.def_.id}"
            part_names[tid] = x.def_.name
            for s in _whole(model, [s for s in x.members if total is None or s in total.members]):
                r = _revenue(model, s)
                if r is not None and r > 0:
                    amounts.setdefault(tid, {})[s] = r
        tot_by = {s: v for d in amounts.values() for s, v in d.items()}
        whole_a = A.total(f"family:{family}:seg", "revenue", tot_by, of=len(whole))
        mapped = sum(v for t, d in amounts.items() if not t.startswith("part:") for v in d.values())
        if whole_a.value and mapped / whole_a.value * 100 >= MIX_MIN_SHARE:
            basis = "layers"
    if basis != "none" and whole_a.value:
        aggs[whole_a.id] = whole_a
        order = [g.id for g in sp.segments] + list(part_names) + ["unmapped"]
        for tid in sorted(amounts, key=order.index):
            part = A.total(f"family:{family}:seg:{tid}", "revenue", amounts[tid], of=len(whole))
            sh = A.share(f"family:{family}:seg:{tid}", "revenue", part, whole_a)
            aggs[part.id] = part
            aggs[sh.id] = sh
            seg = sp.seg(tid)
            mix.append({"id": tid, "name": seg.name if seg else part_names.get(tid) or "Not mapped to a segment", "ref": part.id, "share_ref": sh.id,
                        "members": part.members})
    # who sells what: a company marks a segment by its own reported segment, else by the part it is counted in
    rows = []
    for s in sorted(members, key=lambda s: (_revenue(model, s) is None, -(_revenue(model, s) or 0), s)):
        marks = {}
        for g in company_maps.get(s) or []:
            if g["segment"]:
                marks[g["segment"]] = {"basis": "segment", "says": g["name"]}
        if not marks:
            lid = model.companies[s].decision.layer_id
            if layer_seg(lid):
                marks[layer_seg(lid)] = {"basis": "layer", "says": layer_map[lid]["name"]}
        if marks:
            rows.append({"symbol": s, "marks": marks})
    cols = [g.id for g in sp.segments if any(g.id in r["marks"] for r in rows)]
    matrix = {"cols": cols, "rows": rows[:MATRIX_ROWS], "dropped": [r["symbol"] for r in rows[MATRIX_ROWS:]],
              "unmarked": [s for s in members if s not in {r["symbol"] for r in rows}]} if cols else {}
    return {"family": family, "taxonomy": [{"id": g.id, "name": g.name, "means": g.means} for g in sp.segments], "basis": basis,
            "mix": mix, "reported": {"n": len(reporters), "of": len(whole)}, "layers": layer_map, "companies": company_maps,
            "matrix": matrix}, aggs
