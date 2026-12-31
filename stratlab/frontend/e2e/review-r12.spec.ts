import { expect, test, type Page } from "@playwright/test";

// Round 12, the live site's review (9 Oct 2026): a cold /faq on a phone landed with its heading, "Good to know.", under the
// 71 px sticky header, once the plans' prices arrived and changed the height of the section above it (R12-008). The page
// is opened as the site's host serves it ("/faq/": its own built file), with the prices held back for a moment.
const webPort = process.env.E2E_WEB_PORT ?? "5173";

async function quiet(page: Page) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  return errors;
}

for (const [path, section, heading] of [["/features/", "#trade", "From a sentence to a verdict."], ["/pricing/", "#pricing", null]] as const) {
  test(`${path} lands with its section's heading clear of the sticky header, after the prices arrive (R12-008)`, async ({ page }) => {
    const errors = await quiet(page);
    let release: () => void = () => {};
    const held = new Promise<void>((ok) => { release = ok; });
    // the plans' prices, from the API (not the page's own address), come late: the layout above /faq changes after it is placed
    await page.route((url) => url.pathname === "/pricing" && url.port !== webPort, async (r) => { await held; await r.fallback(); });
    await page.goto(path);
    await expect(page.locator(".lp")).toBeVisible({ timeout: 30_000 });
    await expect(page.locator(section)).toBeInViewport();
    release();
    await page.waitForTimeout(800);                              // the prices drawn and the layout settled
    const nav = await page.locator(".lp-nav").boundingBox();
    const box = await page.locator(section).boundingBox();
    expect(nav && box, "header and section drawn").toBeTruthy();
    // the section starts at or just below the header's bottom edge: nothing of it is hidden under the header
    // (or lower, when the page ends before the section could reach the top)
    expect(box!.y, `${path}: section at ${box!.y}, header to ${nav!.y + nav!.height}`).toBeGreaterThanOrEqual(nav!.y + nav!.height - 1);
    const vh = await page.evaluate(() => window.innerHeight);
    expect(box!.y).toBeLessThan(vh / 2);
    if (heading) {
      const h = page.getByRole("heading", { name: heading });
      await expect(h).toBeInViewport();
      const hb = await h.boundingBox();
      expect(hb!.y, `${heading} at ${hb!.y}`).toBeGreaterThan(nav!.y + nav!.height);
    }
    expect(errors).toEqual([]);
  });
}

test("/faq draws the questions with its heading, not the whole landing page (RC2B-032)", async ({ page }) => {
  const errors = await quiet(page);
  await page.goto("/faq/");
  await expect(page.locator(".lp")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("heading", { level: 1, name: "Questions" })).toBeInViewport();
  await expect(page.locator("#faq details").first()).toBeVisible();
  await expect(page.locator("#trade, #invest, #money, #pricing, .lp-demo")).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollHeight)).toBeLessThan(4500);
  // (updated on purpose, AS1: /about is its own page, drawn like the policies and indexed)
  await page.goto("/about/");
  await expect(page.getByRole("heading", { level: 1, name: "About StratLab" })).toBeVisible({ timeout: 30_000 });
  await expect(page.locator("#trade, #invest, #money, #pricing, .lp-demo")).toHaveCount(0);
  for (const path of ["/help/", "/login/"]) {
    await page.goto(path);
    await expect(page.locator(".lp")).toBeVisible({ timeout: 30_000 });
    await expect(page.locator("#trade, #invest, #money, #pricing, .lp-demo")).toHaveCount(0);
  }
  await page.goto("/pricing/");
  await expect(page.getByRole("heading", { level: 1, name: "Plans and prices" })).toBeVisible({ timeout: 30_000 });
  await expect(page.locator("#trade, #invest, #money, #faq, .lp-demo")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("nor when the page's next frame comes only after they began to scroll, as on a slow phone (31 Dec 2026)", async ({ page }) => {
  const errors = await quiet(page);
  // every frame asked for waits until it is let go
  await page.addInitScript(() => { const w = window as unknown as { wait: FrameRequestCallback[] | null }; w.wait = []; const real = window.requestAnimationFrame.bind(window); window.requestAnimationFrame = (f) => (w.wait ? w.wait.push(f) : real(f)); });
  await page.goto("/features/");
  await expect(page.locator("#trade")).toBeInViewport({ timeout: 30_000 });
  const top = await page.evaluate(() => document.getElementById("trade")!.offsetTop);
  await page.waitForTimeout(400);
  await page.mouse.wheel(0, -2000);
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeLessThan(top - 500);
  const y = await page.evaluate(() => window.scrollY);
  await page.evaluate(() => { const w = window as unknown as { wait: FrameRequestCallback[] | null }, held = w.wait ?? []; w.wait = null; held.forEach((f) => f(performance.now())); });
  await page.waitForTimeout(300);
  expect(Math.abs((await page.evaluate(() => window.scrollY)) - y)).toBeLessThan(2);
  expect(errors).toEqual([]);
});

test("a visitor who scrolls is not pulled back to the section (R12-008)", async ({ page }) => {
  const errors = await quiet(page);
  await page.goto("/features/");           // the landing page at its Trade section (/faq and /pricing draw only their own part since RC2B-032)
  await expect(page.locator(".lp")).toBeVisible({ timeout: 30_000 });
  await expect(page.locator("#trade")).toBeInViewport();
  await page.mouse.wheel(0, -2000);
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeLessThan(await page.evaluate(() => document.getElementById("trade")!.offsetTop - 500));
  const y = await page.evaluate(() => window.scrollY);
  await page.evaluate(() => document.querySelector(".lp")!.appendChild(Object.assign(document.createElement("div"), { style: "height:300px" })));
  await page.waitForTimeout(300);
  expect(Math.abs((await page.evaluate(() => window.scrollY)) - y)).toBeLessThan(2);
  expect(errors).toEqual([]);
});
