import { expect, test, type Page } from "@playwright/test";
import { gunzipSync } from "node:zlib";

// tax165 (771 ad visitors, 0 sign-ups): the one box assumed no other income, so ₹2,00,000 of short-term gains said "No advance tax due" to
// visitors with a salary. A salary box under it (the server then works the gains out on top of the salary, its tax taken as cut as TDS), the
// 7-day trial line in the calculator card, and a sign-up line under a live answer. The fake world's day is 28 Oct 2026: 15 Dec is next.
const HEADLINE = "Advance tax due 15 December: see what your share sales owe";

async function open(page: Page) {
  await page.addInitScript(() => {
    const w = window as unknown as { __moves: number };
    w.__moves = 0;
    new PerformanceObserver((l) => {
      for (const e of l.getEntries() as unknown as { value: number; hadRecentInput: boolean }[]) if (!e.hadRecentInput) w.__moves += e.value;
    }).observe({ type: "layout-shift", buffered: true });
  });
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.goto("/tax/advance-tax?utm_source=facebook&utm_campaign=adv-tax-dec");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(HEADLINE, { timeout: 30_000 });
}
const shifts = (page: Page) => page.evaluate(() => (window as unknown as { __moves: number }).__moves);

test("₹2,00,000 of short-term gains: ₹0 alone with a hint to add a salary; with a ₹15 lakh salary, the 20% plus cess the gains add", async ({ page }) => {
  const calls: string[] = [];
  page.on("request", (r) => { if (r.url().includes("/public/tax-tryout/typed")) calls.push(r.postData() ?? ""); });
  await open(page);
  const answer = page.getByTestId("tax-instant");
  await page.getByTestId("tax-quick").fill("200000");
  await expect(answer).toContainText("No advance tax due", { timeout: 15_000 });
  await expect(page.getByTestId("tax-salary-hint")).toHaveText("Have a salary too? Add it above: the tax on these gains can change.");
  expect(JSON.parse(calls[calls.length - 1])).toMatchObject({ stcg: 200000, other: 0 });
  // the hint is a button: it opens the salary box (one tap away until now) and puts the cursor in it
  const other = page.getByTestId("tax-other");
  await expect(other).toHaveCount(0);
  await expect(page.getByTestId("tax-other-add")).toBeVisible();
  await page.getByTestId("tax-salary-hint").click();
  await expect(other).toBeFocused();
  await expect(page.getByTestId("tax-other-add")).toHaveCount(0);
  await expect(other).toHaveAttribute("inputmode", "decimal");
  await expect(page.getByLabel("Salary and other income this year (optional)")).toBeVisible();
  await other.fill("15,00,000");
  // 20% of ₹2,00,000 plus 4% cess = ₹41,600 for the year; 75% of it by 15 Dec
  await expect(answer).toContainText(/Due by 15 Dec 2026: ₹31,200/, { timeout: 15_000 });
  await expect(answer).toContainText("of ₹41,600 for the year");
  await expect(answer).toContainText("Estimate, not tax advice.");
  await expect(page.getByTestId("tax-salary-hint")).toHaveCount(0);
  expect(JSON.parse(calls[calls.length - 1])).toMatchObject({ stcg: 200000, other: 1500000 });
  // the button's full working says the same, with the salary and its tax in the figures
  await page.getByTestId("tax-first-cta").click();
  const res = page.getByTestId("tax-result");
  await expect(res).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId("tax-instalments").locator("tbody tr").nth(2)).toContainText("₹31,200");
  await expect(res).toContainText("Salary and other income");
  await expect(res).toContainText("already cut as TDS by your employer");
});

test("the trial line is in the calculator card under its button; a live answer brings a sign-up line, gone once the full result shows", async ({ page }) => {
  await open(page);
  const calc = page.getByTestId("tax-typed");
  await expect(page.getByTestId("tax-trial")).toHaveCount(1);
  await expect(calc.getByTestId("tax-trial")).toContainText("7 days");
  const [b, t] = await Promise.all([page.getByTestId("tax-first-cta").boundingBox(), page.getByTestId("tax-trial").boundingBox()]);
  expect(t!.y, "under the button").toBeGreaterThanOrEqual(b!.y + b!.height);
  // (changed on purpose, Release 236: one line, "free, no sign-in", stands between them, so nobody asks whether the answer is what is sold)
  expect(t!.y - (b!.y + b!.height), "right under it, after the line that says it is free").toBeLessThan(44);
  expect(t!.height, "one short line, on a phone too").toBeLessThan(24);
  // the upload row stays in the first screen with the salary box closed (e2e/tax129 holds it to all of it)
  await expect(page.getByTestId("tax-upload")).toBeInViewport({ ratio: 1 });
  await expect(page.getByTestId("tax-instant-signup")).toHaveCount(0);
  await page.getByTestId("tax-quick").pressSequentially("500000", { delay: 30 });
  await expect(page.getByTestId("tax-instant")).toContainText(/Due by .+: ₹[\d,]+/, { timeout: 15_000 });
  const go = page.getByTestId("tax-instant-signup");
  await expect(go).toHaveText("Continue with Google");
  await expect(calc).toContainText("Free account: the full-year schedule, reminders and ITR-ready sheets. 7 days of Pro free, no card.");
  expect(await shifts(page), "the page keeps still (the answer arrives after typing)").toBeLessThan(0.1);
  await page.getByTestId("tax-first-cta").click();
  await expect(page.getByTestId("tax-signup")).toBeVisible({ timeout: 15_000 });
  await expect(go, "not twice: the result's own sign-up card shows").toHaveCount(0);
  await expect(page.getByRole("button", { name: "Continue with Google" })).toHaveCount(1);
  expect(await page.locator("main").innerText()).not.toMatch(/\b(you should|buy now|accumulate|recommend\w*|tips?|invest\w*|returns|profits?)\b/i);
});

test("the instant sign-up button starts Google sign-in back to the tax report", async ({ page }) => {
  await page.route("https://demo.supabase.co/**", (r) => r.fulfill({ status: 204, body: "" }));
  await open(page);
  await page.getByTestId("tax-quick").fill("500000");
  await page.getByTestId("tax-instant-signup").click({ timeout: 15_000 });
  await expect.poll(() => page.evaluate(() => localStorage.getItem("stratlab.next")), { timeout: 10_000 }).toContain("/tax-report");
});

test("the salary button opens the box under the gains box, focused; it stays open; the four-figure grid shows it at once", async ({ page }) => {
  await open(page);
  const add = page.getByTestId("tax-other-add");
  await expect(add).toHaveText("+ Add salary and other income (optional)");
  const [q, a] = await Promise.all([page.getByTestId("tax-quick").boundingBox(), add.boundingBox()]);
  expect(a!.y, "right under the gains box").toBeGreaterThanOrEqual(q!.y + q!.height);
  expect(a!.height, "one line").toBeLessThan(48);
  await add.click();
  const other = page.getByTestId("tax-other");
  await expect(other).toBeFocused();
  await other.fill("900000");
  await other.fill("");
  await page.getByTestId("tax-quick").fill("50000");
  await expect(other, "stays open once opened").toBeVisible();
  await expect(add).toHaveCount(0);
  await page.getByTestId("tax-more").click();
  await expect(page.getByTestId("tax-typed").getByLabel("Salary and other income this year (optional)")).toBeVisible();
  await expect(page.getByTestId("tax-other-add")).toHaveCount(0);
});

test("a negative salary in the four-figure form gets a plain message and sends nothing", async ({ page }) => {
  await open(page);
  // (30 Dec 2026: the page asks once for its own example's answer as it opens; on a busy machine that request came after the count began)
  await page.waitForLoadState("networkidle");
  let sent = 0;
  page.on("request", (r) => { if (r.url().includes("/public/tax-tryout/typed")) sent += 1; });
  await page.getByTestId("tax-more").click();
  const form = page.getByTestId("tax-typed");
  await form.getByLabel("Short-term gains on shares").fill("200000");
  await form.getByLabel("Salary and other income this year (optional)").fill("-5");
  await page.getByTestId("tax-first-cta").click();
  await expect(page.getByRole("alert")).toContainText("Salary and other income can't be below zero.");
  expect(sent).toBe(0);
});

test("with analytics on: tax_input_focus once on the first focus of either box, tax_landing_alive once after 10 s on the page", async ({ browser }) => {
  const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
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
  await page.route("**/config.js", (r) => r.fulfill({ contentType: "application/javascript",
    body: `window.STRATLAB_CONFIG = {API_BASE:"${API}",SUPABASE_URL:"https://demo.supabase.co",SUPABASE_ANON_KEY:"demo",POSTHOG_KEY:"phc_test"};` }));
  await open(page);
  await expect.poll(() => said.join("\n"), { timeout: 20_000 }).toContain("tax_landing_view");
  await page.getByTestId("tax-quick").focus();
  await page.getByTestId("tax-other-add").click();
  await expect(page.getByTestId("tax-other")).toBeFocused();
  await page.getByTestId("tax-quick").focus();
  await expect.poll(() => said.join("\n"), { timeout: 20_000 }).toContain("tax_input_focus");
  await expect.poll(() => said.join("\n"), { timeout: 30_000 }).toContain("tax_landing_alive");
  const all = said.join("\n");
  expect(all.match(/"event":"tax_input_focus"/g) ?? [], "once per page").toHaveLength(1);
  expect(all).toMatch(/"secs":10/);
  expect(all).toMatch(/"campaign":"adv-tax-dec"/);
  await page.waitForTimeout(1500);
  expect(said.join("\n").match(/"event":"tax_landing_alive"/g) ?? []).toHaveLength(1);
  await ctx.close();
});
