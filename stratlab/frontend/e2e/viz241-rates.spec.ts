import { expect, test } from "@playwright/test";
import { open, sane } from "./pages-kit";

// Release 241, Rates: what is kept of each rate after tax, on top; the filters drive the picture and the three tables, all still on show.
test("what you keep of each rate is drawn, and the filters move the picture and the tables together", async ({ page }) => {
  const errors = await open(page, "/money/rates", "Rates and your yield after tax");
  const bars = page.getByTestId("rates-bars"), bar = page.getByTestId("filter-bar");
  await expect(bars).toBeVisible({ timeout: 30_000 });
  const n = Number(await bars.getAttribute("data-n"));
  expect(n).toBeGreaterThanOrEqual(6);
  await expect(bars.getByRole("listitem")).toHaveCount(n);
  for (const f of ["Your tax rate", "Kind", "Tax on it", "Quoted", "Order"]) await expect(bar.getByLabel(f, { exact: true })).toBeAttached();
  const market = page.getByRole("table", { name: "Market rates" }), small = page.getByRole("table", { name: "Small savings rates" });
  await expect(market).toBeVisible();
  await expect(small).toBeVisible();
  // a higher tax rate keeps less of a taxed rate, in the picture and in the table
  await bar.getByLabel("Your tax rate").selectOption("0");
  const fd = small.locator("tbody tr").filter({ hasText: "Senior Citizen" }).first(), before = await fd.innerText();
  await bar.getByLabel("Your tax rate").selectOption("30");
  await expect.poll(() => fd.innerText()).not.toBe(before);
  // tax-free ones only
  await bar.getByLabel("Tax on it").selectOption("free");
  await expect.poll(async () => Number(await bars.getAttribute("data-n"))).toBeLessThan(n);
  await expect(small.locator("tbody tr").filter({ hasText: "Public Provident Fund" })).toBeVisible();
  await expect(small.locator("tbody tr").filter({ hasText: "Senior Citizen" })).toHaveCount(0);
  await expect(page).toHaveURL(/treat=free/);
  await bar.getByRole("button", { name: "Reset" }).click();
  await expect.poll(async () => Number(await bars.getAttribute("data-n"))).toBe(n);
  // a bar goes to its row
  await bars.getByRole("button").first().click();
  await expect(page.locator("tr[data-rate]").first()).toBeAttached();
  // the rest of the page
  await expect(page.getByRole("group", { name: "Tax rate" }).or(page.getByRole("radiogroup", { name: "Tax rate" }))).toBeVisible();
  for (const t of ["Treasury bills, government bonds and the repo rate", "Small savings"]) await expect(page.locator("main").getByText(t).first()).toBeAttached();
  await sane(page, errors);
});
