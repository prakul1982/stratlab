import { expect, type Page } from "@playwright/test";

// The calm rule on the picture pages (Release 241): a page's important figures are cards that are always open and the rest are boxes that open, the filters used less are behind "More
// filters", each filter set is a chip, and a choice with fixed steps ends with "Custom…". What the specs of those pages press.

/** One part under the picture (its id), shown: an important one is always open, another is a box that opens under its row and how the figures are made is a link at the
 * foot. Gives the part. */
export async function openRow(page: Page, id: string) {
  const under = page.getByTestId("behind"), part = under.locator(`[id="${id}"]`), way = under.locator(`[data-row="${id}"]`);
  await expect(part.or(way).first()).toBeAttached({ timeout: 30_000 });
  if (!(await part.count())) await way.click();
  await expect(part).toHaveAttribute("data-open", "");
  return part;
}
/** A box of a page's own row of boxes (Settings' brokers), opened if it is shut. */
export async function boxOpen(page: Page, id: string) {
  const way = page.locator(`main [data-row="${id}"]`);
  await expect(way).toBeVisible({ timeout: 30_000 });
  if ((await way.getAttribute("aria-expanded")) !== "true") await way.click();
  await expect(way).toHaveAttribute("aria-expanded", "true");
}
/** Every part under the picture at once, one under the other: "Show every part" (a page with no boxes shows them already), with how they are made. */
export async function openAll(page: Page) {
  const under = page.getByTestId("behind");
  await expect(under.first()).toBeVisible({ timeout: 30_000 });
  const every = under.getByRole("button", { name: "Show every part" });          // (a page of two sets, a SIP's form and its results, shows both by one press)
  if (await every.count()) { await every.first().click(); await expect(under.getByRole("button", { name: "Back to boxes" }).first()).toBeVisible(); }
  else for (const f of await under.locator(".behind-foot [aria-expanded=false]").all()) await f.click();
}
/** The whole card a part stands in, its line of names and its CSV button with it (a box's opens under it). */
export const cardOf = (page: Page, id: string) => page.getByTestId("behind").locator(`.behind-card[id="${id}"], .kb-panel:has(> [id="${id}"])`);
/** How many lines a part says it has: beside its name, or on its box. */
export const rowCount = (page: Page, id: string) => page.getByTestId("behind").locator(`[id="${id}"] > .behind-bar .behind-n, [data-row="${id}"] .behind-n`);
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
/** A phone's row keeps its first figures and opens with a tap (Release 251): opens the row of `name`, or every row; nothing to do on a computer. */
export const tapRows = async (page: Page, table: string, name?: string) => {
  const rows = page.getByRole("table", { name: table }).getByRole("button", { name: name ? new RegExp(`^Every figure of .*${name}`, "i") : /^Every figure of / });
  for (const b of await rows.all()) if (await b.getAttribute("aria-expanded") === "false") await b.click();
};
/** Opens "Import a file" (or "Add a stock") if it is shut, and gives the box. */
export const holdingsBox = async (page: Page, which: "import" | "add") => {
  const box = page.getByRole("group", { name: which === "import" ? "Import from your broker" : "Add a stock by hand" });
  if (!(await box.count())) await page.getByTestId(`holdings-${which}`).click();
  await expect(box).toBeVisible();
  return box;
};
