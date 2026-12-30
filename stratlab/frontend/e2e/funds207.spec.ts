import { expect, test, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { openRow } from "./calm-kit";

// feat207mf: mutual funds one fund at a time. The fake world reads trimmed real copies of December 2026's AMFI fund performance table,
// NAV file and scheme list, and DSP, Tata and PPFAS's October and November portfolios (backend/tests/fake_mf207.py).
// Release 241 (the owner, 26 Dec: "tables … just make them default, wherein they are just not shown"): one fund's tables are under its picture, so these
// tests open the row first; every figure they looked for is still looked for. The picture itself: one-fund241.spec.ts.
// Users load-207 (Free: 207 % 3 = 0), load-208 (Basic) and load-209 (Pro); a phone run uses load-210/211/212 the same way.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const base = { token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r" };
const SHOTS = process.env.FUNDS_SHOTS;            // a folder: the finished pages are photographed there too
const ADVICE = /\b(buy|sell|top pick|best fund|recommend(ed)?|outperformer)\b/i;

async function signIn(page: Page, n: number) {
  await page.request.put(`${API}/me/prefs`, { headers: { Authorization: `Bearer load-${n}` }, data: { level: "some", focus: "both" } });
  const session = { ...base, access_token: `load-${n}`, user: { id: `u-load-${n}`, aud: "authenticated", email: `load${n}@example.com`, role: "authenticated", app_metadata: {}, user_metadata: {} } };
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
}
const who = (plan: "free" | "basic" | "pro", phone: boolean) => ({ free: 207, basic: 208, pro: 209 })[plan] + (phone ? 3 : 0);

async function noSideways(page: Page) {
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(wide, "the page scrolls sideways").toBeLessThanOrEqual(1);
}

async function shot(page: Page, name: string, phone: boolean) {
  if (!SHOTS) return;
  mkdirSync(SHOTS, { recursive: true });
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    await page.waitForTimeout(300);
    await page.screenshot({ path: `${SHOTS}/${name}-${phone ? "390" : "1440"}-${scheme}.png`, fullPage: true });
  }
  await page.emulateMedia({ colorScheme: "light" });
}

test("the funds list: a category's funds, largest first, by name, each opening its page", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  await signIn(page, who("free", phone));
  await page.goto("/invest/funds");
  // (changed on purpose, Release 241, the calm rule: the title counts the funds that beat their index, and the list is always open under the picture)
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/flexi cap funds? (beat|has)|^No flexi cap/, { timeout: 30_000 });
  const table = page.getByRole("table", { name: "Mutual funds" });
  await expect(table).toContainText("Parag Parikh Flexi Cap Fund", { timeout: 30_000 });
  await expect(table.locator("[data-fund]")).toHaveCount(5);                     // the 5 Flexi Cap funds in the trimmed table
  await expect(table.locator("[data-fund]").first()).toHaveAttribute("data-fund", "parag-parikh-flexi-cap-fund");   // the largest first
  await noSideways(page);
  await shot(page, "funds-list", phone);
  await page.getByLabel("Category", { exact: true }).selectOption("Small Cap");
  await expect(table.locator("[data-fund]")).toHaveCount(4);
  // rel219 (the owner, 24 Dec: "all category not working"): every category at once, and it holds when the page is opened again
  await page.getByLabel("Category", { exact: true }).selectOption({ label: "All categories" });
  await expect(page.getByTestId("behind-funds").getByText("Every fund, largest first")).toBeVisible();
  await expect.poll(() => table.locator("[data-fund]").count()).toBeGreaterThan(5);
  await page.reload();
  await expect(page.getByLabel("Category", { exact: true }).locator("option:checked")).toHaveText("All categories");
  await expect.poll(() => table.locator("[data-fund]").count()).toBeGreaterThan(5);
  await page.getByLabel("Fund or fund house").fill("parag");
  await expect(table.locator("[data-fund]")).toHaveCount(1);
  expect(await page.locator("main").innerText()).not.toMatch(ADVICE);
  await table.getByRole("link", { name: "Parag Parikh Flexi Cap Fund" }).click();
  await expect(page).toHaveURL(/\/invest\/funds\/parag-parikh-flexi-cap-fund$/);
  await expect(page.getByRole("heading", { name: "Parag Parikh Flexi Cap Fund", level: 1 })).toBeVisible();
});

test("Free sees a fund's facts and its largest five holdings, with the Basic plan named for the rest", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  await signIn(page, who("free", phone));
  await page.goto("/invest/funds/parag-parikh-flexi-cap-fund");
  await expect(page.getByRole("heading", { name: "Parag Parikh Flexi Cap Fund", level: 1 })).toBeVisible({ timeout: 30_000 });
  await expect(page.locator("main").getByText("measured against the")).toContainText("Nifty 500 TRI");
  await openRow(page, "fund-returns");
  const returns = page.getByRole("table", { name: "Returns by period" });
  await expect(returns).toContainText("1 year");
  await expect(returns).toContainText("Since launch");
  await expect(returns).toContainText("+2.11%");                                 // the direct plan's 1-year return, as AMFI's table gives it
  await page.getByRole("radio", { name: /Regular/ }).click();
  await expect(returns).toContainText("+1.48%");                                 // the regular plan's
  await openRow(page, "fund-holdings");
  const holdings = page.getByRole("table", { name: "Holdings" });
  await expect(page.getByRole("heading", { name: /What it held at the end of Nov 2026/ })).toBeVisible();
  await expect(holdings.locator("tbody tr")).toHaveCount(5);
  await expect(holdings).toContainText("HDFC Bank Limited");
  await expect(page.locator("#fund-map")).toContainText("Basic plan");           // said once, under the picture that shows five of them
  await noSideways(page);
  expect(await page.locator("main").innerText()).not.toMatch(ADVICE);
  await shot(page, "fund-free", phone);
});

// (changed on purpose, the redesign 88, 30 Dec 2026: what the month did is a tag, "Added to", with the count under it; shares, bonds and cash are one table)
test("Pro sees every holding with the change in shares since the month before", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  await signIn(page, who("pro", phone));
  await page.goto("/invest/funds/parag-parikh-flexi-cap-fund");
  await expect(page.getByTestId("behind")).toBeVisible({ timeout: 30_000 });
  const card = await openRow(page, "fund-holdings");
  await expect(card.getByRole("table", { name: "Holdings" })).toContainText(/(Added to|Cut)[+−][\d,]+ shares|Same/, { timeout: 30_000 });
  await expect(card).toContainText("Since Oct 2026:");
  await expect(page.locator("main")).not.toContainText("Basic plan");
  expect(await card.locator("tbody tr").count()).toBeGreaterThan(5);
  await noSideways(page);
  await shot(page, "fund-pro", phone);
  // a fund whose house isn't read says so, with its facts still there
  await page.goto("/invest/funds/hdfc-flexi-cap-fund");
  await expect(page.locator("#fund-holdings")).toContainText("isn't read by StratLab yet", { timeout: 30_000 });
  await openRow(page, "fund-returns");
  await expect(page.getByRole("table", { name: "Returns by period" })).toBeVisible();
});

test("a company page names the funds that added or cut it", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  await signIn(page, who("basic", phone));
  await page.goto("/research/IN/RELIANCE?view=filings&files=fund-moves");
  const card = page.locator("#fund-moves");
  await card.scrollIntoViewIfNeeded();
  await expect(card.getByRole("heading", { name: "Mutual funds that added or cut it" })).toBeVisible({ timeout: 30_000 });
  await expect(card).toContainText(/funds? held it at the end of Nov 2026/);
  await expect(card.getByRole("table")).toContainText(/DSP|Tata|Parag/);
  await expect(card).toContainText("DSP, Tata, PPFAS");
  expect(await card.innerText()).not.toMatch(ADVICE);
  await noSideways(page);
  if (SHOTS) {
    for (const scheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme: scheme });
      await page.waitForTimeout(300);
      await card.screenshot({ path: `${SHOTS}/company-block-${phone ? "390" : "1440"}-${scheme}.png` });
    }
  }
});
