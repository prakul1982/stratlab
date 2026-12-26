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
  await page.getByRole("button", { name: /^Participant-wise open interest/ }).click();          // the page's tables are closed rows under the picture; the filters drive them all the same
  await bar.getByLabel("Contracts", { exact: true }).selectOption("stk fut");
  await expect(pic).toContainText(/Stock futures/);
  await expect(page.getByRole("radio", { name: "Stock F&O" })).toBeChecked();
  await expect(page).toHaveURL(/seg=stk/);
  await page.getByRole("radio", { name: "Index F&O" }).click();
  await expect(bar.getByLabel("Contracts", { exact: true })).toHaveValue("idx fut");
  await bar.getByRole("button", { name: /^More filters/ }).click();
  await bar.getByLabel("Count").selectOption("vol");
  await expect(page.getByRole("radiogroup").getByRole("radio", { name: "Volume" }).first()).toBeChecked();
  // the option chain and what is drawn at each strike: the picture and the chain's own card together
  await bar.getByLabel("Option chain", { exact: true }).selectOption("BANKNIFTY");
  await expect(strikes).toHaveAttribute("data-name", "BANKNIFTY", { timeout: 30_000 });
  await page.getByRole("button", { name: /^Option chain facts/ }).click();
  await expect(page.getByTestId("chain-facts")).toContainText(/spot 5[45],\d{3}/, { timeout: 30_000 });
  await bar.getByLabel("At each strike").selectOption("vol");
  await expect(page.getByTestId("chain-facts").getByRole("radio", { name: "Volume" })).toBeChecked();
  await expect(page.getByTestId("chain-facts").getByRole("columnheader", { name: "Call OI" })).toBeVisible();      // every strike's figures, nothing to press for them
  await expect(page.getByTestId("filter-chips").getByRole("listitem")).toHaveCount(4);                       // the chain, the count, the strikes, and Clear
  await bar.getByRole("button", { name: "Clear" }).click();
  await expect(bar.getByLabel("Option chain", { exact: true })).toHaveValue("NIFTY");
  // the picture's own choices, and the days as a file
  const n = Number(await lines.getAttribute("data-n"));
  await bar.getByLabel("Show", { exact: true }).selectOption("net");
  await expect(pic).toContainText(/bought less sold/i);
  // any two days held ("Custom…"): the lines, the days' own table and its file are those days
  await bar.getByLabel("Period", { exact: true }).selectOption("custom");
  const ends = (await page.getByText(/^Anything from .* to \d/).innerText()).replace(/^Anything from |\.$/g, "").split(" to ").map((d) => Date.parse(`${d} UTC`));
  const day = (t: number) => { const d = new Date(t); return `${d.getUTCDate()} ${d.toLocaleString("en-GB", { month: "short", timeZone: "UTC" }).slice(0, 3)} ${d.getUTCFullYear()}`; }, third = (ends[1] - ends[0]) / 3;
  await page.getByRole("textbox", { name: "Period, from" }).fill(day(ends[0] + third));
  await page.getByRole("textbox", { name: "Period, to" }).fill(day(ends[1] - third));
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page.getByTestId("filter-chips")).toContainText(/Period .* to /);
  await expect.poll(async () => Number(await lines.getAttribute("data-n"))).toBeLessThan(n);
  const kept = Number(await lines.getAttribute("data-n"));
  await page.getByRole("button", { name: /^The days drawn/ }).click();
  await expect(page.getByRole("table", { name: "The days drawn" }).locator("tbody tr")).toHaveCount(kept);
  const [file] = await Promise.all([page.waitForEvent("download"), page.locator("#pos-days").getByRole("button", { name: /CSV|Download/ }).click()]);
  expect(file.suggestedFilename()).toMatch(/^stratlab-.*\.csv$/);
  // every card the page had, a row each
  for (const t of ["India VIX", "FII and DII cash market", "Put-call ratio by index", "History"]) await page.getByTestId("behind").getByRole("button", { name: new RegExp(`^${t}`) }).click();
  await expect(page.getByTestId("vix-figs")).toBeVisible();
  await expect(page.getByTestId("cash-status")).toBeVisible();
  for (const id of ["part-table", "pcr-table", "chain-facts", "history-source", "chain-history-source"]) await expect(page.getByTestId(id).first()).toBeVisible({ timeout: 30_000 });
  await sane(page, errors);
});
