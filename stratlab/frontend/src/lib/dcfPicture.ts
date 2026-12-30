import type { DcfFacts } from "./dcf";

/* The pictures of the company page's calculator (the owner's pick 45): a bar a year of the cash filed and the cash to come, and how the sum adds up to a value a share. */

export interface CashYear { id: string; /** under the bar: '27 */ short: string; /** its cash, or what it earned above the return asked */ cash: number; /** the same brought back to today; none for a filed year */ today?: number; ahead: boolean }

const SHORT = (y: string) => `’${(/(\d{4})/.exec(y)?.[1] ?? y).slice(-2)}`;
/** The year `n` years after "Mar 2026" or "Jun 2026": the same month. */
export const yearAfter = (from: string, n: number) => from.replace(/\d{4}/, (y) => String(Number(y) + n));

/** The filed years with their free cash flow, then the ten of the sum; `most` years in all, the oldest filed ones left out first. */
export function cashYears(f: Pick<DcfFacts, "years" | "now">, rows: { n: number; fcf: number; today: number }[], most: number): CashYear[] {
  const from = f.now ? f.now.to : f.years[f.years.length - 1].year;
  const filed = f.years.filter((y) => y.fcf != null).map((y): CashYear => ({ id: `Year to ${y.year}`, short: SHORT(y.year), cash: y.fcf as number, ahead: false }));
  const keep = Math.max(0, most - rows.length);
  return [...(keep ? filed.slice(-keep) : []), ...rows.map((r): CashYear => ({ id: `Year to ${yearAfter(from, r.n)}`, short: SHORT(yearAfter(from, r.n)), cash: r.fcf, today: r.today, ahead: true }))];
}
/** A sum's own years, with nothing filed before them (a lender's: what it earns above the return asked). */
export const plainYears = (last: string, rows: { n: number; above: number; today: number }[]): CashYear[] =>
  rows.map((r) => ({ id: `Year to ${yearAfter(last, r.n)}`, short: SHORT(yearAfter(last, r.n)), cash: r.above, today: r.today, ahead: true }));

export type StepTone = "blue" | "ink" | "up" | "down" | "sand" | "part" | "late" | "pay" | "less";
export interface Step { name: string; value: number; tone: StepTone; /** the sum so far, from nothing: the last bar */ whole?: boolean; /** where its bar runs from and to */ from: number; to: number }
/** The parts one after another, each bar starting where the one before it ended, and the whole at the end; a part of nothing is left out. */
export function steps(parts: { name: string; value: number; tone: StepTone }[], whole: string): Step[] {
  let at = 0;
  const out: Step[] = parts.filter((p) => Math.abs(p.value) > 1e-9).map((p) => { const from = at; at += p.value; return { ...p, from, to: at }; });
  return [...out, { name: whole, value: at, tone: "sand", whole: true, from: 0, to: at }];
}
/** What stands between the business and its shares: its borrowings and its cash as filed, or one figure once the reader has put in their own. */
export function debtParts(net: number, f: Pick<DcfFacts, "debt" | "cash">, counted: number): { name: string; value: number; tone: StepTone }[] {
  const debt = f.debt ?? 0, cash = f.cash ?? 0;
  if (Math.abs(net - (debt - cash - counted)) > 0.5) return [{ name: net > 0 ? "Less borrowings, net of cash" : "Plus cash, net of borrowings", value: -net, tone: net > 0 ? "down" : "up" }];
  return [{ name: "Less borrowings", value: -debt, tone: "down" }, { name: "Plus cash", value: cash, tone: "up" }, { name: "Plus its investments", value: counted, tone: "up" }];
}
/** How strongly a cell of the grid is shaded: its distance from the price, half of it or more at full strength. */
export const shade = (value: number, price: number) => Math.round(Math.min(1, Math.abs(value / price - 1) / 0.5) * 60 + (Math.abs(value / price - 1) < 0.0005 ? 0 : 8));
