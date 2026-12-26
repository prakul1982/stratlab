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
/** "8 am", "12 noon", "3 pm". */
export const hourName = (h: number): string => (h === 12 ? "12 noon" : `${h % 12 || 12} ${h < 12 ? "am" : "pm"}`);
/** The row of the picture a call stands in: its hour in the market's own time, a US company's session, else "no time given". */
export function bandOf(m: Pick<CallMark, "local" | "session">): string {
  if (m.local) return m.local.slice(0, 2);
  if (m.session) return /before/i.test(m.session) ? "before" : /after/i.test(m.session) ? "z-after" : "during";
  return "zz";
}
const BAND_NAME: Record<string, string> = { before: "Before the open", during: "In the session", "z-after": "After the close", zz: "No time given" };
export interface CallDay { date: string; count: number; marks: CallMark[] }
/** The picture: the days across (those with a call, or every day between the first and the last of the window), and the rows it needs, hours in order, then the sessions,
 *  then what gives no time. Only the hours someone calls in are drawn, so clashes stand together and no empty morning is. */
export function dayTimes(marks: CallMark[], days: { date: string; count: number }[], every: boolean, from: string, to: string): { days: CallDay[]; bands: { id: string; name: string }[] } {
  const by = new Map<string, CallMark[]>();
  for (const m of marks) by.set(m.date, [...(by.get(m.date) ?? []), m]);
  const count = new Map(days.map((d) => [d.date, d.count])), list: string[] = [];
  if (every) for (let d = from; d <= to && list.length < 62; d = add(d, 1)) list.push(d);
  else list.push(...[...new Set([...count.keys(), ...by.keys()])].sort());
  const order = (m: CallMark) => `${m.local ?? "99"}|${m.symbol}`;
  const has = new Set(marks.map(bandOf));
  return {
    days: list.map((date) => ({ date, count: count.get(date) ?? by.get(date)?.length ?? 0, marks: (by.get(date) ?? []).sort((a, b) => order(a).localeCompare(order(b))) })),
    bands: [...has].sort((a, b) => rank(a) - rank(b)).map((id) => ({ id, name: BAND_NAME[id] ?? hourName(Number(id)) })),
  };
}
const rank = (id: string): number => ({ before: -1, during: 50, "z-after": 60, zz: 99 } as Record<string, number>)[id] ?? Number(id);
