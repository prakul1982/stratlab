/* The Calendar's picture (Release 241): the next two or four weeks as rows of seven days, a cell a day, with every date in it. Pure, so the unit tests can
 * read it. */
import { TYPES, type CalRow } from "./calendarRows";
import { dayIso, dayNo } from "./ipoView";
import { parseCustom } from "../components/viz/chips";
import { fmtDate } from "./format";

export const CAL_VIEW = { span: "2", q: "", size: "", sector: "", index: "", fo: "", kinds: "", order: "kind", /** the day read under the two weeks: today when none was pressed, "all" for every date */ day: "" };
/** The choices that narrow the page; the order inside a day is how it is drawn. */
export const CAL_FILTERS = ["span", "q", "size", "sector", "index", "fo", "kinds"] as const;
export const CAL_SPANS = [{ value: "1", label: "One week" }, { value: "2", label: "Two weeks" }, { value: "4", label: "Four weeks" }, { value: "8", label: "Eight weeks" }];
/** How far ahead two typed days may go: half a year, as far as the exchanges' own dates (expiries, holidays) are worth reading. */
export const CAL_AHEAD = 182;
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
export function windowOf(today: string, span: number | string): { from: string; to: string } {
  const two = parseCustom(String(span));
  if (two?.kind === "dates") return { from: two.from < today ? today : two.from, to: two.to < today ? today : two.to };      // two days typed, as typed (a day gone by is today)
  const weeks = Number(span);
  const t = dayNo(today), start = dayOf(t) > 4 ? t + 7 - dayOf(t) : t;
  return { from: dayIso(start), to: dayIso(start + weeks * 7 - 1) };
}

export interface DayCell { date: string; rows: CalRow[]; /** how many dates the day has: more than its rows while some are still to be read */ count: number; weekend: boolean }
export interface Grid { /** a Saturday or Sunday before the first full week that has dates */ lead: DayCell[]; /** the days across a row, a column each */ cols: number; cells: DayCell[]; /** weeks with nothing on file, left out of a long run */ left: number }
/** The grid: a row a week, a column a weekday; Saturday and Sunday only when one of them has a date. `waiting`: a day's dates not read yet. */
export function weeksGrid(rows: CalRow[], today: string, span: number | string, order: string, waiting: Record<string, number> = {}): Grid {
  const by = new Map<string, CalRow[]>();
  for (const r of rows) by.set(r.date, [...(by.get(r.date) ?? []), r]);
  const sort = (a: CalRow, b: CalRow) => (order === "mine" ? Number(!!b.mine) - Number(!!a.mine) : 0) || (order === "name" ? 0 : KIND.indexOf(a.type) - KIND.indexOf(b.type)) || a.name.localeCompare(b.name);
  const cell = (n: number): DayCell => { const date = dayIso(n), on = (by.get(date) ?? []).slice().sort(sort); return { date, rows: on, count: on.length + (waiting[date] ?? 0), weekend: dayOf(n) > 4 }; };
  const { from, to } = windowOf(today, span), first = dayNo(from), last = dayNo(to);
  const all = Array.from({ length: last - first + 1 }, (_, i) => cell(first + i));
  const cols = Array.from({ length: 7 }, (_, i) => i).filter((i) => all.some((c, k) => k % 7 === i && (!c.weekend || c.count > 0)));
  // past two weeks an empty week is a line of nothing: the weeks with a date are drawn, and the page says so
  const days = all.filter((_, k) => cols.includes(k % 7)), week = (i: number) => Math.floor(i / 7);
  const full = new Set(all.flatMap((c, k) => (c.count > 0 ? [week(k)] : []))), long = all.length > 14 && full.size > 0, cells = long ? all.filter((_, k) => cols.includes(k % 7) && full.has(week(k))) : days;
  const lead = parseCustom(String(span)) ? [] : Array.from({ length: first - dayNo(today) }, (_, i) => cell(dayNo(today) + i)).filter((c) => c.count > 0);
  return { lead, cols: cols.length, cells, left: long ? Math.ceil(all.length / 7) - full.size : 0 };
}
/** The days in words: "The next two weeks", "28 Dec to 14 Jan 2027". */
export function spanTitle(today: string, span: string): string {
  const { from, to } = windowOf(today, span), words: Record<string, string> = { 1: "The next week", 2: "The next two weeks", 4: "The next four weeks", 8: "The next eight weeks" };
  return words[span] ?? `${fmtDate(from, { year: from.slice(0, 4) !== to.slice(0, 4) })} to ${fmtDate(to)}`;
}
/** The order of the kinds inside a day: what moves the whole market first, then the companies'. */
export const KIND: CalRow["type"][] = ["event", "action", "results", "ipo", "call", "money"];
export const kindsIn = (rows: CalRow[]): CalRow["type"][] => KIND.filter((k) => TYPES.includes(k) && rows.some((r) => r.type === k));

/** The days as a card's name: "Two weeks", or the two days typed. */
export function spanName(today: string, span: string): string {
  const o = CAL_SPANS.find((x) => x.value === span);
  if (o) return o.label;
  const { from, to } = windowOf(today, span);
  return `${fmtDate(from, { year: false })} to ${fmtDate(to, { year: false })}`;
}
/** How many of a kind, said short in a day's box. */
export const KIND_MANY: Record<CalRow["type"], [string, string]> = { event: ["market event", "market events"], action: ["dividend or split", "dividends and splits"], results: ["results day", "results days"], ipo: ["IPO date", "IPO dates"], call: ["company call", "company calls"], money: ["money date", "money dates"] };
export type DayLine = { row: CalRow } | { type: CalRow["type"]; n: number };
/** The first lines of a day's box, in the order picked: each date by name while they fit in `most`, else the kind with the most of them says how many, then the next. A stock of the
 * reader's own keeps its name when theirs are listed first. */
export function dayLines(c: DayCell, order: string, most = 4): DayLine[] {
  const own = order === "mine" ? c.rows.filter((r) => r.mine).slice(0, most - 1) : [], rest = c.rows.filter((r) => !own.includes(r)), n = new Map<CalRow["type"], number>();
  for (const k of KIND) { const x = rest.filter((r) => r.type === k).length + (k === "results" ? c.count - c.rows.length : 0); if (x) n.set(k, x); }
  const many = new Set<CalRow["type"]>(c.count > c.rows.length ? ["results"] : []);
  const lines = () => own.length + [...n].reduce((a, [k, x]) => a + (many.has(k) ? 1 : x), 0);
  while (lines() > most && [...n].some(([k, x]) => !many.has(k) && x > 1)) many.add([...n].filter(([k, x]) => !many.has(k) && x > 1).sort((a, b) => b[1] - a[1] || KIND.indexOf(b[0]) - KIND.indexOf(a[0]))[0][0]);
  return [...own.map((row) => ({ row })), ...rest.filter((r) => !many.has(r.type)).map((row) => ({ row })), ...KIND.filter((k) => many.has(k)).map((type) => ({ type, n: n.get(type)! }))];
}
/** The day the page opens on: today, or the first day with a date when today has none. */
export const firstDay = (g: Grid, today: string): string | null => { const all = [...g.lead, ...g.cells]; return (all.find((c) => c.date === today && c.count) ?? all.find((c) => c.count) ?? all[0])?.date ?? null; };
