import type { Cond, Op, Ref, RefType, Risk, Strategy, Tf } from "./types";

/** What a rule can compare, in the groups the rule editor shows (R5O-040): plain names, and `friendly` is the short
 * explanation shown under the list for the one picked. */
export type IndicatorGroup = "avg" | "momentum" | "trend" | "range" | "volume" | "candle" | "day" | "market" | "fo";
export const INDICATOR_GROUPS: [IndicatorGroup, string][] = [
  ["avg", "Price and averages"], ["momentum", "Momentum"], ["trend", "Trend"], ["range", "Swings and breakouts"],
  ["volume", "Volume"], ["candle", "The candle"], ["day", "The trading day"],
  ["market", "The market (India VIX; intraday candles see the previous close)"], ["fo", "F&O stock data (India, daily candles)"],
];
export const INDICATORS: { t: RefType; name: string; friendly: string; pro?: boolean; group: IndicatorGroup }[] = [
  { t: "price", name: "Price", friendly: "The closing price of each candle.", group: "avg" },
  { t: "sma", name: "Average (SMA)", friendly: "The plain average of the last N closing prices.", group: "avg" },
  { t: "ema", name: "Fast average (EMA)", friendly: "An average of the last N closes that leans on the newest ones, so it turns sooner.", group: "avg" },
  { t: "vwap", name: "Volume-weighted average (VWAP)", friendly: "The average price weighted by how much traded at each price. On intraday candles it restarts every trading day (the length is not used); on daily candles it is a rolling average over the length you set, not the day's VWAP.", pro: true, group: "avg" },
  { t: "bb_upper", name: "Upper band (Bollinger)", friendly: "The average plus a few standard deviations: a band above the price.", pro: true, group: "avg" },
  { t: "bb_mid", name: "Middle band (Bollinger)", friendly: "The average the Bollinger bands sit around.", pro: true, group: "avg" },
  { t: "bb_lower", name: "Lower band (Bollinger)", friendly: "The average minus a few standard deviations: a band below the price.", pro: true, group: "avg" },
  { t: "rsi", name: "RSI (0–100)", friendly: "Momentum from 0 to 100: high after a run of gains, low after a run of losses.", group: "momentum" },
  { t: "macd", name: "MACD line", friendly: "The gap between a fast and a slow average.", pro: true, group: "momentum" },
  { t: "macd_signal", name: "MACD signal line", friendly: "A smoothed MACD line; crossings of the two are the usual signal.", pro: true, group: "momentum" },
  { t: "macd_hist", name: "MACD histogram", friendly: "MACD line minus its signal line: above 0 when the line is above.", pro: true, group: "momentum" },
  { t: "stoch_k", name: "Stochastic (0–100)", friendly: "Where the close sits in the recent high-low range, from 0 (at the low) to 100 (at the high).", pro: true, group: "momentum" },
  { t: "supertrend", name: "Supertrend", friendly: "A trailing line below the price in an uptrend and above it in a downtrend.", pro: true, group: "trend" },
  { t: "stage", name: "Stage (1–4)", friendly: "Where the price is in its cycle, from the long average and its slope: 1 basing, 2 rising, 3 topping, 4 falling.", pro: true, group: "trend" },
  { t: "adx", name: "Trend strength (ADX)", friendly: "How strong the trend is, from 0 to 100, whichever way it runs.", pro: true, group: "trend" },
  { t: "atr_pct", name: "Volatility % (ATR)", friendly: "The average candle range as a % of the price.", pro: true, group: "range" },
  { t: "dc_upper", name: "Highest high of N candles", friendly: "The highest high of the previous N candles: crossing above it is a breakout.", pro: true, group: "range" },
  { t: "dc_lower", name: "Lowest low of N candles", friendly: "The lowest low of the previous N candles: crossing below it is a breakdown.", pro: true, group: "range" },
  { t: "volume", name: "Volume", friendly: "How much traded in the candle.", pro: true, group: "volume" },
  { t: "vol_sma", name: "Average volume", friendly: "The average volume of the last N candles.", pro: true, group: "volume" },
  { t: "atr", name: "ATR (points)", friendly: "average range", pro: true, group: "candle" },
  { t: "open", name: "Open", friendly: "the open", pro: true, group: "candle" },
  { t: "high", name: "High", friendly: "the high", pro: true, group: "candle" },
  { t: "low", name: "Low", friendly: "the low", pro: true, group: "candle" },
  { t: "body", name: "Candle body", friendly: "the candle body", pro: true, group: "candle" },
  { t: "upper_wick", name: "Upper wick", friendly: "the upper wick", pro: true, group: "candle" },
  { t: "lower_wick", name: "Lower wick", friendly: "the lower wick", pro: true, group: "candle" },
  { t: "range", name: "Candle range (high − low)", friendly: "the candle range", pro: true, group: "candle" },
  { t: "day_chg", name: "Day change %", friendly: "the day's change", pro: true, group: "day" },
  { t: "prev_close", name: "Previous day's close", friendly: "yesterday's close", pro: true, group: "day" },
  { t: "day_open", name: "Day open", friendly: "today's open", pro: true, group: "day" },
  { t: "day_high", name: "Day high (so far)", friendly: "today's high", pro: true, group: "day" },
  { t: "day_low", name: "Day low (so far)", friendly: "today's low", pro: true, group: "day" },
  { t: "india_vix", name: "India VIX (daily close)", friendly: "India VIX", pro: true, group: "market" },
  { t: "india_vix_chg", name: "India VIX change %", friendly: "India VIX's change", pro: true, group: "market" },
  // an Indian F&O stock's stored daily futures facts (the stock futures desk), on daily candles
  { t: "oi_change_pct", name: "Futures OI change %", friendly: "the change in futures open interest", pro: true, group: "fo" },
  { t: "rollover_pct", name: "Rollover % (OI in later expiries)", friendly: "the rollover", pro: true, group: "fo" },
  { t: "basis_pct", name: "Futures basis % (over the share)", friendly: "the futures' premium", pro: true, group: "fo" },
];
const PRO_TYPES = new Set(INDICATORS.filter((i) => i.pro).map((i) => i.t));
export const DEFAULTS: Partial<Record<RefType, [number, number?]>> = {
  sma: [20], ema: [20], rsi: [14], macd: [12, 26], macd_signal: [12, 26], macd_hist: [12, 26],
  bb_upper: [20, 2], bb_mid: [20, 2], bb_lower: [20, 2], vwap: [20], supertrend: [10, 3], stage: [150, 20],
  adx: [14], stoch_k: [14, 3], atr_pct: [14], dc_upper: [20], dc_lower: [20], vol_sma: [20], atr: [14],
};
export const OPS: { op: Op; say: string; short: string }[] = [
  { op: "xa", say: "crosses above", short: "crosses above" },
  { op: "xb", say: "crosses below", short: "crosses below" },
  { op: "gt", say: "is above", short: "is above" },
  { op: "lt", say: "is below", short: "is below" },
  { op: "eq", say: "is", short: "is" },
];
export const opSay = (op: Op) => OPS.find((o) => o.op === op)!.say;

export function mkRef(t: RefType): Ref {
  if (t === "price") return { t };
  if (t === "num") return { t, v: 50 };
  const d = DEFAULTS[t];
  if (!d) return { t };
  return d[1] != null ? { t, p: d[0], m: d[1] } : { t, p: d[0] };
}

const PLAIN: Partial<Record<RefType, string>> = {
  open: "Open", high: "High", low: "Low", body: "Candle body", upper_wick: "Upper wick", lower_wick: "Lower wick",
  range: "Candle range", prev_close: "Prev close", day_open: "Day open", day_high: "Day high", day_low: "Day low", day_chg: "Day change %",
  india_vix: "India VIX", india_vix_chg: "India VIX change %",
  oi_change_pct: "Futures OI change %", rollover_pct: "Rollover %", basis_pct: "Futures basis %",
};
const TF_WORD: Record<string, string> = { "15m": "15m", "1h": "1h", "1d": "daily" };

/** A rule value's name with its modifiers: "1.5 × Candle body", "EMA 7 (1h)", "Price 1 ago". */
export function refName(r: Ref): string {
  let name = baseName(r);
  if (r.tf) name += ` (${TF_WORD[r.tf]})`;
  if (r.ago) name += ` ${r.ago} candle${r.ago === 1 ? "" : "s"} ago`;
  if (r.k && r.t !== "num") name = `${r.k} × ${name}`;
  return name;
}

function baseName(r: Ref): string {
  if (PLAIN[r.t]) return PLAIN[r.t]!;
  if (r.t === "atr") return `ATR ${r.p ?? 14}`;
  const d = DEFAULTS[r.t] ?? [];
  const p = r.p ?? d[0], m = r.m ?? d[1];
  switch (r.t) {
    case "price": return "Price";
    case "num": return String(r.v ?? "");
    case "sma": case "ema": case "rsi": case "vwap": return `${r.t.toUpperCase()} ${p}`;
    case "macd": return `MACD ${p},${m}`;
    case "macd_signal": return `MACD signal ${p},${m}`;
    case "macd_hist": return `MACD hist ${p},${m}`;
    case "bb_upper": case "bb_mid": case "bb_lower": return `BB ${r.t.slice(3)} ${p},${m}`;
    case "adx": return `ADX ${p}`;
    case "stoch_k": return `Stochastic ${p}`;
    case "atr_pct": return `ATR% ${p}`;
    case "dc_upper": return `${p}-candle high`;
    case "dc_lower": return `${p}-candle low`;
    case "volume": return "Volume";
    case "vol_sma": return `Avg volume ${p}`;
    case "stage": return p === 150 && m === 20 ? "Stage" : `Stage (${p}-candle avg)`;
    default: return `Supertrend ${p},${m}`;
  }
}

const allConds = (s: Strategy) => [...s.entry, ...s.exit, ...(s.shortEntry ?? []), ...(s.shortExit ?? [])];
export const usesPro = (s: Strategy) => allConds(s).some((c) => PRO_TYPES.has(c.l.t) || PRO_TYPES.has(c.r.t));
/** The indicators beyond price, SMA, EMA and RSI that the rules use, by their names in the rule editor ("Supertrend"). */
export const proNames = (s: Strategy) => [...new Set(allConds(s).flatMap((c) => [c.l.t, c.r.t]).filter((t) => PRO_TYPES.has(t))
  .map((t) => INDICATORS.find((i) => i.t === t)!.name))];

/** The rules in a few plain lines, as the simple converter read them: shown for a yes before a notebook is made from them,
 * since the converter can get an idea wrong (DP1-004). `mentioned`: what the words said, so a default stop is called one. */
export function ruleLines(s: Strategy, mentioned: string[] = []): string[] {
  const say = (c: Cond) => `${refName(c.l)} ${opSay(c.op)} ${c.r.t === "num" ? c.r.v : refName(c.r)}`;
  const join = s.entryJoin === "any" ? " or " : " and ";
  const short = s.side === "short";
  const out: string[] = [];
  if (s.entry.length) out.push(`${short ? "Sell short" : "Buy"} when ${s.entry.map(say).join(join)}`);
  if (s.exit.length) out.push(`${short ? "Buy back" : "Sell"} when ${s.exit.map(say).join(" or ")}`);
  if (s.side === "both" && (s.shortEntry ?? []).length) out.push(`Sell short when ${(s.shortEntry ?? []).map(say).join(join)}`);
  if (s.side === "both" && (s.shortExit ?? []).length) out.push(`Buy back a short when ${(s.shortExit ?? []).map(say).join(" or ")}`);
  const pct = (k: "stopType" | "tgtType") => ((s.risk[k] ?? "pct") === "pct" ? "%" : "");
  if (s.risk.sl > 0) out.push(`Stop loss ${s.risk.sl}${pct("stopType")}${mentioned.includes("sl") ? "" : " (a default: your words set none)"}`);
  if (s.risk.tgt > 0) out.push(`Target ${s.risk.tgt}${pct("tgtType")}`);
  if ((s.risk.trail ?? 0) > 0) out.push(`Trailing stop ${s.risk.trail}%`);
  // (31 Dec 2026: both were read and not said, so an idea on 1-hour candles that ends after 10 of them looked as if its words were lost)
  if ((s.risk.maxBars ?? 0) > 0) out.push(`Out after ${s.risk.maxBars} candle${s.risk.maxBars === 1 ? "" : "s"}`);
  if (mentioned.includes("tf")) out.push(`On ${(CANDLES[s.tf] ?? s.tf).toLowerCase()} candles`);
  return out;
}

/** How sure a line under "We read this as" is (57.1: the chips looked equally confident whether the words said it or not):
 * none = the words state it (read word for word); "ai" = the AI's reading, not checked word for word; "assumed" = not in the
 * words at all, a default the notebook runs until it is changed; "asked" = not in the words, and nothing is assumed: a
 * question below asks it. */
export type ReadMark = "ai" | "assumed" | "asked";
export const READ_MARK: Record<ReadMark, string> = { ai: "AI's reading", assumed: "Assumed", asked: "Asked below" };
const CANDLES: Record<string, string> = { "1d": "Daily", "1h": "1-hour", "15m": "15-minute", "5m": "5-minute" };

/** Whether the words speak of getting out of a trade at all ("sell when supertrend turns down"), read or not. */
export const saysWhenToSell = (text: string | null | undefined) => /\b(sell|exit|cover|buy back|square off|book profit|close (?:the |my )?(?:trade|position))\b/i.test(text ?? "");

/** "We read this as …" and "We assumed: …" for a built idea: each line of the rules in plain words with how sure it is, and
 * every assumption in a sentence (the reading's own, from the server, then the notebook's defaults). */
export function readAs(s: Strategy, g: { mentioned: string[]; usedAI: boolean; instName?: string | null; confirmed?: string[]; assumed?: string[]; answered?: Record<string, string> },
  hasInstrument: boolean): { lines: { text: string; mark?: ReadMark }[]; assumed: string[] } {
  const say = (c: Cond) => `${refName(c.l)} ${opSay(c.op)} ${c.r.t === "num" ? c.r.v : refName(c.r)}`;
  const said = (k: string, q = k) => g.mentioned.includes(k) || !!g.answered?.[q];
  const sure = (side: "entry" | "exit"): ReadMark | undefined => (g.confirmed ?? []).includes(side) || !g.usedAI ? undefined : "ai";
  const short = s.side === "short", join = s.entryJoin === "any" ? " or " : " and ";
  const lines: { text: string; mark?: ReadMark }[] = [], assumed = [...(g.assumed ?? [])];
  if (!hasInstrument && !g.answered?.inst) lines.push({ text: g.instName ? `Which stock or index: your words name "${g.instName}", and none is picked yet` : "Which stock or index: your words name none", mark: "asked" });
  // rules built by hand from words nothing could turn into a rule: that is said, not that the words hold none (Release 226, trader 9)
  const words = (s.text ?? "").trim();
  // (words the simple converter does read, with the rules still chosen to be written by hand, are not called unreadable)
  if (!s.entry.length && !(s.shortEntry ?? []).length && words) lines.push({ text: parseStrategyText(words).entry.length ? "When to buy or sell: yours to write under The rules"
    : "When to buy or sell: we couldn't turn your words into a rule. Add it under The rules" });
  if (s.entry.length) lines.push({ text: `${short ? "Sell short" : "Buy"} when ${s.entry.map(say).join(join)}`, mark: sure("entry") });
  if (s.side === "both" && (s.shortEntry ?? []).length) lines.push({ text: `Sell short when ${(s.shortEntry ?? []).map(say).join(join)}`, mark: sure("entry") });
  const out = short ? "Buy back" : "Sell";
  if (s.exit.length) {
    const stated = said("exit");
    lines.push({ text: `${out} when ${s.exit.map(say).join(" or ")}`, mark: stated ? sure("exit") : "assumed" });
    if (!stated) assumed.push(`The ${short ? "buy-back" : "sell"} rule: your words say when to ${short ? "sell short" : "buy"}, not when to ${short ? "buy back" : "sell"}, so it is the ${short ? "short" : "buy"} rule turning back.`);
  } else if (!said("exit") && saysHowItEnds(s.risk)) {       // the trailing stop or the time limit is the way out, on its own line below
    if (saysWhenToSell(words)) lines.push({ text: `${out} by ${endWords(s.risk)}; any other way your words name wasn't read`, mark: "asked" });
  } else if (!said("exit") && (s.entry.length || !words)) lines.push({ text: saysWhenToSell(words) ? `${out}: we couldn't turn your words into a rule` : `${out}: your words give no rule`, mark: "asked" });
  const tfSaid = said("tf");
  lines.push({ text: `${CANDLES[s.tf] ?? s.tf} candles`, mark: tfSaid ? undefined : "assumed" });
  if (!tfSaid) assumed.push(`${CANDLES[s.tf] ?? s.tf} candles: your words give no candle length.`);
  if ((s.risk.maxBars ?? 0) > 0) lines.push({ text: `Out after ${s.risk.maxBars} candle${s.risk.maxBars === 1 ? "" : "s"}`, mark: said("maxBars") ? undefined : "assumed" });
  const pct = (k: "stopType" | "tgtType") => ((s.risk[k] ?? "pct") === "pct" ? "%" : "");
  if (s.risk.sl > 0) {
    lines.push({ text: `Stop loss ${s.risk.sl}${pct("stopType")}`, mark: said("sl") ? undefined : "assumed" });
    if (!said("sl")) assumed.push(`A ${s.risk.sl}${pct("stopType")} stop loss: your words set none.`);
  } else if (said("sl")) lines.push({ text: "No stop loss" });
  else if (!((s.risk.trail ?? 0) > 0) && (s.entry.length || !words)) lines.push({ text: "Stop loss: your words set none, so there is none", mark: "asked" });
  if (s.risk.tgt > 0) lines.push({ text: `Target ${s.risk.tgt}${pct("tgtType")}` });
  if ((s.risk.trail ?? 0) > 0) lines.push({ text: `Trailing stop ${s.risk.trail}%` });
  return { lines, assumed: [...new Set(assumed)] };
}

export const NO_SESSION = { start: "", end: "", squareoff: "", maxTradesDay: 0, cooldown: 0, dailyLossPct: 0 };
// no target unless the person asks for one (R5O-010): "Stop loss 2%" must not come back as "2% stop or a 6% target"
// no stop either (owner, 26 Dec 2026: "Go with your picks"): a new idea had a 2% stop added that closed many of its trades; one is offered
// instead (Gaps' question, the rules card's button), and the person chooses
const DEFAULT_RISK: Risk = { capital: 500000, riskPct: 1, maxAlloc: 100, sl: 0, tgt: 0, brokerage: 20, slippage: 0.05 };

/** The sell rule a notebook starts with when its idea says when to buy but not when to sell: the entry condition
 * turning back ("Sell when EMA 20 drops below EMA 50"), or RSI back above 55 after an RSI dip. Empty when nothing
 * follows from the entry; the notebook then says plainly that no sell rule is set. */
export function defaultExit(s: Pick<Strategy, "entry">): Cond[] {
  const first = s.entry[0];
  if (!first) return [];
  if (first.r.t !== "num" && (first.op === "gt" || first.op === "xa")) return [{ l: { ...first.l }, op: "xb", r: { ...first.r } }];
  if (first.l.t === "rsi" && (first.op === "lt" || first.op === "xb")) return [{ l: { ...first.l }, op: "xa", r: { t: "num", v: 55 } }];
  return [];
}

/** Whether the idea itself says how every trade ends: a trailing stop or a time limit. "Buy at a 52-week high, with a 10% trailing stop" is a
 * whole idea; a sell rule added on top of it closed each trade after two days, so another idea was tested (31 Dec 2026). */
export const saysHowItEnds = (risk: Pick<Risk, "trail" | "maxBars">): boolean => (risk.trail ?? 0) > 0 || (risk.maxBars ?? 0) > 0;
/** How it ends, in words: "your 10% trailing stop", "after 20 candles". */
export const endWords = (risk: Pick<Risk, "trail" | "maxBars">): string => [(risk.trail ?? 0) > 0 ? `your ${risk.trail}% trailing stop` : "", (risk.maxBars ?? 0) > 0 ? `your limit of ${risk.maxBars} candle${risk.maxBars === 1 ? "" : "s"}` : ""].filter(Boolean).join(" or ");

/** A built strategy with the default sell rule filled in when the idea didn't give one, so what the question card
 * shows as the default is what runs. */
export function withDefaultExit<S extends Strategy>(s: S, mentioned: string[]): S {
  if (mentioned.includes("exit") || s.exit.length || (s.side ?? "long") !== "long" || saysHowItEnds(s.risk)) return s;
  return { ...s, exit: defaultExit(s) };
}

export function blankStrategy(name = "Untitled notebook"): Strategy {
  return { name, tf: "1d", text: "", entry: [], exit: [], entryJoin: "all", risk: { ...DEFAULT_RISK }, side: "long", shortEntry: [], shortExit: [],
    session: { ...NO_SESSION }, product: "auto", minScore: 0 };
}

/** Capital and brokerage that make sense in each currency, and for the kind of order: a delivery share or fund trade in India pays no
 *  brokerage at the brokers the defaults follow (the ₹20 flat an order is the intraday and F&O charge), and the chart replay and the
 *  depository charge already assume that, so a notebook on one starts at 0 where the untouched default was ₹20 an order that the replay
 *  did not charge (LIVE1A-010, LIVE1A-054). `on` is the instrument and the candle size when known. */
export function riskForCurrency(risk: Risk, currency?: string | null, on?: { market?: string | null; type?: string | null; tf?: string | null }): Risk {
  if (currency === "INR" || !currency) {
    const delivery = !!on && on.market === "IN" && (on.type === "EQ" || on.type === "ETF") && (on.tf ?? "1d") === "1d";
    return delivery && risk.brokerage === DEFAULT_RISK.brokerage ? { ...risk, brokerage: 0 } : risk;
  }
  const capital = risk.capital === DEFAULT_RISK.capital ? 10000 : risk.capital;
  const brokerage = risk.brokerage === DEFAULT_RISK.brokerage ? 0 : risk.brokerage;
  return { ...risk, capital, brokerage };
}

export const STARTERS = [
  { title: "Ride the trend", level: "Easiest", question: "Does buying when the price climbs above its 50-day average catch real trends?",
    why: "Buys when the price moves above its 50-day average; sells when it drops back below.",
    text: "Buy when price crosses above 50 SMA. Sell when price crosses below 50 SMA. Stop loss 4%, target 10%, risk 1% of capital." },
  { title: "Average crossover", level: "Easy", question: "Does the 20/50 moving-average crossover actually work?",
    why: "Buys when the short-term average overtakes the longer one, a classic sign momentum is turning up.",
    text: "Buy when 20 EMA crosses above 50 EMA. Sell when 20 EMA crosses below 50 EMA. Stop loss 2%, target 6%, risk 1% of capital." },
  { title: "Buy the dip", level: "Moderate", question: "Does buying sharp dips in an uptrend pay off?",
    why: "Buys after a sharp fall (low RSI) while the long-term trend is up, then sells on the bounce.",
    text: "Buy when RSI 14 is below 35 and price is above 200 SMA. Sell when RSI 14 is above 60. Stop loss 3%, risk 1% of capital." },
];

/* ---------- plain-English parser (no AI): SMA, EMA, RSI and price rules ---------- */
function normInd(w: string): RefType { w = w.trim(); return w === "ema" ? "ema" : w === "rsi" ? "rsi" : "sma"; }
/** "52-week low" / "52-week high" (also "52 wk", "52w", "one-year"): the lowest low / highest high of the previous 252 daily
 * candles, a trading year (R18-002: "buy when price touches its 52-week low" became "Price is below 0"). */
const WEEK52 = /\b(?:52|fifty[- ]?two)[- ]?(?:weeks?|wks?|w)\b[- ]*(low|high)s?\b|\b(?:one|1)[- ]?year[- ]*(low|high)s?\b/;
/** Indicators the simple converter doesn't read: a clause that names one is reported, never turned into a rule about the
 * price (DA-002). */
const UNREAD_INDICATOR = /\b(macd|bollinger|bands?|adx|stoch\w*|atr|vwap|volume|obv|cci|ichimoku|fibonacci|pivots?|donchian|keltner|momentum|williams|parabolic)\b/;
/** "Supertrend", "super trend (10,3)": the trailing line with its two settings, 10 and 3 when the words give none (Release 226: the page's own
 * example uses it and the converter called it unread). */
const SUPERTREND = /\bsuper ?trend\b(?: indicator| line)?(?: ?\(? ?(\d{1,3}) ?[,/ ] ?(\d{1,2}(?:\.\d+)?) ?\)?)?/;
const supertrendRef = (m: RegExpMatchArray): Ref => ({ t: "supertrend", p: m[1] ? +m[1] : 10, m: m[2] ? +m[2] : 3 });
/** "supertrend turns up", "flips to green", "is bearish": the price crossing the line (or, with "is", being on that side of it). */
const SUPERTREND_SIDE = new RegExp(SUPERTREND.source + "'?s? (turns?|flips?|goes|gets?|changes?|switch(?:es)?|becomes?|is|stays?) (?:to |back |now |over )*(up|upwards?|green|bullish|positive|down|downwards?|red|bearish|negative)\\b");
/** "in Stage 2", "enters stage two": the market's stage is that number. */
const IN_STAGE = /\b(?:in|into|enters?|at) (?:a |the )?stage ([1-4]|one|two|three|four)\b/;
const STAGE_NUMBER: Record<string, number> = { one: 1, two: 2, three: 3, four: 4 };
/** `pronoun`: whether "it" counts as the price (on the right of a rule it does; on the left it stands for the subject of the
 * clause before, which the caller carries). */
function parseRef(s: string, pronoun = true): Ref | null {
  let m;
  if ((m = s.match(WEEK52))) return { t: (m[1] ?? m[2]) === "low" ? "dc_lower" : "dc_upper", p: 252 };
  if ((m = s.match(SUPERTREND))) return supertrendRef(m);
  // "the lowest low of the last 20 days", "the 20-day high": the highest high / lowest low of the previous N candles
  if ((m = s.match(/\b(highest high|lowest low)\b[^0-9.;,]*(\d+)/)) || (m = s.match(/(\d+)\s*[- ]?\s*(?:day|period|bar|candle)s?\s*[- ]?(high|low)\b/))) {
    const word = /^\d/.test(m[1]) ? m[2] : m[1];
    const n = /^\d/.test(m[1]) ? +m[1] : +m[2];
    return { t: /low/.test(word) ? "dc_lower" : "dc_upper", p: n };
  }
  // "200 DMA": the 200-day simple average (57.1: it came back as "Price is above 200")
  if ((m = s.match(/(\d+)\s*[- ]?\s*(?:day|period|bar|candle)?s?\s*(ema|sma|dma|rsi|moving average|average|avg|ma\b)/))) return { t: normInd(m[2]), p: +m[1] };
  if ((m = s.match(/\b(ema|sma|dma|rsi|ma)\s*\(?\s*(\d+)/))) return { t: normInd(m[1]), p: +m[2] };
  if (/\brsi\b/.test(s)) return { t: "rsi", p: 14 };
  if (/\bstage\b/.test(s)) return { t: "stage", p: 150, m: 20 };
  if (pronoun ? /\b(price|close|ltp|it)\b/.test(s) : /\b(price|close|ltp)\b/.test(s)) return { t: "price" };
  return null;
}
/** "drops below", "goes back above", "rises above": a move across a level, which happens on one candle, as "crosses" does
 * (DA-002: "RSI drops below 30" came back as "RSI 14 is below 30", a level that holds on every candle it stays there). */
const MOVES = /^(?:drops?|falls?|dips?|slips?|sinks?|declines?|goes|go|moves?|rises?|climbs?|jumps?|breaks?|gets?|drifts?|pulls?|runs?)\b/;

/** Things people say about a trade that the simple converter has no rule for: each is named as it was written, never dropped with no word (31 Dec 2026: an idea's
 * days, hours and gains went missing and the page only said "check the rules it made"). A candle size it does know is left alone. */
const NO_RULE_FOR = [
  /\b(?:only )?(?:on |every |each )?(?:mon|tues|wednes|thurs|fri)days?\b(?:(?:,| and| or)+ (?:mon|tues|wednes|thurs|fri)days?\b)*/g,                     // the days of the week
  /\b(?:between|from) \d{1,2}(?::\d{2})? ?(?:[ap]m)? (?:and|to|till|until) \d{1,2}(?::\d{2})? ?(?:[ap]m\b)?/g,                                               // hours of the day
  /\b(?:square off|exit|sell|close|cover|buy|enter|before|after|by|at)[a-z ]{0,16} (?:\d{1,2}:\d{2}(?: ?[ap]m)?|\d{1,2} ?[ap]m)\b/g,
  /\b(?:(?:on|using|with) )?(?:(?!5 ?-?m|15 ?-?m|60 ?-?m)\d+ ?-?(?:minutes?|mins?)|(?!1 ?-?h)\d+ ?-?(?:hours?|hrs?|h)|weekly|monthly) (?:candles?|bars?|charts?|timeframe)\b/g,    // a candle size it hasn't
  /\b(?:(?:it )?(?:is |goes |rises |gains |falls |drops |moves )?(?:up|down|rises|gains|falls|drops|loses)(?: by)? \d+(?:\.\d+)? ?(?:%|per ?cent|points)(?! (?:trailing|stop|target))|\d+(?:\.\d+)? ?(?:%|per ?cent) (?:profit|gain|loss|up|down))(?: (?:in|within|over) (?:a |an |one |\d+ )?(?:day|week|month|year|session)s?)?/g,   // a move, not a level
  /\bhold(?:ing)?(?: it| them)?(?: for)?(?: at (?:least|most))? \d+ (?:weeks?|months?|years?)\b/g,
];

export function parseStrategyText(raw: string): { entry: Cond[]; exit: Cond[]; risk: Partial<Risk>; side: "long" | "short"; dropped: string[]; unread: string[] } {
  let t = " " + raw.toLowerCase().replace(/\s+/g, " ") + " ";
  const short = /\b(sell short|short sell|go short|short(?:ing)?\b(?! ?-?term))/.test(t);
  const out: { entry: Cond[]; exit: Cond[]; risk: Partial<Risk>; side: "long" | "short" } = { entry: [], exit: [], risk: {}, side: short ? "short" : "long" };
  const N = "(\\d+(?:\\.\\d+)?)";
  let m;
  if ((m = t.match(new RegExp("trailing(?: stop)?(?: loss)?(?: of| at| =|:)? ?" + N + " ?%"))) || (m = t.match(new RegExp(N + " ?% trailing")))) {
    out.risk.trail = +m[1];
    t = t.replace(m[0], " ");
  }
  if ((m = t.match(/(?:exit|close|sell|cover|square off)(?: the trade)? after (\d+) (?:days?|candles?|bars?|sessions?)/))) {
    out.risk.maxBars = +m[1];
    t = t.replace(m[0], " ");
  } else {
    // "sell when RSI is above 55 or after 15 bars": a time exit in a sell sentence (R11C-004: the 15 was dropped)
    const sentence = t.split(/[.;\n]/).find((x) => /\b(sell|exit|close|cover|square off)\b/.test(x) && /\b(?:or )?after \d+ (?:days?|candles?|bars?|sessions?)\b/.test(x));
    const at = sentence?.match(/\b(?:or )?after (\d+) (?:days?|candles?|bars?|sessions?)\b/);
    if (at) { out.risk.maxBars = +at[1]; t = t.replace(at[0], " "); }
  }
  // "hold for 10 days": the same way out, said the other way round
  if (out.risk.maxBars == null && (m = t.match(/\bhold(?:ing)?(?: it| them)?(?: for)? (\d+) (?:days?|candles?|bars?|sessions?)\b/))) { out.risk.maxBars = +m[1]; t = t.replace(m[0], " "); }
  // "no stop loss" is a stop of 0, said, so it is never asked again (R11C-005)
  if ((m = t.match(/\b(?:no|without(?: an?| any)?|don'?t use(?: an?)?|not? use(?: an?)?)\s+(?:stop[ -]?loss(?:es)?|stops?|sl)\b/))) {
    out.risk.sl = 0;
    t = t.replace(m[0], " ");
  }
  if ((m = t.match(/\b(?:no|without(?: an?| any)?)\s+(?:target|take[ -]?profit|profit target)s?\b/))) {
    out.risk.tgt = 0;
    t = t.replace(m[0], " ");
  }
  // "stop loss 5%" or "5% stop loss", either way round
  const STOP = "(?:stop[ -]?loss|\\bsl\\b|\\bstop\\b)", TARGET = "(?:target|take[ -]?profit|\\btp\\b)";
  if ((m = t.match(new RegExp(STOP + "(?: of| at| =|:)? ?" + N + " ?%"))) || (m = t.match(new RegExp(N + " ?% ?" + STOP)))) out.risk.sl = +m[1];
  if ((m = t.match(new RegExp(TARGET + "(?: of| at| =|:)? ?" + N + " ?%"))) || (m = t.match(new RegExp(N + " ?% ?" + TARGET)))) out.risk.tgt = +m[1];
  if ((m = t.match(new RegExp("\\brisk(?:ing)?(?: of| =|:)? ?" + N + " ?%")))) out.risk.riskPct = +m[1];
  if ((m = t.match(/(?:capital|₹|\$|\brs\.?|\binr|\busd)(?: of| =|:)? ?(\d[\d,]*(?:\.\d+)?) ?(lakhs?|lacs?|crores?|cr|k)?\b/))) {
    let v = +m[1].replace(/,/g, "");
    const u = m[2] || "";
    if (u === "k") v *= 1e3; else if (u.startsWith("la")) v *= 1e5; else if (u.startsWith("cr")) v *= 1e7;
    if (v > 0) out.risk.capital = v;
  }
  t = t.replace(new RegExp(`(?:with |and |, )?(?:an? )?${N} ?% ?(?:${STOP}|${TARGET})`, "g"), " ");
  t = t.replace(/(?:with |and |, )?(?:an? )?(?:stop[ -]?loss|\bsl\b|\bstop\b|target|take[ -]?profit|\btp\b|\brisk(?:ing)?|capital)[^.;,]*?\d[\d,.]*\s*%?(?:\s*(?:lakhs?|lacs?|crores?|cr|k)\b)?(?: of (?:my |the )?capital)?/g, " ");
  const clauses = t.split(/\.(?!\d)|[;\n]| then |,(?= ?(?:and )?(?:sell|exit|close|square|cover|buy|enter|go long)\b)| and (?=(?:sell|exit|close|square off|cover|buy|enter|go long)\b)/);
  const opRe = /((?:touch(?:es|ed|ing)?|hit(?:s|ting)?|reach(?:es|ed|ing)?)(?= (?:its |the |a |an |new |their )*(?:52|fifty[- ]?two|one|1)[- ]?(?:weeks?|wks?|w|year)\b)|(?:drops?|falls?|dips?|slips?|sinks?|declines?|goes|go|moves?|rises?|climbs?|jumps?|breaks?|gets?|drifts?|pulls?|runs?)(?: (?:back|down|up))? (?:above|over|below|under)\b|cross(?:es|ing)? (?:back )?(?:above|over)\b|crossover\b|cross(?:es|ing)? (?:back )?(?:below|under)\b|crossunder\b|\babove\b|greater than|more than|\bover\b|>|\bbelow\b|less than|\bunder\b|<|\bis\b(?! (?:now |just |not |no longer |back |still )?(?:above|below|over|under|greater|less|more|crossing|touch|hit|reach|the (?:above|below)))|\bequals?\b|=)/;
  let side: "entry" | "exit" = "entry";
  let lastRef: Ref | null = null;
  let lastCross: Cond | null = null;
  let lastRight: Ref | null = null;   // what "it" on the right of a clause stands for: the line the last rule compared against
  const unread: string[] = [];         // clauses the converter could not turn into a rule: said, never guessed at (DA-002)
  // "close" as a way out ("close the trade"), never the price closing ("the price closes above the SMA", R11C-004: that
  // buy rule became a sell rule); the first of the two kinds of word in a clause decides which it is
  const EXIT = /\b(sell|exit|close\b(?! (?:is |was )?(?:above|below|over|under))|square off|book profit)/;
  const first = (cl: string, a: RegExp, b: RegExp): "a" | "b" | null => {
    const i = cl.search(a), j = cl.search(b);
    return i < 0 && j < 0 ? null : j < 0 || (i >= 0 && i <= j) ? "a" : "b";
  };
  for (const cl of clauses) {
    if (short) {
      // a short opens with a sell and closes with a buy
      const w = first(cl, /\b(cover|buy back|buy to cover|exit|close\b(?! (?:is |was )?(?:above|below|over|under))|square off|book profit)/, /\b(short|sell|enter)/);
      if (w === "a") side = "exit";
      else if (w === "b") side = "entry";
    } else {
      const w = first(cl, EXIT, /\b(buy|enter|go long)/);
      if (w === "a") side = "exit";
      else if (w === "b") side = "entry";
    }
    for (const p of cl.split(/ and | & /)) {
      const turn = p.match(SUPERTREND_SIDE);
      if (turn) {
        const up = /^(up|green|bull|pos)/.test(turn[4]), state = /^(is|stays?)$/.test(turn[3]);
        const c: Cond = { l: { t: "price" }, op: state ? (up ? "gt" : "lt") : up ? "xa" : "xb", r: supertrendRef(turn) };
        out[side].push(c);
        lastRef = c.l; lastRight = c.r;
        if (!state) lastCross = c;
        continue;
      }
      const stage = p.match(IN_STAGE);
      if (stage) { out[side].push({ l: { t: "stage", p: 150, m: 20 }, op: "eq", r: { t: "num", v: STAGE_NUMBER[stage[1]] ?? +stage[1] } }); continue; }
      const om = p.match(opRe);
      if (!om || om.index == null) {
        // no comparison to read, but a condition it names that the converter doesn't know ("in Stage 2", "with volume confirmation")
        if (UNREAD_INDICATOR.test(p) || SUPERTREND.test(p) || /\bin stage\b|\bstage (?:one|two|three|four|\d)\b/.test(p)) unread.push(p.trim().slice(0, 80));
        continue;
      }
      const leftText = p.slice(0, om.index);
      // an indicator the converter doesn't read is the clause's subject: the clause is reported, not made about the price
      if (UNREAD_INDICATOR.test(p)) { unread.push(p.trim().slice(0, 80)); continue; }
      let L = parseRef(leftText, false);
      // "sell when it goes back above 55": "it" is the subject of the clause before (RSI 14), not the price (DA-002)
      if (!L && lastRef && !/[a-z]{3,}/.test(leftText.replace(/\b(sell|exit|close|buy|when|if|and|then|it|is|goes|go|moves?|once|price)\b/g, ""))) L = lastRef;
      if (!L && /\b(buy|sell|exit|close|when|if)\b/.test(leftText)) L = { t: "price" };
      if (!L) { if (/[a-z]{3,}/.test(p.replace(/\b(sell|exit|close|buy|when|if|and|then|it|is)\b/g, ""))) unread.push(p.trim().slice(0, 80)); continue; }
      lastRef = L;
      const right = p.slice(om.index + om[0].length);
      // "sell when it is up 10%": a move, not a price of 10
      if (/^(is|equals?|=)$/.test(om[0]) && /^\s*(?:up|down)\b/.test(right)) { unread.push(p.trim().slice(0, 80)); continue; }
      const w = om[0];
      const crossing = /cross/.test(w) || MOVES.test(w);
      // "sell when it crosses below it": a right-hand side that is only the word "it" is the line the last rule used
      const itOnly = /^\s*it\s*$/.test(right);
      let R = parseRef(right);
      if (crossing && lastCross && !/\d/.test(right) && (!R || itOnly)) {
        // "sell when it crosses back below": the same two lines as the last crossing, the other way
        L = lastCross.l; R = lastCross.r;
      } else if (itOnly && lastRight && !/cross/.test(w)) {
        R = lastRight;
      } else if (crossing && !lastCross && lastRight && /^\s*(?:it)?\s*$/.test(right)) {
        // "price is above the Supertrend, sell when it crosses back below": the line the last rule compared against
        R = lastRight;
      }
      if (!R) {
        const nm = right.match(/-?\d+(?:\.\d+)?/);
        if (!nm) { unread.push(p.trim().slice(0, 80)); continue; }
        R = { t: "num", v: +nm[0] };
      }
      // "touches its 52-week low": the candle's low reaches the level (its high, for a high)
      const reaches = /^(touch|hit|reach)/.test(w);
      if (reaches && R.t !== "dc_lower" && R.t !== "dc_upper") continue;
      if (reaches && L.t === "price") L = { t: R.t === "dc_lower" ? "low" : "high" };
      const op: Op = /^(is|equals?|=)$/.test(w) ? "eq" : reaches ? (R.t === "dc_lower" ? "lt" : "gt") : crossing ? (/under|below/.test(w) ? "xb" : "xa") : /above|greater|more|over|>/.test(w) ? "gt" : "lt";
      out[side].push({ l: L, op, r: R });
      if (R.t !== "num") lastRight = R;
      if (op === "xa" || op === "xb") lastCross = { l: L, op, r: R };
    }
  }
  // what was said and has no rule, unless the clause it stands in is named already
  for (const re of NO_RULE_FOR) for (const x of t.matchAll(re)) { const part = x[0].trim(); if (!unread.some((u) => u.includes(part) || part.includes(u))) unread.push(part); }
  // a way out that became nothing ("sell when I feel like it"): the clause, whole
  if (!out.exit.length) for (const cl of clauses) {
    const c = cl.trim().replace(/^and /, "");
    if (/^(?:sell|exit|cover|buy back|square off|book profit)\b(?! short)/.test(c) && /^\S+(?: \S+)? (?:when|if|once|at|on|as)\b.*[a-z]{3,}/.test(c) && !/^(?:sell|exit)\b.*\bbuy\b/.test(c) && !(short && /^sell\b/.test(c))
      && !unread.some((u) => u.includes(c.slice(0, 80)) || c.includes(u))) unread.push(c.slice(0, 80));
  }
  const entry = meaningful(out.entry), exit = meaningful(out.exit);
  return { ...out, entry: entry.kept, exit: exit.kept, dropped: [...entry.dropped, ...exit.dropped], unread: [...new Set(unread)] };
}

/* ---------- checks on built rules (R11C-004) ---------- */
const PRICE_SCALE = new Set<RefType>(["price", "open", "high", "low", "prev_close", "day_open", "day_high", "day_low", "sma", "ema", "vwap",
  "bb_upper", "bb_mid", "bb_lower", "supertrend", "dc_upper", "dc_lower"]);
const SCALE_100 = new Set<RefType>(["rsi", "stoch_k", "adx"]);
const sameRef = (a: Ref, b: Ref) => JSON.stringify(Object.entries(a).filter(([, v]) => v != null).sort()) === JSON.stringify(Object.entries(b).filter(([, v]) => v != null).sort());

const noK = (r: Ref) => { const { k: _k, ...rest } = r; return rest as Ref; };
/** "Price is above 1.05 × Price": the engine compares the two on the same candle, so the rule is never true (or always
 * true). It does not mean a gain on the entry price; a profit target or stop does (R29C-006). Null for any other rule. */
export function selfMultipleNote(c: Cond): string | null {
  const [a, b] = [c.l, c.r];
  if (a.t === "num" || b.t === "num" || !sameRef(noK(a), noK(b)) || (a.k ?? 1) === (b.k ?? 1)) return null;
  const say = `${refName(c.l)} ${opSay(c.op)} ${refName(c.r)}`;
  const k = (b.k ?? 1) / (a.k ?? 1);
  const up = c.op === "gt" || c.op === "xa";
  const hint = up && k > 1 ? `a profit target of ${+((k - 1) * 100).toFixed(2)}% over your entry price`
    : !up && k < 1 ? `a stop loss of ${+((1 - k) * 100).toFixed(2)}% under your entry price` : "a stop loss or a profit target";
  return `"${say}" compares the price with itself on the same candle, so it isn't a gain on your entry price and can't work as a rule. Use ${hint} in the risk settings instead.`;
}

/** Rules that can't mean anything, left out with a word for each: a price against 0 or less ("Price crosses below 0"),
 * a 0-100 value against a number outside 0-100, a 0-100 value against a price, a value against itself. */
export function meaningful(conds: Cond[]): { kept: Cond[]; dropped: string[] } {
  const kept: Cond[] = [], dropped: string[] = [];
  for (const c of conds) {
    const say = `${refName(c.l)} ${opSay(c.op)} ${refName(c.r)}`;
    const pairs: [Ref, Ref][] = [[c.l, c.r], [c.r, c.l]];
    const bad = sameRef(c.l, c.r) || selfMultipleNote(c) != null
      || pairs.some(([a, b]) => PRICE_SCALE.has(a.t) && b.t === "num" && (b.v == null || b.v <= 0))
      || pairs.some(([a, b]) => SCALE_100.has(a.t) && b.t === "num" && b.v != null && (b.v < 0 || b.v > 100))
      || pairs.some(([a, b]) => SCALE_100.has(a.t) && PRICE_SCALE.has(b.t));
    if (bad) dropped.push(say); else kept.push(c);
  }
  return { kept, dropped };
}

/** The numbers in a strategy's rules, risk and session, in every form a sentence may give them. */
function numbersIn(s: Strategy): number[] {
  const out: number[] = [];
  const ref = (r: Ref) => { for (const v of [r.p, r.m, r.v, r.ago, r.k]) if (v != null) out.push(+v); if (r.tf) out.push(+r.tf.replace(/\D/g, "")); };
  for (const c of [...s.entry, ...s.exit, ...(s.shortEntry ?? []), ...(s.shortExit ?? [])]) { ref(c.l); ref(c.r); if (c.w != null) out.push(c.w); }
  // the money settings a sentence can give (a capital in lakh or k too); brokerage and slippage are the app's own
  const r = s.risk as unknown as Record<string, unknown>;
  for (const k of ["sl", "tgt", "trail", "maxBars", "riskPct", "capital", "perTrade", "leverage", "maxAlloc"]) {
    const v = r[k];
    if (typeof v === "number") out.push(v, v / 1e3, v / 1e5, v / 1e7);
  }
  for (const v of Object.values(s.session ?? {})) {
    if (typeof v === "number") out.push(v);
    else if (typeof v === "string" && /^\d{1,2}:\d{2}$/.test(v)) out.push(...v.split(":").map(Number));
  }
  if (s.minScore) out.push(s.minScore);
  out.push(...({ "5m": [5], "15m": [15], "1h": [1, 60], "1d": [1] } as Record<string, number[]>)[s.tf] ?? []);
  return out;
}

/** The numbers a sentence gives that the built rules don't hold (R11C-004: "RSI 14 is above 55" lost its 55 and became
 * "Price is above RSI 14", with nothing said). Numbers in the instrument's own name ("NIFTY 50"), in a candle size ("15
 * minute candles") or a time ("9:30") don't count. */
export function unplacedNumbers(text: string, s: Strategy, names: (string | null | undefined)[] = []): number[] {
  let t = ` ${text.toLowerCase()} `;
  for (const n of names) if (n) t = t.split(n.toLowerCase()).join(" ");
  t = t.replace(/\b(nifty|sensex|bank ?nifty|s&p|nasdaq|dow)\s*\d+/g, " ")
    .replace(/\d+\s*[- ]?\s*(?:min(?:ute)?s?|m|hours?|hr|h|day)\s+(?:candles?|bars?|charts?|timeframe)/g, " ")
    .replace(/\b\d{1,2}:\d{2}\b/g, " ").replace(/\b(?:1|one)[- ]?(?:hour|day)\b/g, " ");
  // "3:15pm" or "3pm", when the strategy holds that time (the square-off, the entry window): a time the rules used is not a
  // number that went missing (DA-007: "The number 3 in your words isn't in the rules" from the 3:15pm square-off)
  const times = new Set(Object.values(s.session ?? {}).filter((v): v is string => typeof v === "string" && /^\d{1,2}:\d{2}$/.test(v)).map((v) => v.replace(/^0/, "")));
  t = t.replace(/\b(\d{1,2})(?::(\d{2}))?\s*([ap])\.?m\b\.?/g, (all, h: string, mi: string | undefined, ap: string) => {
    const hh = (+h % 12) + (ap === "p" ? 12 : 0);
    return times.has(`${hh}:${mi ?? "00"}`) ? " " : all;
  });
  const have = numbersIn(s);
  const seen = new Set<number>();
  for (const m of t.matchAll(/\d+(?:,\d{3})*(?:\.\d+)?/g)) {
    const v = +m[0].replace(/,/g, "");
    if (!Number.isFinite(v) || seen.has(v)) continue;
    if (!have.some((h) => Math.abs(h - v) < 1e-9 * Math.max(1, Math.abs(v)))) seen.add(v);
  }
  return [...seen];
}

/** The words an exported strategy carries: the reader's own while every number they give is one the rules hold, else the rules as they stand now, in words ("Buy when RSI 14
 * is below 40"). The file said "RSI 14 is below 35" over a rule of 40. `names`: what the notebook tests on, whose own numbers don't count. */
export function wordsNow(s: Strategy, names: (string | null | undefined)[] = []): string {
  const words = s.text ?? "";
  return !words.trim() || !unplacedNumbers(words, s, names).length ? words : `${ruleLines(s, ["sl"]).join(". ")}.`;
}

/** What a sentence itself says about the questions the notebook asks ("Stop loss 3%", "No stop loss", "daily candles", a
 * sell rule): a question it answered is never asked, and a default never overwrites it (R11C-005). */
export function statedIn(text: string | undefined | null): string[] {
  if (!text?.trim()) return [];
  const p = parseStrategyText(text);
  const out = Object.keys(p.risk);
  if (p.exit.length) out.push("exit");
  if (detectTf(text)) out.push("tf");
  return out;
}

/** What a notebook keeps about its idea, as far as its stop goes (Gaps.tsx's GapInfo). */
type StopGaps = { mentioned: string[]; answered?: Record<string, string> };

/** Whether the stop is StratLab's own default: the idea set none and the person never chose one. The one test of it, as the server's
 * (research.py assumed_stop_note) for the verdict: every page that shows a stop as a rule asks here first. */
export function stopIsDefault(s: Pick<Strategy, "risk" | "text">, gaps: StopGaps | null | undefined): boolean {
  return !!gaps && s.risk.sl > 0 && !gaps.mentioned.includes("sl") && !gaps.answered?.sl && !statedIn(s.text).includes("sl");
}

/** The stop offered to an idea that sets none, for its candles: never applied unless the person picks it. */
export const suggestedStop = (tf: Strategy["tf"]): number => (tf === "1d" ? 2 : 1);

/** Whether an idea has no stop and nobody has chosen that: its words set none, no question about it was answered, and no trailing stop stands in. */
export function stopUnset(s: Pick<Strategy, "risk" | "text">, gaps: StopGaps | null | undefined): boolean {
  return !!gaps && !(s.risk.sl > 0) && !((s.risk.trail ?? 0) > 0) && !gaps.mentioned.includes("sl") && !gaps.answered?.sl && !statedIn(s.text).includes("sl");
}

/** What is said beside a stop StratLab added (a notebook made before 26 Dec 2026). */
export const addedStop = (risk: Pick<Risk, "sl" | "stopType">) => `StratLab added the ${stopWords(risk.sl, risk.stopType)}: your idea didn't set one. It can close many of the trades.`;

/** The person set, changed or removed the stop: from then on it is theirs. The answer to keep with the notebook, or null when nothing changed. */
export function stopChosen<G extends StopGaps>(before: Pick<Strategy, "risk" | "text">, after: Pick<Strategy, "risk" | "text">, gaps: G | null): G | null {
  if (!gaps || !(stopIsDefault(before, gaps) || stopUnset(before, gaps))) return null;
  const a = before.risk, b = after.risk;
  if (a.sl === b.sl && (a.stopType ?? "pct") === (b.stopType ?? "pct")) return null;
  return { ...gaps, answered: { ...gaps.answered, sl: b.sl > 0 ? stopWords(b.sl, b.stopType) : "No stop loss" } };
}

/** What is known about the idea after its rules are rebuilt from new words. The stop always comes from the new words (rebuiltRisk), so
 * whether it was set is the new words' answer alone: an earlier "3% stop" says nothing about the default that replaced it. */
export function rebuiltGaps<G extends StopGaps>(old: G | null, now: G): G {
  if (!old) return now;
  const { sl: _, ...answered } = old.answered ?? {};
  return { ...old, ...now, mentioned: [...new Set([...old.mentioned.filter((k) => k !== "sl"), ...now.mentioned])], answered };
}

/** The most rules one list (entry, exit, short entry, short exit) may hold: the server refuses a 13th. */
export const MAX_RULES = 12;

/** The parts of the money side that are the rules' own (the stop, the target, the trail, the time limit): rebuilding the
 * rules from words always takes them from the new words. */
const RULE_RISK = ["sl", "tgt", "stopType", "tgtType", "trail", "maxBars"] as const;
/** The parts that are the account's (capital, sizing, risk per trade, costs): kept unless the new words state them. */
const ACCOUNT_RISK = ["capital", "riskPct", "maxAlloc", "sizing", "perTrade", "leverage", "brokerage", "slippage"] as const;

/** The money side after rules are rebuilt from words ("Edit in words", "Describe the idea again"): the stop, target,
 * trail and time limit come from the new words; capital, sizing, risk per trade and costs stay as they were unless the
 * words state them (`mentioned`, the keys the words gave). `keepCapital` keeps the capital even when the words give one
 * (the rule editor says "the market and your capital stay"). */
export function rebuiltRisk(old: Risk, built: Partial<Risk>, mentioned: string[], keepCapital = false): Risk {
  const out = { ...old } as Record<string, unknown>;
  const b = built as Record<string, unknown>;
  for (const k of RULE_RISK) out[k] = b[k];
  for (const k of ACCOUNT_RISK) {
    if (keepCapital && k === "capital") continue;
    if (mentioned.includes(k) && b[k] !== undefined) out[k] = b[k];
  }
  return out as unknown as Risk;
}

/** The stop's unit changed: a number that can't mean anything in the new unit is cleared, and said. A percent stop
 * must be under 100% (the server refuses 100 or more), so a 150-point stop switched to % is cleared, not kept as 150%;
 * a swing stop counts whole candles. */
export function switchStopUnit(risk: Risk, to: NonNullable<Risk["stopType"]>): { risk: Partial<Risk>; note: string | null } {
  const from = risk.stopType ?? "pct";
  if (from === to) return { risk: {}, note: null };
  const was = stopWords(risk.sl, from);
  if (to === "pct" && risk.sl >= 100)
    return { risk: { stopType: to, sl: 0 }, note: `A percent stop has to be under 100%, so the ${was} was cleared. Set the stop in percent.` };
  if (to === "swing" && !Number.isInteger(risk.sl))
    return { risk: { stopType: to, sl: Math.max(1, Math.round(risk.sl)) }, note: `A swing stop counts whole candles, so the ${was} became ${Math.max(1, Math.round(risk.sl))} candles.` };
  return { risk: { stopType: to }, note: null };
}

/** A stop as words, in its own unit: "2%", "150 points", "1.5 × ATR", "the 5-candle swing". */
export function stopWords(v: number, unit: Risk["stopType"]): string {
  if (!v) return "no stop";
  if (unit === "points") return `${v}-point stop`;
  if (unit === "atr") return `${v} × ATR stop`;
  if (unit === "swing") return `${v}-candle swing stop`;
  return `${v}% stop`;
}

/** Whether a notebook's name is one it was given rather than one the person typed: none, "Untitled notebook", or the
 * strategy's own name (numbered "… 2" or "… (copy)" as a new notebook or a copy gets it). Only such a name may follow
 * the strategy's (R11C-001: every rule edit put "TCS SMA Crossover" back over the person's own name). */
export function isAutoNotebookName(name: string | null | undefined, strategyName: string | null | undefined): boolean {
  const n = (name ?? "").trim(), s = (strategyName ?? "").trim();
  if (!n || n === "Untitled notebook") return true;
  if (!s) return false;
  return n === s || n === `${s} (copy)` || (n.startsWith(`${s} `) && /^\d+$/.test(n.slice(s.length + 1)));
}

export function detectTf(t: string): Tf | null {
  t = t.toLowerCase();
  if (/\b5\s*-?\s*min/.test(t)) return "5m";
  if (/\b15\s*-?\s*min/.test(t)) return "15m";
  if (/\b(1\s*-?\s*hour|hourly|60\s*-?\s*min|1h)\b/.test(t)) return "1h";
  if (/\b(daily|1\s*-?\s*day|day candles?|1d)\b/.test(t)) return "1d";
  return null;
}

export function detectInstrument(t: string): string | null {
  t = t.toLowerCase();
  if (/bank\s*nifty|nifty\s*bank/.test(t)) return "NIFTY BANK";
  if (/\bnifty(\s*50)?\b/.test(t)) return "NIFTY 50";
  if (/\bbitcoin|\bbtc\b/.test(t)) return "BTC-USD";
  if (/\bethereum|\beth\b/.test(t)) return "ETH-USD";
  if (/\bsolana|\bsol\b/.test(t)) return "SOL-USD";
  const m = t.match(/\b(?:buy|sell|trade)\s+([a-z&]{2,20}(?:\s+[a-z&]{2,20})?)\s+(?:when|if|on|at|once|after|whenever)\b/);
  const stop = ["when", "if", "the", "at", "on", "it", "and", "only", "above", "below", "once", "after", "whenever", "stock", "shares"];
  if (m && !stop.includes(m[1].split(" ")[0])) return m[1].toUpperCase();
  return null;
}

/** A question for the notebook title, from the idea text. */
export function questionFrom(text: string, instrument?: string | null): string {
  const clean = text.trim().replace(/\s+/g, " ").replace(/[.!]+$/, "");
  const first = clean.split(/(?<=[.!?])\s/)[0];
  // at a word boundary, never mid-word (R34-009); at a clause break (; or ,) when one falls in the back half, so it doesn't stop
  // mid-clause ("…volume; set…", round 39). The notebook page shows the whole idea on hover.
  const head = first.slice(0, 107);
  const clause = Math.max(head.lastIndexOf(";"), head.lastIndexOf(","));
  const short = first.length > 110
    ? (clause >= 50 ? head.slice(0, clause) : head.replace(/\s+\S*$/, "")).replace(/[\s,;:"'(-]+$/, "") + "…"
    : first;
  const lead = short;                 // in the person's own words and casing (R6O-010: "R test" came back as "r test")
  const named = !instrument || lead.toLowerCase().includes(instrument.toLowerCase().split(/[\s/-]/)[0]);
  return `Does "${lead}" work${named ? "" : ` on ${instrument}`}?`;
}

const OP_SHORT: Record<Op, string> = { xa: "over", xb: "under", gt: "above", lt: "below", eq: "is" };

/** A short notebook name from its first buy rule: "EMA 20 over EMA 50 · NIFTY 50". */
export function nameFor(s: Strategy, instrument?: string | null): string {
  const c = s.entry[0];
  const rule = c ? `${refName(c.l)} ${OP_SHORT[c.op]} ${refName(c.r)}` : "New idea";
  return (instrument ? `${rule} · ${instrument}` : rule).slice(0, 80);
}

/** What a notebook tests on, as its name says it: the group's name, or the instrument's symbol. */
export const testsOn = (nb: { group?: { name?: string; members?: unknown[] } | null; instrument?: unknown }): string | null => {
  if (nb.group?.members?.length) return nb.group.name ?? null;
  const i = nb.instrument as { symbol?: string } | null | undefined;
  return i?.symbol ?? null;
};
const ruleNumbers = (s: Strategy) => new Set(allConds(s).flatMap((c) => [c.l, c.r]).flatMap((r) => [r.p, r.m, r.v]).filter((v): v is number => v != null));
const setIn = (text: string, word: string) => ` ${text.toLowerCase().replace(/[^a-z0-9&.-]+/g, " ")} `.includes(` ${word.toLowerCase().replace(/[^a-z0-9&.-]+/g, " ").trim()} `);

type Named = { name: string; question?: string | null; strategy: Strategy; group?: { name?: string; members?: unknown[] } | null; instrument?: unknown };

/** Whether a line about a notebook ("RSI 14 under 30 · RELIANCE") still holds after its rules or its market changed: false once it names a
 * stock or group the notebook no longer tests on, or a number its rules held and no longer hold. */
function stillTrue(line: string, was: Named, now: Named): boolean {
  const from = testsOn(was), to = testsOn(now);
  if (from && from !== to && setIn(line, from)) return false;
  const words = from ? line.toLowerCase().split(from.toLowerCase()).join(" ") : line;
  const old = ruleNumbers(was.strategy), kept = ruleNumbers(now.strategy);
  return ![...words.matchAll(/\d+(?:\.\d+)?/g)].map((m) => +m[0]).some((n) => old.has(n) && !kept.has(n));
}

/** The name and the question a notebook was given, kept true to its rules and its market (Release 226: a test of RSI 35 on the NIFTY 50 stocks
 * was still called "RSI 14 under 30 · RELIANCE", on its public link too). Only a name or a question the notebook was given follows; one the
 * person typed never changes. Returns what to change, empty when nothing does. */
export function followNames(was: Named, now: Named): { name?: string; strategyName?: string; question?: string } {
  const out: { name?: string; strategyName?: string; question?: string } = {};
  const base = (was.strategy.name ?? "").trim(), on = testsOn(now);
  if (base && base !== "Untitled notebook" && was.name.trim().startsWith(base) && isAutoNotebookName(was.name, base)) {
    const made = nameFor(was.strategy, testsOn(was));
    const next = nameFor(now.strategy, on);
    if (next !== made && (base === made || !stillTrue(base, was, now))) {
      const tail = was.name.trim().slice(base.length);           // " 2" or " (copy)" stays
      out.strategyName = next;
      out.name = next.slice(0, 80 - tail.length) + tail;
    }
  }
  const q = (was.question ?? "").trim(), text = was.strategy.text ?? "";
  const inRules = (n: Named) => questionFrom(ruleLines(n.strategy, ["sl"])[0] ?? text, testsOn(n));
  if (q && text && (q === questionFrom(text, testsOn(was)) || q === questionFrom(text) || q === inRules(was))) {
    const words = now.strategy.text ?? "";
    if (words.trim() && words !== text) out.question = questionFrom(words, on);
    else if (!stillTrue(q, was, now)) out.question = inRules(now);
    if (out.question === q) delete out.question;
  }
  return out;
}

/** The notebook's name as one of its runs shows it: a name the notebook was given follows its rules, so an older run keeps the one it ran with
 * (stored with its rules); a name the person typed is every run's. The server's twin is research.run_name. */
export function runName(nb: { name: string; strategy: Strategy }, e: { strategy: Strategy }): string {
  const own = (nb.strategy.name ?? "").trim();
  return own && own !== "Untitled notebook" && isAutoNotebookName(nb.name, own) ? (e.strategy.name ?? "").trim() || nb.name : nb.name;
}

/** Does the sentence say when to trade (a buy or short word and a condition word)? If it does, a build that finds no
 * rule is the builder's fault, not the wording's. */
export function looksLikeRule(idea: string): boolean {
  const t = idea.toLowerCase();
  return /\b(buy|short|sell|enter|go long|long)\b/.test(t)
    && /\b(when|if|once|crosses?|crossing|above|below|over|under|rsi|ema|sma|macd|average|breaks?|breakout|falls?|rises?|drops?|supertrend|stage|bollinger|high|low)\b|[<>]/.test(t);
}

/** The words for a build that found no entry rule: ours when the sentence plainly holds one, else what to add. */
export function noRuleNote(idea: string, notes: string[] = []): { note: string; system: boolean } {
  if (looksLikeRule(idea)) {
    return { system: true, note: "That one is on our side: the builder couldn't turn your sentence into rules just now, and your wording looks fine. Try again, start from a classic idea, or build the rules by hand." };
  }
  // a builder's note that only says there is no entry rule repeats the line before it (DA-009: "We couldn't find an entry rule. No entry rule was found.")
  // (the model's own "No actionable strategy provided." says it again too, LIVE1A-056)
  const extra = notes.filter((n) => !/\b(?:no|not|couldn.t|could not|can.?t|unable)\b[^.]*\b(?:entry|rules?|buy)\b/i.test(n) && !/\bactionable\b|\bno (?:strategy|trading idea|idea|signal)\b[^.]*\b(?:provided|given|found)\b/i.test(n));
  return { system: false, note: "We couldn't find an entry rule. Say when to buy (or to short), e.g. \"Buy when the price is above the 50-day average\"." + (extra.length ? " " + extra.join(" ") : "") };
}

/** The parts of an idea the simple converter left out, by name, in one line the notebook can keep (300 characters). */
export function unreadLine(parts: string[]): string {
  let n = parts.length;
  const say = () => { const left = parts.length - n; return `Left out, because the simple converter can't read it: "${parts.slice(0, n).join('", "')}"${left ? ` and ${left} more` : ""}. Add it to the rules by hand if it matters.`; };
  while (n > 1 && say().length > 280) n -= 1;
  return parts.length ? say() : "";
}

/** What the person should see about rules that didn't come out as written: a rule left out, a number from the sentence
 * that isn't in the rules (R11C-004). Empty when every number found its place. */
export function ruleWarnings(idea: string, s: Strategy, dropped: string[], names: (string | null | undefined)[] = []): string[] {
  // at most nine rules left out and one line of numbers: the notebook keeps ten warnings of 300 characters
  const out = dropped.slice(0, 9).map((d) => `"${d.slice(0, 200)}" was left out: it can't mean anything as a rule.`);
  const lost = unplacedNumbers(idea, s, names);
  if (lost.length) {
    const list = lost.slice(0, 12).map((n) => n.toLocaleString("en-IN")).join(", ") + (lost.length > 12 ? " and more" : "");
    out.push(`${lost.length === 1 ? "The number" : "The numbers"} ${list} in your words ${lost.length === 1 ? "isn't" : "aren't"} in the rules below. Check the rules before you run it.`);
  }
  return out;
}

/** Sizing by risk needs a stop to measure the risk from: with no stop loss and no trailing stop the engine ignores the risk
 * share and puts in the most one trade may hold ("Max capital per trade (%)", maxAlloc). */
export const sizedWithoutStop = (r: Pick<Risk, "sl" | "trail" | "sizing">) => (r.sizing ?? "risk") === "risk" && !(r.sl > 0) && !((r.trail ?? 0) > 0);
export const NO_STOP_SIZE_NOTE = "There is no stop loss, so there is nothing to measure risk from. Position size comes from \"Max capital per trade (%)\" under More settings instead, and the risk per trade does not apply.";

/** What a library strategy needs that the plan doesn't have, said on its card before "Copy and re-test" (DP1-008: a copy of
 * "Supertrend flip, 20 US large caps" on Free was a notebook that couldn't run). Null when the plan runs it as it is. */
export function copyNeeds(s: Strategy, groupSize: number, plan: { allIndicators: boolean; groupCap: number | null | undefined; basicCap: number; proCap: number }): string | null {
  const parts: string[] = [];
  let needs: "Basic" | "Pro" = "Basic";
  const names = plan.allIndicators ? [] : proNames(s);
  if (names.length) parts.push(`it uses ${names.slice(0, 3).join(", ")}`);
  if (plan.groupCap != null && groupSize > plan.groupCap) {
    parts.push(`its group of ${groupSize} is over your plan's ${plan.groupCap}`);
    if (groupSize > plan.basicCap) needs = "Pro";
  }
  if (!parts.length) return null;
  // (the sentence that a copy is yours to edit on any plan is said once for the list, COPY_ANY_PLAN, not on every card: LIVE1C-076)
  return `Runs on ${needs}: ${parts.join(", and ")}.`;
}
export const COPY_ANY_PLAN = "A copy is yours to edit on any plan, including one a plan can't run yet.";
