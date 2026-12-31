import { sectorName } from "./sectorName";
import { fits, parseCustom } from "../components/viz/chips";
import { MARKS, scanNotes } from "./scanNotes";
import type { Region } from "./research";

/* The trend scan (/research/scan, Release 249): every ready-made rule and every company of a group at once. The server says which rule each company meets, the day it
 * matched and the numbers behind it (backend/app/scan_grid.py); what is here only picks, orders and counts them. Tested in unit/scan70.test.mjs. */

export interface ScanInfo { id: string; name: string; text: string; rules: string[]; within: number }
/** A match: how many sessions before the latest one, its day, and the numbers. */
export type Match = [number, string, string];
export interface GridRow { symbol: string; name: string | null; currency: string | null; price: number; chg: number | null; as_of: string | null; sector?: string | null; industry?: string | null; market_cap?: number | null;
  from_high?: number | null; over_200?: number | null; vol_x?: number | null; chg_1y?: number | null; line?: number[]; stage?: number | null; stage_days?: number | null; stage_capped?: boolean | null;
  st_up?: boolean | null; st_days?: number | null; signal?: "fresh" | "st_s2" | "stage2" | null; matches: Record<string, Match> }
export interface GridOut { set: string; name: string; market: Region; rows: GridRow[]; counts: Record<string, number>; checked: number; asked: number; as_of: string | null; updated_at: string | null; stored: boolean;
  live: boolean; last_close: boolean; whole_session: boolean; settling: boolean; missing: string[]; problems: string[] }

export const OWN = "custom";
export const SCAN_PAGE = { scan: "", held: "", sec: "", q: "", show: "hit", ord: "rule", col: "kind", cols: "" };
export type ScanPage = typeof SCAN_PAGE;
export const SCAN_FILTERS = ["scan", "held", "sec", "q"] as const;
export const HELD = [{ value: "", label: "Its own days" }, { value: "1", label: "Latest close" }, { value: "2", label: "Last 2 sessions" }, { value: "3", label: "Last 3 sessions" }];
export const SHOW = [{ value: "hit", label: "Matches only" }, { value: "two", label: "Two rules or more" }, { value: "all", label: "Every company" }];
export const ORDER = [{ value: "rule", label: "By rule" }, { value: "most", label: "Most rules first" }, { value: "new", label: "Newest match first" }, { value: "year", label: "Past year, best first" }, { value: "name", label: "Name" }];
export const COLOUR = [{ value: "kind", label: "Kind of rule" }, { value: "when", label: "When it matched" }, { value: "year", label: "Past year" }];

/** What kind of thing each rule finds: strength, a turn or a pause, weakness. The person's own rules are none of the three. */
export type Kind = "up" | "gold" | "down" | "blue";
const KIND: Record<string, Kind> = { st_s2: "up", high52: "up", golden_cross: "up", volume_surge: "up", bb_squeeze: "up", rsi_bounce: "gold", pullback: "gold", near_low52: "down" };
export const kindOf = (rule: string): Kind => KIND[rule] ?? "blue";
/** A rule's name where there is little room: "Golden cross (50/200)" as "Golden cross". */
export const shortRule = (name: string): string => name.replace(/ \([^)]*\)$/, "");

/** The matches of a row that count: those of the last `held` sessions when that is asked. */
export function held(r: GridRow, f: Pick<ScanPage, "held">): Record<string, Match> {
  if (!f.held) return r.matches;
  const own = parseCustom(f.held), ok = (n: number) => (own ? fits(f.held, n + 1) : n < Number(f.held));
  return Object.fromEntries(Object.entries(r.matches).filter(([, m]) => ok(m[0])));
}
/** The companies that stay: by the rule, how long ago it matched, the sector and the words typed; and by how many rules they meet. */
export function filterRows(rows: GridRow[], f: ScanPage): GridRow[] {
  const t = f.q.trim().toUpperCase();
  return rows.map((r) => ({ ...r, matches: held(r, f) })).filter((r) => {
    const n = Object.keys(r.matches).length;
    return (!t || r.symbol.includes(t) || (r.name ?? "").toUpperCase().includes(t)) && (!f.sec || sectorName(r.sector) === f.sec)
      && (f.show === "all" ? true : f.scan ? !!r.matches[f.scan] && (f.show !== "two" || n > 1) : n > (f.show === "two" ? 1 : 0));
  });
}
const newest = (r: GridRow) => Math.min(99, ...Object.values(r.matches).map((m) => m[0]));
/** The companies' order, across the picture and down the list: the first rule they meet (the one picked comes first of all), then how many. */
export function orderRows(rows: GridRow[], rules: string[], f: ScanPage): GridRow[] {
  const order = f.scan ? [f.scan, ...rules.filter((r) => r !== f.scan)] : rules, first = (r: GridRow) => { const i = order.findIndex((x) => r.matches[x]); return i < 0 ? 99 : i; };
  const n = (r: GridRow) => Object.keys(r.matches).length, by = (a: number, b: number) => a - b;
  return [...rows].sort((a, b) => (f.ord === "most" ? by(n(b), n(a)) : f.ord === "new" ? by(newest(a), newest(b)) : f.ord === "year" ? by(b.chg_1y ?? -1e9, a.chg_1y ?? -1e9) : 0)
    || (f.ord === "name" ? a.symbol.localeCompare(b.symbol) : by(first(a), first(b)) || by(n(b), n(a)) || a.symbol.localeCompare(b.symbol)));
}
/** How many of the companies that show meet each rule. */
export const countsOf = (rows: GridRow[], rules: string[]): Record<string, number> => Object.fromEntries(rules.map((id) => [id, rows.filter((r) => r.matches[id]).length]));

/** A dot's colour: the kind of rule, whether it matched on the latest close or before it, or how the company's year went. */
export function dotTone(r: GridRow, rule: string, by: string): "up" | "gold" | "down" | "blue" | "sand" {
  if (by === "when") return r.matches[rule][0] === 0 ? "blue" : "sand";
  if (by === "year") return r.chg_1y == null ? "sand" : r.chg_1y >= 0 ? "up" : "down";
  return kindOf(rule);
}

/** The figures under the picture. "Fresh" is a Supertrend that turned up in the last few days; it and "already" are only known where the days were kept. */
export function toldOf(rows: GridRow[]) {
  const st = rows.filter((r) => r.matches.st_s2), split = st.every((r) => r.signal === "fresh" || r.signal === "st_s2");
  return { any: rows.filter((r) => Object.keys(r.matches).length).length, two: rows.filter((r) => Object.keys(r.matches).length > 1).length, fresh: split ? st.filter((r) => r.signal === "fresh").length : null,
    already: split ? st.filter((r) => r.signal === "st_s2").length : null, both: st.length, stage2: rows.some((r) => r.stage != null) ? rows.filter((r) => r.stage === 2 && r.st_up === false).length : null };
}

interface OwnRow { symbol: string; name: string | null; currency: string | null; price: number; chg: number | null; as_of: string; days_ago: number; day: string; detail: string }
/** The person's own rules as one more rule of the grid: each match beside the company's others, and one that meets no other rule as a company of its own. */
export function withOwn(rows: GridRow[], own: OwnRow[] | null): GridRow[] {
  if (!own) return rows;
  const at = new Map(own.map((o) => [o.symbol, [o.days_ago, o.day, o.detail] as Match])), known = new Set(rows.map((r) => r.symbol));
  return [...rows.map((r) => (at.has(r.symbol) ? { ...r, matches: { ...r.matches, [OWN]: at.get(r.symbol)! } } : r)),
    ...own.filter((o) => !known.has(o.symbol)).map((o) => ({ symbol: o.symbol, name: o.name, currency: o.currency, price: o.price, chg: o.chg, as_of: o.as_of, matches: { [OWN]: at.get(o.symbol)! } }))];
}

/** A row's match to date it by: the picked rule's, or the newest of any. */
export function bestMatch(r: GridRow, picked: string): { id: string; m: Match } | null {
  const id = picked && r.matches[picked] ? picked : Object.keys(r.matches).sort((a, b) => r.matches[a][0] - r.matches[b][0])[0];
  return id ? { id, m: r.matches[id] } : null;
}

/** What a match stands on. A person's own rules are read as they are run, the ready-made ones after the close, so while a session is going the two differ:
 * a match of today's candle is on its last price so far, never on a "close" (31 Dec 2026: own rules run at 11:00 said "28 Oct, on the latest close"). */
export function matchAgo(n: number, id: string, on: { live?: boolean; own?: boolean; /** judged on the last whole session: a rule on a day's volume */ whole?: boolean }): string {
  if (n > 0) return `${n} session${n === 1 ? "" : "s"} before it`;
  return on.whole && id !== OWN ? "on the last whole session" : (id === OWN ? on.own : on.live) ? "on today's last price" : "on the latest close";
}

/** LIVE14B-009: what the numbers of several rows say in the same words (the special sessions their averages count) is said once, under the list. */
export function saidOnce(rows: GridRow[]): { rows: GridRow[]; notes: string[] } {
  const keys = rows.flatMap((r) => Object.keys(r.matches).map((id) => [r, id] as const)), said = scanNotes(keys.map(([r, id]) => r.matches[id][2]));
  if (!said.notes.length) return { rows, notes: [] };
  const words = new Map(keys.map(([r, id], i) => [`${r.symbol} ${id}`, MARKS.reduce((t, m) => t.replace(m, ""), said.details[i] ?? "")]));
  return { rows: rows.map((r) => ({ ...r, matches: Object.fromEntries(Object.entries(r.matches).map(([id, m]) => [id, [m[0], m[1], words.get(`${r.symbol} ${id}`) ?? m[2]] as Match])) })), notes: said.notes };
}
/** The rules a daily alert can watch: the ready-made ones, then the scans the person keeps for the market shown, said to be theirs. */
export const alertScans = (made: { id: string; name: string }[], own: { id: string; name: string }[] | undefined): { id: string; name: string }[] =>
  [...made.map(({ id, name }) => ({ id, name })), ...(own ?? []).filter((x) => !made.some((s) => s.id === x.id)).map((x) => ({ id: x.id, name: `${x.name}, your own` }))];
