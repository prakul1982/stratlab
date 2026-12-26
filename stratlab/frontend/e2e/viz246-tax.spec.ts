import { expect, test } from "@playwright/test";
import { clearFilters, moreFilters, openAll, openRow, rowCount, typeCustom } from "./calm-kit";
import { API, open, sane, sessionAs, settle, touchable } from "./pages-kit";
import { BOOKS, download, giveTrades, incomeBox, TITLE, uploadTrades, yearTotal } from "./tax-kit";

// web246, page 60: the capital gains tax report with its picture first. Every figure on the page is the report's own (GET /tax).
const who = (phone: boolean, d: number, p: number) => (phone ? p : d);
const as = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`);
const rupees = (v: number) => `${v < 0 ? "−" : ""}₹${Math.abs(Math.round(v)).toLocaleString("en-IN")}`;

test("the year's figures, bars and sales are the report's own, and the filters and the picture's controls work on them", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = who(phone, 161, 164);
  await giveTrades(request, `load-${n}`, BOOKS, 1800000);
  const rep = await (await request.get(`${API}/tax`, { headers: { Authorization: `Bearer load-${n}` } })).json(), y = rep.years.find((x: { fy: number }) => x.fy === 2026);
  const errors = await open(page, "/tax-report?fy=2026", TITLE, as(n));
  await settle(page);
  const pic = page.getByTestId("tax-picture"), lanes = pic.getByRole("list", { name: "Sales in FY 2026-27" }), lines = lanes.getByRole("listitem");
  await expect(pic).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("tax-on-sales")).toContainText(rupees(y.tax_with_cess));
  expect(await yearTotal(page)).toBe(rupees(y.total.total));
  // each rate's gains, split as the report splits them
  const bars = page.getByTestId("tax-bars");
  for (const b of y.buckets) { const bar = bars.getByRole("listitem").filter({ hasText: b.label }).first(); await expect(bar).toContainText(`Tax ${rupees(b.tax)}`); if (b.taxable > 0) await expect(bar).toContainText(`${rupees(b.taxable)} taxed`); }
  await expect(bars).toContainText(`${rupees(y.exemption.used)} tax-free`);
  // a line a sale, from the first bought, said whole for a screen reader, and the list under it has the same sales
  await expect(lines).toHaveCount(y.count);
  await expect(lines.first()).toContainText(/ITC: bought 20 Jun 2022, sold 15 Sep 2026, held 1,548 days, long-term, a gain of ₹42,600/);
  await expect(rowCount(page, "tax-sales")).toHaveText(String(y.count));

  // the filters: the lanes and the list follow; the year's tax does not
  await page.getByRole("combobox", { name: "Term" }).selectOption("ST");
  await expect(lines).toHaveCount(3); await expect(rowCount(page, "tax-sales")).toHaveText("3");
  await expect(page.getByTestId("tax-on-sales")).toContainText(rupees(y.tax_with_cess));
  await page.getByTestId("tax-broker").selectOption({ index: 1 });
  await expect.poll(() => lines.count()).toBeLessThan(3);
  await clearFilters(page);
  await expect(lines).toHaveCount(y.count);
  await moreFilters(page);
  await typeCustom(page, "tax-days", "700", "900");
  await expect(lines).toHaveCount(2);                          // HAL's 728 days and Bharti's 860
  await typeCustom(page, "tax-gain", "", "13000");
  await expect(lines).toHaveCount(1);
  await clearFilters(page);
  await page.getByRole("searchbox", { name: "Find a stock" }).or(page.getByRole("textbox", { name: "Find a stock" })).first().fill("bharti");
  await expect(lines).toHaveCount(2);
  await page.getByRole("searchbox", { name: "Find a stock" }).or(page.getByRole("textbox", { name: "Find a stock" })).first().fill("no such stock");
  await expect(pic.getByText("No sale matches these filters")).toBeVisible();
  await pic.getByRole("button", { name: "Clear filters" }).click();
  // the picture's own controls
  await pic.getByRole("combobox", { name: "Sort" }).selectOption("loss");
  await expect(lines.first()).toContainText("TCS");
  await pic.getByRole("combobox", { name: "Group by" }).selectOption("term");
  await expect(lanes.getByText("Long-term", { exact: true })).toBeVisible();
  await typeCustom(page, "tax-draw", "2");
  await expect(pic).toContainText(`2 of ${y.count} sales drawn`);
  // the other regime's total is the report's own, and says whose choice it isn't
  await page.getByTestId("tax-regime").selectOption(y.other_regime.regime);
  await expect(page.getByTestId("tax-year-total")).toContainText(rupees(y.other_regime.total)); await expect(page.getByTestId("tax-year-total")).toContainText("your own choice");
  expect(new URL(page.url()).searchParams.get("regime")).toBe(y.other_regime.regime);
  await sane(page, errors);
  if (phone) await touchable(page);
});

test("the parts under the picture, the three files and Your income", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = who(phone, 167, 182);
  await giveTrades(request, `load-${n}`);
  const errors = await open(page, "/tax-report?fy=2026", TITLE, as(n));
  await settle(page);
  // the sales, the total and how it was got are always open; the rest are tabs
  for (const id of ["tax-sales", "tax-total", "tax-steps"]) await expect(page.locator(`[id="${id}"]`), id).toBeVisible({ timeout: 30_000 });
  await expect(page.locator('[id="tax-steps"]').getByRole("table", { name: "Total tax breakdown" }).getByText("Estimated total tax")).toBeAttached();
  await expect((await openRow(page, "tax-paid")).getByRole("heading", { name: /Taxes paid and still to pay, FY 2026-27/ })).toBeVisible();
  await expect((await openRow(page, "tax-filed")).getByRole("button", { name: "Enter by hand" })).toBeVisible();
  await expect((await openRow(page, "tax-made")).getByRole("button", { name: "Delete my tax data" })).toBeVisible();
  await openAll(page);
  for (const id of ["tax-rates", "tax-paid", "tax-filed", "tax-below", "tax-fno", "tax-other"]) await expect(page.locator(`[id="${id}"]`), id).toBeVisible();
  for (const [name, ext] of [["Download Excel", "xlsx"], ["Download CSV", "csv"], ["Download PDF summary", "pdf"]]) expect(await download(page, name)).toBe(`stratlab-tax-FY-2026-27.${ext}`);
  // the income is typed in its box, which shuts, and the estimate follows
  const before = await yearTotal(page), box = await incomeBox(page);
  await box.getByRole("textbox", { name: "Other income", exact: true }).fill("2400000");
  await box.getByRole("button", { name: "Save and update" }).click();
  await expect(box).toHaveCount(0);
  await expect.poll(() => yearTotal(page)).not.toBe(before);
  // "add it" beside the figure opened the box while nothing was entered; now it is gone
  await expect(page.getByTestId("tax-head-missing")).toHaveCount(0);
  await sane(page, errors);
});

test("an empty account says so and starts from one file: the picture comes without a reload", async ({ page, request }, info) => {
  const n = who(info.project.name === "phone", 173, 176);
  await giveTrades(request, `load-${n}`, null);
  const errors = await open(page, "/tax-report", TITLE, as(n));
  await settle(page);
  await expect(page.getByTestId("tax-head-empty")).toContainText("No trades yet");
  await expect(page.getByTestId("tax-picture")).toHaveCount(0); await expect(page.getByTestId("tax-download")).toHaveCount(0);
  const chooser = page.waitForEvent("filechooser");
  await page.locator(".calm-actions").getByRole("button", { name: "Upload trades" }).click();
  await chooser;
  await uploadTrades(page, Object.entries(BOOKS).map(([name, text]) => ({ name, mimeType: "text/csv", buffer: Buffer.from(text) })));
  await expect(page.getByTestId("tax-read")).toContainText(/Read 2 files: 19 trades added/, { timeout: 60_000 });
  await expect(page.getByTestId("tax-picture")).toBeVisible();
  await page.getByTestId("tax-upload").click();
  await expect(page.getByRole("group", { name: "Upload your trades" })).toContainText("19 trades from 2 files");
  await sane(page, errors);
});
