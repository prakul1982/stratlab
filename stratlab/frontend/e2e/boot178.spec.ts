import { expect, test, type Page } from "@playwright/test";

// boot178 (11 Dec, live): an ad blocker or Brave stopped the error reporter's own file (/assets/sentry-<hash>.js) and every page ended on
// "Couldn't load StratLab". The error reporter is optional: with its files stopped the page draws; with the app's own entry stopped the
// Reload card still comes.
const MONITOR = /\/assets\/monitor[\w-]*\.js(\?|$)/;

async function open(page: Page, path: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" || host === "demo.supabase.co" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.goto(path);
  return errors;
}

test("boot178: with the error reporter's file blocked, the tax landing draws its calculator and never says it couldn't load", async ({ page }) => {
  const blocked: string[] = [];
  await page.route(MONITOR, (r) => { blocked.push(r.request().url()); return r.abort("blockedbyclient"); });
  const errors = await open(page, "/tax/advance-tax");
  await expect(page.getByTestId("tax-quick")).toBeVisible({ timeout: 30_000 });
  await page.getByTestId("tax-quick").fill("200000");
  await expect(page.getByTestId("tax-instant")).toContainText("No advance tax due", { timeout: 15_000 });
  expect(blocked.length, "the error reporter's file was asked for (and stopped)").toBeGreaterThan(0);
  await page.waitForTimeout(1500);                                        // past boot.js's refetch and reload, were it to take them
  await expect(page.getByText("Couldn't load StratLab")).toHaveCount(0);
  expect(await page.evaluate(() => [...document.querySelectorAll("script[src], link[href]")].some((e) => /sentry/i.test((e as HTMLScriptElement).src || (e as HTMLLinkElement).href)))).toBe(false);
  expect(errors).toEqual([]);
});

test("boot178: no file the landing asks for has 'sentry' in its address", async ({ page }) => {
  const urls: string[] = [];
  page.on("request", (r) => urls.push(r.url()));
  await open(page, "/tax/advance-tax");
  await expect(page.getByTestId("tax-quick")).toBeVisible({ timeout: 30_000 });
  await page.waitForLoadState("networkidle");
  expect(urls.filter((u) => /^http:\/\/(127\.0\.0\.1|localhost)/.test(u) && /sentry/i.test(u))).toEqual([]);
  expect(urls.some((u) => MONITOR.test(u)), "the reporter's file, under its new name").toBe(true);
});

test("boot178: with the app's own entry file blocked, the page still ends on the Reload card", async ({ page }) => {
  await page.route(/\/assets\/index-[^/]+\.js(\?|$)/, (r) => r.abort("failed"));
  await open(page, "/tax/advance-tax");
  const card = page.getByRole("alert").filter({ hasText: "Couldn't load StratLab." });
  await expect(card).toBeVisible({ timeout: 45_000 });                    // after boot.js's one automatic reload
  await expect(card.getByRole("button", { name: "Reload" })).toBeVisible();
  await expect(page.getByTestId("tax-quick")).toHaveCount(0);
});
