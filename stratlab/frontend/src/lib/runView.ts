import type { Check, Costs, Experiment, Notebook, Trade } from "./types";

/* The sums behind a backtest's picture: the rule's line and what it is held against, where each trade closed on it, what the profit was before costs and what is
 * kept, and which run of the notebook already has the candles and the period picked. Pure, with unit tests. */

const o = (value: string, label: string) => ({ value, label });
export const SHOW = [o("", "Account value"), o("fall", "Fall from its high")];
export const MARKS = [o("", "Marked"), o("won", "Profits only"), o("lost", "Losses only"), o("off", "Not marked")];
export const PART = [o("", "All"), o("won", "Won"), o("lost", "Lost"), o("built", "Built on"), o("unseen", "Unseen")];
export const RUN_VIEW = { show: "", marks: "", scale: "", vs: "", cost: "", list: "", cols: "" };
export type RunView = typeof RUN_VIEW;

type Row = (number | null)[];
/** each value's distance below the highest one before it, in percent (0 or less) */
export function fallOf(row: Row): Row { let hi = -Infinity; return row.map((v) => { if (v == null) return null; hi = Math.max(hi, v); return hi > 0 ? (v / hi - 1) * 100 : 0; }); }
/** the place of a moment on the run's kept points: the first one at or after it */
export function placeOf(t: string[], at: string): number { const x = Date.parse(at), i = t.findIndex((d) => Date.parse(d) >= x); return i < 0 ? t.length - 1 : i; }

type Run = Pick<Experiment, "series" | "trades" | "stats" | "costs"> & { trades_trimmed?: number; trades_omitted?: number };
/** whether every closed trade is here with its own costs, so the line before costs can be drawn */
export const hasCosts = (e: Run): boolean => !e.trades_trimmed && !e.trades_omitted && e.trades.length > 0 && e.trades.every((t) => t.costs != null) && e.costs.total > 0;
/** the account before costs: each trade's charges and slippage put back from the point where it closed (a trade still open, at the last one) */
export function beforeCosts(e: Run): Row {
  const add = new Array(e.series.t.length).fill(0) as number[];
  for (const t of e.trades) add[t.exit_t ? placeOf(e.series.t, t.exit_t) : e.series.t.length - 1] += t.costs ?? 0;
  let sum = 0;
  return e.series.equity.map((v, i) => { sum += add[i]; return v == null ? null : v + sum; });
}

export interface RunLine { id: string; name: string; text: string; tone: string; dash?: boolean; values: Row }
/** the lines drawn: the rule's, and what it is held against, in the money of the run, as a change in percent, or as the fall from each line's own high */
export function runLines(e: Run, f: Pick<RunView, "show" | "scale" | "vs" | "cost">, capital: number): RunLine[] {
  const turn = (row: Row): Row => (f.show === "fall" ? fallOf(row) : f.scale === "pct" ? row.map((v) => (v == null ? null : (v / capital - 1) * 100)) : row);
  const gross = f.cost === "out" && hasCosts(e), like = e.series.buy_hold_matched;
  const out: RunLine[] = [{ id: "rule", name: gross ? "The rule, before costs" : "The rule, after costs", text: "The rule", tone: "s1", values: turn(gross ? beforeCosts(e) : e.series.equity) }];
  if (f.vs === "" || f.vs === "both") out.push({ id: "hold", name: "Buy and hold", text: "Buy and hold", tone: "muted", values: turn(e.series.buy_hold) });
  if (like && (f.vs === "like" || f.vs === "both")) out.push({ id: "like", name: "Buy and hold, same capital in use", text: "Same capital in use", tone: f.vs === "both" ? "s4" : "muted", dash: f.vs === "both", values: turn(like) });
  return out;
}

export interface RunDot { i: number; tone: "up" | "down"; trades: Trade[] }
/** a mark where trades closed: one a point of the line, coloured by what they made together */
export function runDots(e: Pick<Run, "series" | "trades">, marks: string): RunDot[] {
  if (marks === "off") return [];
  const at = new Map<number, Trade[]>();
  for (const t of e.trades) if (t.exit_t && (marks === "" || (marks === "won") === t.pnl > 0)) { const i = placeOf(e.series.t, t.exit_t); at.set(i, [...(at.get(i) ?? []), t]); }
  return [...at.entries()].sort((a, b) => a[0] - b[0]).map(([i, trades]) => ({ i, trades, tone: trades.reduce((s, t) => s + t.pnl, 0) > 0 ? "up" : "down" }));
}
/** the marks near a place on the line, for the card that follows the pointer: a pointer is seldom on the very point */
export const dotsNear = (dots: RunDot[], i: number, n: number): RunDot | null => {
  const reach = Math.max(1, Math.round(n / 160)), near = dots.filter((d) => Math.abs(d.i - i) <= reach);
  return near.length ? near.reduce((a, b) => (Math.abs(b.i - i) < Math.abs(a.i - i) ? b : a)) : null;
};

export interface KeepStep { id: string; name: string; value: number; from: number; to: number; kind: "start" | "less" | "end" }
/** from the profit before costs to what is kept, a step at a time: each step's own amount, and where its bar runs from and to */
export function keepSteps(c: Costs): KeepStep[] {
  const out: KeepStep[] = [{ id: "gross", name: "Before costs", value: c.gross_pnl, from: 0, to: c.gross_pnl, kind: "start" }, { id: "costs", name: "Charges and slippage", value: -c.total, from: c.gross_pnl, to: c.net_pnl, kind: "less" }];
  if (c.tax.amount == null) return [...out, { id: "kept", name: "You keep", value: c.kept, from: 0, to: c.kept, kind: "end" }];
  return [...out, { id: "net", name: "After costs", value: c.net_pnl, from: 0, to: c.net_pnl, kind: "start" }, { id: "tax", name: "Tax, roughly", value: -c.tax.amount, from: c.net_pnl, to: c.kept, kind: "less" }, { id: "kept", name: "You keep", value: c.kept, from: 0, to: c.kept, kind: "end" }];
}

/** The Enough-trades check's sentence for a count, in the library's words (LIVE10B-031). */
export function sampleWords(n: number): string {
  return n < 15 ? `${n} trades, too few to tell skill from luck.` : n < 30 ? `${n} trades, a small sample: a few lucky trades could decide the result.` : `${n} trades, enough to judge.`;
}

/** A check's own words cut to one line for its column: the sentence up to its figures; the whole of it is under "The checks in full". */
export function checkLine(c: Check): string {
  const d = c.data;
  if (c.id === "sample" && d) return sampleWords(d.trades);
  if (c.id === "shuffle" && d) {
    const of = d.by === "days" ? "days" : "trades", p95 = `${Math.abs(d.p95).toFixed(1)}%`;
    // the run's own order was already an unlucky one: "could fall 4.2%" beside a run that fell 5.8% read as if it hadn't happened
    return Math.abs(d.yours ?? 0) > Math.abs(d.p95) ? `This order was already an unlucky one: 95 of 100 other orders of the same ${of} fell ${p95} or less.` : `The same ${of} in another order could fall ${p95}.`;
  }
  const s = c.detail.split(/(?<=\.)\s/)[0].split(/[:;]\s/)[0].replace(/\.$/, "");
  return s ? `${s}.` : "";
}
/** The settings around yours that the check tried, one row of its grid: the row yours is in, at most seven of them with yours among them. */
export function nearbyRow(d: { grid: number[][]; cols: (number | string)[]; yours: [number, number] }): { v: number; name: string; mine: boolean }[] {
  const row = d.grid[d.yours[0]] ?? [], from = Math.max(0, Math.min(d.yours[1] - 3, row.length - 7));
  return row.map((v, i) => ({ v, name: String(d.cols[i] ?? ""), mine: i === d.yours[1] })).slice(from, from + 7);
}

/** A run's label as the screens say it: a run is a "test" everywhere; labels kept before that say "Experiment v3". */
export const runLabel = (t: string) => t.replace(/ → /g, " to ").replace(/^Experiment v(\d+)$/, "Test $1");

/** Which trades the table keeps. */
export const listed = (ts: Trade[], by: string): Trade[] => ts.filter((t) => (by === "won" ? !!t.exit_t && t.pnl > 0 : by === "lost" ? !!t.exit_t && t.pnl <= 0 : by === "built" ? t.part !== "unseen" : by === "unseen" ? t.part === "unseen" : true));

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
/** The notebook's newest run of the same rules on the same market with these candles and this period, when it has one: picking them then opens it, and no test is used. */
export function runWith(nb: Pick<Notebook, "experiments">, e: Experiment, want: { tf?: string; days?: number; range?: { start: string; end: string } | null }): Experiment | null {
  const bare = (x: Experiment) => { const { tf: _tf, name: _name, ...rest } = x.strategy as unknown as Record<string, unknown>; void _tf; void _name; return rest; };
  const tf = want.tf ?? e.tf, range = want.range === undefined ? (want.days ? null : e.req_range ?? null) : want.range, days = want.days ?? e.req_days ?? e.days;
  return [...nb.experiments].reverse().find((x) => x.tf === tf && x.instrument.id === e.instrument.id && x.instrument.symbol === e.instrument.symbol && same(bare(x), bare(e))
    && (range?.start ? x.req_range?.start === range.start && x.req_range?.end === range.end : !x.req_range?.start && (x.req_days ?? x.days) === days)) ?? null;
}

/** A run as one file: the verdict, its figures, the checks, what the rules were, and where the money went. Its trades have their own download. */
export function reportRows(name: string, e: Experiment, rules: { k: string; v: string }[]): (string | number | null)[][] {
  const st = e.stats, out: (string | number | null)[][] = [];
  const put = (part: string, item: string, v: string | number | null | undefined, note = "") => out.push([part, item, v ?? null, note]);
  put("Run", "Notebook", name); put("Run", "Version", e.v, e.label); put("Run", "Market", e.instrument.symbol); put("Run", "First day", e.range.from.slice(0, 10)); put("Run", "Last day", e.range.to.slice(0, 10)); put("Run", "Candles read", e.candles);
  put("Verdict", "In short", e.verdict.headline, e.verdict.summary);
  put("Figures", "Return after costs, %", st.ret); put("Figures", "A year, %", st.cagr); put("Figures", "Buy and hold, %", st.buy_hold_ret); put("Figures", "Worst fall, %", -Math.abs(st.mdd)); put("Figures", "Closed trades", st.n); put("Figures", "Won, %", st.n ? st.win : null);
  put("Figures", "Profit factor", st.pf); put("Figures", "Sharpe ratio", st.sharpe); put("Figures", "Average trade", st.avg, e.instrument.currency ?? "");
  for (const c of e.verdict.checks) put("Checks", c.title, { pass: "Passed", warn: "Warning", fail: "Failed", skip: "Not run" }[c.status] ?? c.status, c.detail);
  for (const r of rules) put("Rules", r.k, r.v);
  put("Money", "Profit before costs", e.costs.gross_pnl); for (const i of e.costs.items) put("Money", i.label, -i.amount); put("Money", "Profit after costs", e.costs.net_pnl); if (e.costs.tax.amount != null) put("Money", "Tax estimate", -e.costs.tax.amount, e.costs.tax.note); put("Money", "Kept", e.costs.kept);
  return out;
}
