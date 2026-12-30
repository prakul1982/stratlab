/* The F&O changes page's choices and sums (web249, page 68): what a filter keeps, a row of the picture for each kind (or stock), one mark for each day in it, and where its
 * names fit. No React; checked in unit/fo-view.test.mjs. */
import { parseCustom } from "../components/viz/chips";
import { TYPED } from "./viewState";
import type { FoEvent, FoKind } from "./foChanges";

export const FO_VIEW = { kind: "", when: "", stock: "", seg: "", src: "", q: "", by: "", size: "", period: "", cols: "", as: "" };
export const FO_FILTERS = ["kind", "when", "stock", "seg", "src", "q"] as const;
export type FoChoices = typeof FO_VIEW;
export const KINDS: FoKind[] = ["entry", "exit", "lot", "rename", "expiry", "circular"];
// a rename is its own kind (DC-017: ICICIPRULI's new symbol read as one stock leaving and another entering)
export const KIND_NAME: Record<FoKind, string> = { entry: "Joining", exit: "Leaving", lot: "Lot size", rename: "New name", expiry: "Expiry rule", circular: "Exchange notice" };
export const KIND_TONE: Record<FoKind, string> = { entry: "up", exit: "down", lot: "blue", rename: "ink", expiry: "gold", circular: "flat" };

const o = (value: string, label: string) => ({ value, label });
export const KIND_PICKS = [o("", "All"), ...KINDS.map((k) => o(k, KIND_NAME[k]))];
export const WHEN = [o("", "Any day"), o("ahead", "Still ahead"), o("30", "The last 30 days"), o("90", "The last 90 days"), o("past", "Already happened")];
export const SEGMENTS = [o("", "Both"), o("stock", "Stocks"), o("index", "Indices"), o("none", "Names neither")];
export const SOURCES = [o("", "Any"), o("circular", "An exchange circular"), o("file", "The contract file alone")];
export const GROUPS = [o("", "Kind"), o("stock", "Stock"), o("seg", "Index or stock")];
export const SIZED = [o("", "Shares affected"), o("lot", "Change in the lot"), o("same", "All alike")];
export const PERIODS = [o("", "All that is held"), o("12", "12 months"), o("6", "6 months"), o("3", "3 months"), o("1", "1 month")];
export const FO_ALLOWED = { kind: ["", ...KINDS], when: [...WHEN.map((x) => x.value), TYPED], seg: SEGMENTS.map((x) => x.value), src: SOURCES.map((x) => x.value), by: GROUPS.map((x) => x.value), size: SIZED.map((x) => x.value), period: [...PERIODS.map((x) => x.value), TYPED], as: ["", "picture", "list"] };

const MS = 86_400_000, at = (d: string) => Date.parse(`${d.slice(0, 10)}T00:00:00Z`);
export const addDays = (d: string, n: number) => new Date(at(d) + n * MS).toISOString().slice(0, 10);
export const daysTo = (from: string, to: string) => Math.round((at(to) - at(from)) / MS);
export const symbolsOf = (e: FoEvent): string[] => (e.symbol ? [e.symbol] : e.symbols ?? []);
const INDEX = /^(?:NIFTY|(?:BANK|FIN|MIDCP)NIFTY|NIFTYNXT50|SENSEX(?:50)?|BANKEX)$/;
export const segmentOf = (e: FoEvent): "stock" | "index" | "none" => e.segment ?? (!symbolsOf(e).length ? "none" : symbolsOf(e).every((s) => INDEX.test(s)) ? "index" : "stock");
export const circularsOf = (e: FoEvent) => (e.sources ?? []).filter((s) => s.no || s.url);
/** The notices a row names: its circulars, and the contract file only when that is all it rests on (VR1-081). */
export const sourcesOf = (e: FoEvent) => { const c = circularsOf(e); return c.length ? c : e.sources ?? []; };
/** "NSE/FAOP/76865" as the page writes it. */
export const noticeNo = (no: string) => no.replace(/^NSE\//, "");

export function keptFo(events: FoEvent[], f: FoChoices, today: string, mine: Set<string>): FoEvent[] {
  const q = f.q.trim().toUpperCase(), own = parseCustom(f.when);
  const day = (d: string) => (!f.when ? true : own?.kind === "dates" ? d >= own.from && d <= own.to : f.when === "ahead" ? d >= today : f.when === "past" ? d < today : d <= today && d >= addDays(today, -Number(f.when)));
  return events.filter((e) => (!f.kind || e.kind === f.kind) && day(e.date) && (!f.stock || (f.stock === "mine" ? symbolsOf(e).some((s) => mine.has(s)) : symbolsOf(e).includes(f.stock)))
    && (!f.seg || segmentOf(e) === f.seg) && (!f.src || (circularsOf(e).length > 0) === (f.src === "circular"))
    && (!q || symbolsOf(e).some((s) => s.includes(q)) || (e.was_symbol ?? "").includes(q) || (e.subject ?? "").toUpperCase().includes(q) || e.text.toUpperCase().includes(q) || (e.sources ?? []).some((s) => s.no.toUpperCase().includes(q))));
}
/** What is still ahead first, soonest first; then what has passed, newest first. */
export const inOrder = (events: FoEvent[], today: string): FoEvent[] =>
  [...events].sort((a, b) => { const x = a.date >= today, y = b.date >= today; return x !== y ? (x ? -1 : 1) : x ? a.date.localeCompare(b.date) : b.date.localeCompare(a.date); });

/** The days drawn: all that is held, a stretch with today in its middle, or two days typed. Always with today in it unless the reader chose otherwise. */
export function spanOfFo(events: FoEvent[], today: string, period: string): { from: string; to: string } {
  const own = parseCustom(period);
  if (own?.kind === "dates") return { from: own.from, to: own.to };
  if (period) { const half = Math.round(Number(period) * 30.44 / 2); return { from: addDays(today, -half), to: addDays(today, half) }; }
  const ds = [...events.map((e) => e.date), today].sort();
  return { from: addDays(ds[0], -4), to: addDays(ds[ds.length - 1], 12) };
}

export interface LaneMark { id: string; day: string; events: FoEvent[]; names: string[]; tone: string; /** what sizes it */ size: number }
export interface DateLane { id: string; name: string; marks: LaneMark[]; n: number; /** its marks don't say their names (a notice names many things, or none) */ quiet: boolean }
const lotMove = (e: FoEvent) => (e.was && e.now ? Math.abs(e.now / e.was - 1) * 100 : 0);
export const ROWS_MOST = 10;

/** A row for each kind (stock, segment), a mark in it for each day something of it happens. By stock: the ones with the most changes, then a row for the rest. */
export function dateLanes(events: FoEvent[], span: { from: string; to: string }, by: string, size: string): DateLane[] {
  const inside = events.filter((e) => e.date >= span.from && e.date <= span.to), rows = new Map<string, { name: string; list: FoEvent[]; quiet: boolean }>();
  const put = (id: string, name: string, e: FoEvent, quiet: boolean) => { const r = rows.get(id) ?? { name, list: [], quiet }; r.list.push(e); rows.set(id, r); };
  if (by === "stock") {
    const n = new Map<string, number>(); for (const e of inside) for (const s of symbolsOf(e)) n.set(s, (n.get(s) ?? 0) + 1);
    const top = [...n].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, ROWS_MOST).map((x) => x[0]);
    for (const s of top) for (const e of inside) if (symbolsOf(e).includes(s)) put(s, s, e, true);
    for (const e of inside) if (!symbolsOf(e).some((s) => top.includes(s))) put("*", symbolsOf(e).length || n.size > ROWS_MOST ? "Everything else" : "No stock named", e, true);
  } else if (by === "seg") for (const k of ["stock", "index", "none"] as const) for (const e of inside) { if (segmentOf(e) === k) put(k, { stock: "Stocks", index: "Indices", none: "Names neither" }[k], e, k === "none"); }
  else for (const k of KINDS) for (const e of inside) if (e.kind === k) put(k, KIND_NAME[k], e, k === "circular" || k === "expiry");
  return [...rows].map(([id, r]) => {
    const days = new Map<string, FoEvent[]>(); for (const e of r.list) days.set(e.date, [...(days.get(e.date) ?? []), e]);
    return { id, name: r.name, n: r.list.length, quiet: r.quiet, marks: [...days].sort((a, b) => a[0].localeCompare(b[0])).map(([day, es]) => {
      const names = [...new Set(es.flatMap(symbolsOf))], kinds = new Set(es.map((e) => e.kind));
      return { id: `${id}:${day}`, day, events: es, names, tone: kinds.size === 1 ? KIND_TONE[es[0].kind] : "blue", size: size === "same" ? 1 : size === "lot" ? Math.max(0, ...es.map(lotMove)) : Math.max(1, names.length, es.length) };
    }) };
  });
}

export interface Placed { x: number; r: number; /** its names, beside it, one under another */ names: string[]; side: "right" | "left"; /** how many, written in it, where its names don't fit */ count: number }
export const NAMES_MOST = 7, LINE = 15, CHAR = 7.3;
/** Where each mark's names stand: to its right when the next mark leaves room for them, else to its left, else a circle with how many there are. */
export function placeMarks(marks: LaneMark[], X: (day: string) => number, w: number, o: { quiet: boolean; most: number; left?: number }): Placed[] {
  const R = (m: LaneMark) => (m.size <= 1 ? 5.5 : 5.5 + Math.sqrt(m.size - 1) / Math.sqrt(Math.max(2, o.most) - 1) * 15);
  const out = marks.map((m): Placed => ({ x: X(m.day), r: Math.min(20.5, R(m)), names: [], side: "right", count: 0 }));
  let edge = o.left ?? 0;                           // how far right what is drawn so far reaches
  marks.forEach((m, i) => {
    const p = out[i], wide = Math.max(0, ...m.names.map((n) => n.length)) * CHAR + 6, next = i + 1 < out.length ? out[i + 1].x - out[i + 1].r - 6 : w;
    const fits = !o.quiet && m.names.length > 0 && m.names.length <= NAMES_MOST;
    if (fits) p.r = Math.min(p.r, 9);
    if (fits && p.x + p.r + 6 + wide <= next) { p.names = m.names; edge = p.x + p.r + 6 + wide; }
    else if (fits && p.x - p.r - 6 - wide >= edge + 4) { p.names = m.names; p.side = "left"; edge = p.x + p.r; }
    else { const n = Math.max(m.names.length, m.events.length); if (n > 1 && !(o.quiet && n < 10)) { p.count = n; p.r = Math.max(p.r, 10); } edge = p.x + p.r; }
  });
  return out;
}

const word = (n: number) => ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"][n] ?? String(n);
/** The page's first sentence: how much is still ahead, and the joining and leaving in it. */
export function foLine(events: FoEvent[], today: string, day: (iso: string) => string): string {
  const ahead = events.filter((e) => e.date >= today).sort((a, b) => a.date.localeCompare(b.date));
  if (!ahead.length) { const last = events.filter((e) => e.kind !== "circular").sort((a, b) => b.date.localeCompare(a.date))[0]; return `No change is still ahead.${last ? ` The last one was on ${day(last.date)}.` : ""}`; }
  const part = (k: FoKind, one: string, many: string) => { const l = ahead.filter((e) => e.kind === k); return l.length ? `${word(l.length).toLowerCase()} ${l.length === 1 ? one : many} ${l[0].date === l[l.length - 1].date ? "on" : "by"} ${day(l[l.length - 1].date)}` : ""; };
  const joins = part("entry", "share joins", "shares join"), says = [joins, joins ? part("exit", "leaves", "leave") : part("exit", "share leaves", "shares leave"), part("lot", "lot size changes", "lot sizes change")].filter(Boolean).slice(0, 2);
  return `${ahead.length} change${ahead.length === 1 ? " is" : "s are"} still ahead${says.length ? `: ${says.join(" and ")}` : ""}.`;
}
/** "today", "tomorrow", "in 3 days"; nothing for a day that has passed. */
export const awayWords = (date: string, today: string) => { const n = daysTo(today, date); return n < 0 ? "" : n === 0 ? "today" : n === 1 ? "tomorrow" : `in ${n} days`; };

/** What a kind of change does to `n` names, in a few words: "7 shares join F&O". */
export const didWhat = (kind: FoKind, n: number): string => ({ entry: n === 1 ? "1 share joins F&O" : `${n} shares join F&O`, exit: n === 1 ? "1 share leaves F&O" : `${n} shares leave F&O`, lot: n === 1 ? "1 lot size changes" : `${n} lot sizes change`,
  rename: n === 1 ? "1 new name" : `${n} new names`, expiry: n === 1 ? "1 expiry rule changes" : `${n} expiry rules change`, circular: n === 1 ? "1 notice" : `${n} notices` }[kind]);
export interface DayChip { id: string; name: string; /** 925 to 1,100 */ was?: string; now?: string; index: boolean }
export interface DayLine { kind: FoKind; events: FoEvent[]; chips: DayChip[] }
export interface FoDay { date: string; lines: DayLine[]; events: FoEvent[] }
/** The changes by the day they start, a line for each kind and a chip for each name: what the list keeps when no day is chosen is what is still ahead. */
export function foDays(rows: FoEvent[], today: string, when: string): FoDay[] {
  const kept = when ? rows : rows.filter((e) => e.date >= today), days = new Map<string, FoEvent[]>();
  for (const e of kept) days.set(e.date, [...(days.get(e.date) ?? []), e]);
  const n = (v: number) => v.toLocaleString("en-IN");
  return [...days].map(([date, events]) => ({ date, events, lines: KINDS.filter((k) => events.some((e) => e.kind === k)).map((kind): DayLine => {
    const mine = events.filter((e) => e.kind === kind), seen = new Set<string>();
    const chips = mine.flatMap((e) => symbolsOf(e).map((name): DayChip => ({ id: `${e.id}:${name}`, name, index: segmentOf(e) === "index", ...(kind === "lot" && e.was != null && e.now != null ? { was: n(e.was), now: n(e.now) } : kind === "rename" && e.was_symbol ? { was: e.was_symbol } : {}) }))).filter((c) => { const k = `${c.name}:${c.now ?? ""}`; if (seen.has(k)) return false; seen.add(k); return true; });
    return { kind, events: mine, chips };
  }) }));
}
