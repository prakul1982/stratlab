import { dateOnly, fmtDate } from "../../lib/format";
import type { Plan } from "./AdminContext";

/* Admin → People → Users: the words for a user's plan, and the typed confirmation before their data is deleted. No React here,
 * so the unit tests read it as it is. */

export interface UserRow {
  id: string; email: string | null; created_at: string | null; plan: Plan; plan_set: string; plan_status: string | null;
  plan_until: string | null; cancel_at_period_end?: boolean; paying: boolean; one_payment?: boolean; experiments: number; ai_builds: number; referrals?: number; free_months?: number; /** a count only: no member's name or PAN reaches Admin (feat111) */ family_members?: number;
  /** a test account (DJ-001), the last sign-in, and the later of it and the last experiment or AI build (DJ-009) */
  test?: boolean; last_sign_in?: string | null; last_active?: string | null; sign_ins_unread?: boolean;
  /** auto105: the 7-day Pro trial of a new account: its end, and whether it runs, ended by a payment, or is over */
  pro_trial?: { until: string | null; state: "running" | "paid" | "over" } | null;
}

const istDay = (d: Date) => d.toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });

/** A given plan's end in words, by the India day (DJ-011: "until 24 Oct 2026" on 25 Oct in India, still on Pro by the
 * day's grace): "until 6 Nov 2026", "ends today", or "ended 24 Oct 2026". */
export function untilWords(iso: string, now: Date = new Date()): string {
  const end = new Date(iso);
  if (Number.isNaN(end.getTime())) return `until ${dateOnly(iso)}`;
  if (end.getTime() <= now.getTime()) return `ended ${dateOnly(iso)}`;
  return istDay(end) === istDay(now) ? "ends today" : `until ${dateOnly(iso)}`;
}

/** The month the Experiments and AI builds columns count, for their headers (DJ-012): "Oct". */
export const monthShort = (now: Date = new Date()): string => fmtDate(now, { year: false, tz: "Asia/Kolkata" }).replace(/^\d+\s*/, "");

export const PLAN_NAME: Record<Plan, string> = { free: "Free", basic: "Basic", pro: "Pro" };
/** A plan's place when the users are sorted by plan: Pro above Basic above Free. */
export const PLAN_RANK: Record<Plan, number> = { free: 0, basic: 1, pro: 2 };

/** How a paid plan came and how long it runs: "Razorpay", "Razorpay · renews 5 Nov 2026", "Razorpay · ends 5 Nov 2026" (cancelled), "Given · until 6 Nov 2026",
 * "Given · no end date". Empty for Free. */
export function planNote(u: Pick<UserRow, "plan" | "plan_until" | "paying" | "cancel_at_period_end" | "one_payment">, now: Date = new Date()): string {
  if (u.plan === "free") return "";
  if (u.paying && u.one_payment) return `One payment · ends ${u.plan_until ? dateOnly(u.plan_until) : "by itself"}`;
  if (u.paying) return u.plan_until ? `Razorpay · ${u.cancel_at_period_end ? "ends" : "renews"} ${dateOnly(u.plan_until)}` : "Razorpay";
  return u.plan_until ? `Given · ${untilWords(u.plan_until, now)}` : "Given · no end date";
}

/** What has to be typed before a user's data is deleted: their email (their id when there is none). */
export const confirmWord = (u: Pick<UserRow, "id" | "email">): string => u.email ?? u.id;

export { confirmMatches } from "../../lib/account";

export type PlanFilter = "all" | Plan;
export const PLAN_FILTERS: { value: PlanFilter; label: string }[] = [
  { value: "all", label: "All" }, { value: "free", label: "Free" }, { value: "basic", label: "Basic" }, { value: "pro", label: "Pro" },
];

/** The address that lists users: the email search, the plan, and the test accounts when shown (DJ-001). */
export function usersPath(q: string, plan: PlanFilter, test = false): string {
  return `/admin/users?q=${encodeURIComponent(q)}${plan === "all" ? "" : `&plan=${plan}`}${test ? "&test=1" : ""}`;
}

/** auto105: a user's Pro trial in Admin: "Pro trial · until 9 Dec 2026", "Pro trial · ended 9 Dec 2026", "Pro trial · ended by a payment". */
export function trialNote(t: NonNullable<UserRow["pro_trial"]>, now: Date = new Date()): string {
  if (t.state === "paid") return "Pro trial · ended by a payment";
  return t.until ? `Pro trial · ${untilWords(t.until, now)}` : "Pro trial";
}
