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
  // (changed on purpose, 30 Dec 2026, the tax report as approved: one list of sales in place of the picture and the table)
  const pic = page.locator('[id="tax-sales"]'), lanes = page.getByTestId("tax-lanes"), lines = page.getByTestId("tax-sale");
  await expect(pic).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("tax-on-sales")).toContainText(rupees(y.tax_with_cess));
  expect(await yearTotal(page)).toBe(rupees(y.total.total));
  // each rate's gains, split as the report splits them
  const bars = page.getByTestId("tax-bars");
  for (const b of y.buckets) { const bar = bars.getByRole("listitem").filter({ has: page.getByRole("region", { name: b.label, exact: true }) }); await expect(bar).toContainText(b.rate == null ? "At your slab rate" : `Tax ${rupees(b.tax)}`); if (b.taxable > 0) await expect(bar.getByRole("list", { name: `What ${b.label} is made of` })).toContainText(rupees(b.taxable)); }
  await expect(page.getByTestId("tax-gain-figures")).toContainText(rupees(y.exemption.used));
  // a row a sale, from the first bought, and its other figures a press away
  await expect(lines).toHaveCount(y.count);
  await expect(lines.first()).toContainText(/ITC.*Long-term.*20 Jun 2022.*15 Sep 2026.*\+₹42,600/s);
  await lines.first().getByRole("button", { name: "ITC" }).click();
  await expect(lines.first()).toContainText("1,548 days"); await expect(lines.first()).toContainText("long-term from ");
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
  // the list's own controls
  await page.getByRole("combobox", { name: "Sort" }).selectOption("loss");
  await expect(lines.first()).toContainText("TCS");
  await page.getByRole("combobox", { name: "Group by" }).selectOption("term");
  await expect(lanes.getByRole("heading", { name: "Long-term", exact: true })).toBeVisible();
  // (changed on purpose, 30 Dec 2026, the tax report as approved: "Draw" went with the picture, every sale is a row)
  await expect(page.getByTestId("tax-draw")).toHaveCount(0);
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
  // (changed on purpose, 30 Dec 2026, the tax report as approved: the total, the gains and the sales are always open; the working is the first of the eight boxes)
  for (const id of ["tax-total", "tax-gains", "tax-sales"]) await expect(page.locator(`[id="${id}"]`), id).toBeVisible({ timeout: 30_000 });
  await expect((await openRow(page, "tax-steps")).getByRole("table", { name: "Total tax breakdown" }).getByText("Estimated total tax")).toBeAttached();
  await expect((await openRow(page, "tax-paid")).getByRole("heading", { name: /Taxes paid and still to pay, FY 2026-27/ })).toBeVisible();
  await expect((await openRow(page, "tax-filed")).getByRole("button", { name: "Enter by hand" })).toBeVisible();
  await expect((await openRow(page, "tax-made")).getByRole("button", { name: "Delete my tax data" })).toBeVisible();
  await openAll(page);
  for (const id of ["tax-rates", "tax-paid", "tax-filed", "tax-below", "tax-fno", "tax-other"]) await expect(page.locator(`[id="${id}"]`), id).toBeVisible();
  for (const [name, ext] of [["Download Excel", "xlsx"], ["Download CSV", "csv"], ["Download PDF summary", "pdf"]]) expect(await download(page, name)).toBe(`stratlab-tax-FY-2026-27.${ext}`);
  // the income is typed in its box, which shuts, and the estimate follows
  const before = await yearTotal(page), box = await incomeBox(page);
  await box.getByRole("textbox", { name: "Salary and other income", exact: true }).fill("2400000");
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
