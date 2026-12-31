import { expect, test, type Page } from "@playwright/test";
import { gunzipSync } from "node:zlib";

// tax122: the advance-tax landing for a paid ad (/tax/advance-tax, also /tax). A visitor with no account tries a broker's file or the sample and
// sees the gains, the exemption, the F&O and intraday income, the tax estimate and the advance tax by each date; then the way in. Nothing is stored.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const FIX = new URL("../../backend/tests/fixtures/tradebooks/", import.meta.url).pathname;
const HEADLINE = "Advance tax due 15 December: see what your share sales owe";

async function open(page: Page, path: string, config = "") {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  if (config) await page.route("**/config.js", (r) => r.fulfill({ contentType: "application/javascript", body: config }));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" || host === "demo.supabase.co" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(HEADLINE, { timeout: 30_000 });
  return errors;
}

test("the page: the brief's headline and line, the way to try a file on the first screen, the trust line, nothing sideways", async ({ page }) => {
  const errors = await open(page, "/tax/advance-tax");
  await page.getByTestId("tax-files").locator("summary").click();   // (changed on purpose, 30 Dec 2026, the overhaul: which files work is a box under the page's questions, one press away)
  await page.getByText("Upload your broker's tax P&L or tradebook (Zerodha, Groww, Upstox, Angel One…)").scrollIntoViewIfNeeded();   // (changed on purpose, conv129: the line is under the buttons now)
  await expect(page.getByText("Upload your broker's tax P&L or tradebook (Zerodha, Groww, Upstox, Angel One…)")).toBeVisible();
  // (changed on purpose, conv129: the buttons are now "See how this is worked out" first and "Use my own file" second, under the sample ladder)
  await expect(page.getByTestId("tax-upload")).toHaveText("Upload Zerodha, Groww, Upstox or Angel One P&L");   // (changed on purpose, calc136: the broker-file button is its own row under the calculator)
  await page.getByRole("button", { name: "See how this is worked out" }).scrollIntoViewIfNeeded();
  await expect(page.getByRole("button", { name: "See how this is worked out" })).toBeInViewport();
  await expect(page.getByTestId("tax-trust")).toHaveText("Your file is read in memory and not kept unless you sign in and save it.");
  await expect(page.getByText("Estimates from the rules in the Income-tax Act, 2025, which applies from FY 2026-27; check with your CA.")).toBeVisible();
  await expect(page.getByRole("group", { name: "Advance tax on share sales, in short" }).locator("details")).toHaveCount(6);   // (changed on purpose, 30 Dec 2026, the overhaul: the five questions and the files, each a box)
  await expect(page).toHaveTitle("Advance tax on share sales: what you owe by 15 Dec · StratLab");
  await expect(page.locator('link[rel="canonical"]')).toHaveAttribute("href", "https://stratlab.studio/tax/advance-tax");
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  expect(await page.locator("main").innerText()).not.toMatch(/\b(you should|buy now|accumulate|recommend\w*|tips?|invest\w*|returns|profits?)\b/i);
  expect(errors).toEqual([]);
});

test("/tax is the same page, and says /tax/advance-tax is its address", async ({ page }) => {
  await open(page, "/tax");
  await expect(page.locator('link[rel="canonical"]')).toHaveAttribute("href", "https://stratlab.studio/tax/advance-tax");
});

test("See a sample: the summary and the instalments with no sign-in, labelled as a sample, then the sign-up step with reminders unticked", async ({ page }) => {
  await open(page, "/tax/advance-tax");
  await expect(page.getByTestId("tax-signup")).toHaveCount(0);
  await page.getByRole("button", { name: "See how this is worked out" }).click();
  const res = page.getByTestId("tax-result");
  await expect(res).toBeVisible({ timeout: 30_000 });
  await expect(res.getByText("Sample · made-up numbers")).toBeVisible();
  await expect(res.getByRole("heading", { level: 2 })).toContainText(/Advance tax by \d+ \w+ \d{4}: ₹[\d,]+/);
  const rows = page.getByTestId("tax-instalments").locator("tbody tr");
  await expect(rows).toHaveCount(4);
  await expect(rows.nth(2)).toContainText("15 Dec");
  await expect(rows.nth(2)).toContainText("75%");
  await expect(rows.nth(3)).toContainText("15 Mar");
  await expect(rows.nth(3)).toContainText("100%");
  for (const k of ["Short-term capital gains", "Long-term capital gains", "Exemption used", "Long-term gains after the exemption", "Intraday income", "F&O income, after charges", "Estimated tax for"])
    await expect(res.getByText(k, { exact: false }).first()).toBeVisible();
  await expect(res).toContainText("₹1,25,000");
  const su = page.getByTestId("tax-signup");
  await expect(su).toBeVisible();
  await expect(su.getByRole("checkbox")).not.toBeChecked();
  await expect(su).toContainText("Basic");
  await expect(su.getByRole("button", { name: "Continue with Google" })).toBeVisible();
  // nothing about the visit is kept in the browser by the try-out
  expect(await page.evaluate(() => Object.keys(localStorage).filter((k) => /tax|trade|upload/i.test(k)))).toEqual([]);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
});

test("a broker's file is read with no sign-in and the result says which broker's it was", async ({ page }) => {
  await open(page, "/tax/advance-tax");
  await page.getByTestId("tax-file").setInputFiles(FIX + "zerodha_tax_pnl.xlsx");
  const res = page.getByTestId("tax-result");
  await expect(res).toBeVisible({ timeout: 30_000 });
  await expect(res.getByText(/Zerodha file/)).toBeVisible();
  await expect(page.getByTestId("tax-instalments").locator("tbody tr")).toHaveCount(4);
  await expect(page.getByTestId("tax-signup")).toBeVisible();
});

test("a file that is not a tax file gets a plain message, not a result", async ({ page }) => {
  await open(page, "/tax/advance-tax");
  await page.getByTestId("tax-file").setInputFiles({ name: "notes.csv", mimeType: "text/csv", buffer: Buffer.from("hello,world\n1,2\n") });
  await expect(page.getByRole("alert")).toContainText(/couldn't|No sales|isn't|doesn't|Use the tax P&L/i, { timeout: 30_000 });
  await expect(page.getByTestId("tax-result")).toHaveCount(0);
});

test("a file over 5 MB is turned down before it is sent", async ({ page }) => {
  await open(page, "/tax/advance-tax");
  let sent = 0;
  // the file's own address, /public/tax-tryout: the page works out its example at /typed as it opens, which on a slow machine came after the heading and was
  // counted as the file (31 Dec 2026). And nothing of the file's size goes anywhere else.
  page.on("request", (r) => { if (new URL(r.url()).pathname === "/public/tax-tryout" || (r.postDataBuffer()?.length ?? 0) > 1_000_000) sent += 1; });
  await page.getByTestId("tax-file").setInputFiles({ name: "big.csv", mimeType: "text/csv", buffer: Buffer.alloc(5 * 1024 * 1024 + 10, 97) });
  await expect(page.getByRole("alert")).toContainText("larger than 5 MB");
  expect(sent).toBe(0);
});

test("the sign-up step: a ticked reminder box sends the visitor to Tax tools' advance tax tab; unticked, to the tax report", async ({ page }) => {
  await page.route("https://demo.supabase.co/**", (r) => r.fulfill({ status: 204, body: "" }));
  await open(page, "/tax/advance-tax");
  await page.getByRole("button", { name: "See how this is worked out" }).click();
  const su = page.getByTestId("tax-signup");
  await expect(su).toBeVisible({ timeout: 30_000 });
  await su.getByRole("button", { name: "Continue with Google" }).click();
  await expect.poll(() => page.evaluate(() => localStorage.getItem("stratlab.next")), { timeout: 10_000 }).toContain("/tax-report");
  await su.getByRole("checkbox").check();
  await su.getByRole("button", { name: "Continue with Google" }).click();
  await expect.poll(() => page.evaluate(() => localStorage.getItem("stratlab.next")), { timeout: 10_000 }).toContain("/money/tax-tools?tab=advance&remind=1");
});

test("with analytics on: tax_landing_view, tax_tryout_run and tax_signup, with the ad's utm words and Meta's click id kept", async ({ browser }) => {
  const ctx = await browser.newContext();
  const page = await ctx.newPage();
  await page.addInitScript(() => {
    Object.defineProperty(Navigator.prototype, "webdriver", { get: () => false });
    Object.defineProperty(Navigator.prototype, "userAgentData", { get: () => undefined });
    Object.defineProperty(Navigator.prototype, "userAgent", { get: () => "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0 Safari/537.36" });
    const send = navigator.sendBeacon.bind(navigator);
    navigator.sendBeacon = (url, data) => {
      if (data instanceof Blob) void data.text().then((t) => {
        let words = t;
        try { words = atob(decodeURIComponent(t.replace(/^data=/, ""))); } catch { /* not base64 */ }
        console.log(`beacon ${words}`);
      });
      return send(url, data);
    };
  });
  const said: string[] = [];
  ctx.on("request", (r) => {
    if (!/posthog/i.test(r.url())) return;
    const buf = r.postDataBuffer();
    if (buf) { try { said.push(gunzipSync(buf).toString("utf8")); } catch { said.push(buf.toString("utf8")); } }
  });
  page.on("console", (m) => { if (m.text().startsWith("beacon ")) said.push(m.text()); });
  await page.route("https://demo.supabase.co/**", (r) => r.fulfill({ status: 204, body: "" }));
  await open(page, "/tax/advance-tax?utm_source=facebook&utm_medium=paid_social&utm_campaign=adv-tax-dec&fbclid=IwAR0test",
    `window.STRATLAB_CONFIG = {API_BASE:"${API}",SUPABASE_URL:"https://demo.supabase.co",SUPABASE_ANON_KEY:"demo",POSTHOG_KEY:"phc_test"};`);
  await expect.poll(() => said.join("\n"), { timeout: 20_000 }).toContain("tax_landing_view");
  expect(said.join("\n")).toMatch(/"source":"facebook"/);
  expect(said.join("\n")).toMatch(/"medium":"paid_social"/);
  expect(said.join("\n")).toMatch(/"campaign":"adv-tax-dec"/);
  expect(new URL(page.url()).searchParams.get("fbclid"), "the click id stays in the address").toBe("IwAR0test");
  await page.getByRole("button", { name: "See how this is worked out" }).click();
  await expect.poll(() => said.join("\n"), { timeout: 20_000 }).toContain("tax_tryout_run");
  await expect(page.getByTestId("tax-signup")).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Continue with Google" }).click();
  await expect.poll(() => said.join("\n"), { timeout: 20_000 }).toContain("tax_signup");
  await ctx.close();
});

test("with only Meta's click id, the source is fbclid", async ({ browser }) => {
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
  await open(page, "/tax?fbclid=IwAR0test", `window.STRATLAB_CONFIG = {API_BASE:"${API}",SUPABASE_URL:"https://demo.supabase.co",SUPABASE_ANON_KEY:"demo",POSTHOG_KEY:"phc_test"};`);
  await expect.poll(() => said.join("\n"), { timeout: 20_000 }).toMatch(/tax_landing_view[\s\S]*"source":"fbclid"|"source":"fbclid"[\s\S]*tax_landing_view/);
  await ctx.close();
});

test("the landing JS budget: the page is its own lazy chunk, under the landing's 450 KB, and loads no sign-in library or app until someone signs in", async ({ page }) => {
  const js: { url: string; size: number }[] = [];
  page.on("response", async (r) => { if (/\.js(\?|$)/.test(r.url()) && r.ok()) js.push({ url: r.url(), size: (await r.body().catch(() => Buffer.alloc(0))).length }); });
  await open(page, "/tax/advance-tax");
  await page.waitForLoadState("networkidle");
  const total = js.reduce((a, b) => a + b.size, 0);
  expect(total, `${Math.round(total / 1024)} KB: ${js.map((j) => j.url.split("/").pop()).join(", ")}`).toBeLessThan(450 * 1024);
  expect(js.some((j) => /\/TaxLanding-/.test(j.url)), "the page's own chunk").toBe(true);
  expect(js.some((j) => /\/(auth|account|main|Login)-/.test(j.url)), "the sign-in library, the app or the landing page's code came with it").toBe(false);
  expect(js.some((j) => /\/TaxReportPage-|\/TaxToolsPage-/.test(j.url))).toBe(false);
});

// tax195 (live 15-18 Dec: the page said "due 15 December" after that day): the page names the next due date by the calendar as it draws. The
// browser's day moves to 18 Dec 2026 here (the fake world's server stays at 28 Oct, so nothing the server works out is checked): 15 March.
test("tax195: on 18 Dec the page names the next due date, 15 March: headline, title, calculator, 234C line, sample and reminder line", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.clock.install({ time: new Date("2026-12-18T10:00:00+05:30") });
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" || host === "demo.supabase.co" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.goto("/tax/advance-tax");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Advance tax due 15 March: see what your share sales owe", { timeout: 30_000 });
  await expect(page).toHaveTitle("Advance tax on share sales: what you owe by 15 Mar · StratLab");
  await expect(page.locator('meta[name="description"]')).toHaveAttribute("content", /the advance tax due by 15 March\.$/);
  await expect(page.getByTestId("tax-typed").getByRole("heading", { name: "Your 15 Mar amount, from one number" })).toBeVisible();
  await expect(page.getByTestId("tax-first-cta")).toHaveText("Show my 15 Mar amount");
  await expect(page.getByTestId("tax-miss")).toHaveText("Miss 15 Mar and section 425 (234C before) adds 1% a month on the shortfall: ₹169 on the sample below.");
  await expect(page.getByTestId("tax-sample-next")).toHaveText("Next due 15 Mar: ₹16,900");
  await expect(page.locator('.txl-ladder tr[data-next="1"] th')).toContainText("15 Mar");   // (changed on purpose, 30 Dec 2026, the overhaul: the date's tile stands before it)
  await expect(page.getByTestId("tax-sample-ladder")).toContainText("FY 2026-27");
  await expect(page.getByTestId("tax-remind-form")).toContainText("A week before and the day before 15 Mar, 15 Jun, 15 Sep and 15 Dec.");
  expect(await page.locator(".txl-hero").innerText()).not.toMatch(/due 15 December|Your 15 Dec|Miss 15 Dec|Next due 15 Dec/);
  expect(errors).toEqual([]);
});
