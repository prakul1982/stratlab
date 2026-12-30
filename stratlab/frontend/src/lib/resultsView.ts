/* The results calendar's picture and its choices (web246, the owner's pick 47): two weeks, a circle a company. */
import { parseCustom } from "../components/viz/chips";

export const RESULTS_VIEW = { size: "", sector: "", index: "", fo: "", purpose: "", on: "", sort: "cap", big: "cap", tint: "state", look: "date", when: "" };
/** The page's boxes (the redesign, 30 Dec 2026): which companies stand under them. "both" is the two weeks together, with no box lit. */
export const RESULT_GROUPS = ["this", "next", "later", "mine", "held"] as const;
export type ResultGroup = (typeof RESULT_GROUPS)[number] | "both";
export const RESULT_LOOKS = [{ value: "date", label: "By date" }, { value: "two", label: "Two weeks" }, { value: "list", label: "List" }];
export const RESULTS_FILTERS = ["size", "sector", "index", "fo", "purpose", "on"] as const;
export const MEETINGS = [{ value: "", label: "All meetings" }, { value: "results", label: "Results only" }, { value: "more", label: "With other business" }];
export const RESULT_SIZES = [{ value: "cap", label: "Market value" }, { value: "same", label: "All alike" }];
export const RESULT_TINTS = [{ value: "state", label: "Held or ahead" }, { value: "profit", label: "Profit growth" }, { value: "sales", label: "Revenue growth" }];
export const ON_DAYS = [{ value: "", label: "Every day" }, { value: "today", label: "Today" }, { value: "tomorrow", label: "Tomorrow" }, { value: "this", label: "This week" }, { value: "next", label: "Next week" }];
/** A day kept from an earlier visit stands only while it is ahead: a date, or two typed dates, that have gone by say nothing of these two weeks. */
export const dayStands = (on: string, end: string | null, today: string | null): boolean =>
  ON_DAYS.some((o) => o.value === on) || (isDay(on) ? !today || on >= today : end != null && (!today || Date.parse(end) >= Date.parse(today) - 7 * 86400_000));
export const isDay = (v: string) => /^\d{4}-\d{2}-\d{2}$/.test(v);

export interface WeekOf<R> { label: string; from: string; to: string; rows: R[]; days?: { date: string; count: number; shown: number }[] }
interface Row { symbol: string; date: string; out?: unknown }

/** What the server is asked for: a day by name or by date; a week, or two days typed, is cut from the two weeks it sends. */
export const serverDay = (on: string): string => (on === "today" || on === "tomorrow" || isDay(on) ? on : "");
/** The two weeks cut to the days chosen: a week with none of them is left out. Every other choice leaves them as they came. */
export function cutWeeks<R extends Row, W extends WeekOf<R>>(weeks: W[], on: string): W[] {
  const c = parseCustom(on), two = c?.kind === "dates" ? c : on === "this" && weeks[0] ? weeks[0] : on === "next" && weeks[1] ? weeks[1] : null;
  if (!two) return weeks;
  const inside = (d: string) => d >= two.from && d <= two.to;
  return weeks.filter((w) => w.to >= two.from && w.from <= two.to).map((w) => ({ ...w, rows: w.rows.filter((r) => inside(r.date)), days: w.days?.filter((d) => inside(d.date)) }));
}
/** How many companies these weeks have, those a long day still holds back counted with the rest; and how many have reported. */
export function tally<R extends Row>(weeks: WeekOf<R>[], today: string): { all: number; held: number; ahead: number } {
  let all = 0, held = 0;
  for (const w of weeks) {
    const days = w.days ?? [...new Set(w.rows.map((r) => r.date))].map((date) => ({ date, count: w.rows.filter((r) => r.date === date).length }));
    for (const d of days) { all += d.count; if (d.date < today) held += d.count; }
    held += w.rows.filter((r) => r.date >= today && r.out).length;
  }
  return { all, held, ahead: all - held };
}
const dayAfter = (iso: string) => { const d = new Date(`${iso}T12:00:00Z`); d.setUTCDate(d.getUTCDate() + 1); return d.toISOString().slice(0, 10); };
/** The cells of the picture: every day of each week drawn, Monday to Sunday, a day nobody reports on too. */
export function weekDays<R extends Row>(weeks: WeekOf<R>[]): { date: string; count: number; rows: R[]; weekend: boolean }[] {
  return weeks.flatMap((w) => {
    const out = [];
    for (let d = w.from, i = 0; d <= w.to && i < 7; d = dayAfter(d), i++) {
      const rows = w.rows.filter((r) => r.date === d);
      out.push({ date: d, rows, count: Math.max(rows.length, w.days?.find((x) => x.date === d)?.count ?? 0), weekend: [0, 6].includes(new Date(`${d}T12:00:00Z`).getUTCDay()) });
    }
    return out;
  });
}

/** Where the page opens: this week while something in it is still ahead, else the next week that has any, else what is announced for later. */
export function groupNow(weeks: WeekOf<Row>[], later: number, today: string): ResultGroup {
  const [a, b] = weeks.map((w) => tally([w], today));
  return a?.ahead ? "this" : b?.all ? "next" : a?.all ? "this" : later ? "later" : "this";
}
/** The weeks a box stands for: a week, or both cut to the companies that have been. What is announced for later is no week of these two. */
export function groupWeeks<R extends Row, W extends WeekOf<R>>(weeks: W[], group: ResultGroup, today: string): W[] {
  if (group === "later") return [];
  if (group === "this" || group === "next") return weeks.filter((w, i) => (weeks.length > 1 ? i === (group === "this" ? 0 : 1) : (w.label === "Next week") === (group === "next")));
  if (group !== "held") return weeks;
  return weeks.map((w) => {
    const rows = w.rows.filter((r) => r.date < today || !!r.out), out = (d: string) => rows.filter((r) => r.date === d).length;
    return { ...w, rows, days: w.days?.map((d) => (d.date < today ? d : { ...d, count: out(d.date), shown: out(d.date) })).filter((d) => d.count > 0) };
  }).filter((w) => w.rows.length > 0);
}
/** The days of a list, those still ahead first and then those gone by, newest first: what is next is what a reader came for. */
export function daysInOrder<R extends Row>(rows: R[], counts: { date: string; count: number }[] | undefined, today: string): { date: string; rows: R[]; count: number }[] {
  const dates = [...new Set(rows.map((r) => r.date))].sort(), ahead = dates.filter((d) => d >= today), past = dates.filter((d) => d < today).reverse();
  return [...ahead, ...past].map((date) => { const on = rows.filter((r) => r.date === date); return { date, rows: on, count: Math.max(on.length, counts?.find((c) => c.date === date)?.count ?? 0) }; });
}
const DAY = new Intl.DateTimeFormat("en-GB", { weekday: "long", timeZone: "UTC" });
/** "Wednesday, tomorrow", "Monday, held": a day in words, beside its date tile. */
export function dayWords(iso: string, today: string, reported = "held"): string {
  const name = DAY.format(new Date(`${iso}T12:00:00Z`));
  return iso === today ? `${name}, today` : iso === dayAfter(today) ? `${name}, tomorrow` : iso < today ? `${name}, ${reported}` : name;
}
