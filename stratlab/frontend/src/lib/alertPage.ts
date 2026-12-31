import { parseCustom } from "../components/viz/chips";
import { rsi } from "../charts/price/indicators";
import { dayIn, pct, price } from "./format";
import { TYPED } from "./viewState";
import type { AlertsPage, AnyAlert } from "./alerts";

/* The Alerts page (/alerts, Release 246): how far each price has to move before its alert fires, worked out the way the check does it (backend stock_alerts.evaluate), and the
 * page's filters, order and groups. Pure rules, tested in unit/alerts56.test.mjs. */

export interface LevelFact { name?: string | null; stage?: number | null; price?: number | null; price_at?: string | null; high52?: number | null; low52?: number | null }
export interface RegionLevels { days: string[]; closes: Record<string, (number | null)[]>; facts: Record<string, LevelFact> }
export type Levels = Partial<Record<"IN" | "US", RegionLevels>>;
export interface AlertQuote { price: number | null; change_pct?: number | null; at?: string | null }

export interface AlertLine {
  a: AnyAlert; id: string; name: string; /** the price its marks are read against: the one now, else the last close held */ price: number | null;
  /** the price at which it fires, and what that level is when it isn't the alert's own ("200-day average") */ level: number | null; what: string | null;
  /** how far the price has to move, in percent; and in days of the stock's usual move */ go: number | null; days: number | null;
  /** already on the far side of its level: it has to come back and cross again */ past: boolean;
  /** where an alert with no price level stands now ("RSI 61, 9 to go", "Stage 2 now") */ now: string | null;
  /** the past year's closes */ line: number[];
}

const TZ = { IN: "Asia/Kolkata", US: "America/New_York" } as const;
const mean = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / xs.length;

/** Daily closes with the price now as the last one: in place of today's when it is held, else after the last (stock_alerts.series_with). */
export function seriesWith(days: string[], closes: (number | null)[], q: AlertQuote | null | undefined, tz: string): number[] {
  const held = days.flatMap((d, i) => (closes[i] == null ? [] : [{ d, c: closes[i]! }])), day = q?.price != null && q.at ? dayIn(q.at, tz) : null;
  if (q?.price == null || !day || !held.length || day < held[held.length - 1].d) return held.map((x) => x.c);
  if (day === held[held.length - 1].d) held.pop();
  return [...held.map((x) => x.c), q.price];
}
/** The size of a stock's usual day over its last 60 sessions, in percent; null with too few. */
export function usualDay(closes: number[]): number | null {
  const c = closes.slice(-61);
  if (c.length < 21) return null;
  const m = mean(c.slice(1).map((x, i) => Math.abs(x / c[i] - 1) * 100));
  return m > 0 ? m : null;
}

export function lineOf(a: AnyAlert, all: Levels | null, q: AlertQuote | null | undefined): AlertLine {
  const r = all?.[a.region], f = r?.facts[a.symbol], raw = r?.closes[a.symbol], series = r && raw ? seriesWith(r.days, raw, q, TZ[a.region]) : [];
  const last = r?.days[r.days.length - 1] ?? "", from = last ? `${Number(last.slice(0, 4)) - 1}${last.slice(4)}` : "", line = r && raw ? raw.filter((c, i): c is number => c != null && r.days[i] >= from) : [];
  const p = q?.price ?? (series.length ? series[series.length - 1] : f?.price ?? null);
  let level: number | null = null, what: string | null = null, now: string | null = null, past = false;
  if (a.kind === "price") level = a.value;
  else if (a.kind === "ma" && a.period && series.length >= a.period) { level = mean(series.slice(-a.period)); what = `${a.period}-day average`; }
  else if (a.kind === "high52") { level = f?.high52 ?? null; what = "52-week high"; }
  else if (a.kind === "low52") { level = f?.low52 ?? null; what = "52-week low"; }
  else if (a.kind === "move" && a.value != null && p != null && q?.change_pct != null) {
    const was = p / (1 + q.change_pct / 100), up = was * (1 + a.value / 100), down = was * (1 - a.value / 100);
    level = a.op === "up" ? up : a.op === "down" ? down : Math.abs(up - p) <= Math.abs(down - p) ? up : down;
    what = `${a.value}% ${level === up ? "up" : "down"} on the day`;
    past = a.op === "up" ? q.change_pct >= a.value : a.op === "down" ? q.change_pct <= -a.value : Math.abs(q.change_pct) >= a.value;
  } else if (a.kind === "rsi" && a.value != null && series.length > 30) {
    const x = rsi(series, 14)[series.length - 1];
    if (Number.isFinite(x)) { past = a.op === "above" ? x > a.value : x < a.value; now = `RSI ${x.toFixed(1)} now${past ? "" : `, ${Math.abs(a.value - x).toFixed(1)} to go`}`; }
  } else if (a.kind === "stage" && f?.stage != null) now = `Stage ${f.stage} now`;
  if (p != null && level != null && (a.kind === "price" || a.kind === "ma")) past = a.op === "above" ? p > level : p < level;
  if (p != null && level != null && a.kind === "high52") past = p > level;
  if (p != null && level != null && a.kind === "low52") past = p < level;
  const go = p != null && p > 0 && level != null ? (level / p - 1) * 100 : null, day = usualDay(series);
  return { a, id: a.id, name: f?.name ?? a.symbol, price: p, level, what, go, days: go != null && day ? go / day : null, past, now, line };
}

/* ---------- the choices ---------- */
export const ALERT_VIEW = { mkt: "", kind: "", stock: "", in: "", set: "", rep: "", q: "", by: "pct", group: "", near: "3", draw: "12", sort: "near", cols: "" };
export type AlertView = typeof ALERT_VIEW;
export const ALERT_FILTERS = ["mkt", "kind", "stock", "in", "set", "rep", "q"] as const;
export const KIND_NAMES: Record<AnyAlert["kind"], string> = {
  price: "A price level", ma: "A moving average", high52: "A 52-week high", low52: "A 52-week low", move: "A day's move", rsi: "RSI", stage: "Trend stage", insider: "A promoter or insider trade", deal: "A bulk or block deal",
  surveillance: "A surveillance list", bizupdate: "A business update", mwpl: "MWPL use", etfgap: "An ETF's gap to its NAV", mtf: "Margin funding", rule: "A notebook's own rules" };
const any = { value: "", label: "Any" };
export const ALERT_MARKETS = [{ value: "", label: "All" }, { value: "IN", label: "India" }, { value: "US", label: "US" }];
export const ALERT_WITHIN = [any, { value: "1", label: "Within 1%" }, { value: "3", label: "Within 3%" }, { value: "5", label: "Within 5%" }, { value: "10", label: "Within 10%" }];
export const ALERT_SET = [any, { value: "7", label: "In 7 days" }, { value: "30", label: "In 30 days" }, { value: "90", label: "In 90 days" }];
export const ALERT_REPEATS = [any, { value: "yes", label: "Repeats" }, { value: "no", label: "Fires once" }];
export const ALERT_BY = [{ value: "pct", label: "Percent" }, { value: "days", label: "Usual days" }];
export const ALERT_GROUPS = [{ value: "", label: "None" }, { value: "way", label: "Rise or fall" }, { value: "kind", label: "Kind" }, { value: "mkt", label: "Market" }];
export const ALERT_NEAR = [{ value: "1", label: "Within 1%" }, { value: "3", label: "Within 3%" }, { value: "5", label: "Within 5%" }, { value: "way", label: "Rise or fall" }];
export const ALERT_DRAW = [{ value: "12", label: "The closest 12" }, { value: "25", label: "The closest 25" }, { value: "all", label: "Every one" }];
export const ALERT_SORTS = [{ value: "near", label: "Closest first" }, { value: "new", label: "Newest first" }, { value: "old", label: "Oldest first" }, { value: "name", label: "Stock A to Z" }];
/** What a press on a table's heading sorts by, and turned round. */
const HEADS = ["name", "level", "price", "go", "days", "new"];
export const ALERT_ALLOWED = { mkt: ["", "IN", "US"], kind: ["", ...Object.keys(KIND_NAMES)], in: [...ALERT_WITHIN.map((o) => o.value), TYPED], set: [...ALERT_SET.map((o) => o.value), TYPED], rep: ["", "yes", "no"], by: ["pct", "days"],
  group: ALERT_GROUPS.map((o) => o.value), near: [...ALERT_NEAR.map((o) => o.value), TYPED], draw: [...ALERT_DRAW.map((o) => o.value), TYPED], sort: ["near", "old", ...HEADS, ...HEADS.map((k) => `-${k}`)] };

/** A choice of a number, one of the fixed ones or typed under Custom…: the most it stands for; null for none. */
export const most = (v: string): number | null => { const c = parseCustom(v); return c ? (c.kind === "number" ? c.n : null) : v && !Number.isNaN(Number(v)) ? Number(v) : null; };

/** The alerts that meet every filter; one with no price level never meets a distance. `today` is the viewer's day. */
export function filterAlerts(rows: AlertLine[], v: AlertView, today: string): AlertLine[] {
  const q = v.q.trim().toUpperCase(), near = most(v.in), own = parseCustom(v.set), typed = own?.kind === "dates" ? own : null, back = typed ? null : most(v.set);
  return rows.filter(({ a, name, go }) => {
    const day = a.created_at.slice(0, 10);
    return (!v.mkt || a.region === v.mkt) && (!v.kind || a.kind === v.kind) && (!v.stock || a.symbol === v.stock) && (!v.rep || a.repeat === (v.rep === "yes"))
      && (near == null || (go != null && Math.abs(go) <= near + 1e-9)) && (!typed || (day >= typed.from && day <= typed.to))
      && (back == null || (Date.parse(today) - Date.parse(day)) / 86_400_000 <= back)
      && (!q || a.symbol.includes(q) || name.toUpperCase().includes(q) || a.text.toUpperCase().includes(q) || (a.note ?? "").toUpperCase().includes(q));
  });
}

const FIELD: Record<string, (r: AlertLine) => number | string | null> = { name: (r) => r.a.symbol, level: (r) => r.level, price: (r) => r.price, go: (r) => (r.go == null ? null : Math.abs(r.go)), days: (r) => (r.days == null ? null : Math.abs(r.days)), new: (r) => r.a.created_at };
/** Closest first puts an alert past its level, or with none, after those still on their way; a heading's own order leaves the blanks last either way. */
export function sortAlerts(rows: AlertLine[], sort: string): AlertLine[] {
  const by = (a: AlertLine, b: AlertLine) => b.a.created_at.localeCompare(a.a.created_at);
  if (sort === "near") { const at = (r: AlertLine) => (r.go == null ? 2e9 : Math.abs(r.go) + (r.past ? 1e9 : 0)); return [...rows].sort((a, b) => at(a) - at(b) || by(a, b)); }
  if (sort === "old") return [...rows].sort((a, b) => by(b, a));
  const back = sort.startsWith("-"), key = back ? sort.slice(1) : sort, f = FIELD[key] ?? FIELD.new, turn = (key === "new" ? -1 : 1) * (back ? -1 : 1);
  return [...rows].sort((a, b) => { const x = f(a), y = f(b); return x == null || y == null ? Number(x == null) - Number(y == null) : (x < y ? -1 : x > y ? 1 : 0) * turn || by(a, b); });
}
/** A press on a heading: its order, then turned round, then the page's own. */
export const nextAlertSort = (now: string, key: string) => (now === key ? `-${key}` : now === `-${key}` ? ALERT_VIEW.sort : key);
export const alertSortDown = (sort: string) => (sort === "new" ? true : sort === "-new" ? false : sort.startsWith("-"));

/** The closest `draw` alerts with a price level, in groups; every one still on its way before those past their level. */
export function drawnAlerts(rows: AlertLine[], v: AlertView): { groups: { key: string; name: string; rows: AlertLine[] }[]; of: number; none: number } {
  const with0 = sortAlerts(rows.filter((r) => (v.by === "days" ? r.days : r.go) != null), "near"), n = v.draw === "all" ? with0.length : most(v.draw) ?? 12, out = with0.slice(0, n);
  const keyOf = (r: AlertLine): [string, string] => (v.group === "way" ? (r.go! >= 0 ? ["up", "Has to rise"] : ["down", "Has to fall"]) : v.group === "kind" ? [r.a.kind, KIND_NAMES[r.a.kind]] : v.group === "mkt" ? [r.a.region, r.a.region === "IN" ? "India" : "US"] : ["", ""]);
  const groups = new Map<string, { key: string; name: string; rows: AlertLine[] }>();
  for (const r of out) { const [key, name] = keyOf(r); if (!groups.has(key)) groups.set(key, { key, name, rows: [] }); groups.get(key)!.rows.push(r); }
  return { groups: [...groups.values()], of: with0.length, none: rows.length - with0.length };
}
/** Marks past this stop at the edge, so one alert set far away doesn't flatten the rest; none when every one is that far. */
export function edgeOf(values: number[]): number | undefined {
  const xs = values.map(Math.abs).sort((a, b) => a - b);
  if (xs.length < 2) return undefined;
  const edge = Math.max(xs[Math.floor((xs.length - 1) / 2)] * 3, xs[0] * 2);
  return edge > 0 && xs[xs.length - 1] > edge ? edge : undefined;
}
export const isNear = (r: AlertLine, near: string) => { const m = most(near); return m != null && r.go != null && !r.past && Math.abs(r.go) <= m + 1e-9; };
export const nearName = (near: string) => (`${most(near) ?? 3}%`);

const curOf = (r: AlertLine) => (r.a.region === "IN" ? "INR" : "USD");
export const levelText = (r: AlertLine) => (r.level == null ? null : price(r.level, curOf(r)));
export const goText = (r: AlertLine) => (r.go == null ? null : pct(r.go, 1));
export const daysText = (r: AlertLine) => (r.days == null ? null : Math.abs(r.days) < 0.95 ? "Under a usual day" : `${Math.abs(r.days).toFixed(Math.abs(r.days) < 10 ? 1 : 0)} usual days`);
/** How near a price is to its level, as the share of a bar: full at the level, empty 15% or more away; one past it, and one with no price level, has none. */
export const FAR = 15;
export const nearShare = (r: Pick<AlertLine, "go" | "past">): number | null => (r.go == null || r.past ? null : Math.max(0.02, 1 - Math.min(Math.abs(r.go), FAR) / FAR));
/** The alert whose price has the least to go: its symbol and how far; null when none is still on its way. */
export function closestOf(rows: AlertLine[]): { symbol: string; go: string } | null { const r = sortAlerts(rows.filter((x) => x.go != null && !x.past), "near")[0]; return r ? { symbol: r.a.symbol, go: `${Math.abs(r.go!).toFixed(1)}%` } : null; }

/** What a level is, in the fewest words ("200-day", "4% down"). */
export const whatShort = (what: string | null): string => (what ? what.replace(" average", "").replace(" on the day", "") : "");

/** What a page says when no alert on one share is on (`none`): a trend scan's alert or an IPO reminder may still be, and then "No alerts on" would be untrue. */
export const noneOn = (scans: AlertsPage["scans"], none: string, ipos?: AlertsPage["ipos"]): string => (scans?.length || ipos ? "No alert on a single share" : none);
/** The trend scan alerts that are on, by name: "Golden cross (50/200) and 1 more". */
export const scansOn = (scans: AlertsPage["scans"], show = 3): string => (scans ?? []).slice(0, show).map((s) => s.name).join(", ") + ((scans?.length ?? 0) > show ? ` and ${scans!.length - show} more` : "");
