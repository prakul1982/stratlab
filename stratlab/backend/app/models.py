from datetime import date
from typing import Annotated, Literal, Optional
from pydantic import BaseModel, Field, model_validator

RefType = Literal[
    "price", "num", "sma", "ema", "rsi",
    "macd", "macd_signal", "macd_hist",
    "bb_upper", "bb_mid", "bb_lower",
    "vwap", "supertrend", "stage",
    "adx", "stoch_k", "atr_pct", "dc_upper", "dc_lower", "volume", "vol_sma",
    # the candle itself, and the trading day it belongs to
    "open", "high", "low", "body", "upper_wick", "lower_wick", "range", "atr",
    "prev_close", "day_open", "day_high", "day_low", "day_chg",
    # the market: India VIX's daily close and its change % (app/vix.py)
    "india_vix", "india_vix_chg",
    # an Indian F&O stock's daily futures facts (stock_futures.py), on daily candles
    "oi_change_pct", "rollover_pct", "basis_pct",
]
HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"


class Ref(BaseModel):
    t: RefType
    p: Optional[float] = Field(None, ge=1, le=500)   # period (MACD: fast length)
    m: Optional[float] = Field(None, gt=0, le=500)   # MACD slow length, BB std-devs, Supertrend multiplier
    v: Optional[float] = None                         # value when t == "num"
    ago: Optional[int] = Field(None, ge=0, le=100)   # the value this many candles ago (0 or empty = this candle)
    k: Optional[float] = Field(None, gt=0, le=100)   # multiply the value, e.g. 1.5 x candle body
    tf: Optional[Literal["15m", "1h", "1d"]] = None   # compute on a higher timeframe (completed candles only)

    @model_validator(mode="after")
    def _num_needs_value(self):
        if self.t == "num" and self.v is None:
            raise ValueError("A number in a rule needs a value.")
        return self


class Cond(BaseModel):
    l: Ref
    op: Literal["xa", "xb", "gt", "lt", "eq"]   # eq: "is", for whole-number values such as Stage
    r: Ref
    w: Optional[float] = Field(None, gt=0, le=10)    # weight when entry rules are scored


class Risk(BaseModel):
    capital: float = Field(500000, gt=0, le=1e10)
    riskPct: float = Field(1, gt=0, le=100)
    maxAlloc: float = Field(100, gt=0, le=100)
    sl: float = Field(2, ge=0, le=100000)
    tgt: float = Field(0, ge=0, le=100000)
    brokerage: float = Field(20, ge=0, le=1e6)
    slippage: float = Field(0.05, ge=0, le=5)
    trail: float = Field(0, ge=0, lt=100)       # trailing stop, % below the best price since entry (0 = off)
    maxBars: int = Field(0, ge=0, le=5000)      # close the trade after this many candles (0 = off)
    # what `sl` means: % of price, price points, a multiple of ATR(14), or the swing low/high of the last N candles
    stopType: Literal["pct", "points", "atr", "swing"] = "pct"
    # what `tgt` means: % of price, price points, or a multiple of the stop distance (R)
    tgtType: Literal["pct", "points", "r"] = "pct"
    # size by risk (riskPct of capital lost at the stop) or a fixed capital per trade, times leverage
    sizing: Literal["risk", "capital"] = "risk"
    perTrade: float = Field(0, ge=0, le=1e10)   # capital per trade when sizing == "capital" (0 = maxAlloc % of capital)
    leverage: float = Field(1, ge=1, le=20)

    @model_validator(mode="after")
    def _units(self):
        if self.stopType == "pct" and self.sl >= 100:
            raise ValueError("A stop loss in percent must be under 100%.")
        return self


class Session(BaseModel):
    """Intraday rules. Times are the exchange's local time and refer to when a candle closes."""
    start: str = Field("", pattern=r"^$|" + HHMM)        # no new trades before this time
    end: str = Field("", pattern=r"^$|" + HHMM)          # no new trades after this time
    squareoff: str = Field("", pattern=r"^$|" + HHMM)    # close any open trade at this time
    maxTradesDay: int = Field(0, ge=0, le=100)           # 0 = no limit
    cooldown: int = Field(0, ge=0, le=500)               # candles to wait after a trade closes
    dailyLossPct: float = Field(0, ge=0, le=100)         # stop for the day after losing this % of capital


class Strategy(BaseModel):
    name: str = Field("Untitled strategy", max_length=80)
    tf: Literal["1d", "1h", "15m", "5m"] = "1d"
    text: str = Field("", max_length=4000)
    entry: list[Cond] = Field(default_factory=list, max_length=12)
    exit: list[Cond] = Field(default_factory=list, max_length=12)
    entryJoin: Literal["all", "any", "score"] = "all"
    minScore: float = Field(0, ge=0, le=120)             # with entryJoin == "score" (0 = every rule)
    side: Literal["long", "short", "both"] = "long"      # both: `entry`/`exit` go long, `shortEntry`/`shortExit` go short
    shortEntry: list[Cond] = Field(default_factory=list, max_length=12)
    shortExit: list[Cond] = Field(default_factory=list, max_length=12)
    session: Session = Field(default_factory=Session)
    product: Literal["auto", "delivery", "intraday"] = "auto"   # India cash: intraday (MIS) costs; auto = intraday when squaring off
    risk: Risk = Field(default_factory=Risk)

    def all_conds(self) -> list[Cond]:
        return [*self.entry, *self.exit, *self.shortEntry, *self.shortExit]


class Bar(BaseModel):
    t: str = Field(..., max_length=40)
    o: float
    h: float
    l: float
    c: float
    v: float = 0


class UploadMeta(BaseModel):
    name: str = Field("Uploaded data", max_length=60)
    currency: str = Field("", max_length=8)
    step: float = Field(1, gt=0, le=1e6)       # smallest quantity you can trade: 1 share, 0.0001 BTC


class DataReq(BaseModel):
    """Where the candles come from: a market instrument, or uploaded bars."""
    instrument: Optional[str] = Field(None, max_length=60)      # "IN:256265", "CRYPTO:BTC-USD"
    instrument_token: Optional[int] = None                      # older clients: a Kite token
    days: int = Field(365, ge=5, le=3650)
    bars: Optional[list[Bar]] = Field(None, max_length=50000)
    upload: Optional[UploadMeta] = None

    @model_validator(mode="after")
    def _source(self):
        if self.instrument is None and self.instrument_token is not None:
            self.instrument = f"IN:{self.instrument_token}"
        return self


class LiveStartReq(BaseModel):
    strategy: Strategy
    stopDefault: bool = False         # the stop is StratLab's own, not the idea's: the session's page says so
    instrument: Optional[str] = Field(None, max_length=60)
    instrument_token: Optional[int] = None

    @model_validator(mode="after")
    def _source(self):
        if self.instrument is None and self.instrument_token is not None:
            self.instrument = f"IN:{self.instrument_token}"
        if self.instrument is None:
            raise ValueError("Pick an instrument.")
        return self


class GroupMember(BaseModel):
    id: Optional[str] = Field(None, max_length=60)
    symbol: str = Field(..., min_length=1, max_length=40)


class GroupReq(BaseModel):
    """Test on a group of instruments together (one market) instead of one."""
    id: str = Field("custom", max_length=40)
    name: str = Field("My group", min_length=1, max_length=60)
    market: str = Field(..., max_length=10)
    members: list[GroupMember] = Field(..., min_length=2, max_length=50)
    maxOpen: int = Field(10, ge=1, le=50)       # positions open at once, across the group


class GapsReq(BaseModel):
    """The questions a new notebook still asks about what its idea didn't say (the sell rule, candles, stop…), kept
    with the notebook so they are still there after the person leaves and comes back (R5O-010)."""
    mentioned: list[Annotated[str, Field(max_length=20)]] = Field(default_factory=list, max_length=20)
    notes: list[Annotated[str, Field(max_length=300)]] = Field(default_factory=list, max_length=10)
    instName: Optional[str] = Field(None, max_length=80)
    instMarket: Optional[str] = Field(None, max_length=10)       # the market the builder gave the name (DA-004: Indian symbols are known by name while India's data is offline)
    usedAI: bool = True
    fallback: str = Field("", max_length=400)
    answered: dict[Annotated[str, Field(max_length=20)], Annotated[str, Field(max_length=120)]] = Field(default_factory=dict, max_length=20)
    # what didn't come out of the words as written: a rule left out, a number not in the rules (R11C-004)
    warnings: list[Annotated[str, Field(max_length=300)]] = Field(default_factory=list, max_length=10)
    # the sides the rules were read from the words themselves, and what the reading supplied that the words don't say
    # ("RSI is read over 14 candles…"): shown under "We read this as", so an assumption never looks as sure as a stated rule (57.1)
    confirmed: list[Literal["entry", "exit"]] = Field(default_factory=list, max_length=2)
    assumed: list[Annotated[str, Field(max_length=300)]] = Field(default_factory=list, max_length=10)


class NotebookReq(BaseModel):
    gaps: Optional[GapsReq] = None
    clearGaps: bool = False
    name: Optional[str] = Field(None, max_length=80)
    question: Optional[str] = Field(None, max_length=300)
    notes: Optional[str] = Field(None, max_length=4000)
    strategy: Optional[Strategy] = None
    instrument: Optional[str] = Field(None, max_length=60)
    currency: Optional[str] = Field(None, pattern=r"^[A-Za-z]{0,8}$")    # an uploaded CSV's currency, as picked for it
    pinned: Optional[bool] = None
    folder: Optional[str] = Field(None, max_length=40)       # the person's own name for a set of notebooks; "" takes it out of its folder
    group: Optional[GroupReq] = None
    clearGroup: bool = False


class ImportReq(BaseModel):
    text: str = Field(..., min_length=5, max_length=60000)      # a StratLab export of a large notebook is 20-30 KB
    filename: str = Field("", max_length=120)


class HoldingsImportReq(BaseModel):
    filename: str = Field("", max_length=200)
    data: str = Field(..., min_length=1)        # the file, base64 (a data: URL is fine): 2 MB at most, checked once decoded
    mode: Literal["replace", "add"] = "replace"                    # replace the saved holdings, or add to them
    overlap_ok: bool = False      # LIVE10B-024: "add" to stocks already held only once the user said these are more shares


class HoldingItem(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=20)
    qty: float = Field(..., gt=0, le=1e9)
    avg: Optional[float] = Field(None, ge=0, le=1e8)
    market: Literal["IN", "US"] = "IN"                             # listed in India (NSE symbol or BSE code), or a US ticker


class HoldingChange(BaseModel):
    """One change to the saved holdings: "set" a stock's quantity or average price (a field left out keeps the saved
    one; a stock not held yet is added), "add" shares to it, or "remove" it."""
    op: Literal["set", "add", "remove"] = "set"
    symbol: str = Field(..., min_length=1, max_length=20)
    market: Literal["IN", "US"] = "IN"
    qty: Optional[float] = Field(None, gt=0, le=1e9)
    avg: Optional[float] = Field(None, ge=0, le=1e8)


class HoldingsReq(BaseModel):
    """Either `changes` (applied to the holdings as saved now, so a sync that lands while the page is open is kept), or
    the whole list as `items` (the older form). With `items`, `updated_at` is the saved holdings' stamp the list was
    read at: a list read before another save is refused (409), so it can't undo that save."""
    changes: Optional[list[HoldingChange]] = Field(None, max_length=500)
    items: Optional[list[HoldingItem]] = Field(None, max_length=500)
    updated_at: Optional[str] = Field(None, max_length=40)


class CorpActionReq(BaseModel):
    """Apply a bonus or split to one holding, set it aside (the saved quantity already shows it), or undo the last."""
    symbol: str = Field(min_length=1, max_length=20)
    id: str = Field("", max_length=80)
    action: Literal["apply", "dismiss", "undo"] = "apply"


class TaxImportReq(BaseModel):
    """A tradebook or tax P&L file for the tax report: added to the saved trades (duplicates dropped) or replacing them."""
    filename: str = Field("", max_length=200)
    data: str = Field(..., min_length=1)        # base64 (a data: URL is fine): 10 MB at most, checked once decoded
    mode: Literal["replace", "add"] = "add"


class TaxFmvReq(BaseModel):
    """The user's own 31 Jan 2018 price a share for one company (grandfathering); none clears it."""
    symbol: str = Field(min_length=1, max_length=40)
    fmv: Optional[float] = Field(None, gt=0, le=1e7)


class TaxInputsReq(BaseModel):
    """What the total tax estimate needs from the user for one financial year: the regime, their other income (and
    how much of it is salary, when they say), under the old regime their deductions, their age band and whether
    they are resident in India."""
    fy: int = Field(ge=2000, le=2100)
    regime: Literal["new", "old"] = "new"
    other: float = Field(0, ge=0, le=1e11)
    salary: Optional[float] = Field(None, ge=0, le=1e11)
    deductions: float = Field(0, ge=0, le=1e11)
    age: Literal["below60", "60to79", "80plus"] = "below60"
    resident: bool = True


class ExperimentReq(DataReq):
    label: str = Field("", max_length=120)
    # test between two dates instead of the last `days` days (Release 226): the exchange's own calendar days, both included
    start: Optional[date] = None
    end: Optional[date] = None


class SaveStrategyReq(BaseModel):
    strategy: Strategy
    instrument_token: Optional[int] = None
    instrument: Optional[str] = Field(None, max_length=60)
    group: Optional[GroupReq] = None        # an export of a notebook set to a group carries the group (R11C-013)


class AdminPlanReq(BaseModel):
    plan: Literal["free", "basic", "pro"]
    days: int | None = Field(None, ge=1, le=3650)   # None = no end date


class AIReq(BaseModel):
    text: str = Field(..., min_length=5, max_length=2000)


class AlertsReq(BaseModel):
    alerts_enabled: bool = False
    telegram_chat_id: Optional[str] = Field(None, max_length=40, pattern=r"^$|^-?[0-9]{1,20}$|^@[A-Za-z0-9_]{4,32}$")
    alert_email: Optional[str] = Field(None, max_length=200, pattern=r"^$|^[^@\s<>,;\"]+@[^@\s<>,;\"]+\.[A-Za-z]{2,}$")
    daily_report: Optional[bool] = None
    alert_emails: Optional[bool] = None      # True: turn alert emails back on after an unsubscribe


class TelegramCodeReq(BaseModel):
    code: str = Field(..., pattern=r"^\s*[0-9]{6}\s*$")


class LibraryReq(BaseModel):
    description: str = Field("", max_length=600)
    author: str = Field("", max_length=40)       # a display name; empty means "A StratLab user"


class ReportReq(BaseModel):
    reason: Literal["spam", "offensive", "misleading", "personal", "other"] = "other"


class ScanReq(BaseModel):
    region: Literal["IN", "US"] = "IN"
    set: str = Field("watchlist", max_length=40)          # a preset group id, or "watchlist"
    scan: str = Field("st_s2", max_length=24)             # a scan_presets id (st_s2 is the Stage 2 + Supertrend scan; "custom" is the person's own rules)
    rules: Optional[list[dict]] = Field(None, max_length=12)   # scan "custom": the conditions (the strategy builder's own, checked by scan_presets.custom_conds)
    within: int = Field(1, ge=1, le=100)                  # scan "custom": a match may be on any of the last this many candles (capped by scan_presets.CUSTOM_WITHIN)


class CustomScanReq(BaseModel):
    """A scan of the person's own rules, kept on the account (scan_presets.save_custom checks the rules)."""
    name: str = Field(..., min_length=1, max_length=60)
    region: Literal["IN", "US"] = "IN"
    rules: list[dict] = Field(..., max_length=12)
    within: int = Field(1, ge=1, le=100)
    id: Optional[str] = Field(None, max_length=24)


class ScanAlertReq(BaseModel):
    on: bool
    rule: str = Field("st_s2", max_length=24)          # which of the ready-made rules (scan_presets), or the id of a scan the person kept


class StockAlertReq(BaseModel):
    """One stock alert; stock_alerts.clean checks the combination (a price level, an MA length…)."""
    region: Literal["IN", "US"] = "IN"
    symbol: str = Field(..., min_length=1, max_length=20)
    kind: Literal["price", "move", "ma", "rsi", "stage", "high52", "low52", "insider", "deal", "surveillance", "etfgap", "bizupdate", "mwpl", "mtf"]
    op: Optional[Literal["above", "below", "up", "down", "either"]] = None
    value: Optional[float] = None
    period: Optional[int] = Field(None, ge=1, le=500)
    repeat: bool = False
    note: Optional[str] = Field(None, max_length=120)


class RuleAlertReq(BaseModel):
    """An alert on a notebook's own rules (rule_alerts.py): the server reads the rules and the instrument from the notebook."""
    notebook: str = Field(..., min_length=1, max_length=60)
    on: Literal["entry", "exit", "either"] = "either"
    repeat: bool = True


class ScreenRunReq(BaseModel):
    """A stock screen to run; screens.clean checks the filters themselves."""
    region: Literal["IN", "US"] = "IN"
    filters: Optional[dict] = None
    sort: str = Field("market_cap", max_length=30)          # the largest companies first, not an A-to-Z list of micro caps
    desc: bool = True
    limit: int = Field(100, ge=1, le=500)
    offset: int = Field(0, ge=0, le=100000)
    points: Optional[list[str]] = Field(None, max_length=4)          # Release 241: what the picture places, sizes and colours the matches by
    periods: Optional[list[str]] = Field(None, max_length=6)         # ...and the reader's own periods shown as columns (screens.PERIOD)


class ScreenSaveReq(BaseModel):
    """A screen to save, with or without the weekly note of companies that newly match it."""
    name: str = Field(..., min_length=1, max_length=60)
    region: Literal["IN", "US"] = "IN"
    filters: Optional[dict] = None
    sort: str = Field("name", max_length=30)
    desc: bool = False
    notify: bool = False


class ScreenBacktestReq(BaseModel):
    """feat118: a screen (a formula) to backtest as a rebalanced equal-weight basket; screen_backtest.clean reads the rest."""
    region: Literal["IN", "US"] = "IN"
    formula: str = Field(..., min_length=1, max_length=2000)
    every: Literal["week", "month", "quarter", "half", "year", "days"] = "month"
    gap: Optional[int] = Field(None, ge=1, le=3650)          # with every="days": the days between two rebalances
    shift: Optional[int] = Field(None, ge=0, le=15)          # trading days after the period's first one
    cap: int = Field(30, ge=1, le=150)
    years: Optional[int] = Field(None, ge=1, le=20)
    from_day: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")      # a typed period, in place of years
    to_day: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    rank_by: Optional[str] = Field(None, max_length=30)
    rank_desc: bool = True
    capital: Optional[float] = Field(None, ge=0, le=1e10)
    brokerage: Optional[float] = Field(None, ge=0, le=1e6)
    slip: Optional[float] = Field(None, ge=0, le=10)
    name: Optional[str] = Field(None, max_length=60)


class FormulaRunReq(BaseModel):
    """feat108: a formula screen to run; formula_screen.parse reads the formula itself."""
    region: Literal["IN", "US"] = "IN"
    formula: str = Field(..., min_length=1, max_length=2000)
    sort: Optional[str] = Field(None, max_length=30)
    desc: Optional[bool] = None


class FormulaSaveReq(BaseModel):
    """feat108: a formula screen to keep, with or without its daily message of companies that newly match it (Basic and up)."""
    name: str = Field(..., min_length=1, max_length=60)
    region: Literal["IN", "US"] = "IN"
    formula: str = Field(..., min_length=1, max_length=2000)
    notify: bool = False


class FormulaDescribeReq(BaseModel):
    """feat108: a screen described in plain words, for the AI builder's routing to write as a formula."""
    text: str = Field(..., min_length=1, max_length=2000)
    region: Literal["IN", "US"] = "IN"


class MarketAuditReq(BaseModel):
    region: Literal["IN", "US"] = "IN"
    on: bool | None = None
    full: bool = False
    retry: bool = False            # re-check only the companies a source turned away (not checked yet)
    read_list: bool = False
    reset: bool = False            # clear every stored result and check every company again from nothing
    monthly: bool | None = None    # the full check on the 1st of each month: on or off
    recheck: str | None = Field(None, max_length=40)     # one company, checked again now


class AuditReq(BaseModel):
    region: Literal["IN", "US"] = "IN"
    set: str = Field("nifty50", max_length=40)
    symbols: list[str] = Field(default_factory=list, max_length=600)
    docs: bool = False


class HolidaysReq(BaseModel):
    text: str = Field(..., min_length=8, max_length=20000)


class PromoReq(BaseModel):
    days: int = Field(10, ge=1, le=90)


class ModerateReq(BaseModel):
    action: Literal["hide", "restore", "delete"]


class PushKeys(BaseModel):
    p256dh: str = Field(..., max_length=200)
    auth: str = Field(..., max_length=100)


class PushSubscription(BaseModel):
    endpoint: str = Field(..., max_length=1000, pattern=r"^https://")
    keys: PushKeys
    expirationTime: Optional[float] = None


class PushReq(BaseModel):
    subscription: PushSubscription


class MineTilesReq(BaseModel):
    """The markets on My space's own card, in the person's order (market_board.allowed says which ids there are)."""
    ids: list[Annotated[str, Field(max_length=40)]] = Field(default_factory=list, max_length=12)
    over: Literal["day", "week", "month"] = "day"
    money: Literal["INR", "USD"] = "INR"


class MineLayoutReq(BaseModel):
    """My space's cards in the person's order, and the ones hidden (the app keeps only the cards it knows)."""
    order: list[Annotated[str, Field(max_length=24)]] = Field(default_factory=list, max_length=24)
    hidden: list[Annotated[str, Field(max_length=24)]] = Field(default_factory=list, max_length=24)
    wide: list[Annotated[str, Field(max_length=24)]] = Field(default_factory=list, max_length=24)      # the ones given a whole row (Release 246)
    tiles: MineTilesReq | None = None                      # none: the card's own twelve


class PrefsReq(BaseModel):
    level: Literal["new", "some", "pro"] | None = None
    focus: Literal["invest", "trade", "money", "both"] | None = None     # what the user came for: orders menus and suggestions
    space: Literal["trade", "invest", "money", "all"] | None = None       # the menu's space last picked in the sidebar
    # My space's layout, kept on the account so a phone and a laptop show the same My space (DI-006)
    mine: MineLayoutReq | None = None
    # the broker picked in "Pick your broker" (Settings, My Holdings), so a returning user sees theirs first; the list of
    # brokers lives in the frontend (lib/brokerGuide.ts), so a broker added there needs no change here
    broker: str | None = Field(None, pattern=r"^[a-z0-9]{2,20}$")
    # which companies the calendars and Invest home open on: every company (the default) or only the person's own stocks (owner, 5 Nov)
    companies: Literal["all", "mine"] | None = None
    market: Literal["IN", "US"] | None = None              # Release 225: the market pages with both open on
    # the pages pinned to My space's menu, in the order they were pinned: on the account, so a phone and a laptop show the same ones
    pins: list[Annotated[str, Field(max_length=120, pattern=r"^/")]] | None = Field(None, max_length=60)


class PlanInterestReq(BaseModel):
    source: Literal["lock", "plans", "limit", "inline"] = "plans"      # where "Tell me when plans open" was pressed


class OnboardingReq(BaseModel):
    welcome: bool = False                                    # the "What brings you here?" question was answered or closed
    tour: Literal["done", "skipped"] | None = None           # the short tour was finished, or closed early


class NewsletterReq(BaseModel):
    market_in: Literal["daily", "weekly", "off"] | None = None
    market_us: Literal["daily", "weekly", "off"] | None = None
    my_stocks: Literal["daily", "weekly", "off"] | None = None


class EmailPrefsReq(BaseModel):
    tips: bool                              # tips and reminders emails (receipts always go)


class FirstStepsReq(BaseModel):
    dismissed: bool


class IdeasReq(BaseModel):
    q: str = Field(..., min_length=2, max_length=4000)


class ViewAsReq(BaseModel):
    plan: Literal["free", "basic", "pro"] | None = None      # null is off


class SubscribeReq(BaseModel):
    plan: Literal["basic", "pro"]
    period: Literal["month", "year"] = "month"
    currency: str = Field("INR", pattern=r"^[A-Z]{3}$")
    # price102: the offer the page showed for this plan and period ("founding", "student", or null for the standard price); when it is
    # sent and checkout would charge another, the call is refused (409 price_changed) before anything is made at Razorpay
    offer: Literal["founding", "student"] | None = None
    phone: str | None = Field(None, max_length=24)          # the payer's mobile, which Cashfree asks for; passed on, never kept


class StudentReq(BaseModel):
    college: str = Field("", max_length=120)
    college_email: str = Field("", max_length=200)
    note: str = Field("", max_length=500)


class StudentDecisionReq(BaseModel):
    decision: Literal["price", "grant", "reject"]


class OfferPlansReq(BaseModel):
    founding_basic_year: str | None = Field(None, max_length=40)
    founding_pro_year: str | None = Field(None, max_length=40)
    student_basic_year: str | None = Field(None, max_length=40)


class SellerReq(BaseModel):
    legal_name: str = Field("", max_length=200)
    address: str = Field("", max_length=400)
    state: str = Field("", max_length=2)
    gstin: str = Field("", max_length=15)
    pan: str = Field("", max_length=10)
    lut_arn: str = Field("", max_length=40)
    email: str = Field("", max_length=120)
    prefix: str = Field("SL", max_length=6)


class BillingDetailsReq(BaseModel):
    name: str = Field("", max_length=200)
    address: str = Field("", max_length=300)
    state: str = Field("", max_length=2)
    gstin: str = Field("", max_length=15)
    country: str = Field("IN", max_length=2)


class PricesReq(BaseModel):
    currencies: dict[str, dict] = Field(default_factory=dict, max_length=40)


class VerifyReq(BaseModel):
    razorpay_payment_id: str = Field(..., min_length=1, max_length=64)
    razorpay_subscription_id: str = Field(..., min_length=1, max_length=64)
    razorpay_signature: str = Field(..., min_length=1, max_length=256)


# ---------- options (live paper trading) ----------
class OptLeg(BaseModel):
    side: Literal["sell", "buy"]
    opt: Literal["CE", "PE"]
    offset: float = Field(0, ge=-5000, le=5000)   # distance from the money: + is out of the money, - in the money
    lots: int = Field(1, ge=1, le=50)              # lots of this leg per unit of the structure
    # how the strike is picked (options/strikes.py): the offset above, or a rule resolved on the quotes at entry
    pick: Literal["offset", "delta", "delta_range", "premium", "straddle_pct"] = "offset"
    delta: float = Field(0.2, gt=0, lt=1)          # closest model delta (either sign), or the low end of a delta range
    deltaTo: float = Field(0.3, gt=0, lt=1)        # the high end of a delta range
    premium: float = Field(50, gt=0, le=1e6)       # a premium in rupees
    premiumOp: Literal["near", "gte", "lte"] = "near"   # nearest to it, the cheapest at or above it, the dearest at or below it
    pct: float = Field(20, gt=0, le=200)           # % of the at-the-money straddle's premium

    @model_validator(mode="after")
    def _range(self):
        if self.pick == "delta_range" and not self.delta < self.deltaTo:
            raise ValueError("A delta range needs its low end below its high end.")
        return self


class OptTiming(BaseModel):
    entry: str = Field("09:30", pattern=HHMM)       # first entry
    lastEntry: str = Field("14:45", pattern=HHMM)   # no new entries from this time
    squareoff: str = Field("15:15", pattern=HHMM)   # everything closes at this time
    maxEntries: int = Field(1, ge=1, le=20)         # entries a day
    cooldown: int = Field(0, ge=0, le=600)          # minutes to wait after a trade closes


class OptRisk(BaseModel):
    stopType: Literal["none", "amount", "credit_pct"] = "amount"
    stop: float = Field(0, ge=0, le=1e9)            # a loss in money, or % of the premium collected (paid, for debit trades)
    tgtType: Literal["none", "amount", "credit_pct"] = "none"
    tgt: float = Field(0, ge=0, le=1e9)
    trailAfter: float = Field(0, ge=0, le=1e9)      # once the trade is up this much...
    trailBy: float = Field(0, ge=0, le=1e9)         # ...close it if it gives back this much from its best
    legStopPct: float = Field(0, ge=0, le=1000)     # close a sold leg when its premium rises this % above entry
    dailyLoss: float = Field(0, ge=0, le=1e9)       # stop for the day after losing this much


class OptRecenter(BaseModel):
    enabled: bool = False
    every: int = Field(30, ge=5, le=240)            # minutes between checks
    threshold: float = Field(2, ge=0.5, le=50)      # strikes the market has to move from the centre
    roll: Literal["shorts", "all"] = "shorts"       # move only the sold legs, or the whole structure


class OptSizing(BaseModel):
    mode: Literal["lots", "margin"] = "lots"
    lots: int = Field(1, ge=1, le=1000)             # multiplier on every leg's lots
    capital: float = Field(500000, gt=0, le=1e11)   # the paper account; "margin" sizes to fit it
    safety: float = Field(0.98, ge=0.5, le=1)


class OptCosts(BaseModel):
    brokerage: float = Field(20, ge=0, le=1000)     # per order (each freeze-limit slice is an order)
    slippageTicks: int = Field(0, ge=0, le=100)     # ticks worse than the bid or ask
    freeze: int = Field(0, ge=0, le=100000)         # most units in one order; 0 = the exchange default


class OptVix(BaseModel):
    """Enter only while India VIX is inside a band (0 leaves that end open)."""
    min: float = Field(0, ge=0, le=100)
    max: float = Field(0, ge=0, le=100)

    @model_validator(mode="after")
    def _band(self):
        if not self.min and not self.max:
            raise ValueError("Set a lowest or a highest India VIX for the entry filter.")
        if self.min and self.max and not self.min < self.max:
            raise ValueError("The lowest India VIX has to be below the highest.")
        return self


class OptSignal(BaseModel):
    """Enter when a notebook's rules, run on the underlying's own candles, open a trade; exit when they close it."""
    rules: Strategy
    notebook: Optional[str] = Field(None, max_length=60)
    name: str = Field("", max_length=80)
    short: Literal["mirror", "none"] = "mirror"     # on a short signal: the same legs with calls and puts swapped, or stay out

    @model_validator(mode="after")
    def _intraday(self):
        if self.rules.tf not in ("5m", "15m", "1h"):
            raise ValueError("Option trades close every day, so the rules need 5-minute, 15-minute or hourly candles.")
        return self


class OptionStrategy(BaseModel):
    name: str = Field("Options strategy", max_length=80)
    structure: str = Field("custom", max_length=40)
    exchange: Literal["NFO", "BFO", "MCX", "CDS"] = "NFO"
    underlying: str = Field(..., min_length=1, max_length=40)
    expiry: str = Field("current", pattern=r"^(current|next|month|\d{4}-\d{2}-\d{2})$")
    offsetUnit: Literal["strikes", "points"] = "strikes"
    legs: list[OptLeg] = Field(..., min_length=1, max_length=8)
    timing: OptTiming = Field(default_factory=OptTiming)
    risk: OptRisk = Field(default_factory=OptRisk)
    recenter: OptRecenter = Field(default_factory=OptRecenter)
    sizing: OptSizing = Field(default_factory=OptSizing)
    costs: OptCosts = Field(default_factory=OptCosts)
    notes: str = Field("", max_length=2000)
    signal: Optional[OptSignal] = None               # None: enter at the set time
    vix: Optional[OptVix] = None                     # None: enter whatever India VIX is

    @model_validator(mode="after")
    def _times(self):
        t = self.timing
        if not (t.entry < t.squareoff and t.lastEntry <= t.squareoff):
            raise ValueError("Entries have to come before the square-off time.")
        return self


class OptionStartReq(BaseModel):
    strategy: OptionStrategy


class OptHeldLeg(BaseModel):
    """One leg of a priced or open position: its contract, how many units and the price it was filled at."""
    side: Literal["sell", "buy"]
    opt: Literal["CE", "PE"]
    strike: float = Field(..., gt=0, le=1e7)
    qty: int = Field(..., ge=1, le=10_000_000)
    fill: float = Field(..., ge=0, le=1e7)


class OptGreeksReq(BaseModel):
    """A position's model Greeks on today's quotes (the session page's open legs)."""
    exchange: Literal["NFO", "BFO", "MCX", "CDS"] = "NFO"
    underlying: str = Field(..., pattern=r"^[A-Z0-9&-]{1,30}$")
    expiry: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    legs: list[OptHeldLeg] = Field(..., min_length=1, max_length=8)
    brokerage: float = Field(20, ge=0, le=1000)
    freeze: int = Field(0, ge=0, le=100000)


class OptRollReq(OptGreeksReq):
    """Close one leg and open another strike or expiry in its place: the model's before and after."""
    leg: int = Field(..., ge=0, le=7)
    strike: float = Field(..., gt=0, le=1e7)
    to_expiry: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class OptBtEntry(BaseModel):
    """When an options backtest opens the structure (options/backtest.py): on a weekday, a number of trading days before
    the expiry, or when a notebook's rules on the underlying's daily candles open a trade."""
    mode: Literal["weekday", "dte", "signal"] = "dte"
    weekday: int = Field(3, ge=0, le=4)              # Monday 0 .. Friday 4
    dte: int = Field(3, ge=1, le=40)                 # trading days before the expiry
    rules: Optional[Strategy] = None                 # mode "signal": the rules, on daily candles
    notebook: Optional[str] = Field(None, max_length=60)
    name: str = Field("", max_length=80)

    @model_validator(mode="after")
    def _rules(self):
        if self.mode == "signal":
            if self.rules is None or not self.rules.entry:
                raise ValueError("Pick a notebook whose rules have an entry, to enter on its signals.")
            if self.rules.tf != "1d":
                raise ValueError("The backtest uses end-of-day prices, so the rules need daily candles.")
        return self


class OptBtExit(BaseModel):
    hold: int = Field(0, ge=0, le=60)                # the most trading days a trade is held (0: to expiry, or a stop or target)


class OptBacktestReq(BaseModel):
    """An options backtest on the exchange's end-of-day prices: the builder's structure, when to enter, when to exit."""
    strategy: OptionStrategy
    entry: OptBtEntry = Field(default_factory=OptBtEntry)
    exit: OptBtExit = Field(default_factory=OptBtExit)
    start: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    end: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    slip: float = Field(0.5, ge=0, le=10)            # slippage on each leg's fill, % of its premium

    @model_validator(mode="after")
    def _span(self):
        if self.strategy.exchange not in ("NFO", "BFO"):
            raise ValueError("Options backtests cover NSE and BSE options (the exchanges' daily files).")
        if not self.start < self.end:
            raise ValueError("The backtest's start has to come before its end.")
        return self


class FastEntry(BaseModel):
    """Live group options: enter on the price as it moves instead of at candle close, and skip poor fills."""
    ticks: bool = False                                  # check entry rules on the forming candle (India, live ticks)
    maxSpreadPct: float = Field(0, ge=0, le=5)           # skip an entry when bid-ask spread is wider than this % of price (0 = off)
    minPrice: float = Field(0, ge=0, le=1e6)             # skip instruments cheaper than this (0 = off)


class GroupLiveReq(BaseModel):
    strategy: Strategy
    stopDefault: bool = False         # as LiveStartReq's
    group: GroupReq
    fast: FastEntry = Field(default_factory=FastEntry)


class ShareReq(BaseModel):
    image: Optional[str] = Field(None, max_length=3_000_000)   # the share card as a base64 PNG (data URL or bare)


class ReferralReq(BaseModel):
    code: Optional[str] = Field(None, max_length=64)            # the invite code from the link the newcomer arrived by


class BreadthAlertReq(BaseModel):
    group: str = Field(..., max_length=40)                      # a market breadth group, e.g. nifty500
    level: float = Field(..., ge=1, le=99)                      # % of stocks above their 50-day average


class DeleteMyDataReq(BaseModel):
    """Deleting your own data: the email of the account, typed in to confirm."""
    confirm: str = Field(..., min_length=1, max_length=320)
