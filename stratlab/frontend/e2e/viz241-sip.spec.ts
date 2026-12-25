import { expect, test } from "@playwright/test";
import { open, sane } from "./pages-kit";

// Release 241, Test a SIP: the page opens with a SIP worked out and drawn, its settings over it as drop-downs that run it again, and the whole form and
// every result table below.
test("a SIP is drawn on opening, a setting over it runs it again, and the form and results are below", async ({ page }) => {
  test.setTimeout(150_000);
  const errors = await open(page, "/money/sip-test", "Test a SIP");
  const pic = page.getByTestId("sip-picture"), title = page.getByTestId("sip-title"), bar = page.getByTestId("filter-bar");
  await expect(title).toBeVisible({ timeout: 90_000 });
  await expect(pic.getByRole("img", { name: "The SIP's value and the money put in, over time" })).toBeVisible();
  const was = await title.innerText();
  await expect(bar.getByRole("button", { name: /^Into/ })).toBeVisible();
  for (const f of ["Each time", "Repeats", "For", "Raised a year", "On dips"]) await expect(bar.getByLabel(f, { exact: true })).toBeAttached();
  await bar.getByLabel("Each time", { exact: true }).selectOption("25000");
  await expect.poll(() => title.innerText(), { timeout: 60_000 }).not.toBe(was);
  await expect(page).toHaveURL(/amount=25000/);
  await expect(page.getByLabel("Amount each time (₹)"), "the form below says the same").toHaveValue("25000");
  await expect(pic.getByTestId("figure-strip")).toContainText("You gained");
  // the form, whole
  for (const l of ["How often", "Years", "Step-up a year (%)", "Dip rule"]) await expect(page.locator("#sip-form").getByLabel(l)).toBeVisible();
  await expect(page.locator("#sip-form").getByRole("button", { name: "Run the test" })).toBeVisible();
  // the results, whole
  const res = page.getByRole("region", { name: "What the SIP did" });
  for (const t of ["Side by side", "Each stock or ETF", "The SIP's value and the money put in, by date"]) await expect(res.getByRole("table", { name: t })).toBeVisible();
  await expect(res.getByRole("region", { name: "Every start month" }).getByText("Lowest XIRR")).toBeVisible();
  await expect(res.getByTestId("sip-words")).toContainText("₹25,000");
  await sane(page, errors);
});
