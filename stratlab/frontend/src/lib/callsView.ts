/* The Earnings calls page's picture and its choices (web246, the owner's pick 49): days across, the time of day down. */
import { parseCustom } from "../components/viz/chips";
import { TYPED } from "./viewState";

export const CALLS_VIEW = { when: "upcoming", kind: "all", size: "", sector: "", index: "", fo: "", span: "", days: "with", tint: "kind", cols: "" };
export const CALLS_FILTERS = ["kind", "size", "sector", "index", "fo", "span"] as const;
export const CALL_KINDS = [{ value: "all", label: "Calls and meets" }, { value: "call", label: "Earnings calls" }, { value: "meet", label: "Analyst meets" }];
export const DAYS_DRAWN = [{ value: "with", label: "Days with one" }, { value: "every", label: "Every day" }];
export const CALL_TINTS = [{ value: "kind", label: "Kind" }, { value: "mine", label: "Your stocks" }, { value: "size", label: "Company size" }];
export const spans = (past: boolean) => (past ? [{ value: "", label: "Last 3 weeks" }, { value: "7", label: "Last 7 days" }, { value: "14", label: "Last 2 weeks" }]
  : [{ value: "", label: "Next 30 days" }, { value: "7", label: "Next 7 days" }, { value: "14", label: "Next 2 weeks" }]);
export const SPAN_VALUES = ["", "7", "14", TYPED];

export interface CallMark {
  id: string; symbol: string; name: string; date: string; until: string | null; time: string | null; tz: string | null; session: string | null; type: "call" | "meet" | "results";
  mine: boolean; /** the start in the market's own time, "06:30" */ local: string | null; cap: number | null; /** what is filed with it, by name */ links: string[];
}

const add = (iso: string, n: number) => { const d = new Date(`${iso}T12:00:00Z`); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
/** The two days a choice of period asks for, or nothing for the page's whole window. */
export function spanDays(span: string, past: boolean, today: string): { start: string; end: string } | null {
  const c = parseCustom(span);
  if (c?.kind === "dates") return { start: c.from, end: c.to };
  const n = Number(span);
  if (!span || !(n > 0)) return null;
  return past ? { start: add(today, -n), end: today } : { start: today, end: add(today, n - 1) };
}
/** Where in its day a call stands: its hour in the market's own time, a US company's session, else "no time given". */
export function bandOf(m: Pick<CallMark, "local" | "session">): string {
  if (m.local) return m.local.slice(0, 2);
  if (m.session) return /before/i.test(m.session) ? "before" : /after/i.test(m.session) ? "z-after" : "during";
  return "zz";
}
export interface CallDay { date: string; count: number; marks: CallMark[] }
/** The picture's days (those with a call, or every day between the first and the last of the window), each with its calls in order of time: the hours, then the sessions, then what gives no time. */
export function dayTimes(marks: CallMark[], days: { date: string; count: number }[], every: boolean, from: string, to: string): CallDay[] {
  const by = new Map<string, CallMark[]>();
  for (const m of marks) by.set(m.date, [...(by.get(m.date) ?? []), m]);
  const count = new Map(days.map((d) => [d.date, d.count])), list: string[] = [];
  // (before the first answer there is no window yet: a kept "Every day" broke the whole page on its next open, 31 Dec 2026)
  if (every && from && to) for (let d = from; d <= to && list.length < 62; d = add(d, 1)) list.push(d);
  else list.push(...[...new Set([...count.keys(), ...by.keys()])].sort());
  const order = (a: CallMark, b: CallMark) => rank(bandOf(a)) - rank(bandOf(b)) || (a.local ?? "").localeCompare(b.local ?? "") || a.symbol.localeCompare(b.symbol);
  return list.map((date) => ({ date, count: count.get(date) ?? by.get(date)?.length ?? 0, marks: (by.get(date) ?? []).sort(order) }));
}
const rank = (id: string): number => ({ before: -1, during: 50, "z-after": 60, zz: 99 } as Record<string, number>)[id] ?? Number(id);

/** Days put into columns, in order: a day with many calls has a column of its own, the short ones after it share one, so no column ends in a hole. `most`: how many lines
 * a day shows before it scrolls. A day's name takes about a line and a half. */
export function dayColumns<D extends { count: number }>(days: D[], most: number): D[][] {
  const tall = (d: D) => 1.6 + Math.min(most, d.count), full = Math.min(1.6 + most, Math.max(0, ...days.map(tall))), out: D[][] = [];
  let left = 0;
  for (const d of days) {
    if (tall(d) > left + 1e-9) { out.push([]); left = full; }
    out[out.length - 1].push(d); left -= tall(d);
  }
  return out;
}
