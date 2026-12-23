import { loadRazorpay } from "./api";

/** What the server answers for a one-time payment's order (the tax pass, one company's deck: backend app/one_time.py). The amount is the
 * server's; the page only opens Razorpay's window with it. */
export type OneTimeOrder = { order_id: string; key_id: string; amount: number; currency: string; email: string | null; name: string; description: string };

/** Razorpay's payment window for one order. `onPaid` gets Checkout's answer; `onClosed` when it is shut without paying; `onFailed` its reason. */
export async function openCheckout(d: OneTimeOrder, what: string, on: { onPaid: (resp: unknown) => void | Promise<void>; onClosed: () => void; onFailed: (why: string) => void }) {
  await loadRazorpay();
  const rz = new window.Razorpay({
    key: d.key_id, order_id: d.order_id, amount: d.amount, currency: d.currency, name: `${d.name} · ${what}`, description: d.description,
    prefill: { email: d.email || "" }, theme: { color: "#1D1B17" },
    handler: on.onPaid, modal: { ondismiss: on.onClosed },
  });
  rz.on("payment.failed", (r: { error: { description: string } }) => on.onFailed(r.error.description));
  rz.open();
}
