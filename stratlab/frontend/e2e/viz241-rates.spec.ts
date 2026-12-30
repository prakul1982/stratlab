import { expect, test } from "@playwright/test";
import { open, sane } from "./pages-kit";
import { boxOpen } from "./calm-kit";

// Release 241, Rates: what is kept of each rate after tax, on top; the filters drive the picture, the deposits and the two tables, which a press opens.
test("what you keep of each rate is drawn, and the filters move the picture and the tables together", async ({ page }) => {
  const errors = await open(page, "/money/rates", "Rates and your yield after tax");
  const bars = page.getByTestId("rates-bars"), bar = page.getByTestId("filter-bar");
  await expect(bars).toBeVisible({ timeout: 30_000 });
  const n = Number(await bars.getAttribute("data-n"));
  expect(n).toBeGreaterThanOrEqual(6);
  await expect(bars.getByRole("listitem")).toHaveCount(n);
  for (const f of ["Your tax rate", "Kind", "Tax on it", "Quoted", "Order"]) await expect(bar.getByLabel(f, { exact: true })).toBeAttached();
  const market = page.getByRole("table", { name: "Market rates" }), small = page.getByRole("table", { name: "Small savings rates" });
  // (changed on purpose, 30 Dec 2026, Rates as approved: the two tables are behind boxes under the chart, one open at a time)
  await boxOpen(page, "market");
  await expect(market).toBeVisible();
  // a bar goes to its own row
  await bars.locator('[data-key^="gs"]').first().click();
  await expect(market).toBeVisible();
  await expect(page).toHaveURL(/open=market/);
  await boxOpen(page, "small");
  await expect(small).toBeVisible();
  // a higher tax rate keeps less of a taxed rate, in the picture and in the table
  await bar.getByLabel("Your tax rate", { exact: true }).selectOption("0");
  const fd = small.locator("tbody tr").filter({ hasText: "Senior Citizen" }).first(), before = await fd.innerText();
  await bar.getByLabel("Your tax rate", { exact: true }).selectOption("30");
  await expect.poll(() => fd.innerText()).not.toBe(before);
  // tax-free ones only
  await bar.getByLabel("Tax on it", { exact: true }).selectOption("free");
  await expect.poll(async () => Number(await bars.getAttribute("data-n"))).toBeLessThan(n);
  await expect(small.locator("tbody tr").filter({ hasText: "Public Provident Fund" })).toBeVisible();
  await expect(small.locator("tbody tr").filter({ hasText: "Senior Citizen" })).toHaveCount(0);
  await expect(page).toHaveURL(/treat=free/);
  await expect(page.getByTestId("filter-chips")).toContainText("Tax free");
  await bar.getByRole("button", { name: "Clear" }).click();
  await expect.poll(async () => Number(await bars.getAttribute("data-n"))).toBe(n);
  // any tax rate and any rates typed (Custom)
  await bar.getByLabel("Your tax rate", { exact: true }).selectOption("custom");
  await bar.getByRole("textbox", { name: /^Your tax rate/ }).fill("42.5");
  await bar.getByRole("button", { name: "Apply" }).click();
  await expect(page.getByText(/After-tax figures use 42.5%: the rate you typed/)).toBeVisible();
  await expect(page).toHaveURL(/tax=c%3A42.5|tax=c:42.5/);
  await bar.getByLabel("Quoted", { exact: true }).selectOption("custom");
  await bar.getByRole("textbox", { name: /^Quoted/ }).first().fill("7");
  await bar.getByRole("textbox", { name: /^Quoted/ }).nth(1).fill("7.5");
  await bar.getByRole("button", { name: "Apply" }).click();
  await expect(page.getByTestId("filter-chips")).toContainText("7% to 7.5%");
  await expect.poll(async () => Number(await bars.getAttribute("data-n"))).toBeLessThan(n);
  await bar.getByRole("button", { name: "Clear" }).click();
  // the rest of the page
  await expect(page.getByTestId("rates-deposits")).toContainText("Your deposits");
  await boxOpen(page, "how");
  await expect(page.locator("#how")).toContainText("TDS");
  for (const t of ["Bonds, bills, repo", "Small savings"]) await expect(page.locator("main").getByText(t).first()).toBeAttached();
  await sane(page, errors);
});
