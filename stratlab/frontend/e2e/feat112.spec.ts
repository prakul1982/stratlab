import { expect, test } from "@playwright/test";

// feat112 on the fake world: inside the Android app (start address /?source=android-app, kept for the session) nothing is sold: the Plans
// page has no price and no buy button, and says where the plan is managed. On the website the plan cards are there as before.
const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };

test.beforeEach(async ({ context }) => {
  await context.addInitScript((s) => { try { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); } catch { /* storage off */ } }, session);
});

test("the Android app: the Plans page says to manage the plan on the website, with no buy button, and it holds after leaving the start page", async ({ page }) => {
  await page.goto("/?source=android-app");
  await expect(page.locator("html")).toHaveAttribute("data-app", "android");
  await page.goto("/plans");                       // a page that drops the query: the session still knows
  await expect(page.getByTestId("plans-android")).toContainText("Manage your plan on stratlab.studio");
  await expect(page.getByRole("button", { name: /upgrade|subscribe|switch to|tell me when/i })).toHaveCount(0);
  await expect(page.locator(".k-plans")).toHaveCount(0);
});

test("the website: the plan cards are drawn as before", async ({ page }) => {
  await page.goto("/plans");
  await expect(page.getByTestId("plans-android")).toHaveCount(0);
  await expect(page.locator(".k-plans")).toBeVisible();
});
