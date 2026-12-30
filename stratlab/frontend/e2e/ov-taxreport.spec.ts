import { expect, test, type Page } from "@playwright/test";
import { openAll, openRow, moreFilters } from "./calm-kit";
import { API, open, sane, sessionAs, settle, touchable } from "./pages-kit";
import { giveTools, TITLE, yearTotal } from "./tax-kit";

// The tax report as approved (30 Dec 2026). The owner's rule: nothing is lost. Every figure, column, filter, choice, download, note and state the page had is found here, open or one press away, and the
// figures are the server's (GET /tax and GET /money/advance-tax).
const rupees = (v: number) => `${v < 0 ? "−" : ""}₹${Math.abs(Math.round(v)).toLocaleString("en-IN")}`, digits = (s: string) => Number(s.replace(/[^\d]/g, ""));
const as = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`);
const sums = async (page: Page, label: string) => (await page.getByRole("list", { name: label, exact: true }).locator(".kb-big").allInnerTexts()).map(digits);

test("the year's tax adds up, the next payment is Tax tools' own, and every part, filter and figure is there", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 326 : 329, auth = { Authorization: `Bearer load-${n}` };
  await giveTools(request, `load-${n}`);
  // a US share sold in the year, so the part on US shares has a sale to show
  expect((await request.delete(`${API}/money/us-tax`, { headers: auth })).ok()).toBeTruthy();
  for (const [d, side, price] of [["2025-05-06", "B", 200], ["2026-06-10", "S", 230]]) expect((await request.post(`${API}/money/us-tax/trades`, { headers: auth, data: { d, side, sym: "AAPL", qty: 2, price, fees: 1 } })).ok()).toBeTruthy();
  const errors = await open(page, "/tax-report?fy=2026", TITLE, as(n));
  await settle(page);
  const y = (await (await request.get(`${API}/tax`, { headers: auth })).json()).years.find((x: { fy: number }) => x.fy === 2026), adv = await (await request.get(`${API}/money/advance-tax?fy=2026`, { headers: auth })).json();

  // the tax: on the income plus on the sales
  expect(await yearTotal(page)).toBe(rupees(y.total.total));
  const [total, ...parts] = await sums(page, "Tax for FY 2026-27");
  expect(total).toBe(Math.round(y.total.total)); expect(Math.abs(parts.reduce((a, b) => a + b, 0) - total)).toBeLessThanOrEqual(parts.length);
  // the next payment: its day and its amount are Tax tools', and a press opens what is paid
  const next = adv.schedule.instalments[adv.schedule.next], card = page.getByTestId("tax-next");
  await expect(card).toContainText(rupees(next.to_pay)); await expect(card).toContainText(String(Number(next.date.slice(8)))); await expect(card).not.toContainText("today");
  await card.getByRole("button", { name: "Next to pay" }).click();
  const paid = page.locator('[id="tax-paid"]');
  await expect(paid.getByTestId("tax-standing")).toBeVisible({ timeout: 30_000 });
  const [left, tax, ...less] = await sums(page, "Estimated tax less taxes paid"), interest = less.length > 2 ? less[2] : 0;
  expect(Math.abs(tax - less[0] - less[1] + interest - left)).toBeLessThanOrEqual(3); expect(left).toBe(Math.round(adv.standing.amount));
  await expect(paid.getByRole("table", { name: "Tax payments" })).toContainText("₹20,000");
  // the two regimes, line by line
  const o = y.other_regime;
  await expect(page.getByTestId("tax-regimes")).toContainText(rupees(Math.max(o.total, y.total.total)));
  await page.getByTestId("tax-regimes").getByRole("button", { name: "See both" }).click();
  for (const r of [y.total, o]) await expect(page.getByRole("region", { name: r.regime === "new" ? "New regime" : "Old regime", exact: true })).toContainText(rupees(r.total));

  // how the gains are taxed: a box a rate and a loss, each with the server's tax
  const figs = page.getByTestId("tax-gain-figures");
  for (const v of [y.stcg.net, y.ltcg.net, y.exemption.used, y.exemption.limit, y.tax_with_cess]) await expect(figs).toContainText(rupees(v));
  await expect(page.getByTestId("tax-bars").getByRole("listitem").filter({ has: page.locator(".kb-card") })).toHaveCount(y.buckets.length + (y.losses?.st ? 1 : 0) + (y.losses?.lt ? 1 : 0) + (y.brought_forward ?? []).length);

  // the sales: one list, every sale once, and a row pressed has what the table had
  const rows = page.getByTestId("tax-sale");
  await expect(rows).toHaveCount(y.count);
  expect(await page.getByRole("table", { name: "Realised sales" }).count()).toBe(0);
  const first = rows.filter({ hasText: "INDIGO" }).first(), s = y.rows.find((r: { key: string }) => /INDIGO/.test(r.key));
  await first.getByRole("button", { name: "INDIGO" }).click();
  for (const t of ["Shares", "Bought at", "Sold at", "Held", "Taxed at", `${rupees(s.cost)} in all`, `${rupees(s.sale)} in all`]) await expect(first).toContainText(t);
  for (const name of ["Term", "Sort", "Group by"]) await expect(page.getByRole("combobox", { name, exact: true })).toBeAttached();
  for (const id of ["tax-year", "tax-regime", "tax-broker"]) await expect(page.getByTestId(id)).toBeAttached();
  // (changed on purpose, 30 Dec 2026: one row of drop-downs; the colour and the columns are under More filters with the rest)
  await moreFilters(page);
  await expect(page.getByTestId("column-pick")).toBeAttached(); await expect(page.getByRole("combobox", { name: "Colour by", exact: true })).toBeAttached();
  for (const id of ["tax-gain", "tax-days"]) await expect(page.getByTestId(id)).toBeAttached();
  await expect(page.locator('[id="tax-sales"]').getByRole("button", { name: /CSV/ })).toBeAttached();

  // the title row's three buttons
  await page.getByTestId("tax-download").click();
  for (const f of ["Download Excel", "Download CSV", "Download PDF summary"]) await expect(page.getByRole("button", { name: f, exact: true })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("tax-income")).toBeVisible(); await expect(page.getByTestId("tax-upload")).toBeVisible();

  // eight boxes and the foot: what each holds
  const words: [string, (string | RegExp)[]][] = [
    ["tax-steps", ["Total tax breakdown", "Where the tax comes from", "Tax on F&O", "Covers only the income you enter", "Read it in words"]], ["tax-rates", ["How FY 2026-27 adds up", "After set-off", "Taxable", "above the yearly exemption"]],
    ["tax-paid", ["Add a payment", "Add TDS or TCS", "Fill from AIS or Form 26AS"]], ["tax-filed", ["Upload your filed ITR (JSON)", "Enter by hand"]], ["tax-below", ["below cost", "What is tax-loss harvesting?"]],
    ["tax-fno", ["Intraday trades, kept apart", "F&O, commodity and currency", "speculative business income"]], ["tax-other", ["Mutual funds", "US stocks, in Indian tax", "Schedule FA"]], ["tax-check", [/Nothing left to check|My Holdings|31 January 2018/]], ["tax-made", ["Delete my tax data"]]];
  for (const [id, has] of words) { const part = await openRow(page, id); for (const w of has) await expect(part.or(page.locator(`.kb-panel:has(> [id="${id}"])`)).first(), `${id}: ${w}`).toContainText(w, { ignoreCase: true }).catch(async (e) => { if (await part.getByLabel(String(w)).count()) return; throw e; }); }
  await expect(page.getByTestId("tax-notes")).toContainText("Estimate only.");
  await openAll(page);
  await expect(page.getByText(/paid today|by today/)).toHaveCount(0);
  await sane(page, errors);
  if (phone) await touchable(page);
});

test("To check opens by itself when something waits, and a link to a part wins over it", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 326 : 329, auth = { Authorization: `Bearer load-${n}` };
  expect((await request.delete(`${API}/tax`, { headers: auth })).ok()).toBeTruthy();
  const csv = "Date,Symbol,ISIN,Type,Quantity,Price\n2026-05-04,INFY,INE009A01021,BUY,10,1000\n2026-08-03,INFY,INE009A01021,SELL,10,1100\n2026-06-10,WIPRO,INE075A01022,SELL,12,240\n";
  expect((await request.post(`${API}/tax/import`, { headers: auth, data: { filename: "trades.csv", data: Buffer.from(csv).toString("base64"), mode: "replace" } })).ok()).toBeTruthy();
  const errors = await open(page, "/tax-report?fy=2026", TITLE, as(n));
  await settle(page);
  await expect(page.locator('[id="tax-check"]')).toContainText("12 shares sold with no purchase", { timeout: 30_000 });
  await expect(page.locator('[data-row="tax-check"]')).toContainText("to look at");
  await expect(page.getByTestId("tax-head-missing")).toContainText("1 sale not counted");
  // the owner's figure is said to be without it, and "Which" leads here
  await page.goto("/tax-report?fy=2026&open=tax-below");
  await expect(page.locator('[id="tax-below"]')).toBeVisible({ timeout: 30_000 }); await expect(page.locator('[id="tax-check"]')).toHaveCount(0);
  await page.getByTestId("tax-head-missing").getByRole("link", { name: "Which" }).click();
  await expect(page.locator('[id="tax-check"]')).toBeVisible();
  await sane(page, errors);
  await request.delete(`${API}/tax`, { headers: auth });
});
