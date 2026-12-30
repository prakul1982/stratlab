import { fits, parseCustom } from "../components/viz/chips";
import { FULL, PERIOD_LABEL, PERIODS, type Period } from "./heatmap";
import { fullOf, ownDates, periodName } from "./periods";
import { TYPED } from "./viewState";

/* Business groups (/invest/groups): the choices of the page and of a group's page, the periods they offer, and which groups the filters leave. Tested in unit/viz241b.test.mjs. */

export type Change = Record<Period, number | null> & { own?: number | null };
export interface GroupMember { s: string; n: string; cap: number | null; sec: string | null }
export interface GroupRow { slug: string; name: string; companies: number; confidence: "high" | "medium"; anchor: string | null; cap: number | null; change: Change; largest: { symbol: string; name: string }[]; /** every company of it, largest first */ members?: GroupMember[] }

export const GROUPS_VIEW = { q: "", p: "1y", cap: "", n: "", mv: "", conf: "", sec: "", size: "cap", cols: "" };
export const GROUP_FILTERS = ["q", "p", "cap", "n", "mv", "conf", "sec"] as const;
export const GROUP_CAPS = [{ value: "", label: "Any" }, { value: "100000", label: "₹1 lakh cr or more" }, { value: "50000", label: "₹50,000 cr or more" }, { value: "10000", label: "₹10,000 cr or more" }];
export const GROUP_COUNTS = [{ value: "", label: "Any" }, ...["3", "5", "10"].map((v) => ({ value: v, label: `${v} or more` }))];
export const GROUP_MOVES = [{ value: "", label: "Any" }, { value: "up", label: "Rose" }, { value: "down", label: "Fell" }];
export const SURE = [{ value: "", label: "Any" }, { value: "high", label: "High" }, { value: "medium", label: "Medium" }];
export const GROUP_SIZES = [{ value: "cap", label: "Market value" }, { value: "n", label: "Number of companies" }, { value: "same", label: "All alike" }];

const LONGER = ["6m", "9m", "fy", "all"] as const;
/** What the period may stand at in the address. */
export const GROUP_PERIODS: readonly string[] = [...PERIODS, ...LONGER, TYPED];

const iso = (d: Date) => d.toISOString().slice(0, 10);
/** The same day some months earlier, or that month's last day when it is shorter. */
export function monthsBefore(day: string, n: number): string {
  const [y, m, d] = day.split("-").map(Number), last = new Date(Date.UTC(y, m - n, 0)).getUTCDate();
  return iso(new Date(Date.UTC(y, m - 1 - n, Math.min(d, last))));
}
/** The two days a period that isn't one of the six is worked between, from the daily closes held; null for one of the six, or for days that aren't held. */
export function spanOf(p: string, held: string[] | null | undefined): { from: string; to: string } | null {
  const own = ownDates(p);
  if (own) return { from: own.from, to: own.to };
  if (held?.length !== 2) return null;
  const [first, last] = held, year = Number(last.slice(0, 4)) - (last.slice(5) < "04-01" ? 1 : 0);
  const from = p === "6m" ? monthsBefore(last, 6) : p === "9m" ? monthsBefore(last, 9) : p === "fy" ? `${year}-03-31` : p === "all" ? first : "";
  return from && from >= first && from < last ? { from, to: last } : null;
}
const NAMES: Record<string, string> = { "6m": "6 months", "9m": "9 months", fy: "This financial year", all: "All the days held" };
/** Every period the page can offer now: the six, and those the closes held reach. */
export const groupPeriods = (held: string[] | null | undefined) => (["1d", "1w", "1m", "3m", "6m", "9m", "ytd", "fy", "1y", "all"])
  .filter((p) => (PERIODS as readonly string[]).includes(p) || spanOf(p, held)).map((p) => ({ value: p, label: PERIOD_LABEL[p as Period] ?? NAMES[p] }));
export const groupPeriod = (p: string): string => NAMES[p] ?? periodName(p, "1y");
/** The period inside a line of figures: "+17% in a year", "+4% in 6 months", "−2% this financial year"; one typed, or all held, after its days. */
export const inWords = (p: string): string => ({ "1d": "in a day", "1w": "in a week", "1m": "in a month", "3m": "in 3 months", ytd: "this year", "1y": "in a year", "6m": "in 6 months", "9m": "in 9 months", fy: "this financial year" } as Record<string, string>)[p] ?? "";
/** The change drawn at full strength. */
export const groupFull = (p: string, span: { from: string; to: string } | null): number => (span ? fullOf(`c:${span.from}..${span.to}`) : FULL[p as Period] ?? FULL["1y"]);
/** A change over the page's period: one of the six, or the span worked out on the server. */
export const moveOver = (c: Change, p: string): number | null => ((PERIODS as readonly string[]).includes(p) ? c[p as Period] : c.own) ?? null;

/** The groups the filters leave. A word finds a group by its own name or by any of its companies'. */
export function filterGroups(rows: GroupRow[], v: typeof GROUPS_VIEW, p: string): GroupRow[] {
  const q = v.q.trim().toLowerCase(), hit = (t: string) => t.toLowerCase().includes(q);
  return rows.filter((g) => {
    const m = moveOver(g.change, p);
    return (!q || hit(g.name) || (g.members ?? []).some((x) => hit(x.n) || x.s.toLowerCase().startsWith(q)) || g.largest.some((x) => hit(x.name) || x.symbol.toLowerCase().startsWith(q)))
      && fits(v.cap, g.cap) && fits(v.n, g.companies) && (!v.conf || g.confidence === v.conf) && (!v.sec || (g.members ?? []).some((x) => x.sec === v.sec))
      && (!v.mv || (m != null && (v.mv === "up" ? m > 0 : v.mv === "down" ? m < 0 : parseCustom(v.mv) ? fits(v.mv, m) : true)));
  });
}
/** The one with the most of something, among those that have a figure; null for none. */
export const mostOf = <T,>(rows: T[], get: (r: T) => number | null | undefined): T | null => rows.reduce<T | null>((a, b) => (get(b) != null && (a == null || get(b)! > get(a)!) ? b : a), null);

/** The first day the group's line starts from for the page's period: a day, a week or a month show the month, too few days draw no line. */
export function lineFrom(p: string, days: string[], span: { from: string; to: string } | null): string {
  const last = days[days.length - 1] ?? "", back = { "1d": 1, "1w": 1, "1m": 1, "3m": 3, "1y": 12 }[p];
  return span ? span.from : back ? monthsBefore(last, back) : p === "ytd" ? `${Number(last.slice(0, 4)) - 1}-12-31` : days[0] ?? "";
}
/** Two lines of changes since the first day held, cut to the days from the last one on or before `from` to `to`, each starting again at zero. */
export function lineOver<K extends string>(days: string[], lines: Record<K, (number | null)[]>, from: string, to?: string): { days: string[]; lines: Record<K, (number | null)[]> } {
  let a = 0;
  days.forEach((d, i) => { if (d <= from) a = i; });
  const z = to ? days.reduce((n, d, i) => (d <= to ? i : n), days.length - 1) : days.length - 1, out = {} as Record<K, (number | null)[]>;
  for (const k of Object.keys(lines) as K[]) {
    const cut = lines[k].slice(a, z + 1), first = cut.find((v) => v != null);
    out[k] = cut.map((v) => (v == null || first == null ? null : Math.round(((100 + v) / (100 + first) - 1) * 1e4) / 100));
  }
  return { days: days.slice(a, z + 1), lines: out };
}
