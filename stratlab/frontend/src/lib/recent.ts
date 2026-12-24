/* The companies opened lately, for the search box and "Look up a company" (Release 225: a reader who opened TCS an hour ago found it in none of
 * the three places they looked). Kept in this browser for each account, newest first; nothing is sent anywhere. Every read and write can fail
 * (storage off, a private window): then there are none. */

export interface RecentCo { region: "IN" | "US"; symbol: string; name: string }
export const RECENT_MAX = 8;
const key = (uid: string | null | undefined) => `stratlab.recent.co.${uid ?? "me"}`;

export function readRecent(uid: string | null | undefined): RecentCo[] {
  try {
    const got = JSON.parse(localStorage.getItem(key(uid)) || "[]") as RecentCo[];
    return Array.isArray(got) ? got.filter((x) => x && (x.region === "IN" || x.region === "US") && typeof x.symbol === "string" && typeof x.name === "string").slice(0, RECENT_MAX) : [];
  } catch { return []; }
}

/** The list with this company at its head. */
export function withRecent(list: RecentCo[], c: RecentCo): RecentCo[] {
  return [c, ...list.filter((x) => !(x.region === c.region && x.symbol === c.symbol))].slice(0, RECENT_MAX);
}

export function addRecent(uid: string | null | undefined, c: RecentCo): void {
  try { localStorage.setItem(key(uid), JSON.stringify(withRecent(readRecent(uid), c))); } catch { /* storage off */ }
}
