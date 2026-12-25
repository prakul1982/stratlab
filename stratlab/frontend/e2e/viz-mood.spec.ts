import { expect, test, type Page } from "@playwright/test";
import { open, sane, touchable } from "./pages-kit";

// Release 241, Market mood: a year of the index's days counted by their move, the day's figures, every sector and the markets around the world lead the
// page; every card it had (the levels, the mood in words, breadth, sectors, movers, flows, risk, other markets, the calendar, the headlines) stays under them.
const days = async (p: Page) => Number(await p.getByTestId("mood-days").locator("svg").getAttribute("data-n"));
const bars = (p: Page) => p.getByTestId("mood-sectors").locator("li").count();
const cells = (p: Page) => p.getByTestId("pulse-sectors").locator("tbody tr").count();

test("the picture, and every card the page had under it", async ({ page }, info) => {
  const errors = await open(page, "/research/pulse?region=IN", "Market mood");
  await expect(page.getByTestId("pulse-mood-card")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByTestId("mood-days").locator("svg")).toBeVisible({ timeout: 30_000 });
  expect(await days(page)).toBeGreaterThan(20);
  await expect(page.getByTestId("mood-far")).toHaveText(/^\d+ of \d+ days were as (bad or worse|good or better)$/);
  await expect(page.getByTestId("mood-lead")).toContainText("indices");
  const main = page.locator("main"), y = async (id: string) => (await page.getByTestId(id).boundingBox())!.y;
  expect(await y("mood-picture")).toBeLessThan(await y("pulse-mood-card"));
  await expect(main.getByRole("heading", { name: "India index levels" })).toBeVisible();
  for (const id of ["pulse-breadth", "pulse-sectors", "pulse-movers", "pulse-flows", "pulse-risk", "pulse-global"]) await expect(page.getByTestId(id).first()).toBeAttached();
  await expect(main.getByRole("heading", { name: "What the headlines say" })).toBeVisible();
  await expect(main.getByRole("heading", { name: "Headlines", exact: true })).toBeVisible();
  await expect(main.getByRole("button", { name: /^Download CSV/ }).first()).toBeVisible();
  await sane(page, errors);
  if (info.project.name === "phone") await touchable(page);
});

test("the filters drive the picture and the sectors' table together; the index and its days change; one Reset", async ({ page }) => {
  const errors = await open(page, "/research/pulse?region=IN", "Market mood");
  await expect(page.getByTestId("pulse-sectors")).toBeAttached({ timeout: 60_000 });
  await expect.poll(() => bars(page)).toBeGreaterThan(1);
  const all = await bars(page); expect(await cells(page)).toBe(all);
  await page.getByTestId("mood-way").selectOption("up"); const up = await bars(page);
  await expect.poll(() => cells(page)).toBe(up);
  await page.getByTestId("mood-way").selectOption("down"); const down = await bars(page);
  await expect.poll(() => cells(page)).toBe(down);
  expect(up + down).toBeLessThanOrEqual(all); expect(up + down).toBeGreaterThan(0);
  await expect(page).toHaveURL(/way=down/);
  await expect(page.getByTestId("mood-count")).toContainText(`${down} of ${all}`);
  await page.getByTestId("mood-sec").selectOption("m1");
  await expect(page.getByRole("heading", { name: "Sectors over 1 month" })).toBeVisible();
  await page.getByRole("button", { name: /^Reset/ }).click();
  await expect.poll(() => bars(page)).toBe(all);
  const year = await days(page);
  await page.getByTestId("mood-over").selectOption("3");
  await expect.poll(() => days(page)).toBeLessThan(year);
  await page.getByTestId("mood-ix").selectOption({ index: 1 });
  await expect(page.getByTestId("mood-picture").getByRole("heading").first()).toContainText("SENSEX");
  const w = page.getByTestId("mood-world").locator("li"), n = await w.count();
  await page.getByTestId("mood-wo").selectOption("markets");
  await expect.poll(() => w.count()).toBeLessThan(n);
  await page.getByRole("radio", { name: /United States|US/ }).first().click();
  await expect(page.getByRole("heading", { name: /^US.* index levels$|^United States index levels$/ })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("mood-picture").getByRole("heading").first()).toContainText("S&P 500");
  await sane(page, errors);
});

test("the page still reads when the index's past days can't be read", async ({ page }) => {
  await page.route("**/research/chart/**", (r) => r.fulfill({ status: 500, body: "{}" }));
  const errors = await open(page, "/research/pulse?region=IN", "Market mood");
  await expect(page.getByTestId("mood-picture")).toContainText("past days couldn't be read", { timeout: 30_000 });
  await expect(page.getByTestId("pulse-mood-card")).toBeVisible({ timeout: 60_000 });
  await sane(page, errors);
});
