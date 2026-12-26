/* Where the words of a search stand, for the Search filings page's picture (web246, the owner's pick 51): by quarter, by who says them and by sector. */
import type { DocPicture } from "./docSearch";

export const DOC_VIEW = { show: "quarter", tint: "kind", count: "places" };
export const SHOWS = [{ value: "quarter", label: "By quarter" }, { value: "month", label: "By month" }, { value: "year", label: "By year" }];
export const TINTS = [{ value: "kind", label: "Kind of document" }, { value: "sector", label: "Sector" }];
export const COUNTS = [{ value: "places", label: "Places" }, { value: "documents", label: "Documents" }];
/** The colours a column is stacked in, in turn; what is past them is one part, the rest. */
export const TONES = ["blue", "ink", "gold", "pink"] as const;
export type PartTone = (typeof TONES)[number] | "flat";
export interface StackCol { id: string; name: string; full: string; n: number; parts: { id: string; tone: PartTone; n: number }[] }
export interface StackPart { id: string; name: string; tone: PartTone; n: number }

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const size = { month: 1, quarter: 3, year: 12 } as Record<string, number>;
/** The number of a day's month, quarter or year since year nothing. */
const at = (day: string, show: string) => Math.floor((Number(day.slice(0, 4)) * 12 + Number(day.slice(5, 7)) - 1) / size[show]);
export function periodName(i: number, show: string): { name: string; full: string } {
  const m = i * size[show], y = Math.floor(m / 12), a = MONTHS[m % 12];
  if (show === "year") return { name: String(y), full: String(y) };
  return { name: `${a} ’${String(y).slice(2)}`, full: show === "month" ? `${a} ${y}` : `${a} to ${MONTHS[m % 12 + 2]} ${y}` };
}
const MOST = 40;
/** The periods from the first document's to the last's, empty ones too, each stacked by kind or by sector; a stretch of more months than can be drawn is by quarter. */
export function timeline(p: DocPicture, choice: { show: string; tint: string; count: string }, kinds: { id: string; label: string }[]): { cols: StackCol[]; parts: StackPart[]; show: string } {
  if (!p.docs.length) return { cols: [], parts: [], show: choice.show };
  const first = p.docs[0][0], last = p.docs[p.docs.length - 1][0], show = at(last, choice.show) - at(first, choice.show) >= MOST ? "quarter" : choice.show;
  const name = (d: DocPicture["docs"][number]) => (choice.tint === "sector" ? p.sectors[d[2]] ?? "Sector not known" : kinds.find((k) => k.id === d[1])?.label ?? d[1]), n = (d: DocPicture["docs"][number]) => (choice.count === "documents" ? 1 : d[4]);
  const whole = new Map<string, number>();
  for (const d of p.docs) whole.set(name(d), (whole.get(name(d)) ?? 0) + n(d));
  const order = [...whole].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])), own = order.length > TONES.length ? order.slice(0, TONES.length - 1) : order, rest = order.slice(own.length);
  const parts: StackPart[] = own.map(([id, k], i) => ({ id, name: id, tone: TONES[i], n: k }));
  if (rest.length) parts.push({ id: "*", name: `${rest.length} other sectors`, tone: "flat", n: rest.reduce((a, [, k]) => a + k, 0) });
  const cols: StackCol[] = [];
  for (let i = at(first, show); i <= at(last, show); i++) {
    const here = p.docs.filter((d) => at(d[0], show) === i);
    const got = parts.map((x) => ({ id: x.id, tone: x.tone, n: here.filter((d) => (x.id === "*" ? rest.some(([r]) => r === name(d)) : name(d) === x.id)).reduce((a, d) => a + n(d), 0) })).filter((x) => x.n > 0);
    cols.push({ id: String(i), ...periodName(i, show), n: got.reduce((a, x) => a + x.n, 0), parts: got });
  }
  return { cols, parts, show };
}

export interface WhoRow { symbol: string; name: string; places: number; documents: number; newest: string }
/** Every company that says the words, the ones that say them most first. */
export function whoSays(p: DocPicture, count: string): WhoRow[] {
  const by = new Map<number, WhoRow>();
  for (const [day, , , c, n] of p.docs) {
    const r = by.get(c) ?? { symbol: p.companies[c][0], name: p.companies[c][1], places: 0, documents: 0, newest: day };
    r.places += n; r.documents += 1; if (day > r.newest) r.newest = day;
    by.set(c, r);
  }
  const k = count === "documents" ? "documents" : "places";
  return [...by.values()].sort((a, b) => b[k] - a[k] || b.places - a.places || b.newest.localeCompare(a.newest) || a.name.localeCompare(b.name));
}
export function bySector(p: DocPicture, count: string): { name: string; n: number }[] {
  const by = new Map<string, number>();
  for (const d of p.docs) if (d[2] >= 0) by.set(p.sectors[d[2]], (by.get(p.sectors[d[2]]) ?? 0) + (count === "documents" ? 1 : d[4]));
  return [...by].map(([name, n]) => ({ name, n })).sort((a, b) => b.n - a.n || a.name.localeCompare(b.name));
}

const back = (today: string, n: number) => { const d = new Date(`${today}T12:00:00Z`); d.setUTCDate(d.getUTCDate() - n); return d.toISOString().slice(0, 10); };
export const FILED = [{ value: "90", label: "Last 90 days" }, { value: "180", label: "Last 6 months" }, { value: "365", label: "Last year" }];
/** The two days of a search as its Dates choice holds them, and back: the address keeps the days themselves, as it always has. */
export function filedValue(from: string, to: string, today: string, oldest: string): string {
  if (!from && !to) return "";
  const p = !to || to === today ? FILED.find((o) => back(today, Number(o.value)) === from) : null;
  return p ? p.value : `c:${from || oldest || to}..${to || today}`;
}
export const filedDays = (value: string, today: string): { from: string; to: string } => (value ? { from: back(today, Number(value)), to: "" } : { from: "", to: "" });
