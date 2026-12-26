/* feat207cal: the exit survey, one optional question, "What stopped you?" (backend/app/exit_survey.py keeps the answers; Admin → People → Feedback shows
 * them). Asked:
 *  - after a paid plan is cancelled (Account, under Plan and usage): the cancel has already gone through;
 *  - after the account is deleted (the page that says so): with the one-hour ticket the delete hands back, as the account is gone;
 *  - once when a signed-in Free account leaves the Plans page after looking at it for PLANS_SHOW_SECS seconds without starting a checkout: at
 *    most once in PLANS_EVERY_DAYS days on this device, never for one of StratLab's own accounts (the server's /me `internal`), an admin or
 *    View as. Leaving means going to another page in the app (a closed tab can't be asked anything). If this device's storage can't be read
 *    the 30 days can't be kept, so it isn't asked.
 * It never blocks or delays anything: skipping is one tap, and a failed send is let go. */
import { useCallback, useEffect, useRef, useSyncExternalStore } from "react";
import type { Me } from "./types";

export type Reason = "price" | "feature" | "trust" | "exploring" | "other";
export type Where = "cancel" | "plans" | "delete";
export const QUESTION = "What stopped you?";
export const REASONS: { value: Reason; label: string }[] = [
  { value: "price", label: "Too expensive" },
  { value: "feature", label: "Missing a feature" },
  { value: "trust", label: "Didn't trust the data" },
  { value: "exploring", label: "Just exploring" },
  { value: "other", label: "Other" },
];
/** The reasons that take a few words: the answer is sent with the Send button, not with the tap. */
export const WITH_TEXT: Reason[] = ["feature", "other"];
export const TEXT_MAX = 200;
export const TEXT_LABEL: Record<"feature" | "other", string> = { feature: "Which feature? (optional)", other: "In a few words (optional)" };
export const PLANS_SHOW_SECS = 12;
export const PLANS_EVERY_DAYS = 30;
export const ASKED_KEY = "stratlab.exitAsk.plans";
const DAY_MS = 86_400_000;

/** The Plans question may be asked of this person at all (a signed-in Free account, not StratLab's own). */
export function plansEligible(me: Pick<Me, "plan" | "paid_plan" | "internal" | "is_admin" | "view_as"> | null | undefined): boolean {
  if (!me) return false;
  if (me.internal || me.is_admin || me.view_as) return false;
  return (me.paid_plan ?? me.plan) === "free";
}

type Store = Pick<Storage, "getItem" | "setItem">;
const store = (): Store | null => { try { return typeof localStorage === "undefined" ? null : localStorage; } catch { return null; } };

/** Not asked on this device in the last 30 days. False when the device's storage can't be read or written. */
export function plansDue(now = Date.now(), s: Store | null = store()): boolean {
  if (!s) return false;
  try {
    const at = Number(s.getItem(ASKED_KEY) || 0);
    return !(at > 0 && now - at < PLANS_EVERY_DAYS * DAY_MS && at <= now);
  } catch { return false; }
}

/** Mark the question asked on this device now; false when it can't be kept (then it isn't asked). */
export function markPlansAsked(now = Date.now(), s: Store | null = store()): boolean {
  if (!s) return false;
  try { s.setItem(ASKED_KEY, String(now)); return true; } catch { return false; }
}

/** Whether leaving Plans now asks: eligible, long enough on the page (seconds it was in view), no checkout started, and due. */
export function askOnLeave(o: { eligible: boolean; seenMs: number; buying: boolean; due: boolean }): boolean {
  return o.eligible && !o.buying && o.due && o.seenMs >= PLANS_SHOW_SECS * 1000;
}

// ---- the question waiting to be shown in the app's frame (components/ExitSurveyHost.tsx) ----
let pending: { where: "plans" } | null = null;
const subs = new Set<() => void>();
const emit = () => subs.forEach((f) => f());
export function queueQuestion(where: "plans") { pending = { where }; emit(); }
export function clearQuestion() { pending = null; emit(); }
export function useQueuedQuestion() {
  return useSyncExternalStore((f) => { subs.add(f); return () => { subs.delete(f); }; }, () => pending, () => null);
}

/** The words sent with an answer: only for "Missing a feature" and "Other", one line, capped (the server cleans them again). */
export function wordsFor(reason: Reason, text: string): string {
  return WITH_TEXT.includes(reason) ? text.replace(/\s+/g, " ").trim().slice(0, TEXT_MAX) : "";
}

/** Plans: watches how long the page is in view while a signed-in Free account looks at it, and on leaving (going to another page in the
 * app) queues the question when askOnLeave says so, marking this device asked. Returns the call the page makes when a checkout starts. */
export function usePlansLeave(me: Parameters<typeof plansEligible>[0]): () => void {
  const buying = useRef(false);
  const eligible = plansEligible(me);
  useEffect(() => {
    if (!eligible || typeof document === "undefined") return;
    let seen = 0;
    let since = document.visibilityState === "visible" ? Date.now() : 0;
    const vis = () => {
      if (document.visibilityState === "visible") { if (!since) since = Date.now(); }
      else if (since) { seen += Date.now() - since; since = 0; }
    };
    document.addEventListener("visibilitychange", vis);
    return () => {
      document.removeEventListener("visibilitychange", vis);
      const seenMs = seen + (since ? Date.now() - since : 0);
      if (askOnLeave({ eligible, seenMs, buying: buying.current, due: plansDue() }) && markPlansAsked()) queueQuestion("plans");
    };
  }, [eligible]);
  return useCallback(() => { buying.current = true; }, []);
}
