import { fits } from "../components/viz/chips";
import type { LendMarketRow, LendRow } from "./stockDesks";
import type { Tick } from "./spread";
import { ownDates } from "./periods";
import { TYPED } from "./viewState";

/* Stock lending fees (/invest/stock-lending): the choices of the page, the days they stand for, and its log scale of yearly fees. Tested in unit/viz241b.test.mjs. */

export const LEND_VIEW = { s: "", p: "day", who: "", fee: "", value: "", shares: "", paid: "", trades: "", sort: "shares", cols: "", mycols: "" };
export const LEND_FILTERS = ["s", "p", "who", "fee", "value", "shares", "paid", "trades"] as const;
export const LEND_PERIODS: readonly string[] = ["day", "7", "30", "90", "all", TYPED];
export const WHOSE = [{ value: "", label: "Every share" }, { value: "mine", label: "Yours" }, { value: "held", label: "You hold" }, { value: "watch", label: "On your watchlist" }];
export const FEES = [{ value: "", label: "Any" }, { value: "c:..5", label: "5% a year or less" }, { value: "c:5..20", label: "5% to 20% a year" }, { value: "c:20..", label: "20% a year or more" }];
export const VALUES = [{ value: "", label: "Any" }, { value: "c:1..", label: "₹1 cr or more" }, { value: "c:10..", label: "₹10 cr or more" }, { value: "c:50..", label: "₹50 cr or more" }];
export const SHARES = [{ value: "", label: "Any" }, { value: "c:10000..", label: "10,000 or more" }, { value: "c:100000..", label: "1 lakh or more" }, { value: "c:1000000..", label: "10 lakh or more" }];
export const PAID = [{ value: "", label: "Any" }, { value: "c:1..", label: "₹1 lakh or more" }, { value: "c:10..", label: "₹10 lakh or more" }, { value: "c:100..", label: "₹1 cr or more" }];
export const TRADES = [{ value: "", label: "Any" }, { value: "c:10..", label: "10 or more" }, { value: "c:100..", label: "100 or more" }, { value: "c:1000..", label: "1,000 or more" }];
export const LEND_SORTS = [{ value: "shares", label: "Most shares lent" }, { value: "fee", label: "Highest fee" }, { value: "value", label: "Most money lent" }];

const back = (day: string, n: number) => new Date(Date.parse(day) - n * 864e5).toISOString().slice(0, 10);
/** The first and last day a period asks the server for; null for the newest day alone, or before the days kept are known. */
export function lendDays(p: string, held: { first: string | null; last: string | null }): { from: string; to: string } | null {
  const own = ownDates(p);
  if (own) return { from: own.from, to: own.to };
  if (p === "day" || !held.first || !held.last) return null;
  const from = p === "all" ? held.first : back(held.last, Number(p) - 1);
  return { from: from < held.first ? held.first : from, to: held.last };
}
/** The periods the days kept reach. */
export const lendPeriods = (held: { first: string | null; last: string | null }) => [{ value: "day", label: "Latest day" }, ...["7", "30", "90"].filter((n) => held.first && held.last && back(held.last, Number(n) - 1) >= held.first).map((n) => ({ value: n, label: `${n} days` })),
  ...(held.first ? [{ value: "all", label: "All the days held" }] : [])];

/** What the shares lent were worth at the close: as sent, or a single day's own sum. */
export const worthOf = (r: LendMarketRow): number | null => (r.value !== undefined ? r.value : r.price ? r.shares * r.price : null);

/** Whose a share is: the reader holds it, watches it, or neither. */
export type Mine = Map<string, LendRow>;
export const mineOf = (rows: LendRow[]): Mine => new Map(rows.map((r) => [r.symbol, r]));
const inCrore = (x: number | null) => (x == null ? null : x / 1e7);
const whose = (v: string, r: LendRow | undefined) => !v || (!!r && (v === "mine" || (v === "held" ? !!r.held : !!r.watched)));

export function filterLent(rows: LendMarketRow[], f: typeof LEND_VIEW, mine: Mine): LendMarketRow[] {
  return rows.filter((r) => whose(f.who, mine.get(r.symbol)) && fits(f.fee, r.ann) && fits(f.value, inCrore(worthOf(r))) && fits(f.shares, r.shares) && fits(f.paid, r.fee_paid / 1e5) && fits(f.trades, r.trades));
}
export function orderLent(rows: LendMarketRow[], by: string): LendMarketRow[] {
  const key = (r: LendMarketRow) => (by === "fee" ? r.ann : by === "value" ? worthOf(r) : r.shares) ?? -1;
  return [...rows].sort((a, b) => key(b) - key(a) || a.symbol.localeCompare(b.symbol));
}

/** A yearly fee's place on a scale that gives 1% to 2% as much room as 50% to 100%. */
export const feeAt = (fee: number): number => Math.log10(1 + Math.max(0, fee));
export function feeEnd(fees: number[]): number {
  const top = Math.max(1, ...fees);
  return [5, 10, 20, 50, 100].find((s) => top <= s) ?? Math.ceil(top / 100) * 100;
}
export function feeTicks(end: number): Tick[] {
  const marks = [0, 2, 5, 10, 20, 50, 100].filter((s) => s < end).concat(end);
  return marks.map((s) => ({ at: feeAt(s), text: s === end ? `${s}% a year` : `${s}%`, keep: s === 20 || s === end }));
}
export const COSTLY = 20;
export function lendHeadline(rows: LendMarketRow[], over: string): string {
  const dear = rows.filter((r) => (r.ann ?? 0) >= COSTLY).length, n = rows.length;
  return !n ? "Stock lending fees" : dear ? `${dear.toLocaleString("en-IN")} ${dear === 1 ? "company's" : "companies'"} shares cost ${COSTLY}% a year or more to borrow` : `Shares of ${n.toLocaleString("en-IN")} ${n === 1 ? "company" : "companies"} were lent ${over}`;
}
