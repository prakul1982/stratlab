/* Mutual fund schemes (feat207mf): the shapes the server sends for the funds list (/invest/funds), a fund's page
 * (/invest/funds/<id>) and a company's "funds that added or cut it" block (/research/fund-moves/<symbol>), and the small
 * pure helpers the pages share (unit/funds.test.mjs). Facts as filed; no buy or sell words. */

export const LAKH = 1e5;
export const CRORE = 1e7;

export type Change = "new" | "added" | "cut" | "exited" | "same" | "no_prev" | "none";

export interface FundRow {
  id: string; name: string; amc: string; category: string; sub: string | null; aum_cr: number | null; benchmark: string | null;
  risk: string | null; nav_date: string | null; r1y: number | null; r3y: number | null; r5y: number | null;
  r1y_bm: number | null; r3y_bm: number | null; r5y_bm: number | null; plans: number;
  /** no direct plan (every ETF): the returns are its only plan's */
  one_plan?: boolean;
}
export interface Coverage {
  houses: { source: string; name: string; month: string | null; prev_month: string | null; funds: number }[];
  funds: number; note: string;
}
export interface FundList {
  rows: FundRow[]; total: number; shown: number; subs: { category: string; name: string; funds: number }[];
  report: string | null; nav_read: string | null; reading: boolean; source: string; disclaimer: string; coverage: Coverage;
  usd_inr?: { rate: number; fallback: boolean } | null;
  /** Release 241: the houses and riskometers on offer with how many funds each, and for each period the funds ahead of their own index among those with both figures */
  houses?: { name: string; funds: number }[]; risks?: { name: string; funds: number }[]; against?: Record<"1" | "3" | "5", { ahead: number; of: number }>;
  /** the lowest and highest a size (₹ crore), a place against the index (points) and a return (%) reach in the funds a typed range would act on */
  holds?: { aum: number[] | null; gap: Record<"1" | "3" | "5", number[] | null>; ret: Record<"1" | "3" | "5", number[] | null> };
}
export interface FundPlan { code: string; plan: string; option: string; name: string; nav: number; date: string | null; isin: string; launch: string | null; min: number | null }
export interface ReturnRow {
  period: string; regular: number | null; direct: number | null; benchmark?: number | null;
  cat_regular?: number | null; cat_direct?: number | null; cat_regular_n?: number | null; cat_direct_n?: number | null;
  vs_bench_regular?: number | null; vs_bench_direct?: number | null; vs_cat_regular?: number | null; vs_cat_direct?: number | null;
  benchmark_regular?: number | null; benchmark_direct?: number | null;
}
export interface Holding {
  isin: string; name: string; industry: string; pct: number; symbol: string | null;
  qty?: number; value_lakh?: number | null; change?: Change; prev_qty?: number | null; prev_pct?: number | null; qty_change?: number | null; restated?: boolean;
}
export interface FundHoldings {
  source: string; house: string; month: string; as_of: string; prev_month: string | null; title: string; url: string | null;
  rows: Holding[]; exited: { isin: string; name: string; industry: string; prev_qty: number; prev_pct: number; symbol: string | null }[];
  equity_pct: number; counts: Record<string, number> | null; total_rows: number;
}
/** Everything else the fund house's monthly file gives (backend/app/mf_book.py): each group's share, its lines, what is printed under it. */
export interface BookLine {
  group: string; name: string; isin: string; note: string; qty: number | null; pct: number; value_lakh: number | null; ytm: number | null; ytc: number | null;
  maturity: string | null; prev_qty: number | null; prev_pct: number | null; is_new: boolean;
}
export type BookFact = [id: string, label: string, kind: "n" | "pct" | "time" | "lakh" | "nil", value: number | null, unit: string];
export interface FundBook {
  source: string; house: string; month: string; prev_month: string | null; title: string; as_of: string; url: string | null; whole: boolean; deriv_in: boolean; na_lakh: number | null;
  groups: { key: string; label: string; pct: number; value_lakh: number | null; lines: number; prev_pct: number | null }[];
  off: { key: string; label: string; why: string }[]; lines: BookLine[]; unlisted: string[]; facts: BookFact[];
  navs: [plan: string, start: number | null, end: number | null, paid: number | null][];
  positions: [kind: string, name: string, series: string, side: string, opened: number, now: number, margin: number | null][];
  total_lines: number; total_positions: number;
}
/** A month-end the house's page lists a file for: its address (none where no one file is known to be this fund's), and whether its holdings are here. */
export interface FundFile { month: string; url: string | null; files: number; held: boolean }
export interface FundNavs { points: [string, number][]; start: string; end: string; launch: string | null; latest: string | null; reading: boolean; failed: boolean }
export interface SameSharesRow { fund: string; id: string | null; house: string; month: string; category: string; /** points of the fund's assets in the same shares */ in_common: number; companies: number; its_companies: number }
export interface SameShares { available: boolean; month?: string; companies?: number; equity_pct?: number; read?: number; rows: SameSharesRow[]; total_rows: number; full: boolean; plan_name: string; free_rows: number; coverage: Coverage }
export interface FundPage {
  id: string; name: string; amc: string; category: string; sub: { category: string; name: string; funds: number } | null;
  benchmark: string | null; risk: string | null; risk_benchmark: string | null; aum_cr: number | null; perf_date: string | null;
  plans: FundPlan[]; returns: ReturnRow[];
  ter: { regular: number | null; direct: number | null; date: string; matched: string; history: { date: string; regular: number | null; direct: number | null }[] } | null;
  report: string | null; nav_read: string | null; in_table: boolean; one_plan?: boolean; reading: boolean; source: string; method: string; disclaimer: string;
  holdings: FundHoldings | null; book?: FundBook | null; months?: string[]; files?: FundFile[]; page?: string | null; coverage: Coverage; full: boolean; plan_name: string; free_rows: number;
  usd_inr?: { rate: number; fallback: boolean } | null;
}
export interface FundMove {
  fund: string; id: string | null; house: string; month: string; prev_month: string | null; category: string; qty: number | null;
  pct: number | null; value_lakh: number | null; change: Change; prev_qty: number | null; prev_pct: number | null; qty_change: number | null; restated?: boolean;
  by_rule?: boolean;
}
export interface FundMoves {
  symbol: string; isin?: string; available: boolean; rows: FundMove[]; counts?: Record<string, number>; held?: number; by_rule_held?: number; total_rows?: number;
  full?: boolean; plan_name?: string; free_rows?: number; coverage: Coverage;
  usd_inr?: { rate: number; fallback: boolean } | null;
}

/** "1 year", "3 years", "Since launch". */
export function periodName(p: string): string {
  if (p === "since") return "Since launch";
  const n = Number(p.replace(/y$/, ""));
  return Number.isFinite(n) ? `${n} year${n === 1 ? "" : "s"}` : p;
}

/** What a month's change in a fund's holding was, in plain words: "Added 38,168 shares", "Cut 1,200 shares", "New this month". */
export function changeWords(c: Change | undefined, qtyChange?: number | null): string {
  const n = qtyChange == null ? "" : Math.abs(Math.round(qtyChange)).toLocaleString("en-IN");
  switch (c) {
    case "new": return "New this month";
    case "exited": return "No longer held";
    case "added": return n ? `Added ${n} shares` : "Added shares";
    case "cut": return n ? `Cut ${n} shares` : "Cut shares";
    case "same": return "Same shares";
    case "no_prev": return "No month before read";
    default: return "–";
  }
}

/** The sign of a change, for its colour: more shares green, fewer red, the same plain. */
export function changeSign(c: Change | undefined): number {
  return c === "added" || c === "new" ? 1 : c === "cut" || c === "exited" ? -1 : 0;
}

/** "Nov 2026" for a month-end day. */
export function monthName(day: string | null | undefined): string {
  if (!day) return "–";
  const d = new Date(`${day.slice(0, 10)}T00:00:00Z`);
  return Number.isNaN(d.getTime()) ? day : d.toLocaleDateString("en-IN", { month: "short", year: "numeric", timeZone: "UTC" });
}

/** A sentence of a company's counts: "8 funds held it at the end of Nov 2026: 3 added shares, 2 cut, 1 new, 1 left it." */
export function movesLine(counts: Record<string, number> | undefined, held: number | undefined, month: string | null): string {
  if (!counts || !held && !counts.exited) return "";
  const parts = [counts.added ? `${counts.added} added shares` : "", counts.cut ? `${counts.cut} cut shares` : "",
    counts.new ? `${counts.new} new` : "", counts.same ? `${counts.same} unchanged` : "", counts.exited ? `${counts.exited} no longer hold it` : ""].filter(Boolean);
  const head = `${held ?? 0} fund${held === 1 ? "" : "s"} held it at the end of ${monthName(month)}`;
  return parts.length ? `${head}: ${parts.join(", ")}.` : `${head}.`;
}

/** The funds counted apart: "14 index and arbitrage funds hold it too; their shares move with the money in the fund, not a view of the company." */
export function byRuleLine(n: number | undefined): string {
  return n ? `${n} index ${n === 1 ? "or arbitrage fund holds" : "and arbitrage funds hold"} it too; ${n === 1 ? "its" : "their"} shares move with the money in the fund, not with a view of the company.` : "";
}

/** The fold's name: "Index and arbitrage funds (48 hold it, 2 sold all of it)". */
export function ruleSummary(all: number, held: number | undefined): string {
  const out = held == null ? 0 : Math.max(0, all - held);
  return `Index and arbitrage funds (${out ? `${all - out} hold it, ${out} sold all of it` : all})`;
}

/** Which fund houses the counts are of, said beside them (a few houses are read, so a count is never the whole market's): "StratLab reads
 *  DSP, PPFAS and Tata funds so far, so other funds that hold it aren't counted." */
export function housesLine(houses: { name: string; month?: string | null }[] | undefined): string {
  const names = (houses ?? []).filter((h) => h.month).map((h) => h.name).sort();
  if (!names.length) return "";
  const list = names.length === 1 ? names[0] : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
  return `StratLab reads ${list} funds so far, so other funds that hold it aren't counted.`;
}

/** Rupees from crore and from lakh. */
export const fromCrore = (cr: number | null | undefined) => (cr == null ? null : cr * CRORE);
export const fromLakh = (lakh: number | null | undefined) => (lakh == null ? null : lakh * LAKH);

/** "about $18.2B" beside a rupee figure, at the day's rate. */
export function aboutUsdBig(inr: number | null | undefined, rate: number | null | undefined): string {
  if (inr == null || !rate || !Number.isFinite(inr)) return "";
  const usd = inr / rate;
  const a = Math.abs(usd);
  const t = a >= 1e9 ? `$${(a / 1e9).toFixed(1)}B` : a >= 1e6 ? `$${(a / 1e6).toFixed(1)}M` : a >= 1e3 ? `$${(a / 1e3).toFixed(0)}k` : `$${a.toFixed(0)}`;
  return `about ${t}`;
}

/** Each plan's growth option first: the NAV a fund's page leads with. */
export function leadPlan(plans: FundPlan[], plan: "direct" | "regular"): FundPlan | null {
  const mine = plans.filter((p) => p.plan === plan);
  return mine.find((p) => /growth/i.test(p.option)) ?? mine[0] ?? null;
}
