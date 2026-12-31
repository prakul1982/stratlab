/** What Admin → Data → Jobs draws (Release 245): the kinds of job, a job's day on a clock and its last two weeks. No React here, so the unit tests read it as it is. */
import type { JobRow } from "./AdminContext";

export const KINDS = [
  { id: "prices", label: "Prices and breadth", jobs: ["breadth", "breadth-live", "page-prices", "vix", "rotation", "mood-read", "fx-rates", "stock-list", "broker-login", "ibkr-daily", "live-loop"] },
  { id: "filings", label: "Company filings and results", jobs: ["results", "events", "business-updates", "redflags", "named-holders", "doc-index", "supply-links", "sector-figures", "screens-index", "audit-in", "audit-us"] },
  { id: "ipo", label: "IPOs and dividends", jobs: ["ipo", "corp"] },
  { id: "fo", label: "F&O and exchange files", jobs: ["positioning", "fo", "surveillance", "closing-auction", "option-chains", "stock-futures", "stock-lending", "margin-funding", "holidays"] },
  { id: "funds", label: "Funds and ETFs", jobs: ["etf", "ter", "funds", "fund-nav", "daily-reads"] },
  { id: "decks", label: "Decks, themes and pages", jobs: ["theme-recheck", "engine-index", "engine-nightly", "library-seed"] },
  { id: "posts", label: "Emails, alerts and posts", jobs: ["newsletters", "stock-alerts", "rule-alerts", "scan-alerts", "filing-alerts", "deal-alerts", "screen-notes", "money-reminders", "tax-reminders", "statement-reminder", "invites", "lifecycle", "weekly-summary", "social"] },
  { id: "upkeep", label: "Upkeep", jobs: ["autofix", "platform-check", "rules-watch", "dollar-rate", "net-worth", "ai-models", "storage-clean", "memory"] },
] as const;
export type KindId = (typeof KINDS)[number]["id"];
const KIND = new Map<string, KindId>(KINDS.flatMap((k) => k.jobs.map((j) => [j, k.id] as const)));
/** A job's kind; one this page has not heard of yet is upkeep, never left out. */
export const kindOf = (id: string): KindId => KIND.get(id) ?? "upkeep";
export const kindLabel = (id: KindId): string => KINDS.find((k) => k.id === id)!.label;

const ONLY_IN = new Set(["breadth-live", "vix", "broker-login", "business-updates", "named-holders", "audit-in", "positioning", "fo", "surveillance", "closing-auction", "option-chains", "stock-futures", "stock-lending",
  "margin-funding", "etf", "ter", "funds", "fund-nav", "deal-alerts", "dollar-rate", "tax-reminders"]);
const NO_MARKET = new Set(["autofix", "platform-check", "ai-models", "storage-clean", "memory", "invites", "lifecycle", "social", "ibkr-daily"]);
/** Whose market a job works for: "IN", "US", "both", or null for the site's own upkeep. */
export const marketOf = (id: string): "IN" | "US" | "both" | null => (ONLY_IN.has(id) ? "IN" : id === "audit-us" ? "US" : NO_MARKET.has(id) ? null : "both");

export type State = JobRow["state"];
/** A job that has not had its first run yet, with nothing wrong: it waits for its hour, so it is grey, never in trouble (30 Dec 2026). */
export const notRun = (j: Pick<JobRow, "state" | "last_run" | "error" | "running">): boolean => j.state === "warn" && !j.last_run && !j.error && !j.running;
export const jobLight = (j: Pick<JobRow, "state" | "last_run" | "error" | "running">): State | "idle" => (notRun(j) ? "idle" : j.state);
/** "fine", "needs a look" or "not run yet", for a job's mark read aloud. */
export const jobWord = (j: Pick<JobRow, "state" | "last_run" | "error" | "running">): string => ({ ok: "fine", warn: "needs a look", bad: "needs a look", idle: "not run yet" })[jobLight(j)];

/** The hours written over a day's clock at a width: every three hours only where "midnight" and "3 am" have room beside each other, else every six, and on a narrow clock (a phone's 160px) every twelve. */
export function hourMarks(w: number): { m: number; text: string; end: "start" | "middle" | "end" }[] {
  const at = w >= 720 ? [0, 180, 360, 540, 720, 900, 1080, 1260, 1440] : w >= 256 ? [0, 360, 720, 1080, 1440] : [0, 720, 1440];
  return at.map((m) => ({ m, text: m % 1440 === 0 ? (w >= 720 ? "midnight" : "12 am") : m === 720 ? "noon" : `${(m / 60) % 12} ${m < 720 ? "am" : "pm"}`, end: !m ? "start" : m === 1440 ? "end" : "middle" }));
}
export type Run = [string, State, string | null];
export type Runs = { since: string | null; days: number; runs: Record<string, Run[]> };

const IST = 330 * 60e3, DAY = 864e5;
/** An instant's day in India ("2026-12-26") and its minutes after midnight there. */
export function istAt(iso: string | number): { day: string; min: number } {
  const t = new Date(new Date(iso).getTime() + IST);
  return { day: t.toISOString().slice(0, 10), min: t.getUTCHours() * 60 + t.getUTCMinutes() };
}
/** The last `n` days in India, newest first. */
export const lastDays = (now: number, n = 14): string[] => Array.from({ length: n }, (_, i) => istAt(now - i * DAY).day);
/** 460 → "7:40 am". */
export function clock(min: number): string {
  const m = ((Math.round(min) % 1440) + 1440) % 1440, h = Math.floor(m / 60);
  return `${h % 12 || 12}:${String(m % 60).padStart(2, "0")} ${h < 12 ? "am" : "pm"}`;
}

export type Mark = { from: number; /** the end of a stretch; left out for one run */ to?: number; state: State | "next" | "none"; error?: string | null };
const JOIN = 80;         // minutes: a job that runs all the time keeps one run an hour, so runs this close are one stretch
const LATE = 90;         // a planned time counts as run when a run is written down from 10 minutes before it to this long after

/** One job's day: the runs written down, and for today what is still to come and a planned time that has no run beside it. */
export function dayMarks(job: Pick<JobRow, "plan" | "last_run" | "state">, runs: Run[], day: string, now: number, since: string | null): Mark[] {
  const out: Mark[] = [], at = istAt(now), today = at.day === day, often = !!job.plan?.spans.some((s) => s[2] < 60);
  for (const [iso, state, error] of runs) {
    const t = istAt(iso);
    if (t.day !== day) continue;
    const last = out[out.length - 1];
    if (often && state === "ok" && last?.state === "ok" && t.min - (last.to ?? last.from) <= JOIN) last.to = t.min;
    else out.push({ from: t.min, state, ...(error ? { error } : {}) });
  }
  if (!today || !job.plan) return out;
  const start = since && istAt(since).day === day ? istAt(since).min : since && istAt(since).day < day ? 0 : 1440, ran = out.slice();
  for (const t of job.plan.times) {
    if (t > at.min) out.push({ from: t, state: "next" });
    else if (t >= start && at.min - t > LATE && !ran.some((m) => m.from >= t - 10 && m.from <= t + LATE)) out.push({ from: t, state: "none" });
  }
  for (const [a, b, every] of job.plan.spans) {
    const from = Math.max(a, at.min), to = Math.min(b, 1440);
    if (from >= to) continue;
    if (every < 15) { out.push({ from, to, state: "next" }); continue; }
    for (let t = a + Math.max(0, Math.ceil((from - a) / every)) * every; t <= to; t += every) if (t > at.min && t < 1440) out.push({ from: t, state: "next" });
  }
  return out.sort((x, y) => x.from - y.from);
}

export type Cell = { day: string; runs: number; bad: number; state: State | null };
/** One job's last days, oldest first: how many runs were written down each day, and the worst of them. */
export function dayCells(runs: Run[], days: string[]): Cell[] {
  const worst = { ok: 0, warn: 1, bad: 2 };
  return [...days].reverse().map((day) => {
    const own = runs.filter((r) => istAt(r[0]).day === day);
    return { day, runs: own.length, bad: own.filter((r) => r[1] !== "ok").length, state: own.reduce<State | null>((s, r) => (!s || worst[r[1]] > worst[s] ? r[1] : s), null) };
  });
}

/** When today's market hours are, from the job that watches every price while a market is open: India's opens in the morning, New York's in India's evening. */
export function openHours(jobs: JobRow[]): { market: "IN" | "US"; from: number; to: number }[] {
  return (jobs.find((j) => j.id === "stock-alerts")?.plan?.spans ?? []).map(([from, to]) => ({ market: from < 900 ? "IN" as const : "US" as const, from, to: Math.min(to, 1440) }));
}

/** The minutes until a job's next planned run today; a job with nothing left today comes last. */
export function nextToday(job: JobRow, now: number): number {
  const m = istAt(now).min, times = (job.plan?.times ?? []).filter((t) => t > m), spans = (job.plan?.spans ?? []).filter(([, b]) => b > m).map(([a]) => Math.max(a, m));
  return Math.min(...times, ...spans, 1e6);
}

const COUNT = ["None", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"];
/** "63 jobs run by themselves. Two are having trouble and are trying again." A job that has not run since it was set up is counted apart. */
export function jobsLine(jobs: JobRow[]): string {
  const look = jobs.filter((j) => j.state !== "ok"), wait = look.filter((j) => !j.last_run && !j.error).length, bad = look.length - wait, n = (v: number) => COUNT[v] ?? String(v);
  return [jobs.length === 1 ? "1 job runs by itself." : `${jobs.length} jobs run by themselves.`,
    bad ? `${n(bad)} ${bad === 1 ? "is having trouble and is trying" : "are having trouble and are trying"} again.` : "", wait ? `${n(wait)} ${wait === 1 ? "hasn't" : "haven't"} run yet.` : "",
    look.length ? "" : "Every one of them is fine."].filter(Boolean).join(" ");
}
