import type { TaxInputs } from "../components/TaxIncome";
import type { Units } from "../components/TaxUnits";
import type { UsYear } from "../components/UsTaxCard";
import type { FiledView } from "../components/FiledReturn";
import type { TaxSale } from "./taxPicture";
/* What GET /tax sends the capital gains tax report, and the few words made from it that more than one part of the page says. */

export type Bucket = { key: string; label: string; rate: number | null; gains: number; after_setoff: number; exempt: number; taxable: number; tax: number; slab?: boolean };
export type Sale = TaxSale;
export type Side = { gains: number; losses: number; net: number; sales: number };
export type Leg = { pnl: number; turnover: number; trades: number };
export type Segment = {
  seg: "fno" | "commodity" | "currency"; label: string; trades: number; pnl: number; charges: number; stt: number; net: number;
  turnover: number; turnover_contract: number; first: string; last: string; options: Leg; futures: Leg; by: ({ u: string } & Leg)[];
};
export type Business = { segments: Segment[]; pnl: number; charges: number; net: number; turnover: number; turnover_contract: number; trades: number };
export type Inputs = TaxInputs;
export type Total = {
  available: boolean; reason?: string; regime: "new" | "old"; inputs: Inputs; total: number;
  parts: { capital_gains: number; intraday: number; fno: number; other: number };
  slab_tax: number; special_tax: number; rebate: number; surcharge: number; surcharge_rate: number; cess: number;
  income: { normal: number; special: number; total: number; salary: number; standard_deduction: number; deductions: number; business?: number; intraday?: number };
  carry_forward: { speculative: number; business: number }; steps: string[]; lines: { label: string; amount: number; kind: string }[];
  notes?: string[]; confirmed?: boolean; source?: string | null;
  /** from FY 2026-27, the Income-tax Act, 2025's numbers for the sections it renumbers ({"111A": "196"}), LIVE9B-018 */
  sections?: Record<string, string> | null;
  /** as the return rounds them: total income (section 288A) and the tax on it (section 288B), DH-004 */
  rounded?: { income: number; tax: number } | null;
  /** intraday and business losses of earlier years: what was brought in, used and is left (capital losses are the year's own list) */
  brought_forward?: { fy: number; kind: "speculative" | "business"; amt: number; used: number; left: number; filed?: number }[];
};
/** The year being filed as one figure with the interest (Pro: it needs Tax tools' payments), DH-003. */
export type Payable = { fy: number; locked: boolean; plan?: string; total?: number; due?: string; on?: string; past_due?: boolean; balance?: number; refund?: number; tds?: number; tcs?: number; advance?: number; self_assessment?: number;
  interest_234a?: number; interest_234b?: number; interest_234c?: number; fee_234f?: number; return_needed?: boolean; income?: number; exempt?: number;
  /** whether a return is needed by the law's tests these figures can answer (backend return_duty): never a flat "No" */
  return?: { answer: "yes" | "loss" | "income_only" | null; text: string | null } | null; interest_held?: boolean };
export type Year = {
  fy: number; label: string; stcg: Side; ltcg: Side; foreign?: { st: Side; lt: Side; count: number } | null; exempt_old: number | null; exemption: { limit: number; used: number; left: number };
  buckets: Bucket[]; steps: string[]; tax: number; tax_with_cess: number; carry_forward: { st: number; lt: number };
  losses?: { st: number; lt: number }; brought_forward?: { fy: number; label: string; kind: "st" | "lt"; amt: number; used: number; left: number; filed?: number }[];
  /** tax106: the filed return whose losses carried forward reach this year */
  filed_return?: { fy: number; label: string; applied_here: boolean } | null;
  intraday: { count: number; buy: number; sell: number; pnl: number; turnover: number; stt?: number; stt_estimated?: boolean }; gf_missing: number; gf_applied: number; count: number; rows: Sale[];
  business: Business; total: Total; inputs: Inputs; other_regime: RegimeSum | null; filing: string[]; turnover: number;
  mutual_funds?: MfYear | null;
  /** dividends of the year that exist but are not in the total (estimated ones are left out until included in Tax tools), LIVE1B-029 */
  dividends_left_out?: number;
  units?: Units | null;
  us?: UsYear;
  /** sales of the year with no purchase in the files: their gain isn't in the tax (Release 225) */
  not_counted?: { sales: number; keys: string[] } | null;
};
/** What a year's tax is under one regime, line by line. */
export type RegimeSum = { regime: "new" | "old"; total: number; slab_tax?: number; special_tax?: number; rebate?: number; surcharge?: number; surcharge_rate?: number; cess?: number };
/** Mutual fund sales from the Money space, already in the rows and buckets above; this is their summary. */
export type MfYear = { count: number; gain: number; equity: number; slab: number; other_lt: number; dividends: number };
export type Lot = { key: string; bought: string; qty: number; cost: number; cost_each: number | null; price: number; value: number; loss: number; loss_pct: number | null; days: number; term: "ST" | "LT"; long_from: string | null; bonus: boolean };
export type Report = {
  years: Year[]; current_fy: number; names: Record<string, { symbol: string; name: string; isin: string; listed: boolean }>;
  below_cost: { rows: Lot[]; unpriced: number; open: number; st: number; lt: number };
  unmatched_sales: { key: string; qty: number; first: string }[]; holdings_check: { key: string; files: number; holdings: number }[];
  pre_2018: string[]; fmv: Record<string, { value: number | null; source: "yours" | "your file" | "looked up" | null }>;
  kinds?: Record<string, string>; unit_notes?: string[];
  rules: string[]; notes: string[]; disclaimer: string; files: { name: string; broker: string; kind: string; trades: number; at: string }[];
  updated_at: string | null; trades: number; business_lines: number; prices: boolean; prices_at: string | null; max_trades: number;
  /** Companies whose bonuses and splits couldn't be read yet (RC3M-006): their lots may be counted in the wrong shares. */
  corp_left?: number;
  mf?: { allowed: boolean; count: number; plan: string };
  us_trades?: number; not_counted?: number;
  payable?: Payable | null;
  /** tax106: the filed returns confirmed, with their losses carried forward */
  filed?: FiledView;
};

export const REGIME = { new: "New regime", old: "Old regime" } as const;
/** A tax rate in words: "12.5%", or "Slab" where it is the person's own. */
export const rateText = (r: number | null, slab?: boolean) => (r == null || slab ? "Slab" : `${+(r * 100).toFixed(2)}%`);

/** Release 225 (P1-9): sales with no purchase in the files, in one sentence: beside the upload and beside the year's tax. */
export const notCounted = (n: number) => `${n.toLocaleString("en-IN")} sale${n === 1 ? "" : "s"} not counted: we don't have ${n === 1 ? "its" : "their"} purchase.`;

/** A line's section numbers as the year's Act numbers them: "section 196 (111A before)" from FY 2026-27, so the page names a section
 *  one way, not the 1961 numbers in its tables beside a note that they changed (LIVE9B-018). Unchanged for an earlier year. */
export function actSections(text: string, map: Record<string, string> | null | undefined): string {
  if (!map || !/\bsections?\b/i.test(text)) return text;
  return text.replace(/\b(\d{2,3}[A-Z]{0,3})\b/g, (m) => (map[m] ? `${map[m]} (${m} before)` : m));
}

/** " · and 1 mutual fund sale from your CAS on Mutual funds" when the report counts fund sales (they come from there, not the files). */
export function fundSalesLine(mf: Report["mf"]): string {
  return mf?.allowed && mf.count > 0 ? ` · and ${mf.count.toLocaleString("en-IN")} mutual fund sale${mf.count === 1 ? "" : "s"} from your CAS on Mutual funds` : "";
}

/** DH-005: the year's losses (and those brought in) are lines too, so each column adds up to the net shown under it. */
/** What an estimate with no income entered says beside it. With nothing else earned the sales themselves fall in the income that is not taxed, so
 * the total read ₹0 over "Tax on these sales ₹18,063" with nothing said (31 Dec 2026): the reason, and what they cost once other income uses that up. */
export function incomeMissing(y: { tax_with_cess: number; total: { available: boolean; total?: number | null } }, money: (n: number) => string): string {
  const now = y.total.available ? y.total.total ?? 0 : y.tax_with_cess;
  if (Math.round(now) >= Math.round(y.tax_with_cess)) return "The tax is on your sales alone until you add it.";
  return `With nothing else earned, ${now >= 0.5 ? "part of your gain falls" : "your gain falls"} in the income that is not taxed. Once your salary or other income uses that up, the tax on these sales is about ${money(Math.round(y.tax_with_cess))}.`;
}

export function lossLines(y: Year): Bucket[] {
  const line = (key: string, label: string, lost: number, left: number): Bucket => ({ key, label, rate: null, gains: -lost, after_setoff: -left, exempt: 0, taxable: 0, tax: 0, slab: true });
  return [...(y.losses?.st ? [line("loss_st", "Short-term losses this year", y.losses.st, y.carry_forward.st)] : []), ...(y.losses?.lt ? [line("loss_lt", "Long-term losses this year", y.losses.lt, y.carry_forward.lt)] : []),
    ...(y.brought_forward ?? []).map((p) => line(`bf_${p.fy}_${p.kind}`, `${p.kind === "st" ? "Short" : "Long"}-term loss brought forward from ${p.label}`, p.amt, p.left))];
}

/** Every loss brought into the year from earlier ones, capital, intraday and business alike, oldest first: an intraday loss used against the year's
 *  profit was in the tax and in its steps, but not in the list of what was used and what is left. */
export function lossesBrought(y: { brought_forward?: Year["brought_forward"]; total?: Pick<Total, "brought_forward"> | null }): { key: string; name: string; fy: number; amt: number; used: number; left: number }[] {
  const names = { st: "Short-term loss", lt: "Long-term loss", speculative: "Intraday loss", business: "F&O, commodity and currency loss" };
  return [...(y.brought_forward ?? []), ...(y.total?.brought_forward ?? [])].sort((a, b) => a.fy - b.fy)
    .map((p) => ({ key: `${p.fy}-${p.kind}`, name: `${names[p.kind]}, FY ${p.fy}-${String((p.fy + 1) % 100).padStart(2, "0")}`, fy: p.fy, amt: p.amt, used: p.used, left: p.left }));
}

/** What the year's next payment is worked out from: Tax tools' own answer for the year (GET /money/advance-tax). */
export type AdvanceYear = { fy: number; as_of: string; locked?: boolean; remind_plan?: string; threshold: number; tds_ask?: { salary: number; tax: number } | null; inputs?: { tds: number; lines?: { amount: number }[]; paid: { amount: number }[] };
  schedule?: { due: boolean; next: number | null; paid: number; tds: number; tcs?: number; instalments: { n: number; date: string; label: string; to_pay: number; pct: number }[] };
  plain?: { tax: number; due: boolean; rows: { date: string; label: string; pct: number; amount: number }[] } };
/** The next tax date of a year still running: its own amount after what is paid on Pro, the date's share of the year's tax on the other plans. Null when the year has none left. */
export function nextPayment(a: AdvanceYear | null): { date: string; amount: number; by: string; share?: number; paid?: number; ask?: boolean } | null {
  if (!a) return null;
  const s = a.schedule, now = s?.next != null ? s.instalments[s.next] : undefined;
  if (s) return s.due && now ? { date: now.date, by: now.label, amount: now.to_pay, paid: s.paid, ask: !!a.tds_ask } : null;
  const ahead = a.plain?.due ? a.plain.rows.find((r) => r.date >= a.as_of.slice(0, 10)) : undefined;
  return ahead ? { date: ahead.date, by: ahead.label, amount: ahead.amount, share: ahead.pct } : null;
}
/** The taxes paid for a year, in all and in how many entries, for the box that holds them. */
export function paidSaid(a: AdvanceYear | null): { amount: number; n: number } | null {
  if (!a?.inputs) return null;
  const all = [...(a.inputs.tds > 0 ? [{ amount: a.inputs.tds }] : []), ...(a.inputs.lines ?? []), ...a.inputs.paid];
  return { amount: all.reduce((x, r) => x + r.amount, 0), n: all.length };
}
