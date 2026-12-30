import { useCallback, useEffect, useState } from "react";
import { CFG } from "./config";
import { configOn } from "./flags";
import { homeRegion } from "./homeMarket";
import { pausedByPricing, pausedNow, pricesReadBy, usePaused, withPause } from "./payPause";
import { publicGet } from "./http";
import { pickPriceCur, savePriceCur, savedPriceCur, type PriceCur } from "./priceCurrency";
import type { Offer } from "./types";
import { usdRate } from "./usdAbout";

export type CurrencyRow = { symbol: string; name: string; basic: number; pro: number; basic_year: number; pro_year: number;
  charged_in: string; yearly_charged_in: string;
  /** the amount is the rupee charge (GST included) at today's rate, rounded: shown with "≈" while the card is charged in
   * rupees (R7O-008: "SAR 22" for a ₹699 charge that is about SAR 27) */
  converted?: boolean;
  /** a currency's own fixed price still charged in rupees: the rupee charge in this currency at today's rate, per field
   * ("basic", "pro", "basic_year", "pro_year"), so Plans says what the card is actually charged (R8O-006) */
  charge_about?: Partial<Record<"basic" | "pro" | "basic_year" | "pro_year", number>> };
export type Pricing = { currencies: Record<string, CurrencyRow>; countries: Record<string, string>; offer?: Offer;
  /** whether invoices carry GST (the seller's GSTIN is set in Admin → Money); the pages say "incl. GST" only then (R7M-001) */
  invoice?: { gst: boolean };
  /** rupees per dollar for the "about $" beside every rupee price (item 34): the daily read, or the server's fixed rate (`fallback`) */
  usd_inr?: { rate: number; fallback?: boolean };
  /** pass146: the tax pass's price and the day one bought today runs to; null while payments are off */
  tax_pass?: { price: number; currency: "INR"; until: string; features: string[] } | null;
  /** follow211: one company's deck for one payment: its price and its days; null while payments are off */
  deck_pass?: { price: number; currency: "INR"; days: number } | null };

/** The currency picker's old choice on this device: no longer read (item 34: every price is in rupees, with the dollar beside it),
 * and cleared so a stale "USD" can't come back. */
const KEY = "stratlab.currency";
try { localStorage.removeItem(KEY); } catch { /* storage off */ }

let shared: { at: number; got: Promise<Pricing>; paused?: boolean } | null = null;
/** One read of /pricing for every part of the page that shows a price (S6, Release 225: a company page asked it three times, a Free account's five or
 *  six), kept five minutes, as its rate and the offer's end move slowly; a failed read is asked again by whoever asks next. */
const PRICING_KEPT_MS = 5 * 60_000;
export function pricingRead(now = Date.now()): Promise<Pricing> {
  // (a copy from before the payments pause changed is not kept: the founding price's words say whether it can be bought)
  if (shared && now - shared.at < PRICING_KEPT_MS && (shared.paused === undefined || shared.paused === pausedNow())) return shared.got;
  const mine: NonNullable<typeof shared> = { at: now, got: publicGet<Pricing>("/pricing").then((r) => { mine.paused = !!r.offer?.paused; pausedByPricing(r.offer); return r; }) };
  shared = mine;
  mine.got.catch(() => { if (shared === mine) shared = null; });
  return mine.got;
}

/** Asked now, not from the kept copy (the payments notice, opened on a page left open). */
export function pricingAgain(): Promise<Pricing> { shared = null; return pricingRead(Date.now()); }
pricesReadBy(() => pricingAgain().catch(() => undefined));

/** Prices, from /pricing: always shown in rupees, the currency every card is charged in, with "about $" beside each (item 34,
 * owner 29 Oct: no browser locale or saved choice shows dollars alone, LIVE1B-067/078). `rate` is the USD/INR rate the dollar
 * figures use (lib/usdAbout.ts). */
export function usePricing() {
  const [p, setP] = useState<Pricing | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "failed">("loading");
  const paused = usePaused();
  useEffect(() => {
    let live = true;
    // asked again twice before "couldn't be loaded" (R65-002: one failed read during a deploy left the landing page saying
    // today's offer couldn't be loaded)
    let timer = 0;
    const read = (left: number) => pricingRead().then((r) => { if (live) { setP(r); setStatus("ready"); } })
      .catch(() => { if (!live) return; if (left > 0) timer = window.setTimeout(() => read(left - 1), left === 2 ? 1500 : 4000); else { setP(null); setStatus("failed"); } });
    void read(2);
    return () => { live = false; window.clearTimeout(timer); };
  }, [paused]);
  return { pricing: p, currency: "INR" as const, status, rate: usdRate(p) };
}

/** Dollar checkout is switched on in /config.js (USD_CHECKOUT): only then is a dollar price charged in dollars, and only for a period
 * the server has USD Razorpay plans for (lib/priceCurrency chargedInUsd). Off: dollars are shown and rupees charged. */
export const usdCheckoutOn = (): boolean => configOn(CFG.USD_CHECKOUT);

const local = (): Storage | null => { try { return window.localStorage; } catch { return null; } };

/** The currency the plans are shown in (owner, 16 Nov): the visitor's choice on the "Prices in" switch, kept on this device, else
 * dollars for the US region (lib/homeMarket) and rupees elsewhere. `auto` while no choice is made, so the page says why. */
export function usePriceCur() {
  const [s, setS] = useState(() => pickPriceCur(savedPriceCur(local()), homeRegion()));
  const choose = useCallback((cur: PriceCur) => { savePriceCur(local(), cur); setS({ cur, auto: false }); }, []);
  return { ...s, choose };
}


/** A paid plan's price in the visitor's currency, for a lock's note: "Basic is ₹699 a month or ₹6,999 a year." (the
 * amounts the Plans page shows, from one shared read of /pricing). Null until read, or when it can't be. */
export function usePlanPrice(plan: "basic" | "pro" | null | undefined): string | null {
  const [p, setP] = useState<Pricing | null>(null);
  usePaused();             // drawn again when payments are paused or on again: the line says so (withPause)
  useEffect(() => {
    if (!plan) return;
    let live = true;
    pricingRead().then((r) => { if (live) setP(r); }).catch(() => {});
    return () => { live = false; };
  }, [plan]);
  if (!plan || !p) return null;
  return planPriceLine(plan, p, shownCur(), usdCheckoutOn());
}

/** The currency the plans are shown in on this device, outside a component (the visitor's choice, else the region's). */
const shownCur = (): PriceCur => pickPriceCur(savedPriceCur(local()), homeRegion()).cur;

/** The same line outside a component (a 402's toast, DP2-022): from the one shared read of /pricing, null when it can't be read. */
export function planPriceFor(plan: "basic" | "pro"): Promise<string | null> {
  return pricingRead().then((r) => planPriceLine(plan, r, shownCur(), usdCheckoutOn())).catch(() => null);
}

export { money, planPriceLine } from "./planPrice";
export { aboutMoney } from "./rupeeCharge";
export { aboutUsd, inrWithUsd, rupees, usdNote, usdRate, USD_INR_FALLBACK } from "./usdAbout";
import { planPriceLine as priceWords } from "./planPrice";
/** The line as a lock or a toast says it: with the pause after it while new payments are paused (lib/payPause.ts). */
const planPriceLine = (...a: Parameters<typeof priceWords>): string | null => withPause(priceWords(...a));
