/** A screen's backtest (Release 241, picture 73): what the server answers, the settings as they are sent, and the sums behind the page's pictures. Pure, with
 * unit tests (unit/screenbt241). */
import { parseCustom } from "../components/viz/chips";
import type { Region } from "./research";
import type { DemergerSaid } from "../components/DemergerNote";

export type Every = "week" | "month" | "quarter" | "half" | "year" | "days";
export interface BtLimits { per_day: number | null; years: number | null; quarterly: boolean }
export interface BtPlan {
  limits: BtLimits; used: number; left: number | null; plan: string; testable: string[]; rank_extra: Record<string, string>; universe: number; default_cap: number; max_cap: number;
  max_gap: number; max_shift: number; /** the first and last day held, by market */ days: Record<Region, { from: string; to: string }>; caveats: string[]; lag_days: number;
}
export interface BtCheck { id: string; title: string; status: "pass" | "warn" | "fail" | "skip"; detail: string; data?: Record<string, any> }  // eslint-disable-line @typescript-eslint/no-explicit-any
export interface BtHolding { date: string; signal: string; matches: number; cash: number; value: number; cost: number; holdings: [string, number][]; entered: string[]; exited: string[] }
export interface BtCompany { symbol: string; name: string; times: number; share: number; weight: number; first: string; last: string; pnl: number; costs: number; held: boolean }
export interface BtResult {
  spec: { region: Region; formula: string; every: Every; gap: number | null; shift: number; from: string | null; to: string | null; cap: number; years: number; rank_by: string; rank_desc: boolean; capital: number; brokerage: number; slip: number };
  range: { from: string; to: string; unseen_from: string };
  stats: {
    capital: number; end: number; ret: number; cagr: number | null; mdd: number; vol: number | null; turnover: number | null; costs: number; tax: number | null; kept: number; kept_cagr: number | null;
    bench_ret: number; bench_cagr: number | null; bench_mdd: number; bench_vol: number | null; years: number; closed: number; open: number; rebalances: number; avg_held: number | null; empty: number;
    all_n: number; all_ret?: number; all_cagr?: number | null; all_mdd?: number; all_vol?: number | null; gross_ret: number; changed: number | null;
  };
  series: { t: string[]; equity: number[]; bench: number[]; gross: number[]; all?: number[]; equity_low: number[]; bench_low: number[]; gross_low: number[]; all_low?: number[] };
  months: [string, number, number][]; companies: BtCompany[]; no_price: { unread: string[]; later: [string, string, string | null][] };
  bench: { name: string; kind: string }; costs: { key: string; label: string; amount: number }[]; tax: { amount: number | null; note: string; steps: string[]; years: unknown[] };
  holdings: BtHolding[]; names: Record<string, string>;
  data: { universe: number; read: number; as_of: string; lag_days: number; fund_fields: string[]; indicators: string[] };
  verdict: { verdict: string; headline: string; summary: string; checks: BtCheck[]; passed: number; total: number };
  caveats: string[]; took: number; demerger_note?: DemergerSaid | null;
}

/** The settings as the page keeps them: "" is the market's or the plan's own default. */
export const SETTINGS = { every: "month", hold: "30", rank: "traded_value", order: "high", period: "", on: "0", money: "", fee: "", slip: "0.05" };
export type Settings = typeof SETTINGS;

/** A fixed step or what was typed under "Custom…", as a number. */
export const numberOf = (v: string, fallback: number): number => { const c = parseCustom(v); if (c?.kind === "number") return c.n; const n = Number(v); return v && Number.isFinite(n) ? n : fallback; };

/** The years a test looks back when nothing is picked: ten where the plan has no limit, else five or what the plan gives. */
export const planYears = (l: BtLimits | undefined): number => (!l ? 5 : l.years == null ? 10 : Math.min(5, l.years));

/** The oldest day a typed period may start on: as far as the prices go, or as far back as the plan tests. */
export function firstDay(days: { from: string; to: string }, years: number | null): string {
  if (years == null) return days.from;
  const d = new Date(`${days.to}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() - Math.floor(years * 365.25));
  const own = d.toISOString().slice(0, 10);
  return own > days.from ? own : days.from;
}

/** The request for a run. A rank the screen has no field for (another formula's) falls back to the traded value. */
export function bodyOf(s: Settings, ctx: { region: Region; formula: string; name?: string; limits?: BtLimits; ranks: string[] }) {
  const gap = parseCustom(s.every), days = parseCustom(s.period), india = ctx.region === "IN";
  return {
    region: ctx.region, formula: ctx.formula, name: ctx.name ?? "",
    every: (gap?.kind === "number" ? "days" : s.every) as Every, gap: gap?.kind === "number" ? gap.n : null, shift: numberOf(s.on, 0), cap: numberOf(s.hold, 30),
    ...(days?.kind === "dates" ? { from_day: days.from, to_day: days.to } : { years: numberOf(s.period, planYears(ctx.limits)) }),
    rank_by: ctx.ranks.includes(s.rank) ? s.rank : "traded_value", rank_desc: s.order !== "low",
    capital: numberOf(s.money, india ? 1_000_000 : 10_000), brokerage: numberOf(s.fee, india ? 20 : 0), slip: numberOf(s.slip, 0.05),
  };
}

const EVERY: Record<Exclude<Every, "days">, string> = { week: "every week", month: "every month", quarter: "every quarter", half: "twice a year", year: "once a year" };
/** "every month", "every 45 days", with the days later when the rebalance isn't on the period's first trading day. */
export function everyWords(x: { every: Every; gap: number | null; shift: number }): string {
  const each = x.every === "days" ? (x.gap === 1 ? "every trading day" : `every ${x.gap} days`) : EVERY[x.every];
  return x.shift ? `${each}, ${x.shift} trading day${x.shift === 1 ? "" : "s"} in` : each;
}

export interface HeldRow { symbol: string; name: string; times: number; /** first and last rebalance of each unbroken stay */ runs: [number, number][]; weights: Map<number, number> }
/** The companies the basket held, those held longest first, each with the rebalances it was in. */
export function heldRows(holdings: BtHolding[], names: Record<string, string>): HeldRow[] {
  const by = new Map<string, HeldRow>();
  holdings.forEach((h, i) => {
    for (const [s, w] of h.holdings) {
      const r: HeldRow = by.get(s) ?? { symbol: s, name: names[s] ?? s, times: 0, runs: [], weights: new Map() };
      const last = r.runs[r.runs.length - 1];
      if (last && last[1] === i - 1) last[1] = i; else r.runs.push([i, i]);
      r.times += 1; r.weights.set(i, w); by.set(s, r);
    }
  });
  return [...by.values()].sort((a, b) => b.times - a.times || a.runs[0][0] - b.runs[0][0] || a.symbol.localeCompare(b.symbol));
}

const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** The dates over the held grid, as many as fit: months with the year where one starts, or the day itself when a month has several rebalances and there is room. */
export function gridMarks(dates: string[], cell: number): { i: number; text: string }[] {
  if (!dates.length) return [];
  const months = new Set(dates.map((d) => d.slice(0, 7)));
  if (months.size > 18 || new Set(dates.map((d) => d.slice(0, 4))).size > 3) {         // a long test: each year at its first rebalance, where there is room
    const starts = dates.flatMap((d, i) => (i && d.slice(0, 4) === dates[i - 1].slice(0, 4) ? [] : [{ i, text: d.slice(0, 4) }]));
    if (starts.length > 1 && (starts[1].i - starts[0].i) * cell < 42) starts.shift();       // a test that starts late in a year: the next year is named, not that one
    let at = -Infinity;
    return starts.filter((s) => { const x = s.i * cell; if (x < at || (dates.length - s.i) * cell < 30) return false; at = x + 42; return true; });
  }
  const daily = months.size < dates.length, out: { i: number; text: string }[] = [];
  const wide = daily && cell >= 50;
  let at = -Infinity, year = "";
  dates.forEach((d, i) => {
    const m = MON[Number(d.slice(5, 7)) - 1], y = d.slice(0, 4), text = `${wide ? `${Number(d.slice(8, 10))} ` : ""}${m}${y !== year ? ` ${y}` : ""}`;
    const x = i * cell, need = text.length * 7 + 14;
    if (x < at || (dates.length - i) * cell < text.length * 7) return;
    if (daily && !wide && i && d.slice(0, 7) === dates[i - 1].slice(0, 7)) return;     // a month is named at its first rebalance
    out.push({ i, text }); at = x + need; year = y;
  });
  return out;
}

export interface YearRow { y: string; a: number; b: number }
/** The calendar years, from the months' own changes when the check has none. */
export function yearRows(r: BtResult): YearRow[] {
  const years = r.verdict.checks.find((c) => c.id === "excess")?.data?.years as Record<string, [number, number]> | undefined;
  if (years && Object.keys(years).length) return Object.entries(years).map(([y, [a, b]]) => ({ y, a, b }));
  const by = new Map<string, [number, number]>();
  for (const [m, a, b] of r.months) { const y = m.slice(0, 4), g = by.get(y) ?? [1, 1]; by.set(y, [g[0] * (1 + a / 100), g[1] * (1 + b / 100)]); }
  return [...by].map(([y, [a, b]]) => ({ y, a: (a - 1) * 100, b: (b - 1) * 100 }));
}

/** The line drawn for a choice of figure: the account's value, its change since the first day in %, or how far under its own high it stood. */
export function lineOf(r: BtResult, id: "equity" | "gross" | "bench" | "all", show: string): number[] | null {
  const v = r.series[id];
  if (!v) return null;
  return show === "fall" ? r.series[`${id}_low`] ?? null : show === "change" ? v.map((x) => (x / r.stats.capital - 1) * 100) : v;
}
