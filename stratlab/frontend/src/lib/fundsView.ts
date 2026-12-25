/* The funds page's picture and filters (Release 241): how far each fund stands from its own index, and the words for it. Pure (unit/viz241b.test.mjs). */
import type { FundRow } from "./funds";
import type { Tick } from "./spread";

export const FUNDS_VIEW = { sub: "Flexi Cap", q: "", house: "", risk: "", size: "", against: "", years: "5", sort: "aum", turn: "", cols: "" };
export type FundsView = typeof FUNDS_VIEW;
export const YEARS = [{ value: "1", label: "1 year" }, { value: "3", label: "3 years" }, { value: "5", label: "5 years" }];
export const FUND_SIZES = [{ value: "", label: "Any" }, { value: "10000", label: "₹10,000 cr or more" }, { value: "1000", label: "₹1,000 to 10,000 cr" }, { value: "100", label: "₹100 to 1,000 cr" }, { value: "0", label: "Under ₹100 cr" }];
export const FUND_SORTS = [{ value: "aum", label: "Size, largest first" }, { value: "name", label: "Name" },
  ...YEARS.map((y) => ({ value: `r${y.value}`, label: `${y.label}, highest first` })), ...YEARS.map((y) => ({ value: `d${y.value}`, label: `Ahead of its index, ${y.label}` }))];

/** A fund's direct plan and its own index over 1, 3 or 5 years. */
export function returnsOf(r: FundRow, years: string): { fund: number | null; index: number | null } {
  return years === "1" ? { fund: r.r1y, index: r.r1y_bm } : years === "3" ? { fund: r.r3y, index: r.r3y_bm } : { fund: r.r5y, index: r.r5y_bm };
}
/** The points (a year, past one year) the fund stands ahead of its own index; null without both figures. */
export function aheadBy(r: FundRow, years: string): number | null {
  const { fund, index } = returnsOf(r, years);
  return fund == null || index == null ? null : fund - index;
}
/** The scale's reach either side of the index: a whole number that holds all but the furthest few, which stand at its end. */
export function reach(gaps: number[]): number {
  if (!gaps.length) return 1;
  const v = gaps.map(Math.abs).sort((a, b) => a - b), most = v[Math.min(v.length - 1, Math.floor(v.length * 0.97))];
  return Math.max(1, Math.ceil(most * 1.08));
}
export function gapTicks(lim: number, years: string, narrow = false): Tick[] {
  const per = years === "1" ? "" : " a year", half = lim / 2, n = (x: number) => (Number.isInteger(x) ? String(x) : x.toFixed(1)), pts = (x: number) => (x === 1 ? "point" : "points");
  if (narrow) return [{ at: -lim, text: `−${n(lim)} ${pts(lim)}` }, { at: 0, text: "Same as its index", keep: true }, { at: lim, text: `+${n(lim)} ${pts(lim)}` }];
  return [{ at: -lim, text: `${n(lim)} ${pts(lim)}${per} behind` }, { at: -half, text: `−${n(half)}` }, { at: 0, text: "Same as its index", keep: true }, { at: half, text: `+${n(half)}` }, { at: lim, text: `${n(lim)} ${pts(lim)}${per} ahead` }];
}
/** The few words that name a fund inside its circle: "HDFC" of "HDFC Flexi Cap Fund", "ABSL" of "Aditya Birla Sun Life Flexi Cap Fund". */
export function fundShort(name: string, sub: string | null): string {
  const first = (sub ?? "").split(/\s+/)[0].toLowerCase(), words = name.split(/\s+/), at = first ? words.findIndex((w, i) => i > 0 && w.toLowerCase().replace(/[^a-z]/g, "") === first.replace(/[^a-z]/g, "")) : -1;
  const own = (at > 0 ? words.slice(0, at) : words.filter((w) => !/^fund$/i.test(w)).slice(0, 2)).join(" ");
  return own.length <= 13 ? own : own.split(" ").length >= 3 ? own.split(" ").map((w) => w[0]).join("").toUpperCase() : own.split(" ")[0];
}
/** A bar's scale for one period over the funds drawn: from the lowest figure (or nothing) to the highest. */
export function barScale(rows: FundRow[], years: string): { lo: number; hi: number } {
  const all = rows.flatMap((r) => { const x = returnsOf(r, years); return [x.fund, x.index].filter((v): v is number => v != null); });
  return { lo: Math.min(0, ...all), hi: Math.max(0.1, ...all) };
}
