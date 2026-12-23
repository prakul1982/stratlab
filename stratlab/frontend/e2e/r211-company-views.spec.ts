import { expect, test } from "@playwright/test";
import { open, sane } from "./pages-kit";

// R211 (the owner, 24 Dec): the company page in three views, so the deck's part never pushes the overview about as it loads; and a cash flow
// calculator on the filed figures, every assumption the reader's, that opens on today's price. The figures are Maruti Suzuki's as filed.
const SHOTS = process.env.E2E_SHOTS;
const FACTS = { ok: true, symbol: "TATASTEEL", region: "IN", name: "Tata Steel Ltd", currency: "INR", unit: "₹ crore", price: 13450, price_at: "2026-12-23", market_cap: 422871,
  shares: 422871 / 13450, debt: 102, cash: 3200, capex_estimated: true,
  years: [{ year: "Mar 2022", sales: 88330, fcf: -1200 }, { year: "Mar 2023", sales: 118410, fcf: -9432 }, { year: "Mar 2024", sales: 141858, fcf: 8029 },
    { year: "Mar 2025", sales: 152913, fcf: 5260 }, { year: "Mar 2026", sales: 183316, fcf: 8909 }] };

test("a company's page: three views, and the calculator opens on today's price and follows the reader's inputs", async ({ page }, info) => {
  test.setTimeout(120_000);
  await page.route("**/research/deep/TATASTEEL/dcf*", (r) => r.fulfill({ json: FACTS }));
  const errors = await open(page, "/research/IN/TATASTEEL", "Key numbers");
  const seg = page.getByRole("radiogroup", { name: "Show" });
  await expect(page.getByTestId("company-web")).toBeHidden();                 // the full analysis waits behind its own view
  await seg.getByRole("radio", { name: /DCF/ }).click();
  await expect(page).toHaveURL(/view=dcf/);
  await expect(page.locator("#co-numbers")).toBeHidden();
  const card = page.getByTestId("dcf"), share = page.getByTestId("dcf-share");
  await expect(share).toHaveText("₹13,450");
  await expect(card).toContainText("It opens at the growth that makes the sum equal today's price");
  await expect(page.getByTestId("dcf-out")).toContainText("the same");
  await expect(card.getByRole("table", { name: /Value a share by discount rate/ }).getByRole("row")).toHaveCount(6);
  // a number typed, then a slider moved: the value follows, and is only set against the price in figures
  const rate = card.getByRole("textbox", { name: "Discount rate, %" });
  await rate.fill("14"); await rate.press("Enter");
  await expect(share).not.toHaveText("₹13,450");
  await expect(page.getByTestId("dcf-out")).toContainText(/\d+\.\d% below/);
  await card.getByRole("slider", { name: "Sales growth a year, years 1 to 5" }).press("ArrowRight");
  await expect(card).not.toContainText(/undervalued|overvalued|fair value|cheap/i);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/dcf-${info.project.name}.png`, fullPage: true });
  await card.getByRole("button", { name: "Reset" }).click();
  await expect(share).toHaveText("₹13,450");
  await sane(page, errors);
  // back to the overview, as it was left
  await seg.getByRole("radio", { name: "Overview" }).click();
  await expect(page.locator("#co-numbers")).toBeVisible();
  await expect(page).not.toHaveURL(/view=/);
});

test("a bank's calculator says why it has none", async ({ page }) => {
  await page.route("**/research/deep/HDFCBANK/dcf*", (r) => r.fulfill({ json: { ok: false, why: "A bank, lender or insurer isn't valued on free cash flow: its cash flow moves with its loans and deposits." } }));
  await open(page, "/research/IN/HDFCBANK?view=dcf", "isn't valued on free cash flow");
  await expect(page.getByTestId("dcf-none")).toBeVisible();
});
