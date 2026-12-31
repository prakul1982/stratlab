import type { NotebookItem, OptBtResult, OptBtTrade, OptionStrategy } from "./types";
import { parseCustom } from "../components/viz/chips";
import { limitOn } from "./options";
import { addDays } from "./dateInput";

/* The sums behind the options backtest's page: what its settings ask the server for, a bar for every expiry (or trade, month, quarter), its figures, and how the underlying's move and the result went together.
 * Pure, with unit tests. */
const o = (value: string, label: string) => ({ value, label });
export const OPT_VIEW = { period: "365", enter: "dte:3", stop: "", hold: "0", vix: "", tgt: "", slip: "0.5", lots: "", measure: "", colour: "", group: "", show: "", cols: "", tcols: "" };
export type OptView = typeof OPT_VIEW;
export const OPT_SETTINGS = ["period", "enter", "stop", "hold", "vix", "tgt", "slip", "lots"] as const;
export const OPT_PERIOD = [o("90", "The last 3 months"), o("180", "The last 6 months"), o("365", "The last year"), o("730", "The last 2 years"), o("1095", "The last 3 years")];
export const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"];
export const ENTER = [...[1, 2, 3, 5, 10].map((n) => o(`dte:${n}`, `${n} day${n === 1 ? "" : "s"} before expiry`)), ...WEEKDAYS.map((d, i) => o(`day:${i}`, `Every ${d}`))];
export const HOLD = [o("0", "To expiry"), ...[1, 2, 3, 5, 10].map((n) => o(String(n), `${n} day${n === 1 ? "" : "s"} at most`))];
export const SLIP = [o("0", "None"), o("0.5", "0.5% a leg"), o("1", "1% a leg"), o("2", "2% a leg")];
export const MEASURE = [o("", "Rupees after costs"), o("gross", "Rupees before costs"), o("pct", "Percent of the money set")];
export const COLOUR = [o("", "Made or lost"), o("why", "How it ended"), o("part", "Seen or unseen")];
export const GROUP = [o("", "Expiry"), o("trade", "Trade"), o("month", "Month"), o("quarter", "Quarter")];
export const SHOWN = [o("", "All"), o("won", "Made money"), o("lost", "Lost money"), o("stop", "Stopped out"), o("target", "Hit the target")];

type Limit = { type: OptionStrategy["risk"]["stopType"]; value: number };
/** a limit in a few words, for a choice's face */
export const limitShort = ({ type, value }: Limit): string => (!limitOn(type, value) ? "None" : type === "amount" ? `₹${value.toLocaleString("en-IN")}` : `${value}% of premium`);
export const built = (s: OptionStrategy, what: "stop" | "tgt"): Limit => (what === "stop" ? { type: s.risk.stopType, value: s.risk.stop } : { type: s.risk.tgtType, value: s.risk.tgt });
/** the steps a stop or a target offers: the builder's own first */
export const limits = (own: Limit) => [o("", limitShort(own)), ...(limitOn(own.type, own.value) ? [o("0", "None")] : []), ...[20, 30, 50, 100].filter((n) => own.type !== "credit_pct" || own.value !== n).map((n) => o(String(n), `${n}% of premium`))];
const typed = (v: string): number | null => { const c = parseCustom(v); return c?.kind === "number" ? c.n : null; };
const limitOf = (v: string, own: Limit): Limit => { const n = v === "" ? NaN : typed(v) ?? Number(v); return !Number.isFinite(n) ? own : n > 0 ? { type: "credit_pct", value: n } : { type: "none", value: 0 }; };

const bandOf = (v: { min: number; max: number } | null | undefined) => (v && (v.min || v.max) ? v : null);
const bandWords = (v: { min: number; max: number } | null) => (!v ? "Off" : !v.min ? `Under ${v.max}` : !v.max ? `Over ${v.min}` : `${v.min} to ${v.max}`);
/** India VIX's band: the builder's own first, when it has one */
export const bands = (s: OptionStrategy) => { const own = bandOf(s.vix); return [o("", bandWords(own)), ...(own ? [o("off", "Off")] : []), o("0-15", "Under 15"), o("15-20", "15 to 20"), o("20-0", "Over 20")]; };
export function vixOf(v: string, s: OptionStrategy): { min: number; max: number } | null {
  const c = parseCustom(v), m = v.match(/^(\d+)-(\d+)$/);
  return c?.kind === "range" ? { min: c.from ?? 0, max: c.to ?? 0 } : m ? { min: Number(m[1]), max: Number(m[2]) } : v === "off" ? null : bandOf(s.vix);
}
export const lotsOf = (v: string, s: OptionStrategy): number => { const n = v === "" ? NaN : typed(v) ?? Number(v); return Number.isFinite(n) && n >= 1 ? Math.round(n) : s.sizing.lots; };
export const lotChoices = (s: OptionStrategy) => [o("", String(s.sizing.lots)), ...[1, 2, 5, 10].filter((n) => n !== s.sizing.lots).map((n) => o(String(n), String(n)))];

/** the first and the last day asked for; the last is yesterday, unless the days were typed */
export function spanOf(period: string, today: string): { start: string; end: string } {
  const c = parseCustom(period);
  return c?.kind === "dates" ? { start: c.from, end: c.to } : { start: addDays(today, -(Number(period) || 365)), end: addDays(today, -1) };
}
export type Entry = { mode: "dte"; dte: number } | { mode: "weekday"; weekday: number } | { mode: "signal"; notebook: string };
export function entryOf(v: string): Entry {
  const [k, x] = [v.slice(0, v.indexOf(":")), v.slice(v.indexOf(":") + 1)], n = typed(v);
  if (n != null) return { mode: "dte", dte: Math.min(40, Math.max(1, Math.round(n))) };
  if (k === "nb" && x) return { mode: "signal", notebook: x };
  if (k === "day" && /^[0-4]$/.test(x)) return { mode: "weekday", weekday: Number(x) };
  return { mode: "dte", dte: k === "dte" && Number(x) >= 1 ? Math.min(40, Number(x)) : 3 };
}
export const daysHeld = (v: string): number => Math.min(60, Math.max(0, Math.round(typed(v) ?? (Number(v) || 0))));
export const slipOf = (v: string): number => Math.min(10, Math.max(0, typed(v) ?? (Number.isFinite(Number(v)) ? Number(v) : 0.5)));

/** The structure as this test takes it: the builder's, with the stop, the target, the VIX band and the lots picked here. The builder's own draft is not changed. */
export function testedAs(s: OptionStrategy, f: OptView): OptionStrategy {
  const stop = limitOf(f.stop, built(s, "stop")), tgt = limitOf(f.tgt, built(s, "tgt"));
  return { ...s, risk: { ...s.risk, stopType: stop.type, stop: stop.value, tgtType: tgt.type, tgt: tgt.value }, sizing: { ...s.sizing, lots: lotsOf(f.lots, s) }, vix: vixOf(f.vix, s) };
}
/** What the server is asked: the same words for the same settings, so a result knows whether it is still the page's own. */
export function askOf(s: OptionStrategy, f: OptView, today: string, books: Pick<NotebookItem, "id" | "name">[] = []) {
  const e = entryOf(f.enter);
  return { strategy: testedAs(s, f), entry: { mode: e.mode, dte: e.mode === "dte" ? e.dte : 3, weekday: e.mode === "weekday" ? e.weekday : 3, ...(e.mode === "signal" ? { notebook: e.notebook, name: books.find((n) => n.id === e.notebook)?.name ?? "" } : {}) },
    exit: { hold: daysHeld(f.hold) }, ...spanOf(f.period, today), slip: slipOf(f.slip) };
}

export type Ended = "stop" | "target" | "expiry" | "days" | "rules" | "open";
export const ENDED: Record<Ended, string> = { stop: "Stop", target: "Target", expiry: "Expiry", days: "Days held", rules: "The notebook's rules", open: "Still open" };
export const endedBy = (why: string): Ended => (/^stop/i.test(why) ? "stop" : /^target/i.test(why) ? "target" : /^held to expiry/i.test(why) ? "expiry" : /^held/i.test(why) ? "days" : /^still open/i.test(why) ? "open" : "rules");
const TONE: Record<Ended, string> = { expiry: "s3", stop: "s2", target: "up", days: "s4", rules: "s4", open: "muted" };

/** how far the underlying went while a trade was held, in percent */
export const moveOf = (t: OptBtTrade): number | null => (t.move !== undefined ? t.move : t.settle && t.forward ? (t.settle / t.forward - 1) * 100 : null);

export interface Step { id: string; day: string; name: string; trades: OptBtTrade[]; premium: number; exit: number; gross: number; costs: number; pnl: number; ended: Ended | null; unseen: boolean; open: boolean; strike: number | null; move: number | null }
const key = (t: OptBtTrade, by: string): string => (by === "trade" ? `${t.entry_t}-${t.expiry}` : by === "month" ? t.expiry.slice(0, 7) : by === "quarter" ? `${t.expiry.slice(0, 4)}-Q${Math.ceil(Number(t.expiry.slice(5, 7)) / 3)}` : t.expiry);
/** The trades gathered by expiry, month or quarter (or each on its own), oldest first, with what each came to. `ended` is how the most of them ended. */
export function steps(r: Pick<OptBtResult, "trades">, by = ""): Step[] {
  const map = new Map<string, OptBtTrade[]>();
  for (const t of [...r.trades].sort((a, b) => a.expiry.localeCompare(b.expiry) || a.entry_t.localeCompare(b.entry_t))) { const k = key(t, by); map.set(k, [...(map.get(k) ?? []), t]); }
  return [...map].map(([id, ts]) => {
    const sum = (get: (t: OptBtTrade) => number) => ts.reduce((a, t) => a + get(t), 0), count = new Map<Ended, number>();
    for (const t of ts) { const e = endedBy(t.why); count.set(e, (count.get(e) ?? 0) + 1); }
    const last = ts[ts.length - 1], one = ts.length === 1 ? last : null;
    return { id, day: last.expiry, name: id, trades: ts, premium: sum((t) => t.premium), exit: sum((t) => t.gross - t.premium), gross: sum((t) => t.gross), costs: sum((t) => t.costs), pnl: sum((t) => t.pnl),
      ended: [...count].sort((a, b) => b[1] - a[1])[0]?.[0] ?? null, unseen: ts[0].part === "unseen", open: ts.some((t) => !t.exit_t), strike: one ? one.atm : null, move: one ? moveOf(one) : null };
  });
}
export const valueOf = (x: Pick<Step, "pnl" | "gross">, measure: string, capital: number): number => (measure === "gross" ? x.gross : measure === "pct" ? (capital ? x.pnl / capital * 100 : 0) : x.pnl);
export const toneOf = (x: Step, colour: string): string => (colour === "why" ? TONE[x.ended ?? "open"] : colour === "part" ? (x.unseen ? "s2" : "s3") : x.pnl > 0 ? "up" : "down");
/** the colours drawn and what each says */
export function keysOf(xs: Step[], colour: string): { tone: string; name: string }[] {
  if (colour === "part") return [{ tone: "s3", name: "Seen while the rule was built" }, { tone: "s2", name: "Unseen" }];
  if (colour !== "why") return [{ tone: "up", name: "Made money" }, { tone: "down", name: "Lost money" }];
  return (Object.keys(ENDED) as Ended[]).filter((e) => xs.some((x) => x.ended === e)).map((e) => ({ tone: TONE[e], name: ENDED[e] }));
}
export const shown = (xs: Step[], by: string): Step[] => xs.filter((x) => (by === "won" ? x.pnl > 0 : by === "lost" ? x.pnl <= 0 : by === "stop" || by === "target" ? x.trades.some((t) => endedBy(t.why) === by) : true));

/** The worst fall of the account from its high, as a share and in rupees. */
export function deepest(equity: number[]): { pct: number; rs: number } {
  let hi = -Infinity, out = { pct: 0, rs: 0 };
  for (const v of equity) { hi = Math.max(hi, v); const p = hi > 0 ? (hi - v) / hi * 100 : 0; if (p > out.pct) out = { pct: p, rs: hi - v }; }
  return out;
}
const mean = (xs: number[]): number | null => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);
/** What kept a test out of the market, in its own words, most often first (31 Dec 2026: a test with no trade sent the reader to a shut box for it). */
export function leftOut(skips: Record<string, number> | undefined): string {
  const all = Object.entries(skips ?? {}).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1]);
  return all.length ? `Entries left out: ${all.map(([why, n]) => `${n} for ${why}`).join(", ")}.` : "No day fitted the entry you chose.";
}

export function averages(trades: OptBtTrade[]): { win: number | null; loss: number | null } {
  const done = trades.filter((t) => t.exit_t);
  return { win: mean(done.filter((t) => t.pnl > 0).map((t) => t.pnl)), loss: mean(done.filter((t) => t.pnl <= 0).map((t) => t.pnl)) };
}
/** Whether the wide moves hurt or helped: the third of the trades the underlying moved furthest in, against the rest. Nothing is said from under nine trades, or when both went the same way. */
export function moveSays(trades: OptBtTrade[], name: string): { title: string; wide: number; rest: number; from: number } | null {
  const xs = trades.filter((t) => t.exit_t && moveOf(t) != null).map((t) => ({ m: Math.abs(moveOf(t)!), p: t.pnl })).sort((a, b) => b.m - a.m), third = Math.floor(xs.length / 3);
  if (third < 3) return null;
  // the line is at the figure the page prints, and every trade that prints it or more is past it: "moved 1.7% or more" left out three rows that say 1.7% (31 Dec 2026)
  const said = (m: number) => Number(m.toFixed(1)), from = said(xs[third - 1].m), n = xs.filter((x) => said(x.m) >= from).length;
  if (n === xs.length) return null;
  const wide = mean(xs.slice(0, n).map((x) => x.p))!, rest = mean(xs.slice(n).map((x) => x.p))!;
  return wide < 0 === rest < 0 ? null : { title: wide < 0 ? `A big ${name} move is what hurts` : `A big ${name} move is what pays`, wide, rest, from };
}
