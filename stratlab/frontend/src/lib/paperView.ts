import type { LiveRow } from "./types";
import { inCustom, parseCustom } from "../components/viz/chips";
import { money, tzOf } from "./format";

/* The paper trading page's sums (page 62): which sessions the filters leave, all of them added up day by day, and each one against simply holding its share.
 * Rupees and dollars are never added together. Pure, with unit tests. */

type Pt = [string, number];
/** A session as /live/overview?rows=true gives it (backend paper_view.py). */
export interface PaperFacts {
  id: string; name: string; kind: string; status: string; currency: string; market: string; symbol?: string | null; tf?: string | null; started_at: string; stopped_at?: string | null; stop_reason?: string | null;
  capital: number; equity: number; pnl: number; open_value: number; qty: number; side?: string | null; entry?: number | null; price?: number | null; stop?: number | null; target?: number | null;
  /** a group's open positions */ open?: number | null; holding: boolean; /** when the open position was bought */ since?: string | null; unrealised: number; realised: number; trades: number; wins: number;
  /** null: the older trades aren't kept, so the sum isn't known */ charges?: number | null; days: Pt[]; recent: Pt[]; /** the share's closes from the session's first day; empty for a group, an options structure or no close */ hold: Pt[];
}
export interface CurTotals {
  currency: string; sessions: number; capital: number; equity: number; pnl: number; today: number; open_value: number; worst_day: { date: string; pnl: number } | null; best_day: { date: string; pnl: number } | null;
  max_drawdown_pct: number; deepest_fall?: { pnl: number; pct: number; date: string; intraday?: boolean; at?: string; /** the clock `at` is on: "IST", "ET", "UTC" */ zone?: string; day_close?: number | null; held?: boolean } | null; curve: { t: string; pnl: number }[];
  /** the market's latest trading day, and that session's result when today is not a trading day (a weekend, a holiday) */ session?: string; session_pnl?: number | null;
}
interface OverRow { id: string; name: string; kind: string; currency: string; open_value: number; today: number; pnl: number; capital: number; session_pnl?: number | null }
export interface Overview { currencies: CurTotals[]; sessions: OverRow[]; rows?: PaperFacts[] }
/** One session on the page: what the list says of it, its figures, and its result today (null when it isn't running). */
export interface PaperRow extends Omit<PaperFacts, "status" | "capital" | "equity" | "pnl"> { status: LiveRow["status"]; instrument: LiveRow["instrument"]; cap_hit?: boolean; capital: number | null; equity: number | null; pnl: number | null; today: number | null }

const kindOf = (r: LiveRow) => { const i = r.instrument as { type?: string; signal?: boolean; maxOpen?: number }; return i?.type === "OPTIONS" ? "options" : i?.signal ? "signal" : i?.maxOpen ? "group" : "single"; };
/** The page's rows: the list's own order and states, with each session's figures. A session whose figures aren't in yet keeps its row, with none. */
export function joinRows(list: LiveRow[], over: Overview | null): PaperRow[] {
  const facts = new Map((over?.rows ?? []).map((r) => [r.id, r])), now = new Map((over?.sessions ?? []).map((r) => [r.id, r]));
  return list.map((r) => {
    const f = facts.get(r.id), n = now.get(r.id), on = r.status === "running", i = r.instrument ?? {} as LiveRow["instrument"];
    const base: PaperRow = { id: r.id, name: r.name, kind: n?.kind ?? kindOf(r), status: r.status, instrument: i, cap_hit: r.cap_hit, currency: n?.currency ?? i.currency ?? ((i.market ?? "IN") === "IN" ? "INR" : "USD"), market: i.market ?? "IN", symbol: i.symbol,
      started_at: r.started_at, stopped_at: r.stopped_at, stop_reason: r.stop_reason, capital: n?.capital ?? null, equity: n ? n.capital + n.pnl : null, pnl: n?.pnl ?? null, open_value: n?.open_value ?? 0, qty: 0, holding: !!n?.open_value, unrealised: 0, realised: 0,
      trades: 0, wins: 0, days: [], recent: [], hold: [], today: on && n ? n.session_pnl ?? n.today : null };
    return f ? { ...base, ...f, name: r.name, status: r.status, started_at: r.started_at, stopped_at: r.stopped_at, stop_reason: r.stop_reason ?? f.stop_reason } : base;
  });
}

export const KIND: Record<string, string> = { single: "Rules", group: "Group", options: "Options", signal: "Signals" };
export const MARKET: Record<string, string> = { IN: "India", US: "United States", CRYPTO: "Crypto", FX: "Currencies" };
const o = (value: string, label: string) => ({ value, label });
export const SINCE = [o("", "Any day"), o("7", "Last 7 days"), o("30", "Last 30 days"), o("90", "Last 90 days")];
export const POSITION = [o("", "Any"), o("on", "Holding now"), o("off", "Waiting for a rule")];
export const RESULT = [o("", "Any"), o("up", "In profit"), o("down", "In loss"), o("flat", "No change")];
export const DRAW = [o("", "Together"), o("each", "Each session")];
export const PERIOD = [o("", "Since the start"), o("7", "1 week"), o("30", "1 month"), o("90", "3 months")];
export const VERSUS = [o("", "Money started with"), o("hold", "Buying and holding"), o("none", "Nothing")];
/** each session as a box, or all of them as one table */
export const LOOK = [o("", "Boxes"), o("table", "Table")];
export const PAPER_VIEW = { show: "", market: "", kind: "", since: "", q: "", pos: "", tf: "", ret: "", draw: "", period: "", vs: "", cur: "", cols: "", look: "" };
export type PaperView = typeof PAPER_VIEW;
export const PAPER_FILTERS = ["show", "market", "kind", "since", "q", "pos", "tf", "ret"] as const;

export const isOn = (r: { status: string }) => r.status === "running" || r.status === "paused";
/** Return on the money it started with, in percent. */
export const retOf = (r: { pnl: number | null; capital: number | null }) => (r.pnl == null || !r.capital ? null : (r.pnl / r.capital) * 100);
/** What holding the share from the session's first day gave, in percent. */
export const holdRet = (r: { hold: Pt[] }) => (r.hold.length > 1 && r.hold[0][1] ? (r.hold[r.hold.length - 1][1] / r.hold[0][1] - 1) * 100 : null);
const back = (day: string, n: number) => new Date(Date.parse(`${day}T00:00:00Z`) - n * 86400_000).toISOString().slice(0, 10);

/** The first and last day a choice of period stands for: a number of days back from `last`, or the two days typed. */
export function spanOf(value: string, last: string): [string, string] {
  const c = parseCustom(value);
  return c?.kind === "dates" ? [c.from, c.to] : value && last ? [back(last, Number(value)), last] : ["", "9999"];
}
/** The sessions the filters leave. "Show" is the running ones when there are any, else all of them. */
export function pickSessions(rows: PaperRow[], f: PaperView, today: string): PaperRow[] {
  const on = rows.some(isOn), q = f.q.trim().toLowerCase(), [a, z] = spanOf(f.since, today);
  return rows.filter((r) => {
    if (f.show === "stopped" ? isOn(r) : f.show === "all" || !on ? false : !isOn(r)) return false;
    if (f.market && r.market !== f.market) return false;
    if (f.kind && r.kind !== f.kind) return false;
    if (f.tf && r.tf !== f.tf) return false;
    if (f.pos && (f.pos === "on") !== r.holding) return false;
    if (f.since && !(r.started_at.slice(0, 10) >= a && r.started_at.slice(0, 10) <= z)) return false;
    const x = retOf(r);
    if (f.ret && !(parseCustom(f.ret) ? inCustom(parseCustom(f.ret), x) : x != null && (f.ret === "up" ? x > 0 : f.ret === "down" ? x < 0 : x === 0))) return false;
    return !q || `${r.name} ${r.symbol ?? ""}`.toLowerCase().includes(q);
  });
}

export interface Together { capital: number; equity: number; pnl: number; holding: number; trades: number; wins: number; /** null when one of them can't be summed */ charges: number | null; open: number; today: number | null; n: number }
export function addUp(rows: PaperRow[]): Together {
  const t: Together = { capital: 0, equity: 0, pnl: 0, holding: 0, trades: 0, wins: 0, charges: 0, open: 0, today: null, n: rows.length };
  for (const r of rows) {
    t.capital += r.capital ?? 0; t.equity += r.equity ?? 0; t.pnl += r.pnl ?? 0; t.trades += r.trades; t.wins += r.wins; t.open += r.open_value; if (r.holding) t.holding += 1;
    t.charges = t.charges == null || r.charges == null ? null : t.charges + r.charges;
    if (r.today != null) t.today = (t.today ?? 0) + r.today;
  }
  return t;
}

/** The value a line stands at on each of `at`: its last point on or before it, `before` ahead of its first. */
export function stepped(points: Pt[], at: string[], before: number | null, key: (t: string) => number | string = (t) => t): (number | null)[] {
  let i = 0, now = before;
  return at.map((t) => { while (i < points.length && key(points[i][0]) <= key(t)) now = points[i++][1]; return now; });
}
const ms = (t: string) => Date.parse(t);
export interface Drawing { /** days, or moments when every session is of one day */ at: string[]; intraday: boolean; /** each session's value at each of `at` */ each: Map<string, (number | null)[]>; total: number[]; /** all of it held in the shares instead */ held: number[] | null; /** sessions with no one share to hold: left at the money they started with in `held` */ unheld: number }
/** Every session's value over the same days, and all of them together: a session counts at the money it started with before it began, and at its last value after it was
 * stopped. Sessions that have had only one day are drawn through that day, candle by candle. */
export function drawing(rows: PaperRow[], period = ""): Drawing | null {
  const own = rows.filter((r) => r.capital != null);
  if (!own.length) return null;
  const all = [...new Set(own.flatMap((r) => r.days.map((d) => d[0])))].sort();
  const [a, z] = spanOf(period, all[all.length - 1] ?? "");
  const intraday = all.length < 2, kept = intraday ? [...new Set(own.flatMap((r) => r.recent.map((d) => d[0])))].sort((x, y) => ms(x) - ms(y)) : all.filter((d) => d >= a && d <= z);
  const at = !intraday && kept.length < 2 ? all.slice(-2) : kept;
  if (at.length < 2) return null;
  const each = new Map(own.map((r) => [r.id, intraday ? stepped(r.recent, at, r.capital, ms) : stepped(r.days, at, r.capital)]));
  const total = at.map((_, i) => own.reduce((n, r) => n + (each.get(r.id)![i] ?? 0), 0));
  const can = own.filter((r) => r.hold.length > 1);
  const held = intraday || !can.length ? null : own.map((r) => (r.hold.length > 1 ? stepped(r.hold, at, r.hold[0][1]).map((c) => r.capital! * c! / r.hold[0][1]) : at.map(() => r.capital!))).reduce((m, l) => m.map((v, i) => v + l[i]));
  return { at, intraday, each, total, held, unheld: own.length - can.length };
}

/** The worst and the best day of a line of day closes that starts at `start`, and its worst fall from a high point. */
export function daysOf(days: string[], values: number[], start: number) {
  let worst: { date: string; pnl: number } | null = null, best: { date: string; pnl: number } | null = null, fall: { date: string; pnl: number; pct: number } | null = null, was = start, top = start;
  values.forEach((v, i) => {
    const d = v - was; was = v; top = Math.max(top, v);
    if (d < 0 && (!worst || d < worst.pnl)) worst = { date: days[i], pnl: d };
    if (d > 0 && (!best || d > best.pnl)) best = { date: days[i], pnl: d };
    if (v < top && (!fall || v - top < fall.pnl)) fall = { date: days[i], pnl: v - top, pct: top ? (v / top - 1) * 100 : 0 };
  });
  return { worst, best, fall } as { worst: { date: string; pnl: number } | null; best: { date: string; pnl: number } | null; fall: { date: string; pnl: number; pct: number } | null };
}
/** Those of some sessions together, from the days each has been through. A first day counts too: its move is from the money the session started with (31 Dec 2026: a session 1.3%
 * down since the morning read "Worst fall: none yet" beside it, as a line needs two days to be drawn by day). */
export function dayMoves(rows: PaperRow[], start: number) {
  const own = rows.filter((r) => r.capital != null), days = [...new Set(own.flatMap((r) => r.days.map((d) => d[0])))].sort(), each = own.map((r) => stepped(r.days, days, r.capital));
  return daysOf(days, days.map((_, i) => each.reduce((n, v) => n + (v[i] ?? 0), 0)), start);
}
/** The clock some sessions' times are read by: their market's, when it is the same one; null when they are of several. */
export const clockOf = (rows: Pick<PaperRow, "instrument">[]): string | null => { const z = new Set(rows.map((r) => tzOf(r.instrument))); return z.size === 1 ? [...z][0] : null; };
/** One session's two lines for its small box: itself and the share held, over the same days, both in percent of the start. */
export function boxOf(r: PaperRow): { at: string[]; own: number[]; hold: number[] | null } | null {
  const cap = r.capital;
  if (!cap) return null;
  const pc = (v: number, base: number) => (v / base - 1) * 100;
  if (r.days.length > 1 || r.hold.length > 1) {
    const at = [...new Set([...r.days, ...r.hold].map((d) => d[0]))].sort();
    return { at, own: stepped(r.days, at, cap).map((v) => pc(v!, cap)), hold: r.hold.length > 1 ? stepped(r.hold, at, r.hold[0][1]).map((v) => pc(v!, r.hold[0][1])) : null };
  }
  return r.recent.length > 1 ? { at: r.recent.map((p) => p[0]), own: r.recent.map((p) => pc(p[1], cap)), hold: null } : null;
}

const NUMBERS = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"];
export const inWord = (n: number) => NUMBERS[n] ?? String(n);
/** A gain or a loss in money, with its sign: "+₹3,258", "−$120", "₹0". */
export const gainText = (v: number | null | undefined, cur?: string | null, dp = 0): string => { const s = money(v, cur, dp); return (v ?? 0) > 0 && /[1-9]/.test(s) ? `+${s}` : s; };

/** What a session made today at its account's value now: the day's figure is read with every session's, once in 30 seconds, and the account every 3, so a trade just closed read
 * "Today ₹0" beside "Made so far −₹1,011". */
export const dayNow = (today: number, was: number | null | undefined, now: number | null | undefined): number => (was == null || now == null ? today : today + now - was);
