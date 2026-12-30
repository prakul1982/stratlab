import { fmtDate, money, periodName, TF_NAME } from "./format";
import { opSay, refName } from "./rules";
import type { Cond, Risk, Strategy } from "./types";

/* What differs between two experiments' setups, in plain words (the compare page's "What changed"). */

export interface CompareRun { strategy: Strategy; instrument?: { symbol?: string; currency?: string | null } | null; days: number;
  /** the two dates it was asked to run between, when it was */ req_range?: { start: string | null; end: string | null } | null }

const condText = (c: Cond) => `${refName(c.l)} ${opSay(c.op)} ${refName(c.r)}`;
/** A strategy's direction as the notebook says it: "both ways" is its own, not "long". */
const SIDE: Record<string, string> = { long: "long only", short: "short only", both: "both ways" };
const PRODUCT: Record<string, string> = { auto: "automatic", delivery: "delivery (CNC)", intraday: "intraday (MIS)" };
const JOIN: Record<string, string> = { all: "all of the rules", any: "any one rule", score: "a score" };

/** A stop in its own unit: "2%", "150 points", "1.5 × ATR", "the 5-candle swing"; "off" at 0. */
export function stopIn(v: number | undefined, unit: Risk["stopType"]): string {
  if (!v) return "off";
  if (unit === "points") return `${v} points`;
  if (unit === "atr") return `${v} × ATR`;
  if (unit === "swing") return `the ${v}-candle swing`;
  return `${v}%`;
}

/** A target in its own unit: "6%", "300 points", "2R"; "off" at 0. */
export function targetIn(v: number | undefined, unit: Risk["tgtType"]): string {
  if (!v) return "off";
  if (unit === "points") return `${v} points`;
  if (unit === "r") return `${v}R (× the stop distance)`;
  return `${v}%`;
}

/** A test period as the period chips say it: whole years as years ("5 years"), anything else in days. */
export function spanIn(days: number): string {
  return days >= 365 && days % 365 === 0 ? periodName(days) : `${days.toLocaleString("en-IN")} day${days === 1 ? "" : "s"}`;
}

/** What bold means in the compare page's table of numbers: the higher figure on a line, and the lower one for costs. It said "the
 * larger", which the bold costs of the cheaper run contradicted (RC3T-005). */
export const BOLD_NOTE = "Bold marks the higher figure on a line, and for costs and the wait the lower one. A higher backtest figure is not proof: the verdict's honesty checks are what test for luck.";

/** How a run sizes its trades, in words, with its own currency. Leverage is said for either way of sizing: it widens the most a
 * trade can take on a risk-sized run too, so a change in it changes the result (RC3T-004: it was left out when sizing by risk). */
export function sizing(r: Risk, cur: string | null | undefined): string {
  const lev = (r.leverage ?? 1) > 1 ? ` × ${r.leverage} leverage` : "";
  if ((r.sizing ?? "risk") === "risk") return `by risk${lev}`;
  return r.perTrade ? `fixed ${money(r.perTrade, cur)} a trade${lev}` : `fixed capital per trade${lev}`;
}

/** Plain-English list of what differs between two experiments' setups. Stops and targets are said in their own units,
 * money in each run's own currency, and the app's codes never show. */
export function changes(a: CompareRun, b: CompareRun): string[] {
  const out: string[] = [];
  const sa: Strategy = a.strategy, sb: Strategy = b.strategy;
  const ca = a.instrument?.currency, cb = b.instrument?.currency;
  if (a.instrument?.symbol !== b.instrument?.symbol) out.push(`Instrument: ${a.instrument?.symbol} → ${b.instrument?.symbol}`);
  if ((sa.side ?? "long") !== (sb.side ?? "long")) out.push(`Direction: ${SIDE[sa.side ?? "long"]} → ${SIDE[sb.side ?? "long"]}`);
  if (sa.tf !== sb.tf) out.push(`Candles: ${TF_NAME[sa.tf]} → ${TF_NAME[sb.tf]}`);
  const span = (x: CompareRun) => (x.req_range?.start && x.req_range.end ? `${fmtDate(x.req_range.start)} to ${fmtDate(x.req_range.end)}` : spanIn(x.days));
  if (span(a) !== span(b)) out.push(`Test period: ${span(a)} → ${span(b)}`);
  const rules = (s: Strategy, k: "entry" | "exit" | "shortEntry" | "shortExit") => (s[k] ?? []).map(condText).join(" · ") || "none";
  if (rules(sa, "entry") !== rules(sb, "entry") || sa.entryJoin !== sb.entryJoin) out.push(`Entry: ${rules(sa, "entry")} → ${rules(sb, "entry")}`);
  if (rules(sa, "exit") !== rules(sb, "exit")) out.push(`Exit: ${rules(sa, "exit")} → ${rules(sb, "exit")}`);
  const ra = sa.risk, rb = sb.risk;
  const stopA = stopIn(ra.sl, ra.stopType ?? "pct"), stopB = stopIn(rb.sl, rb.stopType ?? "pct");
  if (stopA !== stopB) out.push(`Stop loss: ${stopA} → ${stopB}`);
  const tgtA = targetIn(ra.tgt, ra.tgtType ?? "pct"), tgtB = targetIn(rb.tgt, rb.tgtType ?? "pct");
  if (tgtA !== tgtB) out.push(`Target: ${tgtA} → ${tgtB}`);
  const plain: [keyof Risk, string, (v: number, cur: string | null | undefined) => string][] = [
    ["trail", "Trailing stop", (v) => `${v}%`], ["maxBars", "Time limit", (v) => `${v} candles`], ["riskPct", "Risk per trade", (v) => `${v}%`],
    ["maxAlloc", "Most in one trade", (v) => `${v}%`], ["capital", "Capital", (v, cur) => money(v, cur)],
    ["brokerage", "Brokerage", (v, cur) => money(v, cur, 2)], ["slippage", "Slippage", (v) => `${v}%`],
  ];
  for (const [k, label, say] of plain) {
    const x = (ra[k] as number | undefined) ?? 0, y = (rb[k] as number | undefined) ?? 0;
    const tx = x ? say(x, ca) : "off", ty = y ? say(y, cb) : "off";
    if (x !== y || tx !== ty) out.push(`${label}: ${tx} → ${ty}`);
  }
  const za = sizing(ra, ca), zb = sizing(rb, cb);
  if (za !== zb) out.push(`Position size: ${za} → ${zb}`);
  if (rules(sa, "shortEntry") !== rules(sb, "shortEntry")) out.push(`Short entry: ${rules(sa, "shortEntry")} → ${rules(sb, "shortEntry")}`);
  if (rules(sa, "shortExit") !== rules(sb, "shortExit")) out.push(`Short exit: ${rules(sa, "shortExit")} → ${rules(sb, "shortExit")}`);
  if ((sa.product ?? "auto") !== (sb.product ?? "auto")) out.push(`Indian stock costs: ${PRODUCT[sa.product ?? "auto"]} → ${PRODUCT[sb.product ?? "auto"]}`);
  const join = (s: Strategy) => s.entryJoin === "score" ? `a score of at least ${s.minScore ?? 0}` : JOIN[s.entryJoin] ?? s.entryJoin;
  if (sa.entryJoin !== sb.entryJoin || (sa.minScore ?? 0) !== (sb.minScore ?? 0)) out.push(`Entry needs: ${join(sa)} → ${join(sb)}`);
  const say = (v: unknown) => (v === "" || v == null || v === 0 ? "off" : String(v));
  const labels: [keyof NonNullable<Strategy["session"]>, string][] = [["start", "First entry"], ["end", "Last entry"], ["squareoff", "Square-off"],
    ["maxTradesDay", "Trades a day"], ["cooldown", "Cooldown (candles)"], ["dailyLossPct", "Daily loss cap %"]];
  for (const [k, label] of labels) {
    const x = sa.session?.[k] ?? "", y = sb.session?.[k] ?? "";
    if (say(x) !== say(y)) out.push(`${label}: ${say(x)} → ${say(y)}`);
  }
  return out;
}

/** What a run tested, a line each: what it ran on, the rules, the stop and target, the size and the costs. A verdict's page shows it, so a
 * result can be read with the rules it came from (Release 226: v1's page named no rule at all). */
export function rulesTested(e: { strategy: Strategy; tf?: string; instrument?: { symbol?: string; currency?: string | null } | null; group?: { max_open?: number; members?: unknown[] } | null }): { id: string; k: string; v: string }[] {
  const s = e.strategy, r = s.risk, cur = e.instrument?.currency;
  const short = s.side === "short", both = s.side === "both";
  const joined = (cs: Cond[] | undefined, by: string) => (cs ?? []).map(condText).join(by);
  const entryBy = s.entryJoin === "any" ? " or " : s.entryJoin === "score" ? " · " : " and ";
  const out: { id: string; k: string; v: string }[] = [];
  const add = (id: string, k: string, v: string | false | null | undefined) => { if (v) out.push({ id, k, v }); };
  add("on", "Tested on", `${e.instrument?.symbol ?? "uploaded data"}${e.group?.members?.length ? ` (${e.group.members.length} together, up to ${e.group.max_open} at once)` : ""}, ${(TF_NAME[s.tf] ?? s.tf).toLowerCase()} candles`);
  add("entry", short ? "Sell short when" : "Buy when", joined(s.entry, entryBy) || "no entry rule");
  add("score", "Entry needs", s.entryJoin === "score" && (s.minScore ? `a score of at least ${s.minScore}` : "every rule true"));
  add("exit", short ? "Buy back when" : "Sell when", joined(s.exit, " or ") || "no exit rule");
  if (both) {
    add("shortEntry", "Sell short when", joined(s.shortEntry, entryBy));
    add("shortExit", "Buy back a short when", joined(s.shortExit, " or "));
  }
  add("sl", "Stop loss", stopIn(r.sl, r.stopType ?? "pct"));
  add("tgt", "Target", targetIn(r.tgt, r.tgtType ?? "pct"));
  add("trail", "Trailing stop", !!r.trail && `${r.trail}%`);
  add("maxBars", "Time limit", !!r.maxBars && `${r.maxBars} candles`);
  const x = s.session;
  if (x && s.tf !== "1d") {
    add("hours", "Entries", (!!x.start || !!x.end) && `${x.start ? `from ${x.start}` : "from the open"} ${x.end ? `to ${x.end}` : "to the close"}`);
    add("squareoff", "Square-off", x.squareoff);
    add("day", "Limits in a day", [x.maxTradesDay ? `${x.maxTradesDay} trades` : "", x.cooldown ? `${x.cooldown} candles between trades` : "", x.dailyLossPct ? `a loss of ${x.dailyLossPct}%` : ""].filter(Boolean).join(", "));
  }
  const lev = (r.leverage ?? 1) > 1 ? ` × ${r.leverage} leverage` : "";
  const byRisk = (r.sizing ?? "risk") === "risk" && (r.sl > 0 || (r.trail ?? 0) > 0);
  add("size", "Position size", byRisk ? `${r.riskPct}% of capital at risk a trade, at most ${r.maxAlloc}% in one${lev}`
    : (r.sizing ?? "risk") === "capital" && r.perTrade ? `${money(r.perTrade, cur)} a trade${lev}` : `up to ${r.maxAlloc}% of capital a trade${lev}`);
  add("capital", "Starting capital", money(r.capital, cur));
  add("costs", "Costs assumed", `${r.brokerage ? `${money(r.brokerage, cur)} an order` : "no brokerage"}, ${r.slippage}% slippage${s.product && s.product !== "auto" ? `, ${PRODUCT[s.product]}` : ""}, plus the market's charges`);
  return out;
}

type Bench = { strategy: Strategy; instrument?: unknown; group?: { name?: string; maxOpen?: number; members?: { symbol?: string }[] } | null };

/** Whether a run tested what its notebook holds now: the same rules on the same market. When it didn't, a button on the run's page acts on the
 * run's own rules, never on the ones written since (Release 226: "Only buy above the 200-period average" on v1 changed v3's rules). */
export function isCurrentSetup(e: CompareRun & { group?: { max_open?: number; members?: { symbol?: string }[] } | null }, nb: Bench): boolean {
  const g = nb.group?.members?.length ? nb.group : null;
  if (!!g !== !!e.group) return false;
  const i = nb.instrument as { symbol?: string; currency?: string | null; id?: string } | null | undefined;
  const run = e.instrument as { symbol?: string; id?: string } | null | undefined;
  if (!g && i?.id && run?.id && i.id !== run.id) return false;
  const custom = !!g && (g as { id?: string }).id === "custom";
  if (g && !custom && run?.id && run.id !== `GROUP:${(g as { id?: string }).id}`) return false;      // a ready-made list follows its index by itself
  if (g && (g.maxOpen ?? 0) !== (e.group?.max_open ?? 0)) return false;
  if (custom && g && e.group?.members) {
    const names = (m: { symbol?: string }[]) => m.map((x) => x.symbol ?? "").sort().join("|");
    const ran = names(e.group.members), has = names(g.members ?? []);
    // a run lists the members that had prices: those must all still be in the group
    if (ran !== has && !ran.split("|").every((x) => has.split("|").includes(x))) return false;
  }
  const on = g ? { symbol: g.name, currency: e.instrument?.currency } : { symbol: i?.symbol, currency: i?.currency ?? e.instrument?.currency };
  return changes({ ...e, req_range: null, instrument: { symbol: e.instrument?.symbol, currency: on.currency } }, { strategy: nb.strategy, instrument: on, days: e.days }).length === 0;
}

/** One run's values on the dates of both runs' charts: its own points as they are, a date between two of them read off
 * the straight line joining them, and nothing before its first point or after its last. Each run keeps a thinned set of
 * points (240 over its own window), so the two runs' dates rarely match: a value only on its own dates broke both lines
 * into pieces, and one stopped part way (DA-031). `dates` are sorted "YYYY-MM-DD" days. */
export function onDates(points: Map<string, number>, dates: string[]): (number | null)[] {
  const own = [...points.keys()].sort();
  if (!own.length) return dates.map(() => null);
  const ms = (d: string) => Date.parse(`${d.slice(0, 10)}T00:00:00Z`);
  let k = 0;
  return dates.map((d) => {
    if (d < own[0] || d > own[own.length - 1]) return null;
    const exact = points.get(d);
    if (exact != null) return exact;
    while (k < own.length - 1 && own[k + 1] < d) k++;
    const a = own[k], b = own[Math.min(own.length - 1, k + 1)];
    const va = points.get(a)!, vb = points.get(b)!;
    const span = ms(b) - ms(a);
    return span > 0 ? va + ((vb - va) * (ms(d) - ms(a))) / span : va;
  });
}

/** The longest stretch, in days, that an account stood under a high it had made, still going at the end or not. */
export function longestWait(t: string[], v: (number | null)[]): number | null {
  let high = -Infinity, at = "", most = 0;
  t.forEach((d, i) => {
    const x = v[i];
    if (x == null) return;
    if (at) most = Math.max(most, Math.round((Date.parse(d.slice(0, 10)) - Date.parse(at)) / 86400000));
    if (x >= high) { high = x; at = d.slice(0, 10); }
  });
  return at ? most : null;
}

const near = (x: number) => Math.abs(x) < 0.05;
/** What the second test did beside the first, as a fact and never a cause: "Test 3 returned less, and fell less, than test 1". Two tests over different dates or on different
 * markets are only named. */
export function compareLine(a: { v: number; stats: { ret: number; mdd: number } }, b: { v: number; stats: { ret: number; mdd: number } }, like: boolean): string {
  if (!like) return `Test ${a.v} against test ${b.v}`;
  const r = b.stats.ret - a.stats.ret, f = Math.abs(b.stats.mdd) - Math.abs(a.stats.mdd);
  const ret = near(r) ? "the same" : r > 0 ? "more" : "less", far = near(f) ? "as far" : f > 0 ? "further" : "less";
  return ret === "the same" && far === "as far" ? `Test ${b.v} returned the same as test ${a.v}, and fell as far` : ret === "the same" ? `Test ${b.v} returned the same as test ${a.v}, and fell ${far}` : `Test ${b.v} returned ${ret} than test ${a.v}, and fell ${far}`;
}

/** How the second figure stands to the first, in words: "4.2 points lower", "11 more", "144 days shorter", "the same". `better`: whether that is the better way, where one is. */
export function apart(kind: "points" | "fall" | "count" | "money" | "days" | "num", a: number | null, b: number | null, say: (v: number) => string = String): { text: string; more: number } | null {
  if (a == null || b == null) return null;
  const d = b - a, size = Math.abs(d), up = d > 0;
  if (size < (kind === "points" || kind === "fall" ? 0.05 : kind === "num" ? 0.005 : 0.5)) return { text: "the same", more: 0 };
  const text = kind === "points" ? `${size.toFixed(1)} points ${up ? "higher" : "lower"}` : kind === "fall" ? `${size.toFixed(1)} points ${up ? "larger" : "smaller"}` : kind === "days" ? `${say(size)} day${size === 1 ? "" : "s"} ${up ? "longer" : "shorter"}`
    : kind === "num" ? `${size.toFixed(2)} ${up ? "higher" : "lower"}` : `${say(size)} ${up ? "more" : "fewer"}`;
  return { text: kind === "money" ? `${say(size)} ${up ? "more" : "less"}` : text, more: up ? 1 : -1 };
}
