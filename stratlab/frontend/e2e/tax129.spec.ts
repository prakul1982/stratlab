import { expect, test, type Page } from "@playwright/test";
import { gunzipSync } from "node:zlib";

// conv129: the advance-tax landing's first screen for the Meta ad: the ₹16,900 sample ladder shown at once (no tap), the sample button right under it,
// the own-file button second, the next due date called out, an app browser told plainly with a no-file route, and the first button's event.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const HEADLINE = "Advance tax due 15 December: see what your share sales owe";
const AD = "?utm_source=facebook&utm_campaign=adv-tax-dec";
const WEBVIEW = "Mozilla/5.0 (Linux; Android 13; SM-A135F Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/120.0.6099.230 Mobile Safari/537.36 [FB_IAB/FB4A;FBAV/450.0.0.38.108;]";

async function open(page: Page, path: string, config = "") {
  if (config) await page.route("**/config.js", (r) => r.fulfill({ contentType: "application/javascript", body: config }));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" || host === "demo.supabase.co" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(HEADLINE, { timeout: 30_000 });
}

test("first screen: the sample ladder is shown with no tap, the 15 Dec amount called out, the sample button right under it and above the file button", async ({ page }) => {
  const calls: string[] = [];
  page.on("request", (r) => { if (r.url().includes("/public/tax-tryout")) calls.push(r.url()); });
  await open(page, "/tax/advance-tax" + AD);
  const ladder = page.getByTestId("tax-sample-ladder");
  await expect(ladder).toBeInViewport({ ratio: 1 });
  await expect(ladder.getByText("Sample · made-up numbers")).toBeVisible();
  const rows = ladder.locator("tbody tr");
  await expect(rows).toHaveCount(4);
  for (const [i, t] of [["15 Jun", "15%", "₹2,535"], ["15 Sep", "45%", "₹7,605"], ["15 Dec", "75%", "₹12,675"], ["15 Mar", "100%", "₹16,900"]].entries()) {
    for (const x of t) await expect(rows.nth(i)).toContainText(x);
  }
  await expect(rows.nth(2)).toHaveAttribute("data-next", "1");
  await expect(page.getByTestId("tax-sample-next")).toHaveText("Next due 15 Dec: ₹12,675");
  await expect(ladder).toContainText("A sample, not yours");
  const sample = page.getByRole("button", { name: "See how this is worked out" });
  const own = page.getByRole("button", { name: "Use my own file" });
  await expect(sample).toBeInViewport({ ratio: 1 });
  await expect(own).toBeInViewport({ ratio: 1 });
  const [l, s, o] = await Promise.all([ladder.boundingBox(), sample.boundingBox(), own.boundingBox()]);
  expect(s!.y, "the sample button is under the ladder").toBeGreaterThanOrEqual(l!.y + l!.height);
  expect(s!.y - (l!.y + l!.height), "right under it").toBeLessThan(40);
  expect(o!.y > s!.y || (o!.y === s!.y && o!.x > s!.x), "the file button is second (below it on a phone, beside it on a desktop)").toBe(true);
  await expect(page.getByTestId("tax-signup"), "no sign-up ask before a result").toHaveCount(0);
  await expect(page.getByTestId("tax-inapp")).toHaveCount(0);
  expect(calls, "nothing is fetched until a tap").toEqual([]);
  expect(await page.locator("main").innerText()).not.toMatch(/\b(you should|buy now|accumulate|recommend\w*|tips?|invest\w*|returns|profits?)\b/i);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll).toBeLessThanOrEqual(width + 1);
});

test("the main button shows the full working: the same ladder in the result, then the sign-up ask, and the result is brought into view", async ({ page }) => {
  await open(page, "/tax/advance-tax" + AD);
  await page.getByTestId("tax-first-cta").click();
  const rows = page.getByTestId("tax-instalments").locator("tbody tr");
  await expect(rows).toHaveCount(4, { timeout: 30_000 });
  for (const [i, v] of ["₹2,535", "₹7,605", "₹12,675", "₹16,900"].entries()) await expect(rows.nth(i)).toContainText(v);
  await expect(page.getByTestId("tax-signup")).toBeVisible();
  await expect.poll(() => page.getByTestId("tax-result").evaluate((e) => Math.round(e.getBoundingClientRect().top)), { timeout: 10_000 }).toBeLessThan(200);
});

test("in an app's browser: the plain note, the sample first, typed numbers instead of a file, no sign-up before the result", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, userAgent: WEBVIEW, isMobile: true, hasTouch: true });
  const page = await ctx.newPage();
  await open(page, "/tax/advance-tax" + AD);
  const note = page.getByTestId("tax-inapp");
  await expect(note).toContainText("app's own browser");
  await expect(note.getByTestId("tax-open-browser")).toHaveAttribute("href", /^intent:\/\/.*stratlab|^intent:\/\/127\.0\.0\.1.*com\.android\.chrome/);
  await expect(note.getByRole("button", { name: "Copy the link" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Use my own file" })).toHaveCount(0);
  const sample = page.getByRole("button", { name: "See how this is worked out" });
  const typed = page.getByRole("button", { name: "Type my own numbers" });
  await expect(sample).toBeInViewport({ ratio: 1 });
  await expect(typed).toBeInViewport({ ratio: 1 });
  expect((await typed.boundingBox())!.y).toBeGreaterThan((await sample.boundingBox())!.y);
  await expect(page.getByTestId("tax-signup")).toHaveCount(0);
  await typed.click();
  const form = page.getByTestId("tax-typed");
  await form.getByLabel("Short-term gains on shares").fill("500000");
  await form.getByLabel("Long-term gains on shares").fill("15,00,000");
  await form.getByLabel("TDS already paid").fill("0");
  await form.getByRole("button", { name: "Work out mine" }).click();
  const res = page.getByTestId("tax-result");
  await expect(res).toBeVisible({ timeout: 30_000 });
  await expect(res.getByText("Your typed figures")).toBeVisible();
  await expect(page.getByTestId("tax-instalments").locator("tbody tr")).toHaveCount(4);
  await expect(page.getByTestId("tax-signup")).toBeVisible();
  await ctx.close();
});

test("typed numbers that are not numbers get a plain message and send nothing", async ({ page }) => {
  await open(page, "/tax/advance-tax");
  let sent = 0;
  page.on("request", (r) => { if (r.url().includes("/public/tax-tryout/typed")) sent += 1; });
  await page.getByRole("button", { name: /type my own numbers/i }).click();
  await page.getByTestId("tax-typed").getByLabel("Short-term gains on shares").fill("lots");
  await page.getByRole("button", { name: "Work out mine" }).click();
  await expect(page.getByRole("alert")).toContainText("plain numbers");
  expect(sent).toBe(0);
});

test("with analytics on: the main button sends tax_first_cta, then tax_tryout_run with its kind; the other names are unchanged", async ({ browser }) => {
  const ctx = await browser.newContext();
  const page = await ctx.newPage();
  await page.addInitScript(() => {
    Object.defineProperty(Navigator.prototype, "webdriver", { get: () => false });
    Object.defineProperty(Navigator.prototype, "userAgentData", { get: () => undefined });
    Object.defineProperty(Navigator.prototype, "userAgent", { get: () => "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0 Safari/537.36" });
  });
  const said: string[] = [];
  ctx.on("request", (r) => {
    if (!/posthog/i.test(r.url())) return;
    const buf = r.postDataBuffer();
    if (buf) { try { said.push(gunzipSync(buf).toString("utf8")); } catch { said.push(buf.toString("utf8")); } }
  });
  await page.route("https://demo.supabase.co/**", (r) => r.fulfill({ status: 204, body: "" }));
  await open(page, "/tax/advance-tax" + AD, `window.STRATLAB_CONFIG = {API_BASE:"${API}",SUPABASE_URL:"https://demo.supabase.co",SUPABASE_ANON_KEY:"demo",POSTHOG_KEY:"phc_test"};`);
  await expect.poll(() => said.join("\n"), { timeout: 20_000 }).toContain("tax_landing_view");
  await page.getByTestId("tax-first-cta").click();
  await expect.poll(() => said.join("\n"), { timeout: 20_000 }).toContain("tax_first_cta");
  await expect.poll(() => said.join("\n"), { timeout: 20_000 }).toMatch(/tax_tryout_run[\s\S]*"kind":"sample"|"kind":"sample"[\s\S]*tax_tryout_run/);
  expect(said.join("\n")).toMatch(/"campaign":"adv-tax-dec"/);
  await ctx.close();
});

// conv133: who must pay and the cost of missing 15 Dec are on the first screen; after the result the next step and the calendar file (made in the browser)
test("conv133: the first screen answers 'do I need to pay' and the 234C cost; the result offers the plans and a 15 Mar calendar file", async ({ page }) => {
  await open(page, "/tax/advance-tax" + AD);
  await expect(page.getByTestId("tax-who")).toContainText("₹10,000");
  await expect(page.getByTestId("tax-miss")).toContainText("234C");
  await expect(page.getByTestId("tax-miss")).toContainText("₹380");
  await expect(page.getByTestId("tax-who")).toBeInViewport();
  await page.getByTestId("tax-first-cta").click();
  await expect(page.getByTestId("tax-signup")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("tax-next")).toContainText("₹699");
  await expect(page.getByTestId("tax-next")).toContainText("₹1,999");
  const [dl] = await Promise.all([page.waitForEvent("download"), page.getByTestId("tax-calendar").click()]);
  expect(dl.suggestedFilename()).toBe("advance-tax-15-march.ics");
  const text = await (await import("node:fs/promises")).readFile((await dl.path())!, "utf8");
  expect(text).toContain("BEGIN:VCALENDAR");
  expect(text).toContain("DTSTART;VALUE=DATE:2027");
});
