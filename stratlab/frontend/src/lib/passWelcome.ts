/* The big welcome for someone who arrived by a private Pro link (lib/share.ts): the server's answer waits here until the app's frame draws it
 * (components/PassWelcomeHost.tsx). Pure rules plus a tiny store; unit/proPass.test.mjs checks them. */
import { useSyncExternalStore } from "react";
import type { PassAnswer } from "./share";

export type Welcomed = { label: string; until: string };

/** The answers that get the big welcome: Pro is on, and until when is known. Anything else is one line in the toast. */
export const welcomed = (a: PassAnswer): Welcomed | null =>
  (a.status === "given" || a.status === "already") && a.until ? { label: a.label ?? "", until: a.until } : null;

let now: Welcomed | null = null;
const subs = new Set<() => void>();
export function setPassWelcome(w: Welcomed | null) {
  if (now === w) return;
  now = w;
  subs.forEach((f) => f());
}
const subscribe = (f: () => void) => { subs.add(f); return () => { subs.delete(f); }; };
export const usePassWelcome = () => useSyncExternalStore(subscribe, () => now, () => null);
