import { expect, test, type Page } from "@playwright/test";
import { open, sane, sessionAs, touchable } from "./pages-kit";

// Release 241, Sector rotation: every company as a circle in its sector's row leads the page; the rotation map, with everything it had, is the other
// view one press away, and an address that carries the map's own choices opens it.
const circles = (p: Page) => p.getByTestId("sr-row").locator("svg").evaluateAll((l) => l.reduce((n, s) => n + Number(s.getAttribute("data-n") ?? 0), 0));
const rows = (p: Page) => p.getByTestId("sr-row").count();

test("every company in its sector's row; the filters drive the rows and both tables, stay in the address, and one Reset clears them", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await open(page, "/research/rotation?region=IN", "Every company over 1 month");
  // the fake market has a few companies a sector, so rows are asked for with any number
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
  if (phone) { await table.getByRole("button").first().click(); await cos.getByRole("button").first().click(); }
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
  await page.getByRole("button", { name: /^Reset/ }).click();
  await expect(page).not.toHaveURL(/sec=|least=|p=1y/);
  await page.getByTestId("sr-least").selectOption("1");
  await expect.poll(() => circles(page)).toBe(all);
  await page.getByTestId("sr-group").selectOption("industry");
  await expect(page.getByTestId("sr-table")).toContainText("Every industry over six periods");
  // the choices are there on the next visit
  await page.goto("/research/rotation?region=IN");
  await expect(page.getByTestId("sr-table")).toContainText("Every industry over six periods", { timeout: 30_000 });
  await sane(page, errors);
  if (phone) await touchable(page);
});

test("the rotation map is one press away with everything it had, and is remembered; a link with the map's own choices opens it", async ({ page }) => {
  const errors = await open(page, "/research/rotation?region=IN", "Every company over 1 month");
  await page.getByRole("radio", { name: "Rotation map" }).click();
  await expect(page).toHaveURL(/view=map/);
  const table = page.getByRole("table", { name: "Where each one stands" });
  await expect(table).toBeVisible({ timeout: 90_000 });
  await expect(page.getByTestId("sr-card")).toHaveCount(0);
  const main = page.locator("main");
  for (const w of ["What to compare", "Weekly", "Daily", "Trail"]) await expect(main.getByText(w, { exact: false }).first()).toBeVisible();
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
