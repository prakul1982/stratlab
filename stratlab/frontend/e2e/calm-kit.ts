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
/** "Custom…" on a period: gives the whole of what is held, as the box itself says it, and the two days in its words. */
export async function typeHeld(page: Page, testId: string): Promise<[string, string]> {
  await page.getByTestId(testId).selectOption({ label: "Custom…" });
  const box = page.locator(".viz-custom"), held = (await box.locator(".k-note").innerText()).match(/Anything from (.+) to (.+)\./)!;
  for (const i of [0, 1]) await box.locator("input").nth(i).fill(held[i + 1]);
  await box.getByRole("button", { name: "Apply" }).click();
  await expect(box).toHaveCount(0);
  return [held[1], held[2]];
}
// My Holdings (Release 246): the picture first, the positions behind the switch, and with holdings the import and the add by hand are boxes
// under their buttons in the title row (an empty account has both forms on the page itself).
export const holdingsList = async (page: Page) => {
  const list = page.getByRole("radiogroup", { name: "Show my holdings as" }).getByRole("radio", { name: "List" });
  await expect(list).toBeVisible({ timeout: 30_000 });
  if (await page.locator(".pop-box").count()) await page.keyboard.press("Escape");          // a box still open for the next stock stands over the page
  await list.click();
  await expect(page.getByRole("table", { name: "Positions" })).toBeVisible();
};
/** Opens "Import a file" (or "Add a stock") if it is shut, and gives the box. */
export const holdingsBox = async (page: Page, which: "import" | "add") => {
  const box = page.getByRole("group", { name: which === "import" ? "Import from your broker" : "Add a stock by hand" });
  if (!(await box.count())) await page.getByTestId(`holdings-${which}`).click();
  await expect(box).toBeVisible();
  return box;
};
