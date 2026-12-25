import { expect, test, type Page } from "@playwright/test";
import { open, sane, touchable } from "./pages-kit";

// Release 241, Flows: what foreign and Indian funds bought and sold, added up, and a pair of bars for each day, lead the page; the latest day's table,
// the line of every recorded day, the days' table with its CSV and the link to Positioning stay under them.
const bars = async (p: Page) => Number(await p.getByTestId("fl-bars").locator("svg").getAttribute("data-n"));
const rows = (p: Page) => p.getByTestId("flows-days").locator("tbody tr").count();

/** Forty recorded days (the fake world records its days as it runs, so it may hold one): foreign funds sell in the first half and buy in the second. */
const DAYS = Array.from({ length: 60 }, (_, i) => new Date(Date.UTC(2026, 7, 20 + i))).filter((d) => d.getUTCDay() % 6).slice(0, 40)
  .map((d, i) => ({ day: d.toISOString().slice(0, 10), fii: (i < 20 ? -1 : 1) * (400 + (i * 733) % 6000), dii: (i % 3 ? 1 : -1) * (300 + (i * 511) % 5000) }));
const recorded = (p: Page) => p.route("**/trade/positioning/history?*kind=cash*", (r) => r.fulfill({ json: { kind: "cash", points: DAYS } }));

test("the picture, and everything the page had under it", async ({ page }, info) => {
  await recorded(page);
  const errors = await open(page, "/invest/flows", "FII");
  await expect(page.getByTestId("fl-sum").locator(".viz-dayline")).toHaveCount(2);
  await expect(page.getByTestId("fl-bars").locator(".viz-daybar").first()).toBeAttached();
  await expect(page.getByTestId("fl-lead")).toContainText(/foreign funds/i);
  await expect(page.getByTestId("fl-sold")).toHaveText(/^\d+ of \d+$/);
  const y = async (id: string) => (await page.getByTestId(id).boundingBox())!.y;
  expect(await y("flows-picture")).toBeLessThan(await y("flows-latest"));
  expect(await y("flows-latest")).toBeLessThan(await y("flows-days"));
  const latest = page.getByTestId("flows-latest");
  for (const w of ["FII/FPI", "DII", "Bought", "Sold", "Net"]) await expect(latest.getByText(w, { exact: true }).first()).toBeVisible();
  const days = page.getByTestId("flows-days");
  await expect(days.locator("svg.ch-svg")).toBeVisible();
  await expect(days.getByRole("button", { name: /^Download CSV/ })).toBeVisible();
  await expect(page.locator("main").getByRole("link", { name: /Positioning/ }).first()).toBeAttached();
  await sane(page, errors);
  if (info.project.name === "phone") await touchable(page);
});

test("the days picked move the picture, the chart and the table together; weeks and months add up; one Reset", async ({ page }) => {
  await recorded(page);
  const errors = await open(page, "/invest/flows", "FII");
  await expect(page.getByTestId("fl-count")).toContainText("days");
  const all = await bars(page);
  expect(all).toBeGreaterThan(5); expect(await rows(page)).toBeGreaterThanOrEqual(all);
  await page.getByTestId("fl-kind").selectOption("fsold");
  await expect.poll(() => bars(page)).toBeLessThan(all);
  const sold = await bars(page), extra = (await rows(page)) - sold;                           // a table may carry its totals' row
  expect(extra).toBeGreaterThanOrEqual(0); expect(extra).toBeLessThanOrEqual(1);
  await expect(page.getByTestId("fl-count")).toContainText(`${sold} of ${all} days`);
  await expect(page).toHaveURL(/kind=fsold/);
  await page.getByRole("button", { name: /^Reset/ }).click();
  await expect.poll(() => bars(page)).toBe(all);
  await page.getByTestId("fl-by").selectOption("month");
  await expect.poll(() => bars(page)).toBeLessThan(all / 3);
  await expect(page.getByRole("heading", { name: "Every month" })).toBeVisible();
  await page.getByTestId("fl-who").selectOption("f");
  await expect(page.getByTestId("fl-sum").locator(".viz-dayline")).toHaveCount(1);
  await page.getByTestId("fl-by").selectOption("day");
  await page.getByRole("group", { name: "Time range" }).getByRole("button", { name: "1W" }).click();
  await expect.poll(() => bars(page)).toBeLessThan(10);
  await sane(page, errors);
});

test("without the recorded days (Free), the latest day is drawn and the lock says what the plan adds", async ({ page }) => {
  // as the server answers a Free account once payments are live (the fake world has every feature open)
  await page.route("**/trade/positioning?*", async (r) => { const res = await r.fetch(); await r.fulfill({ response: res, json: { ...(await res.json()), full: false } }); });
  const errors = await open(page, "/invest/flows", "FII");
  await expect(page.getByTestId("flows-picture")).toContainText("bought and sold");
  await expect(page.getByTestId("flows-picture").locator(".viz-sidebar")).toHaveCount(4);
  await expect(page.getByTestId("flows-locked")).toBeVisible();
  await expect(page.getByTestId("flows-latest")).toBeVisible();
  await sane(page, errors);
});
