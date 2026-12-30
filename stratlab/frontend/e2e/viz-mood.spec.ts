import { expect, test, type Page } from "@playwright/test";
import { clearFilters, openAll, openRow, rowCount, typeCustom, typeHeld } from "./calm-kit";
import { open, sane, touchable } from "./pages-kit";

// Release 241, Market mood: a year of the index's days counted by their move, the day's figures, every sector and the markets around the world lead the
// page; every card it had (the levels, the mood in words, breadth, sectors, movers, flows, risk, other markets, the calendar, the headlines) is a part under it.
const days = async (p: Page) => Number(await p.getByTestId("mood-days").locator("svg").getAttribute("data-n"));
const bars = (p: Page) => p.getByTestId("mood-sectors").locator("li").count();
const cells = (p: Page) => p.getByTestId("pulse-sectors").locator("tbody tr").count();

test("the picture, and every card the page had under it", async ({ page }, info) => {
  const errors = await open(page, "/research/pulse?region=IN", "Market mood");
  await expect(page.getByTestId("mood-days").locator("svg")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("mood-sectors")).toBeVisible({ timeout: 60_000 });
  // (changed on purpose, 30 Dec 2026, Market mood as approved: every sector is drawn beside the markets around the world, so its table of the week, the month and what moved it is a box)
  await expect(page.locator("#mood")).toHaveAttribute("data-open", "");
  await openAll(page);
  await expect(page.getByTestId("pulse-mood-card")).toBeVisible();
  expect(await days(page)).toBeGreaterThan(20);
  await expect(page.getByTestId("mood-far")).toHaveText(/^\d+ of \d+ days were as (bad or worse|good or better)$/);
  await expect(page.getByTestId("mood-lead")).toContainText("indices");
  const main = page.locator("main"), y = async (id: string) => (await page.getByTestId(id).boundingBox())!.y;
  expect(await y("mood-picture")).toBeLessThan(await y("pulse-mood-card"));
  await expect(page.locator("#levels")).toHaveAccessibleName("India index levels");
  await expect(page.locator("#levels tbody tr").first()).toBeVisible();
  for (const id of ["pulse-breadth", "pulse-sectors", "pulse-movers", "pulse-flows", "pulse-risk", "pulse-global"]) await expect(page.getByTestId(id).first()).toBeVisible();
  await expect(main.getByRole("heading", { name: "What the headlines say" }).first()).toBeVisible();
  await expect(page.locator("#headlines")).toContainText(/Source|headlines/);
  await expect(main.getByRole("button", { name: /^Download CSV/ }).first()).toBeVisible();
  await sane(page, errors);
  if (info.project.name === "phone") await touchable(page);
});

test("the filters drive the picture and the sectors' table together; the index and its days change; one Clear", async ({ page }) => {
  const errors = await open(page, "/research/pulse?region=IN", "Market mood");
  await expect(page.getByTestId("mood-sectors")).toBeVisible({ timeout: 60_000 });
  await openRow(page, "sectors");
  await expect.poll(() => bars(page)).toBeGreaterThan(1);
  const all = await bars(page); expect(await cells(page)).toBe(all);
  await page.getByTestId("mood-way").selectOption("up"); const up = await bars(page);
  await expect.poll(() => cells(page)).toBe(up);
  await page.getByTestId("mood-way").selectOption("down"); const down = await bars(page);
  await expect.poll(() => cells(page)).toBe(down);
  expect(up + down).toBeLessThanOrEqual(all); expect(up + down).toBeGreaterThan(0);
  await expect(page).toHaveURL(/way=down/);
  await expect(rowCount(page, "sectors")).toHaveText(String(down));
  await page.getByTestId("mood-sec").selectOption("m1");
  await expect(page.getByRole("heading", { name: "Sectors over 1 month" })).toBeVisible();
  await clearFilters(page);
  await expect.poll(() => bars(page)).toBe(all);
  const year = await days(page);
  await page.getByTestId("mood-over").selectOption("3");
  await expect.poll(() => days(page)).toBeLessThan(year);
  await page.getByTestId("mood-ix").selectOption({ index: 1 });
  await expect(page.getByTestId("mood-picture").getByRole("heading").first()).toContainText("SENSEX");
  const w = page.getByTestId("mood-world").locator("li:not(.mood-each)"), n = await w.count();
  await page.getByTestId("mood-wo").selectOption("markets");
  await expect.poll(() => w.count()).toBeLessThan(n);
  await page.getByRole("radio", { name: /United States|US/ }).first().click();
  await openRow(page, "levels");
  await expect(page.locator("#levels")).toHaveAccessibleName(/(US|United States) index levels/, { timeout: 30_000 });
  await expect(page.getByTestId("mood-picture").getByRole("heading").first()).toContainText("S&P 500");
  await sane(page, errors);
});

test("\"Custom…\": the index's days and the sectors' moves between any two days held, and any size of move", async ({ page }) => {
  const errors = await open(page, "/research/pulse?region=IN", "Market mood");
  await expect(page.getByTestId("mood-sectors")).toBeVisible({ timeout: 60_000 });
  await expect.poll(() => bars(page)).toBeGreaterThan(1);
  const year = await days(page), all = await bars(page);
  await typeCustom(page, "mood-over", "3 Aug 2026", "4 Sep 2026");
  await expect(page.getByTestId("mood-picture").getByRole("heading").first()).toContainText("from 3 Aug to 4 Sep 2026");
  await expect.poll(() => days(page)).toBeLessThan(year);
  await openRow(page, "sectors");
  const asked = page.waitForResponse((r) => r.url().includes("/research/pulse/sectors?")), [, to] = await typeHeld(page, "mood-sec");
  const got = await (await asked).json() as { sectors: Record<string, number> };
  await expect(page.getByRole("heading", { name: new RegExp(`^Sectors from .* to ${to}`) })).toBeVisible();
  expect(Object.keys(got.sectors).length).toBe(all);
  await expect(page.getByTestId("pulse-sectors").getByRole("columnheader", { name: new RegExp(`to ${to}$`) })).toBeAttached();
  const v = Object.values(got.sectors).sort((a, b) => a - b), mid = v[Math.floor(v.length / 2)];
  await typeCustom(page, "mood-way", String(v[0]), String(mid));
  await expect.poll(() => bars(page)).toBe(v.filter((x) => x <= mid).length);
  await clearFilters(page);
  await expect.poll(() => bars(page)).toBe(all);
  await sane(page, errors);
});

test("the page still reads when the index's past days can't be read", async ({ page }) => {
  await page.route("**/research/chart/**", (r) => r.fulfill({ status: 500, body: "{}" }));
  const errors = await open(page, "/research/pulse?region=IN", "Market mood");
  await expect(page.getByTestId("mood-picture")).toContainText("past days couldn't be read", { timeout: 30_000 });
  await openRow(page, "mood");
  await expect(page.getByTestId("pulse-mood-card")).toBeVisible({ timeout: 60_000 });
  await sane(page, errors);
});
