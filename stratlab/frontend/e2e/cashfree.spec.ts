import { expect, test, type Page } from "@playwright/test";
import { API, sane, sessionAs } from "./pages-kit";

// Release 266: payments through Cashfree. Its own window is a stand-in here (sdk.cashfree.com is never asked); what the server does with an order is
// tested in backend tests/test_cashfree266.py.
test.describe.configure({ timeout: 120_000 });
test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });

async function selling(page: Page, state: { paid: boolean; window: "paid" | "closed"; pending?: string }) {
  const asked: { path: string; body: Record<string, unknown> }[] = [];
  const end = "2026-11-28T06:00:00+00:00";
  for (const path of ["/me", "/pricing"]) await page.route(`${API}${path}`, async (r) => {
    const res = await r.fetch(), j = await res.json();
    await r.fulfill({ response: res, json: { ...j, ...(path === "/me" ? { billing_enabled: true, yearly_enabled: true,
      billing: { ...(j.billing ?? {}), pending_order: state.paid ? null : state.pending ?? null }, ...(state.paid ? { plan: "basic", paid_plan: "basic",
        billing: { plan_status: "active", renews_or_ends: end, cancel_at_period_end: true, given_by_owner: false, one_payment: true, pay_again: true, pending_order: null } } : {}) }
      : { tax_pass: { price: 499, currency: "INR", until: "2027-10-31", features: ["tax_tools"] } }),
      offer: { ...(j.offer ?? {}), mode: "paid", payments: true, yearly: true, founding: null, paused: false, provider: "cashfree" } } });
  });
  await page.route(/\/billing\/(subscribe|order\/settle|checkout-event)$/, async (r) => {
    const path = new URL(r.request().url()).pathname;
    asked.push({ path, body: r.request().postDataJSON() });
    if (path.endsWith("settle")) state.paid = state.window === "paid";
    await r.fulfill({ json: path.endsWith("subscribe") ? { provider: "cashfree", mode: "sandbox", session: "session_1", order_id: "sl_1", key_id: "", amount: 69900, currency: "INR", email: null,
      name: "StratLab", description: "Basic, one month" } : { paid: state.paid } });
  });
  await page.route("https://sdk.cashfree.com/**", (r) => r.fulfill({ contentType: "text/javascript",
    body: `window.Cashfree = () => ({ checkout: async () => (${state.window === "paid" ? "{ paymentDetails: { paymentMessage: 'done' } }" : "{ error: { message: 'closed' } }"}) });` }));
  return asked;
}
async function visit(page: Page, path: string, n: number) {
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.onboarding.v1", "done"); localStorage.setItem("stratlab.tour.v1", "1"); localStorage.setItem("stratlab.currency", "INR"); },
    sessionAs(`paypause-${n}`, `u-paypause-${n}`, `paypause${n}@example.com`));
  await page.goto(path);
}

test("a plan is bought with one payment: the number first, then the window, then the plan is on and says it ends by itself", async ({ page }, info) => {
  const state = { paid: false, window: "paid" as const }, asked = await selling(page, state);
  await visit(page, "/plans", info.project.name === "phone" ? 11 : 10);
  await page.getByTestId("plan-card-basic").getByRole("button", { name: "Upgrade to Basic" }).click({ timeout: 30_000 });
  const box = page.getByRole("dialog", { name: "Subscribe to Basic?" });
  await expect(box.getByTestId("plan-confirm")).toContainText("It is one payment: nothing renews, and the plan ends by itself on its date.");
  await expect(box).not.toContainText("renews automatically");
  await box.getByRole("button", { name: /Continue to payment/ }).click();
  await expect(box.getByRole("alert")).toContainText("Enter your mobile number");
  expect(asked).toEqual([]);
  await box.getByTestId("pay-phone").fill("98765 43210");
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}/pay-${info.project.name}.png` });
  await box.getByRole("button", { name: /Continue to payment/ }).click();
  await expect(page.getByText("You're on Basic now.")).toBeVisible();
  expect(asked[0]).toMatchObject({ path: "/billing/subscribe", body: { plan: "basic", phone: "9876543210" } });
  expect(asked[1]).toEqual({ path: "/billing/order/settle", body: { order_id: "sl_1" } });
  await expect(page.getByTestId("plan-again")).toBeVisible();
  await page.goto("/account");
  await expect(page.getByText("Nothing renews: it was one payment")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("link", { name: "Add more time" })).toBeVisible();
  await expect(page.getByRole("button", { name: /Cancel subscription/ })).toHaveCount(0);
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}/acc-${info.project.name}.png` });
  await sane(page, []);
});

test("the window shut without paying leaves everything as it was, and an order paid elsewhere is turned on when the page opens", async ({ page }, info) => {
  const asked = await selling(page, { paid: false, window: "closed" });
  await visit(page, "/plans", info.project.name === "phone" ? 13 : 12);
  await page.getByTestId("plan-card-basic").getByRole("button", { name: "Upgrade to Basic" }).click({ timeout: 30_000 });
  const box = page.getByRole("dialog", { name: "Subscribe to Basic?" });
  await box.getByTestId("pay-phone").fill("9876543210");
  await box.getByRole("button", { name: /Continue to payment/ }).click();
  await expect.poll(() => asked.map((a) => a.path)).toEqual(["/billing/subscribe", "/billing/checkout-event"]);
  await expect(page.getByTestId("plan-card-basic").getByRole("button", { name: "Upgrade to Basic" })).toBeEnabled();
  await page.unrouteAll({ behavior: "ignoreErrors" });
  const again = await selling(page, { paid: false, window: "paid", pending: "sl_2" });
  await page.goto("/account");
  await expect(page.getByText("Your payment went through. What you bought is on.")).toBeVisible({ timeout: 30_000 });
  expect(again[0]).toEqual({ path: "/billing/order/settle", body: { order_id: "sl_2" } });
});
