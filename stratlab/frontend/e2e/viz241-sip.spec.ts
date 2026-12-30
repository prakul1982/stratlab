import { expect, test } from "@playwright/test";
import { open, sane } from "./pages-kit";

// Release 241, Test a SIP: the page opens with a SIP worked out and drawn, its settings over it as drop-downs that run it again, the whole form in one
// part and every result table in another.
test("a SIP is drawn on opening, a setting over it runs it again, and the form and results are below", async ({ page }) => {
  test.setTimeout(150_000);
  const errors = await open(page, "/money/sip-test", "Test a SIP");
  const pic = page.getByTestId("sip-picture"), title = page.getByTestId("sip-title"), bar = page.getByTestId("filter-bar");
  await expect(title).toBeVisible({ timeout: 90_000 });
  await expect(pic.getByRole("img", { name: "The SIP's value and the money put in, over time" })).toBeVisible();
  const was = await title.innerText();
  await expect(bar.getByRole("button", { name: /^Into/ })).toBeVisible();
  for (const f of ["Each time", "Repeats", "For", "Raised a year"]) await expect(bar.getByLabel(f, { exact: true })).toBeAttached();
  await bar.getByLabel("Each time", { exact: true }).selectOption("25000");
  await expect.poll(() => title.innerText(), { timeout: 60_000 }).not.toBe(was);
  await expect(page).toHaveURL(/amount=25000/);
  await bar.getByRole("button", { name: /^Into/ }).click();                 // opens the form at its search
  await expect(page.locator("#sip-form").getByPlaceholder(/Search a stock or ETF/)).toBeFocused();
  await expect(page.getByLabel("Amount each time (₹)"), "the form below says the same").toHaveValue("25000");
  await expect(pic.getByTestId("figure-strip")).toContainText("You gained");
  // the form, whole
  for (const l of ["How often", "Years", "Step-up a year (%)", "Dip rule"]) await expect(page.locator("#sip-form").getByLabel(l, { exact: true })).toBeVisible();
  await expect(page.locator("#sip-form").getByRole("button", { name: "Run the test" })).toBeVisible();
  // any amount, and any two days, typed (Custom)
  await bar.getByLabel("Each time", { exact: true }).selectOption("custom");
  await bar.getByRole("textbox", { name: /^Each time/ }).fill("12345");
  await bar.getByRole("button", { name: "Apply" }).click();
  await expect(title).toContainText("₹12,345 a month", { timeout: 60_000 });
  await expect(page.getByTestId("filter-chips")).toContainText("₹12,345");
  await bar.getByRole("button", { name: "Remove Each time" }).click();
  await expect(title).toContainText("₹10,000 a month", { timeout: 60_000 });
  // the results, whole
  // (changed on purpose, 30 Dec 2026, Test a SIP as approved: the results stand open as boxes, each table is behind its button and three parts are boxes that open)
  const res = page.getByRole("region", { name: "What the SIP did" });
  for (const id of ["sip-ways", "sip-hold"]) await page.getByTestId(id).getByRole("button", { name: "As a table" }).click();
  await res.locator('[data-row="days"]').click();
  for (const t of ["Side by side", "Each stock or ETF", "The SIP's value and the money put in, by date"]) await expect(res.getByRole("table", { name: t })).toBeVisible();
  await expect(res.getByRole("list", { name: "Every start month, in figures" })).toContainText(/Lowest.*a year/s);
  await res.locator('[data-row="rule"]').click();
  await expect(res.getByTestId("sip-words")).toContainText("₹10,000");
  await sane(page, errors);
});
