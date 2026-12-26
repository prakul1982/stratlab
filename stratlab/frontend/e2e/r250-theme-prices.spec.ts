import { expect, test } from "@playwright/test";

// The owner, 27 Dec 2026, on the live US Gold miners: "what is 1 out 3". The headline stood on the 3 companies whose prices had been read; it waits for half of them now,
// says how many are in, and the companies the theme counts are the ones asked for first.
const PRO = { access_token: "pro-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r",
  user: { id: "u-pro", aud: "authenticated", email: "pro@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };

test("a theme's headline return waits until half its companies' prices are read, and says how many are", async ({ page }) => {
  test.setTimeout(100_000);
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, PRO);
  const asked: string[][] = [];
  await page.route(/theme-dive\/prices/, async (route) => {
    const counted = (new URL(route.request().url()).searchParams.get("counted") ?? "").split(",").filter(Boolean);
    asked.push(counted);
    const n = asked.length === 1 ? 1 : counted.length;
    const row = (s: string, i: number) => ({ symbol: s, name: s, ret: { "1M": i, "3M": i, "1Y": 10 + i, "3Y": null }, date: "2026-10-27", above200: true, near_high: false, near_low: false });
    const share = { n, count: n, share: 100 };
    await route.fulfill({ json: { companies: counted.slice(0, n).map(row), median: { "1M": { median: 1, n }, "3M": { median: 1, n }, "1Y": { median: 11, n }, "3Y": null }, above200: share, near_high: share, near_low: share,
      pending: counted.length - n, missing: 0, benchmark: "Nifty 500", line: null, returns: { "1M": { theme: 1, bench: 1 }, "3M": { theme: 1, bench: 1 }, "1Y": { theme: 11, bench: 5 }, "3Y": { theme: null, bench: null } }, returns_to: "2026-10-27", as_of: "2026-10-27" } });
  });
  await page.goto("/research/themes?region=IN&q=" + encodeURIComponent("India steel and mining"));
  const card = page.getByTestId("theme-card");
  await expect(card.getByTestId("theme-reading")).toHaveText(/^Reading share prices: 1 of \d+ companies so far$/, { timeout: 70_000 });
  await expect(card.getByTestId("theme-middle")).toHaveText("–");
  await expect(card.getByTestId("theme-reading")).toHaveCount(0, { timeout: 20_000 });
  await expect(card.getByTestId("theme-middle")).toHaveText(/^\+\d/);
  await expect(card.getByText(/^\d+ of \d+ beat the/)).toBeVisible();
  expect(asked[0].length).toBeGreaterThan(2);
});
