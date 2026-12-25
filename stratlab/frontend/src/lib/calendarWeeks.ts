/* The Calendar's picture (Release 241): the next two or four weeks as rows of seven days, a cell a day, with every date in it. Pure, so the unit tests can
 * read it. */
import { TYPES, type CalRow } from "./calendarRows";
import { dayIso, dayNo } from "./ipoView";

export const CAL_VIEW = { span: "2", q: "", size: "", sector: "", index: "", fo: "", order: "kind" };
export type CalView = typeof CAL_VIEW;
export const CAL_ORDER = [{ value: "kind", label: "Kind of date" }, { value: "mine", label: "My stocks first" }, { value: "name", label: "Name" }];

/** Every choice of company sizes, by how many: a drop-down holds one value, so each set of sizes is one ("large,mid"). */
export function sizeChoices(name: Record<string, string>): { value: string; label: string; group?: string }[] {
  const ids = Object.keys(name), sets = Array.from({ length: 2 ** ids.length }, (_, m) => ids.filter((_, i) => m & (1 << i))).filter((s) => s.length && s.length < ids.length);
  const words = (s: string[]) => { const w = s.map((x) => name[x]); return w.length === 1 ? w[0] : `${w.slice(0, -1).join(", ")} and ${w[w.length - 1].toLowerCase()}`; };
  const order = (s: string[]) => s.map((x) => ids.indexOf(x)).join("");
  return [{ value: "", label: "Any" }, ...sets.sort((a, b) => a.length - b.length || order(a).localeCompare(order(b))).map((s) => ({ value: s.join(","), label: words(s), group: ["One size", "Two sizes", "Three sizes"][s.length - 1] }))];
}

const dayOf = (n: number) => (n + 3) % 7;                          // 0 Monday … 6 Sunday (day 0, 1 January 1970, was a Thursday)
/** The days the calendar covers: from today (from Monday when today is a Saturday or Sunday) for this many weeks, to a Sunday's end or the day before. */
export function windowOf(today: string, weeks: number): { from: string; to: string } {
  const t = dayNo(today), start = dayOf(t) > 4 ? t + 7 - dayOf(t) : t;
  return { from: dayIso(start), to: dayIso(start + weeks * 7 - 1) };
}

export interface DayCell { date: string; rows: CalRow[]; /** how many dates the day has: more than its rows while some are still to be read */ count: number; weekend: boolean }
export interface Grid { /** a Saturday or Sunday before the first full week that has dates */ lead: DayCell[]; /** the days across a row, a column each */ cols: number; cells: DayCell[] }
/** The grid: a row a week, a column a weekday; Saturday and Sunday only when one of them has a date. `waiting`: a day's dates not read yet. */
export function weeksGrid(rows: CalRow[], today: string, weeks: number, order: string, waiting: Record<string, number> = {}): Grid {
  const by = new Map<string, CalRow[]>();
  for (const r of rows) by.set(r.date, [...(by.get(r.date) ?? []), r]);
  const sort = (a: CalRow, b: CalRow) => (order === "mine" ? Number(!!b.mine) - Number(!!a.mine) : 0) || (order === "name" ? 0 : KIND.indexOf(a.type) - KIND.indexOf(b.type)) || a.name.localeCompare(b.name);
  const cell = (n: number): DayCell => { const date = dayIso(n), on = (by.get(date) ?? []).slice().sort(sort); return { date, rows: on, count: on.length + (waiting[date] ?? 0), weekend: dayOf(n) > 4 }; };
  const { from, to } = windowOf(today, weeks), first = dayNo(from), last = dayNo(to);
  const all = Array.from({ length: last - first + 1 }, (_, i) => cell(first + i));
  const cols = Array.from({ length: 7 }, (_, i) => i).filter((i) => all.some((c, k) => k % 7 === i && (!c.weekend || c.count > 0)));
  const lead = Array.from({ length: first - dayNo(today) }, (_, i) => cell(dayNo(today) + i)).filter((c) => c.count > 0);
  return { lead, cols: cols.length, cells: all.filter((_, k) => cols.includes(k % 7)) };
}
/** The order of the kinds inside a day: what moves the whole market first, then the companies'. */
export const KIND: CalRow["type"][] = ["event", "action", "results", "ipo", "call", "money"];
export const kindsIn = (rows: CalRow[]): CalRow["type"][] => KIND.filter((k) => TYPES.includes(k) && rows.some((r) => r.type === k));
