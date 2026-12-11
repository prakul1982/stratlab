import { expect, test, type Page } from "@playwright/test";

// one160 (owner, 9 Dec: the ad's visitors read the first screen, scrolled 18% on average and never pressed the calculator's button): the one
// box answers as it is typed in, right under it, from the server's own sum; the button then offers the full working.
const HEADLINE = "Advance tax due 15 December: see what your share sales owe";

async function open(page: Page) {
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.goto("/tax/advance-tax?utm_source=facebook&utm_campaign=adv-tax-dec");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(HEADLINE, { timeout: 30_000 });
}

test("typing one number shows the 15 Dec amount under the box, without a tap, on the first screen; the button then offers the full working", async ({ page }) => {
  const calls: string[] = [];
  page.on("request", (r) => { if (r.url().includes("/public/tax-tryout/typed")) calls.push(r.postData() ?? ""); });
  await open(page);
  const answer = page.getByTestId("tax-instant");
  await expect(answer).toHaveCount(0);
  await page.getByTestId("tax-quick").pressSequentially("500000", { delay: 40 });
  await expect(answer).toContainText(/Due by .+: ₹[\d,]+/, { timeout: 15_000 });
  await expect(answer).toContainText(/of ₹[\d,]+ for the year/);
  await expect(answer).toBeInViewport();
  // (changed on purpose, calc179: the box starts with the example, whose answer is asked for once on load; the typing replaces it and is asked
  // for on its own, still once the typing paused)
  expect(JSON.parse(calls[0])).toEqual({ stcg: 200000, ltcg: 0, business: 0, tds: 0, other: 1000000 });
  expect(calls.length - 1, "asked once the typing paused, not on every key").toBeLessThanOrEqual(2);
  expect(JSON.parse(calls[calls.length - 1])).toMatchObject({ stcg: 500000, ltcg: 0, business: 0 });
  await expect(page.getByTestId("tax-first-cta")).toHaveText("See the full working");
  await expect(page.getByTestId("tax-result")).toHaveCount(0);           // the full result still waits for the button
  await page.getByTestId("tax-first-cta").click();
  await expect(page.getByTestId("tax-result")).toBeVisible({ timeout: 15_000 });
});

test("a small figure says no advance tax is due; the kind picked is the one asked for; clearing the box clears the answer", async ({ page }) => {
  const calls: string[] = [];
  page.on("request", (r) => { if (r.url().includes("/public/tax-tryout/typed")) calls.push(r.postData() ?? ""); });
  await open(page);
  await page.getByTestId("tax-typed").getByRole("radio", { name: "Long-term", exact: true }).click();
  await page.getByTestId("tax-quick").fill("90000");
  const answer = page.getByTestId("tax-instant");
  await expect(answer).toContainText("No advance tax due", { timeout: 15_000 });
  expect(JSON.parse(calls[calls.length - 1])).toMatchObject({ ltcg: 90000, stcg: 0 });
  await page.getByTestId("tax-quick").fill("");
  await expect(answer).toHaveCount(0);
  await expect(page.getByTestId("tax-first-cta")).toHaveText("Show my 15 Dec amount");
});
