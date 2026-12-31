import type { IconName, Tint } from "../components/kit/blocks";
import type { SortWay } from "./sortRows";

/* What the server sends for the US stocks tax page (GET /money/us-tax, app/money_us_tax.py), and the page's own small sums. Pure. */
export type Rate = { rate: number; on: string; fallback: boolean } | null;
export type Sale = {
  symbol: string; bought: string; sold: string; qty: number; cost_usd: number; sale_usd: number; rate_buy: Rate; rate_sell: Rate;
  cost: number | null; indexed_cost: number | null; sale: number | null; gain: number | null; term: "ST" | "LT"; rate: number | null; bucket: string;
};
export type Ftc = { income: number; foreign_tax: number; indian_tax: number; credit: number; not_credited: number };
export type DivStock = { symbol: string; count: number; usd: number; tax_usd: number; inr: number; tax_inr: number; fallback: boolean; ftc: Ftc };
export type UsDividends = { fy: number; stocks: DivStock[]; usd: number; inr: number; tax_inr: number; ftc: Ftc; indian_rate: number; unpriced: number; estimated: boolean };
export type UsYear = { fy: number; label: string; count: number; unpriced: number; st: number; lt: number; sale: number; fallback: boolean; rows?: Sale[]; dividends?: UsDividends };
export type FaRow = {
  symbol: string; name: string; lot: number; acquired: string; country: string; nature: string; initial: number | null; initial_usd: number; initial_rate?: Rate; closing_rate?: Rate;
  peak: number | null; peak_day: string | null; closing: number | null; closing_qty: number; income: number; proceeds: number | null; income_from?: "file" | "declared" | "both" | null;
};
export type Fa = { cy: number; label: string; rows: FaRow[]; totals: Record<string, number>; missing_prices: string[]; missing_rates: number; fallback: boolean };
export type Trade = { id: string; d: string; side: "B" | "S"; sym: string; qty: number; price: number; fees?: number; src?: string };
export type OpenLot = { symbol: string; bought: string; qty: number; cost_usd: number; term: "ST" | "LT"; long_from: string | null };
export type UsView = {
  as_of: string; fy: number; cy: number; cys: number[]; locked: boolean; plan: string; trades: Trade[]; files: { name: string; rows: number; at: string }[];
  gaps: { symbol: string; name: string; held: number; in_trades: number; missing: number; avg: number | null }[]; short: Record<string, number>;
  open_lots: OpenLot[];
  years: UsYear[]; fa: Fa | null; facts: string[]; assumptions: string[]; missing_history: string[];
  rates: { available: boolean; sbi_from: string | null; sbi_to: string | null; source: string; fallback: string }; names: Record<string, string>;
};

/** The rate a year's long-term sales were taxed at, from the sales themselves; the plan without them has the law's own two rates and the day they changed. */
export function longRate(y: Pick<UsYear, "fy" | "rows">): string {
  const rates = new Set((y.rows ?? []).filter((r) => r.term === "LT").map((r) => (r.rate === 0.2 ? "20%" : "12.5%")));
  if (rates.size) return [...rates].sort().join(" and ");
  return y.fy < 2024 ? "20%" : y.fy === 2024 ? "12.5%, or 20% before 23 July 2024" : "12.5%";
}
export const longWords = (y: Pick<UsYear, "fy" | "rows">) => `${longRate(y)} (section 112), held over 24 months`;

/** The last day of a year's foreign tax credit form: the end of the assessment year, which is twelve months after the tax year ends. */
export const ftcDue = (fy: number): string => `${fy + 2}-03-31`;

/** How far a lot is on its way to long term, 0 to 1, and the whole months left. */
export function lotWay(lot: Pick<OpenLot, "bought" | "term" | "long_from">, today: string): { part: number; months: number } {
  if (lot.term === "LT" || !lot.long_from) return { part: 1, months: 0 };
  const day = (d: string) => Date.parse(`${d.slice(0, 10)}T00:00:00Z`) / 86400000, all = day(lot.long_from) - day(lot.bought), left = Math.max(0, day(lot.long_from) - day(today));
  return { part: all > 0 ? Math.min(1, Math.max(0, 1 - left / all)) : 1, months: Math.max(1, Math.round(left / 30.44)) };
}

export const SALE_SORTS: SortWay<Sale>[] = [
  { value: "sold", label: "Sold, latest first", of: (r) => r.sold, down: true }, { value: "bought", label: "Bought, oldest first", of: (r) => r.bought }, { value: "stock", label: "Stock", of: (r) => r.symbol },
  { value: "gain", label: "Largest gain", of: (r) => r.gain, down: true }, { value: "loss", label: "Largest loss", of: (r) => r.gain }, { value: "sale", label: "Largest sale", of: (r) => r.sale, down: true },
  { value: "cost", label: "Largest cost", of: (r) => r.indexed_cost ?? r.cost, down: true }, { value: "qty", label: "Most shares", of: (r) => r.qty, down: true }, { value: "term", label: "Long-term first", of: (r) => (r.term === "LT" ? 0 : 1) }];
export const LOT_SORTS: SortWay<OpenLot>[] = [
  { value: "next", label: "Next to turn long-term", of: (l) => (l.term === "LT" ? null : l.long_from) }, { value: "stock", label: "Stock", of: (l) => l.symbol }, { value: "bought", label: "Bought, oldest first", of: (l) => l.bought },
  { value: "cost", label: "Largest cost", of: (l) => l.cost_usd, down: true }, { value: "qty", label: "Most shares", of: (l) => l.qty, down: true }];
export const DIV_SORTS: SortWay<DivStock>[] = [
  { value: "inr", label: "Largest dividends", of: (s) => s.inr, down: true }, { value: "stock", label: "Stock", of: (s) => s.symbol }, { value: "tax", label: "Most US tax", of: (s) => s.tax_inr, down: true }, { value: "credit", label: "Largest credit", of: (s) => s.ftc.credit, down: true }];

/** A server sentence in its box: what it is about, by its own words, with a drawing. One the list doesn't know keeps its words under no name. */
type Fact = { icon: IconName; tint: Tint; name?: string; text: string };
const NAMES: [RegExp, IconName, Tint, string][] = [
  [/^Schedule FA covers the calendar year/, "calendar", "blue", "Which year the list covers"],
  [/^Schedule FA is filed with the return/, "calendar", "orange", "Your return, with the foreign shares list"],
  [/foreign tax credit statement/, "receipt", "purple", "The form for the US tax credit"],
  [/^Leaving a foreign asset out/, "warn", "red", "If a share is left out of the list"],
  [/^The US doesn't tax/, "globe", "green", "Nothing to claim on your gains"],
  [/^You are a resident/, "person", "grey", "Who this is for"],
  [/^US shares are taxed like unlisted shares/, "percent", "orange", "How long, and at what rate"],
  [/^Rupees under Rule 115/, "swap", "purple", "Dollars into rupees"],
  [/^Shares from your employer/, "wallet", "green", "Shares from your employer"],
  [/^Purchases and sales are matched/, "layers", "blue", "Which shares are sold first"],
  [/^US dividends:/, "coins", "gold", "Dividends"],
  [/^Schedule FA: one line/, "list", "gold", "The foreign shares list"],
];
export function namedFacts(texts: readonly string[]): Fact[] {
  return texts.map((text) => { const n = NAMES.find(([re]) => re.test(text)); return n ? { icon: n[1], tint: n[2], name: n[3], text } : { icon: "question", tint: "grey", text }; });
}
/** The server's facts in two: the days and duties, and what is a rule of tax. */
export const isRule = (text: string) => /^The US doesn't tax/.test(text);
