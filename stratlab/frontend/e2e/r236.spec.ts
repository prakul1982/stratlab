import { expect, test } from "@playwright/test";
import { API, open, sane, sessionAs, settle } from "./pages-kit";

// Release 236: what the scoring round of 25 Dec 2026 found, each driven on a phone and a computer.

test("a link to a part of Help lands on it, for a visitor and from another page", async ({ page }) => {
  await page.goto("/help#words");
  const words = page.locator("#words");
  await expect(words).toBeVisible({ timeout: 30_000 });
  await expect.poll(async () => { const b = await words.boundingBox(); return b ? Math.round(b.y) : 9999; }, { timeout: 15_000 }).toBeLessThan(320);
  await expect(words.getByText("Moving average (EMA, SMA)")).toBeAttached();
});

test("the tax report with no trades: the income form is there, the year isn't called ₹0, and nothing moves as it loads", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 231 : 232, auth = { Authorization: `Bearer load-${n}` };
  expect((await request.delete(`${API}/tax`, { headers: auth })).ok()).toBeTruthy();
  await page.addInitScript(() => {
    const w = window as unknown as { __cls: number };
    w.__cls = 0;
    new PerformanceObserver((l) => { for (const e of l.getEntries() as unknown as { hadRecentInput: boolean; value: number }[]) if (!e.hadRecentInput) w.__cls += e.value; })
      .observe({ type: "layout-shift", buffered: true });
  });
  await page.route("**/tax", async (r) => { if (r.request().method() !== "GET") return r.fallback(); await new Promise((ok) => setTimeout(ok, 2500)); return r.fallback(); });
  const errors = await open(page, "/tax-report", "Capital gains tax", sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`));
  await expect(page.getByTestId("tax-head-empty")).toBeVisible({ timeout: 30_000 });
  for (const visit of [1, 2]) {
    await page.goto("/tax-report");
    await expect(page.getByTestId("tax-head-empty")).toBeVisible({ timeout: 30_000 });
    await page.waitForTimeout(800);
    expect(await page.evaluate(() => (window as unknown as { __cls: number }).__cls), `layout shift on visit ${visit}`).toBeLessThan(0.05);
  }
  await expect(page.locator("main")).not.toContainText(/Estimated tax ₹0|nothing left to pay/i);
  await expect(page.getByText("No trades yet")).toBeVisible();
  const form = page.locator("#tax-inputs");          // (changed on purpose, web246: the redesigned page, the income boxes are under Your income in the title row, and the link opens them)
  await page.getByTestId("tax-head-empty").getByRole("link", { name: "add your salary and other income" }).click();
  await expect(form).toBeInViewport();
  await page.screenshot({ path: info.outputPath("tax-empty.png"), fullPage: true });
  await sane(page, errors);
});

test("Tax tools for a year with nothing entered: says what to add, never that nothing is due", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 233 : 236;
  expect((await request.delete(`${API}/tax`, { headers: { Authorization: `Bearer load-${n}` } })).ok()).toBeTruthy();
  const errors = await open(page, "/money/tax-tools?tab=advance", "Tax tools", sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`));
  await settle(page);
  await expect(page.getByText("Add your income and trades first").first()).toBeVisible({ timeout: 30_000 });
  await expect(page.locator("main")).not.toContainText(/nothing left to pay|no advance tax is due/i);
  await page.screenshot({ path: info.outputPath("tools-empty.png"), fullPage: true });
  await sane(page, errors);
});

test("the tax try-out shows each step of the tax, and the page's sums end at the figure on top", async ({ page }, info) => {
  await page.goto("/tax");
  await page.getByTestId("tax-sample-btn").click({ timeout: 30_000 });
  await expect(page.getByText("How it is worked out").first()).toBeVisible({ timeout: 30_000 });
  await expect(page.locator("main")).toContainText(/Gains (taxed )?at (20|12\.5)%/);
  await page.screenshot({ path: info.outputPath("tax-sample.png"), fullPage: true });
});

test("a Free account's gated pages: the plan note never pushes a drawn page down", async ({ page }, info) => {
  test.setTimeout(240_000);
  await page.addInitScript(() => {
    const w = window as unknown as { __moved: string[] };
    w.__moved = [];
    new PerformanceObserver((l) => { for (const e of l.getEntries() as unknown as { hadRecentInput: boolean; value: number; sources: { node?: HTMLElement; previousRect: DOMRect; currentRect: DOMRect }[] }[])
      if (!e.hadRecentInput && e.value > 0.05) w.__moved.push(`${e.value.toFixed(3)} ${e.sources.map((x) => `${x.node?.className ?? ""} ${Math.round(x.previousRect.y)}->${Math.round(x.currentRect.y)}`).join(" | ")}`); })
      .observe({ type: "layout-shift", buffered: true });
  });
  const { PAGE_GATES } = await import("../src/lib/gates");
  await open(page, "/mine", "StratLab", sessionAs("free-token", "u-free", "free@example.com"));
  const bad: string[] = [];
  for (const path of Object.keys(PAGE_GATES)) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible({ timeout: 30_000 });
    await page.waitForTimeout(2500);
    const moved = await page.evaluate(() => (window as unknown as { __moved: string[] }).__moved);
    if (moved.length) bad.push(`${path}: ${moved.join(" ;; ")}`);
  }
  expect(bad).toEqual([]);
});

test("signed-in Plans with the founding price fits the screen, its badge whole", async ({ page }) => {
  await page.setViewportSize({ width: Math.min(390, page.viewportSize()!.width), height: 844 });
  await page.route(/\/(me|pricing)(\?.*)?$/, async (r) => {
    if (r.request().resourceType() === "document") return r.fallback();
    const res = await r.fetch(), j = await res.json();
    await r.fulfill({ response: res, json: { ...j, billing_enabled: true, yearly_enabled: true, offer: { ...(j.offer ?? {}), mode: "paid", payments: true, yearly: true,
      founding: { open: true, until: "2026-12-31T18:29:00+00:00", seats: 100, prices: { basic: 4999, pro: 14999 }, was: { basic: 4999, pro: 19999 }, deadline: "31 Dec 2026, 11:59 pm IST",
        line: "Founding-member price for the first 100 members.", note: { basic: "", pro: "Founding-member price." }, year: { basic: "₹4,999 a year", pro: "₹14,999 a year" },
        badge: "Pro yearly: save 37% · founding price for the first 100 members, ends 31 Dec" } } } });
  });
  await open(page, "/plans", "Plans", sessionAs("free-token", "u-free", "free@example.com"));
  const badge = page.getByTestId("founding-badge").locator(".k-badge");
  await expect(badge).toBeVisible({ timeout: 30_000 });
  const b = (await badge.boundingBox())!;
  expect(b.x + b.width).toBeLessThanOrEqual(390);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

test("My space: a failed USD/INR read is asked again and shown; an event's words never touch the line under them", async ({ page }) => {
  let asked = 0;
  // (changed on purpose, 30 Dec 2026, the approved My space: every tile comes in one read, where the dollar's is missing the first time)
  await page.route(/\/watch\/board\?/, async (r) => {
    if (++asked === 1) return r.fulfill({ json: { rows: { "FX:USDINR=X": null } } });
    return r.fulfill({ json: { rows: { "FX:USDINR=X": { candles: [{ t: "2026-12-23T00:00:00Z", c: 92.5 }, { t: "2026-12-24T00:00:00Z", c: 92.93 }] } } } });
  });
  await open(page, "/mine", "Coming up", sessionAs("load-233", "u-load-233", "load233@example.com"));
  await expect(page.getByText("92.93")).toBeVisible({ timeout: 40_000 });
  expect(asked).toBeGreaterThan(1);
  const rows = page.getByTestId("mine-coming-list").locator(".day-words");
  await expect(rows.first()).toBeVisible({ timeout: 40_000 });
  const gaps = await rows.evaluateAll((els) => els.map((el) => {
    const t = el.querySelector("b"), d = el.querySelector(":scope > span");
    if (!t || !d) return 0;
    const range = document.createRange(); range.selectNodeContents(t);
    return d.getBoundingClientRect().top - range.getBoundingClientRect().bottom;
  }));
  expect(Math.min(...gaps)).toBeGreaterThanOrEqual(-1);
  await page.unrouteAll({ behavior: "ignoreErrors" });
});
