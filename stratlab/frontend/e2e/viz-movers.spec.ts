import { expect, test, type Page } from "@playwright/test";
import { open, sane, sessionAs } from "./pages-kit";

// Release 241, Movers: the picture of every company leads the page, and everything the page had before stays under it: the six lists, the
// facts line, the table with its CSV, the market, the group and the smallest market value. Every filter works on the picture and the table
// together, is kept in the address, and one Reset clears them.
const pic = (p: Page) => p.getByTestId("mv-picture").locator("svg");
const marks = async (p: Page) => Number(await pic(p).getAttribute("data-n"));
const rows = (p: Page) => p.getByTestId("movers").locator("tbody tr");
const count = (p: Page) => p.getByTestId("mv-count");

test("the picture draws every company, with the six that rose and fell most and the day in figures", async ({ page }) => {
  const errors = await open(page, "/invest/movers?region=IN", "Closes of");
  await expect(pic(page)).toBeVisible();
  const n = await marks(page);
  expect(n).toBeGreaterThan(5);
  await expect(count(page)).toContainText(/of \d+ companies/);
  await expect(page.getByTestId("mv-lead")).toContainText("the largest move of the day");
  await expect(page.getByTestId("mv-most").getByRole("list", { name: "The six that rose most" }).getByRole("listitem").first()).toBeVisible();
  for (const f of ["Rose", "Fell", "Volume spikes", "New 52-week highs", "New 52-week lows"]) await expect(page.getByTestId("mv-card").getByText(f, { exact: true })).toBeVisible();
  // a mark says its full facts and opens its company
  const b = (await pic(page).boundingBox())!, dot = pic(page).locator(".viz-dotm circle").first();
  const x = Number(await dot.getAttribute("cx")), y = Number(await dot.getAttribute("cy"));
  await pic(page).scrollIntoViewIfNeeded();
  // a computer's click opens it at once; on a phone the first press shows the facts, the second opens the page
  if (b.width >= 420) await pic(page).click({ position: { x, y } });
  else {
    await pic(page).tap({ position: { x, y } });
    await expect(page.getByTestId("viz-tip")).toContainText("Volume against its average");
    await expect(page.getByTestId("viz-tip")).toContainText("Market value");
    await sane(page, errors);
    await pic(page).tap({ position: { x, y } });
  }
  await expect(page).toHaveURL(/\/research\/IN\/[A-Z0-9&-]+/);
});

test("every filter drives the picture and the table together, stays in the address, and Reset clears them", async ({ page }) => {
  const errors = await open(page, "/invest/movers?region=IN&list=traded", "Closes of");
  const all = await marks(page), traded = async () => Number((await page.getByTestId("mv-facts").innerText()).replace(/,/g, "").match(/(\d+) compan/)![1]);
  expect(await traded()).toBe(all);
  await page.getByTestId("mv-move").selectOption({ label: "Rose" });
  await expect.poll(() => marks(page)).toBeLessThan(all);
  await expect.poll(traded).toBe(await marks(page));
  await expect(page).toHaveURL(/mv=up/);
  await expect(page.getByTestId("mv-facts")).toContainText("under these filters");
  await page.reload();
  await expect(pic(page)).toBeVisible();
  expect(await marks(page)).toBeLessThan(all);
  await page.getByRole("button", { name: /^Reset/ }).click();
  await expect.poll(() => marks(page)).toBe(all);
  await expect(page).toHaveURL(/list=traded/);              // the list is not a filter
  // the sectors, several at once
  await page.getByTestId("mv-sectors").locator("summary").click();
  await page.getByTestId("mv-sectors").getByRole("checkbox").first().check();
  await page.keyboard.press("Escape");
  await expect.poll(() => marks(page)).toBeLessThan(all);
  await page.getByRole("button", { name: /^Reset/ }).click();
  // a company by name, the period, the volume, the 52 weeks and the smallest market value
  await page.getByTestId("mv-find").fill("reliance");
  await expect.poll(() => marks(page)).toBe(1);
  await expect(rows(page)).toHaveCount(1);
  await page.getByTestId("mv-find").fill("");
  await page.getByTestId("mv-period").selectOption({ label: "1 month" });
  await expect(page.getByTestId("mv-card").getByRole("heading", { name: /^Move over 1 month against volume/ })).toBeVisible();
  await expect(page).toHaveURL(/p=1m/);
  for (const [id, label] of [["mv-vol", "Above its average"], ["mv-wk", "New high"]] as const) {
    await page.getByTestId(id).selectOption({ label });
    await expect.poll(() => marks(page)).toBeLessThan(all);
    await page.getByTestId(id).selectOption({ label: "Any" });
  }
  await page.getByLabel("Smallest market value").selectOption({ index: 4 });
  await expect(page).toHaveURL(/min=100000/);
  await sane(page, errors);
  // another market starts with its own groups and sizes
  await page.getByRole("radio", { name: "$ United States" }).click();
  await expect(page.getByTestId("movers").getByRole("heading", { name: /^S&P 500: / })).toBeVisible();
  await expect(page).not.toHaveURL(/min=/);
  await expect(page.getByLabel("Smallest market value")).toHaveValue("");
});

test("the picture's own choices, the table's columns and its order", async ({ page }, info) => {
  const errors = await open(page, "/invest/movers?region=IN", "Closes of");
  for (const [id, label, words] of [["mv-y", "Value traded", "Height: the value traded"], ["mv-y", "Market value", "Height: market value"], ["mv-y", "Distance from the 52-week high", "52-week high"]] as const) {
    await page.getByTestId(id).selectOption({ label });
    await expect(page.locator(".mv-how")).toContainText(words);
    expect(await marks(page)).toBeGreaterThan(0);
  }
  await page.getByTestId("mv-c").selectOption({ label: "Volume above its average" });
  await expect(pic(page).locator(".viz-dotm.up")).toHaveCount(0);
  await page.getByTestId("mv-r").selectOption({ label: "All the same" });
  await expect(page).toHaveURL(/r=same/);
  if (info.project.name === "desktop") {
    await page.getByTestId("mv-cols").locator("summary").click();
    await page.getByTestId("mv-cols").getByLabel("1 year").check();
    await page.keyboard.press("Escape");
    await expect(page.getByTestId("movers").getByRole("columnheader", { name: /1 year/ })).toBeVisible();
    await page.getByTestId("movers").getByRole("columnheader", { name: /Market value/ }).getByRole("button").click();
    await expect(page.getByTestId("movers").getByRole("columnheader", { name: /Market value/ })).toHaveAttribute("aria-sort", "descending");
    const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: /^Download CSV: NIFTY 500: Gainers/ }).click()]);
    const text = await (await import("node:fs/promises")).readFile((await file.path())!, "utf8");
    expect(text).toContain("1 year (%)"); expect(text).toContain("Market value (");
    expect(text.trim().split("\n").length).toBeGreaterThan(1);
  }
  await sane(page, errors);
});

test("Free: the picture of every company, the counts of the day, and no filters", async ({ page }) => {
  const errors = await open(page, "/invest/movers?region=IN&mv=up&list=highs", "Closes of", sessionAs("free-token", "u-free", "free@example.com"));
  expect(await marks(page)).toBeGreaterThan(5);
  for (const id of ["mv-period", "mv-move", "mv-vol", "mv-wk"]) await expect(page.getByTestId(id)).toBeDisabled();
  await expect(page.getByTestId("mv-find")).toHaveCount(0);
  expect(await rows(page).count()).toBeLessThanOrEqual(5);
  await expect(page.getByTestId("mv-y").locator("option")).toHaveCount(3);
  await sane(page, errors);
});
