import { expect, test, type APIRequestContext } from "@playwright/test";
import { API, open, sane, sessionAs, settle, touchable } from "./pages-kit";

// US stocks tax as approved (30 Dec 2026). Nothing the page had is lost: every figure, column, download, note and state is found here, open or one press away, and the figures are
// the server's (GET /money/us-tax). Each project has its own accounts, given made-up trades.
const rupees = (v: number) => `${v < 0 ? "−" : ""}₹${Math.abs(Math.round(v)).toLocaleString("en-IN")}`, digits = (s: string) => Number(s.replace(/[^\d]/g, ""));
const as = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`), H = (n: number) => ({ Authorization: `Bearer load-${n}` });
const TRADES = [["2022-01-10", "B", "AAPL", 10, 150], ["2025-05-06", "B", "MSFT", 5, 400], ["2025-08-20", "B", "NVDA", 12, 170], ["2025-09-15", "S", "AAPL", 8, 226], ["2025-12-15", "S", "MSFT", 2, 380], ["2026-02-15", "S", "GOOG", 1, 200]] as const;
async function give(request: APIRequestContext, n: number, trades: readonly (readonly [string, string, string, number, number])[]) {
  expect((await request.delete(`${API}/money/us-tax`, { headers: H(n) })).ok()).toBeTruthy();
  for (const [d, side, sym, qty, price] of trades) expect((await request.post(`${API}/money/us-tax/trades`, { headers: H(n), data: { d, side, sym, qty, price, fees: 1 } })).ok()).toBeTruthy();
  if (!trades.length) return;
  const csv = "Date,Symbol,Amount,TDS,Currency\n2025-05-15,AAPL,40.5,10.13,USD\n2025-08-14,AAPL,38.2,9.55,USD\n2025-09-11,MSFT,16.6,4.15,USD\n";
  expect((await request.post(`${API}/money/dividends/import?filename=us.csv`, { headers: { ...H(n), "Content-Type": "text/csv" }, data: Buffer.from(csv) })).ok()).toBeTruthy();
  expect((await request.put(`${API}/tax/inputs`, { headers: H(n), data: { fy: 2025, salary: 2400000, other: 2400000, regime: "new", age: "below60", resident: true } })).ok()).toBeTruthy();
}

test("the year, each sale, the dividends and the lots are the server's own, and every part is there", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 320 : 323;
  await give(request, n, TRADES);
  const errors = await open(page, "/money/us-tax", "Tax on your US shares", as(n));
  await settle(page);
  const v = await (await request.get(`${API}/money/us-tax?fy=2025`, { headers: H(n) })).json(), y = v.years.find((x: { fy: number }) => x.fy === 2025), d = y.dividends;
  await expect(page.getByTestId("us-tax-year")).toBeAttached();
  const year = page.getByTestId("us-year");
  for (const x of [y.lt, y.st, d.inr, d.ftc.credit]) await expect(year).toContainText(rupees(x));
  for (const to of ["tax report", "ITR export"]) await expect(year.getByRole("link", { name: to })).toBeVisible();

  // a row a sale; its rate, its dollars and its days are there when it opens
  const sales = page.getByTestId("us-sale");
  await expect(sales).toHaveCount(y.rows.length);
  const long = y.rows.find((r: { symbol: string }) => r.symbol === "AAPL"), row = sales.filter({ hasText: "AAPL" }).first();
  for (const t of ["Long-term", rupees(long.cost), rupees(long.sale), rupees(long.gain), `₹${long.rate_buy.rate.toFixed(2)} a dollar`, `₹${long.rate_sell.rate.toFixed(2)} a dollar`]) await expect(row).toContainText(t);
  await row.getByRole("button", { name: "AAPL" }).first().click();
  for (const t of ["Bought", "10 Jan 2022", "Cost in dollars", "Sale in dollars", "12.5%", "rate of"]) await expect(row).toContainText(t);
  await expect(sales.filter({ hasText: "MSFT" })).toContainText("Short-term");
  await expect(page.getByTestId("us-sales")).toContainText("Rule 115");

  // the credit adds up: what the US kept, less what can't be claimed
  const divs = page.getByTestId("us-dividends"), sum = (await divs.getByRole("list", { name: "US dividends and credit" }).locator(".kb-big").allInnerTexts()).map(digits);
  expect(Math.abs(sum[0] - sum[1] - sum[2])).toBeLessThanOrEqual(1);
  expect(sum[2]).toBe(Math.round(d.ftc.credit));
  await divs.getByRole("group", { name: "Dividends by stock" }).getByRole("button", { name: "AAPL" }).first().click();
  for (const t of ["Dividends", "$78.70", "Indian tax on it", "Can't claim"]) await expect(divs).toContainText(t);
  await expect(page.getByTestId("us-ftc-form")).toContainText(/Form (67|44)/);

  const lots = page.getByTestId("us-lots");
  for (const l of v.open_lots) await expect(lots).toContainText(l.symbol);
  await expect(lots).toContainText(/long-term in \d+ months/);

  // the foreign shares list, a line a lot
  const fa = page.getByRole("region", { name: "Schedule FA" });
  await expect(fa.getByRole("combobox", { name: "Calendar year" })).toBeAttached();
  await fa.getByRole("button", { name: /^See the/ }).click();
  const table = fa.getByRole("table", { name: "Schedule FA" });
  for (const h of ["Entity", "Acquired", "Initial value", "Peak value", "Closing balance", "Income credited", "Sale proceeds"]) await expect(table).toContainText(h);
  await expect(table).toContainText(rupees(v.fa.rows[0].initial));
  for (const c of ["us-sales", "us-dividends", "us-lots"]) await expect(page.getByTestId(c).getByRole("button", { name: /CSV/ })).toBeAttached();
  const got = page.waitForEvent("download"); await fa.getByRole("button", { name: "Download CSV" }).click(); expect((await got).suggestedFilename()).toMatch(/schedule-FA-CY2025/);

  // a sale with no purchase is said, and the four boxes hold the rules
  await expect(page.getByRole("group", { name: "Holdings without purchases" })).toContainText("GOOG");
  const know = page.getByTestId("us-know");
  for (const [id, words] of [["us-deadlines", ["Schedule FA"]], ["us-rules", ["24 months", "12.5%", "₹1.25 lakh"]], ["us-rsu", ["Each vest is a purchase", "ESPP"]], ["us-working", ["resident", "SBI"]]] as const) {
    await know.locator(`[data-row="${id}"]`).click();
    for (const w of words) await expect(know).toContainText(w);
  }
  // (30 Dec 2026: every trade stands in its card from the start: no "See all", as on every list)
  await expect(page.getByTestId("us-trades").getByRole("row")).toHaveCount(v.trades.length + 1);
  await expect(page.getByRole("table", { name: "US trades", exact: true })).toContainText("GOOG");
  await expect(page.getByRole("note", { name: "Estimate only" })).toBeVisible();
  await sane(page, errors);
  if (phone) await touchable(page);
});

test("with nothing added the form stands open; a trade typed in brings the page, and deleting them all brings the form back", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 338 : 317;
  await give(request, n, []);
  const errors = await open(page, "/money/us-tax", "No US trades yet", as(n));
  const box = page.getByRole("group", { name: "Add a trade" });
  await expect(box).toBeVisible();
  await expect(page.getByTestId("us-upload-help")).toContainText("Vested");
  await box.getByRole("button", { name: "Add trade" }).click();
  await expect(box.getByRole("alert").first()).toBeVisible();                    // each box says what it needs
  await box.getByLabel("Trade date", { exact: true }).fill("2025-08-14");
  await box.getByLabel("Ticker").fill("aapl");
  await box.getByLabel("Shares").fill("3");
  await box.getByLabel("Price in dollars").fill("200");
  await box.getByRole("button", { name: "Add trade" }).click();
  await expect(page.getByTestId("us-lots")).toContainText("AAPL", { timeout: 30_000 });
  await page.getByTestId("us-add-trades").click();
  await expect(page.getByRole("group", { name: "Add a trade" })).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Delete all US trades" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete all US trades" }).click();
  await expect(page.getByText("No US trades yet")).toBeVisible({ timeout: 30_000 });
  await sane(page, errors);
  if (phone) await touchable(page);
});
