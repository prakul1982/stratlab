/* Admin → Home → Key numbers (admin209, owner 23 Dec: "update everything to latest"): the figures the owner reads first, in one row of
 * tiles: users, sign-ups by week, paying users, money in the last 30 days, Claude's spend against its budget, how fresh the data is and
 * the jobs failing. Each figure is one the server counted (Overview's stats and status, the jobs list); none is worked out here beyond a
 * count or a sum. No React here, so the unit tests read it as it is. */
import type { JobRow, Overview } from "./AdminContext";
import type { SourceRow } from "./AdminContext";
import { jobLight } from "./jobsView";

export type Week = { week: string; count: number };
export type AiSpend = { month?: string | null; usd: number | null; budget_usd: number | null; tier?: string | null };

/** "6", "this week · 7 last week · 28 in 8 weeks": the current week's sign-ups (so far), with last week's and the eight weeks' counts, oldest first. */
export function weeksLine(weeks: Week[] | null | undefined): { value: string; note: string; counts: number[] } | null {
  if (!weeks?.length) return null;
  const counts = weeks.map((w) => w.count);
  const now = counts[counts.length - 1], last = counts.length > 1 ? counts[counts.length - 2] : null;
  const total = counts.reduce((a, n) => a + n, 0);
  return { value: String(now), note: ["this week", last != null ? `${last} last week` : "", `${total} in ${counts.length} week${counts.length === 1 ? "" : "s"}`].filter(Boolean).join(" · "), counts };
}

/** "$12.40", "of $200.00 this month (6% used)": Claude's spend (both keys together) against the credit they have; null when the meter
 * wasn't read. The credit is in the note: beside the spend it broke the tile's figure over two lines. */
export function aiSpendLine(a: AiSpend | null | undefined): { value: string; note: string; share: number | null } | null {
  if (!a || a.usd == null) return null;
  const usd = (v: number) => `$${v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  const share = a.budget_usd ? Math.round((a.usd / a.budget_usd) * 100) : null;
  return { value: usd(a.usd),
    note: `${a.budget_usd ? `of ${usd(a.budget_usd)} ` : ""}this month${share != null ? ` (${share}% used)` : ""}${a.tier === "off" ? "; at the cap, Claude is skipped until the month turns" : ""}`, share };
}

/** How fresh the data is: the outside sources and the background jobs together, as "18 of 20 OK", with what needs a look named. */
export function freshLine(sources: SourceRow[] | undefined, jobs: JobRow[] | null): { value: string; note: string; state: "ok" | "warn" | "bad" } | null {
  const rows = [...(sources ?? []).map((s) => ({ label: s.label, state: s.state })), ...(jobs ?? []).map((j) => ({ label: j.name, state: jobLight(j) as string }))];
  if (!rows.length) return null;
  const look = rows.filter((r) => r.state !== "ok" && r.state !== "idle"), wait = rows.filter((r) => r.state === "idle").length;
  const names = look.slice(0, 2).map((r) => r.label).join(", ") + (look.length > 2 ? ` and ${look.length - 2} more` : "");
  return { value: `${rows.length - look.length - wait} of ${rows.length} OK`, note: look.length ? `To look at: ${names}` : wait ? `${wait} not run yet` : "Every source and job is OK",
    state: look.some((r) => r.state === "bad") ? "bad" : look.length ? "warn" : "ok" };
}

/** The jobs whose last run failed (a Problem light), named. */
export function failingLine(jobs: JobRow[] | null): { value: number; note: string } | null {
  if (!jobs) return null;
  const bad = jobs.filter((j) => j.state === "bad");
  return { value: bad.length, note: bad.length ? bad.slice(0, 2).map((j) => j.name).join(", ") + (bad.length > 2 ? ` and ${bad.length - 2} more` : "") : `None of ${jobs.length} job${jobs.length === 1 ? "" : "s"}` };
}

/** The stats' own sign-up figures, when the server is older than the weekly counts. */
export function usersNote(st: Overview["stats"]): string {
  return `${st.new_7d} new in 7 days · ${st.signups_today} today`;
}
