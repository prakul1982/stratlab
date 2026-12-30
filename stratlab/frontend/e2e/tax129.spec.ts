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

// (changed on purpose, calc134, 5 Dec: the ad's visitors gave 79 views, 1 tap and 0 sign-ups with the sample first: the first screen is now the
// visitor's own 15 Dec amount from four typed figures, its button the main one; the sample ladder is the worked example right under it)
const fill = async (page: Page, v: Record<string, string>) => {
  const form = page.getByTestId("tax-typed");
  await page.getByTestId("tax-more").click();               // (calc136: the four figures are one tap away)
  for (const [label, x] of Object.entries(v)) await form.getByLabel(label).fill(x);
};
// calc136 (changed on purpose, 5 Dec: 35 views and no use of the four-figure form): one number first, its kind a tap
const quick = async (page: Page, kind: "Short-term" | "Long-term" | "F&O", amount: string) => {
  await page.getByTestId("tax-typed").getByRole("radio", { name: kind, exact: true }).click();
  await page.getByTestId("tax-quick").fill(amount);
};

// (changed on purpose, calc179: the box starts with the example and its answer, so exactly one call, the example's, is made before a tap)
test("first screen: the calculator with its four figures and the main button; the sample ladder right under it; only the example fetched until a tap", async ({ page }) => {
  const calls: string[] = [];
  page.on("request", (r) => { if (r.url().includes("/public/tax-tryout")) calls.push(r.url()); });
  await open(page, "/tax/advance-tax" + AD);
  const calc = page.getByTestId("tax-typed");
  await expect(calc.getByRole("heading", { name: "Your 15 Dec amount, from one number" })).toBeVisible();
  await expect(calc.getByRole("radio")).toHaveCount(3);
  await expect(calc.getByRole("radio", { name: "Short-term", exact: true })).toHaveAttribute("aria-checked", "true");
  await expect(page.getByTestId("tax-quick")).toBeInViewport();
  await expect(page.getByTestId("tax-upload")).toBeInViewport({ ratio: 1 });      // the ad's promise (a broker's tax P&L) in the first screen
  const go = page.getByTestId("tax-first-cta");
  await expect(go).toHaveText("Show my 15 Dec amount");
  await expect(go).toBeInViewport({ ratio: 1 });
  const ladder = page.getByTestId("tax-sample-ladder");
  await expect(ladder.getByText("Sample · made-up numbers")).toBeVisible();
  const rows = ladder.locator("tbody tr");
  await expect(rows).toHaveCount(4);
  for (const [i, t] of [["15 Jun", "15%", "₹2,535"], ["15 Sep", "45%", "₹7,605"], ["15 Dec", "75%", "₹12,675"], ["15 Mar", "100%", "₹16,900"]].entries()) {
    for (const x of t) await expect(rows.nth(i)).toContainText(x);
  }
  await expect(rows.nth(2)).toHaveAttribute("data-next", "1");
  await expect(page.getByTestId("tax-sample-next")).toHaveText("Next due 15 Dec: ₹12,675");
  const [c, l] = await Promise.all([calc.boundingBox(), ladder.boundingBox()]);
  // (changed on purpose, 30 Dec 2026, the overhaul: the card that takes the visitor's figure holds the broker's file too; the sample stands beside it on a wide screen and right
  // under it on a phone, its own button inside it)
  const wide = (page.viewportSize()?.width ?? 0) >= 900;
  if (wide) expect(l!.x, "the sample is beside the calculator").toBeGreaterThanOrEqual(c!.x + c!.width);
  else expect(l!.y, "the sample is under the calculator").toBeGreaterThanOrEqual(c!.y + c!.height);
  const up = (await page.getByTestId("tax-upload-row").boundingBox())!;
  expect(up.y, "the broker-file row is under the calculator's fields").toBeGreaterThanOrEqual((await page.getByTestId("tax-quick").boundingBox())!.y);
  if (!wide) expect(l!.y, "and the sample right after it").toBeGreaterThanOrEqual(up.y + up.height);
  const sample = page.getByRole("button", { name: "See how this is worked out" });
  const s = (await sample.boundingBox())!, last = (await rows.nth(3).boundingBox())!;
  expect(s.y, "the sample's button is under the sample's rows").toBeGreaterThanOrEqual(last.y + last.height);
  await expect(page.getByTestId("tax-signup"), "no sign-up ask before a result").toHaveCount(0);
  await expect(page.getByTestId("tax-inapp")).toHaveCount(0);
  await expect(page.getByTestId("tax-example-answer")).toContainText("₹31,200", { timeout: 15_000 });
  expect(calls, "only the example's answer is fetched until a tap (changed on purpose, calc179)").toEqual([`${API}/public/tax-tryout/typed`]);
  expect(await page.locator("main").innerText()).not.toMatch(/\b(you should|buy now|accumulate|recommend\w*|tips?|invest\w*|returns|profits?)\b/i);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll).toBeLessThanOrEqual(width + 1);
});

test("the main button works out the visitor's one number: their ladder in the result, then the sign-up ask, brought into view", async ({ page }) => {
  await open(page, "/tax/advance-tax" + AD);
  await quick(page, "Short-term", "5,00,000");
  await page.getByTestId("tax-first-cta").click();
  const res = page.getByTestId("tax-result");
  await expect(res.getByText("Your typed figures")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("tax-instalments").locator("tbody tr")).toHaveCount(4);
  await expect(page.getByTestId("tax-signup")).toBeVisible();
  await expect.poll(() => res.evaluate((e) => Math.round(e.getBoundingClientRect().top)), { timeout: 10_000 }).toBeLessThan(200);
});

test("all four figures are one tap away and are worked out together", async ({ page }) => {
  await open(page, "/tax/advance-tax" + AD);
  await fill(page, { "Short-term gains on shares": "500000", "Long-term gains on shares": "15,00,000", "TDS already paid": "0" });
  await page.getByTestId("tax-first-cta").click();
  await expect(page.getByTestId("tax-result").getByText("Your typed figures")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("tax-instalments").locator("tbody tr")).toHaveCount(4);
});

test("the sample's button still shows its full working: the same ladder in the result", async ({ page }) => {
  await open(page, "/tax/advance-tax" + AD);
  await page.getByTestId("tax-sample-btn").click();
  const rows = page.getByTestId("tax-instalments").locator("tbody tr");
  await expect(rows).toHaveCount(4, { timeout: 30_000 });
  for (const [i, v] of ["₹2,535", "₹7,605", "₹12,675", "₹16,900"].entries()) await expect(rows.nth(i)).toContainText(v);
  await expect(page.getByTestId("tax-signup")).toBeVisible();
});

test("in an app's browser: the calculator and its button in the first screen, the plain note, no file button, no sign-up before the result", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, userAgent: WEBVIEW, isMobile: true, hasTouch: true });
  const page = await ctx.newPage();
  await open(page, "/tax/advance-tax" + AD);
  const note = page.getByTestId("tax-inapp");
  await expect(note).toContainText("app's own browser");
  await expect(note.getByTestId("tax-open-browser")).toHaveAttribute("href", /^intent:\/\/.*stratlab|^intent:\/\/127\.0\.0\.1.*com\.android\.chrome/);
  await expect(note.getByRole("button", { name: "Copy the link" })).toBeVisible();
  await expect(page.getByTestId("tax-upload")).toBeVisible();          // (changed on purpose, calc136: the broker-file button is for every visitor; the note says the app's browser may not pick files)
  const go = page.getByTestId("tax-first-cta");
  await expect(go).toBeInViewport({ ratio: 1 });
  expect((await go.boundingBox())!.y + 44, "with room to spare for wider fonts").toBeLessThan(844 - 60);
  await expect(page.getByTestId("tax-signup")).toHaveCount(0);
  await quick(page, "F&O", "300000");
  await go.click();
  const res = page.getByTestId("tax-result");
  await expect(res).toBeVisible({ timeout: 30_000 });
  await expect(res.getByText("Your typed figures")).toBeVisible();
  await expect(page.getByTestId("tax-instalments").locator("tbody tr")).toHaveCount(4);
  await expect(page.getByTestId("tax-signup")).toBeVisible();
  await ctx.close();
});

test("typed numbers that are not numbers, or none at all, get a plain message and send nothing", async ({ page }) => {
  await open(page, "/tax/advance-tax");
  let sent = 0;
  // (changed on purpose, calc179: the example's own answer, asked for on load, is not a send of what was typed; anything else still counts)
  const example = JSON.stringify({ stcg: 200000, ltcg: 0, business: 0, tds: 0, other: 1000000 });
  page.on("request", (r) => { if (r.url().includes("/public/tax-tryout/typed") && r.postData() !== example) sent += 1; });
  await page.getByTestId("tax-first-cta").click();
  await expect(page.getByRole("alert")).toContainText("this year's gains");
  await page.getByTestId("tax-quick").fill("lots");
  await page.getByTestId("tax-first-cta").click();
  // (changed on purpose, Release 225: the box itself says how to type an amount; the button's line says which box can't be read)
  await expect(page.getByTestId("tax-box-bad")).toContainText("Type an amount in rupees, like 2500000, 25 lakh or 1.2 cr");
  await expect(page.getByRole("alert")).toContainText("no amount we can read");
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
  await quick(page, "Short-term", "500000");
  await page.getByTestId("tax-first-cta").click();
  await expect.poll(() => said.join("\n"), { timeout: 20_000 }).toContain("tax_first_cta");
  await expect.poll(() => said.join("\n"), { timeout: 20_000 }).toMatch(/tax_tryout_run[\s\S]*"kind":"typed"|"kind":"typed"[\s\S]*tax_tryout_run/);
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
  await page.getByTestId("tax-sample-btn").click();      // (changed on purpose, calc134: the sample has its own button now)
  await expect(page.getByTestId("tax-signup")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("tax-next")).toContainText("₹699");
  await expect(page.getByTestId("tax-next")).toContainText("₹1,999");
  const [dl] = await Promise.all([page.waitForEvent("download"), page.getByTestId("tax-calendar").click()]);
  expect(dl.suggestedFilename()).toBe("advance-tax-15-march.ics");
  const text = await (await import("node:fs/promises")).readFile((await dl.path())!, "utf8");
  expect(text).toContain("BEGIN:VCALENDAR");
  expect(text).toContain("DTSTART;VALUE=DATE:2027");
});
