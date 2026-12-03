import { expect, test, type Page } from "@playwright/test";

// LIVE20B-002 (site115): a public page's own HTML (what a browser draws before its script runs) wears the app's header, fonts and
// column, so the app taking over changes nothing: no plain stand-in, no blank "Loading…" between the two.
const PAGES = ["/about/", "/privacy/", "/terms/", "/library/"];

const look = (page: Page) => page.evaluate(() => {
  const css = (el: Element | null, p: string) => (el ? getComputedStyle(el).getPropertyValue(p) : "");
  const h1 = document.querySelector("h1:not(.sr-only)");
  const link = document.querySelector(".pub-links a");
  const box = h1?.getBoundingClientRect();
  return {
    header: document.querySelector("header")?.className ?? "",
    headerFont: css(link, "font-family"), headerSize: css(link, "font-size"),
    h1Font: css(h1, "font-family"), h1Weight: css(h1, "font-weight"), h1Size: css(h1, "font-size"),
    h1Left: Math.round(box?.left ?? -1),
    signIn: (document.querySelector(".pub-nav .btn") as HTMLElement | null)?.innerText?.trim() ?? "",
  };
});

for (const path of PAGES) {
  test(`${path}: the prerendered HTML and the hydrated page have the same header and H1 font`, async ({ browser, baseURL }) => {
    const plain = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1280, height: 800 } });
    const a = await plain.newPage();
    await a.goto(baseURL + path);
    await expect(a.locator("h1:not(.sr-only)").first()).toBeVisible();
    const before = await look(a);
    await plain.close();

    const live = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const b = await live.newPage();
    await b.goto(baseURL + path);
    await expect(b.locator("main h1").first()).toBeVisible();
    await expect(b.locator("header.pub-nav")).toHaveCount(1);
    await b.evaluate(() => document.fonts.ready);
    // the app has drawn (the page's own frame, not the start-up block)
    await expect(b.locator("[data-boot]")).toHaveCount(0);
    const after = await look(b);
    await live.close();

    expect(before.header).toBe("pub-nav");
    expect(after.header).toBe("pub-nav");
    expect(before.headerFont).toBe(after.headerFont);
    expect(before.headerSize).toBe(after.headerSize);
    expect(before.h1Font).toBe(after.h1Font);
    expect(before.h1Weight).toBe(after.h1Weight);
    expect(before.h1Size).toBe(after.h1Size);
    expect(before.h1Left).toBe(after.h1Left);
    expect(before.h1Font).toContain("Fraunces");
    expect(before.signIn).toBe(after.signIn);
  });
}

test("while the app starts, a public page never shows a bare 'Loading…' or goes blank", async ({ page, baseURL }) => {
  await page.route(/\/assets\/.*\.js$/, async (r) => { await new Promise((ok) => setTimeout(ok, 700)); await r.continue(); });
  await page.goto(baseURL + "/about/", { waitUntil: "commit" });
  const seen: string[] = [];
  for (let i = 0; i < 12; i++) {
    seen.push(await page.evaluate(() => {
      const h1 = document.querySelector("main h1:not(.sr-only), h1.page-title");
      const shown = [...document.querySelectorAll("body *")].some((el) => el.children.length === 0 && /^Loading…$/.test(el.textContent ?? "") && el.getBoundingClientRect().width > 4 && !el.closest(".sr-only"));
      return `${h1 ? "h1" : "none"}|${shown}`;
    }).catch(() => "none|false"));
    await page.waitForTimeout(200);
  }
  const first = seen.findIndex((s) => s.startsWith("h1"));     // (before the first byte arrives there is no page to show)
  expect(first).toBeGreaterThanOrEqual(0);
  expect(seen.slice(first).filter((s) => s.startsWith("none") || s.endsWith("true"))).toEqual([]);
});

test("phone: the public library's filters are one Filters button with a sheet, and the first results are on the first screen", async ({ browser, baseURL }) => {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const page = await ctx.newPage();
  await page.goto(baseURL + "/library");
  const btn = page.getByTestId("filters-button");
  await expect(btn).toBeVisible({ timeout: 30_000 });
  await expect(btn).toHaveText(/^Filters/);
  await expect(page.getByTestId("lib-summary")).toBeInViewport();
  await btn.click();
  await expect(page.getByTestId("filters-sheet")).toBeVisible();
  await page.getByRole("button", { name: "Show results" }).click();
  await expect(page.getByTestId("filters-sheet")).toHaveCount(0);
  await ctx.close();
});
