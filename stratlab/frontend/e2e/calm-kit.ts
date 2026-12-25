import { expect, type Page } from "@playwright/test";

// The calm rule on the picture pages (Release 241): a page's tables are closed rows in "The figures behind it", the filters used less are behind "More
// filters", each filter set is a chip, and a choice with fixed steps ends with "Custom…". What the specs of those pages press.

/** Opens one row of "The figures behind it" (its id), if it is shut, and gives the row. */
export async function openRow(page: Page, id: string) {
  const row = page.getByTestId("behind").locator(`li[id="${id}"]`);
  await expect(row).toBeVisible();
  if ((await row.getAttribute("data-open")) == null) await row.locator(".behind-open").click();
  await expect(row).toHaveAttribute("data-open", "");
  return row;
}
/** Opens the panel of the filters used less, if it is shut. */
export async function moreFilters(page: Page) {
  if (await page.getByTestId("more-filters").count()) return;
  await page.getByRole("button", { name: /^More filters/ }).click();
  await expect(page.getByTestId("more-filters")).toBeVisible();
}
/** "Custom…" on a drop-down: types the values and applies them. */
export async function typeCustom(page: Page, testId: string, from: string, to = "") {
  const pick = page.getByTestId(testId);
  await pick.selectOption({ label: "Custom…" });
  const box = page.locator(".viz-custom");
  await expect(box).toBeVisible();
  const inputs = box.locator("input");
  if (from) await inputs.nth(0).fill(from);
  if (to) await inputs.nth(1).fill(to);
  await box.getByRole("button", { name: "Apply" }).click();
}
/** Every filter back to its default, by the one Clear at the end of the chips. */
export const clearFilters = (page: Page) => page.getByTestId("filter-chips").getByRole("button", { name: "Clear", exact: true }).click();
