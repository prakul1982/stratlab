"""The company engine's contracts (company plan 3.3): the shapes its stages read and write, as pydantic models.

Rules for these shapes (as the theme engine's, theme_engine/contracts.py):
- They are a skeleton in phase 0 and frozen after phase 1's day 2: later changes are additive only (a new optional field), never a rename
  or a removed field.
- Every model refuses unknown fields (extra="forbid"), so a typo is an error, not a silently dropped value. That is also how the rules
  that are never printed are held in the shapes: the management report card's score has no field (plan 9.1), so a view carrying it is
  refused.
- `to_json(x)` / `from_json(Cls, d)` are the one way in and out, and what hashing.content_hash hashes.
- `json_schema()` exports every contract as JSON Schema (contracts.schema.json beside this file is its committed copy; a test checks the two
  agree).

Reused from the theme engine's contracts, unchanged: SourceRef, Period, FigureValue, Quarter, Holding, Close, Event, Segment, Aggregate,
Finding, GateReport, DocSpec. Statement lines, ratio ids and segment states are closed sets checked on load (STATEMENT_LINES,
STANDALONE_LINES, RATIO_IDS)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator

from ..theme_engine.contracts import (Aggregate, Close, Contract, DocSpec, Event, FigureValue, Finding, GateReport, Holding, Period, Quarter,
                                      Segment, SourceRef)

SCHEMA_FILE = Path(__file__).with_name("contracts.schema.json")

StatementBasis = Literal["consolidated", "standalone"]
FamilyEvidenceKind = Literal["theme_layer", "industry", "words"]
ValuationBasis = Literal["pe", "pb", "ev_ebitda", "p_ev"]
KpiStatus = Literal["populated", "not_disclosed"]
SegmentsState = Literal["ok", "one_segment", "not_disclosed", "not_read_yet"]
TradeKind = Literal["insider", "sast", "bulk", "block"]
TradeSide = Literal["bought", "sold", "pledged", "released", "invoked"]
PromiseResult = Literal["met", "missed", "pending", "unchecked"]
ChangeRole = Literal["CFO", "CS", "CEO/MD", "independent director", "auditor"]
ChangeKind = Literal["resigned", "appointed", "term_ended"]
# phase 3 (additive): "assigned", a new rating on a new instrument
RatingAction = Literal["upgrade", "downgrade", "reaffirm", "watch", "withdrawn", "not_cooperating", "assigned"]
FlagGroup = Literal["cash", "working_capital", "related_party", "pledge", "insider", "dilution", "capex", "other_income", "exceptional",
                    "consolidation", "auditor", "management", "rating", "concentration", "tax", "positive",
                    "other"]                     # cdeck3b follow-up (additive): a default, the lens families' own measures
FlagDirection = Literal["check", "positive"]
Standing = Literal["beyond_p90", "above_median", "within_range", "below_p10", "no_comparison"]
FlagState = Literal["shown", "held", "history"]
GapWhy = Literal["not_disclosed", "not_read_yet", "not_filed_in_market", "source_unavailable", "too_few_peers"]
# phase 2 (additive, builder A)
MedianState = Literal["ok", "few"]                  # a family median of 3 or more companies, else "few" (never a number)
CoverState = Literal["ok", "none_filed", "not_read_yet", "not_filed_in_market"]
BandState = Literal["ok", "short", "not_read_yet", "not_meaningful"]
# phase 3 (additive, builder A): a filings reader's state. "ok": read, and what is printed is what the filing says; "not_read": the filing
# exists or may exist but is not stored yet, or its shape is not one the reader knows (never a guess); "not_filed": the window was read and
# nothing of the kind is filed, or the market has no such filing
ReadState = Literal["ok", "not_read", "not_filed"]
# the lines a results filing (the exchange's integrated filing, general format) is read into, each in ₹ crore (eps in ₹)
FILED_LINES = ("revenue", "other_income", "total_income", "expenses", "finance_costs", "dep", "pbt_before_exceptional", "exceptional",
               "pbt", "tax", "profit", "profit_owners", "eps")

# the statement lines (plan 3.3), each a FigureValue a year; capex_reported is a flag a year of its own (Statements.capex_reported)
STATEMENT_LINES = (
    # P&L
    "sales", "expenses", "ebitda", "opm", "other_income", "interest", "dep", "operating_income", "pbt", "tax_pct", "profit", "profit_owners", "eps", "dividend_payout",
    # balance sheet
    "equity_capital", "reserves", "net_worth", "borrowings", "other_liabilities", "fixed_assets", "cwip", "investments", "other_assets", "cash",
    # cash flow
    "cfo", "cfi", "cff", "capex", "fcf",
    # the Ratios table
    "receivable_days", "inventory_days", "payable_days", "ccc", "wc_days", "roce",
    # derived
    "roe", "shares",
    # us211: worked out for a US company (figures/us_account): EBITDA less depreciation and net profit
    "after_ebitda",
)
STANDALONE_LINES = ("sales", "profit", "net_worth", "borrowings")
# the ratios worked out once (model/ratios.py, the only writer), plan 3.3
RATIO_IDS = (
    "sales_cagr_3y", "sales_cagr_5y", "sales_cagr_10y", "profit_cagr_3y", "profit_cagr_5y", "profit_cagr_10y",
    "ebitda_margin", "operating_margin", "net_margin", "roe", "roce", "roa",
    "cfo_to_profit", "cfo_to_profit_5y", "cfo_to_profit_10y", "capex_to_dep", "fcf_margin",
    "debt_equity", "debt_ebitda", "interest_cover",
    "cwip_share", "other_income_share_of_pbt", "effective_tax", "share_count_growth_5y", "dividend_payout",
)


def _closed(names, allowed, what: str):
    bad = sorted(set(names) - set(allowed))
    if bad:
        raise ValueError(f"not {what}: {', '.join(bad)}")


# ---------- A: identity ----------
class FamilyEvidence(Contract):
    kind: FamilyEvidenceKind
    text: str
    source_ref: SourceRef | None = None


class CompanyHeader(Contract):
    symbol: str
    region: str
    name: str
    former_names: list[str] = []
    exchange: str = ""
    isin: str = ""
    industry_path: list[str] = []
    family: str = ""
    family_evidence: list[FamilyEvidence] = []
    basis: StatementBasis = "consolidated"
    basis_note: str = ""
    fye_month: int | None = Field(default=None, ge=1, le=12)
    currency: str = ""
    unit: str = ""                       # "₹ crore", "$ million"
    listed_on: str | None = None
    demerger_on: str | None = None
    # phase 1 (additive): segments in 2 or more families, none above 60% (family.py, plan 3.5): the largest segment's family is kept and
    # the family KPIs that need one business are off
    diversified: bool = False
    # phase 1 (additive, K9): the date of a results filing the statements predate (stock_pages.annual_behind); the cover says "figures
    # before the <date> results". None when the statements are of the latest filed year
    figures_before: str | None = None
    engine_version: str = ""
    built_at: str = ""                   # ISO; not part of the model's content hash (hashing.model_hash)
    prices_as_of: str | None = None
    figures_as_of: str | None = None
    latest_filing_at: str | None = None
    input_hashes: dict[str, str] = {}


class ThemeLink(Contract):
    theme_id: str
    name: str = ""
    layer_id: str = ""
    layer_name: str = ""
    role: str = ""
    counted: bool = False
    url: str = ""
    model_key: str = ""


# ---------- B: figures ----------
class YearCol(Contract):
    label: str                           # "Mar 2026", from the period end
    end: str | None = None
    months: int | None = None


class Restated(Contract):
    year: str
    line: str
    before: float | None = None
    now: float | None = None
    seen_at: str | None = None


class NotComparable(Contract):
    year: str
    why: str                             # a 9- or 15-month year, a demerger


class Statements(Contract):
    basis: StatementBasis = "consolidated"             # phase 1 (additive, K2): the one basis of `lines` (`standalone` is the other one)
    years: list[YearCol] = []
    lines: dict[str, list[FigureValue]] = {}           # line id (STATEMENT_LINES) -> a FigureValue a year, in `years` order
    capex_reported: list[bool] = []                    # whether a year's capex is the filed one (Release 236: never worked out from the balance sheet)
    standalone: dict[str, list[FigureValue]] = {}      # STANDALONE_LINES, from the standalone page Screener._both already reads
    restated: list[Restated] = []
    not_comparable: list[NotComparable] = []
    source: SourceRef | None = None
    # phase 3 (additive): consolidated against standalone profit by year (the long piece's standalone summary)
    vs_standalone: ConsolidationGap | None = None

    @field_validator("lines")
    @classmethod
    def _lines(cls, v):
        _closed(v, STATEMENT_LINES, "statement lines")
        return v

    @field_validator("standalone")
    @classmethod
    def _standalone(cls, v):
        _closed(v, STANDALONE_LINES, "standalone lines")
        return v


class CompanyQuarter(Quarter):
    """A quarter (theme Quarter: period_end, label from the period end, sales, profit, sales_yoy, state) with the company's own lines."""
    opm: float | None = None
    other_income: float | None = None
    exceptional: float | None = None
    eps: float | None = None
    operating_margin: float | None = None              # rel225: a US company's operating income over its revenue (`opm` is its EBITDA margin)
    profit_yoy: float | None = None


class Seasonality(Contract):
    shares: dict[str, float] = {}        # "Q1".."Q4" -> share of the year's sales, %
    years: int = 0

    @field_validator("shares")
    @classmethod
    def _quarters(cls, v):
        _closed(v, ("Q1", "Q2", "Q3", "Q4"), "quarters")
        return v


class Quarterly(Contract):
    basis: StatementBasis = "consolidated"             # phase 1 (additive, K2)
    source: SourceRef | None = None                    # phase 1 (additive)
    quarters: list[CompanyQuarter] = Field(default=[], max_length=13)
    seasonality: Seasonality = Seasonality()
    months: int = 3                                    # ov r32: 6 where the company files its results by half-years (app/half_years.py)


class Ratios(Contract):
    """Every ratio and growth rate, worked out once (model/ratios.py): one value (`values`) or a value a year (`series`), by RATIO_IDS."""
    values: dict[str, FigureValue] = {}
    series: dict[str, list[FigureValue]] = {}

    @field_validator("values", "series")
    @classmethod
    def _ids(cls, v):
        _closed(v, RATIO_IDS, "ratio ids")
        return v


class KpiMedian(Contract):
    """Phase 2 (additive): a lens measure's family median in one period: the median of `n` same-family companies' values for that
    period (`members` named), printed only when n >= 3 (state "ok"); with fewer it is "few" and has no value."""
    label: str
    end: str | None = None
    value: float | None = None
    n: int = 0
    state: MedianState = "few"
    members: list[str] = []


class WorkedOut(Contract):
    """depth210: how a measure the company does not state was worked out from its own filed figures: `words` around `parts` (one more word
    than parts), each part a figure of its own ("kpi:<id>:part:<i>"), so the page says the arithmetic and prints no number in words."""
    words: list[str] = []
    parts: list[FigureValue] = []


class LensKpi(Contract):
    id: str
    name: str = ""
    unit: str = ""
    values: list[FigureValue] = []       # by period
    family_median: FigureValue | None = None
    status: KpiStatus = "not_disclosed"
    # phase 1 (additive, figures/sector.py): the lens file's own words for the measure, and why a KPI with no value has none: "not_read_yet"
    # (printed "not stored yet": none of the sources it is read from is stored for the company), "not_disclosed" (the stored sources were
    # looked in and none states it), "source_unavailable" (the measure does not apply here, e.g. a diversified company's one-business KPI)
    definition: str = ""
    direction: str = ""                  # higher | lower | neutral (the lens file's)
    period: str = ""                     # quarter | year | month | ttm (the lens file's)
    source_kind: str = ""                # the lens file's source kind ("sector_metrics", "presentation", "page", ...)
    gap: GapWhy | None = None
    # phase 2 (additive, figures/sector.py): the measure over its stored periods, oldest first (at most 12, one a period end, each labelled
    # by its period's end, "Sep 2026"; the current figure, values[0], is the point of its own period), each a FigureValue with its own
    # period and source; and the family's median in each of those periods (`medians`, the same labels, a median of 3 or more same-family
    # companies, else state "few" and no value)
    history: list[FigureValue] = []
    medians: list[KpiMedian] = []
    core: bool = True                    # the lens file's core flag (lens174): core measures lead the page, the rest go to the appendix
    part: str = ""                       # depth210 (additive): the reported business it is a measure of ("Retail"), "" for the company's own industry's
    worked: WorkedOut | None = None      # depth210 (additive): the arithmetic of values[0] when it is worked out (figures/worked.py)


class CompanyLens(Contract):
    family: str = ""
    kpis: list[LensKpi] = []
    valuation_basis: ValuationBasis = "pe"
    pages: list[str] = []                # the lens file's "company" block (theme_engine/lens/library.company_block)
    # phase 1 (additive): the rest of the family's "company" block (standard pages it skips, its peer scatter's two measures), and the
    # stored sources its KPIs were looked for in ("" when none is stored)
    skip: list[str] = []
    peer_scatter: list[str] = []
    checked_in: str = ""
    # phase 2 (additive): the lender's and insurer's pages (lenders_quality, lenders_funding, lenders_capital, insurers) -> the lens KPI ids
    # of this company each page reads, in page order (only ids the lens carries); empty for other families
    groups: dict[str, list[str]] = {}
    history_periods: int = 0             # the most periods any KPI's history holds
    flags_skip: list[str] = []           # the family's "company" block (phase 3's checks read them)
    flags_extra: list[str] = []


class SegmentRow(Contract):
    name: str
    revenue: float | None = None
    share_pct: float | None = None
    ebit: float | None = None
    mapped_to: str | None = None         # the lens taxonomy's segment id
    # cdeck2a follow-up (additive): the segment's EBIT margin, %: as the source states it, else its EBIT over its revenue when both are
    # stated; None when either is not disclosed (never estimated)
    ebit_margin: float | None = None


class SegmentPeriod(Contract):
    period_end: str | None = None
    segments: list[SegmentRow] = []
    source_ref: SourceRef | None = None
    label: str = ""                      # phase 2 (additive): "Sep 2026", from the period end ("" when the source names none)
    unit: str = ""                       # the revenue's unit ("₹ crore"); "" when only shares are stated
    basis: str = ""                      # "revenue" | "share": what the source states for the segments
    share_of: str = "revenue"            # live206 (additive): what the stated shares are of (figures/segments.SHARE_OF's ids)


class Segments(Contract):
    periods: list[SegmentPeriod] = []
    state: SegmentsState = "not_read_yet"
    # phase 2 (additive, figures/segments.py): the lens family whose taxonomy `mapped_to` names, what the state means in plain words
    # ("one reported segment", "looked for in its latest presentation, not found"), and the segments' families (a conglomerate's)
    taxonomy: str = ""
    note: str = ""
    families: dict[str, float] = {}      # lens family -> share of the latest period's revenue, % (only segments placed in a family)


class PeerMember(Contract):
    symbol: str
    name: str = ""
    family: str = ""                     # phase 1 (additive, K6): the member's own lens family ("" when unknown: not in the median)
    figures: dict[str, FigureValue] = {}
    source: SourceRef | None = None
    price_at: str | None = None          # ov r1 (additive): the day of the close its multiples stand on


class Peers(Contract):
    basis: str = ""                      # "theme:<id>/layer:<id>" | "industry:<name>"
    family: str = ""                     # phase 1 (additive, K6): the company's own family
    min_peers: int = 3                   # K6: peers with a figure its median needs (us211: one number on every page; it was 4, over medians of 3)
    enough: bool = False                 # phase 1 (additive, K6): min_peers or more peers with figures; else "too few peers"
    members: list[PeerMember] = []
    aggregates: dict[str, Aggregate] = {}
    self_excluded: bool = True           # the company is never in its own peers' median (K6)

    @model_validator(mode="after")
    def _self_out(self):
        if not self.self_excluded:
            raise ValueError("the company is always outside its own peers' median (K6)")
        return self


class LeftOut(Contract):
    """rel247: a run of month ends left out of a multiple's history, by its first and last month ("Jun 2022"), and why: "nil" (no profit, book value or
    EBITDA to set the price against) or "far" (far beyond the rest: model/valuation.far_from)."""
    first: str
    last: str
    why: str


class ValuationBand(Contract):
    series: list[FigureValue] = []       # the multiple at each month end
    median: FigureValue | None = None
    p10: FigureValue | None = None
    p90: FigureValue | None = None
    # phase 2 (additive, model/valuation.py): which multiple, the months it covers, how its denominator was taken, its latest point, the
    # months left out (a loss, no book) and why a band is not drawn ("short": fewer than BAND_MIN_MONTHS month ends)
    metric: str = ""
    state: BandState = "not_read_yet"
    months: int = 0
    since: str | None = None
    until: str | None = None
    basis: str = ""
    current: FigureValue | None = None
    excluded: int = 0
    note: str = ""
    left_out: list[LeftOut] = []         # rel247 (additive): the months not in `series`, nor in the median and the percentiles


class AssumeRow(Contract):
    discount_rate: float
    exit_multiple: float
    implied_growth_10y: float | None = None
    exit_basis: str = ""                 # phase 2 (additive): "family_median" | "own_median": where the exit multiple comes from
    metric: str = ""                     # "pe" (profit growth) | "pb" (book-value growth)


class Assumes(Contract):
    """What the price assumes: arithmetic over stated inputs only, never a single "fair value" (S2)."""
    grid: list[AssumeRow] = []
    inputs_named: list[str] = []
    company_history: dict[str, FigureValue] = {}     # "3y", "5y", "10y"
    family_median: FigureValue | None = None
    # phase 2 (additive, model/valuation.py): what grows ("profit" | "book"), the multiple, the price and the earnings or book the grid
    # starts from, the exit multiples it uses (exit basis -> FigureValue), the years, the plain note and why a grid is not made
    grows: str = ""
    metric: str = ""
    years: int = 10
    price: Close | None = None
    start: FigureValue | None = None
    exits: dict[str, FigureValue] = {}
    discount_rates: list[float] = []
    note: str = ""
    state: BandState = "not_read_yet"
    why: str = ""
    # deep206deck (additive): the growth delivered is a share's (book value or profit over the year's share count), and the years whose
    # share count rose ratios.SHARE_JUMP% or more (new shares issued: a merger, a large issue)
    per_share: bool = False
    issued: list[str] = []


class Valuation(Contract):
    close: Close = Close()
    cap: FigureValue | None = None
    pe: FigureValue | None = None
    pb: FigureValue | None = None
    ev_ebitda: FigureValue | None = None
    div_yield: FigureValue | None = None
    history: dict[str, ValuationBand] = {}           # metric ("pe" | "pb" | ...) -> its band
    assumes: Assumes = Assumes()
    pe_on: str = ""                      # ov r1 (additive): "ttm" where today's P/E is on the last twelve months' earnings, not the last full year's


class OwnershipQuarter(Contract):
    period_end: str
    promoter: float | None = None
    fii: float | None = None
    dii: float | None = None
    govt: float | None = None
    public: float | None = None
    others: float | None = None
    holders_count: int | None = None
    pledge_pct: float | None = None


class NamedHolder(Contract):
    holder: str
    pct: float | None = None
    change_pts: float | None = None
    quarter: str = ""
    kind: str = ""
    # us211 (additive): a US holder above 5%: its shares, the day its filing was made and the filing
    shares: float | None = None
    filed: str | None = None
    url: str = ""
    split: str = ""                      # rel225: the split since the filing its shares are restated for ("10 for one")
    stale: bool = False                  # rel225: filed over fifteen months ago


class Trade(Contract):
    date: str
    kind: TradeKind
    who: str = ""
    category: str = ""
    side: TradeSide
    qty: float | None = None
    value: float | None = None
    pct_after: float | None = None
    url: str = ""
    filed: str | None = None             # phase 2 (additive): the day it was disclosed
    mode: str = ""                       # "market" | "off_market" | "pledge" | ... (the exchange's mode, as filings.py reads it)
    price: float | None = None
    title: str = ""                      # us211 (additive): a US insider's office as filed ("Chief Financial Officer")
    planned: bool = False                # us211 (additive): under a trading plan adopted beforehand (SEC Rule 10b5-1)


class TradeQuarter(Contract):
    """Phase 2 (additive): one calendar quarter's trades: net value (bought less sold, the filed values) of the promoter group and of
    insiders (directors, officers, employees), and the counts by side."""
    quarter: str                         # "Sep 2026", from the quarter's end
    end: str
    promoter_net_value: float | None = None
    insider_net_value: float | None = None
    bought_value: float | None = None    # us211 (additive): insiders' purchases and sales apart
    sold_value: float | None = None
    bought: int = 0
    sold: int = 0
    pledged: int = 0
    released: int = 0
    invoked: int = 0


class TradeCoverage(Contract):
    """Phase 2 (additive): what is stored for one kind of trade, and over which days: "ok" (rows stored), "none_filed" (the window was
    read and none was filed), "not_read_yet" (the window is not stored), "not_filed_in_market" (the kind does not exist in the market)."""
    kind: TradeKind
    state: CoverState = "not_read_yet"
    since: str | None = None
    until: str | None = None
    n: int = 0
    source: str = ""


class TradeSummary(Contract):
    window: str = ""
    promoter_net_value: float | None = None
    insider_net_value: float | None = None
    pledges: int = 0
    releases: int = 0
    invocations: int = 0
    # phase 2 (additive, figures/trades.py)
    since: str | None = None
    until: str | None = None
    by_quarter: list[TradeQuarter] = []
    counts: dict[str, int] = {}          # trade kind -> rows in the window
    largest: list[int] = []              # indexes into Ownership.trades of the largest by value, largest first (at most 5)
    unit: str = ""                       # the values' unit ("₹ crore")
    # us211 (additive): insiders' purchases and sales in the market, each summed and counted, and the sales made under a plan
    bought_value: float | None = None
    sold_value: float | None = None
    planned_value: float | None = None
    bought_n: int = 0
    sold_n: int = 0
    planned_n: int = 0


class PledgeQuarter(Contract):
    """Phase 3 (additive, figures/ownership.py from shareholders.py's parse of the shareholding filing): the promoter group's shares and
    those pledged (and, where the filing states it apart, encumbered in any way: pledges, non-disposal undertakings, others) at a quarter's
    end. pledge_pct is pledged shares over the promoter group's shares (%), pledge_pct_of_company over all shares (%); None when not
    stated. state: "ok" (read from the filing, 0 included), "not_read" (the filing stored was read before pledges were parsed, or its
    shape is not known)."""
    period_end: str
    label: str = ""
    promoter_shares: float | None = None
    pledged_shares: float | None = None
    encumbered_shares: float | None = None
    pledge_pct: float | None = None
    encumbered_pct: float | None = None
    pledge_pct_of_company: float | None = None
    state: ReadState = "not_read"
    filed: str | None = None
    url: str = ""


class OfficerHolding(Contract):
    """us211: a US director's or officer's shares in the company's proxy statement (its table of beneficial ownership)."""
    name: str
    shares: float | None = None
    pct: float | None = None             # of the class, where the table states one
    under_one: bool = False              # the table marks it as under 1%


class OtherTrades(Contract):
    """us211: a US insider's filed transactions that are no purchase or sale in the market, counted by what they are."""
    kind: str                            # "grant" | "exercise" | "tax" | "gift" | "other"
    n: int = 0
    shares: float = 0.0


class UsOwners(Contract):
    """us211: who owns a US company as the SEC has it filed (figures/us_owners.py): the holders above 5% are Ownership.named."""
    officers: list[OfficerHolding] = []
    group: OfficerHolding | None = None          # "all directors and executive officers as a group"
    group_n: int | None = None
    proxy_date: str | None = None
    proxy_url: str = ""
    others: list[OtherTrades] = []


class ReturnYear(Contract):
    """us211: one fiscal year's cash returned to shareholders ($ million; the diluted share count in million shares)."""
    end: str
    label: str = ""
    dividends: float | None = None
    buybacks: float | None = None
    issued: float | None = None
    total: float | None = None
    cfo: float | None = None
    capex: float | None = None
    fcf: float | None = None
    of_fcf: float | None = None          # the total over free cash flow, %
    profit: float | None = None
    of_profit: float | None = None       # the total over net profit, % (a lender's or an insurer's)
    shares: float | None = None


class Newest(Contract):
    """rel225: the company's newest filed figures, in the statements' unit (app/latest_figures.py): the last four quarters' sales and EBITDA to `to`
    ("Sep 2026"), and one balance sheet's borrowings, cash, short-term investments and equity at `at`. None where not filed later than the year."""
    to: str = ""
    sales: float | None = None
    ebitda: float | None = None
    at: str = ""
    debt: float | None = None
    cash: float | None = None
    short_term_investments: float | None = None
    equity: float | None = None


class Returns(Contract):
    years: list[ReturnYear] = []
    unit: str = ""
    share_change: float | None = None    # the share count's change over the years kept, %
    shares_from: str = ""
    shares_to: str = ""


class ListedStake(Contract):
    """rel215: the company's holding in another listed company, as that company's shareholding pattern names it (figures/stakes.py)."""
    symbol: str
    name: str
    pct: float
    change_pts: float | None = None      # on the quarter before, in points
    value: float | None = None           # the stake's share of that company's market value
    quarter: str = ""                    # the pattern's quarter end, ISO day
    filed: str | None = None
    url: str = ""


class ListedStakes(Contract):
    rows: list[ListedStake] = []         # the largest first
    total: float | None = None
    of_cap: float | None = None          # the total over the company's own market value, %
    unit: str = ""
    holding_company: bool = False        # the exchange files it as a holding company
    read: bool = False                   # the stored patterns were looked through for its name


class Ownership(Contract):
    quarters: list[OwnershipQuarter] = []
    named: list[NamedHolder] = []
    trades: list[Trade] = []
    trade_summary: TradeSummary = TradeSummary()
    trade_coverage: list[TradeCoverage] = []          # phase 2 (additive): one per trade kind
    # phase 3 (additive): the promoter pledge by quarter, oldest first (at most 8), and its state over all of them: "ok" when the latest
    # stored filing was read for pledges, "not_read" when none was, "not_filed" outside India (no shareholding pattern is filed)
    pledge: list[PledgeQuarter] = []
    pledge_state: ReadState = "not_read"
    us: UsOwners | None = None                        # us211 (additive)


class Promise(Contract):
    what: str
    period: str = ""
    target: str = ""
    actual: str = ""
    result: PromiseResult = "unchecked"
    near: bool = False              # ov r1: met within the card's tolerance, the filed figure a little under the least that was said
    quote: str = ""
    said_on: str | None = None
    source_ref: SourceRef | None = None


class ManagementChange(Contract):
    date: str
    role: ChangeRole
    kind: ChangeKind
    reason_quote: str | None = None
    url: str = ""
    # phase 3 (additive, figures/business.py): who (as filed), the filing's subject, and the reason's state: "ok" (reason_quote holds the
    # filing's own words), "not_read" (the filing's summary gives none; the letter is not read), "not_filed" (an appointment or a term that
    # ended: no reason is filed for those); the filing's source ("red_flag": the market's stored red-flag filings, "filing": the company's
    # kept announcements)
    who: str = ""
    subject: str = ""
    reason_state: ReadState | None = None
    source_kind: str = ""


class Management(Contract):
    """The promises and their results (counts are shown; the report card's score never is, and has no field), and the changes of officers."""
    promises: list[Promise] = []
    changes: list[ManagementChange] = []


class ChangesCoverage(Contract):
    """Phase 3 (additive, figures/business.py; kept off Management, whose fields are pinned to promises and changes): the days the officers'
    changes were looked for over (the kept announcements' window, else the market's red-flag filings' year), how many years that is, and
    the state: "ok" when CHANGES_YEARS are covered, "not_read" when fewer. reasons_not_read: resignations whose filing gives no reason."""
    state: ReadState = "not_read"
    since: str | None = None
    until: str | None = None
    years: float = 0.0
    resignations: int = 0
    reasons_quoted: int = 0
    reasons_not_read: int = 0
    source: str = ""


class CompanyEvent(Event):
    """A theme Event with its label and the rule that rated its severity."""
    label: str = ""
    severity_rule: str = ""
    category: str = ""                   # phase 2 (additive): filings.classify's category id ("auditor_resign", "fund_raise", ...)
    severity: str = ""                   # "red" | "amber" | "info" (the rule's)


class EventsCoverage(Contract):
    """Phase 2 (additive, figures/events.py): the filings look-back: the days the stored announcements cover, how many of each category,
    and "ok" / "not_read_yet" (fewer than LOOKBACK_YEARS of announcements stored: what is stored is shown and the rest named)."""
    state: CoverState = "not_read_yet"
    since: str | None = None
    until: str | None = None
    years: float = 0.0
    want_years: int = 3
    counts: dict[str, int] = {}          # category id -> filings
    red: int = 0
    amber: int = 0
    source: str = ""


class SectorInputs(Contract):
    """Phase 2 (additive): a lender's or an insurer's own inputs beside its lens measures: the amounts the filed sector figures state
    (a lender's deposits and advances, an insurer's quarter gross premium: ₹ crore, by period) and which page reads which lens measure
    (CompanyLens.groups has the same map)."""
    kind: Literal["lender", "insurer"]
    amounts: dict[str, list[FigureValue]] = {}
    groups: dict[str, list[str]] = {}


class NextResults(Contract):
    date: str | None = None
    purpose: str = ""


class Rating(Contract):
    date: str
    agency: str
    instrument: str = ""
    rating: str = ""
    outlook: str = ""
    action: RatingAction
    rationale_quote: str | None = None
    source_ref: SourceRef | None = None
    # phase 3 (additive, figures/ratings.py): the rating before (where the filing states it), the term ("long" | "short" | ""), a rating
    # watch's direction ("negative" | "positive" | "developing" | ""), the filing's own words every field was read from (always set), the
    # filing's subject and the reader's version
    previous: str = ""
    term: str = ""
    watch: str = ""
    quote: str = ""
    subject: str = ""
    reader: int = 0


class RatingFiling(Contract):
    """Phase 3 (additive): a rating filing whose action could not be read from what is stored (the exchange's summary names no action:
    the agency's letter has it), listed with its link, never guessed."""
    date: str
    subject: str = ""
    url: str = ""
    why: str = ""


class RatingsCoverage(Contract):
    """Phase 3 (additive, figures/ratings.py): the rating filings looked at: the days covered, how many were found and read, the ones not
    read (each named), and the state: "ok" (every rating filing found was read, or none is filed in a covered window: then "not_filed"),
    "not_read" (the announcements are not kept, or some filings could not be read)."""
    state: ReadState = "not_read"
    since: str | None = None
    until: str | None = None
    filings: int = 0
    read: int = 0
    not_read: list[RatingFiling] = []
    source: str = ""
    reader: int = 0


class AiText(Contract):
    text: str
    source_ref: SourceRef | None = None
    ai: bool = True                      # N1: no figure in it; measures come only as quote-checked FigureValues


class Quoted(Contract):
    text: str
    quote: str = ""
    source_ref: SourceRef | None = None


class CapexPlan(Contract):
    what: str
    amount: FigureValue | None = None
    timeline: str = ""
    status: str = ""
    quote: str = ""
    source_ref: SourceRef | None = None


class Business(Contract):
    summary: AiText | None = None
    customers: list[Quoted] = []
    drivers: list[str] = []
    risks_named: list[Quoted] = []
    capex_plans: list[CapexPlan] = []
    entry: Quoted | None = None          # ov r1 (additive): the opening of its kept encyclopedia entry, its address in source_ref.ref


class Range52w(Contract):
    low: float | None = None
    high: float | None = None
    last: float | None = None


class ResultsMove(Contract):
    results_date: str
    move_pct: float | None = None
    index_move_pct: float | None = None
    when: str = ""                       # rel225: "bmo", "dmh" or "amc" (app/results_react.WHEN), "" where the time isn't known
    measured_from: str = ""              # the session the move is measured from, and the one it is measured to
    measured_to: str = ""


class Price(Contract):
    closes: list[Close] = []             # a year of daily closes
    closes_month_end: list[Close] = []   # 10 years of month-end closes
    index_name: str = ""
    index_rebased: list[Close] = []
    range_52w: Range52w = Range52w()
    results_moves: list[ResultsMove] = Field(default=[], max_length=12)


# ---------- B: phase 3's filings readers (additive, builder A) ----------
class FiledPeriod(Contract):
    """One period of a results filing (the exchange's integrated filing, general format), on one basis: a quarter (months 3) or a year to
    date (6, 9 or 12 months; a 12-month one is the fiscal year). `lines` are FILED_LINES (each a FigureValue in ₹ crore, eps in ₹), only
    the lines the filing states."""
    period_end: str
    label: str = ""                      # "Sep 2026"
    months: int = 3
    basis: StatementBasis = "consolidated"
    lines: dict[str, FigureValue] = {}
    filed: str | None = None
    source_ref: SourceRef | None = None

    @field_validator("lines")
    @classmethod
    def _filed_lines(cls, v):
        _closed(v, FILED_LINES, "filed lines")
        return v


class AuditOpinion(Contract):
    """The auditor's opinion as the results filing states it (its statement on audit qualifications, with the year's audited results):
    "unmodified", or "modified" with its kind ("qualified" | "adverse" | "disclaimer" | "" when not stated), and the filing's own words."""
    period_end: str
    label: str = ""
    opinion: Literal["unmodified", "modified"]
    kind: str = ""
    quote: str = ""
    filed: str | None = None
    source_ref: SourceRef | None = None


class ResultsFiled(Contract):
    """Phase 3 (figures/results_xbrl.py): the company's results as it filed them with the exchange in XBRL (a second source beside the
    stored page, plan 9.3): up to 8 quarters on each basis, the years to date the filings carry, the segments by quarter where filed, and
    the auditor's opinion where stated. exceptional_quarters: of the latest consolidated quarters read (at most 8, `exceptional_of`), how
    many state an exceptional item that is not zero. state: "ok" (filings read), "not_read" (not read yet, or no filing could be read),
    "not_filed" (the exchange lists no results filing in XBRL for it; every US company)."""
    state: ReadState = "not_read"
    quarters: list[FiledPeriod] = []     # oldest first, both bases
    ytd: list[FiledPeriod] = []          # the years to date (6, 9, 12 months), oldest first, both bases
    segments: list[SegmentPeriod] = []   # by quarter, oldest first (basis "revenue")
    audit: list[AuditOpinion] = []
    exceptional_quarters: int = 0
    exceptional_of: int = 0
    since: str | None = None
    until: str | None = None
    source: str = ""
    note: str = ""
    reader: int = 0


class RptRow(Contract):
    """One related-party transaction line as filed: the counterparty, its relation as filed and our group for it ("promoter_group",
    "kmp", "associate_jv", "subsidiary", "other": a fixed rule over the filed words, rpt.GROUPS), the kind ("sale", "purchase",
    "loan_given", "loan_taken", "guarantee_given", "investment", "deposit", "remuneration", "rent", "interest", "dividend", "other") and
    the filed type; the value in the half-year and the closing balance (₹ crore), and whether it is a loan, deposit, advance, guarantee or
    investment given (`given`)."""
    counterparty: str
    relation: str = ""
    group: str = ""
    kind: str = ""
    type_filed: str = ""
    value: FigureValue | None = None
    closing: FigureValue | None = None
    given: bool = False


class RptPeriod(Contract):
    """One half-year's related-party transactions (Reg 23(9), consolidated): the total of the transactions' values, the part with the
    promoter group, the loans, deposits, advances, guarantees and investments given (their closing balance where filed, else the
    half-year's value) in all and to the promoter group, the half-year's revenue from the same filings and the total's share of it.
    `rows`: the largest lines (at most RPT_ROWS), `n_rows` all the filing's lines."""
    period_end: str
    label: str = ""
    months: int = 6
    total: FigureValue | None = None
    promoter_group: FigureValue | None = None
    given: FigureValue | None = None
    given_promoter_group: FigureValue | None = None
    revenue: FigureValue | None = None
    share_of_revenue: FigureValue | None = None
    rows: list[RptRow] = []
    n_rows: int = 0
    filed: str | None = None
    source_ref: SourceRef | None = None


class RelatedParty(Contract):
    """Phase 3 (figures/rpt.py): related-party transactions by half-year, oldest first (at most 8). state: "ok" (at least one half-year
    read), "not_read" (not read yet, or the filing's shape is not one the reader knows), "not_filed" (the half-years read state none, or the
    market has no such filing: US)."""
    state: ReadState = "not_read"
    periods: list[RptPeriod] = []
    unit: str = ""
    source: str = ""
    note: str = ""
    reader: int = 0


class ConsolidationYear(Contract):
    label: str
    end: str | None = None
    consolidated: FigureValue | None = None
    standalone: FigureValue | None = None
    gap: FigureValue | None = None                     # consolidated less standalone profit, ₹ crore
    consolidated_below: bool | None = None             # None when either profit is not stated


class ConsolidationGap(Contract):
    """Phase 3 (figures/long.py, from the long piece's standalone summary): the company's consolidated against its standalone profit by
    year (oldest first, at most 10), and in how many of the latest 5 years with both the consolidated was below. state: "ok", "not_read"
    (the standalone page is not kept), "not_filed" (the company files standalone accounts only)."""
    state: ReadState = "not_read"
    years: list[ConsolidationYear] = []
    below_last5: int = 0
    of_last5: int = 0
    source: str = ""


# phase 5 (additive, builder B): the annual report's facts, read by AI with quote checks (flags/annual/extract.py)
class AnnualFact(Contract):
    """One fact the annual report states, kept only when its quote stands word for word on `page` (the PDF's page, from 1) and its
    figure (when it has one) is in the quote in the stated unit and the report's own year (intel/kpi_collect's rules)."""
    check: str                           # the check it is for ("auditor_remarks", "contingent_liabilities", "capitalised_costs", ...)
    kind: str                            # what it is ("emphasis", "kam", "total", "capitalised", "cwip_over_3y", "customer", ...)
    value: float | None = None           # ₹ crore for an amount, % for a share; None for a remark
    unit: str = ""                       # "₹ crore" | "%" | ""
    stated: str = ""                     # the figure as written, with its unit
    basis: str = ""                      # "consolidated" | "standalone" | "" (the page's own heading)
    quote: str
    page: int


class AnnualSection(Contract):
    section: str                         # "auditor", "contingent", "capex", "concentration"
    state: Literal["read", "not_read", "not_found"] = "not_read"
    why: str = ""                        # in plain words, no figure (not_read, not_found)
    pages: list[int] = []
    code: str = ""                       # "budget", "ai", "reply", "not_found" (a budget's not_read is tried again later)


class AnnualReport(Contract):
    """The company's latest annual report as read (once a year): its own details and the facts kept."""
    title: str = ""
    url: str
    filed_at: str
    year_end: str                        # ISO date of the year it reports
    year_label: str                      # "Mar 2026"
    read_at: str = ""
    reader: str = "ai_quote_checked"
    facts: list[AnnualFact] = []
    sections: list[AnnualSection] = []
    hash: str = ""


# ---------- D: the filings checks ----------
class FlagSource(Contract):
    kind: str                            # document kind ("results", "annual_report", "shareholding", "statement", ...)
    ref: str = ""                        # its URL, or the stored statement and year
    title: str = ""
    filed_at: str | None = None
    page: int | None = None              # v2 facts need one (X1)
    hash: str = ""


class FlagFact(Contract):
    text_template_id: str                # worded by template only (X3): slots, never free text
    slots: dict[str, Any] = {}
    value: FigureValue | None = None
    source: FlagSource


class IndustryStanding(Contract):
    family: str
    median: float | None = None
    p10: float | None = None
    p90: float | None = None
    n: int = 0
    scope: str = ""


class FlagRule(Contract):
    id: str
    version: int
    threshold_text: str = ""


class Readings(Contract):
    one: str                             # the two plain readings, always both (plan 9.2)
    other: str


class CompanySaid(Contract):
    quote: str
    source: SourceRef


class Flag(Contract):
    id: str                              # the rule's id
    group: FlagGroup
    direction: FlagDirection = "check"
    period: Period = Period()
    measure: FigureValue | None = None
    facts: list[FlagFact] = []
    industry: IndustryStanding | None = None
    standing: Standing = "no_comparison"
    rule: FlagRule
    readings: Readings
    company_said: CompanySaid | None = None
    state: FlagState = "shown"
    held_why: str | None = None
    first_seen: str | None = None
    last_seen: str | None = None


class DataGap(Contract):
    section: str
    what: str
    why: GapWhy


# ---------- C: the company model ----------
class CompanyModel(Contract):
    header: CompanyHeader
    statements: Statements = Statements()
    quarterly: Quarterly = Quarterly()
    ratios: Ratios = Ratios()
    lens: CompanyLens = CompanyLens()
    segments: Segments = Segments()
    peers: Peers = Peers()
    valuation: Valuation = Valuation()
    themes: list[ThemeLink] = []
    ownership: Ownership = Ownership()
    management: Management = Management()
    events: list[CompanyEvent] = []
    next_results: NextResults | None = None
    ratings: list[Rating] = []
    business: Business = Business()
    price: Price = Price()
    flags: list[Flag] = []               # shown and history only: held flags live in the gate report (X9)
    positives: list[Flag] = []
    changes: dict[str, Any] | None = None             # phase 4
    data_gaps: list[DataGap] = []
    events_coverage: EventsCoverage | None = None     # phase 2 (additive)
    sector_inputs: SectorInputs | None = None         # phase 2 (additive): a lender's or insurer's
    # phase 3 (additive, builder A): the filings readers
    ratings_coverage: RatingsCoverage | None = None
    changes_coverage: ChangesCoverage | None = None
    results_filed: ResultsFiled | None = None
    related_party: RelatedParty | None = None
    annual_report: AnnualReport | None = None        # phase 5 (additive, builder B)
    stakes: ListedStakes = ListedStakes()             # rel215 (additive): what an Indian company holds in other listed companies
    newest: Newest = Newest()                         # rel225 (additive)
    returns: Returns = Returns()                      # us211 (additive): cash returned to shareholders, by fiscal year (a US company's)

    @model_validator(mode="after")
    def _no_held_flags(self):
        held = [f.id for f in self.flags + self.positives if f.state == "held"]
        if held:
            raise ValueError(f"a held flag is never in the model (X9): {', '.join(held)}")
        return self


# re-exported for the stages: the theme engine's shapes the company engine reuses unchanged
REUSED = (SourceRef, Period, FigureValue, Quarter, Holding, Close, Event, Segment, Aggregate, Finding, GateReport, DocSpec)

ALL = (FamilyEvidence, CompanyHeader, ThemeLink, YearCol, Restated, NotComparable, Statements, CompanyQuarter, Seasonality, Quarterly,
       Ratios, LensKpi, KpiMedian, CompanyLens, SegmentRow, SegmentPeriod, Segments, PeerMember, Peers, ValuationBand, AssumeRow,
       Assumes, Valuation, OwnershipQuarter, NamedHolder, Trade, TradeQuarter, TradeCoverage, TradeSummary, Ownership, Promise,
       ManagementChange, Management, ChangesCoverage, CompanyEvent, EventsCoverage, SectorInputs, NextResults, Rating, AiText, Quoted, CapexPlan,
       Business, Range52w, ResultsMove, Price, RatingFiling, RatingsCoverage, PledgeQuarter, FiledPeriod, AuditOpinion, ResultsFiled,
       RptRow, RptPeriod, RelatedParty, ConsolidationYear, ConsolidationGap, AnnualFact, AnnualSection, AnnualReport, Newest, FlagSource, FlagFact, IndustryStanding, FlagRule, Readings, CompanySaid, Flag, DataGap,
       CompanyModel)


def to_json(x: Contract) -> dict:
    """A contract as plain JSON data."""
    return x.model_dump(mode="json", by_alias=True)


def from_json(cls: type[Contract], d: dict) -> Contract:
    return cls.model_validate(d)


def json_schema() -> dict:
    """Every company contract's JSON Schema, keyed by name."""
    return {c.__name__: c.model_json_schema(by_alias=True) for c in ALL}


def schema_text() -> str:
    return json.dumps(json_schema(), indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def write_schema(path: Path = SCHEMA_FILE) -> None:
    path.write_text(schema_text(), encoding="utf-8")
