import { expect, test } from "@playwright/test";
import { open, sane, screenGroup, screenLimit, screenList } from "./pages-kit";

// Release 241, the Screener: every match as a circle over the table, a slider over where the companies sit for each figure, every choice a drop-down in one bar.
test("the picture draws every match, and one set of filters drives it and the list", async ({ page }) => {
  const errors = await open(page, "/research/screens?region=IN", "Screener");
  await expect(page.getByText(/20 of 20 companies match/)).toBeVisible({ timeout: 30_000 });
  const pic = page.getByTestId("screen-picture"), dots = pic.locator("circle.viz-pt");
  // every match is a circle, or counted in the note as having no figure to place it by (which companies have a year of prices is another spec's doing)
  await expect(dots.first()).toBeVisible();
  const all = await dots.count();
  expect(all).toBeGreaterThanOrEqual(18);
  if (all < 20) await expect(page.getByTestId("screen-picture-note")).toContainText(`${20 - all} without one of the two figures`);
  // every filter there was, a subject at a time: the choices and all 18 figures
  const bar = page.getByTestId("filter-bar"), count = { ranges: 0 };
  for (const [g, choices] of [["Sector, size and price", ["Sector", "Company size"]], ["Growth", []], ["Profitability", []], ["Valuation", []], ["Debt", []], ["Ownership", ["Promoter or insider bought"]], ["Trend", ["Stage"]], ["Red flags", ["Recent red-flag filings", "Exchange surveillance"]]] as [string, string[]][]) {
    const panel = await screenGroup(page, g);
    await expect(panel).toBeVisible();
    for (const f of choices) await expect(bar.getByRole("button", { name: new RegExp(`^${f} ?(Any|Every|Either)`) })).toBeVisible();
    count.ranges += await panel.locator("[data-range]").count();        // (its own panel, 30 Dec 2026: the one before it may still be closing)
  }
  expect(count.ranges).toBe(18);
  await expect(page.getByRole("radio", { name: "Formula" })).toBeVisible();                // the formula, in plain view
  // a stage narrows the title's count and the picture, and is a chip that takes it off again
  await screenGroup(page, "Trend");
  await bar.getByRole("button", { name: /^Stage/ }).click();
  await page.getByRole("dialog", { name: "Stage" }).getByRole("checkbox", { name: /Stage 2/ }).check();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("heading", { name: "5 of 20 companies match" })).toBeVisible();      // (changed on purpose, the redesign, picture 58, 30 Dec 2026: the count heads the picture, under the page's name)
  await expect(dots).toHaveCount(5);
  await expect(page).toHaveURL(/stage/);
  await page.getByRole("button", { name: "Remove Stage" }).click();
  await expect(dots).toHaveCount(all);
  // a handle and the typed boxes act on the picture alike
  await screenGroup(page, "Sector, size and price");
  const slide = page.getByLabel("1-year price change, lowest kept");
  await slide.focus();
  for (let i = 0; i < 40; i++) await page.keyboard.press("ArrowRight");
  await expect.poll(() => dots.count()).toBeLessThan(all);
  await screenLimit(page, "1-year price change", "at least", "0");
  await expect(slide).not.toHaveValue("0");
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear" }).click();
  await expect(page.getByTestId("filter-chips")).toHaveCount(0);
  // what places and colours the circles is the person's, in the address and kept for the next visit
  await page.getByLabel("Up", { exact: true }).selectOption("roe");
  await page.getByLabel("Colour by").selectOption("stage");
  await expect(page.getByLabel("Up", { exact: true })).toHaveValue("roe");
  await expect(page).toHaveURL(/y=roe/);
  await expect(pic.locator("circle.s2").first()).toBeAttached();
  await page.goto("/research/screens?region=IN");
  await expect(page.getByLabel("Up", { exact: true })).toHaveValue("roe", { timeout: 30_000 });
  // a circle says its figures
  await dots.first().dispatchEvent("click");
  await expect(pic.locator(".viz-tip")).toContainText("Market value");
  // the list in the picture's place, never under it as well; its CSV holds what it shows
  await screenList(page);
  await expect(page.locator(".screens-table tbody tr")).toHaveCount(20);
  await expect(pic).toHaveCount(0);
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: /Download CSV: Companies that match/ }).click()]);
  expect(file.suggestedFilename()).toMatch(/^stratlab-screen-results/);
  await sane(page, errors);
});

// Release 245: an added period's boxes opened by themselves while its picture was on its way, and went, with what was being typed, when it landed
test("an added period keeps its place while its picture is read, and boxes opened to type in stay open", async ({ page }) => {
  let land = () => {};
  const held = new Promise<void>((r) => { land = r; });
  await page.route(/\/spread\?.*d45/, async (route) => { await held; await route.continue(); });
  const errors = await open(page, "/research/screens?region=IN", "Screener");
  await expect(page.getByText(/20 of 20 companies match/)).toBeVisible({ timeout: 30_000 });
  await screenGroup(page, "Sector, size and price");
  await page.getByLabel("Add a price change over the last", { exact: true }).selectOption("custom");
  await page.getByLabel("Add a price change over the last, days (days)").fill("45");
  await page.getByRole("button", { name: "Apply" }).click();
  const row = page.locator('[data-range="chg_d45"]'), box = page.getByLabel("45-day change: at least", { exact: true });
  await expect(row.locator(".viz-slide")).toBeVisible();
  await expect(box).toHaveCount(0);
  await row.getByRole("button", { name: /Type the limits$/ }).click();
  await box.fill("1");
  land();
  await expect(row.getByRole("slider").first()).toBeVisible();
  await expect(box).toHaveValue("1");
  await sane(page, errors);
});

// "Custom…" (the owner: "people can input whatever they want to"): the price change over any days, a filter, a column, a sort and a measure of the picture alike
test("a price change over the reader's own days filters, places, sorts and is a column; days that aren't held are said so", async ({ page }) => {
  const errors = await open(page, "/research/screens?region=IN", "Screener");
  await expect(page.getByText(/20 of 20 companies match/)).toBeVisible({ timeout: 30_000 });
  await screenGroup(page, "Sector, size and price");
  await page.getByLabel("Add a price change over the last", { exact: true }).selectOption("custom");
  await page.getByLabel("Add a price change over the last, days (days)").fill("45");
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page.locator('[data-range="chg_d45"]')).toBeVisible();
  await expect(page.getByTestId("filter-chips")).toContainText("45-day change");
  await screenLimit(page, "45-day change", "at least", "0");
  await expect(page.getByTestId("filter-chips")).toContainText("45-day change 0% or more");
  const left = Number((await page.getByRole("heading", { name: /companies match$/ }).innerText()).split(" ")[0]);
  await expect.poll(async () => Number((await page.getByRole("heading", { name: /companies match$/ }).innerText()).split(" ")[0])).toBeLessThan(20);
  expect(left).toBeGreaterThan(0);
  // two dates, from the picture's own "Up"; outside the days held it says which are, and changes nothing
  await page.getByLabel("Up", { exact: true }).selectOption("custom");
  const newest = Date.parse(`${(await page.getByText(/^Anything from .* to \d/).innerText()).replace(/^.* to (.*)\.$/, "$1")} UTC`);
  await page.getByRole("textbox", { name: "Up, from" }).fill("1 Jan 2020");
  await page.getByRole("textbox", { name: "Up, to" }).fill("1 Mar 2020");
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page.getByText(/Pick a day from \d+ \w+ \d{4}/)).toBeVisible();
  const day = (n: number) => { const d = new Date(newest - n * 86_400_000); return `${d.getUTCDate()} ${d.toLocaleString("en-GB", { month: "short", timeZone: "UTC" }).slice(0, 3)} ${d.getUTCFullYear()}`; };
  await page.getByRole("textbox", { name: "Up, from" }).fill(day(200));
  await page.getByRole("textbox", { name: "Up, to" }).fill(day(20));
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/y=chg_\d{8}_\d{8}/);
  await expect(page.getByTestId("screen-picture").locator("circle.viz-pt").first()).toBeVisible();
  // both are columns of the list, and it sorts by one
  await screenList(page);
  await expect(page.getByLabel("Sort by").locator("option", { hasText: "45-day change" })).toHaveCount(1);
  await page.getByLabel("Sort by").selectOption("chg_d45");
  const shown = await page.locator(".screens-table tbody tr").evaluateAll((trs) => trs.map((t) => (t as HTMLElement).innerText));
  expect(shown.length).toBeGreaterThan(0);
  await expect(page.locator(".screens-table thead")).toContainText("45-day change");
  // a cross takes the period away everywhere
  await page.getByRole("button", { name: "Remove 45-day change" }).first().click();
  await expect(page.locator(".screens-table thead")).not.toContainText("45-day change");
  await sane(page, errors);
});
