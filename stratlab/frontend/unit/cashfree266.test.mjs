// Release 266: payments through Cashfree: the mobile number, its window, and the words when a plan is one payment.
import test from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
import { readFileSync } from "node:fs";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) { try { return await n(s, c); } catch (e) { if (s.startsWith(".")) { for (const x of [".ts", ".tsx", "/index.ts"]) { try { return await n(s + x, c); } catch { /* next */ } } } throw e; } }`));
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("a mobile number is taken as the server takes it", async () => {
  const { goodPhone } = await import("../src/lib/payPhone.ts");
  for (const [raw, want] of [["98765 43210", "9876543210"], ["+91 98765-43210", "9876543210"], ["09876543210", "9876543210"], ["+1 (415) 555-0100", "+14155550100"],
    ["5876543210", null], ["12345", null], ["+91 12345", null], ["", null]]) assert.equal(goodPhone(raw), want, raw);
});

test("Cashfree's window: paid is asked of the server, closed is closed, and Razorpay is never loaded for it", async () => {
  globalThis.window = { location: { origin: "http://localhost" }, addEventListener() {} };
  const { openCheckout } = await import("../src/lib/checkout.ts");
  const order = { order_id: "sl_1", key_id: "", amount: 69900, currency: "INR", email: null, name: "StratLab", description: "", provider: "cashfree", session: "s1", mode: "sandbox" };
  const run = async (answer) => {
    const said = [];
    globalThis.window = { Cashfree: (o) => ({ checkout: async (c) => { said.push(o.mode, c.paymentSessionId, c.redirectTarget); return answer; } }) };
    await openCheckout(order, "Basic", { onPaid: (r) => { said.push("paid", r.razorpay_order_id, r.razorpay_payment_id); }, onClosed: () => said.push("closed"), onFailed: () => said.push("failed") });
    return said;
  };
  assert.deepEqual(await run({ paymentDetails: { paymentMessage: "done" } }), ["sandbox", "s1", "_modal", "paid", "sl_1", ""]);
  assert.deepEqual(await run({ error: { message: "closed" } }), ["sandbox", "s1", "_modal", "closed"]);
  assert.deepEqual(await run({ redirect: true }), ["sandbox", "s1", "_modal"]);
  delete globalThis.window;
});

test("one payment is never said to renew, and a subscription still is", async () => {
  const { finePrint } = await import("../src/lib/offerCore.ts");
  const x = { currency: "INR", inRupees: false, inRupeesYear: false }, o = { payments: true, yearly: true, promo_until: null };
  assert.match(finePrint({ ...o, provider: "cashfree" }, x).join(" "), /Nothing renews by itself/);
  assert.match(finePrint(o, x).join(" "), /renew each month or year until you cancel/);
  const { planRun, planRow } = await import("../src/lib/account.ts");
  const me = { paid_plan: "basic", plan: "basic", billing: { plan_status: "active", renews_or_ends: "2027-02-01T00:00:00Z", cancel_at_period_end: true, one_payment: true } };
  assert.equal(planRun(me), "once");
  assert.equal(planRow(me, "once")?.[0], "Ends on");
  assert.equal(planRun({ ...me, billing: { ...me.billing, one_payment: false } }), "cancelled");
});

test("the page's rules let Cashfree's window in, on both hosts", () => {
  for (const f of ["vercel.json", "Caddyfile"]) for (const w of ["script-src 'self' https://sdk.cashfree.com", "frame-src https://*.cashfree.com", "form-action 'self' https://*.cashfree.com"]) assert.ok(read(f).includes(w), `${f}: ${w}`);
});
