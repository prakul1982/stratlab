import { parseCustom } from "../components/viz/chips";

/* A company's filings and deals as marks over its share price (the owner's pick 44): the sums under the picture, for an Indian and a US company alike. */

export type MarkTone = "flat" | "gold" | "down" | "up";
/** One thing that happened: a filing in its kind's row, or a purchase or sale on the price line itself. */
export interface YearEvent { id: string; /** YYYY-MM-DD */ day: string; tone: MarkTone; kind: string; text: string; url: string | null; /** on the price line, not in a row */ trade?: boolean }
export interface Lane { id: string; name: string; events: YearEvent[]; /** the kinds gathered in it, when it holds several */ kinds?: string[] }

export const SERIOUS = [{ value: "", label: "All" }, { value: "flagged", label: "Flagged only" }, { value: "red", label: "Red flags" }, { value: "amber", label: "Worth a look" }, { value: "info", label: "Routine" }];
export const seriousFits = (want: string, severity: string) => !want || (want === "flagged" ? severity !== "info" : severity === want);
export const sevTone = (s: string): MarkTone => (s === "red" ? "down" : s === "amber" ? "gold" : "flat");

const MS = 86_400_000, at = (d: string) => Date.parse(`${d.slice(0, 10)}T00:00:00Z`);
export const isoDay = (ms: number) => new Date(ms).toISOString().slice(0, 10);
/** The days a period stands for: a number of days back from today, or the two days typed. */
export function periodOf(value: string, today: string, longest = 365): { from: string; to: string } {
  const c = parseCustom(value);
  if (c?.kind === "dates") return { from: c.from, to: c.to };
  return { from: isoDay(at(today) - (Number(value) || longest) * MS), to: today };
}
export const within = (day: string, p: { from: string; to: string }) => day.slice(0, 10) >= p.from && day.slice(0, 10) <= p.to;
/** Every calendar day from the first to the last, so a mark on a holiday has its place. */
export function daysOf(p: { from: string; to: string }): string[] {
  const n = Math.max(1, Math.min(1500, Math.round((at(p.to) - at(p.from)) / MS))), a = at(p.from);
  return Array.from({ length: n + 1 }, (_, i) => isoDay(a + i * MS));
}
export const dayAt = (days: string[], day: string) => Math.round((at(day) - at(days[0])) / MS);

/** A row for each kind, the ones with something flagged and then the most of them first; past `most` rows the rest share one. */
export function lanesOf(events: YearEvent[], most = 6): Lane[] {
  const by = new Map<string, YearEvent[]>();
  for (const e of events) if (!e.trade) by.set(e.kind, [...(by.get(e.kind) ?? []), e]);
  const rank = (l: YearEvent[]) => (l.some((e) => e.tone === "down") ? 1e6 : l.some((e) => e.tone === "gold") ? 5e5 : 0) + l.length;
  const all = [...by].map(([name, l]) => ({ id: name, name, events: l })).sort((a, b) => rank(b.events) - rank(a.events) || a.name.localeCompare(b.name));
  if (all.length <= most) return all;
  const rest = all.slice(most - 1);
  return [...all.slice(0, most - 1), { id: "other-kinds", name: "Other kinds", events: rest.flatMap((l) => l.events), kinds: rest.map((l) => l.name) }];
}

/** Marks that would lie on one another in a row stand on top of each other instead: each one's step up from the row's line. */
export function stackUp(xs: number[], room: number, most = 4): number[] {
  const order = xs.map((x, i) => ({ x, i })).sort((a, b) => a.x - b.x), out = xs.map(() => 0), ends: number[] = [];
  for (const { x, i } of order) { let k = 0; while (k < most - 1 && ends[k] != null && x - ends[k] < room) k++; ends[k] = x; out[i] = k; }
  return out;
}

/** "A year of filings and deals, under the share price" for the days drawn. */
export function yearTitle(p: { from: string; to: string }, what: string, priced: boolean): string {
  const n = Math.round((at(p.to) - at(p.from)) / MS), span = n >= 358 && n <= 372 ? "A year" : n > 372 ? `${Math.round(n / 30.44)} months` : n >= 58 ? `${Math.round(n / 30.44)} months` : `${n} days`;
  return `${span} of ${what}${priced ? ", under the share price" : ""}`;
}
