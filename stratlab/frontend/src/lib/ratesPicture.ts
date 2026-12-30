/* The Rates page's picture (Release 241): every rate as a bar of what is kept and what goes in tax, its filters, and the line over it. Pure, with unit tests. */
import { fits } from "../components/viz/chips";
import type { IconName, Tint } from "../components/kit/blocks";
import { pctPlain } from "./format";

export type Tax = "eee" | "taxable" | "discount" | "reference";
export interface RateLine { key: string; name: string; rate: number; tax: Tax; after_tax: number | null; how: string; as_of?: string | null; c80?: boolean; from?: string; to?: string; effective?: number | null }
export type RateKind = "gov" | "small" | "bond" | "mine";
export interface RateBar extends RateLine { kind: RateKind; /** the rate as it comes to over a year: what the whole bar stands for */ gross: number }

export const RATES_VIEW = { tax: "mine", kind: "all", treat: "any", least: "0", order: "keep" };
export const KINDS: [string, string][] = [["all", "Everything"], ["gov", "Government bonds and bills"], ["small", "Small savings"], ["bond", "RBI floating rate bond"], ["mine", "Your own deposits"]];
export const TREATS: [string, string][] = [["any", "Any"], ["free", "Tax free"], ["taxed", "Taxed"], ["c80", "Counts under 80C"]];
export const LEAST: [string, string][] = [["0", "Any rate"], ["5", "5% or more"], ["6", "6% or more"], ["7", "7% or more"], ["8", "8% or more"]];
export const ORDERS: [string, string][] = [["keep", "Most kept"], ["rate", "Highest quoted rate"], ["tax", "Most taken in tax"], ["page", "As in the tables"]];

/** Whether a row passes the filters: the picture and its table ask the same question. */
export function rateFits(r: { tax: Tax; rate: number; c80?: boolean }, kind: RateKind, f: { kind: string; treat: string; least: string }): boolean {
  if (f.kind !== "all" && f.kind !== kind) return false;
  if (f.treat === "free" && r.tax !== "eee") return false;
  if (f.treat === "taxed" && r.tax !== "taxable" && r.tax !== "discount") return false;
  if (f.treat === "c80" && !r.c80 && r.tax !== "eee") return false;
  return fits(f.least, r.rate);      // a fixed step, or a range typed under "Custom…"
}

/** What goes in tax: the rate quoted less what is kept, so the two add up to the rate beside them (7.50% = 5.16% kept + 2.34%). Where interest compounds the bar runs further than the
 *  rate; what it adds is not tax, and the kept figure leaves it out too. */
export const taxTaken = (r: { rate: number; after_tax: number | null }): number | null => (r.after_tax == null ? null : Math.max(0, Math.round((r.rate - r.after_tax) * 100) / 100));

/** The rates that have an after-tax figure, in the order asked for; a policy rate isn't something to put money in, so it has no bar. */
export function rateBars(rows: (RateLine & { kind: RateKind })[], order: string): RateBar[] {
  const out = rows.filter((r) => r.after_tax != null).map((r) => ({ ...r, gross: Math.max(r.effective ?? r.rate, r.after_tax!) }));
  const by: Record<string, (r: RateBar) => number> = { keep: (r) => r.after_tax!, rate: (r) => r.rate, tax: (r) => taxTaken(r)! };
  const f = by[order];
  return f ? out.map((r, i) => ({ r, i })).sort((a, b) => f(b.r) - f(a.r) || b.r.gross - a.r.gross || a.i - b.i).map((x) => x.r) : out;
}

/** The name on a bar: without the short form in brackets, which the table below has. */
export const barName = (s: string) => s.replace(/^Government bond, /, "Govt bond ").replace(/\s*\([^)]*\)/g, "");
/** A row's name on one line, and what it leaves out for the line under it: "Kisan Vikas Patra", then "KVP" and "doubles in 115 months". */
export function rowName(s: string): { name: string; more: string[] } {
  const short = s.match(/\(([^)]*)\)/)?.[1], tail = s.match(/, (doubles in .*)$/)?.[1];
  return { name: barName(tail ? s.replace(`, ${tail}`, "") : s), more: [short, tail].filter((x): x is string => !!x) };
}
/** The drawing of a sentence on how the figures are worked out, and its name: read from what it is about. */
export function rateFact(text: string): { icon: IconName; tint: Tint; name: string } {
  const LOOK: [RegExp, IconName, Tint, string][] = [[/^TDS/, "receipt", "orange", "TDS is tax paid early"], [/80C/, "shield", "green", "Section 80C"], [/^After-tax yield/, "percent", "blue", "What after tax means"], [/T-bill|G-sec/, "candles", "teal", "Bonds and bills"], [/Floating Rate/, "calendar", "purple", "The floating rate bond"]];
  const hit = LOOK.find(([re]) => re.test(text));
  return hit ? { icon: hit[1], tint: hit[2], name: hit[3] } : { icon: "book", tint: "grey", name: "Also" };
}
export const kept = (r: RateBar) => (r.gross > 0 ? Math.max(0, Math.min(1, r.after_tax! / r.gross)) : 0);

/** One line over the bars, from the rows drawn: two at the same rate that the tax tells apart, else what the kept rates run between. */
export function ratesLine(bars: RateBar[], taxRate: number): string {
  let best: { a: RateBar; b: RateBar; gap: number } | null = null;
  for (const a of bars) if (a.tax === "eee") for (const b of bars) {
    const gap = a.after_tax! - b.after_tax!;
    if (b.tax !== "eee" && Math.abs(a.rate - b.rate) < 0.005 && gap > 0.05 && (!best || gap > best.gap)) best = { a, b, gap };
  }
  if (best) return `${barName(best.a.name)} and ${barName(best.b.name)} both pay ${pctPlain(best.a.rate, 1)}. One is tax free and the other is taxed, so at a ${pctPlain(taxRate, 1)} tax rate they are ${best.gap.toFixed(2)} points apart.`;
  if (!bars.length) return "";
  const v = bars.map((r) => r.after_tax!), lo = Math.min(...v), hi = Math.max(...v);
  return `At a ${pctPlain(taxRate, 1)} tax rate ${bars.length === 1 ? `${barName(bars[0].name)} leaves you ${pctPlain(hi, 2)} a year.` : `these leave you between ${pctPlain(lo, 2)} and ${pctPlain(hi, 2)} a year.`}`;
}
/** The government bond nearest ten years from now: its key names the year it is repaid ("gs2036"). */
export function tenYear<T extends { key: string }>(rows: T[], year: number): T | null {
  const at = rows.flatMap((r) => { const y = r.key.match(/^gs(\d{4})/); return y ? [{ r, off: Math.abs(Number(y[1]) - year - 10) }] : []; }).sort((a, b) => a.off - b.off)[0];
  return at && at.off <= 2 ? at.r : null;
}
