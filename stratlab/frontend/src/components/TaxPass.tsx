import { useState } from "react";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { usePricing } from "../lib/currency";
import { openCheckout, type OneTimeOrder } from "../lib/checkout";
import { track } from "../lib/analytics";
import { TAX_PASS_REFUND } from "../lib/refundWords";
import { usePaused } from "../lib/payPause";
import { PayPausedButton, PaymentsPausedNotice } from "./PaymentsPaused";
import { goodPhone, phoneTyped } from "../lib/payPhone";
import { PayPhone } from "./PayPhone";
import { Card, Notice } from "./kit";

/** pass146 (owner, 6 Dec: a tax pass, "keep a competitive pricing"): the tax tools for one payment until the 31 October after it (the last ITR
 * due date), for someone who doesn't want a plan. Shown where a tax feature is locked (Plans, Tax tools); hidden on a plan that has them,
 * and while payments are off. Checkout opens a Razorpay order; the server checks the payment before the pass turns on. */
export function TaxPassCard({ source }: { source: "plans" | "tax_tools" }) {
  const { me, notify, fail, refreshMe, viewAs } = useApp();
  const { pricing } = usePricing();
  const [busy, setBusy] = useState(false);
  const paused = usePaused();
  const [noPhone, setNoPhone] = useState(false);
  const cashfree = pricing?.offer?.provider === "cashfree";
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
    if (cashfree && !goodPhone(phoneTyped())) { setNoPhone(true); return; }
    track("tax_pass_clicked", { source });
    setBusy(true);
    try {
      const d = await api<OneTimeOrder>("/billing/tax-pass/order", { method: "POST", ...(cashfree ? { body: { phone: goodPhone(phoneTyped()) } } : {}) });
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
            pack for your CA, and US shares in Indian tax. It covers the March instalment and the return, whichever date yours is due: 31 July, 31 August with F&O or intraday income, 31 October with a tax audit. Nothing renews. {TAX_PASS_REFUND}</span>
        </div>
        {cashfree && !paused && <PayPhone missing={noPhone} />}
        {paused ? <PayPausedButton />
          : <button type="button" className="btn" disabled={busy} onClick={() => void buy()} data-testid="tax-pass-buy">{busy ? "Opening…" : "Get the tax pass"}</button>}
      </div>
      {source === "tax_tools" && <PaymentsPausedNotice />}
    </Card>
  );
}
