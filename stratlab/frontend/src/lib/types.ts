import type { GreekModel, ModelLeg, NetGreeks, OptionGreeks } from "./greeks";

export type RefType =
  | "price" | "num" | "sma" | "ema" | "rsi" | "macd" | "macd_signal" | "macd_hist"
  | "bb_upper" | "bb_mid" | "bb_lower" | "vwap" | "supertrend" | "stage"
  | "adx" | "stoch_k" | "atr_pct" | "dc_upper" | "dc_lower" | "volume" | "vol_sma"
  | "open" | "high" | "low" | "body" | "upper_wick" | "lower_wick" | "range" | "atr"
  | "prev_close" | "day_open" | "day_high" | "day_low" | "day_chg" | "india_vix" | "india_vix_chg"
  | "oi_change_pct" | "rollover_pct" | "basis_pct";
export type Op = "xa" | "xb" | "gt" | "lt" | "eq";
export type Tf = "1d" | "1h" | "15m" | "5m";
export type HigherTf = "15m" | "1h" | "1d";

export interface Ref { t: RefType; p?: number | null; m?: number | null; v?: number | null; ago?: number | null; k?: number | null; tf?: HigherTf | null }
export interface Cond { l: Ref; op: Op; r: Ref; w?: number | null }
export interface Risk {
  capital: number; riskPct: number; maxAlloc: number; sl: number; tgt: number; brokerage: number; slippage: number;
  trail?: number; maxBars?: number;
  stopType?: "pct" | "points" | "atr" | "swing"; tgtType?: "pct" | "points" | "r";
  sizing?: "risk" | "capital"; perTrade?: number; leverage?: number;
}
export interface Session { start: string; end: string; squareoff: string; maxTradesDay: number; cooldown: number; dailyLossPct: number }
export interface Strategy {
  name: string; tf: Tf; text: string; entry: Cond[]; exit: Cond[]; entryJoin: "all" | "any" | "score"; risk: Risk;
  side?: "long" | "short" | "both"; minScore?: number; shortEntry?: Cond[]; shortExit?: Cond[];
  session?: Session; product?: "auto" | "delivery" | "intraday";
}

export interface Instrument {
  id: string; token?: number | string | null; symbol: string; name?: string; exchange?: string; type?: string;
  match?: number;           // search results: how well it matched (0 the symbol itself … 5 with a typo)
  market?: string; currency?: string; step?: number; lot?: number; fno?: boolean; expiry?: string | null;
  strike?: number | null; tz?: string;
  etf?: boolean;            // an Indian ETF the broker lists as "EQ" (DG-003)
  stopDefault?: boolean;    // a paper session's: its stop is StratLab's own default, not the idea's
  stored?: boolean;         // from the stored company list while live market data is off (DP2-002)
  contract?: string; unit?: string; lot_units?: number;   // MCX: the contract traded, the price unit, price units per lot
}

export interface Market {
  id: string; name: string; venues: string; currency: string | null; symbol: string; tz: string;
  hours: { open: string | null; close: string | null; days: string; fo_close?: string | null } | null; what: string; costs: string;
  brokerage: number; status: "live" | "offline" | "soon"; max_days: Record<Tf, number> | null;
  holidays?: string[];      // weekday closures in the next few weeks, as dates in the exchange's own calendar
  stored_daily?: boolean;   // offline, but a daily test runs on its stored daily closes meanwhile (India's, LIVE11B-013)
}

export type VerdictKind = "edge" | "mixed" | "luck" | "not_enough" | "no_edge";
export type CheckStatus = "pass" | "warn" | "fail" | "skip";

export interface Check {
  id: "unseen" | "nearby" | "shuffle" | "sample"; title: string; status: CheckStatus; detail: string;
  data: any;
}
export interface Verdict {
  verdict: VerdictKind; headline: string; summary: string; passed: number; total: number; checks: Check[];
  suggestions: { action: string; text: string }[];
}
export interface Stats {
  ret: number; pnl: number; cagr: number | null; mdd: number; sharpe: number; n: number; win: number;
  pf: number | null; avg: number; buy_hold_ret: number;
  // bt114: buy and hold with the dividends stored added (cash, not reinvested), on prices alone, and the line matched to the share of
  // the account the strategy had invested on average; `dividends` says whether any were added
  buy_hold_price_ret?: number; dividends_pct?: number; dividends?: "added" | "none_in_window" | "not_stored";
  exposure?: number; buy_hold_matched_ret?: number;
  buy_hold_mdd?: number;     // buying and holding's own worst fall, 0 or below (Release 226; an older run's is read off its line)
  skipped_size?: number;     // entry signals skipped because one share or lot cost more than the budget
  emptied_on?: string | null; // the day the account reached zero (R13S-001): nothing traded after it, the loss stops at -100%
  shown_ret?: number;        // a run saved before accounts stopped at zero: the return it was stored with (R18-008)
}
export interface Costs {
  gross_pnl: number; total: number; items: { label: string; amount: number }[]; net_pnl: number;
  tax: { amount: number | null; note: string; steps?: string[] }; kept: number;
}
export interface Trade {
  entry_t: string; exit_t: string | null; entry: number; exit: number; qty: number; pnl: number;
  costs?: number; ret: number; why: string; side?: "long" | "short"; symbol?: string;
  part?: "built" | "unseen";      // which part of the unseen-data check it counts in (the part it was opened in)
  spans_split?: boolean;          // opened in the built part and closed in the unseen one
  cash_short?: boolean;           // a group trade sized to the cash the pot had left free (R38-003)
}
export interface GroupMember { id?: string; symbol: string }
export interface Group { id: string; name: string; market: string; maxOpen: number; members: GroupMember[] }
export interface GroupResult {
  name: string; max_open: number; most_open: number; skipped: string[];
  members: { symbol: string; id: string; trades: number; pnl: number; win: number | null; buy_hold: number | null; open?: number; open_pnl?: number }[];
}
export interface Experiment {
  trades_trimmed?: number;           // older experiments keep only their last few trades
  trimmed_pnl?: number;              // ...and the P&L of the ones cleared
  trades_omitted?: number;           // closed trades beyond the newest 200, never kept as rows
  omitted_pnl?: number;              // ...and their P&L
  v: number; label: string; created_at: string; strategy: Strategy; instrument: Instrument; days: number; tf: Tf;
  candles: number; range: { from: string; to: string }; stats: Stats; costs: Costs; verdict: Verdict;
  series: { t: string[]; close: number[]; equity: (number | null)[]; buy_hold: (number | null)[]; buy_hold_matched?: (number | null)[];
    overlays: Record<string, (number | null)[]>; split: number | null };
  trades: Trade[];
  basket?: Basket;
  group?: GroupResult;
  /** a business split off inside the test, and what was done about it (the server's words) */
  demerger_note?: { tone: "info" | "warn"; text: string } | null;
  walkforward?: WalkForward;
  req_days?: number;         // the period asked for
  req_range?: { start: string | null; end: string | null } | null;   // ...or the two dates it was asked to run between (Release 226)
  public?: string;
  library?: string;         // its entry in the strategy library, when published          // the token of its public link, when one is on
}
export interface WFWindow {
  train_from: string; train_to: string; test_from: string; test_to: string;
  chosen: { label: string; value: number; yours: number }[]; train_ret: number; test_ret: number; fixed_ret: number; trades: number;
}
export interface WalkForward {
  status: "pass" | "warn" | "fail" | "skip"; headline: string; detail: string; windows: WFWindow[];
  wf_ret?: number; fixed_ret?: number; buy_hold_ret?: number; profitable?: number; total?: number; trades?: number;
  efficiency?: number | null; settings_used?: number; tuned?: string[]; grid_size?: number; from?: string; to?: string;
  series?: { t: string[]; wf: number[]; fixed: number[] };
}
/** `from`: the first day its prices cover; `short`: well after the period's own first day, so it isn't counted (DA-030). */
export interface BasketRow { id: string; symbol: string; name?: string | null; ret?: number; buy_hold?: number; n?: number; win?: number; mdd?: number; error?: string; from?: string; short?: boolean }
export interface Basket {
  status: "pass" | "warn" | "fail"; headline: string; market: string; days: number; tested: number; profitable: number;
  beat_buy_hold: number; median_ret: number | null; rows: BasketRow[]; shorter?: { symbol: string; from: string }[];
}
export interface NotebookSummary { experiments: number; last_verdict: VerdictKind | null; last_label: string | null; /** the last run's return in %, to say "Capital lost" at the −100% floor */ last_return?: number | null;
  /** the last run was saved by an older version and its figures contradict each other, so none are shown (R38-001) */ last_legacy?: boolean }
export interface NotebookItem {
  id: string; name: string; question: string | null; instrument: Instrument | { id: string } | null;
  summary: NotebookSummary | null; updated_at: string; tf?: Tf | null; pinned?: boolean; /** the person's own name for a set of notebooks */ folder?: string | null;
}
export interface Notebook extends NotebookItem {
  kind: "notebook"; notes: string; strategy: Strategy; instrument: Instrument | null; experiments: Experiment[];
  group?: Group | null;
  /** Rules that can never be true or are true on every candle, as they read (R18-002). A run is refused with the first kind. */
  rule_problems?: { never?: string[]; always?: string[] };
  /** The questions about the idea still open, and the answers so far (R5O-010). */
  gaps?: import("../components/Gaps").GapInfo | null;
}

export interface PlanInfo {
  name: string; price: number; backtests_per_month: number | null; ai_builds_per_month: number | null;
  /** price102: the decks this account makes: Free a theme's PDF, marked "Made with StratLab" (plans.DECK_RULES) */
  deck_kinds?: ("company" | "theme")[]; deck_formats?: ("pdf" | "pptx")[]; deck_mark?: boolean;
  live_limit: number; live_trial_days: number | null;
  /** every indicator beyond price, SMA, EMA and RSI (Basic and up) */
  indicators: boolean;
  /** Indian futures and options (Pro) */
  fno: boolean;
  price_year?: number; group_size?: number; holdings?: number; stock_alerts?: number; follows?: number; screens?: number;
  deepdives_per_month?: number | null; decks_per_month?: number | null; features?: Record<string, boolean>;
  /** FREE-TIER: new themes mapped a month, and the daily AI caps (null: none). */
  themes_per_month?: number | null; ai_reads_per_day?: number | null; search_ai_per_day?: number | null;
  /** Market Watch (MW-1): lists, symbols in a list, charts that keep drawings, indicators on a chart. null: no limit. */
  watchlists?: number | null; watchlist_symbols?: number | null; chart_saves?: number | null; chart_indicators?: number | null;
  /** kept counts (None: no limit) */
  mf_schemes?: number | null; networth_items?: number | null; journal_trades?: number | null; family_members?: number;
}
/** Experience: only changes defaults (what starts open, which tools are suggested), never what's allowed. */
export type Level = "new" | "some" | "pro";
export type Focus = "invest" | "trade" | "money" | "both";

export type FreeChange = { on: string; rows: { key: string; label: string; before: number | null; after: number | null }[]; moves: string[]; over?: string[] };

export interface Me {
  /** one of StratLab's own accounts (an admin or a test account): left out of usage analytics (conv101) */
  internal?: boolean;
  id: string; email: string | null; plan: "free" | "basic" | "pro"; plan_info: PlanInfo;
  /** given_by_owner: a paid plan the site owner gave by hand, with no subscription behind it (nothing renews, nothing to cancel). */
  billing: { subscribed_plan: string | null; status: string | null; renews_or_ends: string | null; cancel_at_period_end: boolean; given_by_owner?: boolean;
    /** Release 266: bought as one payment (nothing renews); near its end it can be paid for again; an order not known to be paid yet */
    one_payment?: boolean; pay_again?: boolean; pending_order?: string | null };
  /** How the person signed in, as the sign-in service says ("google", "email"), when the session itself doesn't say. */
  signed_in_with?: string | null;
  usage: { backtests_used: number; backtests_limit: number | null; ai_used: number; ai_limit: number | null;
    deepdive_used?: number; deepdive_limit?: number | null; deck_used?: number; deck_limit?: number | null;
    /** FREE-TIER: new themes mapped this month and the plan's limit (null: none). */
    theme_used?: number; theme_limit?: number | null;
    /** The plan's own limits (what the Plans page lists), and what lifts them now ("early access", "the launch offer"). */
    deepdive_plan_limit?: number | null; deck_plan_limit?: number | null; lifted_by?: string | null;
    /** Fresh AI reads today (India's day) against the daily cap; a null limit is no cap (Pro, the site's admins). */
    ai_reads_today?: number; ai_reads_limit?: number | null; ai_reads_cap_for?: "admin" | null;
    /** The viewed plan's own daily cap on fresh AI reads (null: none), even where it isn't enforced (an admin); and the daily
     * safety cap on unlimited AI builds (Pro's), null on a plan with a monthly limit. */
    ai_reads_plan_limit?: number | null; ai_builds_per_day?: number | null };
  /** Free's paper trading trial; `days_left`: its Indian trading days still to come, today's included (DP2-031). */
  trial: { started: boolean; active: boolean; ends_at: string | null; available: boolean; days?: number; days_left?: number } | null;
  live_running: number; live_limit: number;
  alerts: { channels?: { push: boolean; telegram: boolean; email: boolean }; enabled: boolean; telegram_chat_id: string | null; telegram_verified?: boolean; email: string | null; email_off?: boolean; daily_report?: boolean };
  data_online: boolean;
  data_note?: { closed: "weekend" | "holiday" | null; back_at: string | null } | null; billing_enabled?: boolean; yearly_enabled?: boolean; is_admin?: boolean;
  plans?: Record<string, { price: number; price_year: number } & Record<string, unknown>>;
  paid_plan?: "free" | "basic" | "pro";
  /** The site owner is viewing the app as this plan (lib/viewAs.ts); the server sends it for the owner only, null when it is off. */
  view_as?: "free" | "basic" | "pro" | null;
  promo?: { until: string } | null; free_basic_until?: string | null;
  /** auto105: a new account's 7-day Pro trial while it runs (backend pro_trial.public), else null */
  pro_trial?: { until: string; days_left: number; days: number } | null;
  /** pass146: the tax pass while it runs (the tax features are then on in plan_info.features too), else null */
  tax_pass?: { until: string; features: string[] } | null;
  /** follow211: the companies whose deck was bought for one payment, while each runs (lib/deckPass.ts) */
  deck_passes?: { region: string; symbol: string; name: string; until: string }[];
  /** ...and those with an order made lately and not settled: their page asks the server once whether it was paid (a tab closed after paying) */
  deck_orders?: { region: string; symbol: string }[];
  /** FREE-TIER: an account made before the smaller Free plan keeps the old counts until `on`; the notice lists each change (lib/freeChange.ts). */
  free_change?: FreeChange | null;
  prefs?: { level: Level | null; focus?: Focus | null; space?: "trade" | "invest" | "money" | "all" | null; mine?: { order: string[]; hidden: string[] } | null; broker?: string | null;
    /** Which companies the calendars and Invest home open on: every company (the default) or only the person's own stocks (owner, 5 Nov). */
    companies?: "all" | "mine" | null; /** the market picked in Settings: pages open on it */ market?: "IN" | "US" | null; /** the pages pinned to My space's menu */ pins?: string[] | null };
  /** What anyone can buy and use today: the same answer /pricing gives the landing page (lib/offer.ts words it). */
  offer?: Offer;
  /** price102: the person's student request (null: none sent) */
  student?: StudentState | null;
  /** The first-run guide, kept on the account: shown once per person, not once per device. */
  onboarding?: { welcome: string | null; tour: "done" | "skipped" | null };
  /** One-line notes for the person not yet shown: a figure they reported was fixed (backend feedback.notes_for). */
  notes?: { id: string; at: string; path: string; text: string }[];
  /** The account already has holdings, notebooks, a paper session or a watchlist: the welcome question is not asked of it. */
  established?: boolean;
  /** My Holdings has at least one stock: the Money space's main button then says "Update holdings" (LIVE1C-055). */
  has_holdings?: boolean;
}

/** plans.offer_state() on the server: payments on or not, the launch offer, and Free's limits as they apply today. */
export interface Offer {
  mode: "early" | "promo" | "paid"; payments: boolean; yearly: boolean; promo_until: string | null;
  free_now: Record<string, number | null>; free_trial_days: number | null;
  /** new payments are paused for now (backend app/pay_pause.py): prices stay, nothing can be bought; `payments` stays true. Read lib/payPause.ts */
  paused?: boolean;
  /** who takes the payment; with "cashfree" every plan is one payment for a month or a year and nothing renews */
  provider?: "cashfree" | "razorpay";
  /** price102: the founding-member yearly prices while they can be bought (backend offers.founding_public), else null */
  founding?: Founding | null;
  /** LIVE20B-005 (auto105): the student price, said signed out too (backend offers.student_offer) */
  student?: { price: number; line: string } | null;
}

/** price102 (GTM P1): Basic and Pro yearly at founding-member prices until `until` or the first `seats` paying customers, kept on renewal. */
export interface Founding { open: boolean; until: string; seats: number; prices: { basic: number; pro: number }; was: { basic: number; pro: number };
  /** the server's words: "31 Dec 2026, 11:59 pm IST", the line above the plan cards, a yearly card's note and a lock's yearly price per plan */
  deadline: string; line: string; note: { basic: string; pro: string }; year: { basic: string; pro: string };
  /** LIVE20B-003/004 (auto105): places left, a card's one-line note, the saving badge, the regular yearly prices after the offer, and that
   *  the offer is in rupees only (the server's words; older answers lack them) */
  left?: number | null; short?: string; card?: { basic: string; pro: string }; places?: string; badge?: string; regular?: string; inr_only?: string }

/** price102 (GTM P3): the person's student request; `price` is set once approved at the student price (their Basic yearly checkout). */
export interface StudentState { status: "pending" | "approved" | "rejected"; mode: "price" | "grant" | null; at: string | null; decided_at: string | null; price: number | null }

export interface LiveEvent { t: string; side: "buy" | "sell"; px: number; qty: number; why: string; pnl?: number;
  /** "corp": a bonus, split or dividend applied on its ex-date (a log line: no side, quantity or price) */
  kind?: "corp" }
export interface LiveOrder { side: "buy" | "sell"; qty: number; price: number; reason: string | null; pnl: number | null; ts: string }
export interface LiveSnapshot {
  id: string; name: string; status: "running" | "stopped" | "paused"; stop_reason?: string | null; notice?: string | null;
  instrument: Instrument; strategy: Strategy; started_at: string; stopped_at?: string | null;
  last_price?: number | null; last_tick_at?: string | null; feed_connected?: boolean;
  bars: { t: string; o: number; h: number; l: number; c: number }[]; forming?: { t: string; o?: number; h?: number; l?: number; c: number } | null;
  overlays: Record<string, (number | null)[]>; events: LiveEvent[]; equity_curve: { t: string; eq: number }[]; /** brokerage, taxes and fees paid so far; an older server sends none */ charges?: number | null;
  account: { capital: number; equity: number; cash: number; qty: number; entry?: number | null; stop?: number | null;
    target?: number | null; unrealised: number; realised: number; trades: number; wins: number;
    side?: "long" | "short"; valued_at?: number | null; emptied_on?: string | null };
  orders: LiveOrder[];
}
export interface LiveRow {
  id: string; name: string; instrument: Instrument; status: "running" | "stopped" | "paused";
  started_at: string; stopped_at: string | null; stop_reason: string | null;
  /** done for the day at its daily loss cap (a running session only) */
  cap_hit?: boolean;
}

// ---------- options ----------
/** How a leg's strike is picked: a distance from the money, or a rule resolved on the quotes at entry (Pro). */
export type StrikePick = "offset" | "delta" | "delta_range" | "premium" | "straddle_pct";
export interface OptLeg { side: "sell" | "buy"; opt: "CE" | "PE"; offset: number; lots: number;
  pick?: StrikePick; delta?: number; deltaTo?: number; premium?: number; premiumOp?: "near" | "gte" | "lte"; pct?: number }
export interface OptionStrategy {
  name: string; structure: string; exchange: "NFO" | "BFO" | "MCX" | "CDS"; underlying: string; expiry: string;
  offsetUnit: "strikes" | "points"; legs: OptLeg[];
  timing: { entry: string; lastEntry: string; squareoff: string; maxEntries: number; cooldown: number };
  risk: { stopType: "none" | "amount" | "credit_pct"; stop: number; tgtType: "none" | "amount" | "credit_pct"; tgt: number;
    trailAfter: number; trailBy: number; legStopPct: number; dailyLoss: number };
  recenter: { enabled: boolean; every: number; threshold: number; roll: "shorts" | "all" };
  sizing: { mode: "lots" | "margin"; lots: number; capital: number; safety: number };
  costs: { brokerage: number; slippageTicks: number; freeze: number };
  notes: string;
  signal?: { rules: Strategy; notebook?: string | null; name: string; short: "mirror" | "none";
    /** when these rules were read from the notebook (an instant): the page says "as of" it */
    asOf?: string;
    /** the rules' stop is StratLab's own default, not the idea's */
    stopDefault?: boolean } | null;
  vix?: { min: number; max: number } | null;     // enter only while India VIX is inside this band (0 = that end open)
}
export interface Underlying { exchange: "NFO" | "BFO" | "MCX" | "CDS"; name: string; lot: number; expiries: string[]; lots?: Record<string, number>; venue: string; popular: boolean; freeze: number; index: boolean;
  recorded?: boolean; as_of?: string | null }   // from the last recorded chain while the live feed is offline (DB-001)
export interface OptQuote { ltp: number | null; bid: number | null; ask: number | null; oi?: number | null; volume?: number | null; ts?: string | null; /** the session before's close */ close?: number | null }
export interface OptChain { expiry: string | null; expiries?: string[]; lot?: number; spot: number | null; atm?: number; step?: number;
  rows: { strike: number; ce: OptQuote | null; pe: OptQuote | null; ce_g?: OptionGreeks | null; pe_g?: OptionGreeks | null }[]; freeze?: number;
  model?: GreekModel | null;       // the inputs every strike's IV and Greeks share (model estimates)
  spot_from?: "quote" | "spot" | "none" | "recorded"; spot_ts?: string | null;   // a currency option's underlying: the spot rate when its future has no live quote (R13-002)
  recorded?: boolean; as_of?: string | null }      // the last recorded chain, while the live feed is offline (DB-001)
/** A position's model view (options/greeks.py position): each leg's IV and Greeks per option, the what-if inputs of the
 * legs that have an IV, and the net Greeks (× quantity, sold legs negative). */
export interface PositionGreeks { legs: (OptionGreeks | null)[]; model_legs: ModelLeg[]; complete: boolean; net: (NetGreeks & { pnl: number }) | null }
export interface OptPreview {
  spot: number; atm: number; step: number; expiry: string; lot: number; freeze: number; units: number;
  margin_one: number | null; margin: number | null; strikes: number[]; expiries?: string[];
  sizing_note?: string | null;   // margin sizing without a margin figure: 1 unit, and why
  legs: { side: "sell" | "buy"; opt: "CE" | "PE"; lots: number; strike: number | null; sym: string | null; quote: OptQuote | null; fill: number | null;
    rule?: string; pick?: string | null;     // the leg's rule in words, and why a strike rule picked its strike (or why none)
    from_last?: boolean;                     // priced from the last trade: no bid or ask on the side it fills on (R11C-007)
    no_live?: boolean }[];                   // no live quote at all: no bid, no ask, nothing traded (R13-002)
  tick?: number;                       // the contract's price step (0.0025 for USDINR)
  from_last?: number;                  // how many legs were priced from the last trade
  impossible?: string | null;          // why these fills can't be real (a profit at every price)
  no_live?: number;                    // legs with no live quote at all (no bid, no ask, nothing traded): not priced (R13-002)
  no_live_text?: string | null;        // what the page says then
  spot_from?: "quote" | "spot" | "none" | "recorded";   // the underlying's own quote, or the spot rate a currency option settles at
  spot_ts?: string | null;             // when the underlying's quote was struck
  recorded?: boolean; as_of?: string | null;   // priced on the last recorded chain, as of its time (DB-001)
  charges?: OptCharges | null;     // opening and closing every leg once at the fills shown; null when a leg has no quote
  model?: GreekModel | null; greeks?: PositionGreeks | null;     // null once the expiry has passed
}
/** /options/greeks: an open position's model on today's quotes, with what closing every leg would cost. */
export interface HeldGreeks extends PositionGreeks { model: GreekModel; spot: number; close_charges: { total: number; orders: number } | null }
/** /options/roll: one leg closed and another strike or expiry opened in its place. */
export interface OptRoll {
  leg: number; spot: number;
  close: { opt: "CE" | "PE"; strike: number; expiry: string; side: "buy" | "sell"; px: number; sym: string | null };
  open: OptionGreeks & { opt: "CE" | "PE"; strike: number; expiry: string; side: "buy" | "sell"; px: number; sym: string | null };
  premium: number; charges: { total: number; orders: number; items: { key: string; label: string; amount: number }[] }; net: number;
  before: NetGreeks; after: NetGreeks; complete: boolean; model: GreekModel; model_to: GreekModel;
}
/** A structure's round-trip charges, with the breakevens before and after them (options/charges.py). */
export interface OptCharges {
  total: number; orders: number; brokerage_per_order: number; freeze: number | null;
  items: { key: string; label: string; amount: number }[];
  credit: boolean; premium: number; premium_after: number | null; pct_of_premium: number | null;
  max_profit: number | null; max_profit_after: number | null; pct_of_max_profit: number | null;
  max_loss: number | null; max_loss_after: number | null;     // the worst at expiry, a negative amount; null when unbounded
  breakevens: number[]; breakevens_after: number[]; rates_as_of: string;
}
export interface OptLegLive { sym: string; opt: "CE" | "PE"; side: "sell" | "buy"; strike: number; qty: number; entry: number; mark: number; open: boolean; pnl: number }
export interface OptTrade { opened: string; closed: string; why: string; note?: string; pnl: number; gross: number; costs: number; credit: number; rolls: number;
  units: number; orders: number; best: number; worst: number; expiry: string; legs: { sym: string; side: string; qty: number; entry: number; exit: number | null }[] }
export interface OptionSnapshot {
  id: string; name: string; kind: "options"; status: "running" | "stopped" | "paused"; stop_reason?: string | null; notice?: string | null;
  instrument: { symbol: string; exchange: string; underlying: string }; strategy: OptionStrategy; started_at: string; stopped_at?: string | null;
  spot: number | null; last_tick_at?: string | null; fresh: boolean; feed_connected?: boolean; expiry?: string | null; lot?: number | null; note: string;
  legs: OptLegLive[];
  position: { opened: string; center: number; spot_in: number; credit: number; mtm: number; costs: number; net: number; best: number; worst: number;
    rolls: number; units: number; orders: number; expiry: string; dir?: "long" | "short" | null;
    /** why an expired position is still open (no settlement price yet) */
    held?: string | null } | null;
  signal?: { tf: Tf; position: "long" | "short" | null; since: string | null; last_candle: string | null; price: number | null; ok: boolean;
    name: string; short: "mirror" | "none" } | null;
  events: { t: string; side: "buy" | "sell"; qty: number; px: number; why: string; sym: string; pnl?: number; slices?: number;
    strike?: number; opt?: "CE" | "PE"; pick?: string; kind?: "skip"; vix?: number }[];
  trades: OptTrade[]; equity_curve: { t: string; eq: number }[];
  account: { capital: number; equity: number; cash: number; realised: number;
    /** null when the saved day isn't today (a stopped or paused session, R5B) */
    today: number | null; halted: boolean; entries_today: number;
    trades: number; wins: number; unrealised: number;
    /** after a trade closed: when the gap the rules keep between trades ends (an instant), and that time ("13:41") when it
     * falls before the day's last entry (R7T-013) */
    cool_until?: string | null; next_entry?: string | null };
}

/** feat109: an options backtest on end-of-day prices (backend/app/options/backtest.py). */
export interface OptBtTrade {
  entry_t: string; exit_t: string | null; expiry: string; held: number; premium: number; gross: number; costs: number; pnl: number;
  why: string; part: "built" | "unseen"; lot: number; atm: number | null; settle?: number | null; forward?: number | null;
  /** how far the underlying went while it was held, in percent; missing on the sample, read off `settle` and `forward` */ move?: number | null;
  legs?: { side: "buy" | "sell"; opt: "CE" | "PE"; strike: number; qty: number; lots: number; entry: number; exit: number | null }[];
}
export interface OptBtCycle { expiry: string; trades: number; premium: number; gross: number; costs: number; pnl: number; open: boolean; first: string; last: string | null }
export interface OptBtResult {
  underlying: string; exchange: string; capital: number; range: { from: string; to: string; days: number };
  stats: { n: number; open: number; ret: number; net: number; gross: number; costs: number; win: number; pf: number | null; avg: number; best: number | null; worst: number | null; mdd: number; avg_held: number | null };
  series: { t: string[]; equity: number[]; split: number }; trades: OptBtTrade[]; cycles: OptBtCycle[]; costs: { key: string; label: string; amount: number }[];
  skips: Record<string, number>; eod: string; source: string; notes: string[]; verdict: Verdict; missing_days?: number;
}
export interface OptBtProgress { name: string | null; done: number; total: number; running: boolean; eta_s: number; error: string | null }
export type OptBtAnswer =
  | { status: "done"; result: OptBtResult; sample?: boolean; note?: string }
  | { status: "fetching" | "busy"; fetch: OptBtProgress; message?: string; have?: number; need?: number };
