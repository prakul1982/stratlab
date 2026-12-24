import { useState } from "react";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { usePricing } from "../lib/currency";
import { openCheckout, type OneTimeOrder } from "../lib/checkout";
import { track } from "../lib/analytics";
import { inAndroidApp } from "../lib/androidApp";
import { Card, Notice } from "./kit";

/** Release 225 (P1-11): what is sold once, for a visitor on Plans: the ₹499 pass was named on /tax and the deck in the Terms, and Plans, where
 * prices are looked for, said neither. The server's own prices and dates; the buying itself starts after sign-in, where each is used. */
export function OneTimePrices() {
  const { me, viewAs } = useApp();
  const { pricing } = usePricing();
  const tax = pricing?.tax_pass, deck = pricing?.deck_pass;
  if (me || viewAs || inAndroidApp() || (!tax && !deck)) return null;
  const day = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
  return (
    <Card label="One-time purchases" testId="one-time-prices">
      <b>One-time purchases, without a plan</b>
      <ul className="k-list">
        {tax && <li><b>Tax pass: ₹{tax.price.toLocaleString("en-IN")} once, until {day(tax.until)}.</b> Advance tax amounts, the tax report's CSV and PDF, the ITR-ready schedules and US shares in Indian tax. A
          return with F&O or intraday income is due 31 August (31 October with a tax audit).</li>}
        {deck && <li><b>One company's deck: ₹{deck.price.toLocaleString("en-IN")} once, for {deck.days} days.</b> Its full analysis, PDF, PowerPoint and Excel model.</li>}
      </ul>
      <span className="small muted">Nothing renews. Sign in to buy: the tax pass is on this page and in Tax tools, a deck on the company's own page.</span>
    </Card>
  );
}

/** pass146 (owner, 6 Dec: a tax pass, "keep a competitive pricing"): the tax tools for one payment until the 31 July after it (the ITR
 * due date), for someone who doesn't want a plan. Shown where a tax feature is locked (Plans, Tax tools); hidden on a plan that has them,
 * and while payments are off. Checkout opens a Razorpay order; the server checks the payment before the pass turns on. */
export function TaxPassCard({ source }: { source: "plans" | "tax_tools" }) {
  const { me, notify, fail, refreshMe, viewAs } = useApp();
  const { pricing } = usePricing();
  const [busy, setBusy] = useState(false);
  const offer = pricing?.tax_pass;
  const held = me?.tax_pass;
  const day = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
  if (held) {
    return <div data-testid="tax-pass-held"><Notice label="Tax pass">Your tax pass runs until {day(held.until)}: advance tax amounts, the tax report's downloads,
      the ITR-ready schedules and US shares in Indian tax. One payment; nothing renews.</Notice></div>;
  }
  // a plan that already has every tax feature, payments off, or the owner's "View as": nothing to buy here
  if (!offer || !me || viewAs || me.plan_info?.features?.tax_tools !== false) return null;
  const buy = async () => {
    track("tax_pass_clicked", { source });
    setBusy(true);
    try {
      const d = await api<OneTimeOrder>("/billing/tax-pass/order", { method: "POST" });
      await openCheckout(d, "Tax pass", {
        onPaid: async (resp) => {
          try {
            const got = await api<{ tax_pass: { until: string } }>("/billing/tax-pass/verify", { method: "POST", body: resp });
            await refreshMe();
            notify(`Your tax pass is on until ${day(got.tax_pass.until)}.`);
          } catch (e) { fail(e); }
          finally { setBusy(false); }
        },
        onClosed: () => setBusy(false),
        onFailed: (why) => { notify(`Payment failed: ${why}`); setBusy(false); },
      });
    } catch (e) { fail(e); setBusy(false); }
  };
  return (
    <Card label="Tax pass" className="tax-pass" testId="tax-pass-card">
      <div className="tax-pass-row">
        <div className="tax-pass-words">
          <b>Tax pass: ₹{offer.price.toLocaleString("en-IN")} once, until {day(offer.until)}</b>
          <span className="small muted">Every tax tool without a plan: advance tax amounts, the tax report's CSV and PDF, the ITR-ready schedules and
            pack for your CA, and US shares in Indian tax. It covers the March instalment and a return due by 31 July; a return with F&O or intraday income is due 31 August (31 October with a tax audit). Nothing renews.</span>
        </div>
        <button type="button" className="btn" disabled={busy} onClick={() => void buy()} data-testid="tax-pass-buy">{busy ? "Opening…" : "Get the tax pass"}</button>
      </div>
    </Card>
  );
}
