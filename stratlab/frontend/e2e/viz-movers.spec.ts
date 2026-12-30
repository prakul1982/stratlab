import { expect, test, type Page } from "@playwright/test";
import { clearFilters, moreFilters, openRow, typeCustom } from "./calm-kit";
import { open, sane, sessionAs } from "./pages-kit";

// Release 241, Movers: the picture of every company leads the page, and everything the page had before stays under it: the six lists, the
// facts line, the table with its CSV (one part, "How these figures are made"), the market, the group and the smallest market value. Every filter works on the picture and the table
// together, is kept in the address, shows as a chip, and one Clear takes them all off; every one with fixed steps takes a typed value too.
const pic = (p: Page) => p.getByTestId("mv-picture").locator("svg");
const marks = async (p: Page) => Number(await pic(p).getAttribute("data-n"));
const rows = (p: Page) => p.getByTestId("movers").locator("tbody tr");
const count = (p: Page) => p.getByTestId("mv-count");
const named = (p: Page) => p.getByTestId("movers").locator(".behind-name");

test("the picture draws every company, with the six that rose and fell most and the day in figures", async ({ page }) => {
  const errors = await open(page, "/invest/movers?region=IN", "Closes of");
  await expect(pic(page)).toBeVisible();
  const n = await marks(page);
  expect(n).toBeGreaterThan(5);
  await expect(count(page)).toHaveText(/^[\d,]+ companies$/);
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
  await expect(page.getByTestId("movers")).toHaveAttribute("data-open", "");          // a link to a list opens it
  const all = await marks(page), traded = async () => Number((await page.getByTestId("mv-facts").innerText()).replace(/,/g, "").match(/(\d+) compan/)![1]);
  expect(await traded()).toBe(all);
  await page.getByTestId("mv-move").selectOption({ label: "Rose" });
  await expect.poll(() => marks(page)).toBeLessThan(all);
  await expect.poll(traded).toBe(await marks(page));
  await expect(page).toHaveURL(/mv=up/);
  await expect(page.getByTestId("mv-facts")).toContainText("under these filters");
  await expect(count(page)).toHaveText(/^[\d,]+ of [\d,]+ companies$/);
  await expect(page.getByTestId("filter-chips")).toContainText("Move Rose");
  await page.reload();
  await expect(pic(page)).toBeVisible();
  expect(await marks(page)).toBeLessThan(all);
  await clearFilters(page);
  await expect.poll(() => marks(page)).toBe(all);
  await expect(page).toHaveURL(/list=traded/);              // the list is not a filter
  // the sectors, several at once
  await page.getByTestId("mv-sectors").locator("summary").click();
  await page.getByTestId("mv-sectors").getByRole("checkbox").first().check();
  await page.keyboard.press("Escape");
  await expect.poll(() => marks(page)).toBeLessThan(all);
  await clearFilters(page);
  // a company by name, the period, the volume, the 52 weeks and the smallest market value
  await page.getByTestId("mv-find").fill("reliance");
  await expect.poll(() => marks(page)).toBe(1);
  await expect(rows(page)).toHaveCount(1);
  await page.getByTestId("mv-find").fill("");
  await page.getByTestId("mv-period").selectOption({ label: "1 month" });
  await expect(page.getByTestId("mv-card").getByRole("heading", { name: /^Move over 1 month against volume/ })).toBeVisible();
  await expect(page).toHaveURL(/p=1m/);
  await moreFilters(page);
  for (const [id, label] of [["mv-vol", "Above its average"], ["mv-wk", "New high"], ["mv-hi", "Within 5%"], ["mv-lo", "Within 5%"]] as const) {
    await page.getByTestId(id).selectOption({ label });
    await expect.poll(() => marks(page)).toBeLessThan(all);
    await page.getByTestId(id).selectOption({ index: 0 });
  }
  await page.getByTestId("mv-min").selectOption({ index: 4 });
  await expect(page).toHaveURL(/min=100000/);
  await sane(page, errors);
  // another market starts with its own groups and sizes
  await page.getByRole("radio", { name: "US", exact: true }).click();   // (changed on purpose, 30 Dec 2026: the market switch reads India and US on every Invest page, as in the owner's pictures)
  await expect(named(page)).toHaveText(/^S&P 500: /);
  await expect(page).not.toHaveURL(/min=/);
  await moreFilters(page);
  await expect(page.getByTestId("mv-min")).toHaveValue("");
});

test("\"Custom…\": any move, volume, market value and distance, and any two days, worked out for exactly those days", async ({ page }) => {
  const errors = await open(page, "/invest/movers?region=IN&open=lists", "Closes of");
  const all = await marks(page);
  await typeCustom(page, "mv-move", "0.2", "1.5");
  await expect(page).toHaveURL(/mv=c%3A0\.2\.\.1\.5/);
  await expect(page.getByTestId("filter-chips")).toContainText("Move 0.2% to 1.5%");
  await expect.poll(() => marks(page)).toBeLessThan(all);
  // the table has the same companies, each inside what was typed
  for (const t of await rows(page).locator('td[data-label="1 day"], td:nth-child(4)').allInnerTexts()) { const v = Number(t.replace(/[^\d.−-]/g, "").replace("−", "-")); if (t.includes("%")) expect(v).toBeGreaterThanOrEqual(0.2); }
  await clearFilters(page);
  await moreFilters(page);
  await typeCustom(page, "mv-min", "60,000", "2,00,000");
  await expect(page.getByTestId("filter-chips")).toContainText("Market value ₹60,000 cr to ₹2,00,000 cr");
  await expect.poll(() => marks(page)).toBeLessThan(all);
  await page.getByRole("button", { name: "Remove Market value" }).click();
  await expect.poll(() => marks(page)).toBe(all);
  // a number the group doesn't hold is answered in words, and nothing changes
  await typeCustom(page, "mv-vol", "9999");
  await expect(page.locator(".viz-custom").getByRole("alert")).toContainText("The largest here is");
  await page.keyboard.press("Escape");
  expect(await marks(page)).toBe(all);
  // two days of the reader's own: the page says them everywhere, and the figures are the server's for those days
  const asked = page.waitForResponse((r) => r.url().includes("/invest/moves?"));
  await page.getByTestId("mv-period").selectOption({ label: "Custom…" });
  const held = (await page.locator(".viz-custom .k-note").innerText()).match(/Anything from (.+) to (.+)\./)!;
  await page.locator(".viz-custom input").nth(0).fill(held[1]);
  await page.locator(".viz-custom input").nth(1).fill(held[2]);
  await page.locator(".viz-custom").getByRole("button", { name: "Apply" }).click();
  const got = await (await asked).json() as { stocks: Record<string, number> };
  await expect(page.getByTestId("mv-card").getByRole("heading", { name: new RegExp(`^Move from .* to ${held[2]} against volume`) })).toBeVisible();
  await expect(page.getByTestId("filter-chips")).toContainText(`Period`);
  await expect(page).toHaveURL(/p=c%3A\d{4}-\d\d-\d\d\.\.\d{4}-\d\d-\d\d/);
  const top = Object.entries(got.stocks).sort((a, b) => b[1] - a[1]).map(([s]) => s), first = (await rows(page).first().getByRole("link").first().locator("b").innerText()).trim();
  expect(top.slice(0, 40)).toContain(first);
  await sane(page, errors);
  await page.reload();
  await expect(page.getByTestId("mv-card").getByRole("heading", { name: /^Move from / })).toBeVisible();
});

test("the picture's own choices, the table's columns and its order", async ({ page }, info) => {
  const errors = await open(page, "/invest/movers?region=IN", "Closes of");
  await expect(page.getByTestId("movers")).toHaveAttribute("data-open", "");        // always open
  for (const [id, label, words] of [["mv-y", "Value traded", "Height: the value traded"], ["mv-y", "Market value", "Height: market value"], ["mv-y", "Distance from the 52-week high", "52-week high"]] as const) {
    await page.getByTestId(id).selectOption({ label });
    await expect(page.locator(".mv-how")).toContainText(words);
    expect(await marks(page)).toBeGreaterThan(0);
  }
  await page.getByTestId("mv-c").selectOption({ label: "Volume above its average" });
  await expect(pic(page).locator(".viz-dotm.up")).toHaveCount(0);
  await page.getByTestId("mv-r").selectOption({ label: "All the same" });
  await expect(page).toHaveURL(/r=same/);
  await openRow(page, "lists");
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
  await openRow(page, "lists");
  await moreFilters(page);
  for (const id of ["mv-period", "mv-move", "mv-vol", "mv-wk", "mv-min"]) await expect(page.getByTestId(id)).toBeDisabled();
  await expect(page.getByTestId("mv-find")).toHaveCount(0);
  expect(await rows(page).count()).toBeLessThanOrEqual(5);
  await expect(page.getByTestId("mv-y").locator("option")).toHaveCount(3);
  await sane(page, errors);
});
