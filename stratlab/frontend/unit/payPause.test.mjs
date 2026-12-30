// Pause new payments (owner, 29 Dec 2026): paused is a state of its own beside "payments off": prices stay, every pay button is the one shared
// quiet button, one wording. The server's side: backend tests/test_pay_pause.py. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
import { readdirSync, readFileSync } from "node:fs";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
globalThis.window ??= new EventTarget();
if (!globalThis.window.dispatchEvent) { const t = new EventTarget(); for (const k of ["addEventListener", "removeEventListener", "dispatchEvent"]) globalThis.window[k] = t[k].bind(t); }
const P = await import("../src/lib/payPause.ts");
const { canBuy, landingAction, pricingIntro } = await import("../src/lib/offerCore.ts");
const { attention, services } = await import("../src/pages/admin/attention.ts");
const src = new URL("../src/", import.meta.url);
const read = (f) => readFileSync(new URL(f, src), "utf8");
const files = readdirSync(src, { recursive: true }).filter((f) => /\.tsx?$/.test(f));
const ON = { mode: "paid", payments: true, yearly: true, promo_until: null, free_now: {}, free_trial_days: 7, paused: true };

test("the words are the owner's, in one file only", () => {
  assert.equal(P.PAUSED_WORDS, "Payments are paused for a short while as we update our payment system. Your account and all free features work as usual.");
  const said = files.filter((f) => /payments (?:are |is )?paused|paused payments/i.test(read(f).replace(/\/\*[\s\S]*?\*\/|\{\/\*[\s\S]*?\*\/\}|(^|\s)\/\/.*$/gm, "")) && !f.startsWith("pages/admin/"));
  assert.deepEqual(said, ["lib/payPause.ts"]);
});

test("the account's answer is the one kept; a visitor's is the public prices'", () => {
  P.pausedByPricing({ paused: true });
  assert.equal(P.pausedNow(), true);
  P.pausedByAccount({ paused: false });
  assert.equal(P.pausedNow(), false);
  P.pausedByPricing({ paused: true });          // an older kept copy of the prices doesn't undo the account's
  assert.equal(P.pausedNow(), false);
  P.pausedByAccount(null);                      // signed out
  P.pausedByPricing({ paused: true });
  assert.equal(P.pausedNow(), true);
  P.pausedByPricing({});                        // an older server says nothing: payments as before
  assert.equal(P.pausedNow(), false);
});

test("a refused order opens the notice and changes the buttons; any other error is the caller's", () => {
  let opened = 0;
  const off = P.onPausedOpened(() => { opened += 1; });
  assert.equal(P.refusedAsPaused({ code: "payments_off" }), false);
  assert.equal(P.refusedAsPaused(null), false);
  assert.equal(opened, 0);
  assert.equal(P.refusedAsPaused({ code: "payments_paused", status: 503 }), true);
  assert.equal(opened, 1);
  assert.equal(P.pausedNow(), true);
  assert.equal(P.withPause("Basic is ₹699 a month."), "Basic is ₹699 a month. Payments are paused for now.");
  assert.equal(P.withPause(null), null);
  P.pausedByAccount({ paused: false });
  assert.equal(P.withPause("Basic is ₹699 a month."), "Basic is ₹699 a month.");
  off();
});

test("paused keeps the prices: a plan is still on sale in the page's eyes, its button is the shared one", () => {
  assert.equal(canBuy(ON), true);
  for (const p of ["basic", "pro"]) assert.deepEqual(landingAction(ON, p), { paused: true });
  assert.deepEqual(landingAction(ON, "free"), { label: "Continue with Google", buy: false });
  assert.equal("buy" in landingAction({ ...ON, paused: false }, "pro"), true);
  assert.deepEqual(landingAction({ ...ON, payments: false }, "pro"), { note: "Opens soon" });
  const promo = { ...ON, mode: "promo", promo_until: "2027-01-10T18:29:00+00:00" };
  assert.doesNotMatch(pricingIntro(promo, {}, "landing").lede, /on sale/);
  assert.match(pricingIntro({ ...promo, paused: false }, {}, "landing").lede, /on sale now/);
});

test("every file that starts a payment knows the pause", () => {
  const starts = files.filter((f) => /"\/billing\/[\w/-]*(?:subscribe|order)"|new window\.Razorpay|openCheckout\(/.test(read(f)) && f !== "lib/checkout.ts" && f !== "lib/api.ts");
  assert.deepEqual(starts.sort(), ["components/DeckPass.tsx", "components/TaxPass.tsx", "pages/PlansPage.tsx"]);
  for (const f of starts) { assert.match(read(f), /usePaused\(\)/, f); assert.match(read(f), /<PayPausedButton/, f); }
  // and the notice's box is drawn once in each half of the site
  for (const f of ["main.tsx", "visitor/visitorMain.tsx"]) assert.equal(read(f).match(/<PaymentsPausedHost/g)?.length, 1, f);
});

test("Admin Home says it for as long as it is on", () => {
  const sv = { billing_enabled: true, billing_hook: { mode: "live", last_at: "2026-12-29T10:00:00+05:30" }, ai: [], live_sessions: 0, feed_connected: false, auto_login: { at: null, ok: null, message: "" } };
  const ov = (paused) => ({ server: { ...sv, payments_paused: paused }, stats: {} });
  const item = (o) => attention(o, null, null).filter((x) => /payments are paused/i.test(x.text));
  assert.equal(item(ov(true)).length, 1);
  assert.equal(item(ov(true))[0].to, "/admin/money/payments");
  assert.equal(item(ov(false)).length, 0);
  assert.match(services(ov(true)).find((x) => x.key === "pay").detail, /^New payments paused/);
  assert.doesNotMatch(services(ov(false)).find((x) => x.key === "pay").detail, /paused/i);
});

test("the plans' structured data doesn't claim a paid plan is in stock: it is built ahead and can't know the switch", async () => {
  const { plansJsonLd } = await import("../scripts/seoPages.mjs");
  const text = plansJsonLd();
  assert.equal(text.match(/InStock/g)?.length, 1);
  assert.match(text, /"price":\s*"4999"/);
});
