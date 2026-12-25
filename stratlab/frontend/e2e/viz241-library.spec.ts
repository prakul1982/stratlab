import { expect, test } from "@playwright/test";
import { open, sane } from "./pages-kit";

// Release 241, the Strategy library: every rule against holding on one scale, the whole filter bar over it, the table with everything it had below.
test("the picture draws every rule against holding, and one bar of filters drives it and the table", async ({ page }) => {
  const errors = await open(page, "/library", "Strategy library");
  const rows = page.getByTestId("lib-rows"), bar = page.getByTestId("filter-bar"), table = page.getByRole("table", { name: "Strategies" }).locator("tbody tr:not(.k-detail-row)");
  await expect(rows).toBeVisible({ timeout: 30_000 });
  const n = await table.count();
  expect(n).toBeGreaterThanOrEqual(10);
  await expect(rows.getByRole("listitem")).toHaveCount(Number(await rows.getAttribute("data-n")));
  await expect(page.getByTestId("lib-picture").getByRole("heading", { level: 2 })).toContainText(/beat simply holding/);
  for (const f of ["Market", "Result", "Whose", "Against holding", "Trades", "Candles", "Sort by"]) await expect(bar.getByLabel(f, { exact: true })).toBeAttached();
  // each filter moves the picture and the table together, and is in the address
  for (const [f, v] of [["Against holding", "behind"], ["Trades", "long"], ["Market", "US"]] as const) {
    await bar.getByLabel(f, { exact: true }).selectOption(v);
    await expect(page).toHaveURL(new RegExp(v));
    await expect.poll(async () => (await table.count()) - (await rows.getByRole("listitem").count())).toBe(0);
  }
  expect(await table.count()).toBeLessThan(n);
  await bar.getByRole("button", { name: "Reset" }).click();
  await expect(table).toHaveCount(n, { timeout: 20_000 });
  await bar.getByLabel("Search the library").fill("golden");
  await expect.poll(() => table.count(), { timeout: 20_000 }).toBeLessThan(n);
  await bar.getByRole("button", { name: "Reset" }).click();
  await expect(table).toHaveCount(n, { timeout: 20_000 });
  // a rule says its figures, and pressing it goes to its row, which has its rules and the Copy button
  const first = rows.getByRole("button").first(), id = await first.getAttribute("data-id");
  await first.focus();
  await expect(page.locator(".lib-tip")).toContainText("After costs");
  await first.click();
  const row = page.locator(`tr[data-lib="${id}"]`);
  await expect(row).toBeInViewport();
  await row.getByRole("button", { name: /Rules and details/ }).click();
  await expect(page.locator("tr.k-detail-row").first().getByText("Buy when").first()).toBeVisible();
  await expect(row.getByRole("button", { name: /^Copy and re-test/ })).toBeVisible();
  await expect(page.getByTestId("lib-list-notes")).toBeVisible();
  await sane(page, errors);
});
