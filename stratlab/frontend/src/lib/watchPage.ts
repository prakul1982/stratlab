import { shortCo } from "./viz";
import { customLabel, parseCustom } from "../components/viz/chips";
import { TYPED } from "./viewState";
import { dayIn } from "./format";

/* The watchlist page (/research/watchlist, Release 246): the choices of the page, each company's figures from the stored facts (backend watch_facts.py) and its price now, the
 * filters, the order and the change between any two days held. Pure rules, tested in unit/watch48.test.mjs. */

export interface WatchFact { pe: number | null; from_high: number | null; price_at: string | null; price: number | null; name: string | null; sector: string | null; industry: string | null; market_cap: number | null; stage: number | null; red_flags: number | null;
  chg_1m: number | null; chg_3m: number | null; chg_1y: number | null }
export interface Ahead { date: string; kind: "results" | "action"; text: string }
export interface WatchFacts { facts: Record<string, WatchFact>; as_of: string | null; days: string[]; closes: Record<string, (number | null)[]>; ahead: Record<string, Ahead[]> }
export interface QuoteNow { price: number | null; change_pct?: number | null; at?: string | null; change_day?: string | null; kept?: boolean }

export interface WatchRow {
  symbol: string; /** without its "Ltd", as every picture and list says it */ name: string | null; /** as it is registered, for the file and a tip */ full?: string | null; price: number | null; day: number | null; m1: number | null; m3: number | null; y1: number | null; cap: number | null; pe: number | null; high: number | null;
  sector: string | null; stage: number | null; red: number | null;
  /** the past year's closes, gaps left out */ line: number[]; /** the lowest and highest close of the past year, and the average of the last 200 */ lo: number | null; hi: number | null; avg: number | null;
  /** every close held, a place a day */ closes: (number | null)[] | null; ahead: Ahead[];
}

/** The day a quote's change is of when it isn't today in the market's time zone: the server's `change_day`, else the quote's own session day. Null for today's. */
export function sessionOf(q: { change_day?: string | null; at?: string | null } | null | undefined, tz: string, now: Date = new Date()): string | null {
  if (!q) return null;
  if (q.change_day) return q.change_day;
  const d = q.at ? dayIn(q.at, tz) : null, today = dayIn(now, tz);
  return d && today && d < today ? d : null;
}

const shortened = (name: string | null | undefined) => (name ? shortCo(name) : null);
const yearBefore = (day: string) => `${Number(day.slice(0, 4)) - 1}${day.slice(4)}`;
const mean = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / xs.length;

/** One company's row: its price now (the last close held before one comes) beside what is stored about it. */
export function rowOf(item: { symbol: string; name?: string | null }, f: WatchFacts | null, q: QuoteNow | null | undefined): WatchRow {
  const x = f?.facts[item.symbol], closes = f?.closes[item.symbol] ?? null, last = f?.days[f.days.length - 1] ?? "", from = last ? yearBefore(last) : "";
  const held = closes?.filter((c): c is number => c != null) ?? [], line = closes ? closes.filter((c, i): c is number => c != null && f!.days[i] >= from) : [];
  return {
    symbol: item.symbol, name: shortened(item.name ?? x?.name), full: item.name ?? x?.name ?? null, price: q?.price ?? null, day: q?.change_pct ?? null, m1: x?.chg_1m ?? null, m3: x?.chg_3m ?? null, y1: x?.chg_1y ?? null, cap: x?.market_cap ?? null, pe: x?.pe ?? null,
    high: x?.from_high ?? null, sector: x?.sector ?? null, stage: x?.stage ?? null, red: x?.red_flags ?? null, line, lo: line.length > 1 ? Math.min(...line) : null, hi: line.length > 1 ? Math.max(...line) : null,
    avg: held.length >= 200 ? mean(held.slice(-200)) : null, closes, ahead: (f?.ahead[item.symbol] ?? []).map((a) => ({ ...a, text: a.text.slice(0, 1).toUpperCase() + a.text.slice(1) })),
  };
}
/** The price its marks are read against: the one now, else the last close held. */
export const priceOf = (r: WatchRow): number | null => r.price ?? (r.line.length ? r.line[r.line.length - 1] : null);
/** Whether the price stands over its 200-day average; null without one. */
export const overAverage = (r: WatchRow): boolean | null => { const p = priceOf(r); return p == null || r.avg == null ? null : p >= r.avg; };
/** Where a price stands from the year's lowest close (0) to its highest (100). */
export const placeIn = (r: WatchRow, v: number | null): number | null => (v == null || r.lo == null || r.hi == null || r.hi <= r.lo ? null : Math.max(0, Math.min(100, ((v - r.lo) / (r.hi - r.lo)) * 100)));

/** The change in percent between two days, as the server works it out (closes.py moves): from the last close on or before the first day to the last on or before the second; none for a
 * share listed later or one that hadn't traded for a week by the end. */
export function moveBetween(days: string[], closes: (number | null)[] | null, from: string, to: string): number | null {
  if (!closes) return null;
  let a = -1, b = -1;
  for (let i = 0; i < days.length && days[i] <= to; i++) if (closes[i] != null) { if (days[i] <= from) a = i; b = i; }
  const end = days.filter((d) => d <= to).pop();
  if (a < 0 || b <= a || !end || (Date.parse(end) - Date.parse(days[b])) / 86_400_000 > 7) return null;
  return Math.round((closes[b]! / closes[a]! - 1) * 10_000) / 100;
}

/* ---------- the choices ---------- */
export const WATCH_VIEW = { list: "", sec: "", trend: "", fil: "", next: "", x: "m1", y: "y1", size: "cap", color: "avg", pic: "", per: "m1", way: "best", sort: "list", cols: "" };
export type WatchView = typeof WATCH_VIEW;
export const WATCH_FILTERS = ["sec", "trend", "fil", "next"] as const;
const any = { value: "", label: "Any" };
export const WATCH_TRENDS = [any, { value: "2", label: "Stage 2, rising" }, { value: "1", label: "Stage 1, flat" }, { value: "3", label: "Stage 3, topping" }, { value: "4", label: "Stage 4, falling" },
  { value: "over", label: "Above its 200-day average" }, { value: "under", label: "Below its 200-day average" }];
export const WATCH_FILINGS = [any, { value: "red", label: "A red flag in 3 months" }, { value: "none", label: "No red flag in 3 months" }];
export const WATCH_NEXT = [any, { value: "7", label: "In 7 days" }, { value: "30", label: "In 30 days" }, { value: "all", label: "Any date set" }];
export const WATCH_MOVES = [{ value: "day", label: "The last session" }, { value: "m1", label: "1 month" }, { value: "m3", label: "3 months" }, { value: "y1", label: "1 year" }];
export const WATCH_AXES = [...WATCH_MOVES, { value: "high", label: "From its 52-week high" }];
export const WATCH_SIZES = [{ value: "cap", label: "Market value" }, { value: "same", label: "All alike" }];
export const WATCH_COLORS = [{ value: "avg", label: "200-day average" }, { value: "day", label: "The last session" }, { value: "stage", label: "Trend stage" }, { value: "red", label: "Red-flag filings" }];
export const WATCH_WAYS = [{ value: "best", label: "Best first" }, { value: "worst", label: "Worst first" }, { value: "list", label: "List order" }];
export const WATCH_SORTS = [{ value: "list", label: "List order" }, { value: "name", label: "Name" }, { value: "day", label: "The last session" }, { value: "m1", label: "1 month" }, { value: "m3", label: "3 months" }, { value: "y1", label: "1 year" },
  { value: "high", label: "Nearest its high" }, { value: "cap", label: "Market value" }, { value: "next", label: "Next date" }];
const vals = (o: { value: string }[], typed = false) => [...o.map((x) => x.value), ...(typed ? [TYPED] : [])];
/** A column's head turns the order round: "-m1" is the lowest first. */
const both = [...vals(WATCH_SORTS), "sec", "price", "pe", "stage", "red"].flatMap((k) => (k === "list" ? [k] : [k, `-${k}`]));
export const WATCH_ALLOWED = { trend: vals(WATCH_TRENDS), fil: vals(WATCH_FILINGS), next: vals(WATCH_NEXT, true), x: vals(WATCH_AXES, true), y: vals(WATCH_AXES, true), size: vals(WATCH_SIZES), color: vals(WATCH_COLORS), pic: ["", "two", "one"],
  per: vals(WATCH_MOVES, true), way: vals(WATCH_WAYS), sort: both };

const FIELD: Record<string, (r: WatchRow) => number | null> = { day: (r) => r.day, m1: (r) => r.m1, m3: (r) => r.m3, y1: (r) => r.y1, high: (r) => r.high };
/** A move the picture is drawn by: a stored one, or one between the two days typed. */
export function moveOf(r: WatchRow, key: string, days: string[]): number | null {
  const own = parseCustom(key);
  return own?.kind === "dates" ? moveBetween(days, r.closes, own.from, own.to) : (FIELD[key] ?? FIELD.m1)(r);
}
/** Its name: "1 month", "3 Mar to 19 Nov 2026". */
export const moveName = (key: string): string => customLabel(key) || (WATCH_AXES.find((o) => o.value === key)?.label ?? "1 month");
const PAST: Record<string, string> = { day: "Last session", m1: "Past month", m3: "Past 3 months", y1: "Past year", high: "Distance from the high" };
const past = (key: string) => PAST[key] ?? moveName(key);
/** "Past month across, past year up". */
export const crossTitle = (x: string, y: string): string => { const u = past(y); return `${past(x)} across, ${parseCustom(y) ? u : u[0].toLowerCase() + u.slice(1)} up`; };

const daysTo = (day: string, today: string) => Math.round((Date.parse(day) - Date.parse(today)) / 86_400_000);
/** The companies the filters leave. One whose facts aren't known never meets a filter on them. */
export function filterWatch(rows: WatchRow[], v: WatchView, today: string): WatchRow[] {
  const typed = parseCustom(v.next), within = typed?.kind === "number" ? typed.n : Number(v.next);
  return rows.filter((r) => (!v.sec || r.sector === v.sec) && (!v.trend || (v.trend === "over" ? overAverage(r) === true : v.trend === "under" ? overAverage(r) === false : String(r.stage) === v.trend))
    && (!v.fil || (r.red != null && (v.fil === "red" ? r.red > 0 : r.red === 0))) && (!v.next || (r.ahead.length > 0 && (v.next === "all" || daysTo(r.ahead[0].date, today) <= within))));
}

const SORT: Record<string, (r: WatchRow) => number | string | null> = { ...FIELD, name: (r) => r.symbol, price: priceOf, cap: (r) => r.cap, pe: (r) => r.pe, stage: (r) => r.stage, red: (r) => r.red, sec: (r) => r.sector, next: (r) => r.ahead[0]?.date ?? null };
/** Names and dates read A to Z and soonest first, figures from the highest; "-" turns it round. A row without the figure stands last either way. */
export function sortWatch(rows: WatchRow[], sort: string): WatchRow[] {
  const back = sort.startsWith("-"), f = SORT[back ? sort.slice(1) : sort];
  if (!f) return rows;
  return rows.map((r) => ({ r, v: f(r) })).sort((a, b) => {
    if (a.v == null || b.v == null) return Number(a.v == null) - Number(b.v == null);
    const c = typeof a.v === "string" ? a.v.localeCompare(String(b.v)) : (b.v as number) - a.v;
    return back ? -c : c;
  }).map((x) => x.r);
}
/** What a press on a column's head asks for: that order, then the other way, then the list's own. */
export const nextOrder = (now: string, key: string): string => (now === key ? `-${key}` : now === `-${key}` ? "list" : key);
/** Whether the arrow of the sorted column points down (highest first). */
export const isDown = (sort: string): boolean => { const k = sort.replace("-", ""), az = ["name", "sec", "next"].includes(k); return sort.startsWith("-") === az; };

/** The bars of one period, the way picked. */
export function barsOf(rows: WatchRow[], per: string, way: string, days: string[]): { r: WatchRow; v: number }[] {
  const all = rows.flatMap((r) => { const v = moveOf(r, per, days); return v == null ? [] : [{ r, v }]; });
  return way === "list" ? all : all.sort((a, b) => (way === "worst" ? a.v - b.v : b.v - a.v));
}
/** Where the list stands, for the figures over the picture: how many rose and fell in the last session, the best and the worst of the past month (one company is only the best),
 * and the first day ahead with how many dates it has. */
export function standing(rows: WatchRow[]): { up: number; down: number; flat: number; best: { r: WatchRow; v: number } | null; worst: { r: WatchRow; v: number } | null; next: { date: string; n: number } | null } {
  const n = (f: (d: number) => boolean) => rows.filter((r) => r.day != null && f(r.day)).length, month = barsOf(rows, "m1", "best", []), dates = datesAhead(rows), first = dates[0]?.date;
  return { up: n((d) => d > 0), down: n((d) => d < 0), flat: n((d) => d === 0), best: month[0] ?? null, worst: month.length > 1 ? month[month.length - 1] : null, next: first ? { date: first, n: dates.filter((d) => d.date === first).length } : null };
}
/** The count under the picture. */
export const watchCount = (rows: WatchRow[]): string => `${rows.length} ${rows.length === 1 ? "company" : "companies"}`;
/** Which drawing a date ahead has. */
export const aheadKind = (a: Pick<Ahead, "kind" | "text">): "result" | "dividend" | "split" => (a.kind === "results" ? "result" : /dividend/i.test(a.text) ? "dividend" : "split");
/** Every date ahead on the list, soonest first. */
export const datesAhead = (rows: WatchRow[]): (Ahead & { symbol: string; name: string | null })[] => rows.flatMap((r) => r.ahead.map((a) => ({ ...a, symbol: r.symbol, name: r.name }))).sort((a, b) => a.date.localeCompare(b.date) || a.symbol.localeCompare(b.symbol));
