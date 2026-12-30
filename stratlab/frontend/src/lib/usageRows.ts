/* Settings' "Your usage" and Account's "Closest to a limit" (29 Dec 2026): every limit the account has, in the words each needs. The rows are the server's (GET /me/usage); what only
 * /me knows (what lifts a limit for now, an admin's caps, the paper sessions and the trial) is said on its row. Pure, so the unit tests read it on its own. */
import { noneOnPlan, planLabel, plannedKept, trialUse, viewedFreeKeepsSessions } from "./account";
import { LIMITS } from "./plans";
import type { Me } from "./types";
import { resetsWord, usedWord, type Usage, type UsageRow } from "./usageText";

export type UsageLine = { key: string; name: string; used: number | null; limit: number | null; /** what stands at its end: "6 of 40", "3 (no limit)" */ text: string; /** what is left and when it starts again */ line: string; /** starts again by itself */ again: boolean };
export type UsageMe = Pick<Me, "usage" | "plan" | "paid_plan" | "plan_info" | "view_as" | "trial" | "live_running" | "live_limit" | "is_admin" | "promo" | "free_basic_until" | "pro_trial">;

/** The limits as /me itself knows them, while GET /me/usage is on its way or can't be read: the month's counts, today's reads and the kept limits without their counts
 * (LIVE8B-007: a Free account's tight limits were missing until, and unless, the second read came). */
export function usageOfMe(me: UsageMe): Usage {
  const u = me.usage, row = (key: string, label: string, used: number | null | undefined, limit: number | null | undefined, resets: UsageRow["resets"]): UsageRow | null =>
    used === undefined && limit === undefined ? null : { key, label, used: used ?? null, limit: limit ?? null, left: limit == null || used == null ? null : Math.max(0, limit - used), resets };
  const search = me.plan_info?.search_ai_per_day;
  return { plan: planLabel(me), rows: [
    row("research_ai", "Fresh AI reads, refreshes included", u.ai_reads_today, u.ai_reads_limit, "day"), search != null ? row("search_ai", "AI answers in the search box", null, search, "day") : null,
    row("theme", "New themes mapped", u.theme_used, u.theme_limit, "month"), row("backtest", "Backtests", u.backtests_used, u.backtests_limit, "month"), row("ai", "AI strategy builds", u.ai_used, u.ai_limit, "month"),
    row("deepdive", "Company analyses", u.deepdive_used, u.deepdive_limit, "month"), row("deck", "Decks (PDF or PowerPoint)", u.deck_used, u.deck_limit, "month"),
    ...plannedKept(me.plan_info as unknown as Record<string, unknown>).map((k) => row(k.key, KEPT[k.key] ?? k.key, null, k.limit, null)),
  ].filter((r): r is UsageRow => !!r) };
}
const KEPT: Record<string, string> = { stock_alerts: "Active stock alerts", screens: "Saved screens", holdings: "Stocks in My Holdings", mf_schemes: "Mutual fund schemes", networth_items: "Net worth entries", journal_trades: "Journal trades kept" };

const cap = (n: number) => n.toLocaleString("en-IN");
/** From four fifths of a limit on: the bar turns orange. */
export const isClose = (r: Pick<UsageLine, "used" | "limit">) => r.limit != null && r.limit > 0 && r.used != null && r.used / r.limit >= 0.8;

function lineOf(r: UsageRow, me: UsageMe, now: Date): string {
  const u = me.usage, plan = planLabel(me), left = r.left != null ? `${cap(r.left)} left` : "";
  const again = r.resets === "day" ? "starts again at midnight, India time" : r.resets === "month" ? `starts again on ${resetsWord({ resets: "month" }, now)}` : "";
  if (r.key === "research_ai" && r.limit == null) {
    if (u.ai_reads_cap_for === "admin") return u.ai_reads_plan_limit != null ? `${cap(u.ai_reads_plan_limit)} a day, not enforced for you as an admin` : "no daily cap for the site's admins";
    return "no daily cap on Pro";
  }
  if (r.key === "ai" && r.limit == null && u.ai_builds_per_day != null) return `up to ${cap(u.ai_builds_per_day)} a day${me.is_admin ? ", not enforced for you" : ""}`;
  const planCap = r.key === "deepdive" ? u.deepdive_plan_limit : r.key === "deck" ? u.deck_plan_limit : null;
  if (r.limit == null && planCap != null && u.lifted_by) return `no limit during ${u.lifted_by}; ${plan} has ${planCap} a month`;
  if (r.key === "deck" && r.limit === 0) return noneOnPlan(plan, "Basic", LIMITS.basic.decks_per_month, "The sample deck is on Plans.");
  if (r.key === "journal_trades") return r.limit == null ? "every trade is kept" : "older ones leave the list";
  if (r.limit == null) return r.resets === "month" ? "this month" : r.resets === "day" ? "today" : "kept on your account";
  if (r.used != null && r.used > r.limit) return [`limit reached`, again || "remove one to add another"].join(", ");
  return [r.left === 0 ? "limit reached" : left, again].filter(Boolean).join(", ") || "when you remove one, it frees up";
}

/** "6 of 40", "3, no limit"; a count that isn't known says the limit alone (the journal's: it keeps the last of them). */
const textOf = (r: UsageRow) => (r.key === "journal_trades" && r.used == null ? (r.limit == null ? "Every trade" : `The last ${r.limit}`) : r.used == null ? (r.limit == null ? "No limit" : `Up to ${cap(r.limit)}`) : usedWord(r).replace(" (no limit)", ", no limit"));

/** Every row, the paper sessions with them. */
export function usageLines(usage: Usage, me: UsageMe, now: Date = new Date()): UsageLine[] {
  const rows = usage.rows.map((r) => ({ key: r.key, name: r.label, used: r.used, limit: r.limit, text: textOf(r), line: lineOf(r, me, now), again: r.resets != null }));
  const n = me.live_running, most = me.live_limit;
  const trial = me.trial ? trialUse(me).split(" · ").slice(1).join(", ") : viewedFreeKeepsSessions(me) ? "kept running: you're viewing as Free; a real Free plan stops them when the trial ends" : "";
  return [...rows, { key: "sessions", name: "Paper sessions running", used: n, limit: most, text: `${n} of ${most}`, line: trial || (n >= most ? "limit reached" : `${most - n} left`), again: false }];
}

/** The rows with a limit, the fullest first. */
export const closest = (rows: UsageLine[], n = 4): UsageLine[] => rows.filter((r) => r.limit != null && r.limit > 0 && r.used != null).sort((a, b) => b.used! / b.limit! - a.used! / a.limit!).slice(0, n);
