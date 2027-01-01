"""The theme engine's contracts (plan rev 2, section 3.4): the shapes every stage reads and writes, as pydantic models.

Rules for these shapes:
- They are frozen after release 1's day 2: later changes are additive only (a new optional field), never a rename or a removed field.
- Every model refuses unknown fields (extra="forbid"), so a typo is an error, not a silently dropped value.
- `to_json(x)` / `from_json(Cls, d)` are the one way in and out (aliases on, JSON-safe values), and what hashing.content_hash hashes.
- `json_schema()` exports every contract as JSON Schema (contracts.schema.json beside this file is its committed copy; a test checks the two
  agree, so the frontend's generated types never drift).

Vocabulary (closed sets, checked on load):
- Role: core | adjacent | supplier | customer | conglomerate_segment | excluded | unconfirmed. Only `core` at high or medium confidence is counted
  in totals (M1, owner decision 2).
- FigureState: ok | n.a. | unavailable | not_comparable | not_meaningful | one_off | check. Only `ok` enters an aggregate.
- Severity: P0 (blocks publishing) | P1 | P2.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_FILE = Path(__file__).with_name("contracts.schema.json")

Role = Literal["core", "adjacent", "supplier", "customer", "conglomerate_segment", "excluded", "unconfirmed"]
Confidence = Literal["high", "medium", "low"]
LayerRole = Literal["core", "adjacent"]
EvidenceKind = Literal["description_quote", "segment", "industry_code", "index_list", "filing", "owner"]
FigureState = Literal["ok", "n.a.", "unavailable", "not_comparable", "not_meaningful", "one_off", "check"]
Basis = Literal["consolidated", "standalone", "segment"]
PageStatus = Literal["ok", "404", "missing"]
Severity = Literal["P0", "P1", "P2"]
Grade = Literal["A", "B", "C", "F", "incomplete"]        # r1m: "incomplete": no P0, but a check that needs figures, revenue or a list had none
AggMethod = Literal["count", "sum", "median", "mean", "weighted", "share", "min", "max", "p10", "p90", "growth", "series"]

COUNTED_ROLES = ("core",)
COUNTED_CONFIDENCE = ("high", "medium")


class Contract(BaseModel):
    """Base of every contract: unknown fields refused, aliases accepted by name too."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


# ---------- A: universe and membership ----------
class SourceRef(Contract):
    """Where a fact came from: a kind ("page", "description", "filing", "index", "sector_metrics", "sector_ops", "owner", ...), a reference
    (a URL, a store key or a document id), the content hash of what was read, and its as-of date (ISO)."""
    kind: str
    ref: str = ""
    hash: str = ""
    as_of: str | None = None


class Listing(Contract):
    exchange: str = ""
    listed_on: str | None = None
    status: str = "listed"               # listed | delisted | suspended | renamed
    page_status: PageStatus = "ok"


class Segment(Contract):
    name: str
    share_pct: float | None = None
    revenue: float | None = None
    period_end: str | None = None
    source_ref: SourceRef | None = None


class Parent(Contract):
    symbol: str
    pct: float | None = None


class Company(Contract):
    symbol: str
    region: str
    name: str
    former_names: list[str] = []
    listing: Listing = Listing()
    industry_path: list[str] = []
    description_ref: SourceRef | None = None
    segments: list[Segment] = []
    parent: Parent | None = None


class Evidence(Contract):
    kind: EvidenceKind
    text: str
    source_ref: SourceRef | None = None
    hash: str = ""


LIST_ONLY = 10 ** 6            # a floor no part reaches: its companies are of several businesses, so they are a list with totals, no median, share or rank


class LayerDef(Contract):
    """A layer's contract (M2): its name (6 words or fewer, one business, theme acronyms kept), whether it is the theme's core business or
    adjacent to it, its lens family, its definition and what it includes and excludes, its order on the page, and its member floor (M5)."""
    id: str
    name: str
    role: LayerRole = "core"
    family: str = ""
    definition: str = ""
    includes: list[str] = []
    excludes: list[str] = []
    order: int = 0
    min_members: int = 3
    family_by: str = ""                 # R217: what settled `family` (lens/placing: companies | name | theme | none); "" not settled
    family_why: str = ""                # and the evidence, in words

    def no_business(self) -> bool:
        """Whether the part is no business of its own ("Other companies")."""
        return self.min_members >= LIST_ONLY


class MembershipDecision(Contract):
    symbol: str
    role: Role
    layer_id: str | None = None
    confidence: Confidence = "low"
    evidence: list[Evidence] = []
    reasons: list[str] = []
    vetoes: list[str] = []
    decided_by: str = "rule"             # rule | ai:<model> | owner
    input_hash: str = ""
    stage_version: int = 0

    def counted(self) -> bool:
        """Whether this member enters totals (M1, owner decision 2): core, at high or medium confidence."""
        return self.role in COUNTED_ROLES and self.confidence in COUNTED_CONFIDENCE


class CandidateCounts(Contract):
    total: int = 0
    by_source: dict[str, int] = {}       # industry, description_recall, segment_recall, must_list, map


class RecallItem(Contract):
    symbol: str
    source: str
    outcome: str                         # in | excluded | gap
    why: str = ""


class DataGap(Contract):
    symbol: str
    gap: str                             # no_description | page_404 | no_segments | no_figures


class Membership(Contract):
    theme_id: str
    region: str
    name: str
    concept_terms: list[str] = []
    layers: list[LayerDef] = []
    decisions: list[MembershipDecision] = []
    candidates: CandidateCounts = CandidateCounts()
    recall_report: list[RecallItem] = []
    data_gaps: list[DataGap] = []
    hash: str = ""


# ---------- B: figures ----------
class Period(Contract):
    label: str = ""                      # "Mar 2026", "Sep 2026 quarter"
    end: str | None = None               # the period's last day, ISO
    months: int | None = None


class FigureValue(Contract):
    """One figure with its provenance. `value` is None unless state is "ok", "one_off" or "check" (then it is kept for display, never for an
    aggregate unless "ok")."""
    key: str                             # metric_registry id (or a row key of the v1 company row where the registry has none)
    value: float | None = None
    unit: str = ""                       # "%", "x", "₹ crore", "$ million", "days", ...
    currency: str | None = None
    period: Period = Period()
    state: FigureState = "ok"
    flags: list[str] = []
    basis: Basis = "consolidated"
    source: SourceRef = SourceRef(kind="page")
    # f4 round 2: the flag every surface says in words (figures/marks.MARKS: "gain", "unreconciled", "check", "unusual"; "" none)
    # and the short note that says what it is, decided once in the figures stage (figures/bounds.apply)
    mark: str = ""
    note: str = ""

    def usable(self) -> bool:
        return self.state == "ok" and self.value is not None


class Quarter(Contract):
    period_end: str | None               # ISO; None when the label could not be read (state "check")
    label: str                           # "Sep 2026", from the period end, never from a filing date (F8)
    sales: float | None = None
    profit: float | None = None
    sales_yoy: float | None = None
    state: FigureState = "ok"


class Fx(Contract):
    currency: str
    rate: float | None = None
    at: str | None = None


class Ops(Contract):
    profile: str | None = None           # sector_ops profile, chosen by the lens family (F7), never by sector_ops.profile_of
    family: str = ""
    kpis: dict[str, FigureValue] = {}


class SegmentAttr(Contract):
    """A conglomerate's theme segment (F5): the segment counted, its share of revenue and the revenue attributed."""
    segment: str
    share_pct: float | None = None
    revenue: float | None = None
    period_end: str | None = None
    state: FigureState = "ok"
    why: str = ""


class Holding(Contract):
    period_end: str
    promoter: float | None = None
    fii: float | None = None
    dii: float | None = None


class Close(Contract):
    price: float | None = None
    date: str | None = None


class Event(Contract):
    kind: str                            # results_due | results_filed | action | red_flag | fund_raise | insider_buy | pledge
    date: str | None = None
    text: str = ""
    source: SourceRef | None = None


class CompanyFigures(Contract):
    symbol: str
    region: str = ""
    piece_hash: str = ""                 # content hash of the stored page facts these figures were read from (F1)
    fx: Fx | None = None
    figures: dict[str, FigureValue] = {}
    history: dict[str, list[FigureValue]] = {}
    quarters: list[Quarter] = []
    working_capital: dict[str, FigureValue] = {}
    lender: dict[str, FigureValue] = {}
    insurer: dict[str, FigureValue] = {}
    us: dict[str, FigureValue] = {}
    ops: Ops = Ops()
    segments_attr: list[SegmentAttr] = []
    shareholding: list[Holding] = []
    close: Close = Close()
    events: list[Event] = []
    # R1 bridge only (removed with v1 in release 3): the validated v1 company row these figures were read from, which compat hands to the
    # v1 renderers unchanged. Nothing in the engine reads a number from it.
    legacy_row: dict[str, Any] | None = None


# ---------- C: the theme model ----------
class Excluded(Contract):
    symbol: str
    why: str


class Aggregate(Contract):
    """One number computed once (model/aggregates.py is the only writer), e.g. id "layer:<id>:ebitda_margin:median"."""
    id: str
    metric: str
    method: AggMethod
    value: float | None = None
    n: int = 0                           # members whose value entered
    of: int = 0                          # members it applies to
    members: list[str] = []
    excluded: list[Excluded] = []
    complete: bool = True                # F2: False when a top-quartile value is missing
    scope: str = "theme"                 # "theme" | "layer:<id>"
    unit: str = ""
    extra: dict[str, Any] = {}           # e.g. {"min", "max", "p10", "p90", "year"}


class SeriesPoint(Contract):
    label: str
    end: str | None = None
    value: float | None = None


class Series(Contract):
    id: str
    metric: str
    points: list[SeriesPoint] = []
    n: int = 0
    members: list[str] = []
    scope: str = "theme"
    unit: str = ""


class Header(Contract):
    theme_id: str
    region: str
    name: str
    engine_version: str
    built_at: str                        # ISO; not part of the model's content hash
    prices_as_of: str | None = None
    figures_as_of: str | None = None
    input_hashes: dict[str, str] = {}


class ModelLayer(Contract):
    def_: LayerDef = Field(alias="def")
    members: list[str] = []              # counted (core, high/medium) symbols
    adjacent: list[str] = []             # listed, never counted
    aggregate_ids: list[str] = []


class ModelCompany(Contract):
    company: Company
    decision: MembershipDecision
    figures: CompanyFigures | None = None


class Lens(Contract):
    family: str = ""
    kpis: list[str] = []
    segments: dict[str, Any] = {}
    seasonality: dict[str, Any] = {}
    working_capital: dict[str, Any] = {}
    peer_shares: dict[str, Any] = {}
    capex_intensity: float | None = None
    operating_leverage: float | None = None
    family_ratios: dict[str, Any] = {}
    # release 3 (additive; lens/library.py): the family each layer is read through, with its evidence ({layer id: {"family", "evidence",
    # "layer_family"}}), and each family's KPIs with their status ({family: [{"id", "name", "definition", "unit", "direction", "period",
    # "source_kind", "figure", "reader", "range", "ref", "status": populated | not_disclosed, "n", "of"}]})
    layer_families: dict[str, Any] = {}
    kpi_status: dict[str, list[dict[str, Any]]] = {}


class Claims(Contract):
    tailwinds: list[dict[str, Any]] = []
    risks: list[dict[str, Any]] = []


class ThemeModel(Contract):
    header: Header
    layers: list[ModelLayer] = []
    companies: dict[str, ModelCompany] = {}
    aggregates: dict[str, Aggregate] = {}
    series: dict[str, Series] = {}
    lens: Lens = Lens()
    claims: Claims = Claims()
    events: dict[str, Any] = {}
    ownership: dict[str, Any] = {}
    changes: dict[str, Any] = {}


# ---------- H: gates ----------
class Finding(Contract):
    code: str                            # "M1", "F2", ...
    severity: Severity
    subject: str = ""                    # a symbol, a layer id or an aggregate id
    message: str = ""
    refs: list[str] = []


class GateReport(Contract):
    stage: str                           # "membership" | "figures" | "run"
    findings: list[Finding] = []
    counts: dict[str, int] = {}          # {"P0": n, "P1": n, "P2": n}
    score: int = 100
    grade: Grade = "A"
    passed: bool = True                  # no P0
    input_hash: str = ""
    incomplete: list[str] = []           # r1m: what a check needed and did not have (figures, revenue, must-lists, segments), said plainly


# ---------- D-F: insights, narrative and documents (stubs in release 1; filled in release 2) ----------
class Insight(Contract):
    id: str
    kind: str
    data_refs: list[str] = []
    text: str = ""                       # figure-free; numbers come from {agg:id} slots (N1)
    family: str = ""                     # release 2 (additive): the business family a ranking is within (never across families)
    question: bool = False               # release 2 (additive): a question the figures raise, not a finding


class Narrative(Contract):
    blurbs: dict[str, str] = {}
    layer_text: dict[str, str] = {}
    headlines: dict[str, str] = {}


class Block(Contract):
    kind: str
    id: str = ""
    data_refs: list[str] = []
    rows: list[dict[str, Any]] = []      # display rows: pre-formatted strings plus raw values
    priority: int = 0
    span: int = 12
    min_h: float = 0.0
    splittable: bool = False
    how_to_read: str = ""
    excluded_note: str = ""
    # release 2 (additive; docs/spec.py documents the row and cell shapes): the block's own title, a table's columns
    # [{"id", "label", "numeric"}], and a visual's parameters (e.g. a money-flow map's actors and flows, a time line's headline point)
    title: str = ""
    columns: list[dict[str, Any]] = []
    meta: dict[str, Any] = {}
    visual: bool = False                 # a chart, diagram or infographic (a section's first block is one: picture-first)


class DocSection(Contract):
    id: str
    title: str = ""
    blocks: list[Block] = []
    # release 2 (additive): the section's headline as plain text and as spans ([{"text"} | {"text", "ref", "value", "fmt"}]: every number
    # in it is a span naming the model id it prints, C1), and the section's kind in the analysis/guide/web order
    headline: str = ""
    headline_spans: list[dict[str, Any]] = []
    kind: str = ""


class DocSpec(Contract):
    # cdeck0 (company plan 3.2, additive): a company's deck and web page are DocSpecs of their own kinds, drawn by the same layout and renderers
    # feat207cmp (additive): a comparison deck of two to four companies and its web page (company_engine/compare)
    kind: Literal["web", "analysis", "guide", "company", "company_web", "compare", "compare_web"]
    theme_id: str
    sections: list[DocSection] = []
    # release 2 (additive): the theme's header (name, region, dates as model refs), the counts every surface prints (C4, parity), and the
    # sections left out with why (no data for them in the model)
    header: dict[str, Any] = {}
    counts: dict[str, Any] = {}
    omitted: list[dict[str, Any]] = []


ALL = (SourceRef, Listing, Segment, Parent, Company, Evidence, LayerDef, MembershipDecision, CandidateCounts, RecallItem, DataGap, Membership,
       Period, FigureValue, Quarter, Fx, Ops, SegmentAttr, Holding, Close, Event, CompanyFigures, Excluded, Aggregate, SeriesPoint, Series,
       Header, ModelLayer, ModelCompany, Lens, Claims, ThemeModel, Finding, GateReport, Insight, Narrative, Block, DocSection, DocSpec)


def to_json(x: Contract) -> dict:
    """A contract as plain JSON data (aliases on: a model layer's "def")."""
    from .hashing import dump_model
    return dump_model(x)


def from_json(cls: type[Contract], d: dict) -> Contract:
    return model_from_json(d) if cls is ThemeModel else cls.model_validate(d)


def model_from_json(d: dict) -> ThemeModel:
    """A stored theme model read back, a company at a time (R218, as hashing.dump_model writes it: one validation of a 300-company model
    holds the interpreter for the whole of it)."""
    cos = d.get("companies") if isinstance(d, dict) else None
    if not isinstance(cos, dict):
        return ThemeModel.model_validate(d)
    return ThemeModel.model_validate({**d, "companies": {k: v if isinstance(v, ModelCompany) else ModelCompany.model_validate(v) for k, v in cos.items()}})


def json_schema() -> dict:
    """Every contract's JSON Schema, keyed by name (the source of the frontend's generated types)."""
    return {c.__name__: c.model_json_schema(by_alias=True) for c in ALL}


def schema_text() -> str:
    return json.dumps(json_schema(), indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def write_schema(path: Path = SCHEMA_FILE) -> None:
    path.write_text(schema_text(), encoding="utf-8")
