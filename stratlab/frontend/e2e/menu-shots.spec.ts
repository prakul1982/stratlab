import { expect, test } from "@playwright/test";
import { sessionAs } from "./pages-kit";

// pictures of the menu for a person to LOOK at (MENU_SHOTS=<folder>), both themes, at twice the size
const SHOTS = process.env.MENU_SHOTS;
const PAGES = { mine: "/mine", trade: "/notebooks", invest: "/research/screens", money: "/holdings" };
for (const scheme of ["light", "dark"] as const) test(`menu pictures, ${scheme}`, async ({ browser }, info) => {
  test.skip(!SHOTS, "only when asked for");
  test.setTimeout(240_000);
  const phone = info.project.name === "phone";
  const ctx = await browser.newContext({ ...info.project.use, viewport: phone ? { width: 390, height: 844 } : { width: 1440, height: 900 }, deviceScaleFactor: 2, colorScheme: scheme });
  const page = await ctx.newPage();
  await page.route("**/me/prefs", (r) => (r.request().method() === "PUT" ? r.fulfill({ json: { prefs: {} } }) : r.fallback()));
  await page.route(/\/me(\?.*)?$/, async (r) => { const res = await r.fetch(), me = await res.json(); await r.fulfill({ response: res, json: { ...me, prefs: { ...(me.prefs || {}), level: "some", focus: "both", companies: "all" } } }); });
  await page.addInitScript(([s, theme]) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); localStorage.setItem("stratlab-theme", theme as string);
    localStorage.setItem("stratlab.pins", JSON.stringify(["/holdings", "/research/screens"])); }, [sessionAs("free-token", "u-free", "free@example.com"), scheme] as const);
  const side = page.locator("aside.sidebar");
  for (const [name, path] of Object.entries(PAGES)) {
    await page.goto(path);
    await expect(page.locator("main h1").first()).toBeVisible({ timeout: 30_000 });
    await expect(side.getByTestId("plan-chip")).toBeAttached();
    await page.waitForTimeout(900);
    if (phone) {
      if (name === "invest") await page.screenshot({ path: `${SHOTS}/phone-page-${scheme}.png` });
      await page.getByRole("button", { name: "Open menu" }).click();
      await page.waitForTimeout(400);
      await page.screenshot({ path: `${SHOTS}/phone-${name}-${scheme}.png` });
      continue;
    }
    await side.screenshot({ path: `${SHOTS}/menu-${name}-${scheme}.png` });
    if (name === "invest") {
      await page.screenshot({ path: `${SHOTS}/page-1440-${scheme}.png` });
      await page.setViewportSize({ width: 1280, height: 800 });
      await page.waitForTimeout(300);
      await page.screenshot({ path: `${SHOTS}/page-1280-${scheme}.png` });
      await page.setViewportSize({ width: 1440, height: 900 });
    }
    await side.getByRole("button", { name: "Hide the menu" }).click();
    await page.waitForTimeout(300);
    if (name === "invest") { await side.getByRole("button", { name: "Market today pages" }).click(); await page.screenshot({ path: `${SHOTS}/rail-page-${scheme}.png` }); await page.keyboard.press("Escape"); }
    await side.screenshot({ path: `${SHOTS}/rail-${name}-${scheme}.png` });
    await side.getByRole("button", { name: "Show the menu" }).click(); await page.mouse.move(900, 5);
  }
  await ctx.close();
});
