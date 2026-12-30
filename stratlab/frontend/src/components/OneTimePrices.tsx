import type { Pricing } from "../lib/currency";
import { inAndroidApp } from "../lib/androidApp";
import { usePaused } from "../lib/payPause";
import { DECK_REFUND, TAX_PASS_REFUND } from "../lib/refundWords";

/** Release 225 (P1-11): what is sold once, on a visitor's Plans page (pages/Login.tsx, loaded only there). The tax pass was named on /tax and one
 * company's deck in the Terms, and Plans, where prices are looked for, said neither. The prices, the date and the days are the server's
 * (GET /pricing, null while payments are off); the buying itself is after sign-in, where each is used. */
export function OneTimePrices({ pricing }: { pricing: Pick<Pricing, "tax_pass" | "deck_pass"> }) {
  const paused = usePaused();
  const tax = pricing.tax_pass, deck = pricing.deck_pass;
  if (inAndroidApp() || (!tax && !deck)) return null;
  const day = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
  const inr = (n: number) => `₹${n.toLocaleString("en-IN")}`;
  return (
    <div className="small muted k-measure m80 stack g8" data-testid="one-time-prices">
      <h2 className="h3">One-time purchases, without a plan</h2>
      {tax && <p><b>Tax pass: {inr(tax.price)} once, until {day(tax.until)}.</b> Advance tax amounts, the tax report's CSV and PDF, the ITR-ready schedules and US shares in Indian tax. It covers
        the return whichever date yours is due, 31 October with a tax audit included. {TAX_PASS_REFUND}</p>}
      {deck && <p><b>One company's deck: {inr(deck.price)} once, for {deck.days} days.</b> Its full analysis, PDF, PowerPoint and Excel model. {DECK_REFUND}</p>}
      {/* while payments are paused the notice above the plans says so (components/PaymentsPaused.tsx) */}
      <p>Nothing renews.{paused ? "" : " Sign in to buy: the tax pass on Plans or in Tax tools, a deck on the company's own page."}</p>
    </div>
  );
}
