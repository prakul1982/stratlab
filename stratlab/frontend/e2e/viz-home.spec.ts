import { expect, test, type Page } from "@playwright/test";
import { cardOf, clearFilters, openAll, openRow, typeCustom, typeHeld } from "./calm-kit";
import { open, sane, sessionAs, touchable } from "./pages-kit";

// Release 241, Invest home: every company of the market's index at its own move, the day's figures, what moved the index and the days ahead lead the
// page; the shortcut boxes stay under them, and every card it had and the companies' table are parts of one page.
const n = async (p: Page) => Number(await p.getByTestId("home-swarm").locator("svg").getAttribute("data-n"));

test("the picture, the shortcut boxes and every card the page had", async ({ page }, info) => {
  const errors = await open(page, "/invest?region=IN", "Invest home");
  await expect(page.getByTestId("home-swarm").locator("svg")).toBeVisible({ timeout: 30_000 });
  expect(await n(page)).toBeGreaterThan(5);
  const pic = page.getByTestId("home-picture"), main = page.locator("main");
  await expect(pic.getByTestId("figure-strip")).toContainText("NIFTY 50", { timeout: 60_000 });
  await expect(pic.getByRole("heading", { name: "What moved the NIFTY 50" })).toBeVisible();
  await expect(pic.getByRole("heading", { name: "The days ahead" })).toBeVisible();
  for (const t of ["Screener", "Sector rotation", "Trend scan", "Dividends"]) await expect(main.getByRole("link", { name: new RegExp(t) }).first()).toBeVisible();
  for (const id of ["watch", "coming"]) await expect(page.locator(`#${id}`)).toHaveAttribute("data-open", "");                // the important parts are always open
  await openAll(page);
  await expect(page.locator("#made").getByRole("link", { name: "Look up a company" })).toBeVisible();
  for (const h of ["Your watchlist", "Your companies ahead"]) await expect(main.getByRole("heading", { name: h, exact: true })).toBeVisible();
  await expect(main.getByRole("heading", { name: /[Rr]ed flags/ }).first()).toBeVisible();
  await expect(page.getByTestId("breadth-card")).toBeVisible();
  const y = async (id: string) => (await page.getByTestId(id).boundingBox())!.y;
  expect(await y("home-picture")).toBeLessThan(await y("invest-watch-row")); expect(await y("invest-watch-row")).toBeLessThan(await y("home-companies")); expect(await y("home-companies")).toBeLessThan(await y("breadth-card"));
  await sane(page, errors);
  if (info.project.name === "phone") await touchable(page);
});

test("the filters move the picture and the table together, stay in the address, and one Clear sets them back; the market switch goes with them", async ({ page }) => {
  const errors = await open(page, "/invest?region=IN", "Invest home");
  await expect(page.getByTestId("home-swarm").locator("svg")).toBeVisible({ timeout: 30_000 });
  const cos = page.getByTestId("home-companies"), rows = async () => Number(/Loaded \d+ of (\d+)/.exec(await cos.innerText())?.[1] ?? await cos.locator("tbody tr").count());       // a long table brings its next rows as it is scrolled
  await openRow(page, "companies");
  const all = await n(page); await expect.poll(rows).toBe(all);
  await page.getByTestId("home-sectors").locator("summary").click();
  await page.getByTestId("home-sectors").getByRole("checkbox").first().check();
  await page.keyboard.press("Escape");
  await expect.poll(() => n(page)).toBeLessThan(all);
  await expect.poll(async () => (await rows()) === (await n(page))).toBe(true);
  await expect(page).toHaveURL(/sec=/);
  await page.getByTestId("home-period").selectOption("1y");
  await expect(page.getByRole("heading", { name: /by its move over 1 year/ })).toBeVisible();
  await clearFilters(page);
  await expect.poll(() => n(page)).toBe(all);
  // any market value, and any two days worked out for exactly those days
  await typeCustom(page, "home-min", "60000", "200000");
  await expect(page.getByTestId("filter-chips")).toContainText("Market value ₹60,000 cr to ₹2,00,000 cr");
  await expect.poll(() => n(page)).toBeLessThan(all);
  await clearFilters(page);
  const asked = page.waitForResponse((r) => r.url().includes("/invest/moves?")), [, to] = await typeHeld(page, "home-period");
  expect((await asked).status()).toBe(200);
  await expect(page.getByRole("heading", { name: new RegExp(`by its move from .* to ${to}`) })).toBeVisible();
  await clearFilters(page);
  await expect(cardOf(page, "companies").getByRole("button", { name: /^Download CSV/ })).toBeVisible();
  await page.getByRole("radio", { name: "US", exact: true }).click();   // (changed on purpose, 30 Dec 2026: the market switch reads India and US on every Invest page, as in the owner's pictures)
  await expect(page).toHaveURL(/region=US/);
  await expect(page.getByRole("heading", { name: /Every S&P 500 company/ })).toBeVisible({ timeout: 30_000 });
  await openRow(page, "breadth");
  await expect(page.getByTestId("breadth-card")).toContainText(/S&P 500|US/);
  await sane(page, errors);
});

test("Free: the same picture; and the page still reads when the companies can't be read", async ({ page }) => {
  const free = sessionAs("free-token", "u-free", "free@example.com"), errors = await open(page, "/", "Net worth", free);          // a first visit asks what the person came for, and lands here
  await page.goto("/invest?region=IN");
  await expect(page.getByTestId("home-swarm").locator("svg")).toBeVisible({ timeout: 30_000 });
  await page.route("**/invest/heatmap?*", (r) => r.fulfill({ status: 500, body: "{}" }));
  await page.reload();
  await expect(page.getByTestId("home-picture")).toContainText("The companies couldn't be read just now", { timeout: 30_000 });
  await openRow(page, "breadth");
  await expect(page.getByTestId("breadth-card")).toBeVisible();
  await sane(page, errors);
});
