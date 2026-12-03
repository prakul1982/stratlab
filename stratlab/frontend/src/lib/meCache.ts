/** perf116: the person's /me answer kept for this tab session (memory is the app's own state; this is the copy that survives a reload), so the
 * pages that wait for the account (Plans, Account, Admin, the menu's plan line) draw at once on a reload or the next visit in the tab, while
 * /me is asked again in the background and its answer replaces this one. Five minutes at most, one account's, gone at sign-out. */
const KEY = "stratlab.me.v1";
const TTL_MS = 5 * 60_000;

export function readMe<T>(uid: string | undefined): T | null {
  if (!uid) return null;
  try {
    const raw = sessionStorage.getItem(KEY);
    if (!raw) return null;
    const x = JSON.parse(raw) as { uid?: string; at?: number; me?: T };
    if (x.uid !== uid || typeof x.at !== "number" || Date.now() - x.at > TTL_MS || !x.me) return null;
    return x.me;
  } catch { return null; }
}

export function keepMe(uid: string | undefined, me: unknown) {
  if (!uid) return;
  try { sessionStorage.setItem(KEY, JSON.stringify({ uid, at: Date.now(), me })); } catch { /* storage off or full */ }
}

export function forgetMe() {
  try { sessionStorage.removeItem(KEY); } catch { /* storage off */ }
}
