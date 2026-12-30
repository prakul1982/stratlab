import { inr } from "./format";
import { TYPED } from "./viewState";
import { fits, type CustomSpec } from "../components/viz/chips";
import type { TaxInputs } from "../components/TaxIncome";
import type { Standing } from "../components/TaxesPaid";
import type { PaidYear } from "./advanceTax";

/* Tax tools: what the server sends, and how the page chooses, orders and lays it out (Release 246, page 61; the approved design, 30 Dec 2026). Every figure is the server's. */

// ---------- what the server sends ----------
export type Company = {
  symbol: string; name: string; country: "IN" | "US"; count: number; amount: number; amount_usd: number | null; tds_file: number | null;
  first: string; last: string; tds_expected?: number; over_threshold?: boolean; withheld_usd?: number; withheld?: number;
};
export type DivYear = {
  fy: number; label: string; total: number; india_total: number; us_total: number; count: number; companies_count: number; unpriced: number; taxed: boolean;
  tds: { threshold: number | null; rate: number; section: string; note?: string | null; expected: number; companies_over: number; in_file: number | null };
  us: { gross_usd: number; gross: number; rate: number; withheld_usd: number; withheld: number } | null;
  companies: Company[]; locked: boolean; source: "files" | "estimated" | "none"; include: boolean; include_saved: boolean; estimate_total: number | null; ais_note?: string | null;
};
export type Ahead = { symbol: string; ex_date: string; label: string | null; qty: number; per_share: number; currency: string; amount: number };
export type Dividends = {
  years: DivYear[]; current_fy: number; files: { name: string; source: string; rows: number; at: string }[]; updated_at: string | null;
  ahead: Ahead[];
  ahead_total: number; usd_inr: number | null; as_of: string; assumptions: string[]; locked: boolean;
  /** Held stocks whose declared dividends are still being read (the estimate leaves them out until then). */
  checking?: number;
};
export type DueDate = { n: number; date: string; pct: number; label: string };
export type Instalment = DueDate & {
  base: number; required: number; paid: number; short: number; to_pay: number; interest_234c: number; interest_if_missed: number; months: number;
  tolerated: boolean; status: "passed" | "next" | "later";
};
export type Schedule = {
  fy: number; label: string; tax: number; tds: number; tcs?: number; net: number; due: boolean; threshold: number; instalments: Instalment[]; next: number | null; paid: number;
  interest_234c: number; b234: { applies: boolean; paid: number; ninety_pct: number; short: number; months: number; until: string; interest: number;
    self_assessment?: number; unpaid?: number; fully_paid?: boolean; to_today?: boolean }; steps: string[];
};
/** A past year's tax with what's paid taken off and the interest added, as one figure (DH-003). */
export type Payable = {
  fy: number; label: string; tax: number; tds: number; advance: number; self_assessment: number; balance: number; refund: number;
  interest_234a: number; interest_234b: number; interest_234c: number; fee_234f: number; total: number; due: string; on: string; past_due: boolean;
  return_needed?: boolean; income?: number; exempt?: number; return?: { answer: string | null; text: string | null } | null; interest_held?: boolean;
  lines: { label: string; amount: number }[];
};
export type Advance = {
  fy: number; label: string; dates: DueDate[]; remind: boolean; locked: boolean; as_of: string; assumptions: string[]; threshold: number; current_fy: number;
  /** the reminders are the money calendar's, on Basic (DP2-004) */
  remind_locked?: boolean; remind_plan?: string;
  /** nothing entered for the year: no figure is a verdict (Release 236) */
  empty?: boolean; schedule?: Schedule; inputs?: PaidYear; dividends_in_estimate?: number; dividend_tds?: number; income_saved?: boolean; tds_ask?: { salary: number; tax: number } | null;
  /** tax106: the estimated tax less every tax paid, as still to pay or refund due */
  standing?: Standing; sources?: Record<string, string>;
  payable?: Payable | null; return_due?: string; audit?: boolean;
  /** a year before the one shown still owes tax (DH-020) */
  owed?: { fy: number; label: string; total: number; balance: number; due: string }; opened_on_owed?: boolean;
  /** Release 246: what the year is worked out on (the tax report's own boxes; the regime asked for when it is a look at the other one), and its tax by what it is on */
  income?: TaxInputs; parts?: TaxParts | null;
  /** every plan: the shares of the tax report's total by each date (DH-021) */
  plain?: { tax: number; due: boolean; rows: (DueDate & { amount: number })[] };
};
export type LtLot = { key: string; bought: string; qty: number; cost: number; price: number; value: number; gain: number; grandfathered: boolean; bonus: boolean; text: string };
export type SoonLot = LtLot & { long_from: string; days_left: number; window: number };
export type BelowLot = { key: string; bought: string; qty: number; cost: number; price: number; value: number; loss: number; loss_pct: number | null; days: number; term: "ST" | "LT"; long_from: string | null };
export type Ltcg = {
  fy: number; label: string; as_of: string; exemption: { limit: number; used: number; left: number; realised_lt_net: number; realised_st_net: number; realised_us_lt_net?: number; realised_us_st_net?: number };
  /** null while locked: a locked figure is no figure, never a false 0 (DP2-003) */
  open_lt: { lots: number; gains: number; losses: number; with_gain: number } | null; soon_counts: Record<string, number> | null; long: LtLot[]; soon: SoonLot[];
  unpriced: number; facts: string[]; locked: boolean; below_cost: { rows: BelowLot[]; unpriced: number; open: number; st: number; lt: number };
  names: Record<string, { symbol: string; mf?: boolean }>; prices: boolean; trades: number;
};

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

const DAYS = (d: string) => Date.parse(`${d.slice(0, 10)}T00:00:00Z`) / 864e5, FULL = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
/** "15 December": a due date in a heading, whose year is said beside it. */
export const dayInWords = (d: string) => `${Number(d.slice(8, 10))} ${FULL[Number(d.slice(5, 7)) - 1]}`;

export type DateState = "done" | "short" | "passed" | "next" | "ahead";
/** What a due date stands at. Only a date whose payments are known can be done or short. */
export function dateState(r: { status: string; short?: number; tolerated?: boolean }, known: boolean): DateState {
  if (r.status === "next") return "next";
  if (r.status !== "passed") return "ahead";
  return !known ? "passed" : Math.round(r.short ?? 0) > 0 && !r.tolerated ? "short" : "done";
}
export const STATE_NAME: Record<DateState, string> = { done: "Done", short: "Short", passed: "Passed", next: "Next", ahead: "Ahead" };

// ---------- dividends ----------
export const DIVIDEND_VIEW = { q: "", market: "", cut: "", amount: "", sort: "amount", cols: "" };
export type DividendLook = typeof DIVIDEND_VIEW;
export const MARKETS = [{ value: "", label: "India and US" }, { value: "IN", label: "India" }, { value: "US", label: "US" }];
export const CUTS = [{ value: "", label: "Any" }, { value: "yes", label: "Tax cut from it" }, { value: "no", label: "No tax cut" }];
export const AMOUNTS = [{ value: "", label: "Any" }, { value: "c:1000..", label: "₹1,000 or more" }, { value: "c:5000..", label: "₹5,000 or more" }, { value: "c:10000..", label: "₹10,000 or more" }];
export const DIVIDEND_SORTS = [{ value: "amount", label: "Largest first" }, { value: "tds", label: "Most tax cut" }, { value: "last", label: "Paid last" }, { value: "name", label: "Name" }];
const of = (o: { value: string }[], typed = false) => [...o.map((x) => x.value), ...(typed ? [TYPED] : [])];
export const DIVIDEND_ALLOWED = { market: of(MARKETS), cut: of(CUTS), amount: of(AMOUNTS, true), sort: of(DIVIDEND_SORTS) };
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
export const LOTS_VIEW = { q: "", within: "90", term: "", gain: "", cols: "", long: "" };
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

/** How much of the twelve months (and a day) a lot has been held: the days gone and the days left before it is long-term. */
export function heldSoFar(r: { bought: string; long_from: string; days_left: number }): { gone: number; left: number } {
  const all = Math.max(1, DAYS(r.long_from) - DAYS(r.bought)), left = Math.min(all, Math.max(0, r.days_left));
  return { gone: all - left, left };
}
/** Beside "still to pay": the return's own rounding (to ₹10), or, where the payable figure is another one, why: it asks the late fee in full while the extra
 *  tax paid comes back as a refund. "" when the two are the same rupee. */
export const roundedSaid = (st: Pick<Standing, "status" | "amount" | "fee">, rounded: number | null | undefined, money: (n: number) => string): string => {
  if (st.status !== "to_pay" || rounded == null || Math.round(rounded) === Math.round(st.amount)) return "";
  return Math.abs(rounded - st.amount) <= 10 ? `${money(rounded)} as the return rounds it` : st.fee > 0 && rounded > st.amount ? "after the extra tax you paid; Payable now asks the late fee in full" : "";
};
