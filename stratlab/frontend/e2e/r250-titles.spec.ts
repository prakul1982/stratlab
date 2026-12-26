import { expect, test } from "@playwright/test";

// 27 Dec 2026, seen on the live site on a phone: the (i) of "Import from your broker" sat alone on a line under the title. A title and its (i) wrap together, at any width.
// An account no other spec uses, so its pages are as a new customer's.
const session = { access_token: "load-331", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-load-331", aud: "authenticated", email: "load331@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };

test("a card's (i) is on the line of its title's last word, at every phone width", async ({ page }) => {
  await page.route("**/*", (r) => (["127.0.0.1", "localhost"].includes(new URL(r.request().url()).hostname) ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" })));
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  let seen = 0;
  for (const path of ["/holdings", "/money/mutual-funds", "/tax-report"]) {
    await page.goto(path);
    await expect(page.locator("main .k-card-title").first()).toBeVisible({ timeout: 30_000 });
    for (const width of [320, 344, 360, 390, 412, 640]) {
      await page.setViewportSize({ width, height: 800 });
      const rows = await page.locator("main .k-card-titlerow").evaluateAll((els) => els.filter((e) => e.getClientRects().length && e.querySelector(":scope > .info")).map((e) => {
        const t = e.querySelector(".k-card-title")!, r = [...t.getClientRects()].pop()!, i = e.querySelector(":scope > .info")!.getBoundingClientRect(), box = e.getBoundingClientRect();
        const range = document.createRange(); range.selectNodeContents(t); const words = [...range.getClientRects()].pop()!;
        return { name: t.textContent, line: Math.abs((r.top + r.bottom) / 2 - (i.top + i.bottom) / 2) < r.height / 2, clear: i.left >= words.right, inside: i.right <= box.right + 1 };
      }));
      seen += rows.length;
      for (const x of rows) expect(x, `${path} at ${width}: ${x.name}`).toMatchObject({ line: true, clear: true, inside: true });
    }
  }
  expect(seen).toBeGreaterThan(6);
});

test("on a phone the foot's links stand over the first long list, and at the foot where every part is short", async ({ page }) => {
  await page.route("**/*", (r) => (["127.0.0.1", "localhost"].includes(new URL(r.request().url()).hostname) ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" })));
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  let long = 0;
  for (const path of ["/invest/movers", "/invest/heatmap", "/invest/breadth", "/invest/etf-gaps", "/research/corporate-actions", "/invest/ipos", "/invest/margin-funding"]) {
    await page.setViewportSize({ width: 390, height: 800 });
    await page.goto(path);
    const behind = page.getByTestId("behind").first();
    if (!(await behind.waitFor({ timeout: 15_000 }).then(() => true, () => false))) continue;
    await page.waitForTimeout(500);
    const at = await behind.evaluate((el) => { const y = (x: Element) => x.getBoundingClientRect().top, foot = el.querySelector(":scope > .behind-foot")!, cards = [...el.querySelectorAll(":scope > .behind-card")];
      return { late: cards.filter((c) => c.hasAttribute("data-after")).map((c) => y(c) > y(foot)), early: cards.filter((c) => !c.hasAttribute("data-after")).map((c) => y(c) < y(foot)) }; });
    long += at.late.length;
    expect([...at.late, ...at.early], path).not.toContain(false);
  }
  expect(long, "no page with a long list was read").toBeGreaterThan(0);
});
