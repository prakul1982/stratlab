import { loadRazorpay } from "./api";

/** What the server answers for a one-time payment's order (the tax pass, one company's deck, a plan through Cashfree: backend app/one_time.py). The
 * amount is the server's; the page only opens the payment window with it. Release 266: `provider` "cashfree" carries its session instead of a key. */
export type OneTimeOrder = { order_id: string; key_id: string; amount: number; currency: string; email: string | null; name: string; description: string;
  provider?: "cashfree"; session?: string; mode?: "production" | "sandbox" };
type On = { onPaid: (resp: unknown) => void | Promise<void>; onClosed: () => void; onFailed: (why: string) => void };
type CashfreeDone = { error?: { message?: string; code?: string }; redirect?: boolean; paymentDetails?: { paymentMessage?: string } };

async function loadCashfree(mode: string): Promise<{ checkout: (o: { paymentSessionId: string; redirectTarget: string }) => Promise<CashfreeDone> }> {
  const w = window as unknown as { Cashfree?: (o: { mode: string }) => { checkout: (o: { paymentSessionId: string; redirectTarget: string }) => Promise<CashfreeDone> } };
  if (!w.Cashfree) await new Promise<void>((resolve, reject) => {
    const s = document.createElement("script");
    s.src = "https://sdk.cashfree.com/js/v3/cashfree.js";
    s.onload = () => resolve();
    s.onerror = () => reject(new Error("Couldn't load the payment window. Check your connection."));
    document.head.appendChild(s);
  });
  return w.Cashfree!({ mode });
}

/** Cashfree's window says only that it ended, never that it was paid: the server reads the order, whatever it says. A window shut early is looked up
 * too (a UPI payment can go through in the phone's app after it). */
async function openCashfree(d: OneTimeOrder, on: On) {
  const done = await (await loadCashfree(d.mode ?? "production")).checkout({ paymentSessionId: d.session!, redirectTarget: "_modal" });
  if (done.redirect) return;                     // the whole page goes to Cashfree and comes back to Account
  if (done.error && !done.paymentDetails) return on.onClosed();
  await on.onPaid({ razorpay_order_id: d.order_id, razorpay_payment_id: "", razorpay_signature: "" });
}

/** The payment window for one order. `onPaid` gets what the server checks; `onClosed` when it is shut without paying; `onFailed` its reason. */
export async function openCheckout(d: OneTimeOrder, what: string, on: On) {
  if (d.provider === "cashfree") return openCashfree(d, on);
  await loadRazorpay();
  const rz = new window.Razorpay({
    key: d.key_id, order_id: d.order_id, amount: d.amount, currency: d.currency, name: `${d.name} · ${what}`, description: d.description,
    prefill: { email: d.email || "" }, theme: { color: "#1D1B17" },
    handler: on.onPaid, modal: { ondismiss: on.onClosed },
  });
  rz.on("payment.failed", (r: { error: { description: string } }) => on.onFailed(r.error.description));
  rz.open();
}
