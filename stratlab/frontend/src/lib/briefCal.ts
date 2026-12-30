/** Past briefs as a calendar (the owner, 29 Dec 2026: "this heatmap block can be bigger"): a row a week, Monday to Friday, and the whole week's own brief at its end. Pure
 * (unit/ov-brief.test.mjs). */
import type { BriefPart, IssueRow } from "./news";

const DAY = 86_400_000;
const at = (day: string) => Date.parse(`${day.slice(0, 10)}T00:00:00Z`);
const iso = (t: number) => new Date(t).toISOString().slice(0, 10);
/** The Monday of a day's week. */
export const mondayOf = (day: string): string => { const t = at(day); return iso(t - ((new Date(t).getUTCDay() + 6) % 7) * DAY); };
/** The session a brief's numbers are the close of. */
const closeOf = (r: IssueRow) => (r.close_day || r.day).slice(0, 10);

export interface BriefDayCell<T extends IssueRow> { day: string; row: T | null; /** what an empty day is */ why?: "come" | "closed" | "none" }
export interface BriefWeek<T extends IssueRow> { monday: string; /** the month, on the first week shown and wherever it changes */ month: string | null; days: BriefDayCell<T>[]; /** the week's own brief, and any of a weekend session */ week: T[]; /** the week isn't over: its brief is still to come */ open: boolean }

/** Every week from the newest brief's back to the oldest's. `keep`: the ones left by the filters; a week with none of them is left out, and another's day in a week that stays has no brief to press. */
export function briefWeeks<T extends IssueRow>(rows: T[], today: string, holidays: string[] = [], keep?: Set<string>): (BriefWeek<T> & { faded: Set<string> })[] {
  if (!rows.length) return [];
  const mondays = rows.map((r) => mondayOf(closeOf(r))).sort(), shut = new Set(holidays.map((d) => d.slice(0, 10))), out: (BriefWeek<T> & { faded: Set<string> })[] = [];
  let month = "";
  for (let t = at(mondays[mondays.length - 1]); t >= at(mondays[0]); t -= 7 * DAY) {
    const monday = iso(t), mine = rows.filter((r) => mondayOf(closeOf(r)) === monday);
    if (keep && !mine.some((r) => keep.has(r.id))) continue;
    const days = [0, 1, 2, 3, 4].map((n): BriefDayCell<T> => { const day = iso(t + n * DAY), row = mine.find((r) => !r.weekly && closeOf(r) === day) ?? null;
      return row ? { day, row } : { day, row: null, why: shut.has(day) ? "closed" : today && day >= today ? "come" : "none" }; });
    const name = new Date(t).toLocaleDateString("en-GB", { month: "short", timeZone: "UTC" }).replace("Sept", "Sep");
    out.push({ monday, month: name === month ? null : name, days, week: mine.filter((r) => r.weekly || !days.some((d) => d.row === r)), open: iso(t + 5 * DAY) >= today, faded: new Set(keep ? mine.filter((r) => !keep.has(r.id)).map((r) => r.id) : []) });
    month = name;
  }
  return out;
}

/** How the lead index's days went, of the daily briefs kept: on how many it rose, its best and its worst. Null without two of them. */
export function briefDays<T extends IssueRow>(rows: T[]): { of: number; rose: number; best: T; worst: T } | null {
  const days = rows.filter((r) => !r.weekly && r.move != null).sort((a, b) => b.move! - a.move!);
  return days.length < 2 ? null : { of: days.length, rose: days.filter((r) => r.move! > 0).length, best: days[0], worst: days[days.length - 1] };
}

const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
/** A brief's own words for a day ("Tue, 29 Dec") as a plain date, in the year nearest the brief's own day; null when they name no day. */
export function dayOfWords(words: string, near: string): string | null {
  const m = /\b(\d{1,2}) ([A-Za-z]{3})[a-z]*(?: (\d{4}))?/.exec(words), mon = m ? MONTHS.indexOf(m[2].toLowerCase()) : -1;
  if (!m || mon < 0) return null;
  const on = (y: number) => `${y}-${String(mon + 1).padStart(2, "0")}-${m[1].padStart(2, "0")}`, y = Number(near.slice(0, 4));
  if (m[3]) return on(Number(m[3]));
  return [y - 1, y, y + 1].map(on).sort((a, b) => Math.abs(at(a) - at(near)) - Math.abs(at(b) - at(near)))[0];
}

/** What a brief's one line says beyond its boxes: its first sentence only lists each index's move, which stands in the boxes under it. */
export function summaryBeyond(summary: string | null | undefined, parts: BriefPart[] | undefined): string {
  const names = parts?.flatMap((p) => (p.id === "indices" ? p.cells.map((c) => c.name) : [])) ?? [], text = (summary ?? "").trim();
  const first = /^(.*?(?:today|over the week)\.)\s*/s.exec(text);
  if (!first || !names.length) return text;
  return first[1].split(";").every((x) => /%/.test(x) && names.some((n) => x.includes(n))) ? text.slice(first[0].length) : text;
}
