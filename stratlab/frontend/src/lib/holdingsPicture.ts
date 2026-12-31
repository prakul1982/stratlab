import { fits, parseCustom } from "../components/viz/chips";
import { TYPED } from "./viewState";

/* My Holdings (/holdings, Release 241): the choices of the page, which holdings the filters leave, their totals counted as the server counts them (holdings.py
 * _totals), and the days behind "Value against money put in" (holdings_history.py). Tested in unit/viz246.test.mjs. */

export interface HoldRow { symbol: string; name: string; sector: string; qty: number; avg: number | null; price: number | null; value: number | null; invested: number | null; pnl: number | null; pnl_pct: number | null; day: number | null; day_pct: number | null;
  weight: number | null; market?: "IN" | "US"; session?: string | null; kind?: string; kind_label?: string | null; via?: string | null }
export interface HoldFacts { stage: number | null; st_up: boolean | null; red: number | null; amber: number | null; results: { date: string } | null }
export interface HoldHistory { days: string[]; stocks: Record<string, { c: (number | null)[]; steps?: [string, number, number][] }>; index: { key: string; name: string; c: (number | null)[] }[]; /** the held companies that split off a business within these days */ parted?: { symbol: string; ex_date: string }[]; left_out: string[]; traded: number }

export const HOLD_VIEW = { show: "picture", acct: "", mkt: "", sec: "", gain: "", trend: "", q: "", worth: "", wt: "", mv: "", kind: "", fil: "", res: "", line: "value", vs: "in", size: "value", color: "gain", group: "none", cols: "" };
export const HOLD_FILTERS = ["acct", "mkt", "sec", "gain", "trend", "q", "worth", "wt", "mv", "kind", "fil", "res"] as const;
const any = { value: "", label: "Any" };
export const HOLD_MARKETS = [{ value: "", label: "All" }, { value: "IN", label: "India" }, { value: "US", label: "United States" }];
export const HOLD_GAINS = [any, { value: "up", label: "In gain" }, { value: "down", label: "In loss" }, { value: "10", label: "10% or more" }, { value: "25", label: "25% or more" }];
export const HOLD_TRENDS = [any, { value: "2", label: "Stage 2, rising" }, { value: "1", label: "Stage 1, flat" }, { value: "3", label: "Stage 3, topping" }, { value: "4", label: "Stage 4, falling" }, { value: "stup", label: "Supertrend up" }, { value: "stdown", label: "Supertrend down" }];
export const HOLD_WORTH = [any, { value: "50000", label: "₹50,000 or more" }, { value: "100000", label: "₹1 lakh or more" }, { value: "500000", label: "₹5 lakh or more" }];
export const HOLD_WEIGHTS = [any, { value: "5", label: "5% or more" }, { value: "10", label: "10% or more" }, { value: "20", label: "20% or more" }];
export const HOLD_MOVES = [any, { value: "up", label: "Rose" }, { value: "down", label: "Fell" }];
export const HOLD_KINDS = [any, { value: "stock", label: "Company shares" }, { value: "etf", label: "ETFs" }, { value: "reit", label: "REITs" }, { value: "invit", label: "InvITs" }, { value: "sgb", label: "Gold bonds" }];
export const HOLD_FILINGS = [any, { value: "red", label: "A red flag" }, { value: "look", label: "A flag of any kind" }, { value: "none", label: "No red flag" }];
export const HOLD_RESULTS = [any, { value: "7", label: "In 7 days" }, { value: "30", label: "In 30 days" }, { value: "all", label: "Any date set" }];
export const HOLD_LINES = [{ value: "value", label: "Value" }, { value: "gain", label: "Gain" }, { value: "pct", label: "Gain in %" }];
export const HOLD_SIZES = [{ value: "value", label: "Value" }, { value: "invested", label: "Money put in" }, { value: "same", label: "All alike" }];
export const HOLD_COLORS = [{ value: "gain", label: "Gain since bought" }, { value: "day", label: "The last session" }, { value: "period", label: "The chart's period" }];
export const HOLD_GROUPS = [{ value: "none", label: "None" }, { value: "sector", label: "Sector" }, { value: "acct", label: "Account" }, { value: "market", label: "Market" }];
const vals = (o: { value: string }[], typed = false) => [...o.map((x) => x.value), ...(typed ? [TYPED] : [])];
export const HOLD_ALLOWED = { show: ["picture", "list"], mkt: vals(HOLD_MARKETS), gain: vals(HOLD_GAINS, true), trend: vals(HOLD_TRENDS), worth: vals(HOLD_WORTH, true), wt: vals(HOLD_WEIGHTS, true), mv: vals(HOLD_MOVES, true), kind: vals(HOLD_KINDS),
  fil: vals(HOLD_FILINGS), res: vals(HOLD_RESULTS, true), line: vals(HOLD_LINES), size: vals(HOLD_SIZES), color: vals(HOLD_COLORS), group: vals(HOLD_GROUPS) };

const VIA: Record<string, string> = { kite: "Zerodha", ibkr: "Interactive Brokers", upstox: "Upstox", dhan: "Dhan", cas: "Your statements" };
/** The account a holding is kept from: the login or statement that keeps it, or a file and what was typed. */
export const accountOf = (r: Pick<HoldRow, "via">): string => (r.via ? VIA[r.via] ?? r.via : "Files and typed in");
export const marketOf = (r: Pick<HoldRow, "market">): "IN" | "US" => (r.market === "US" ? "US" : "IN");
/** Rupees for one unit of a holding's own money; null when a dollar stock has no rate today. */
export type Rate = (r: Pick<HoldRow, "market">) => number | null;
export const rateOf = (usdInr: number | null | undefined): Rate => (r) => (marketOf(r) === "US" ? usdInr ?? null : 1);
/** What a holding is worth in rupees: at cost when it has no price, as the server's totals have it. */
export const worthOf = (r: HoldRow, rate: Rate): number | null => { const x = rate(r), v = r.value ?? r.invested; return x == null || v == null ? null : v * x; };

/** Whole days from one ISO day to another. */
const daysTo = (day: string, from: string) => Math.round((Date.parse(`${day.slice(0, 10)}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000);
const signOr = (v: string, x: number | null) => !v || (x != null && (v === "up" ? x > 0 : v === "down" ? x < 0 : fits(v, x)));

/** The holdings the filters leave. A filter on a trend or a filing leaves out a holding whose facts haven't been read. */
export function filterHoldings<T extends HoldRow>(rows: T[], v: typeof HOLD_VIEW, facts: Record<string, HoldFacts> | null, rate: Rate, today: string): T[] {
  const q = v.q.trim().toLowerCase();
  return rows.filter((r) => {
    const f = facts?.[r.symbol], left = f?.results ? daysTo(f.results.date, today) : null, typed = parseCustom(v.res);
    return (!q || r.symbol.toLowerCase().includes(q) || r.name.toLowerCase().includes(q)) && (!v.acct || accountOf(r) === v.acct) && (!v.mkt || marketOf(r) === v.mkt) && (!v.sec || r.sector === v.sec)
      && (!v.kind || (r.kind ?? "stock") === v.kind) && signOr(v.gain, r.pnl_pct) && signOr(v.mv, r.day_pct) && fits(v.worth, worthOf(r, rate)) && fits(v.wt, r.weight)
      && (!v.trend || (f != null && (v.trend === "stup" ? f.st_up === true : v.trend === "stdown" ? f.st_up === false : String(f.stage) === v.trend)))
      && (!v.fil || (f?.red != null && (v.fil === "red" ? f.red > 0 : v.fil === "none" ? f.red === 0 : f.red + (f.amber ?? 0) > 0)))
      && (!v.res || (left != null && left >= 0 && (v.res === "all" || left <= (typed?.kind === "number" ? typed.n : Number(v.res)))));
  });
}

export interface HoldTotals { value: number; invested: number; pnl: number | null; pnl_pct: number | null; day: number | null; day_pct: number | null; up: number; priced: number; count: number; top5: number | null }
/** The totals of the holdings picked, by the server's own rule (holdings.py _totals): each in rupees; one without a price at cost; one without a buy price left out of the
 * value, the cost and the gain; a price from another session left out of the day's change. */
export function totalsOf(rows: HoldRow[], rate: Rate, session: string | null | undefined): HoldTotals {
  let value = 0, invested = 0, priced = 0, day = 0, before = 0, pnl: number | null = null, moved = false;
  for (const r of rows) {
    const x = rate(r);
    if (x == null) continue;
    if (r.invested != null || r.value == null) {
      value += x * (r.value ?? r.invested ?? 0); invested += x * (r.invested ?? 0);
      if (r.pnl != null) { pnl = (pnl ?? 0) + x * r.pnl; priced += x * (r.invested ?? 0); }
    }
    if (r.day != null && (!session || !r.session || r.session === session)) { moved = true; day += x * r.day; before += x * ((r.value ?? 0) - r.day); }
  }
  const gains = rows.filter((r) => r.pnl != null), each = rows.map((r) => worthOf(r, rate) ?? 0).sort((a, b) => b - a), all = each.reduce((a, b) => a + b, 0);
  return { value, invested, pnl, pnl_pct: pnl != null && priced ? (pnl / priced) * 100 : null, day: moved ? day : null, day_pct: moved && before ? (day / before) * 100 : null,
    up: gains.filter((r) => r.pnl! > 0).length, priced: gains.length, count: rows.length, top5: all && rows.length > 5 ? (each.slice(0, 5).reduce((a, b) => a + b, 0) / all) * 100 : null };
}

export interface HoldDays { days: string[]; /** in rupees */ value: number[]; cost: number[]; /** money that came in (or went out) on the day: a buy at its price, a sale at the day's close */ flow: number[]; drawn: number; traded: number }
/** The picked holdings day by day: what they were worth and what had been paid for them. One whose uploaded trades add up to it follows them; any other stands at today's
 * shares and cost on every day it had a price. The last day is the page's own figure, when that is of a later session or the same one. */
export function daysOf(h: HoldHistory | null, rows: HoldRow[], rate: Rate, session: string | null | undefined): HoldDays | null {
  if (!h || h.days.length < 2) return null;
  const mine = rows.flatMap((r) => { const s = h.stocks[`${marketOf(r)}:${r.symbol}`], x = rate(r); return s && x != null && r.invested != null ? [{ r, s, x }] : []; });
  if (!mine.length) return null;
  const last = h.days[h.days.length - 1], more = !!session && session > last, days = more ? [...h.days, session] : h.days, n = days.length;
  const value = new Array<number>(n).fill(0), cost = new Array<number>(n).fill(0), flow = new Array<number>(n).fill(0);
  for (const { r, s, x } of mine) {
    let k = 0, qty = s.steps ? 0 : r.qty, paid = s.steps ? 0 : r.invested!, begun = false;
    for (let i = 0; i < n; i++) {
      let c = s.c[Math.min(i, h.days.length - 1)];
      if (i === n - 1 && r.price != null && (more || !session || session === last)) c = r.price;
      const was = qty, had = paid;
      while (s.steps && k < s.steps.length && s.steps[k][0] <= days[i]) { qty = s.steps[k][1]; paid = s.steps[k][2]; k++; }
      if (c == null || !qty) { if (begun && !qty) { flow[i] += x * (qty - was) * (c ?? 0); begun = false; } continue; }
      value[i] += x * qty * c; cost[i] += x * paid;
      if (!begun) { if (i) flow[i] += s.steps ? x * paid : x * qty * c; begun = true; }
      else if (qty !== was || paid !== had) flow[i] += qty < was ? x * (qty - was) * c : x * (paid - had);
    }
  }
  const from = value.findIndex((v) => v > 0);
  if (from < 0 || n - from < 2) return null;
  const cut = <T,>(a: T[]) => a.slice(from);
  return { days: cut(days), value: cut(value), cost: cut(cost), flow: cut(flow).map((f, i) => (i ? f : 0)), drawn: mine.length, traded: mine.filter((m) => m.s.steps).length };
}
/** A stretch of the days. */
export function between(d: HoldDays, from: string, to: string): HoldDays {
  const a = Math.max(0, d.days.findIndex((x) => x >= from)), z = d.days.filter((x) => x <= to).length, cut = <T,>(l: T[]) => l.slice(a, z);
  return { ...d, days: cut(d.days), value: cut(d.value), cost: cut(d.cost), flow: cut(d.flow).map((f, i) => (i ? f : 0)) };
}

/** How the holdings themselves did over the days, money put in or taken out left aside: the change in percent, and the worst fall from a high. */
export function runOf(d: HoldDays): { change: number; fall: number } {
  let level = 1, high = 1, fall = 0;
  for (let i = 1; i < d.days.length; i++) {
    const base = d.value[i - 1] + Math.max(0, d.flow[i]), end = d.value[i] - Math.min(0, d.flow[i]);
    if (base > 0) level *= end / base;
    high = Math.max(high, level); fall = Math.min(fall, level / high - 1);
  }
  return { change: (level - 1) * 100, fall: fall * 100 };
}
/** The same money in an index over the same days: what the holdings were worth on the first day, and each rupee put in or taken out since, at the index's own level. */
export function twinOf(d: HoldDays, index: HoldHistory["index"][number] | undefined, h: HoldHistory | null): (number | null)[] | null {
  if (!index || !h) return null;
  const at = new Map(h.days.map((x, i) => [x, index.c[i]]));
  let units: number | null = null, level: number | null = null;
  return d.days.map((day, i) => {
    level = at.get(day) ?? level;                      // the page's own last day may be one the closes don't have yet
    if (level == null) return null;
    units = units == null ? d.value[i] / level : Math.max(0, units + d.flow[i] / level);
    return units * level;
  });
}
/** The lines drawn: the value, the gain or the gain in percent, and what it stands against. */
export function drawnOf(d: HoldDays, line: string, other: (number | null)[] | null): { mine: (number | null)[]; other: (number | null)[] | null } {
  const as = (v: number | null, i: number) => (v == null ? null : line === "gain" ? v - d.cost[i] : line === "pct" ? (d.cost[i] ? (v / d.cost[i] - 1) * 100 : null) : v);
  return { mine: d.value.map(as), other: other && other.map(as) };
}
/** One holding's own price change over the days drawn. */
export function changeOver(h: HoldHistory | null, r: HoldRow, days: string[]): number | null {
  const s = h?.stocks[`${marketOf(r)}:${r.symbol}`];
  if (!h || !s || days.length < 2) return null;
  const a = s.c[h.days.indexOf(days[0])], z = days[days.length - 1] > h.days[h.days.length - 1] ? r.price : s.c[h.days.indexOf(days[days.length - 1])] ?? r.price;
  return a && z != null ? (z / a - 1) * 100 : null;
}

export interface HoldBlock { id: string; name: string; full: string; rows: HoldRow[]; worth: number; size: number; share: number; gain: number | null; day: number | null; period: number | null }
/** What is drawn under "What you own": a block a holding, or one for each sector, account or market. */
export function holdBlocks(rows: HoldRow[], v: Pick<typeof HOLD_VIEW, "group" | "size">, rate: Rate, session: string | null | undefined, period: (r: HoldRow) => number | null): HoldBlock[] {
  const key = (r: HoldRow) => (v.group === "sector" ? r.sector : v.group === "acct" ? accountOf(r) : v.group === "market" ? (marketOf(r) === "US" ? "United States" : "India") : `${marketOf(r)}:${r.symbol}`), by = new Map<string, HoldRow[]>();
  for (const r of rows) { const k = key(r); by.set(k, [...(by.get(k) ?? []), r]); }
  const all = rows.reduce((n, r) => n + (worthOf(r, rate) ?? 0), 0);
  return [...by].map(([id, own]) => {
    const t = totalsOf(own, rate, session), worth = own.reduce((n, r) => n + (worthOf(r, rate) ?? 0), 0), one = v.group === "none", first = own[0];
    let a = 0, w = 0;                                  // a group's change over the period: each by what it was worth at the start
    for (const r of own) { const p = period(r), x = worthOf(r, rate); if (p == null || x == null) continue; const was = x / (1 + p / 100); a += was; w += x; }
    return { id, name: one ? first.symbol : id, full: one ? first.name : id, rows: own, worth, share: all ? (worth / all) * 100 : 0, size: v.size === "same" ? 1 : v.size === "invested" ? own.reduce((n, r) => n + (r.invested ?? 0) * (rate(r) ?? 0), 0) : worth,
      gain: one ? first.pnl_pct : t.pnl_pct, day: one ? first.day_pct : t.day_pct, period: a ? (w / a - 1) * 100 : null };
  }).sort((x, y) => y.worth - x.worth);
}
/** The change at which a colour is at its strongest: a day's 3%, a gain since bought 30%, a period's by its length. */
export const holdFull = (color: string, days: number): number => (color === "day" ? 3 : color === "gain" ? 30 : Math.max(3, Math.min(36, Math.round(Math.sqrt(days / 365) * 36))));

export interface GainRow { id: string; symbol: string; to?: string; value: number | null; pct: number | null; why?: string }
/** Every holding with its gain in rupees, the most gained first and the ones with no gain to show last, saying why. */
export function gainRows(rows: readonly (HoldRow & { exchange?: string })[], rate: Rate): GainRow[] {
  return rows.map((r) => { const x = rate(r), value = r.pnl == null || x == null ? null : r.pnl * x;
    return { id: `${r.exchange ?? marketOf(r)}:${r.symbol}`, symbol: r.symbol, to: r.kind && r.kind !== "stock" ? undefined : `/research/${marketOf(r)}/${encodeURIComponent(r.symbol)}`, value, pct: value == null ? null : r.pnl_pct,
      why: value != null ? undefined : r.price == null ? "no price yet" : r.pnl == null ? "no buy price" : "no rupee rate today" }; })
    .sort((a, b) => (b.value ?? -Infinity) - (a.value ?? -Infinity) || a.symbol.localeCompare(b.symbol));
}
/** Which stock made the most of the gain, and which took the most away, from the figures drawn. */
export function gainSaid(list: readonly GainRow[]): string {
  const known = list.filter((g) => g.value != null) as (GainRow & { value: number })[], up = known.filter((g) => g.value > 0), made = up.reduce((a, g) => a + g.value, 0), last = known[known.length - 1];
  if (known.length < 2) return "";
  const rupees = (v: number) => `₹${Math.round(Math.abs(v)).toLocaleString("en-IN")}`;
  return [up.length > 0 && `${up[0].symbol} made ${rupees(up[0].value)}${up.length > 1 ? `, ${Math.round((up[0].value / made) * 100)}% of all that was gained` : ""}.`, last.value < 0 && `${last.symbol} took ${rupees(last.value)} away.`].filter(Boolean).join(" ");
}
