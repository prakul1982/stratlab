import { fits, parseCustom } from "../components/viz/chips";
import type { EtfGap, Fund } from "./etfGaps";
import type { Tick } from "./spread";

/* ETF prices (/invest/etf-gaps): the choices of the page, which gap it draws, and its stretched scale. Tested in unit/viz241b.test.mjs. */

export const ETF_VIEW = { etf: "", q: "", kind: "", gap: "", trade: "", px: "", by: "last", days: "30", sort: "wide", cols: "" };
export const ETF_FILTERS = ["etf", "q", "kind", "gap", "trade", "px"] as const;
export const KINDS: { id: Fund; name: string; tone: "blue" | "gold" | "sand" | "up" | "orange" }[] = [{ id: "equity", name: "Shares", tone: "blue" }, { id: "gold", name: "Gold", tone: "gold" }, { id: "silver", name: "Silver", tone: "sand" },
  { id: "debt", name: "Debt", tone: "up" }, { id: "intl", name: "International", tone: "orange" }];
export const GAPS = [{ value: "", label: "Any" }, { value: "above", label: "Above" }, { value: "below", label: "Below" }, { value: "near", label: "Within 1%" }, { value: "1", label: "1% or more, either way" }, { value: "10", label: "10% or more, either way" }];
export const WHICH = [{ value: "last", label: "Last close" }, { value: "avg", label: "Average of the days" }, { value: "far", label: "Widest of the days" }];
export const TRADES = [{ value: "", label: "Any" }, { value: "day", label: "On the latest day" }, { value: "old", label: "On an earlier day" }];
export const PRICES = [{ value: "", label: "Any" }, { value: "c:..100", label: "₹100 or less" }, { value: "c:100..500", label: "₹100 to ₹500" }, { value: "c:500..", label: "₹500 or more" }];
export const DAYS = ["5", "10", "20", "30"].map((v) => ({ value: v, label: `${v} days` }));
export type Sort = "wide" | "above" | "below";
export const SORTS: { value: Sort; label: string }[] = [{ value: "wide", label: "Widest gap" }, { value: "above", label: "Most above" }, { value: "below", label: "Most below" }];

/** The gap the page draws and orders by: the last close's, or the average or the widest of the days chosen. */
export function gapBy(r: EtfGap, by: string): number | null {
  if (by === "last") return r.gap;
  const d = r.days;
  return !d ? null : by === "avg" ? d.avg : Math.abs(d.low) > Math.abs(d.high) ? d.low : d.high;
}
/** How many trading days the ranges are over: a step's, or one typed. */
export const daysOf = (v: string): number => { const c = parseCustom(v); return c?.kind === "number" ? c.n : Number(v) || 30; };

/** Whether a gap passes the filter: above, below, within 1%, at least a step either way, or inside a typed range. */
export function gapFits(v: string, g: number | null): boolean {
  if (!v) return true;
  if (g == null) return false;
  return v === "above" ? g > 0 : v === "below" ? g < 0 : v === "near" ? Math.abs(g) <= 1 : parseCustom(v) ? fits(v, g) : Math.abs(g) >= Number(v);
}
export function filterEtfs(rows: EtfGap[], f: typeof ETF_VIEW, latest: string | null): EtfGap[] {
  const t = f.q.trim().toUpperCase();
  return rows.filter((r) => (!t || r.symbol.includes(t) || r.name.toUpperCase().includes(t) || (r.underlying ?? "").toUpperCase().includes(t)) && (!f.kind || r.fund === f.kind) && gapFits(f.gap, gapBy(r, f.by))
    && fits(f.px, r.price) && (!f.trade || !latest || (f.trade === "day") === (r.price_day === latest)));
}
/** The widest gap first (either way), the most above, or the most below; the ones without a gap last. */
export function orderEtfs(rows: EtfGap[], by: string, sort: Sort): EtfGap[] {
  const key = (g: number | null) => (g == null ? -Infinity : sort === "wide" ? Math.abs(g) : sort === "above" ? g : -g);
  return [...rows].sort((a, b) => { const x = key(gapBy(a, by)), y = key(gapBy(b, by)); return (x === y ? 0 : y - x) || a.symbol.localeCompare(b.symbol); });
}

/** A gap's place on a scale stretched near nothing: most ETFs stand within 1% of their NAV and a few 100% above it. */
export const stretch = (g: number): number => Math.sign(g) * Math.log10(1 + Math.abs(g) * 10);
/** The scale's two ends for the gaps drawn: the next of 1, 10 and 100 percent out on each side. */
export function gapEnds(gaps: number[]): { min: number; max: number } {
  const out = (x: number) => [1, 10, 100].find((s) => x <= s) ?? Math.ceil(x / 100) * 100;
  return { min: -out(Math.max(0, ...gaps.map((g) => -g))), max: out(Math.max(0, ...gaps)) };
}
export function gapMarks({ min, max }: { min: number; max: number }, narrow = false): Tick[] {
  const all = [100, 10, 1].filter((s) => s <= -min).map((s) => -s).concat(0, [1, 10, 100].filter((s) => s <= max));
  return all.map((s) => ({ at: stretch(s), text: s === 0 ? "Same" : narrow ? `${s < 0 ? "−" : "+"}${Math.abs(s)}%` : `${Math.abs(s)}% ${s < 0 ? "below" : "above"}`, keep: s === 0 }));
}
/** The page's title: how many cost far more than they hold, else how many are close to it. */
export function etfHeadline(gaps: number[]): string {
  const far = gaps.filter((g) => g > 10).length, near = gaps.filter((g) => Math.abs(g) <= 1).length;
  if (!gaps.length) return "ETF price against NAV";
  return far ? `${far} ETF${far === 1 ? " costs" : "s cost"} far more than ${far === 1 ? "it holds" : "they hold"}` : `${near} of ${gaps.length} ETFs trade within 1% of their NAV`;
}
