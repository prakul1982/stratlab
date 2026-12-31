import { expect, test } from "@playwright/test";
import { API, open, sessionAs } from "./pages-kit";

const LOAD8 = sessionAs("load-8", "u-load-8", "load8@example.com");
// A small laptop (1024 wide), which no test had measured: a list keeps its last column in view, and a page's button stands beside its title (31 Dec 2026).
test.beforeEach(async ({ page }, info) => { test.skip(info.project.name !== "desktop", "a small laptop's window"); await page.setViewportSize({ width: 1024, height: 768 }); });

for (const [path, ready, who] of [["/research/earnings-calls", "Earnings calls", "load-8"], ["/admin/people/users", "Everyone with an account", "admin-token"], ["/trade/positioning/stocks", "Every stock", "load-8"]] as const)
  test(`${path}: every column of its list is inside the box at 1024`, async ({ page }) => {
    await open(page, path, ready, who === "admin-token" ? undefined : LOAD8);
    const lists = page.locator(".k-tbl-wrap:not([data-grid])").filter({ visible: true });
    await expect(lists.first()).toBeVisible({ timeout: 30_000 });
    await expect.poll(() => lists.evaluateAll((bs) => bs.map((b) => b.scrollWidth - b.clientWidth).filter((n) => n > 1))).toEqual([]);
  });

test("the watchlist's row buttons are inside the box at 1024, badges and all", async ({ page, request }) => {
  const put = await request.put(`${API}/research/watchlist`, { headers: { Authorization: "Bearer load-8" }, data: { items: ["RELIANCE", "TCS", "INFY", "HDFCBANK", "ITC"].map((symbol) => ({ region: "IN", symbol })) } });
  expect(put.ok()).toBeTruthy();
  await open(page, "/research/watchlist", "Your India watchlist", LOAD8);
  const list = page.locator("#list .k-tbl-wrap").first();
  await expect(list).toBeVisible({ timeout: 30_000 });
  await expect.poll(() => list.evaluate((b) => b.scrollWidth - b.clientWidth)).toBeLessThanOrEqual(1);
});

test("a page's switch stands beside its title at 1024, not on a line of its own", async ({ page }) => {
  await open(page, "/trade/positioning/stocks", "Every stock", LOAD8);
  const title = (await page.getByRole("heading", { level: 1 }).boundingBox())!, pick = (await page.locator(".viz-title .k-seg").first().boundingBox())!;
  expect(pick.x).toBeGreaterThan(title.x + title.width);
  expect(pick.y).toBeLessThan(title.y + title.height);
});
