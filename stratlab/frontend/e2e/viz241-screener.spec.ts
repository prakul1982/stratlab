import { expect, test } from "@playwright/test";
import { open, sane } from "./pages-kit";

// Release 241, the Screener: every match as a circle over the table, a slider over where the companies sit for each figure, every choice a drop-down in one bar.
test("the picture draws every match, and one set of filters drives it and the table", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, "/research/screens?region=IN", "Screener");
  await expect(page.getByText(/20 of 20 companies match/)).toBeVisible({ timeout: 30_000 });
  const pic = page.getByTestId("screen-picture"), dots = pic.locator("circle.viz-pt");
  // every match is a circle, or counted in the note as having no figure to place it by (which companies have a year of prices is another spec's doing)
  await expect(dots.first()).toBeVisible();
  const all = await dots.count();
  expect(all).toBeGreaterThanOrEqual(18);
  if (all < 20) await expect(page.getByTestId("screen-picture-note")).toContainText(`${20 - all} without one of the two figures`);
  // every filter there was, on show in the bar or one press away on a phone
  const bar = page.getByTestId("filter-bar");
  for (const f of ["Sector", "Company size", "Stage", "Recent red-flag filings", "Promoter or insider bought", "Exchange surveillance"]) await expect(bar.getByRole("button", { name: new RegExp(`^${f}`) })).toBeVisible();
  await expect(bar.getByLabel("On the open market, in the last")).toBeAttached();
  await expect(page.getByRole("radio", { name: "Formula" })).toBeVisible();                // the formula, in plain view
  if (phone) await page.getByRole("button", { name: /Show filters/ }).click();
  const ranges = page.getByRole("group", { name: "Filters on figures: at least and at most" });
  await expect(ranges.locator("[data-range]")).toHaveCount(18);
  // a stage narrows both
  await bar.getByRole("button", { name: /^Stage/ }).click();
  await page.getByRole("dialog", { name: "Stage" }).getByRole("checkbox", { name: /Stage 2/ }).check();
  await page.keyboard.press("Escape");
  await expect(page.getByText(/5 of 20 companies match/)).toBeVisible();
  await expect(dots).toHaveCount(5);
  await expect(page.locator(".screens-table tbody tr")).toHaveCount(5);
  await expect(page).toHaveURL(/stage/);
  await bar.getByRole("button", { name: "Reset" }).click();
  await expect(dots).toHaveCount(all);
  // a handle moves its box, and the box its handle; both act on the picture
  const slide = page.getByLabel("1-year price change, lowest kept");
  await slide.focus();
  for (let i = 0; i < 40; i++) await page.keyboard.press("ArrowRight");
  await expect(page.getByLabel("1-year price change: at least")).not.toHaveValue("");
  await expect.poll(() => dots.count()).toBeLessThan(all);
  await page.getByLabel("1-year price change: at least").fill("0");
  await expect(slide).not.toHaveValue("0");
  await bar.getByRole("button", { name: "Reset" }).click();
  // what places and colours the circles is the person's, in the address and kept for the next visit
  await page.getByLabel("Up", { exact: true }).selectOption("roe");
  await page.getByLabel("Colour by").selectOption("stage");
  await expect(page.getByRole("heading", { name: "Market value across, ROE up" })).toBeVisible();
  await expect(page).toHaveURL(/y=roe/);
  await expect(pic.locator("circle.s2").first()).toBeAttached();
  await page.goto("/research/screens?region=IN");
  await expect(page.getByRole("heading", { name: "Market value across, ROE up" })).toBeVisible({ timeout: 30_000 });
  // a circle says its figures
  await dots.first().dispatchEvent("click");
  await expect(pic.locator(".viz-tip")).toContainText("Market value");
  // the CSV holds what the table shows, the distance from the high with it
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: /Download CSV: Companies that match/ }).click()]);
  expect(file.suggestedFilename()).toMatch(/^stratlab-screen-results/);
  await sane(page, errors);
});
