import type { CheckStatus, NotebookItem, VerdictKind } from "./types";
import { parseCustom } from "../components/viz/chips";

/* The sums behind the notebooks' picture: which ideas the filters keep and in what order, an idea's line against holding over the period picked, and two ideas over the days they share.
 * Pure, with unit tests. */

/** An idea's last run as the server draws it small (GET /notebooks/lines): both lines in percent of their own start. */
export interface SmallRun { v: number | null; t: string[]; own: number[]; hold: number[]; split: number | null; ret: number | null; buy_hold_ret: number | null; n: number | null; win: number | null; mdd: number | null; buy_hold_mdd: number | null;
  checks: { id: string; status: CheckStatus }[] }
export interface Idea { id: string; name: string; question: string; symbol: string; market: string; tf: string; verdict: VerdictKind | null; runs: number; updated: string; pinned: boolean; folder: string; run: SmallRun | null; /** what it is tested on: an instrument or a group from the lists, an uploaded file (kept in the browser), nothing picked yet */ on: "list" | "upload" | "" }

const o = (value: string, label: string) => ({ value, label });
export const VERDICTS = [o("", "Any"), o("edge", "Passed the checks"), o("mixed", "Mixed check results"), o("luck", "Failed a robustness check"), o("not_enough", "Too few trades"), o("no_edge", "Lost money after costs"), o("ahead", "Beat holding"), o("behind", "Behind holding"), o("none", "Not tested yet")];
export const SORT = [o("", "Changed last"), o("name", "Name"), o("verdict", "Best verdict"), o("ret", "Highest return"), o("ahead", "Most ahead of holding"), o("checks", "Most checks passed"), o("fall", "Smallest worst fall")];
export const DRAW = [o("", "Account value"), o("gap", "Ahead or behind holding"), o("fall", "Fall from its high")];
export const PERIOD = [o("", "The whole test"), o("365", "Its last year"), o("1095", "Its last 3 years"), o("1825", "Its last 5 years")];
export const START = [o("", "Same money"), o("unseen", "Where the unseen part starts")];
export const IDEAS_VIEW = { verdict: "", market: "", tf: "", folder: "", q: "", sort: "", draw: "", period: "", start: "", cols: "", a: "", b: "" };
export type IdeasView = typeof IDEAS_VIEW;
export const IDEAS_FILTERS = ["verdict", "market", "tf", "folder", "q"] as const;

export function ideaOf(n: NotebookItem, runs: Record<string, SmallRun> | null): Idea {
  const inst = n.instrument && "symbol" in n.instrument ? n.instrument : null, question = (n.question ?? "").trim();
  return { id: n.id, name: n.name, question: question === n.name.trim() ? "" : question, symbol: inst?.symbol ?? "", market: inst?.market ?? "", tf: n.tf ?? "", verdict: n.summary?.last_verdict ?? null,
    runs: n.summary?.experiments ?? 0, updated: n.updated_at, pinned: !!n.pinned, folder: n.folder ?? "", on: !inst ? "" : inst.market === "CSV" ? "upload" : "list", run: n.summary?.last_legacy ? null : runs?.[n.id] ?? null };
}
/** by how many points the last run ended ahead of simply holding; null with no run */
export const aheadOf = (x: Idea): number | null => (x.run?.ret == null || x.run.buy_hold_ret == null ? null : x.run.ret - x.run.buy_hold_ret);
export const passedOf = (x: Idea): number | null => (x.run ? x.run.checks.filter((c) => c.status === "pass").length : null);

const RANK: Record<string, number> = { edge: 0, mixed: 1, not_enough: 2, luck: 3, no_edge: 4 };
/** the ideas the filters keep: the pinned first, then in the order picked (as the server gave them, changed last first, unless another is) */
export function pickIdeas(all: Idea[], f: IdeasView): Idea[] {
  const q = f.q.trim().toLowerCase(), has = (x: Idea) => {
    const up = aheadOf(x), v = f.verdict;
    return (!v || (v === "none" ? !x.runs : v === "ahead" ? up != null && up > 0 : v === "behind" ? up != null && up <= 0 : x.verdict === v))
      && (!f.market || x.market === f.market) && (!f.tf || x.tf === f.tf) && (!f.folder || (f.folder === "-" ? !x.folder : x.folder === f.folder)) && (!q || [x.name, x.question, x.symbol, x.folder].join(" ").toLowerCase().includes(q));
  };
  const down = (v: number | null | undefined) => (v == null ? Infinity : -v);
  const key: Record<string, (x: Idea) => number> = { verdict: (x) => RANK[x.verdict ?? ""] ?? 9, ret: (x) => down(x.run?.ret), ahead: (x) => down(aheadOf(x)), checks: (x) => down(passedOf(x)), fall: (x) => (x.run?.mdd == null ? Infinity : Math.abs(x.run.mdd)) };
  const by = (a: Idea, b: Idea) => { if (f.sort === "name") return a.name.localeCompare(b.name); const k = key[f.sort]; if (!k) return 0; const x = k(a), y = k(b); return x === y ? 0 : x < y ? -1 : 1; };
  return all.filter(has).sort((a, b) => Number(b.pinned) - Number(a.pinned) || by(a, b));
}

/** a line in percent, started again from one of its points: both start with the same money there */
const from = (row: number[], i: number): number[] => row.slice(i).map((v) => ((1 + v / 100) / (1 + row[i] / 100) - 1) * 100);
const falls = (row: number[]): number[] => { let hi = -Infinity; return row.map((v) => { const x = 1 + v / 100; hi = Math.max(hi, x); return hi > 0 ? (x / hi - 1) * 100 : 0; }); };
export interface Drawn { t: string[]; own: number[]; hold: number[] | null; shade: number | null }
/** an idea's lines over the period picked: its last so many days, or two days typed, or from where the unseen part begins; null where nothing of it is in that period */
export function drawnRun(r: SmallRun, f: Pick<IdeasView, "draw" | "period" | "start">): Drawn | null {
  const c = parseCustom(f.period), last = r.t[r.t.length - 1];
  let a = 0, z = r.t.length - 1;
  if (c?.kind === "dates") { a = r.t.findIndex((d) => d >= c.from); while (z >= 0 && r.t[z] > c.to) z--; }
  else if (/^\d+$/.test(f.period)) { const day = new Date(Date.parse(last) - Number(f.period) * 864e5).toISOString().slice(0, 10); a = Math.max(0, r.t.findIndex((d) => d >= day)); }
  if (f.start === "unseen" && r.split != null) a = Math.max(a, r.split);
  if (a < 0 || z - a < 1 || r.own[a] <= -100 || r.hold[a] <= -100) return null;
  const own = from(r.own.slice(0, z + 1), a), hold = from(r.hold.slice(0, z + 1), a), t = r.t.slice(a, z + 1), at = r.split == null ? null : r.split - a, shade = at != null && at > 0 && at < t.length - 1 ? at : null;
  return f.draw === "gap" ? { t, own: own.map((v, i) => v - hold[i]), hold: null, shade } : f.draw === "fall" ? { t, own: falls(own), hold: falls(hold), shade } : { t, own, hold, shade };
}

/** Two ideas over the days both were tested on, each started with the same money on the first of them, on the days of the one with more points there; null when they share under two days. */
export function together(a: SmallRun, b: SmallRun): { t: string[]; a: number[]; b: number[] } | null {
  const lo = a.t[0] > b.t[0] ? a.t[0] : b.t[0], za = a.t[a.t.length - 1], zb = b.t[b.t.length - 1], hi = za < zb ? za : zb;
  const inside = (r: SmallRun) => r.t.filter((d) => d >= lo && d <= hi), da = inside(a), db = inside(b), t = da.length >= db.length ? da : db;
  if (t.length < 2) return null;
  const at = (r: SmallRun) => { let k = 0; return t.map((d) => { while (k < r.t.length - 1 && r.t[k + 1] <= d) k++; return r.own[k]; }); };
  const xa = at(a), xb = at(b);
  return xa[0] <= -100 || xb[0] <= -100 ? null : { t, a: from(xa, 0), b: from(xb, 0) };
}

const NUM = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"];
const word = (n: number) => NUM[n] ?? n.toLocaleString("en-IN");
/** what the ideas came to, in a line under the title */
export function ideasLine(all: Idea[], read: boolean): string {
  const tested = all.filter((x) => x.runs > 0), known = tested.filter((x) => aheadOf(x) != null), won = known.filter((x) => aheadOf(x)! > 0).length, n = tested.length;
  if (!n) return `${word(all.length)} idea${all.length === 1 ? "" : "s"} written down, none tested yet.`;
  const head = `${word(n)} idea${n === 1 ? "" : "s"} tested.`;
  if (!read) return `${head} Reading how each did against buying and holding.`;
  if (!known.length) return head;
  if (n === 1) return `${head} ${won ? "It beat" : "It has not beaten"} buying and holding${won ? "" : " yet"}.`;
  return `${head} ${won === known.length ? (won === 2 ? "Both" : "All of them") + " beat buying and holding" : won ? `${word(won)} of them beat buying and holding` : `${known.length === 2 ? "Neither has" : "None has"} beaten buying and holding yet`}.`;
}
