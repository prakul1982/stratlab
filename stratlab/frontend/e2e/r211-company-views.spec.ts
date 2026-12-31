import { expect, test } from "@playwright/test";
import { open, sane } from "./pages-kit";
import { openRow } from "./calm-kit";

// R211 (the owner, 24 Dec): the company page in three views, so the deck's part never pushes the overview about as it loads; and a cash flow
// calculator on the filed figures, every assumption the reader's, that opens on today's price. The figures are Maruti Suzuki's as filed.
const SHOTS = process.env.E2E_SHOTS;
const FACTS = { ok: true, symbol: "TATASTEEL", region: "IN", name: "Tata Steel Ltd", currency: "INR", unit: "₹ crore", price: 13450, price_at: "2026-12-23", market_cap: 422871,
  shares: 422871 / 13450, debt: 102, cash: 3200, capex_estimated: true,
  years: [{ year: "Mar 2022", sales: 88330, fcf: -1200, op: 5752, dep: 2789, tax_pct: 17, capex: 2986, interest: 127, debt: 426, wc_days: -30 },
    { year: "Mar 2023", sales: 118410, fcf: -9432, op: 13122, dep: 4846, tax_pct: 21, capex: 20247, interest: 252, debt: 1248, wc_days: -30 },
    { year: "Mar 2024", sales: 141858, fcf: 8029, op: 18626, dep: 5256, tax_pct: 23, capex: 8772, interest: 194, debt: 119, wc_days: -26 },
    { year: "Mar 2025", sales: 152913, fcf: 5260, op: 20224, dep: 5608, tax_pct: 26, capex: 10920, interest: 194, debt: 87, wc_days: -24 },
    { year: "Mar 2026", sales: 183316, fcf: 8909, op: 21530, dep: 6742, tax_pct: 23, capex: 10191, interest: 239, debt: 102, wc_days: -29 }] };

test("a company's page: three views, and the calculator opens on today's price and follows the reader's inputs", async ({ page }, info) => {
  test.setTimeout(120_000);
  await page.route("**/research/deep/TATASTEEL/dcf*", (r) => r.fulfill({ json: FACTS }));
  const errors = await open(page, "/research/IN/TATASTEEL", "Key numbers");
  const seg = page.getByRole("radiogroup", { name: "Show" });
  await expect(page.getByTestId("company-web")).toBeHidden();                 // the full analysis waits behind its own view
  await seg.getByRole("radio", { name: "Value it yourself" }).click();      // (its name since 30 Dec 2026, the company page as approved; the DCF)
  await expect(page).toHaveURL(/view=dcf/);
  await expect(page.locator("#co-numbers")).toBeHidden();
  const card = page.getByTestId("dcf"), share = page.getByTestId("dcf-share");
  // Release 229 (the owner: "put this above where its visible"): the Excel model is offered before the first box to fill in
  await expect(card.getByTestId("dcf-workbook")).toHaveText("Excel model");
  expect((await card.getByTestId("dcf-workbook").boundingBox())!.y).toBeLessThan((await share.boundingBox())!.y);
  await expect(share).toHaveText("₹13,450");
  await expect(card).toContainText("It opens at the growth that makes the sum equal today's price");
  await expect(page.getByTestId("dcf-out")).toContainText("the same");
  await expect(card.getByRole("table", { name: /Value a share by discount rate/ }).getByRole("row")).toHaveCount(6);
  // rel217: the whole table on a phone, no column behind a sideways swipe
  expect(await card.getByRole("table", { name: /Value a share by discount rate/ }).evaluate((x) => { const w = x.parentElement!; return w.scrollWidth - w.clientWidth; })).toBeLessThanOrEqual(1);
  // web246 (the owner's pick 45): the filed cash and the ten years ahead as bars, and how the sum adds up to the shares
  await expect(page.getByTestId("cash-ahead")).toHaveAttribute("data-n", "15");
  await expect(page.getByTestId("cash-ahead").getByRole("img")).toHaveAttribute("aria-label", /Filed: ’22 −₹1,200 cr.*Ahead, worth today: ’27 .*Every year after year ten: ₹/);
  await expect(page.getByTestId("viz-steps").getByRole("listitem")).toHaveText([/^First ten years₹/, /^Every year after₹/, /^Less borrowings−₹102 cr/, /^Plus cash₹3,200 cr/, /^All the shares₹.*, over 31.4 crore shares$/]);
  await card.getByRole("combobox", { name: "Years drawn" }).selectOption({ label: "Custom…" });
  await card.getByRole("textbox", { name: /, number/ }).fill("12"); await page.keyboard.press("Enter");
  await expect(page.getByTestId("cash-ahead")).toHaveAttribute("data-n", "12");
  // a number typed, then a slider moved: the value follows, and is only set against the price in figures
  const rate = card.getByRole("textbox", { name: "Discount rate, %" });
  await rate.fill("14"); await rate.press("Enter");
  await expect(share).not.toHaveText("₹13,450");
  await expect(page.getByTestId("dcf-out")).toContainText(/\d+\.\d% below/);
  // the Excel model beside it is asked for with what the reader typed
  await page.route("**/research/deep/TATASTEEL/workbook*", (r) => r.fulfill({ status: 503, json: { error: "x", message: "Not now." } }));
  const [asked] = await Promise.all([page.waitForRequest(/\/research\/deep\/TATASTEEL\/workbook/), card.getByTestId("dcf-workbook").click()]);
  expect(new URL(asked.url()).searchParams.get("dcf")).toBe("rate~14");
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

// rel217 (the owner, 24 Dec: "make a option of basic dcf and complex dcf"): the calculator's Full view builds the cash flow and the rate from their parts
test("the full calculator opens on today's price too, follows its own inputs, and keeps the basic one's", async ({ page }, info) => {
  test.setTimeout(120_000);
  await page.route("**/research/deep/TATASTEEL/dcf*", (r) => r.fulfill({ json: FACTS }));
  const errors = await open(page, "/research/IN/TATASTEEL?view=dcf", "Value a share at your inputs");
  const card = page.getByTestId("dcf"), share = page.getByTestId("dcf-share"), out = page.getByTestId("dcf-out");
  await card.getByRole("textbox", { name: "Discount rate, %" }).fill("14"); await card.getByRole("textbox", { name: "Discount rate, %" }).press("Enter");
  const basic = await share.textContent();
  // what was typed is in the address, so a reload or a shared link opens the same sum (31 Dec 2026: it opened at its first figures again)
  await expect(page).toHaveURL(/dcf=rate%7E14|dcf=rate~14/);
  await page.reload();
  await expect(share).toHaveText(basic!);
  await expect(card.getByRole("textbox", { name: "Discount rate, %" })).toHaveValue("14.0");
  await card.getByRole("combobox", { name: "Sum", exact: true }).selectOption({ label: "Full" });      // (changed on purpose, web246: a pick in the row of filters)
  await expect(share).toHaveText("₹13,450");
  await expect(out).toContainText("the same"); await expect(out).toContainText("Discount rate");
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/dcf-full-${info.project.name}.png`, fullPage: true });
  // the margin up: worth more; an exit multiple in place of growth forever: its own input appears and the rates' table goes
  const margin = card.getByRole("textbox", { name: "EBITDA margin, %" });
  await margin.fill("15"); await margin.press("Enter");
  await expect(out).toContainText(/\d+\.\d% above/);
  await expect(card.getByRole("table", { name: /Value a share by discount rate/ }).getByRole("row")).toHaveCount(6);
  await card.getByRole("radiogroup", { name: "The years after year ten" }).getByRole("radio", { name: "Exit multiple" }).click();
  await expect(card.getByRole("textbox", { name: "EV/EBITDA at year ten, x" })).toBeVisible();
  await expect(card.getByRole("table", { name: /Value a share by discount rate/ })).toHaveCount(0);
  await openRow(page, "dcf-years");      // (web246: under the picture)
  await expect(card.getByRole("table", { name: /ten years of the full sum/ }).getByRole("row")).toHaveCount(11);
  await expect(card).not.toContainText(/undervalued|overvalued|fair value|cheap/i);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/dcf-full-changed-${info.project.name}.png`, fullPage: true });
  await card.getByRole("button", { name: "Reset" }).click();
  await expect(share).toHaveText("₹13,450");
  // the basic view as it was left
  await card.getByRole("combobox", { name: "Sum", exact: true }).selectOption({ label: "Basic" });
  await expect(share).toHaveText(basic!);
  await sane(page, errors);
});

// (Release 226: a bank has a calculator of its own, on its book value; only one with no book value stored says why it has none)
test("a bank is valued on its book value and return on equity", async ({ page }, info) => {
  const years = [2022, 2023, 2024, 2025, 2026].map((y, i) => ({ year: `Mar ${y}`, worth: 250000 + 60000 * i, roe: 15 + (i % 3) }));
  await page.route("**/research/deep/HDFCBANK/dcf*", (r) => r.fulfill({ json: { ok: true, basis: "book", symbol: "HDFCBANK", region: "IN", name: "HDFC Bank Ltd", currency: "INR", unit: "₹ crore",
    years, price: 1700, price_at: "2026-12-24", market_cap: 1300000, shares: 764.7 } }));
  const errors = await open(page, "/research/IN/HDFCBANK?view=dcf", "Return on equity");
  const card = page.getByTestId("dcf"), share = page.getByTestId("dcf-share");
  // Release 229 (the owner: "put this above where its visible"): the Excel model is offered before the first box to fill in
  await expect(card.getByTestId("dcf-workbook")).toHaveText("Excel model");
  expect((await card.getByTestId("dcf-workbook").boundingBox())!.y).toBeLessThan((await share.boundingBox())!.y);
  await expect(share).toHaveText("₹1,700");
  await card.getByRole("textbox", { name: "Return on equity, %" }).fill("20");
  await card.getByRole("textbox", { name: "Return on equity, %" }).press("Enter");
  await expect(share).not.toHaveText("₹1,700");
  await expect(card).toContainText("Your value against it");
  await expect(card).not.toContainText(/undervalued|overvalued|fair value|cheap/i);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/dcf-bank-${info.project.name}.png`, fullPage: true });
  await card.getByRole("button", { name: "Reset" }).click();
  await expect(share).toHaveText("₹1,700");
  await sane(page, errors);
});

test("a bank with no book value stored says why it has no calculator", async ({ page }) => {
  await page.route("**/research/deep/HDFCBANK/dcf*", (r) => r.fulfill({ json: { ok: false, why: "A bank, lender or insurer is set against its book value, not its cash flow, and its yearly book value isn't stored." } }));
  await open(page, "/research/IN/HDFCBANK?view=dcf", "book value isn't stored");
  await expect(page.getByTestId("dcf-none")).toBeVisible();
});
