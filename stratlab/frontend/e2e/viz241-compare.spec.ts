import { expect, test } from "@playwright/test";
import { open, sane } from "./pages-kit";

// Release 241, Compare: never a ready pair. Boxes to put companies in and a "?" outline until two are there, then their figures facing each other.
test("no pair is ready: two boxes and a quiet question mark until two companies are chosen", async ({ page }) => {
  const errors = await open(page, "/research/compare/deck", "Compare companies, page by page");
  const picks = page.getByTestId("compare-picks"), ghost = page.getByTestId("compare-ghost");
  await expect(ghost).toBeVisible();
  await expect(ghost).toContainText("?");
  await expect(picks.getByRole("textbox").or(picks.getByRole("combobox"))).toHaveCount(2);
  await expect(page.getByTestId("compare-bars")).toHaveCount(0);
  await picks.getByRole("textbox").or(picks.getByRole("combobox")).first().fill("INFY");
  await page.getByRole("option").filter({ hasText: "INFY" }).first().click();
  await expect(page).toHaveURL(/symbols=INFY/);
  await expect(ghost, "one company is not yet a comparison").toBeVisible();
  await sane(page, errors);
});

test("two companies face each other figure by figure, with their prices, the downloads and the pages below", async ({ page }) => {
  const errors = await open(page, "/research/compare/deck?symbols=TCS,INFY", "Compare companies, page by page");
  const card = page.getByTestId("compare-picture"), bars = page.getByTestId("compare-bars");
  await expect(bars).toBeVisible({ timeout: 60_000 });
  await expect(page.getByTestId("compare-ghost")).toHaveCount(0);
  await expect(bars.getByRole("row", { name: /Return on capital|Net profit margin|Sales growth|P\/E/ }).first()).toBeVisible();
  const n = Number(await bars.getAttribute("data-n"));
  expect(n).toBeGreaterThanOrEqual(5);
  // every figure at once, and the picture's own choices kept in the address
  await card.getByLabel("Figures", { exact: true }).selectOption("all");
  await expect.poll(async () => Number(await bars.getAttribute("data-n"))).toBeGreaterThanOrEqual(n);
  await expect(page).toHaveURL(/show=all/);
  await card.getByLabel("Order", { exact: true }).selectOption("gap");
  await expect(page).toHaveURL(/order=gap/);
  await expect(card.getByTestId("compare-lines").locator("svg")).toBeVisible({ timeout: 60_000 });
  await card.getByLabel("Share price over").selectOption("5y");
  await expect(page).toHaveURL(/over=5y/);
  const down = page.waitForEvent("download");
  await card.getByRole("button", { name: /figures drawn/ }).click();
  expect((await down).suggestedFilename()).toMatch(/compare-TCS-INFY-figures.*\.csv$/i);
  // what the page had: both files, the way to the two-company read, the market, and room for more companies
  await expect(page.getByTestId("compare-pdf")).toBeVisible();
  await expect(page.getByTestId("compare-pptx")).toBeVisible();
  await expect(page.getByTestId("compare-to-two")).toBeVisible();
  await expect(page.getByTestId("filter-bar").getByLabel("Market", { exact: true })).toHaveValue("IN");
  await sane(page, errors);
  await card.getByRole("button", { name: /^Remove / }).first().click();
  await expect(page.getByTestId("compare-ghost")).toBeVisible();
  await expect(page).toHaveURL(/symbols=INFY/);
});

test("four companies stand side by side", async ({ page }) => {
  const errors = await open(page, "/research/compare/deck?symbols=TCS,INFY,WIPRO,HCLTECH", "Compare companies, page by page");
  await expect(page.getByTestId("compare-bars")).toBeVisible({ timeout: 90_000 });
  await expect(page.getByTestId("compare-bars").getByRole("columnheader")).toHaveCount(5);
  await sane(page, errors);
});
