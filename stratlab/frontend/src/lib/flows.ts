import { fits } from "../components/viz/chips";
import type { CashPoint } from "./positioning";

/* What the Flows page's picture and table work out from the recorded days (Release 241): which days match, days added into weeks and months, the running
 * total, and the days in a sentence. Figures in ₹ crore. */

export type FlowKind = "all" | "fsold" | "fbought" | "isold" | "ibought" | "bought" | "sold" | "covered" | "short";
export const FLOW_KINDS: { value: FlowKind; label: string }[] = [
  { value: "all", label: "Every day" }, { value: "fsold", label: "Foreign funds sold" }, { value: "fbought", label: "Foreign funds bought" }, { value: "isold", label: "Indian funds sold" }, { value: "ibought", label: "Indian funds bought" },
  { value: "bought", label: "Both bought" }, { value: "sold", label: "Both sold" }, { value: "covered", label: "Indian funds bought all that foreign funds sold" }, { value: "short", label: "Foreign funds sold more than Indian funds bought" },
];

const f = (p: CashPoint) => p.fii ?? 0, d = (p: CashPoint) => p.dii ?? 0;
const IS: Record<FlowKind, (p: CashPoint) => boolean> = {
  all: () => true, fsold: (p) => f(p) < 0, fbought: (p) => f(p) > 0, isold: (p) => d(p) < 0, ibought: (p) => d(p) > 0, bought: (p) => f(p) > 0 && d(p) > 0, sold: (p) => f(p) < 0 && d(p) < 0,
  covered: (p) => f(p) < 0 && d(p) >= -f(p), short: (p) => f(p) < 0 && d(p) < -f(p),
};
/** A day is kept when it is of the kind asked for and either side's net, bought or sold, is of the size asked for: at least a step, or a range typed under
 * "Custom…" ("" and "0": any). */
export const flowMatch = (p: CashPoint, kind: FlowKind, net: string) => IS[kind](p) && (!net || net === "0" || fits(net, Math.abs(f(p))) || fits(net, Math.abs(d(p))));

export type FlowStep = "day" | "week" | "month";
export interface FlowRow { /** the last day in it */ day: string; /** the first */ first: string; days: number; fii: number | null; dii: number | null; both: number | null; /** added up from the first day shown to here */ sumF: number; sumI: number }

const monday = (iso: string) => { const t = new Date(`${iso.slice(0, 10)}T00:00:00Z`); t.setUTCDate(t.getUTCDate() - ((t.getUTCDay() + 6) % 7)); return t.toISOString().slice(0, 10); };
/** Days (oldest first) added into weeks or months, each with the running total. A side with no figure in the whole step stays empty. */
export function flowRows(points: CashPoint[], step: FlowStep): FlowRow[] {
  const key = (p: CashPoint) => (step === "day" ? p.day : step === "week" ? monday(p.day) : p.day.slice(0, 7));
  const out: FlowRow[] = [];
  let last = "", a = 0, b = 0;
  const add = (x: number | null, y: number | null) => (y == null ? x : (x ?? 0) + y);
  for (const p of points) {
    a += f(p); b += d(p);
    const k = key(p), row = out[out.length - 1];
    if (row && k === last) { row.day = p.day; row.days += 1; row.fii = add(row.fii, p.fii); row.dii = add(row.dii, p.dii); row.sumF = a; row.sumI = b; }
    else out.push({ day: p.day, first: p.day, days: 1, fii: p.fii ?? null, dii: p.dii ?? null, both: null, sumF: a, sumI: b });
    last = k;
  }
  for (const r of out) r.both = r.fii == null || r.dii == null ? null : r.fii + r.dii;
  return out;
}

export interface FlowFacts { n: number; fii: number; dii: number; sold: number; covered: number; most: CashPoint | null; least: CashPoint | null; run: { n: number; sold: boolean } | null }
export function flowFacts(points: CashPoint[]): FlowFacts {
  const has = points.filter((p) => p.fii != null), sold = has.filter((p) => p.fii! < 0);
  let run = 0; const last = has[has.length - 1];
  for (let i = has.length - 1; i >= 0 && last?.fii && Math.sign(has[i].fii!) === Math.sign(last.fii); i--) run++;
  return { n: has.length, fii: points.reduce((n, p) => n + f(p), 0), dii: points.reduce((n, p) => n + d(p), 0), sold: sold.length, covered: sold.filter((p) => p.dii != null && IS.covered(p)).length,
    most: has.reduce<CashPoint | null>((m, p) => (!m || p.fii! > m.fii! ? p : m), null), least: has.reduce<CashPoint | null>((m, p) => (!m || p.fii! < m.fii! ? p : m), null), run: run ? { n: run, sold: last!.fii! < 0 } : null };
}

/** The months of the days shown, for foreign funds: "sold in October and have bought since November". Null under two months. */
export function flowTurn(points: CashPoint[]): string | null {
  const months = flowRows(points, "month").filter((r) => r.fii);
  if (months.length < 2) return null;
  const name = (r: FlowRow) => new Date(`${r.day.slice(0, 10)}T00:00:00Z`).toLocaleDateString("en-GB", { month: "long", timeZone: "UTC" }), sold = (r: FlowRow) => r.fii! < 0;
  // the months in runs of one way, the last three of them
  const runs: FlowRow[][] = [];
  for (const m of months) { const r = runs[runs.length - 1]; if (r && sold(r[0]) === sold(m)) r.push(m); else runs.push([m]); }
  const word = (r: FlowRow[]) => (sold(r[0]) ? "sold" : "bought");
  if (runs.length === 1) return `${word(runs[0])} in each of the ${months.length} months`;
  const now = runs[runs.length - 1], past = runs.slice(-3, -1).map((r) => `${word(r)} in ${r.length === 1 ? name(r[0]) : r.length === 2 ? `${name(r[0])} and ${name(r[1])}` : `${name(r[0])} to ${name(r[r.length - 1])}`}`);
  return `${past.join(", ")}${past.length > 1 ? "," : ""} and have ${word(now)} ${now.length === 1 ? "in" : "since"} ${name(now[0])}`;
}
