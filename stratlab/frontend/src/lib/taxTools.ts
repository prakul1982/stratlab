import { inr } from "./format";
import { TYPED } from "./viewState";
import { fits, type CustomSpec } from "../components/viz/chips";

/* Tax tools' pictures and filters (Release 246, page 61). Every figure is the server's; this file only chooses, orders and lays out. */

// ---------- advance tax ----------
export const ADVANCE_VIEW = { /** a look at the other regime: "" is the saved one */ regime: "", show: "total", icols: "" };
export type AdvanceLook = typeof ADVANCE_VIEW;
export const ADVANCE_SHOW = [{ value: "total", label: "Running total" }, { value: "each", label: "Each date by itself" }];
export const ADVANCE_ALLOWED = { regime: ["", "new", "old"], show: ADVANCE_SHOW.map((o) => o.value) };

export interface DueRow { n: number; label: string; required: number; paid: number; status?: string }
export interface DueColumn { id: string; name: string; note: string; whole: number; part: number; say: string }
/** What was due by each date and what was paid by then: added up through the year, or what each date adds to the one before. */
export function dueColumns(rows: DueRow[], show: string): DueColumn[] {
  return rows.map((r, i) => {
    const before = show === "each" ? rows[i - 1] : undefined, whole = Math.max(0, r.required - (before?.required ?? 0)), part = Math.max(0, r.paid - (before?.paid ?? 0));
    const note = r.status === "next" ? "next" : r.status === "later" ? "ahead" : r.status ? "passed" : "";
    return { id: String(r.n), name: r.label.replace(/ \d{4}$/, ""), note, whole, part, say: `By ${r.label}: ${inr(whole)} due${show === "each" ? " on this date" : ""}, ${inr(part)} paid${show === "each" ? " since the date before" : r.status === "passed" ? " by then" : " so far"}` };
  });
}

export interface TaxParts { capital_gains: number; intraday: number; fno: number; other: number }
/** The year's tax by what it is on, the parts with none left out. */
export function partLines(p: TaxParts | null | undefined, other: number): { label: string; value: number }[] {
  if (!p) return [];
  return [{ label: other > 0 ? `On ${inr(other)} of other income` : "On other income", value: p.other }, { label: "On your sales", value: p.capital_gains }, { label: "On intraday", value: p.intraday }, { label: "On F&O", value: p.fno }]
    .filter((x) => Math.round(x.value) !== 0);
}

/** A year's exemption as one bar: what is used and what is left. */
export function exemptionBar(e: { limit: number; used: number; left: number }, name: string) {
  return { id: "exemption", name, end: `${inr(e.used)} of ${inr(e.limit)} used`,
    parts: [...(e.used > 0 ? [{ id: "used", name: `${inr(e.used)} used`, value: e.used, tone: "ink" }] : []), ...(e.left > 0 ? [{ id: "left", name: `${inr(e.left)} left`, value: e.left, tone: "flat" }] : [])] };
}

// ---------- dividends ----------
export const DIVIDEND_VIEW = { q: "", market: "", cut: "", amount: "", sort: "amount", draw: "20" };
export type DividendLook = typeof DIVIDEND_VIEW;
export const MARKETS = [{ value: "", label: "India and US" }, { value: "IN", label: "India" }, { value: "US", label: "US" }];
export const CUTS = [{ value: "", label: "Any" }, { value: "yes", label: "Tax cut from it" }, { value: "no", label: "No tax cut" }];
export const AMOUNTS = [{ value: "", label: "Any" }, { value: "c:1000..", label: "₹1,000 or more" }, { value: "c:5000..", label: "₹5,000 or more" }, { value: "c:10000..", label: "₹10,000 or more" }];
export const DIVIDEND_SORTS = [{ value: "amount", label: "Largest first" }, { value: "tds", label: "Most tax cut" }, { value: "last", label: "Paid last" }, { value: "name", label: "Name" }];
export const DRAWS = [{ value: "10", label: "10 companies" }, { value: "20", label: "20 companies" }, { value: "all", label: "Every company" }];
const of = (o: { value: string }[], typed = false) => [...o.map((x) => x.value), ...(typed ? [TYPED] : [])];
export const DIVIDEND_ALLOWED = { market: of(MARKETS), cut: of(CUTS), amount: of(AMOUNTS, true), sort: of(DIVIDEND_SORTS), draw: of(DRAWS, true) };
export const DIVIDEND_FILTERS = ["q", "market", "cut", "amount"] as const;
export const RUPEES: CustomSpec = { kind: "range", unit: "₹" };

export interface Payer { symbol: string; name: string; country: "IN" | "US"; amount: number; last: string; tds_expected?: number; withheld?: number }
/** The tax cut from a company's dividends, in rupees: the TDS the rule gives, or the US tax withheld. */
export const cutOf = (c: Payer): number => (c.country === "US" ? c.withheld : c.tds_expected) ?? 0;
const says = (q: string, ...words: string[]) => { const w = words.join(" ").toLowerCase(); return q.toLowerCase().split(/\s+/).filter(Boolean).every((x) => w.includes(x)); };
export function payers<C extends Payer>(rows: C[], f: DividendLook): C[] {
  const left = rows.filter((c) => says(f.q, c.symbol, c.name ?? "") && (!f.market || c.country === f.market) && (!f.cut || (cutOf(c) > 0) === (f.cut === "yes")) && fits(f.amount, c.amount));
  const by: Record<string, (a: C, b: C) => number> = { amount: (a, b) => b.amount - a.amount, tds: (a, b) => cutOf(b) - cutOf(a) || b.amount - a.amount, last: (a, b) => b.last.localeCompare(a.last), name: (a, b) => a.symbol.localeCompare(b.symbol) };
  return left.map((c, i) => ({ c, i })).sort((a, b) => (by[f.sort] ?? by.amount)(a.c, b.c) || a.i - b.i).map((x) => x.c);
}

// ---------- the long-term exemption ----------
export const LOTS_VIEW = { q: "", within: "90", term: "", gain: "" };
export type LotsLook = typeof LOTS_VIEW;
export const WITHIN = [{ value: "30", label: "30 days" }, { value: "60", label: "60 days" }, { value: "90", label: "90 days" }, { value: "180", label: "6 months" }, { value: "", label: "Any day" }];
export const LOT_TERMS = [{ value: "", label: "Both" }, { value: "LT", label: "Long-term" }, { value: "ST", label: "Short-term" }];
export const LOT_GAINS = [{ value: "", label: "All" }, { value: "up", label: "At a gain" }, { value: "down", label: "At a loss" }];
export const LOTS_ALLOWED = { within: of(WITHIN, true), term: of(LOT_TERMS), gain: [...of(LOT_GAINS), TYPED] };
export const LOTS_FILTERS = ["q", "within", "term", "gain"] as const;
/** How many days ahead the choice reaches; null for any. */
export function daysAhead(within: string): number | null {
  const n = Number(/^(?:c:)?(\d+)$/.exec(within)?.[1]);
  return within && Number.isFinite(n) ? n : null;
}
export const inDays = (within: string): string => { const n = daysAhead(within); return n == null ? "the coming year" : n === 180 ? "6 months" : `${n} day${n === 1 ? "" : "s"}`; };
export const passesLot = (r: { name: string; term: "LT" | "ST"; gain: number }, f: LotsLook): boolean =>
  says(f.q, r.name) && (!f.term || r.term === f.term) && (f.gain === "up" ? r.gain > 0 : f.gain === "down" ? r.gain < 0 : fits(f.gain, r.gain));

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** The scale the lots turning long-term stand on: whole quarters, from the first purchase to the last day one turns. */
export function lotScale(lots: { bought: string; long_from: string }[], today: string): { from: string; to: string; ticks: { at: string; label: string; minor?: boolean }[] } {
  const q = (d: string) => Number(d.slice(0, 4)) * 4 + Math.floor((Number(d.slice(5, 7)) - 1) / 3), day = (n: number) => `${Math.floor(n / 4)}-${String((n % 4) * 3 + 1).padStart(2, "0")}-01`;
  const first = q([today, ...lots.map((l) => l.bought)].sort()[0]), last = q([today, ...lots.map((l) => l.long_from)].sort().reverse()[0]) + 1;
  return { from: day(first), to: day(last), ticks: Array.from({ length: last - first }, (_, i) => { const at = day(first + i); return { at, label: `${MONTHS[Number(at.slice(5, 7)) - 1]} ${at.slice(0, 4)}`, minor: last - first > 4 && i % 2 === 1 }; }) };
}
