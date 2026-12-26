import type { HealthState } from "../../components/kit";
import { fmtDate, IST } from "../../lib/format";

/* Admin → Emails and posts → LinkedIn's words and states, apart from the page so the unit tests read them (social103; social104: the StratLab Company Page). */

export type SocialNet = {
  key: "x" | "linkedin"; name: string; configured: boolean; connected: boolean; enabled: boolean; expires_at: string | null; days_left: number | null;
  problem: string | null; failed: { at: string | null; status: string; error: string | null; day: string | null } | null;
  vars: string[]; callback: string; scopes: string; account: string | null; connected_at: string | null; renews: boolean;
  next: { at: string; parts: string[]; theme: string; link: string; insight?: string | null; image?: string | null } | null; next_note: string | null;
  /** social104: the weekdays it posts on (0 Monday) and the schedule in words */
  days?: number[]; schedule?: string;
  /** LinkedIn only (social104): signed in to the page's app; the Company Page it posts as; the pages the sign-in administers; the old personal sign-in */
  signed_in?: boolean; page?: { id: string; name: string } | null; pages?: { id: string; name: string }[];
  legacy?: { name: string; connected_at: string | null } | null;
  /** X only (pay-per-use): this month's posts and replies, the estimated cost in dollars, the monthly cap and why posting is paused */
  month?: { month: string; posts: number; replies: number; cost_usd: number; cap: number; paused: string | null; usd_inr: number | null;
    rates: { link_post: number; plain_post: number; reply: number } };
  thread?: boolean;
};
export type SocialPost = { id: string; net: string; name: string; kind: "daily" | "manual"; day: string; at: string; updated: string | null; theme: string | null;
  region: string | null; link: string | null; status: "sending" | "posted" | "failed" | "unknown"; attempts: number; url: string | null; error: string | null;
  parts: number; text: string };
export type SocialState = { networks: SocialNet[]; posts: SocialPost[]; vault_ready: boolean; schedule: string; offline: boolean };

export const LIMIT: Record<SocialNet["key"], number> = { x: 280, linkedin: 1300 };
export const RESULT: Record<string, string> = {
  connected: "connected. Switch its posts on when you're ready.",
  pick_page: "connected. You administer several Company Pages: pick the StratLab page on its card.",
  no_page: "wasn't connected: that LinkedIn member isn't an administrator of any Company Page. The reason is on its card.",
  denied: "wasn't connected: the sign-in was cancelled on its page.",
  expired: "wasn't connected: the sign-in took too long or was already used. Press Connect again.",
  failed: "wasn't connected: the network refused the sign-in. The reason is on its card.",
};
export const STATUS: Record<SocialPost["status"], { word: string; state: HealthState }> = {
  posted: { word: "Posted", state: "ok" }, sending: { word: "Sending", state: "warn" }, failed: { word: "Failed", state: "bad" }, unknown: { word: "Not sure it went", state: "warn" },
};

export const DAY_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
export const isPage = (n: SocialNet) => n.key === "linkedin";
export const connectWord = (n: SocialNet) => (isPage(n) ? "the StratLab page" : n.name);

/** A network's light and line: not set up, not connected, (LinkedIn) page to pick, connected (and until when), with any problem. */
export function netState(n: SocialNet): { state: HealthState; word: string; detail: string } {
  if (!n.configured) return { state: "warn", word: "Not set up", detail: isPage(n)
    ? `LinkedIn posts go out only as the StratLab Company Page. Its own LinkedIn app isn't set up yet: follow the steps below, then add ${n.vars.join(" and ")} in Railway → Variables and redeploy.`
    : `Add ${n.vars.join(" and ")} in Railway → Variables, then redeploy.` };
  if (n.problem && !n.connected && !n.signed_in) return { state: "bad", word: "Not connected", detail: n.problem };
  if (isPage(n) && n.signed_in && !n.page) return { state: "warn", word: "Pick the page", detail: "Signed in. You administer several Company Pages: pick the StratLab page below. Nothing posts until one is picked." };
  if (!n.connected) return { state: "warn", word: "Not connected", detail: isPage(n)
    ? "Press Connect the StratLab page: sign in on LinkedIn as an admin of the StratLab Company Page and come back here. StratLab never posts as your own profile."
    : `Press Connect ${n.name}: you sign in on ${n.name}'s own page and come back here.` };
  const who = isPage(n) ? `Posting as the Company Page ${n.page?.name ?? n.account ?? "StratLab"}${n.connected_at ? `, connected ${fmtDate(n.connected_at, { tz: IST })}` : ""}.`
    : `Connected as ${n.account ?? "your account"}${n.connected_at ? ` since ${fmtDate(n.connected_at, { tz: IST })}` : ""}.`;
  const until = n.renews ? " Stays connected: StratLab renews the sign-in by itself."
    : n.expires_at ? ` Sign-in ends ${fmtDate(n.expires_at, { tz: IST })}${n.days_left !== null ? ` (${n.days_left < 0 ? "ended" : `${n.days_left} day${n.days_left === 1 ? "" : "s"} left`})` : ""}: reconnect before then.` : "";
  const ending = !n.renews && n.days_left !== null && n.days_left <= 7;
  if (n.problem) return { state: "bad", word: "Problem", detail: `${who}${until} ${n.problem}` };
  return { state: ending ? "warn" : "ok", word: n.enabled ? "Posting" : "Connected, off", detail: `${who}${until}` };
}

/** social104: what the owner does once to let StratLab post as the Company Page (LinkedIn allows the Community Management API only alone on an app). */
export function pageSteps(callback: string, vars: string[]): string[] {
  return [
    "On developer.linkedin.com → My apps → Create app: a NEW app, with the StratLab Company Page as its LinkedIn Page, the privacy policy https://stratlab.studio/privacy and a logo. Verify it as the page's admin (Settings → Verify).",
    "Products → Community Management API → Request access. It must be the only product on this app; LinkedIn reviews the request.",
    `Auth → Authorized redirect URLs → add exactly: ${callback}`,
    `Railway → backend → Variables: paste the Auth tab's Client ID as ${vars[0]} and its Primary Client Secret as ${vars[1]}, then redeploy.`,
    "Back here: press Connect the StratLab page and sign in on LinkedIn as an admin of the page.",
  ];
}

