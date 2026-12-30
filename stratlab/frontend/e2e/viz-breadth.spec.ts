import { expect, test, type Page } from "@playwright/test";
import { cardOf, clearFilters, openRow, typeHeld } from "./calm-kit";
import { open, sane, sessionAs } from "./pages-kit";

// Release 241, Market breadth: a dot for each company, the share above the averages by day and every day's risers less fallers lead the page;
// the table of measures, every chart, the sectors, the last 20 days and the companies are parts under it, the alert at the end of the title.
const dots = (p: Page) => p.getByTestId("bx-dots").locator("svg");
const n = async (p: Page) => Number(await dots(p).getAttribute("data-n"));

test("the picture, and everything the page had under it", async ({ page }, info) => {
  const errors = await open(page, "/invest/breadth?group=nifty500", "How these figures are made");
  await expect(dots(page)).toBeVisible({ timeout: 30_000 });
  expect(await n(page)).toBeGreaterThan(5);
  await expect(dots(page).locator(".viz-big")).toHaveText(/^\d/);
  await expect(page.getByTestId("bx-lead")).toContainText(/NIFTY 500: \d+ stocks/);
  await expect(page.getByTestId("bx-shares").locator(".viz-dayline")).toHaveCount(2);
  await expect(page.getByTestId("bx-days").locator(".viz-daybar").first()).toBeAttached();
  const y = async (id: string) => (await page.getByTestId(id).boundingBox())!.y;
  // (changed on purpose, 30 Dec: while the market is open the last close is a box, opened below)
  expect(await y("breadth-picture")).toBeLessThan((await page.locator('[data-row="today"], [data-testid="breadth-today"]').first().boundingBox())!.y);
  await expect(page.getByTestId("behind").getByRole("button", { name: /Charts over time/ })).toBeVisible();
  // what the page had is in the parts under it: the measures with their CSV, every chart, table and note
  await openRow(page, "today");
  const today = page.getByTestId("breadth-today");
  for (const m of ["Rose / fell", "Rose for each fell", "Above 20-day average", "Above 50-day average", "Above 200-day average", "52-week highs / lows", "In Stage 2", "McClellan oscillator", "McClellan summation", "TRIN"])
    await expect(today.getByText(m, { exact: false }).first()).toBeVisible();
  await expect(page.locator(".calm-actions").getByTestId("breadth-alert-open")).toBeVisible();
  await expect(page.getByTestId("breadth-live").or(today).getByRole("button", { name: /^Download CSV/ }).first()).toBeVisible();
  await expect(page.getByTestId("breadth-counted")).toContainText("stocks counted");
  // the companies behind the dots, every one a row, with their own CSV
  const cos = await openRow(page, "companies");
  await expect(cos.locator("tbody tr").first()).toBeVisible();
  await expect(cardOf(page, "companies").getByRole("button", { name: /^Download CSV/ })).toBeVisible();
  for (const id of ["recent", "sectors"]) { await openRow(page, id); await expect(page.getByTestId(`breadth-${id}`).locator("tbody tr").first()).toBeVisible(); }
  await openRow(page, "charts");
  if (info.project.name === "desktop") {
    for (const c of ["Advance/decline line", "Share above averages", "New 52-week highs and lows", "McClellan oscillator", "McClellan summation index", "Share in Stage 2", "Breadth thrust measure", "TRIN"])
      await expect(page.getByTestId("breadth-charts").getByRole("heading", { name: c })).toBeVisible();
    // a day under the pointer says its own figures
    await page.getByTestId("bx-days").hover();
    await expect(page.getByTestId("bx-days").getByRole("status")).toContainText("Unchanged");
  }
  await sane(page, errors);
});

test("the choices redraw the picture, stay in the address, and one Clear sets them back; the range moves the pictures and the charts", async ({ page }) => {
  const errors = await open(page, "/invest/breadth?group=nifty500", "How these figures are made");
  await expect(dots(page)).toBeVisible({ timeout: 30_000 });
  const all = await n(page);
  await page.getByTestId("bx-sectors").locator("summary").click();
  await page.getByTestId("bx-sectors").getByRole("checkbox").first().check();
  await page.keyboard.press("Escape");
  await expect.poll(() => n(page)).toBeLessThan(all);
  await expect(page).toHaveURL(/sec=/);
  await page.getByTestId("bx-period").selectOption({ label: "1 month" });
  await expect(dots(page)).toHaveAttribute("aria-label", /over 1 month/);
  await page.getByTestId("bx-colour").selectOption({ label: "Volume above its average" });
  await expect(dots(page)).toHaveAttribute("aria-label", /over their usual volume/);
  await page.getByTestId("bx-order").selectOption({ label: "Sector" });
  // the longest words chosen: the page is still no wider than the phone (30 Dec 2026)
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
  await page.getByTestId("bx-averages").locator("summary").click();
  await page.getByTestId("bx-averages").getByLabel("20-day").check();
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("bx-shares").locator(".viz-dayline")).toHaveCount(3);
  await page.getByTestId("bx-each").selectOption({ label: "New 52-week highs less lows" });
  await expect(page.locator(".bx-how")).toContainText("more new highs");
  // two days of the reader's own: the picture says them, and the dots are over them
  const asked = page.waitForResponse((r) => r.url().includes("/invest/moves?")), [, to] = await typeHeld(page, "bx-period");
  expect((await asked).status()).toBe(200);
  await expect(dots(page)).toHaveAttribute("aria-label", new RegExp(`from .* to ${to}`));
  await clearFilters(page);
  await expect.poll(() => n(page)).toBe(all);
  // Clear is for the filters: how the picture is drawn stays as chosen, on every page
  await expect(page).not.toHaveURL(/[?&](sec|p)=/);
  await expect(page).toHaveURL(/avg=/);
  await expect(page).toHaveURL(/group=nifty500|breadth$/);
  const days = async () => Number(await page.getByTestId("bx-days").locator("svg").getAttribute("data-n")), was = await days();
  await page.getByTestId("bx-range").selectOption({ label: "3 months" });
  await expect.poll(days).toBeLessThan(was);
  await expect(page.getByTestId("filter-chips")).toContainText("3 months");
  // the other market opens on its own group
  await page.getByRole("radio", { name: "US", exact: true }).click();
  await expect(page.getByLabel("Group of stocks")).toHaveValue(/sp500|us_large/);
  await expect(page.getByTestId("bx-lead")).toContainText(/S&P 500|US large caps/);
  await sane(page, errors);
});

test("Free: the dots, the day's shares and counts, with the days behind Basic; and the page still reads when the companies can't be read", async ({ page }) => {
  await page.route("**/invest/heatmap?*", (r) => r.fulfill({ status: 500, body: "{}" }));
  const errors = await open(page, "/invest/breadth?group=nifty500", "How these figures are made", sessionAs("free-token", "u-free", "free@example.com"));
  await expect(page.getByTestId("breadth-picture")).toContainText("The companies couldn't be read just now");
  await expect(page.getByRole("list", { name: "Share of stocks above each average, on the day" })).toBeVisible();
  await expect(page.getByTestId("bx-days")).toHaveCount(0);
  await expect(page.getByTestId("breadth-locked")).toBeVisible();
  await sane(page, errors);
});
