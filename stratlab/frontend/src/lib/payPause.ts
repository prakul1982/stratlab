import { useSyncExternalStore } from "react";
import type { Offer } from "./types";

/* New payments are paused for now (owner, 29 Dec 2026; the switch is Admin → Money → Payments, or the server's PAYMENTS_PAUSED). The one place
 * the pages know it and word it: every pay button, notice and price line reads this file and components/PaymentsPaused.tsx. Paused is not
 * "payments off" (lib/offerCore canBuy): the prices stay on the page. The server says so in `offer.paused` (/me, /pricing) and refuses every
 * new order itself (backend app/pay_pause.py), so a page opened before the pause can't start one either. */

/** The server's own words (backend app/pay_pause.py WORDS; its test keeps the two the same). */
export const PAUSED_WORDS = "Payments are paused for a short while as we update our payment system. Your account and all free features work as usual.";
/** On the quiet button that takes a pay button's place, and the notice's name. */
export const PAUSED_LABEL = "Payments paused";
/** After a price in a lock's or a limit's words. */
export const PAUSED_SHORT = "Payments are paused for now.";
/** The server's code on a refused order. */
export const PAUSED_CODE = "payments_paused";

let now = false, byAccount = false;
const hearing = new Set<() => void>();
const set = (v: boolean) => { if (v === now) return; now = v; hearing.forEach((f) => f()); };

/** Whether new payments are paused, by the newest answer. */
export const pausedNow = (): boolean => now;
/** What the signed-in account's /me says; null once there is no account. */
export function pausedByAccount(o: Pick<Offer, "paused"> | null | undefined): void {
  byAccount = !!o;
  if (o) set(!!o.paused);
}
/** What the public /pricing says: the answer for a visitor (an account's own answer is newer than a kept copy of the prices). */
export function pausedByPricing(o: Pick<Offer, "paused"> | null | undefined): void {
  if (!byAccount && o) set(!!o.paused);
}
export function usePaused(): boolean {
  return useSyncExternalStore((f) => { hearing.add(f); return () => { hearing.delete(f); }; }, pausedNow, pausedNow);
}

/** A price in a lock's words, with the pause said after it. */
export const withPause = (price: string | null): string | null => (price && now ? `${price} ${PAUSED_SHORT}` : price);

let again: (() => unknown) | null = null;
/** The price code (lib/currency.ts) says here how it is read again, so a page that shows no price needs none of it. */
export const pricesReadBy = (f: () => unknown): void => { again = f; };
/** The prices asked again, where the page has them (a visitor's page left open since the pause began or ended). */
export const readPricesAgain = (): void => { void again?.(); };

const OPEN = "stratlab:payments-paused";
/** Open the notice over the page (components/PaymentsPaused.tsx PaymentsPausedHost draws it, on every page). */
export function openPaused(): void { window.dispatchEvent(new Event(OPEN)); }
export function onPausedOpened(f: () => void): () => void {
  window.addEventListener(OPEN, f);
  return () => window.removeEventListener(OPEN, f);
}

/** An order the server refused because payments are paused (the page was open since before): its pay buttons change and the notice opens.
 * False for any other error, which the caller words as before. */
export function refusedAsPaused(e: unknown): boolean {
  if ((e as { code?: string } | null)?.code !== PAUSED_CODE) return false;
  set(true);
  openPaused();
  return true;
}
