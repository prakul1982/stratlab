import { expect, test, type Page } from "@playwright/test";
import { clearFilters, moreFilters, openRow, typeCustom, typeHeld } from "./calm-kit";
import { open, sane, sessionAs, touchable } from "./pages-kit";

// Release 241, Sector rotation: every company as a circle in its sector's row leads the page; the rotation map, with everything it had, is the other
// view one press away, and an address that carries the map's own choices opens it.
const circles = (p: Page) => p.getByTestId("sr-row").locator("svg").evaluateAll((l) => l.reduce((n, s) => n + Number(s.getAttribute("data-n") ?? 0), 0));
const rows = (p: Page) => p.getByTestId("sr-row").count();

test("every company in its sector's row; the filters drive the rows and both tables, stay in the address, and one Clear sets them back", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await open(page, "/research/rotation?region=IN", "Every company over 1 month");
  // the fake market has a few companies a sector, so rows are asked for with any number
  await moreFilters(page);
  await page.getByTestId("sr-least").selectOption("1");
  await expect(page).toHaveURL(/least=1/);
  await expect(page.getByTestId("sr-row").first()).toBeVisible({ timeout: 30_000 });
  await expect.poll(() => circles(page)).toBeGreaterThan(5);
  const all = await circles(page), n = await rows(page);
  expect(n).toBeGreaterThan(1);
  await expect(page.getByTestId("sr-row").first().locator(".sr-cell")).toHaveCount(6);
  await expect(page.getByTestId("sr-count")).toContainText("companies in");
  await expect(page.getByTestId("sr-lead")).toContainText("led over the past month");
  const table = page.getByTestId("sr-table"), cos = page.getByTestId("sr-companies");
  await expect(page.getByTestId("behind").locator("li[data-open]")).toHaveCount(0);                // closed until asked for
  await openRow(page, "sectors"); await openRow(page, "companies");
  await expect(table.locator("tbody tr")).toHaveCount(n);
  await expect(cos).toContainText(new RegExp(`Loaded \\d+ of ${all} `));                       // a long table brings its next rows as it is scrolled
  for (const c of [table, cos]) await expect(c.getByRole("button", { name: /^Download CSV/ })).toBeVisible();
  // a sector's name keeps that row alone, in the picture and in both tables
  await page.getByTestId("sr-row").first().getByRole("button").first().click();
  await expect.poll(() => rows(page)).toBe(1);
  await expect(table.locator("tbody tr")).toHaveCount(1);
  await expect.poll(async () => (await cos.locator("tbody tr").count()) === (await circles(page))).toBe(true);
  await expect(page).toHaveURL(/sec=/);
  await page.getByTestId("sr-period").selectOption("1y");
  await expect(page.getByRole("heading", { name: "Every company over 1 year" })).toBeVisible();
  await page.getByTestId("sr-show").selectOption("vs");
  await expect(page.getByRole("heading", { name: /against the NIFTY/ })).toBeVisible();
  await clearFilters(page);
  await expect(page).not.toHaveURL(/sec=|least=|p=1y/);
  await moreFilters(page);
  await page.getByTestId("sr-least").selectOption("1");
  await expect.poll(() => circles(page)).toBe(all);
  await page.getByTestId("sr-group").selectOption("industry");
  await expect(page.getByTestId("sr-table")).toContainText("Every industry");
  // the choices are there on the next visit
  await page.goto("/research/rotation?region=IN");
  await expect(page.getByTestId("sr-table")).toContainText("Every industry", { timeout: 30_000 });
  await expect(page.getByTestId("sr-table")).toHaveAttribute("data-open", "");
  await sane(page, errors);
  if (phone) await touchable(page);
});

test("\"Custom…\": any market value, any number of companies a row, and any two days with a column of their own", async ({ page }) => {
  const errors = await open(page, "/research/rotation?region=IN&least=1", "Every company over 1 month");
  await expect.poll(() => circles(page), { timeout: 30_000 }).toBeGreaterThan(5);
  const all = await circles(page), n = await rows(page);
  await moreFilters(page);
  await typeCustom(page, "sr-min", "60000", "200000");
  await expect(page.getByTestId("filter-chips")).toContainText("Market value ₹60,000 cr to ₹2,00,000 cr");
  await expect.poll(() => circles(page)).toBeLessThan(all);
  await page.getByRole("button", { name: "Remove Market value" }).click();
  await expect.poll(() => circles(page)).toBe(all);
  await typeCustom(page, "sr-least", "2");
  await expect(page).toHaveURL(/least=c%3A2/);
  await expect.poll(() => rows(page)).toBeLessThan(n);
  const asked = page.waitForResponse((r) => r.url().includes("/invest/moves?")), [, to] = await typeHeld(page, "sr-period");
  expect((await asked).status()).toBe(200);
  await expect(page.getByTestId("sr-card").getByRole("heading", { name: new RegExp(`^Every company from .* to ${to}`) })).toBeVisible();
  await expect(page.getByTestId("sr-row").first().locator(".sr-cell")).toHaveCount(7);
  await expect(page.getByTestId("sr-row").first().locator(".sr-cell").last()).toContainText("%");
  await sane(page, errors);
});

test("the rotation map is one press away with everything it had, and is remembered; a link with the map's own choices opens it", async ({ page }) => {
  const errors = await open(page, "/research/rotation?region=IN", "Every company over 1 month");
  await page.getByRole("radio", { name: "Rotation map" }).click();
  await expect(page).toHaveURL(/view=map/);
  await expect(page.getByTestId("rot-count")).toContainText("on the chart", { timeout: 90_000 });
  await openRow(page, "table");
  const table = page.getByRole("table", { name: "Where each one stands" });
  await expect(table).toBeVisible();
  await expect(page.getByTestId("sr-card")).toHaveCount(0);
  const main = page.locator("main");
  for (const w of ["What to compare", "Candle size", "Trail", "On the chart"]) await expect(main.getByText(w, { exact: false }).first()).toBeVisible();
  // what is drawn: the furthest out, every one, none, or any number of them
  const drawn = async () => Number(/^(?:All )?(\d+)/.exec(await page.getByTestId("rot-count").innerText())?.[1]), first = await drawn();
  await page.getByTestId("rot-drawn").selectOption({ index: 1 });
  await expect.poll(drawn).toBeGreaterThan(first);
  await typeCustom(page, "rot-drawn", "3");
  await expect.poll(drawn).toBe(3);
  await page.getByTestId("rot-candle").selectOption({ label: "Daily" });
  await expect(page).toHaveURL(/iv=daily/);
  await page.getByTestId("rot-candle").selectOption({ label: "Weekly" });
  await expect(main.getByRole("button", { name: /Animate/ })).toBeVisible();
  await expect(page.getByRole("group", { name: "Show quadrant" }).getByRole("button")).toHaveCount(5);
  await expect(page.getByTestId("rot-table").getByRole("button", { name: /^Download CSV/ })).toBeVisible();
  await expect(page.getByTestId("rot-count")).toContainText("on the chart");
  await sane(page, errors);
  await page.goto("/research/rotation?region=IN");                                          // kept for the next visit
  await expect(page.getByRole("radio", { name: "Rotation map" })).toBeChecked();
  await page.getByRole("radio", { name: "Every company" }).click();
  await expect(page.getByTestId("sr-card")).toBeVisible();
  await page.goto("/research/rotation?region=US&iv=day&trail=6");                           // an old link to the map
  await expect(page.getByRole("radio", { name: "Rotation map" })).toBeChecked();
});

test("Free sees every row too; and the map still opens when the companies can't be read", async ({ page }) => {
  const errors = await open(page, "/research/rotation?region=IN&least=1", "Every company over 1 month", sessionAs("free-token", "u-free", "free@example.com"));
  await expect.poll(() => circles(page), { timeout: 30_000 }).toBeGreaterThan(5);
  await page.route("**/invest/heatmap?*", (r) => r.fulfill({ status: 500, body: "{}" }));
  await page.reload();
  await expect(page.getByText("The sectors couldn't be read just now")).toBeVisible({ timeout: 30_000 });
  await page.getByRole("radio", { name: "Rotation map" }).click();
  await expect(page.getByTestId("rot-top").first()).toBeVisible();
  await sane(page, errors);
});
