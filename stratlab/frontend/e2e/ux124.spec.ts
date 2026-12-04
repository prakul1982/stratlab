import { expect, test } from "@playwright/test";

// ux124 (live21 B R-002/R-007/R-009/R-010): the hand-over from the page the build wrote to the page the app draws keeps the column's width
// and the heading where it was, never shows a "Loading…" page, and a strategy page, the library and a policy wear one header button.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";

async function track(page: import("@playwright/test").Page, path: string) {
  await page.addInitScript(() => {
    const w = window as unknown as { __s: { w: number; y: number; loading: boolean; t: number }[] };
    w.__s = [];
    const tick = () => {
      const m = document.querySelector("main"), h = document.querySelector("h1:not(.sr-only)");
      if (m && h) w.__s.push({ w: Math.round(m.getBoundingClientRect().width), y: Math.round(h.getBoundingClientRect().top + scrollY), loading: /^\s*Loading…/.test(document.body.innerText), t: Math.round(performance.now()) });
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  });
  await page.goto(path);
  await page.waitForTimeout(5000);
  return page.evaluate(() => (window as unknown as { __s: { w: number; y: number; loading: boolean; t: number }[] }).__s);
}

for (const path of ["/about", "/terms", "/library/seed-supertrend-us"]) {
  test(`the hand-over on ${path} keeps the column and the heading still`, async ({ page }) => {
    const vw = page.viewportSize()!.width;
    const s = (await track(page, path)).filter((x) => vw > 700 ? x.w < vw : x.t > 800);          // (a frame drawn before the stylesheet is the window's width, not a page; on a phone the page is the window's width, so the frames before the stylesheet arrives, about half a second, are dropped by time) (changed on purpose, rel108: the phone project runs this spec)
    expect(s.length).toBeGreaterThan(5);
    const seq = s.filter((x, i) => i === 0 || x.w !== s[i - 1].w || x.y !== s[i - 1].y).map((x) => `${x.w}px@y${x.y}@${x.t}ms${x.loading ? " LOADING" : ""}`);
    console.log(`HANDOVER ${path}: ${seq.join(" > ")}`);
    expect(new Set(s.map((x) => x.w)).size, `widths ${[...new Set(s.map((x) => x.w))]}`).toBeLessThanOrEqual(1);
    expect(Math.max(...s.map((x) => x.y)) - Math.min(...s.map((x) => x.y)), "the heading moved").toBeLessThanOrEqual(2);
    expect(s.some((x) => x.loading)).toBe(false);
  });
}

test("the Membership column never has an empty cell", async ({ request }) => {
  const r = await request.get(`${API}/themes/in/defence`);
  test.skip(r.status() !== 200, "no theme in the fake world");
  const html = await r.text();
  expect(html).not.toContain('<td class="l"></td>');
});
