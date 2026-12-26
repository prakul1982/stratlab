/* The business updates page's picture and filters (Release 241): a small chart a company, each at the month or quarter chosen. Pure (unit/viz241b.test.mjs). */
import { parseCustom } from "../components/viz/chips";

export interface UpdatePoint { period: string; value: number }
export interface UpdateCell { value: number; year_change: number | null; year_ago: number | null; url: string; page: number | null; filed: string }
export interface UpdateRow { symbol: string; name: string; metric: string | null; unit: string | null; span: "month" | "quarter" | null; period: string | null; value: number | null;
  change_prev: number | null; change_year: number | null; filed: string | null; url: string | null; page: number | null; points?: UpdatePoint[] }

export const UPDATES_VIEW = { sector: "autos", q: "", month: "", span: "24", year: "", whose: "", order: "year" };
export const SPANS = [{ value: "6", label: "6 months" }, { value: "12", label: "1 year" }, { value: "24", label: "2 years" }];
export const UPDATE_ORDERS = [{ value: "year", label: "Change on the year" }, { value: "prev", label: "Change on the previous" }, { value: "name", label: "Name" }, { value: "filed", label: "Latest filed" }];
/** What a list's companies are, for the headline; a list not named here is said as "companies". */
export const KIND_OF: Record<string, string> = { autos: "vehicle makers", airlines: "ports and airports", power: "power companies", metals: "metal and mining companies", retail: "retailers", realty: "real estate companies", lenders: "banks and lenders" };

const at = (p: string) => { const [y, m] = p.split("-").map(Number); return y * 12 + m - 1; };
const name = (i: number) => `${Math.floor(i / 12)}-${String((i % 12) + 1).padStart(2, "0")}`;
/** The month `n` months before a period ("2026-11", 12: "2025-11"). */
export const before = (period: string, n: number) => name(at(period) - n);

/** A change from one figure to another: a percent to one decimal as the server says it, or points for a figure that is itself a percent. */
export function changeOf(now: number | null | undefined, then: number | null | undefined, unit: string | null): number | null {
  if (now == null || then == null) return null;
  if ((unit ?? "").includes("%")) return Number((now - then).toFixed(2));
  return then > 0 ? Number(((now / then - 1) * 100).toFixed(1)) : null;
}

const newestIn = (r: UpdateRow, from: string, to: string): string | null =>
  [...(r.points ?? []).map((p) => p.period), ...(r.period ? [r.period] : [])].filter((p) => p >= from.slice(0, 7) && p <= to.slice(0, 7)).sort().pop() ?? null;
/** How many months the small charts go back: a step, or any whole number typed. */
export const monthsOf = (span: string): number => { const c = parseCustom(span); return c?.kind === "number" ? c.n : Number(span); };
/** A company's line at the month chosen: its own latest when none is, the filed figure of that month otherwise (its filing with it), null when it has none. */
/** `month`: one month held, or two days typed under "Custom…": the newest figure for a month between them. */
export function rowAt<T extends UpdateRow>(r: T, picked: string, cells?: Record<string, UpdateCell>): T | null {
  const two = parseCustom(picked), month = two?.kind === "dates" ? newestIn(r, two.from, two.to) : picked;
  if (month == null) return null;
  if (!month || month === r.period) return r.value == null ? null : r;
  const p = r.points?.find((x) => x.period === month), c = cells?.[month], v = p?.value ?? c?.value;
  if (v == null) return null;
  const val = (m: string) => r.points?.find((x) => x.period === m)?.value;
  return { ...r, period: month, value: v, change_prev: changeOf(v, val(before(month, r.span === "quarter" ? 3 : 1)), r.unit), change_year: c?.year_change ?? changeOf(v, val(before(month, 12)), r.unit),
    filed: c?.filed ?? null, url: c?.url ?? null, page: c?.page ?? null };
}

export interface Slot { period: string; value: number | null; role: "now" | "year" | "" }
/** The bars of one company's small chart: a slot a month (or a quarter) up to the one shown, a slot with no figure on file left empty. */
export function slots(r: UpdateRow, months: number): Slot[] {
  if (!r.period) return [];
  const step = r.span === "quarter" ? 3 : 1, n = Math.max(2, Math.floor(months / step)), end = at(r.period), have = new Map((r.points ?? []).map((p) => [p.period, p.value]));
  if (r.value != null) have.set(r.period, r.value);
  return Array.from({ length: n }, (_, i) => { const p = name(end - (n - 1 - i) * step); return { period: p, value: have.get(p) ?? null, role: i === n - 1 ? "now" : p === before(r.period!, 12) ? "year" : "" }; });
}
const last = (v: number | null) => (v == null ? -Infinity : v);
export function orderRows<T extends UpdateRow>(rows: T[], order: string): T[] {
  const by = (a: T, b: T) => a.name.localeCompare(b.name);
  if (order === "name") return [...rows].sort(by);
  if (order === "filed") return [...rows].sort((a, b) => (b.filed ?? "").localeCompare(a.filed ?? "") || by(a, b));
  const f = (r: T) => last(order === "prev" ? r.change_prev : r.change_year);
  return [...rows].sort((a, b) => (f(a) === f(b) ? 0 : f(b) - f(a)) || by(a, b));
}
export const grewOf = (rows: UpdateRow[]) => { const c = rows.filter((r) => r.change_year != null); return { grew: c.filter((r) => r.change_year! > 0).length, of: c.length }; };
/** The months (or quarters) a figure is on file for, newest first. */
export const periodsOf = (rows: UpdateRow[]) => [...new Set(rows.flatMap((r) => (r.points ?? []).map((p) => p.period)))].sort().reverse();
