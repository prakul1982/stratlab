import { expect, test, type Page } from "@playwright/test";
import { API, open, sane, session, sessionAs, touchable } from "./pages-kit";

// Pause new payments (owner, 29 Dec 2026): while the switch is on every pay button is the one quiet "Payments paused" button, which opens the one
// notice; the prices stay; nothing asks the server for an order. Off: every button as before. The fake world has payments off, so /me and
// /pricing say they are on (as price102.spec.ts does); the server's own refusal is tested in backend tests/test_pay_pause.py.
const WORDS = "Payments are paused for a short while as we update our payment system. Your account and all free features work as usual.";
const who = (n: number, phone: boolean) => { const i = n * 2 + (phone ? 1 : 0); return sessionAs(`paypause-${i}`, `u-paypause-${i}`, `paypause${i}@example.com`); };

test.describe.configure({ timeout: 150_000 });
test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });

/** Payments on, and paused as `state` says now; returns the orders the page asked for. */
async function selling(page: Page, state: { paused: boolean; out?: number }) {
  const orders: string[] = [];
  for (const path of ["/me", "/pricing"]) {
    await page.route(`${API}${path}`, async (r) => {
      state.out = (state.out ?? 0) + 1;
      const paused = state.paused, res = await r.fetch(), j = await res.json();   // as a server does: the answer is the switch as it stood when it was asked, however late it comes
      await r.fulfill({ response: res, json: { ...j, ...(path === "/me" ? { billing_enabled: true, yearly_enabled: true }
        : { tax_pass: { price: 499, currency: "INR", until: "2027-10-31", features: ["tax_tools"] }, deck_pass: { price: 99, currency: "INR", days: 30 }, invoice: { gst: true } }),
        offer: { ...(j.offer ?? {}), mode: "paid", payments: true, yearly: true, founding: null, paused } } }).finally(() => { state.out! -= 1; });
    });
  }
  // the server's answer to any order: refused while paused; else a stand-in failure, so no payment window is needed here
  await page.route(/\/billing\/(subscribe|tax-pass\/order|deck-pass\/order)$/, async (r) => {
    orders.push(new URL(r.request().url()).pathname);
    await r.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ detail: state.paused ? { code: "payments_paused", message: WORDS } : { code: "e2e", message: "Asked for an order." } }) });
  });
  return orders;
}

/** Every paused button on the page opens the same notice, and closing it leaves the page as it was. */
async function opensTheNotice(page: Page, n: number, inside = page.locator("body")) {
  const buttons = inside.getByRole("button", { name: "Payments paused", exact: true });
  await expect(buttons).toHaveCount(n, { timeout: 30_000 });
  for (let i = 0; i < n; i++) {
    await buttons.nth(i).click();
    const box = page.getByRole("dialog", { name: "Payments paused" });
    await expect(box).toContainText(WORDS);
    await box.getByRole("button", { name: "OK" }).click();
    await expect(box).toHaveCount(0);
  }
}

test("Plans, signed in: paused keeps the prices and starts nothing; on again, every button buys", async ({ page }, info) => {
  const phone = info.project.name === "phone", state: { paused: boolean; out?: number } = { paused: true };
  const orders = await selling(page, state);
  const errors = await open(page, "/plans", "Compare the plans", who(0, phone));
  await expect(page.getByTestId("payments-paused")).toHaveText(WORDS);
  await page.getByRole("radio", { name: "Monthly" }).first().click();
  await expect(page.getByTestId("plan-card-basic").locator(".k-plan-price")).toContainText("₹699");
  await expect(page.getByTestId("plan-card-pro").locator(".k-plan-price")).toContainText("₹1,999");
  await expect(page.getByTestId("tax-pass-card")).toContainText("₹499 once");
  await expect(page.getByRole("button", { name: /Upgrade to|Get the tax pass/ })).toHaveCount(0);
  await opensTheNotice(page, 3);
  await sane(page, errors);
  if (phone) await touchable(page);
  expect(orders).toEqual([]);
  // the owner turns payments on: a page left open gets its buttons back as soon as the notice is opened again
  await expect.poll(() => state.out).toBe(0);       // the last notice's own ask is answered first: the next one would share its answer
  state.paused = false;
  await page.getByRole("button", { name: "Payments paused" }).first().click();
  await page.getByRole("dialog", { name: "Payments paused" }).getByRole("button", { name: "OK" }).click();
  await expect(page.getByTestId("payments-paused")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Payments paused" })).toHaveCount(0);
  await page.getByRole("button", { name: "Upgrade to Basic" }).click();
  await page.getByRole("button", { name: /Continue to payment/ }).click();
  await expect(page.getByText("Asked for an order.")).toBeVisible();
  await page.getByTestId("tax-pass-buy").click();
  await expect.poll(() => orders).toEqual(["/billing/subscribe", "/billing/tax-pass/order"]);
});

test("an answer asked for before the pause that lands after a newer one does not put the pay buttons back", async ({ page }, info) => {
  const state = { paused: false }, hold: { late: Promise<void> | null } = { late: null };
  await selling(page, state);
  // the account's own answer of before, held back while `hold.late` says so
  await page.route(`${API}/me`, async (r) => { const late = hold.late; if (!late) return r.fallback(); hold.late = null; const res = await r.fetch(), j = await res.json(); await late;
    await r.fulfill({ response: res, headers: { ...res.headers(), "x-late": "1" }, json: { ...j, billing_enabled: true, yearly_enabled: true, offer: { ...(j.offer ?? {}), mode: "paid", payments: true, yearly: true, founding: null, paused: false } } }).catch(() => undefined); });
  await open(page, "/plans", "Compare the plans", who(7, info.project.name === "phone"));
  const box = page.getByRole("dialog", { name: "Payments paused" }), notice = page.getByTestId("payments-paused");
  let land = () => {};
  hold.late = new Promise<void>((ok) => { land = ok; });
  const old = page.waitForResponse((x) => x.url() === `${API}/me` && x.headers()["x-late"] === "1");
  await page.evaluate(() => window.dispatchEvent(new Event("stratlab:payments-paused")));      // the notice asks for the account again
  await box.getByRole("button", { name: "OK" }).click();
  await expect.poll(() => hold.late).toBeNull();
  state.paused = true;
  const newer = page.waitForResponse((x) => x.url() === `${API}/me` && x.headers()["x-late"] !== "1");
  await page.getByRole("button", { name: "Upgrade to Basic" }).click();
  await page.getByRole("button", { name: /Continue to payment/ }).click();                       // refused by the server: the account is asked for once more
  await newer;
  await expect(notice).toBeVisible();
  land();
  await old;
  await page.waitForTimeout(700);
  await expect(notice).toBeVisible();
  await expect(page.getByRole("button", { name: "Upgrade to Basic" })).toHaveCount(0);
});

test("a page open since before the pause: the server refuses, the notice opens and the buttons change", async ({ page }, info) => {
  const state = { paused: false }, orders = await selling(page, state);
  await open(page, "/plans", "Compare the plans", who(1, info.project.name === "phone"));
  await expect(page.getByTestId("payments-paused")).toHaveCount(0);
  state.paused = true;
  await page.getByRole("button", { name: "Upgrade to Pro" }).click();
  await page.getByRole("button", { name: /Continue to payment/ }).click();
  await expect(page.getByRole("dialog", { name: "Payments paused" })).toContainText(WORDS);
  expect(orders).toEqual(["/billing/subscribe"]);
  await page.getByRole("dialog").getByRole("button", { name: "OK" }).click();
  await expect(page.getByRole("button", { name: /Upgrade to/ })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Payments paused" })).toHaveCount(3);
  expect(await page.evaluate(() => !!(window as unknown as { Razorpay?: unknown }).Razorpay)).toBe(false);
});

test("the tax tools, one company's deck, Account and a lock's words", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const orders = await selling(page, { paused: true });
  const errors = await open(page, "/money/tax-tools", "Tax tools", who(2, phone));
  const card = page.getByTestId("tax-pass-card");
  await expect(card).toContainText("₹499 once", { timeout: 30_000 });
  await expect(card).toContainText(WORDS);
  await opensTheNotice(page, 1, card);
  // a lock keeps its price and says the pause after it; its way to Plans stays
  const lock = page.locator(".plan-note, .page-lock").filter({ hasText: "₹699" }).or(page.locator(".plan-note, .page-lock").filter({ hasText: "₹1,999" })).first();
  await expect(lock).toContainText("Payments are paused for now.", { timeout: 30_000 });
  await sane(page, errors);
  await page.goto("/account");
  await expect(page.locator("#plan").getByTestId("payments-paused")).toHaveText(WORDS, { timeout: 30_000 });
  await page.goto("/research/IN/TATASTEEL?view=analysis");
  await page.getByTestId("deck-pass-open").click({ timeout: 45_000 });
  const deck = page.getByRole("dialog", { name: /slide deck$/ });
  await expect(deck.getByTestId("deck-pass-price")).toContainText("₹99 once");
  await expect(deck).toContainText(WORDS);
  await expect(deck.getByTestId("deck-pass-buy")).toHaveCount(0);
  await deck.getByRole("button", { name: "Payments paused" }).click();
  await page.getByRole("dialog", { name: "Payments paused" }).getByRole("button", { name: "OK" }).click();
  await expect(deck).toBeVisible();
  expect(orders).toEqual([]);
});

for (const paused of [true, false]) test(`a visitor's Plans, payments ${paused ? "paused" : "on"}`, async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await selling(page, { paused });
  await page.goto("/plans");
  const cards = page.locator(".lp-prices > .lp-price");
  await expect(cards.nth(1)).toContainText("₹699", { timeout: 30_000 });
  await expect(cards.nth(2)).toContainText("₹1,999");
  await expect(page.getByTestId("one-time-prices")).toContainText("Tax pass: ₹499 once");
  await expect(cards.nth(0).getByRole("button", { name: "Continue with Google", exact: true })).toBeEnabled();      // Free signs up as always
  if (paused) {
    await expect(page.getByTestId("payments-paused")).toHaveText(WORDS);
    await expect(page.getByRole("button", { name: /to get (Basic|Pro)/ })).toHaveCount(0);
    await expect(page.getByTestId("one-time-prices")).not.toContainText("Sign in to buy");
    await opensTheNotice(page, 2);
  } else {
    await expect(page.getByTestId("payments-paused")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Continue with Google to get Pro" })).toBeEnabled();
    await expect(page.getByTestId("one-time-prices")).toContainText("Sign in to buy");
  }
  await sane(page, errors);
});

/** Admin's switch for this page only. The test server is one for every spec at once: turned on there, a deck or a plan another spec buys at the same
 *  moment is refused, as it should be. The server's own part (who may turn it, who and when, the refusals) is in backend tests/test_pay_pause.py. */
async function switchHere(page: Page, forced = false) {
  type Line = { on: boolean; by: string; at: string };
  const log: Line[] = [], on = () => forced || !!log[0]?.on;
  await page.route(`${API}/admin/payments-pause`, async (r) => {
    if (r.request().method() === "PUT") log.unshift({ on: (r.request().postDataJSON() as { on: boolean }).on, by: "owner@example.com", at: "2026-10-28T05:20:00+00:00" });
    await r.fulfill({ json: { paused: on(), forced, on: !!log[0]?.on, by: log[0]?.by ?? null, at: log[0]?.at ?? null, log, words: WORDS } });
  });
  await page.route((u) => u.pathname === "/admin/overview" && u.origin === API, async (r) => {
    const res = await r.fetch(), j = await res.json();
    await r.fulfill({ response: res, json: { ...j, server: { ...j.server, payments_paused: on() } } });
  });
}

test("Admin's switch: the state, who and when, and Home says it while it is on", async ({ page }) => {
  await switchHere(page);
  const errors = await open(page, "/admin/money/payments", "New payments", session);
  const card = page.getByTestId("payments-pause");
  await expect(card.getByTestId("payments-pause-line")).toHaveText("New payments are accepted.");
  await card.getByRole("button", { name: "Pause new payments" }).click();
  await expect(page.getByRole("dialog")).toContainText(WORDS);
  await page.getByRole("dialog").getByRole("button", { name: "Pause payments" }).click();
  await expect(card.getByTestId("payments-pause-line")).toContainText("Nobody can start a new payment.");
  await expect(card.getByTestId("payments-pause-who")).toHaveText("Paused 28 Oct 2026, 10:50 IST, by owner@example.com");
  await page.goto("/admin");
  await expect(page.getByRole("region", { name: "Needs your attention" })).toContainText("New payments are paused", { timeout: 30_000 });
  await page.goto("/admin/money/payments");
  await card.getByRole("button", { name: "Accept payments again" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Accept payments" }).click();
  await expect(card.getByTestId("payments-pause-line")).toHaveText("New payments are accepted.");
  await expect(card).toContainText("Earlier changes");
  await sane(page, errors);
});

test("Admin's switch while the server's own setting holds the pause: said, with no button that can't work", async ({ page }) => {
  await switchHere(page, true);
  const errors = await open(page, "/admin/money/payments", "New payments", session);
  const card = page.getByTestId("payments-pause");
  await expect(card).toContainText("Paused by the server's own setting");
  await expect(card.getByRole("button", { name: /Pause new|Accept/ })).toHaveCount(0);
  await sane(page, errors);
});
