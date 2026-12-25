import { expect, test, type Page } from "@playwright/test";
import { gunzipSync } from "node:zlib";

// calc179 (owner, 11 Dec: ~900 ad visitors a week, median stay 2 s, none typed a figure into the one box): the box starts with a typical example
// (₹2 lakh of short-term gains, on a ₹10 lakh salary) and its answer is already under it, from the server's own sum (the live answer's call), so
// the first screen shows a worked answer with no typing. A tap selects the example, so typing replaces it; the example is never sent or kept as
// the visitor's own. The fake world's day is 28 Oct 2026: 15 Dec is next. 20% of ₹2,00,000 plus 4% cess = ₹41,600; 75% of it is ₹31,200.
const HEADLINE = "Advance tax due 15 December: see what your share sales owe";
const AD = "?utm_source=facebook&utm_campaign=adv-tax-dec";
const INSTAGRAM = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 Instagram 340.0.0.22.109 (iPhone14,5; iOS 17_5; en_IN; en; scale=3.00; 1170x2532; 618423104)";
const EXAMPLE_BODY = { stcg: 200000, ltcg: 0, business: 0, tds: 0, other: 1000000 };
const SHOT = process.env.CALC179_SHOT;

async function open(page: Page, path = "/tax/advance-tax" + AD) {
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" || host === "demo.supabase.co" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(HEADLINE, { timeout: 30_000 });
}
const typedCalls = (page: Page) => {
  const calls: Record<string, number>[] = [];
  page.on("request", (r) => { if (r.url().includes("/public/tax-tryout/typed")) calls.push(JSON.parse(r.postData() ?? "{}")); });
  return calls;
};

for (const [name, ua] of [["a phone's browser", undefined], ["Instagram's in-app browser", INSTAGRAM]] as const) {
  test(`390x844, ${name}: the example and its answer show on the first screen with no typing, marked as an example`, async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2, ...(ua ? { userAgent: ua } : {}) });
    const page = await ctx.newPage();
    const calls = typedCalls(page);
    await open(page);
    const box = page.getByTestId("tax-quick");
    await expect(box).toHaveValue("2,00,000");
    await expect(box).toHaveAttribute("data-example", "1");
    await expect(page.getByTestId("tax-example-tag")).toHaveText("Example");
    await expect(page.getByTestId("tax-typed").getByRole("radio", { name: "Short-term", exact: true })).toHaveAttribute("aria-checked", "true");
    const answer = page.getByTestId("tax-example-answer");
    await expect(answer).toContainText("Example: ₹2 lakh short-term gains, ₹10 lakh salary → ₹31,200 due by 15 Dec. Change the number to yours.", { timeout: 15_000 });
    await expect(answer).toContainText("Salary's tax taken as TDS.");
    await expect(answer).toBeInViewport({ ratio: 1 });
    expect((await answer.boundingBox())!.y + (await answer.boundingBox())!.height, "with room to spare for wider fonts").toBeLessThan(844 - 40);
    // the figure is the server's answer for the example, sent as the live answer sends a typed figure
    expect(calls).toEqual([EXAMPLE_BODY]);
    // nothing taken as the visitor's: no live-answer sign-up line, the button still asks for their amount, no salary in the salary box
    await expect(page.getByTestId("tax-instant")).toHaveCount(0);
    await expect(page.getByTestId("tax-instant-signup")).toHaveCount(0);
    await expect(page.getByTestId("tax-first-cta")).toHaveText("Show my 15 Dec amount");
    await expect(page.getByTestId("tax-other")).toHaveCount(0);
    await expect(page.getByTestId("tax-trial")).toHaveText("Optional: every tax tool 7 days free; ₹499 once");
    if (ua) await expect(page.getByTestId("tax-inapp")).toContainText("app's own browser");
    const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
    expect(scroll).toBeLessThanOrEqual(width + 1);
    if (SHOT) await page.screenshot({ path: `${SHOT}-${ua ? "instagram" : "phone"}.png` });
    await ctx.close();
  });
}

test("a tap selects the example, so typing replaces it; the live answer is then the visitor's own, with no example salary", async ({ page }) => {
  const calls = typedCalls(page);
  await open(page);
  await expect(page.getByTestId("tax-example-answer")).toContainText("₹31,200", { timeout: 15_000 });
  const box = page.getByTestId("tax-quick");
  await box.click();
  expect(await box.evaluate((e: HTMLInputElement) => [e.selectionStart, e.selectionEnd]), "the whole example is selected").toEqual([0, "2,00,000".length]);
  await page.keyboard.type("500000", { delay: 40 });
  await expect(box).toHaveValue("500000");
  await expect(box).not.toHaveAttribute("data-example", "1");
  await expect(page.getByTestId("tax-example-tag")).toHaveCount(0);
  await expect(page.getByTestId("tax-example-answer")).toHaveCount(0);
  const answer = page.getByTestId("tax-instant");
  await expect(answer).toContainText(/Due by 15 Dec 2026: ₹[\d,]+/, { timeout: 15_000 });
  expect(calls[0]).toEqual(EXAMPLE_BODY);
  expect(calls.length, "the example, then the visitor's figure once the typing paused").toBeLessThanOrEqual(3);
  expect(calls[calls.length - 1]).toEqual({ stcg: 500000, ltcg: 0, business: 0, tds: 0, other: 0 });
  await expect(page.getByTestId("tax-instant-signup")).toBeVisible();
  await expect(page.getByTestId("tax-first-cta")).toHaveText("See the full working");
  await page.getByTestId("tax-first-cta").click();
  const res = page.getByTestId("tax-result");
  await expect(res.getByText("Your typed figures")).toBeVisible({ timeout: 15_000 });
  await expect(res).not.toContainText("Salary and other income");
  expect(calls[calls.length - 1]).toEqual({ stcg: 500000, ltcg: 0, business: 0, tds: 0, other: 0 });
});

test("the button pressed with the example still in the box asks for the visitor's own figure and works nothing out as theirs", async ({ page }) => {
  const calls = typedCalls(page);
  await open(page);
  await expect(page.getByTestId("tax-example-answer")).toContainText("₹31,200", { timeout: 15_000 });
  await page.getByTestId("tax-first-cta").click();
  await expect(page.getByRole("alert")).toHaveText("That's the example. Type this year's gains, in rupees, like 250000.");
  const box = page.getByTestId("tax-quick");
  await expect(box).toBeFocused();
  expect(await box.evaluate((e: HTMLInputElement) => [e.selectionStart, e.selectionEnd])).toEqual([0, "2,00,000".length]);
  await expect(page.getByTestId("tax-result")).toHaveCount(0);
  await expect(page.getByTestId("tax-signup")).toHaveCount(0);
  expect(calls).toEqual([EXAMPLE_BODY]);
});

test("with the selection lost, a key typed beside the example still replaces it, and a deletion empties the box", async ({ page }) => {
  const calls = typedCalls(page);
  await open(page);
  await expect(page.getByTestId("tax-example-answer")).toContainText("₹31,200", { timeout: 15_000 });
  const box = page.getByTestId("tax-quick");
  const caretAtEnd = async () => {
    await box.focus();
    await page.waitForTimeout(100);              // after the focus's own selection
    await box.evaluate((e: HTMLInputElement) => e.setSelectionRange(e.value.length, e.value.length));
  };
  await caretAtEnd();
  await page.keyboard.type("7");
  await expect(box).toHaveValue("7");
  await page.keyboard.type("00000", { delay: 30 });
  await expect(page.getByTestId("tax-instant")).toContainText(/Due by 15 Dec 2026: ₹[\d,]+/, { timeout: 15_000 });
  expect(calls[calls.length - 1]).toEqual({ stcg: 700000, ltcg: 0, business: 0, tds: 0, other: 0 });
  await page.reload();
  await expect(page.getByTestId("tax-example-answer")).toContainText("₹31,200", { timeout: 15_000 });
  await caretAtEnd();
  await page.keyboard.press("Backspace");
  await expect(box).toHaveValue("");
  await expect(page.getByTestId("tax-example-answer")).toHaveCount(0);
  await expect(page.getByTestId("tax-instant")).toHaveCount(0);
});

test("a kind picked ends the example: the box is emptied for the visitor's own figure", async ({ page }) => {
  await open(page);
  await expect(page.getByTestId("tax-example-answer")).toContainText("₹31,200", { timeout: 15_000 });
  await page.getByTestId("tax-typed").getByRole("radio", { name: "F&O", exact: true }).click();
  const box = page.getByTestId("tax-quick");
  await expect(box).toHaveValue("");
  await expect(box).toBeFocused();
  await expect(page.getByTestId("tax-example-answer")).toHaveCount(0);
  await expect(page.getByTestId("tax-example-tag")).toHaveCount(0);
});

test("with analytics on: tax_example_edit once when the example is changed; tax_instant only for the visitor's own figure", async ({ browser }) => {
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
  await expect(page.getByTestId("tax-example-answer")).toContainText("₹31,200", { timeout: 15_000 });
  await page.waitForTimeout(1500);
  expect(said.join("\n"), "the example's answer is not the visitor's").not.toContain("tax_instant");
  await page.getByTestId("tax-quick").click();
  await page.keyboard.type("600000", { delay: 30 });
  await expect(page.getByTestId("tax-instant")).toContainText(/Due by .+: ₹[\d,]+/, { timeout: 15_000 });
  await expect.poll(() => said.join("\n"), { timeout: 20_000 }).toContain("tax_example_edit");
  await expect.poll(() => said.join("\n"), { timeout: 20_000 }).toContain("tax_instant");
  await expect.poll(() => said.join("\n"), { timeout: 20_000 }).toContain("tax_input_focus");
  const all = said.join("\n");
  expect(all.match(/"event":"tax_example_edit"/g) ?? [], "once per page").toHaveLength(1);
  expect(all).toMatch(/"event":"tax_example_edit"[^}]*"kind":"box"/);
  expect(all).toMatch(/"campaign":"adv-tax-dec"/);
  await ctx.close();
});
