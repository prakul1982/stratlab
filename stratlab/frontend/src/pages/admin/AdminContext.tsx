import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { ServerBuild } from "../../lib/buildInfo";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import type { CalendarStatus } from "./HolidaysPanel";

export type Plan = "free" | "basic" | "pro";
export type AIRow = { /** the provider's id ("groq"); the server always sends it */ name?: string; label: string; configured: boolean; in_use: boolean; model: string | null; last_error: string | null; quota?: boolean; quick_rank?: number | null; research_rank?: number | null;
  /** whether it can answer now (a short rate limit still counts; a used-up free quota or a paused provider does not), and why
   * not in the provider's own words; how many of its models in use are paused; whether its free quota is used up */
  answering?: boolean | null; state_text?: string | null; paused_models?: number; quota_used?: boolean;
  /** what its last real result says (R7M-008): working, quota (free credit used up, or a card is needed), paused, failed,
   * untested (a key, nothing tried yet); null without a key. Older servers don't send it. */
  result?: "working" | "quota" | "paused" | "failed" | "untested" | null };
/** Which invoice seller details are still empty (R7M-001): `missing` names them; `gst` is whether invoices will carry GST. */
export type InvoiceSeller = { complete: boolean; missing: string[]; gst: boolean };
export type ServerError = { ref: string; at: string; method: string; path: string; error: string; where: string; build?: string | null };

export interface Overview {
  server: {
    kite_ready: boolean; kite_token_day: string | null; kite_invalid?: string | null; feed_connected: boolean; live_sessions: number; india_sessions?: number; options_sessions?: number;
    /** how many people's options sessions those are (Admin counts every user's) */
    options_users?: number;
    auto_login: { at: string | null; ok: boolean | null; message: string; how?: string }; auto_login_configured: boolean;
    /** the next automatic data login (India time), when it is set up */
    auto_login_next?: string | null;
    recent_errors?: ServerError[];
    /** when this server started (India time, like each error's "at"), so errors kept from before it are told apart */
    server_started_at?: string | null;
    billing_enabled: boolean; billing_hook?: { mode: string; last_at: string | null }; ai: AIRow[]; research?: { finnhub: boolean }; promo_until?: string | null;
    calendar?: CalendarStatus; invoice_seller?: InvoiceSeller;
    rules_watch?: { failing: { name: string; fails: number; error: string | null }[]; pending: string[] };
    audit_mismatches?: Partial<Record<"IN" | "US", number>>;
    /** when the whole-market audit's mismatched rows were checked (DJ-026) */
    audit_checked?: Partial<Record<"IN" | "US", { oldest: string; newest: string }>>;
    admin_alerts?: { email_ready: boolean; via?: string | null; to: string[]; quota?: BrevoQuota | null };
    sentry?: boolean;
    feedback_new?: number;       // Help & feedback reports not looked at yet            // whether server errors reach Sentry (sentry_sdk.is_initialized() on the server)
    /** while Indian data is offline: whether India is shut today anyway, and when the data login runs (DJ-003) */
    data_note?: { closed: "weekend" | "holiday" | null; back_at: string | null } | null;
    /** which build the server is (R24-009; older servers don't send it) */
    build?: ServerBuild;
    option_recorder?: { enabled: boolean; targets: string[]; every_minutes: number; today: number; day: string | null; last_at: string | null; last_error: string | null };
    /** the self-healing (owner, 4 Nov): what it is retrying, what it gave up on and emailed you about, and its short history */
    autofix?: AutofixStatus;
    /** each outside source's last good answer and last failure, with a plain verdict (admin100; older servers don't send it) */
    sources?: SourceRow[];
    /** X and LinkedIn's daily theme post (social103; older servers don't send it) */
    social?: SocialRow[];
  };
  stats: { users: number; plans: Record<Plan, number>; new_7d: number; signups_today: number; experiments_month: number; ai_month: number; ai_reads_month?: number;
    /** paid plans with a subscription behind them, and those the owner gave by hand (older servers send neither) */
    paying?: Record<"basic" | "pro", number>; given?: Record<"basic" | "pro", number>;
    /** people who pressed "Tell me when plans open" (older servers don't send it) */
    plan_interest?: number;
    /** the test accounts left out of every count above, unless shown (DJ-001) */
    test_accounts?: number;
    /** the invoices of the last 30 days, by currency (DJ-004) */
    revenue_30d?: { days: number; count: number; by_currency: Record<string, number> } | null;
    /** people who signed in or ran something in the last 7 days (DJ-004) */
    active_7d?: number | null;
    /** profile rows that are no sign-in account's (a settings key's tail taken for a user id), left out of every count (admin90) */
    stray_profiles?: number;
    /** when these counts were read (the server keeps them 45 s; admin90) */
    counted_at?: string;
    /** admin209: sign-ups in each of the last 8 weeks (Monday to Sunday, India time), oldest first, this week last */
    signups_weeks?: { week: string; count: number }[] | null;
    /** admin209: Claude's spend this month (both keys) against their credit; usd null when a meter wasn't read */
    ai_spend?: { month?: string | null; usd: number | null; budget_usd: number | null; tier?: string | null } | null };
}

/** One outside source (admin100): `state` and `word` its light ("OK", "Retrying", "Not answering", "Down", "Fix", "Not asked yet"),
 * `detail` what is true in words, `owner` whether only the owner can fix it (then `action` says how). */
export type SourceRow = { key: string; label: string; what: string; to: string; state: "ok" | "warn" | "bad"; word: string; detail: string;
  last_ok: string | null; last_fail: string | null; error: string | null; fails: number; owner: boolean; action: string | null; before_restart?: boolean };

/** One network's daily post (social103): set up, connected, switched on; when LinkedIn's sign-in ends (`days_left` whole days); a sign-in
 * problem; and the newest post that failed both tries or may not have gone out, in the last two days. */
export type SocialRow = { key: "x" | "linkedin"; name: string; configured: boolean; connected: boolean; enabled: boolean; expires_at: string | null;
  days_left: number | null; problem: string | null; failed: { at: string | null; status: "failed" | "unknown"; error: string | null; day: string | null } | null };

export type AutofixIssue = { id: string; name: string; problem: string | null; since: string | null; to: string; tries: number; of: number; next: string | null;
  action?: string | null; mailed?: string | null; held?: boolean };
export type AutofixEvent = { at: string; id: string; name: string; event: "tried" | "fixed" | "escalated"; text: string; to: string };
export type AutofixStatus = { trying: AutofixIssue[]; escalated: AutofixIssue[]; history: AutofixEvent[] };

/** Brevo's own figures for today (DJ-034): sends made, and what the plan has left of its daily limit. */
export type BrevoQuota = { sent_today: number | null; left_today: number | null; plan: string | null; limit_kind: string | null; error: string | null; dashboard: string };

export type JobRow = {
  id: string; name: string; schedule: string; /** the next time the schedule names, "Thu 29 Oct, 7:15 AM IST"; null when it is "every so often" */ next?: string | null; last_run: string | null; error: string | null; state: "ok" | "warn" | "bad"; running: boolean;
  /** when the current run began (LIVE3-006: "Running · 15 h ago" read as a run going for 15 hours; the 15 h was the last finished run) */
  running_since?: string | null;
  log: string[]; run: { label: string; path: string }[]; note: string | null;
};
export type ReportedRow = {
  id: string; name: string; author: string; email: string | null; description: string; reports: number;
  reasons: Record<string, number>; hidden: boolean; hidden_by: string | null; published_at: string;
};
export type Reported = { entries: ReportedRow[]; reasons: Record<string, string> };

type Ctx = {
  ov: Overview | null; setOv: (f: (o: Overview | null) => Overview | null) => void;
  /** whether the test accounts are counted and listed (DJ-001), and the switch */
  showTest: boolean; setShowTest: (on: boolean) => void;
  jobs: JobRow[] | null; reported: Reported | null; loading: boolean;
  reload: () => Promise<void>; reloadJobs: () => Promise<void>;
};
const AdminCtx = createContext<Ctx | null>(null);

/** What every Admin section reads: the server's status, the job list and what users reported. Loaded once for the area,
 * and again when a section changes something (or Refresh is pressed). */
export function AdminData({ children }: { children: ReactNode }) {
  const { fail } = useApp();
  const [ov, setOvState] = useState<Overview | null>(null);
  const [jobs, setJobs] = useState<JobRow[] | null>(null);
  const [reported, setReported] = useState<Reported | null>(null);
  const [loading, setLoading] = useState(true);
  const [showTest, setShowTestState] = useState(() => { try { return localStorage.getItem("admin-show-test") === "1"; } catch { return false; } });
  const setShowTest = useCallback((on: boolean) => {
    setShowTestState(on);
    try { localStorage.setItem("admin-show-test", on ? "1" : "0"); } catch { /* remembered for this visit only */ }
  }, []);
  const reloadJobs = useCallback(async () => {
    try { setJobs((await api<{ jobs: JobRow[] }>("/admin/jobs")).jobs); } catch (e) { fail(e); }
  }, [fail]);
  const load = useCallback(async (fresh: boolean) => {
    setLoading(true);
    // the three reads at once, each shown as it arrives: one after another made a cold Admin 7 s (R8O-007). The server
    // keeps Overview's counts 45 s; Refresh and a change made from a section read them again (fresh)
    const ovDone = api<Overview>(overviewPath(fresh, showTest)).then(setOvState).catch(fail);
    const libDone = api<Reported>("/admin/library").then(setReported).catch(fail);
    try { await Promise.all([ovDone, libDone, reloadJobs()]); } finally { setLoading(false); }
  }, [fail, reloadJobs, showTest]);
  const reload = useCallback(() => load(true), [load]);
  useEffect(() => { load(false); }, [load]);
  const value = useMemo<Ctx>(() => ({ ov, setOv: (f) => setOvState((o) => f(o)), showTest, setShowTest, jobs, reported, loading, reload, reloadJobs }),
    [ov, showTest, setShowTest, jobs, reported, loading, reload, reloadJobs]);
  return <AdminCtx.Provider value={value}>{children}</AdminCtx.Provider>;
}

/** Overview's address: read again (`fresh`), and with the test accounts counted (DJ-001). */
export function overviewPath(fresh: boolean, test: boolean): string {
  const q = [fresh && "fresh=1", test && "test=1"].filter(Boolean).join("&");
  return `/admin/overview${q ? `?${q}` : ""}`;
}

export function useAdmin(): Ctx {
  const c = useContext(AdminCtx);
  if (!c) throw new Error("useAdmin outside Admin");
  return c;
}

/** The menu's groups, in order (admin209): a section names its group; Overview stands alone at the top. */
export const GROUPS = ["Customers", "Outreach", "Data and decks", "Site"] as const;
export type Group = (typeof GROUPS)[number];
export type Section = { path: string; label: string; title: string; lede: string; tabs: string[]; group: Group | null;
  /** a sub-address the section reads itself (Emails' /admin/emails/<kind>) */
  sub?: string };

/** The sections of Admin, in menu order. `tabs` are the old ?tab= names that now open each one. To add a section: an entry here (its
 * group, path and words), its page in AdminPage's VIEWS, and its name in lib/title.ts ADMIN_SECTIONS (unit/admin209.test.mjs checks the
 * three agree). To add a panel: a card in its section's file. */
export const SECTIONS: Section[] = [
  { path: "", label: "Overview", title: "Overview", tabs: ["overview"], group: null, lede: "What needs you today, then the numbers that matter and how every service and data feed is doing." },
  { path: "users", label: "Users and growth", title: "Users and growth", tabs: ["users"], group: "Customers", lede: "Who is on StratLab and their plans, test accounts, invite rewards, the growth loops and the launch offer." },
  { path: "money", label: "Money", title: "Money", tabs: ["billing"], group: "Customers", lede: "Payments, subscriptions, company decks sold, the founding and student offers, prices outside India and invoices." },
  { path: "feedback", label: "Feedback", title: "Feedback", tabs: [], group: "Customers", lede: "What people reported from the Feedback button: something broken, a feature not working, or an idea. Each new one is also emailed to you." },
  { path: "social", label: "Social", title: "Social", tabs: [], group: "Outreach", lede: "The theme post on LinkedIn, as the StratLab Company Page only: connect the page, switch posting on, see the next post with its image and the last ones." },
  { path: "emails", label: "Emails", title: "Emails", tabs: [], group: "Outreach", sub: ":kind", lede: "The follow emails' switch and daily cap, and every email StratLab sends as a reader gets it. The market briefs shown are the newest real issues; the rest use made-up details." },
  { path: "data", label: "Data and jobs", title: "Data and jobs", tabs: ["checks"], group: "Data and decks", lede: "Every background job with its last and next run and a button to run it now; the broker login, exchange holidays, mutual fund houses, the blog, the reading queues and storage." },
  { path: "quality", label: "Quality", title: "Quality", tabs: [], group: "Data and decks", lede: "Audits of the company data, the theme engine's notes, strategies users reported, and the rates and rules StratLab uses." },
  { path: "library", label: "Library", title: "Library", tabs: [], group: "Data and decks", lede: "Everything worked out once and kept for every user, with how often each was served, its size and when it was last read; what is no longer used can be removed." },
  { path: "engines", label: "Decks and engines", title: "Decks and engines", tabs: [], group: "Data and decks", lede: "Decks people opened this month, how each theme and company is served (grades, known issues, your switches and rollback), and Ask this analysis: its switch, daily limits, use and cost." },
  { path: "system", label: "System", title: "System", tabs: ["services"], group: "Site", lede: "Server errors, other services, AI providers with their credit left and spend, the daily feature check, the build and real prices for testing." },
];
