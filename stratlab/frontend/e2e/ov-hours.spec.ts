import { expect, test, type Page } from "@playwright/test";
import { open, sane } from "./pages-kit";

// ov r43 (an expert reader, 28 Oct 2026 at 11:00 in Mumbai, the market open): one company page gave Infosys Rs 6.09 and 6.15 lakh crore, a theme named the close of a day
// that hadn't closed, and a comparison's two halves differed by the day's move. While a market trades, a table stands on the last close and says its day; only a page's head moves.
const SHOTS = process.env.E2E_SHOTS;
const DAY = "27 Oct 2026", TODAY = /28 Oct 2026 close|(close of|closes of|prices of|prices to the) 28 Oct/i;

async function shot(page: Page, name: string, project: string) { if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}-${project}.png`, fullPage: true }); }

test("a company page while its market is open: every table at the last close, and it says which", async ({ page }, info) => {
  test.setTimeout(240_000);
  const errors = await open(page, "/research/IN/INFY?view=analysis&open=co-peers", "Infosys");
  const closes = page.getByTestId("peers-closes");
  await expect(closes).toHaveText(`Market value and P/E at the close of ${DAY}.`, { timeout: 90_000 });
  await shot(page, "hours-peers", info.project.name);
  const text = await page.locator("main").innerText();
  expect(text).not.toMatch(TODAY);
  await page.goto("/research/IN/INFY");
  await expect(page.locator("main")).toContainText("Infosys", { timeout: 30_000 });
  await page.waitForTimeout(3000);
  await shot(page, "hours-company", info.project.name);
  expect(await page.locator("main").innerText()).not.toMatch(TODAY);
  await sane(page, errors);
});

test("a comparison while the market is open says what its prices are", async ({ page }, info) => {
  test.setTimeout(240_000);
  const errors = await open(page, "/research/compare?region=IN&a=INFY&b=WIPRO", "side by side");
  await page.waitForTimeout(8000);
  await shot(page, "hours-compare", info.project.name);
  expect(await page.locator("main").innerText()).not.toMatch(TODAY);
  await page.goto("/research/compare/deck?symbols=INFY,WIPRO");
  await expect(page.getByTestId("compare-bars")).toBeVisible({ timeout: 120_000 });
  await page.waitForTimeout(3000);
  await shot(page, "hours-compare-deck", info.project.name);
  const text = await page.locator("main").innerText();
  expect(text).not.toMatch(TODAY);
  // the bars, the table and the pages under them stand on one close, and it is said; only a company's own box moves with its price
  await expect(page.locator("main")).toContainText("at the last close, before today's trading");
  for (const [one, other] of [["₹6.15 lakh cr", "₹6.09 lakh cr"], ["₹2.56 lakh cr", "₹2.55 lakh cr"], ["21.0x", "20.9x"], ["19.3x", "19.1x"]]) {
    expect(text).toContain(one);
    expect(text).not.toContain(other);
  }
  await sane(page, errors);
});

test("a theme while the market is open names no close of today", async ({ page }, info) => {
  test.setTimeout(240_000);
  const name = "India steel and mining", errors = await open(page, `/research/themes?region=IN&q=${encodeURIComponent(name)}`, name);
  await expect(page.getByTestId("theme-companies")).toContainText(/\d companies/, { timeout: 90_000 });
  await page.waitForTimeout(12_000);          // until its companies' own candles are read (the stored rows of the last close stand in at first)
  await shot(page, "hours-theme", info.project.name);
  const text = await page.locator("main").innerText();
  expect(text).toContain(DAY);
  expect(text).not.toMatch(TODAY);
  await sane(page, errors);
});
