import { expect, test } from "@playwright/test";
import { open, sane } from "./pages-kit";

// Release 241, Positioning: who is bought and who is sold over every stored day, and the nearest options, over everything the page had. One bar of filters drives the picture and the tables.
test("the picture draws the days and the strikes, and the filters drive it and the tables below", async ({ page }) => {
  const errors = await open(page, "/trade/positioning", "Positioning");
  const pic = page.getByTestId("pos-picture"), bar = page.getByTestId("filter-bar"), lines = page.getByTestId("pos-lines"), strikes = page.getByTestId("strikes-picture");
  await expect(lines.locator("path").first()).toBeVisible({ timeout: 30_000 });
  await expect(strikes.locator("rect").first()).toBeVisible({ timeout: 30_000 });
  await expect(pic.getByRole("heading", { level: 2 })).toContainText("Foreign funds:");
  await expect(pic.getByTestId("figure-strip")).toHaveCount(2);
  await expect(pic).toContainText("Max pain");
  // the contracts the page is about: the participant table under the picture follows the same filter, and the other way round
  await bar.getByLabel("Contracts on").selectOption("stk");
  await expect(pic).toContainText(/Stock futures/);
  await expect(page.getByRole("radio", { name: "Stock F&O" })).toBeChecked();
  await expect(page).toHaveURL(/seg=stk/);
  await page.getByRole("radio", { name: "Index F&O" }).click();
  await expect(bar.getByLabel("Contracts on")).toHaveValue("idx");
  await bar.getByLabel("Count").selectOption("vol");
  await expect(page.getByRole("radiogroup").getByRole("radio", { name: "Volume" }).first()).toBeChecked();
  // the option chain and what is drawn at each strike: the picture and the chain's own card together
  await bar.getByLabel("Option chain").selectOption("BANKNIFTY");
  await expect(strikes).toHaveAttribute("data-name", "BANKNIFTY", { timeout: 30_000 });
  await expect(page.getByTestId("chain-facts")).toContainText(/spot 5[45],\d{3}/, { timeout: 30_000 });
  await bar.getByLabel("At each strike").selectOption("vol");
  await expect(page.getByTestId("chain-facts").getByRole("radio", { name: "Volume" })).toBeChecked();
  await expect(page.getByTestId("chain-facts").getByRole("columnheader", { name: "Call OI" })).toBeVisible();      // every strike's figures, nothing to press for them
  await bar.getByRole("button", { name: "Reset" }).click();
  await expect(bar.getByLabel("Option chain")).toHaveValue("NIFTY");
  // the picture's own choices, and the days as a file
  const n = Number(await lines.getAttribute("data-n"));
  await pic.getByLabel("Show", { exact: true }).selectOption("net");
  await expect(pic).toContainText(/bought less sold/i);
  await pic.getByLabel("Period").selectOption({ index: 1 });
  await expect.poll(async () => Number(await lines.getAttribute("data-n"))).toBeLessThanOrEqual(n);
  const [file] = await Promise.all([page.waitForEvent("download"), pic.getByRole("button", { name: /Download/ }).click()]);
  expect(file.suggestedFilename()).toMatch(/^stratlab-.*\.csv$/);
  // every card the page had
  for (const t of ["India VIX", "History"]) await expect(page.getByRole("heading", { name: t, exact: true }).first()).toBeVisible();
  for (const id of ["part-table", "pcr-table", "chain-facts", "history-source", "chain-history-source"]) await expect(page.getByTestId(id).first()).toBeVisible({ timeout: 30_000 });
  await sane(page, errors);
});
