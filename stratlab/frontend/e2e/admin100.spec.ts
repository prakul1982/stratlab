import { expect, test, type Page } from "@playwright/test";
import { openRow, rowCount } from "./calm-kit";

// Lane admin100 (owner, 27 Nov: "errors in Admin", twice): Overview's Needs your attention holds only what the owner fixes by hand
// (Release 93), what StratLab handles itself is listed apart under "nothing for you to do", every outside source has a row with its last
// good answer and last failure, and a job switched off on purpose is not a Check.
const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };

async function open(page: Page, path: string, ready: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  const ask = page.getByText("What brings you here?");
  await ask.waitFor({ timeout: 4000 }).then(() => page.getByRole("button", { name: /All of it/ }).first().click()).catch(() => undefined);
  await expect(page.getByText(ready, { exact: false }).filter({ visible: true }).first()).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(300);
  return errors;
}

test("admin100 Home: only the owner's fixes need attention; the rest is apart; every source has its row", async ({ page }) => {
  const errors = await open(page, "/admin", "Everything in Admin");
  const card = page.getByRole("region", { name: "Needs your attention" });
  // the feeds still waiting are listed apart, never as an item that needs the owner
  const todo = (await card.getByRole("listitem").allInnerTexts()).join("\n");
  expect(todo).not.toMatch(/data feeds? on Check|server errors? since the last restart|Live price feed:/);
  const apart = page.getByTestId("self-fixing");
  await openRow(page, "handled");
  await expect(apart).toHaveAccessibleName("Being handled without you");
  await expect(apart).toContainText("Nothing for you to do");
  await expect(rowCount(page, "handled")).toHaveText(/^\d+$/);
  await expect(apart.getByRole("list", { name: "Handled by StratLab" })).toContainText(/data feeds? on Check/);
  // the menu's count is the owner's items only
  const items = await card.getByRole("listitem").count();
  // Data sources: every known source by name, with a summary of words
  await expect(page.getByTestId("sources-summary")).toHaveText(/\d/);
  await page.goto("/admin/data/sources");
  await expect(page.getByRole("navigation", { name: "Admin pages" }).getByRole("link", { name: /^Home/ })).toHaveText(items ? `Home${items}` : "Home", { timeout: 30_000 });      // counted in the menu on every other page
  await expect(page.getByRole("heading", { level: 2, name: "Sources", exact: true })).toBeVisible({ timeout: 30_000 }); // (30 Dec 2026, the overhaul: the page is a part of a joined page, so its name is the second heading)
  const sources = page.locator("main");
  for (const name of ["Zerodha (broker data)", "Exchange file archive (NSE)", "Exchange announcements (NSE)", "BSE", "The SEC (EDGAR)", "Email service", "Razorpay"]) {
    await expect(sources.getByText(name, { exact: true })).toBeVisible();
  }
  // nothing pushes the page sideways (phone)
  const sw = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(sw).toBeLessThanOrEqual(1);
  expect(errors).toEqual([]);
});

test("admin100 Jobs: a job switched off on purpose is OK, not a Check", async ({ page }) => {
  const errors = await open(page, "/admin/data/jobs?open=all-jobs", "All jobs");
  const table = page.getByRole("table", { name: "Background jobs" });
  const row = table.getByRole("row").filter({ hasText: "Customer and supplier map" });
  if (await table.count()) {
    await expect(row).toContainText("OK");
    await expect(row).not.toContainText("Check");
  } else {
    // a phone stacks the rows as cards
    const cardRow = page.locator("tr, [role='row'], li, .k-card-row").filter({ hasText: "Customer and supplier map" }).first();
    await expect(cardRow).not.toContainText("Check");
  }
  expect(errors).toEqual([]);
});
