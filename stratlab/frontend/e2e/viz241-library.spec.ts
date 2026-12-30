import { expect, test } from "@playwright/test";
import { open, sane } from "./pages-kit";

// Release 241, the Strategy library: every rule against holding on one scale, or the list with everything it had; one row of filters, the rest under More filters.
test("the picture draws every rule against holding, and one row of filters drives it and the list", async ({ page }) => {
  const errors = await open(page, "/library", "Strategy library");
  const card = page.getByTestId("lib-picture"), rows = page.getByTestId("lib-rows"), bar = page.getByTestId("filter-bar"), chips = page.getByTestId("filter-chips");
  const table = page.getByRole("table", { name: "Strategies" }).locator("tbody tr:not(.k-detail-row)");
  const show = (v: "Picture" | "List") => card.getByRole("radio", { name: v, exact: true }).click();
  await expect(rows).toBeVisible({ timeout: 30_000 });
  await expect(rows.getByRole("listitem")).toHaveCount(Number(await rows.getAttribute("data-n")));
  await expect(page.locator(".calm-head")).toContainText(/beat simply holding/);          // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the count is under the page's title)
  const total = Number((await card.getByRole("status").innerText()).match(/^\d+/)![0]);
  expect(total).toBeGreaterThanOrEqual(10);
  await expect(table).toHaveCount(0);                                       // the list takes the picture's place, never both
  await expect(card.getByLabel("Sort by", { exact: true })).toBeAttached();
  for (const f of ["Market", "Result", "Whose"]) await expect(bar.getByLabel(f, { exact: true })).toBeAttached();
  await bar.getByRole("button", { name: "More filters" }).click();
  for (const f of ["Against holding", "Direction", "Candles", "Worst fall", "Trades made", "Tested over"]) await expect(bar.getByLabel(f, { exact: true })).toBeAttached();
  // each filter leaves the same rules in the picture and the list, is a chip, and is in the address
  let left = total;
  for (const [f, v] of [["Against holding", "behind"], ["Direction", "long"], ["Market", "US"]] as const) {
    await bar.getByLabel(f, { exact: true }).selectOption(v);
    await expect(page).toHaveURL(new RegExp(v));
    await expect(chips).toContainText(f);
    await expect.poll(async () => Number((await card.getByRole("status").innerText()).match(/^\d+/)![0]), { timeout: 20_000 }).toBeLessThanOrEqual(left);
    left = Number((await card.getByRole("status").innerText()).match(/^\d+/)![0]);
  }
  await show("List");
  await expect(rows).toHaveCount(0);
  await expect(table).toHaveCount(left);
  expect(left).toBeLessThan(total);
  await chips.getByRole("button", { name: "Clear" }).click();
  await expect(table).toHaveCount(total, { timeout: 20_000 });              // Clear is the filters' own: the list stays a list
  // any worst fall ("Custom…"): the rows are inside it, and one past what the list holds is answered in words
  await bar.getByLabel("Worst fall", { exact: true }).selectOption("custom");
  await page.getByRole("textbox", { name: "Worst fall, from" }).fill("5");
  await page.getByRole("textbox", { name: "Worst fall, to" }).fill("22.5");
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(chips).toContainText("Worst fall 5% to 22.5%");
  await expect(page).toHaveURL(/fall=c(:|%3A)5\.\.22\.5/);
  for (const t of await table.locator('td[data-label="Worst fall"]').allInnerTexts()) { const v = Math.abs(Number(t.replace(/[^\d.]/g, ""))); expect(v, t).toBeGreaterThanOrEqual(4.95); expect(v, t).toBeLessThanOrEqual(22.55); }
  await chips.getByRole("button", { name: "Remove Worst fall" }).click();
  await bar.getByLabel("Search the library").fill("golden");
  await expect.poll(() => table.count(), { timeout: 20_000 }).toBeLessThan(total);
  await chips.getByRole("button", { name: "Clear" }).click();
  await expect(table).toHaveCount(total, { timeout: 20_000 });
  const [file] = await Promise.all([page.waitForEvent("download"), card.getByRole("button", { name: /Download/ }).click()]);
  expect(file.suggestedFilename()).toMatch(/strategy-library.*\.csv$/);
  // a rule says its figures
  await show("Picture");
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: a pressed rule opens where it stands, with the rules, every other figure and the Copy button; its figures were a note by the pointer)
  const first = rows.locator("li").first(), press = first.locator("button").first(), id = await press.getAttribute("data-id");
  await expect(press).toHaveAccessibleName(/after costs, buy and hold/);
  await press.click();
  await expect(press).toHaveAttribute("aria-expanded", "true");
  for (const words of ["Buys when", "The checks", "By", "Tested "]) await expect(first.locator(`[id="lib-${id}"]`)).toContainText(words);
  await expect(first.getByRole("button", { name: /^Copy and re-test/ })).toBeVisible();
  await rows.locator("li button[aria-expanded=false]").first().click();
  await expect(rows.locator("li[data-open]")).toHaveCount(1);
  // how the figures are made is behind the title's (i)
  await page.getByRole("button", { name: "About the library" }).click();
  await expect(page.getByTestId("lib-list-notes")).toBeVisible();
  await expect(page.getByTestId("lib-list-notes")).toContainText("totals after costs");
  await sane(page, errors);
});
