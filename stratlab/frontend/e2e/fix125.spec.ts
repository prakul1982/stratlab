import { expect, test, type Page } from "@playwright/test";

// fix125: Admin → Library lists the companies whose stored description names another company (acc123's check) on a button press.
const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };

async function open(page: Page, path: string, ready: string) {
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  const ask = page.getByText("What brings you here?");
  await ask.waitFor({ timeout: 4000 }).then(() => page.getByRole("button", { name: /All of it/ }).first().click()).catch(() => undefined);
  await expect(page.getByText(ready, { exact: false }).filter({ visible: true }).first()).toBeVisible({ timeout: 30_000 });
}

test("Admin → Wrong descriptions: Check now lists the descriptions that name another company", async ({ page }) => {
  await page.route((u) => u.pathname === "/admin/stored/description-strangers", (r) => r.fulfill({ json: { n: 1, rows: [
    { region: "IN", symbol: "JWL", name: "Jupiter Wagons Limited", names: "Commercial Engineers & Body Builders Company Ltd", opening: "Commercial Engineers & Body Builders Company Ltd (CEBBCO) makes load bodies." }] } }));
  await open(page, "/admin/decks/strangers", "Wrong descriptions");
  await expect(page.getByText("Not checked yet in this visit.")).toBeVisible();
  await page.getByTestId("check-strangers").click();
  const table = page.getByRole("table", { name: "Companies whose stored description names another company" });
  await expect(table).toContainText("Jupiter Wagons Limited");
  await expect(table).toContainText("Commercial Engineers & Body Builders Company Ltd");
  await expect(page.getByTestId("check-strangers")).toHaveText("Check again");
});
