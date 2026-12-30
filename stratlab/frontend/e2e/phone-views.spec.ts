import { expect, test } from "@playwright/test";
import { open, sessionAs, settle } from "./pages-kit";
import { giveTrades } from "./tax-kit";
import { giveWatch } from "./watch-kit";
import { giveXray, xrayUser } from "./xray-kit";

// Pictures 76 to 78 (Release 249): the nine pages as someone meets them on a phone for the first time. The other phone runs start with the filters open (playwright.config.ts).
test.use({ storageState: { cookies: [], origins: [] }, viewport: { width: 390, height: 844 } });
test.beforeEach(({}, info) => { test.skip(info.project.name !== "phone", "the phone's own layout"); });

const as = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`);
const PAGES: { name: string; path: string; ready: string; who: number; list?: string; hidden?: string; two?: boolean }[] = [
  { name: "company", path: "/research/IN/RELIANCE", ready: "Reliance", who: 286 },
  { name: "theme", path: "/research/themes?region=IN&q=India%20steel%20and%20mining", ready: "Start here: how the industry works", who: 286, two: true, list: "The theme's companies and their figures", hidden: "ROCE" },
  { name: "holdings", path: "/holdings?show=list", ready: "My Holdings", who: 0, list: "Positions", hidden: "Weight" },      // (changed on purpose, 30 Dec 2026, Holdings as approved: every filter is behind the one More filters button, checked below)
  { name: "heatmap", path: "/invest/heatmap", ready: "Heatmap", who: 286, two: true, list: "NIFTY 500: every company", hidden: "Volume vs average" },
  { name: "stock futures", path: "/trade/positioning/stocks", ready: "Stock futures", who: 286, two: true, list: "Stock futures by stock", hidden: "Later months" },
  { name: "watchlist", path: "/research/watchlist", ready: "watching", who: 298, two: true, list: "Your watchlist" },
  { name: "results", path: "/research/results", ready: "Results", who: 286, two: true },
  { name: "today's brief", path: "/news?tab=IN", ready: "After each market close", who: 286 },
  { name: "tax report", path: "/tax-report", ready: "Capital gains tax", who: 298, two: true },      // (changed on purpose, 30 Dec 2026, the tax report as approved: the sales are rows; the press on one is checked below)
];

for (const p of PAGES) test(`${p.name}: nothing off the edge, two filters in view, a row opens on a tap`, async ({ page, request }) => {
  let session = as(p.who);
  if (p.name === "holdings") { await giveXray(request, 21); session = xrayUser(21).session; }
  if (p.name === "watchlist") await giveWatch(request, "load-298");
  if (p.name === "tax report") await giveTrades(request, "load-298");
  const errors = await open(page, p.path, p.ready, session);
  await settle(page).catch(() => undefined);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  if (p.two) {
    const bar = page.locator(".viz-bar").filter({ has: page.getByTestId("filters-fold") }).first(), fold = bar.getByTestId("filters-fold");
    const picks = bar.locator(".viz-filters").first().locator(".viz-pick:visible");
    await expect(fold).toHaveAttribute("aria-expanded", "false");
    await expect(picks).toHaveCount(2);
    const [a, b] = [await picks.first().boundingBox(), await fold.boundingBox()];
    expect(Math.abs(a!.y + a!.height / 2 - b!.y - b!.height / 2)).toBeLessThan(4);      // one line
    expect(b!.height).toBeGreaterThanOrEqual(40);
    await fold.click();
    expect(await picks.count()).toBeGreaterThan(2);
    await fold.click();
    await expect(picks).toHaveCount(2);
  }
  if (p.name === "holdings") {
    const bar = page.locator(".viz-bar").first(), more = bar.getByRole("button", { name: /^More filters/ }), picks = bar.locator(".viz-pick:visible");
    await expect(more).toHaveAttribute("aria-expanded", "false");
    expect((await more.boundingBox())!.height).toBeGreaterThanOrEqual(40);
    expect(await picks.count(), "no more than two in view").toBeLessThanOrEqual(2);
    await more.click(); expect(await picks.count(), "every filter on a press").toBeGreaterThan(6);
    await more.click(); expect(await picks.count()).toBeLessThanOrEqual(2);
  }
  if (p.list) {
    const row = page.getByRole("table", { name: p.list }).locator("tbody tr").first(), more = row.getByRole("button", { name: /^Every figure of / });
    await expect(more).toHaveAttribute("aria-expanded", "false");
    if (p.hidden) await expect(row.locator(`td[data-label="${p.hidden}"]`)).toBeHidden();
    await expect(more).not.toHaveAccessibleName(/this row/);
    if (p.name === "holdings") await expect(more).toHaveAccessibleName(/^Every figure of [A-Z0-9&-]+$/);      // the symbol alone, not joined to the company's name
    await row.scrollIntoViewIfNeeded();
    await more.click();
    await expect(more).toHaveAttribute("aria-expanded", "true");
    if (p.hidden) await expect(row.locator(`td[data-label="${p.hidden}"]`)).toBeVisible();
    else await expect(page.locator(".k-detail-row").first()).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  }
  if (p.name === "tax report") {
    const row = page.getByTestId("tax-sale").first(), press = row.getByRole("button").first();
    await expect(press).toHaveAttribute("aria-expanded", "false"); await expect(row).not.toContainText("Held");
    await press.click();
    await expect(press).toHaveAttribute("aria-expanded", "true"); await expect(row).toContainText(/Held\s*[\d,]+ days/);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  }
  expect(errors).toEqual([]);
});
