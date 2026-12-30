import { expect, test } from "@playwright/test";
import { session } from "./pages-kit";

// Release 246: the parts under a page's picture are always open, so a table in them must fit its card on a small laptop: nothing cut at the right edge
test("on a small laptop no table under a picture is wider than its card", async ({ browser }, info) => {
  test.skip(info.project.name !== "desktop", "a phone draws its tables as lists");
  test.setTimeout(120_000);
  const pages = [["/trade?open=all", "/options?open=all", "/invest", "/research/pulse?open=all"], ["/invest/ipos", "/invest/heatmap", "/invest/movers", "/research/corporate-actions"], ["/money/net-worth", "/trade/positioning?open=all", "/invest/funds", "/invest/stock-lending"]];
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the Trade pages' tables are in boxes, so the address opens them)
  const wide = await Promise.all(pages.map(async (list) => {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } }), page = await ctx.newPage(), out: string[] = [];
    await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
    for (const p of list) {
      await page.goto(p);
      await expect(page.locator("[data-testid=behind] .k-tbl-wrap").first(), p).toBeVisible({ timeout: 30_000 });
      await page.waitForTimeout(800);          // a table measures itself once, then settles
      out.push(...await page.evaluate((at) => Array.from(document.querySelectorAll<HTMLElement>("[data-testid=behind] .k-tbl-wrap")).filter((w) => w.scrollWidth > w.clientWidth + 1)
        .map((w) => `${at}: ${w.querySelector("table")?.getAttribute("aria-label")} is ${w.scrollWidth} wide in ${w.clientWidth}`), p));
    }
    await ctx.close();
    return out;
  }));
  expect(wide.flat()).toEqual([]);
});
