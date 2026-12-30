import { fits, parseCustom } from "../components/viz/chips";

/* The sums behind the trade journal's picture: which trades the filters keep, their figures, the bars under the running result and what the trades are broken down
 * by. The same sums as the server's (app/journal.py summary, breakdowns), for the trades a filter leaves. Pure, with unit tests. */

export type JNote = { tag?: string; notes?: string; links?: string[]; emotions?: string[]; mistakes?: string[]; stop?: number; target?: number; side?: "long" | "short" };
export type JTrade = {
  id: string; symbol: string; u: string; segment: string; segment_label: string; currency: string; side: "long" | "short" | null; entry_t: string; exit_t: string;
  qty: number; entry: number; exit: number; gross: number; charges: number; net: number; r: number | null; hold_s: number | null; hold_days: number;
  fills: number; src: "tradebook" | "pnl" | "manual" | "practice"; expired: boolean; charges_from: string; note: JNote;
  /** a delivery trade whose file's charges are less than its STT alone: the file left STT out (LIVE10B-039) */
  no_stt?: boolean;
};
export type JRow = { key: string; label?: string; n: number; win_rate: number; net: number; avg: number; gross: number; charges: number };
export type JSummary = {
  n: number; wins: number; flat?: number; losses: number; win_rate: number | null; avg_win: number | null; avg_loss: number | null; expectancy: number | null;
  profit_factor: number | null; gross: number; charges: number; net: number; charges_pct: number | null; max_dd: number; max_dd_pct: number | null;
  best: number | null; worst: number | null; avg_hold_days: number | null; first: string | null; last: string | null;
  streaks: { longest_win: number; longest_loss: number; current: { kind: "win" | "loss" | null; n: number } };
};

const o = (value: string, label: string) => ({ value, label });
export const TRADES = [o("", "All"), o("won", "Won"), o("lost", "Lost")];
export const SIDES = [o("", "Any"), o("long", "Long"), o("short", "Short"), o("none", "Not in the file")];
export const HELD = [o("", "Any"), o("c:0..0", "Same day"), o("c:1..5", "1 to 5 days"), o("c:6..30", "6 to 30 days"), o("c:31..", "Over 30 days")];
export const PLANNED = [o("", "Any"), o("on", "With a planned stop"), o("off", "Without one")];
export const ORDER = [o("", "By day sold"), o("bought", "By day bought"), o("size", "Best to worst")];
export const COLOUR = [o("", "Won or lost"), o("side", "Long or short"), o("segment", "Segment"), o("tag", "Setup")];
export const GROUP = [o("", "None"), o("week", "Week"), o("month", "Month"), o("company", "Company")];
export const JOURNAL_VIEW = { market: "", segment: "all", period: "", won: "", q: "", side: "", tag: "", held: "", plan: "", order: "", measure: "", colour: "", group: "", by: "", cols: "" };
export type JournalView = typeof JOURNAL_VIEW;
/** what the server narrows (its checks are then of those trades alone) and what the page does */
export const JOURNAL_FILTERS = ["market", "segment", "period", "won", "q", "side", "tag", "held", "plan"] as const;
export const OWN_FILTERS = ["won", "q", "side", "tag", "held", "plan"] as const;

/** The two days a period asks the server for: a year, a financial year ("fy2025": April 2025 to March 2026), or two days typed. */
export function periodDays(value: string): { start: string; end: string } {
  const y = /^(fy)?(\d{4})$/.exec(value), c = parseCustom(value);
  if (y) return y[1] ? { start: `${y[2]}-04-01`, end: `${Number(y[2]) + 1}-03-31` } : { start: `${y[2]}-01-01`, end: `${y[2]}-12-31` };
  return c?.kind === "dates" ? { start: c.from, end: c.to } : { start: "", end: "" };
}
/** The periods a journal can be cut to: each calendar year it has trades in, and for India each financial year. */
export function periods(first: string | null, last: string | null, india: boolean): { value: string; label: string; group?: string }[] {
  const out: { value: string; label: string; group?: string }[] = [o("", "All")];
  if (!first || !last) return out;
  const fy = (d: string) => Number(d.slice(0, 4)) - (d.slice(5, 7) < "04" ? 1 : 0);
  for (let y = Number(last.slice(0, 4)); y >= Number(first.slice(0, 4)); y--) out.push({ value: String(y), label: String(y), group: india ? "Year" : undefined });
  if (india) for (let y = fy(last); y >= fy(first); y--) out.push({ value: `fy${y}`, label: `FY ${y}-${String(y + 1).slice(2)}`, group: "Financial year, April to March" });
  return out;
}

export function narrow(ts: JTrade[], f: JournalView): JTrade[] {
  const q = f.q.trim().toLowerCase();
  return ts.filter((t) => (!q || t.symbol.toLowerCase().includes(q) || (t.note.tag ?? "").toLowerCase().includes(q))
    && (!f.won || (f.won === "won" ? t.net > 0 : t.net < 0))
    && (!f.side || (f.side === "none" ? !t.side : t.side === f.side))
    && (!f.tag || (t.note.tag ?? "") === f.tag) && fits(f.held, t.hold_days)
    && (!f.plan || (t.r != null) === (f.plan === "on")));
}
export const narrowed = (f: JournalView): boolean => OWN_FILTERS.some((k) => f[k] !== "");

const r2 = (v: number, dp = 2) => Math.round((v + Number.EPSILON) * 10 ** dp) / 10 ** dp;

/** The journal's figures for these trades, oldest sale first (app/journal.py summary). */
export function sumUp(ts: JTrade[], capital: number | null): JSummary {
  const nets = ts.map((t) => t.net), wins = nets.filter((v) => v > 0), losses = nets.filter((v) => v < 0), sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0);
  const net = sum(nets), gross = sum(ts.map((t) => t.gross)), charges = sum(ts.map((t) => t.charges));
  let run = 0, top = 0, fall = 0, pct = 0, kind: "win" | "loss" | null = null, n = 0;
  const best = { win: 0, loss: 0 };
  for (const v of nets) {
    run += v; top = Math.max(top, run); fall = Math.max(fall, top - run);
    if (capital) pct = Math.max(pct, (top - run) / (capital + top) * 100);
    const k = v > 0 ? "win" : v < 0 ? "loss" : null;
    if (k && k === kind) n++; else { kind = k; n = k ? 1 : 0; }
    if (k) best[k] = Math.max(best[k], n);
  }
  const days = ts.map((t) => (t.hold_s != null ? t.hold_s / 86400 : t.hold_days));
  return { n: ts.length, wins: wins.length, losses: losses.length, win_rate: ts.length ? r2(wins.length / ts.length * 100, 1) : null, avg_win: wins.length ? r2(sum(wins) / wins.length) : null,
    avg_loss: losses.length ? r2(sum(losses) / losses.length) : null, expectancy: ts.length ? r2(net / ts.length) : null, profit_factor: losses.length ? r2(sum(wins) / -sum(losses)) : null,
    gross: r2(gross), charges: r2(charges), net: r2(net), charges_pct: gross > 0 ? r2(charges / gross * 100, 1) : null, max_dd: r2(fall), max_dd_pct: capital ? r2(pct, 1) : null,
    best: nets.length ? r2(Math.max(...nets)) : null, worst: nets.length ? r2(Math.min(...nets)) : null, avg_hold_days: days.length ? r2(sum(days) / days.length) : null,
    first: ts[0]?.entry_t.slice(0, 10) ?? null, last: ts[ts.length - 1]?.exit_t.slice(0, 10) ?? null, streaks: { longest_win: best.win, longest_loss: best.loss, current: { kind, n } } };
}

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const HOLDS: [string, string][] = [["m15", "Under 15 minutes"], ["h1", "15 minutes to 1 hour"], ["day", "Over an hour, same day"], ["sameday", "Same day (no times in the file)"], ["d5", "1 to 5 days"], ["d30", "6 to 30 days"], ["y1", "1 to 12 months"], ["long", "Over a year"]];
const heldKey = (t: JTrade) => (t.hold_days === 0 ? (t.hold_s == null ? "sameday" : t.hold_s < 900 ? "m15" : t.hold_s < 3600 ? "h1" : "day") : t.hold_days <= 5 ? "d5" : t.hold_days <= 30 ? "d30" : t.hold_days <= 365 ? "y1" : "long");
const SIDE_ORDER = ["Long", "Short", "Not in the file"];

/** One breakdown of these trades, as the server's (app/journal.py breakdowns). */
export function breakBy(ts: JTrade[], by: string): JRow[] {
  const keys = (t: JTrade): string[] => {
    if (by === "weekday") return [DAYS[(new Date(`${t.entry_t.slice(0, 10)}T00:00:00Z`).getUTCDay() + 6) % 7]];
    if (by === "hour") return t.entry_t.length > 10 && t.hold_days === 0 ? [`${t.entry_t.slice(11, 13)}:00`] : [];
    if (by === "tag") return [t.note.tag || "Untagged"];
    if (by === "instrument") return [t.u || t.symbol];
    if (by === "hold") return [heldKey(t)];
    if (by === "segment") return [t.segment];
    if (by === "side") return [t.side === "long" ? "Long" : t.side === "short" ? "Short" : "Not in the file"];
    return (by === "mistake" ? t.note.mistakes : t.note.emotions) ?? [];
  };
  const m = new Map<string, { n: number; w: number; net: number; gross: number; charges: number; label?: string }>();
  for (const t of ts) for (const k of keys(t)) {
    const g = m.get(k) ?? { n: 0, w: 0, net: 0, gross: 0, charges: 0, label: by === "segment" ? t.segment_label : by === "hour" ? `${k}–${k.slice(0, 2)}:59` : by === "hold" ? HOLDS.find((h) => h[0] === k)?.[1] : undefined };
    g.n++; g.w += t.net > 0 ? 1 : 0; g.net += t.net; g.gross += t.gross; g.charges += t.charges; m.set(k, g);
  }
  const order = by === "weekday" ? DAYS : by === "hold" ? HOLDS.map((h) => h[0]) : by === "side" ? SIDE_ORDER : null, rows = [...m.entries()];
  rows.sort(order ? (a, b) => order.indexOf(a[0]) - order.indexOf(b[0]) : by === "hour" ? (a, b) => (a[0] < b[0] ? -1 : 1) : (a, b) => Math.abs(b[1].net) - Math.abs(a[1].net));
  return rows.map(([key, g]) => ({ key, label: g.label, n: g.n, win_rate: r2(g.w / g.n * 100, 1), net: r2(g.net), avg: r2(g.net / g.n), gross: r2(g.gross), charges: r2(g.charges) }));
}

/** What a list of names shows beside the picture: at most `most`, the largest results of either sign, best first; the rest are one line. */
export function topRows(rows: JRow[], most = 10): JRow[] {
  const top = [...rows].filter((r) => r.key !== "Others").sort((a, b) => Math.abs(b.net) - Math.abs(a.net)), kept = top.length > most ? top.slice(0, most - 1) : top, rest = rows.filter((r) => !kept.includes(r));
  const sum = (k: "n" | "net" | "gross" | "charges") => rest.reduce((a, r) => a + r[k], 0), wins = rest.reduce((a, r) => a + r.win_rate / 100 * r.n, 0);
  return [...kept.sort((a, b) => b.net - a.net), ...(rest.length ? [{ key: "Others", label: `${rest.length === 1 && rest[0].key !== "Others" ? "1 other" : "All others"}`, n: sum("n"), net: r2(sum("net")), gross: r2(sum("gross")), charges: r2(sum("charges")), avg: r2(sum("net") / Math.max(1, sum("n"))), win_rate: r2(wins / Math.max(1, sum("n")) * 100, 1) }] : [])];
}

/** A trade's result in what the picture is measured in: money, a share of what it cost to enter, or the risk planned (none without a planned stop). */
export const valueOf = (t: JTrade, measure: string): number | null => (measure === "pct" ? (t.entry && t.qty ? t.net / (t.entry * t.qty) * 100 : null) : measure === "r" ? t.r : t.net);

export interface JBar { id: string; day: string; value: number; name: string; ts: JTrade[]; tone: string }
const monday = (d: string) => { const x = new Date(`${d}T00:00:00Z`); x.setUTCDate(x.getUTCDate() - (x.getUTCDay() + 6) % 7); return x.toISOString().slice(0, 10); };
const HUES = ["s1", "s2", "s3", "s4"];

/** The bars under the running result, in the order asked for: one a trade, or one a week, a month or a company (those are coloured by their result, so `colour` is for single trades). `left`: trades with no figure in this measure. */
export function barsOf(ts: JTrade[], f: Pick<JournalView, "order" | "measure" | "colour" | "group">): { bars: JBar[]; left: number; key: { tone: string; text: string }[] } {
  const day = (t: JTrade) => (f.order === "bought" ? t.entry_t : t.exit_t), have = ts.filter((t) => valueOf(t, f.measure) != null);
  const sorted = [...have].sort((a, b) => (day(a) < day(b) ? -1 : day(a) > day(b) ? 1 : 0));
  const kind = (t: JTrade) => (f.colour === "side" ? (t.side === "long" ? "Long" : t.side === "short" ? "Short" : "Not in the file") : f.colour === "segment" ? t.segment_label : t.note.tag || "No setup named");
  const counts = new Map<string, number>();
  if (f.colour) for (const t of sorted) counts.set(kind(t), (counts.get(kind(t)) ?? 0) + 1);
  const names = [...counts.entries()].sort((a, b) => b[1] - a[1]).map(([k]) => k), hue = (k: string) => { const i = names.indexOf(k); return i < 3 || names.length === 4 ? HUES[i] : "muted"; };
  const groups = new Map<string, JTrade[]>(), id = (t: JTrade) => (f.group === "week" ? monday(day(t).slice(0, 10)) : f.group === "month" ? day(t).slice(0, 7) : f.group === "company" ? t.u || t.symbol : t.id);
  for (const t of sorted) groups.set(id(t), [...(groups.get(id(t)) ?? []), t]);
  const bars = [...groups.entries()].map(([k, g]): JBar => {
    const value = g.reduce((a, t) => a + (valueOf(t, f.measure) ?? 0), 0);
    return { id: k, day: day(g[0]).slice(0, 10), value, name: f.group === "company" ? k : g[0].symbol, ts: g, tone: !f.colour ? (value < 0 ? "down" : "up") : hue(kind(g[0])) };
  });
  if (f.order === "size") bars.sort((a, b) => b.value - a.value);
  return { bars, left: ts.length - have.length, key: names.length > 4 ? [...names.slice(0, 3).map((n) => ({ tone: hue(n), text: n })), { tone: "muted", text: "Everything else" }] : names.map((n) => ({ tone: hue(n), text: n })) };
}
