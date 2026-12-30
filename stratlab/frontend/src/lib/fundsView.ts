/* The funds page's picture and filters (Release 241): how far each fund stands from its own index, and the words for it. Pure (unit/viz241b.test.mjs). */
import type { FundRow } from "./funds";
import type { Tick } from "./spread";
import { parseCustom } from "../components/viz/chips";

export const FUNDS_VIEW = { sub: "Flexi Cap", q: "", house: "", risk: "", size: "", against: "", ret: "", years: "5", sort: "aum", turn: "", cols: "" };
export type FundsView = typeof FUNDS_VIEW;
/** The choices that narrow the list, for the chips and their Clear; the period, the order and the columns are how it is looked at. */
export const FUND_FILTERS = ["q", "sub", "house", "risk", "size", "against", "ret"] as const;
export const FUND_RETURNS = [{ value: "", label: "Any" }, { value: "10", label: "10% or more" }, { value: "15", label: "15% or more" }, { value: "20", label: "20% or more" }];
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

/** What the page asks the server for: the filters, a typed value as its two ends, and the order. */
export function fundsAsk(f: FundsView): string {
  const qs = new URLSearchParams(), ends = (name: string, v: string) => {
    const c = parseCustom(v);
    if (c?.kind !== "range") return false;
    if (c.from != null) qs.set(`${name}_min`, String(c.from));
    if (c.to != null) qs.set(`${name}_max`, String(c.to));
    return true;
  };
  if (f.q) qs.set("q", f.q); else if (f.sub !== "all") qs.set("sub", f.sub);
  if (f.house) qs.set("house", f.house);
  if (f.risk) qs.set("risk", f.risk);
  if (f.size && !ends("aum", f.size)) qs.set("size", f.size);
  if (f.against && !ends("gap", f.against)) qs.set("against", f.against);
  if (f.ret && !ends("ret", f.ret)) qs.set("ret_min", f.ret);
  if (f.against || f.ret) qs.set("years", f.years);
  if (f.sort !== "aum" || f.turn) { qs.set("sort", f.sort); if (f.turn) qs.set("desc", String(f.sort === "name")); }
  return qs.toString();
}
/** A category as it reads inside a sentence: "flexi cap", "ELSS", "large & mid cap". */
export const subWords = (sub: string): string => sub.replace(/\s+funds?$/i, "").split(" ").map((w) => (/[A-Z].*[A-Z]/.test(w) ? w : w.toLowerCase())).join(" ");
/** The page's headline: "20 of 27 flexi cap funds beat their index". `what`: the category in a sentence, or "". */
export function fundsHeadline(t: { ahead: number; of: number }, what: string, period: string, against = ""): string {
  const n = (x: number) => x.toLocaleString("en-IN"), w = what ? `${what} ` : "";
  if (!t.of) return `No ${w}fund has a figure over ${period}`;
  if (against === "ahead") return `${n(t.of)} ${w}${t.of === 1 ? "fund" : "funds"} beat ${t.of === 1 ? "its" : "their"} index`;
  if (against === "behind") return `${n(t.of)} ${w}${t.of === 1 ? "fund" : "funds"} fell behind ${t.of === 1 ? "its" : "their"} index`;
  return `${n(t.ahead)} of ${n(t.of)} ${w}funds beat their index`;
}

/** The colour of a riskometer's word: the two highest in red and orange, the middle in gold, the rest in green. */
export function riskTint(risk: string): "red" | "orange" | "gold" | "green" | "grey" {
  const w = risk.trim().toLowerCase();
  return w === "very high" ? "red" : w === "high" ? "orange" : /^moderate(ly high)?$/.test(w) ? "gold" : /low/.test(w) ? "green" : "grey";
}
