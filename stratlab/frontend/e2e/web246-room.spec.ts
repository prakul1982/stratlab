import { expect, test, type Page } from "@playwright/test";

// web246, pages 45 and 47: what a page says has the room it needs, and two columns side by side end together (calm rule 5: no strip of empty space under a short one).
async function open(page: Page, path: string) {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route("**/*", (r) => { const h = new URL(r.request().url()).hostname; return h === "127.0.0.1" || h === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
  await page.addInitScript(() => { localStorage.setItem("sb-demo-auth-token", JSON.stringify({ access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 8640000, refresh_token: "r",
    user: { id: "u-admin", aud: "authenticated", email: "reader@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } })); localStorage.setItem("stratlab.tour.v1", "1"); });
  await page.goto(path);
}
const phone = (name: string) => name.startsWith("phone");

for (const width of [1280, 1440]) test(`results by day at ${width}: the quarter stands on two lines, and a heading keeps its "i" beside it`, async ({ page }, info) => {
  test.skip(phone(info.project.name), "a phone's row has no quarter column");
  await page.setViewportSize({ width, height: 900 });
  await open(page, "/research/results?region=IN&look=list");
  const day = page.getByTestId("results-day").first(), cell = day.locator(".res-q").first();
  await expect(cell).toContainText("previous quarter, to Jun 2026", { timeout: 60_000 });
  const lines = await cell.evaluate((e) => [...e.querySelectorAll(":scope > span")].flatMap((s) => [...s.getClientRects(), ...[...s.childNodes].flatMap((n) => { const r = document.createRange(); r.selectNodeContents(n); return [...r.getClientRects()]; })]).map((r) => r.bottom).sort((a, b) => a - b).filter((b, i, all) => !i || b - all[i - 1] > 9).length);     // feet more than half a line apart
  expect(lines, "lines in the quarter's cell").toBeLessThanOrEqual(2);
  for (const h of ["Quarter", "Usual move", "Implied"]) {
    const head = day.getByRole("columnheader").filter({ hasText: h }), i = head.getByRole("button").last();
    expect((await head.boundingBox())!.height, `${h} on one line`).toBeLessThan(48);
    await expect(i).toBeVisible();
  }
});

for (const sum of ["basic", "full"]) test(`value it yourself (${sum}): the picture's column ends with the inputs' column, and a long figure is whole in its box`, async ({ page }, info) => {
  await open(page, `/research/IN/RELIANCE?view=dcf&dsum=${sum}`);
  const grid = page.locator(".dcf-grid");
  await expect(grid).toBeVisible({ timeout: 60_000 });
  if (!phone(info.project.name)) {
    const gap = await page.evaluate(() => { const end = (s: string) => Math.max(...[...document.querySelectorAll(`${s} > *`)].map((e) => e.getBoundingClientRect().bottom)); return Math.abs(end(".dcf-side") - end(".dcf-main")); });
    expect(gap, "both columns end together").toBeLessThan(16);
  }
  await page.getByRole("combobox", { name: /^Filed figures/ }).selectOption("own");
  const box = page.getByRole("textbox", { name: /^Sales, / });
  await expect(box).toHaveValue(/^\d{5,}$/);
  expect(await box.evaluate((e: HTMLInputElement) => e.scrollWidth - e.clientWidth), "the whole number is in view").toBeLessThanOrEqual(0);
  // every input of the full sum is still there
  if (sum === "full") for (const n of ["EBITDA margin", "Tax rate", "Risk-free rate", "Beta", "Extra return asked of shares", "Cost of borrowing, before tax", "Growth forever after"]) await expect(page.getByRole("slider", { name: n })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
});
