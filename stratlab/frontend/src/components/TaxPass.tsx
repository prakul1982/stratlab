import { useState } from "react";
import { api, loadRazorpay } from "../lib/api";
import { useApp } from "../lib/app";
import { usePricing } from "../lib/currency";
import { track } from "../lib/analytics";
import { Card, Notice } from "./kit";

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
      const d = await api<{ order_id: string; key_id: string; amount: number; currency: string; email: string; name: string; description: string }>(
        "/billing/tax-pass/order", { method: "POST" });
      await loadRazorpay();
      const rz = new window.Razorpay({
        key: d.key_id, order_id: d.order_id, amount: d.amount, currency: d.currency, name: `${d.name} · Tax pass`, description: d.description,
        prefill: { email: d.email || "" }, theme: { color: "#1D1B17" },
        handler: async (resp: unknown) => {
          try {
            const got = await api<{ tax_pass: { until: string } }>("/billing/tax-pass/verify", { method: "POST", body: resp });
            await refreshMe();
            notify(`Your tax pass is on until ${day(got.tax_pass.until)}.`);
          } catch (e) { fail(e); }
          finally { setBusy(false); }
        },
        modal: { ondismiss: () => setBusy(false) },
      });
      rz.on("payment.failed", (r: { error: { description: string } }) => { notify(`Payment failed: ${r.error.description}`); setBusy(false); });
      rz.open();
    } catch (e) { fail(e); setBusy(false); }
  };
  return (
    <Card label="Tax pass" className="tax-pass" testId="tax-pass-card">
      <div className="tax-pass-row">
        <div className="tax-pass-words">
          <b>Tax pass: ₹{offer.price.toLocaleString("en-IN")} once, until {day(offer.until)}</b>
          <span className="small muted">Every tax tool without a plan: advance tax amounts, the tax report's CSV and PDF, the ITR-ready schedules and
            pack for your CA, and US shares in Indian tax. Runs to the ITR due date, so it covers the March instalment and your return. Nothing renews.</span>
        </div>
        <button type="button" className="btn" disabled={busy} onClick={() => void buy()} data-testid="tax-pass-buy">{busy ? "Opening…" : "Get the tax pass"}</button>
      </div>
    </Card>
  );
}
