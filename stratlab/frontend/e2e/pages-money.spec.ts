import { readFileSync } from "node:fs";
import { worldDate, expect, test } from "@playwright/test";
import { sessionAs, open, sane, touchable, openWorking, API, HOLDINGS_FILES, settle, TRADEBOOKS, TAXPNL, MF } from "./pages-kit";
import { dividendBox, download, incomeBox, remindBox, REPORT, TITLE, uploadTrades, yearTotal } from "./tax-kit";
import { holdingsBox, holdingsList, tapRows, openRow } from "./calm-kit";

// My Holdings, the tax report, mutual funds and Tax tools, each driven from a file to its figures and back out.

test("my holdings: positions, sectors and facts per stock, then a broker file added", async ({ page, request }, info) => {
  // start from the owner's Zerodha file again: the other project's run of this test added a Groww file to the shared account
  const zerodha = "zerodha_console_holdings.xlsx";
  expect((await request.post(`${API}/holdings/import`, { headers: { Authorization: "Bearer admin-token" },
    data: { filename: zerodha, data: readFileSync(HOLDINGS_FILES + zerodha).toString("base64"), mode: "replace" } })).ok()).toBeTruthy();
  const errors = await open(page, "/holdings", "By sector");
  await settle(page);
  // (changed on purpose, Release 246, the calm rule: the picture leads, and the positions are behind Picture | List)
  await holdingsList(page);
  const table = page.getByRole("table", { name: "Positions" });
  await expect(table.getByText("RELIANCE", { exact: true })).toBeVisible();
  await expect(table.getByText("TINYCO", { exact: true })).toBeVisible();            // listed only on BSE
  await openRow(page, "h-file");                 // (changed on purpose, 30 Dec 2026, Holdings as approved: where the shares came from is the card of the file itself)
  await expect(page.getByText(/your Zerodha Console file/)).toBeVisible();
  await expect(table.getByRole("columnheader", { name: "Unrealised P&L", exact: true })).toBeVisible();
  await expect(table.getByRole("columnheader", { name: "Trend", exact: true })).toHaveCount(0);                 // the extra columns wait behind a click
  if (info.project.name === "desktop") {                                                         // so the table fits a 1280px screen
    await page.setViewportSize({ width: 1280, height: 900 });
    // (30 Dec 2026: the table measures its new box a frame after the window changes, so this waits for it to settle)
    await expect.poll(() => table.evaluate((t) => t.parentElement!.scrollWidth - t.parentElement!.clientWidth), { message: "the positions table needs a sideways swipe at 1280px" }).toBeLessThanOrEqual(1);
    await page.setViewportSize({ width: 1440, height: 1000 });
  }
  // (changed on purpose, Release 246: "Columns" names each extra one, in place of one button for all of them)
  await page.getByTestId("column-pick").locator("summary").click();
  for (const c of ["Trend", "Filings, 3 months"]) await page.getByRole("group", { name: "Columns" }).getByRole("checkbox", { name: c }).check();
  await page.getByTestId("column-pick").locator("summary").click();
  await tapRows(page, "Positions");
  await expect(table.getByText(/red flag/).first()).toBeVisible({ timeout: 30_000 });  // the QIP filing, once the facts arrive
  await expect(table.getByText(/Stage \d/).first()).toBeVisible();
  await page.reload();                                                                           // remembered on this device
  await expect(table.getByRole("columnheader", { name: "Trend", exact: true })).toBeVisible({ timeout: 30_000 });
  await openRow(page, "h-filings");
  await expect(page.getByTestId("behind").getByRole("heading", { name: "Recent filings", exact: true })).toBeVisible();   // (30 Dec 2026: by its heading; the list under it carries the same name for a screen reader)
  expect(await page.locator("main").innerText()).not.toMatch(/\b(buy|sell|accumulate|avoid)\b/i);
  // R15 #4: Add or Start again once the file is picked, then Read this file
  // (changed on purpose, Release 246, the calm rule: with holdings the import is a box under its button in the title row)
  await holdingsBox(page, "import");
  await page.getByLabel("Holdings file", { exact: true }).setInputFiles(HOLDINGS_FILES + "groww_holdings_statement.xlsx");
  await page.getByRole("radio", { name: "Add to my holdings" }).click();
  await page.getByRole("button", { name: "Read this file" }).click();
  await expect(page.getByText("Read as a Groww file")).toBeVisible({ timeout: 30_000 });   // matching a first file reads the stock lists
  // (updated on purpose: LIVE10B-024, the Groww file names stocks the Zerodha file holds, so adding waits for the user's word)
  await page.getByTestId("holdings-overlap").getByRole("button", { name: "Add these shares too" }).click();
  await expect(page.getByText(/Read as a Groww file: \d+ stocks? saved/)).toBeVisible({ timeout: 30_000 });
  const missed = page.getByRole("table", { name: "Lines that couldn't be matched" });
  await expect(missed.getByText(/INE000X01000/)).toBeVisible();
  await expect(table.getByText("INFY", { exact: true })).toBeVisible();
  await sane(page, errors);
  if (info.project.name === "phone") await touchable(page);
});

test("my holdings: edit by hand and delete them all", async ({ page }, info) => {
  const errors = await open(page, "/holdings", "By sector");
  await settle(page);
  // (changed on purpose, Release 246, the calm rule: the picture leads, and the positions are behind Picture | List)
  await holdingsList(page);
  await tapRows(page, "Positions", "RELIANCE");
  await page.getByRole("button", { name: "Edit RELIANCE" }).click();
  const dialog = page.getByRole("dialog", { name: "Edit RELIANCE" });
  await expect(dialog.getByRole("button", { name: "Save" })).toBeVisible();
  if (info.project.name === "phone") await touchable(page);
  await dialog.getByRole("button", { name: "Close" }).click();
  // the delete is answered here, so the shared fake account keeps its holdings for the other tests
  const empty = { rows: [], allocation: [], totals: { value: 0, invested: 0, pnl: null, pnl_pct: null, day: null, day_pct: null, count: 0, priced: 0 },
    source: null, updated_at: null, prices: true, limit: 300, facts_max: 40 };
  await page.route("**/holdings", (r) => r.fulfill({ status: 200, contentType: "application/json",
    body: JSON.stringify(r.request().method() === "DELETE" ? { deleted: true } : empty) }));
  await openRow(page, "h-made");                       // the last closed row: how the holdings are kept, and deleting them
  await page.getByRole("button", { name: "Delete my holdings" }).click();
  await page.getByRole("dialog", { name: "Delete my holdings?" }).getByRole("button", { name: "Delete my holdings" }).click();
  await expect(page.getByText("No holdings yet")).toBeVisible();
  await expect(page.getByText("Your holdings are deleted.")).toBeVisible();
  await sane(page, errors);
});

test("my holdings: add by hand from suggestions, an Indian stock with the keyboard, then a US one", async ({ page, request }, info) => {
  // each project signs in as its own user with no holdings, so the two runs don't add to the same account
  const n = info.project.name === "phone" ? 152 : 151;
  const [token, id, email] = [`load-${n}`, `u-load-${n}`, `load${n}@example.com`];
  expect((await request.delete(`${API}/holdings`, { headers: { Authorization: `Bearer ${token}` } })).ok()).toBeTruthy();
  const errors = await open(page, "/holdings", "No holdings yet", sessionAs(token, id, email));
  await settle(page);
  const box = page.getByRole("combobox", { name: "NSE symbol or BSE code" });
  await box.fill("re");
  const list = page.getByRole("listbox", { name: "Suggestions" });
  const reliance = list.getByRole("option", { name: /Reliance/ }).first();
  await expect(reliance).toBeVisible();
  await expect(box).toHaveAttribute("aria-expanded", "true");
  const options = await list.getByRole("option").allInnerTexts();
  expect(options.length).toBeGreaterThan(0);
  expect(options.length).toBeLessThanOrEqual(8);
  expect(options[0]).toMatch(/\bRE/);                                             // symbols starting with what's typed come first
  const width = page.viewportSize()!.width;
  const b = (await list.boundingBox())!;
  expect(b.x).toBeGreaterThanOrEqual(0);
  expect(b.x + b.width, "the suggestions fit on the screen").toBeLessThanOrEqual(width + 1);
  if (info.project.name === "phone") await touchable(page);
  // the keyboard: down to Reliance, Enter picks it and fills the NSE symbol
  const at = options.findIndex((t) => /Reliance/.test(t));
  for (let i = 0; i <= at; i++) await box.press("ArrowDown");                 // nothing is marked until the first ↓ (R1-017)
  await expect(reliance).toHaveAttribute("aria-selected", "true");
  await box.press("Enter");
  await expect(box).toHaveValue("RELIANCE");
  await expect(list).toBeHidden();
  await page.getByLabel("Quantity").fill("5");
  await page.getByLabel(/Average price/).fill("2400");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByText("RELIANCE added.")).toBeVisible({ timeout: 30_000 });
  // (changed on purpose, Release 246, the calm rule: the picture leads, and the positions are behind Picture | List)
  await holdingsList(page);
  const table = page.getByRole("table", { name: "Positions" });
  await expect(table.getByText("RELIANCE", { exact: true })).toBeVisible();
  // a US stock: found by its name, valued in dollars
  await holdingsBox(page, "add");
  await page.getByRole("radio", { name: "United States" }).click();
  const us = page.getByRole("combobox", { name: "US ticker" });
  await us.fill("apple");
  const apple = list.getByRole("option", { name: /Apple Inc/ });
  await expect(apple).toBeVisible();
  await expect(apple.getByText("US", { exact: true })).toBeVisible();
  await us.press("ArrowDown");                                                // nothing is marked until the first ↓, so Enter alone keeps what was typed
  await expect(apple).toHaveAttribute("aria-selected", "true");
  await us.press("Enter");
  await expect(us).toHaveValue("AAPL");
  await page.getByLabel("Quantity").fill("3");
  await page.getByLabel(/Average price/).fill("150");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByText("AAPL added.")).toBeVisible({ timeout: 30_000 });
  await expect(table.getByText("AAPL", { exact: true })).toBeVisible();
  await expect(table.getByRole("row", { name: /AAPL/ })).toContainText("$");
  await openRow(page, "h-summary");              // the words under the totals are in their closed row
  const usLine = page.getByLabel("US stocks");
  await expect(usLine).toContainText("Sales of US stocks come from the trades");
  await expect(usLine, "RC2B-045: one US stock's dollar value is its row's, not said again in the line above").not.toContainText("invested $");
  // an exact symbol typed without picking still works
  await holdingsBox(page, "add");
  await page.getByRole("radio", { name: "India (NSE/BSE)" }).click();
  await box.fill("INFY");
  await page.getByLabel("Quantity").fill("2");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByText("INFY added.")).toBeVisible({ timeout: 30_000 });
  await sane(page, errors);
  if (info.project.name === "phone") await touchable(page);
});

test("tax report: tradebooks from several brokers, one year's gains, lots below cost, downloads and delete", async ({ page, request }, info) => {
  // each project signs in as its own user and starts with no trades, so the two runs don't share tax data
  const [token, id, email] = info.project.name === "phone" ? ["basic-token", "u-basic", "basic@example.com"] : ["pro-token", "u-pro", "pro@example.com"];
  expect((await request.delete(`${API}/tax`, { headers: { Authorization: `Bearer ${token}` } })).ok()).toBeTruthy();
  const errors = await open(page, REPORT, TITLE, sessionAs(token, id, email));
  await settle(page);
  await expect(page.getByText("No trades yet")).toBeVisible();
  await expect(page.getByText(/not tax advice/).first()).toBeVisible();
  if (info.project.name === "phone") await touchable(page);

  // three files, two brokers, one pick: what they added up to, with the line left out
  await uploadTrades(page, ["upstox_tradebook.csv", "zerodha_tax_pnl.xlsx", "zerodha_console_tradebook.csv"].map((f) => TRADEBOOKS + f));      // (changed on purpose, tax106: the page has a second upload, the filed ITR)
  await expect(page.getByText(/Read 3 files: 15 trades added/)).toBeVisible({ timeout: 60_000 });
  await expect(page.getByRole("table", { name: "Lines left out" }).getByText(/Futures, options/)).toBeVisible();
  // (changed on purpose, web246: the redesigned page, which files are kept is with the upload, under Upload trades; what a read gave stays on the page)
  await page.getByTestId("tax-upload").click();
  await expect(page.getByText(/15 trades from 3 files/)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByText("Estimate only.")).toHaveCount(1);                                  // once, at the top

  await page.getByRole("combobox", { name: "Tax year" }).selectOption("2024");
  await openRow(page, "tax-rates");      // (changed on purpose, 30 Dec: by rate is a box that opens; the total and how it is worked out stand open)
  await expect(page.getByRole("heading", { name: "How FY 2024-25 adds up" })).toBeVisible();
  await expect(page.getByTestId("tax-by-rate").getByRole("heading", { name: "Long-term, sold from 23 Jul 2024" })).toBeVisible();
  await expect(page.getByRole("list", { name: "Intraday trades" })).toContainText(/Same-day round trips\s*1/);          // INFY, kept apart
  // (changed on purpose, 30 Dec 2026, the tax report as approved: the sales are one list of rows, the day bought and the day sold at the ends of its bar)
  const sales = page.getByTestId("tax-lanes");
  await expect(sales.getByText("RELIANCE").first()).toBeVisible();
  await expect(sales.getByText("grandfathered")).toBeVisible();                                   // WIPRO, from the tax P&L
  // a laptop shows every column of the sales at once (LIVE1B-012: the purchase date was folded away at 1440px); a phone leads with what the tax works out from
  // (changed on purpose, web246: the redesigned page, the purchase day is a column of its own, always there, on a phone a line of the sale's card)
  const reliance = sales.getByTestId("tax-sale").filter({ hasText: "RELIANCE" }).first();
  await expect(reliance).toContainText("10 May 2023"); await expect(reliance).toContainText("14 Jun 2024");
  await expect(page.getByRole("table", { name: "Open lots below cost" }).getByText("TCS")).toBeVisible();
  await openRow(page, "tax-check");      // (changed on purpose, 30 Dec 2026, the tax report as approved: shares held on 31 Jan 2018 are rows under Worth checking, each naming its share)
  await expect(page.getByTestId("tax-fmv").first()).toContainText("price on 31 January 2018");
  await expect(page.locator('[id="tax-below"]').getByText(/wash-sale/)).toBeVisible();          // a box in its part, not behind an "i"

  const text = await page.locator("main").innerText();
  expect(text).not.toMatch(/you should|we suggest|consider selling|sell now|recommend/i);
  expect(text).not.toMatch(/yahoo|finnhub|kite|screener/i);
  await sane(page, errors);
  if (info.project.name === "phone") await touchable(page);

  expect(await download(page, "Download CSV")).toBe("stratlab-tax-FY-2024-25.csv");          // (changed on purpose, web246: the redesigned page, under one Download, with an Excel file)
  expect(await download(page, "Download PDF summary")).toBe("stratlab-tax-FY-2024-25.pdf");
  expect(await download(page, "Download Excel")).toBe("stratlab-tax-FY-2024-25.xlsx");

  await (await openRow(page, "tax-made")).getByRole("button", { name: "Delete my tax data" }).click();
  await page.getByRole("dialog", { name: "Delete my tax data?" }).getByRole("button", { name: "Delete my tax data" }).click();
  await expect(page.getByText("Your tax data is deleted.")).toBeVisible();
  await expect(page.getByText("No trades yet")).toBeVisible();
});

test("tax report: the tax P&L ZIP as the broker gives it, F&O included, checked against its summary, and the total tax", async ({ page, request }, info) => {
  const [token, id, email] = info.project.name === "phone" ? ["basic-token", "u-basic", "basic@example.com"] : ["pro-token", "u-pro", "pro@example.com"];
  expect((await request.delete(`${API}/tax`, { headers: { Authorization: `Bearer ${token}` } })).ok()).toBeTruthy();
  const errors = await open(page, REPORT, TITLE, sessionAs(token, id, email));
  await settle(page);
  await expect(page.getByLabel("Tradebook or tax P&L file")).toHaveAttribute("accept", /\.zip/);      // (changed on purpose, tax106: the page has a second upload, the filed ITR)
  await uploadTrades(page, TAXPNL + "zerodha_taxpnl_2024_2025.zip");      // (changed on purpose, tax106: the page has a second upload, the filed ITR)
  await expect(page.getByText(/Read as a Zerodha tax P&L: 18 trades added/)).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/7 F&O, commodity and currency lines added up as business income/)).toBeVisible();
  await expect(page.getByText(/From the ZIP: Commodity \(2 lines\), Non-equity \(1 line\), Equity short term \(3 lines\), Equity long term \(2 lines\), Equity intraday \(3 lines\), F&O \(4 lines\), Currency \(1 line\)/)).toBeVisible();
  const check = page.getByRole("list", { name: "Totals checked against your broker's summary" });
  await expect(check.getByText(/the same as your broker's summary sheet/)).toHaveCount(10);
  await expect(check.getByText(/F&O turnover: ₹3,788 netted per contract/)).toBeVisible();
  // the non-equity file is read now (a gold ETF under its own rules), so nothing is left out
  await expect(page.getByRole("list", { name: "Files left out" })).toHaveCount(0);
  // the report opens on the year being filed (FY 2025-26 here) unless it has no trades: then on the latest year with trades,
  // saying why in one line, never a page of zeros first (R3-011)
  await expect(page.getByTestId("tax-moved-year")).toHaveText("No trades in FY 2025-26, the year being filed, so this is FY 2024-25, the latest year with trades.");
  await expect(page.getByRole("button", { name: "Show FY 2024-25" })).toHaveCount(0);
  await expect(page.getByRole("region", { name: "ETFs and gold bonds" }).getByText("Gold ETF")).toBeVisible();
  // the year with the sales
  await openRow(page, "tax-rates");      // (changed on purpose, 30 Dec: by rate is a box that opens; the total and how it is worked out stand open)
  await expect(page.getByRole("heading", { name: "How FY 2024-25 adds up" })).toBeVisible();
  await expect(page.getByRole("list", { name: "Intraday trades" })).toContainText(/Same-day round trips\s*2/);
  await expect(page.getByText("Estimate only.")).toHaveCount(1);
  await expect(page.getByText(/advance tax and TDS already paid aren't included/)).toBeVisible();

  // the total, at the top of the year, with where it comes from
  // (changed on purpose, web246: the redesigned page, the total, how we got here and Your income are three places, not one card)
  const total = await openRow(page, "tax-total"), steps = await openRow(page, "tax-steps");
  await expect(total.getByText("Your tax for FY 2024-25").first()).toBeVisible();
  // R15 #6 (owner, 7 Nov: "keep this open by default"): the workings' fold starts open
  await expect(steps.getByRole("table", { name: "Total tax breakdown" }), "the workings are open to start with").toBeVisible();
  const chips = steps.getByRole("list", { name: "Where the tax comes from" });          // (changed on purpose, 30 Dec 2026, the tax report as approved: a box for each source, in Step by step)
  await expect(chips.getByRole("listitem")).toHaveCount(4);
  for (const c of ["Tax on capital gains:", "Tax on intraday:", "Tax on F&O:", "Tax on other income:"]) await expect(chips.getByRole("listitem").filter({ hasText: c })).toHaveCount(1);
  await expect(total.getByText(/no other income entered yet/)).toBeVisible();
  await expect(steps.getByRole("table", { name: "Total tax breakdown" }).getByText("Estimated total tax")).toBeVisible();
  // F&O by segment, and the return and audit facts
  const segs = page.getByRole("table", { name: "F&O by segment" });
  for (const s of ["F&O", "Commodity", "Currency"]) await expect(segs.getByText(s, { exact: true })).toBeVisible();
  await expect(page.getByRole("table", { name: "F&O by underlying" }).getByText("BANKNIFTY")).toBeVisible();
  await expect(page.getByRole("list", { name: "Returns and tax audit" }).getByText(/ITR-3/).first()).toBeVisible();         // (30 Dec 2026: the form is named in two of the boxes)
  if (info.project.name === "phone") await touchable(page);

  // other income and the regime: saved, and the estimate follows
  let inc = await incomeBox(page);
  await inc.getByRole("textbox", { name: "Salary and other income", exact: true }).fill("1500000");
  await inc.getByRole("textbox", { name: "How much of it is salary", exact: true }).fill("1200000");
  await inc.getByRole("radio", { name: "Old" }).click();
  await expect(inc.getByRole("textbox", { name: "Deductions", exact: true })).toBeVisible();
  await inc.getByRole("textbox", { name: "Deductions", exact: true }).fill("150000");
  if (info.project.name === "phone") await touchable(page);
  await inc.getByRole("button", { name: "Save and update" }).click();
  await expect(page.getByText("Saved. The estimate is updated.")).toBeVisible();
  await expect(total.getByText(/^Old regime/)).toBeVisible();
  await expect(total.getByTestId("tax-regimes")).toContainText(/The (new|old) one comes to ₹[\d,]+ on the same figures/);
  await openWorking(steps);          // the steps in words are one fold under the table (LIVE1C-056)
  await expect(steps.getByText(/Deductions you entered \(80C and the like\): ₹1,50,000/)).toBeVisible();
  const amount = await yearTotal(page);      // the summary at the top: the total is not printed twice (VR1-144)
  expect(Number(amount.replace(/[^\d]/g, ""))).toBeGreaterThan(100000);
  await expect(steps.getByText(/Covers only the income you enter or import here/)).toBeVisible();
  await expect(total.getByText(/Rules for this year not yet confirmed/)).toHaveCount(0);
  await expect(total).toContainText("Which return, and whether a tax audit applies"); await total.getByRole("button", { name: "See it" }).click();
  await expect(page.getByRole("list", { name: "Returns and tax audit" })).toBeInViewport();
  await expect(page.locator('[id="tax-fno"]').getByRole("link", { name: "incometax.gov.in" })).toHaveAttribute("href", /incometax\.gov\.in/);

  // age and residency: both with their notes, saved per year, and the estimate follows
  inc = await incomeBox(page);
  await expect(inc.getByRole("radio", { name: "Below 60", exact: true })).toHaveAttribute("aria-checked", "true");
  await expect(inc.getByRole("radio", { name: "Yes", exact: true })).toHaveAttribute("aria-checked", "true");
  await inc.getByRole("button", { name: "About age" }).click();
  await expect(page.getByText(/₹3 lakh from 60 to 79 and ₹5 lakh from 80/)).toBeVisible();
  await page.keyboard.press("Escape");
  await inc.getByRole("button", { name: "About residency" }).click();
  await expect(page.getByText(/A non-resident gets no section 87A rebate/)).toBeVisible();
  await page.keyboard.press("Escape");
  await inc.getByRole("radio", { name: "60–79", exact: true }).click();
  if (info.project.name === "phone") await touchable(page);
  await inc.getByRole("button", { name: "Save and update" }).click();
  await expect(total.getByText(/resident, aged 60 to 79/)).toBeVisible();
  await openWorking(steps);          // the steps in words are one fold under the table (LIVE1C-056)
  await expect(steps.getByText(/the old regime's basic exemption is ₹3,00,000/)).toBeVisible();
  const senior = Number((await yearTotal(page)).replace(/[^\d]/g, ""));
  expect(senior).toBeLessThan(Number(amount.replace(/[^\d]/g, "")));
  inc = await incomeBox(page);
  await inc.getByRole("radio", { name: "No", exact: true }).click();
  await inc.getByRole("button", { name: "Save and update" }).click();
  await expect(total.getByText(/non-resident, aged 60 to 79/)).toBeVisible();
  await expect(total.getByText("TDS on NRI sales is deducted by the broker; this estimate does not reconcile TDS.").first()).toBeVisible();
  await openWorking(steps); await expect(steps.getByText(/Non-resident: no section 87A rebate/)).toBeVisible();
  if (info.project.name === "phone") await touchable(page);
  await page.reload();
  await settle(page);
  inc = await incomeBox(page);
  await expect(inc.getByRole("textbox", { name: "Salary and other income", exact: true })).toHaveValue("15,00,000");          // a saved amount is written the Indian way (RC2B-018)
  await expect(inc.getByRole("radio", { name: "60–79", exact: true })).toHaveAttribute("aria-checked", "true");
  await expect(inc.getByRole("radio", { name: "No", exact: true })).toHaveAttribute("aria-checked", "true");

  const text = await page.locator("main").innerText();
  expect(text).not.toMatch(/you should|we suggest|recommend|better off|switch to/i);
  await sane(page, errors);
  if (info.project.name === "phone") await touchable(page);
  expect(await download(page, "Download CSV")).toBe("stratlab-tax-FY-2024-25.csv");
  expect((await request.delete(`${API}/tax`, { headers: { Authorization: `Bearer ${token}` } })).ok()).toBeTruthy();
});

test("tax report: a file that isn't a tradebook gets a plain answer", async ({ page }) => {
  const errors = await open(page, REPORT, TITLE);
  await settle(page);
  await uploadTrades(page, HOLDINGS_FILES + "upstox_holdings.csv");      // (changed on purpose, tax106: the page has a second upload, the filed ITR)
  await expect(page.getByText(/looks like a holdings file/)).toBeVisible({ timeout: 30_000 });
  await sane(page, errors);
});

test("mutual funds: a password-protected CAS read, holdings, allocation, gains by year, the tax report, and delete", async ({ page, request }, info) => {
  // each project signs in as its own user (both on Pro) and starts with no funds
  const [token, id, email] = info.project.name === "phone" ? ["load-74", "u-load-74", "load74@example.com"] : ["load-71", "u-load-71", "load71@example.com"];
  expect((await request.delete(`${API}/money/mutual-funds`, { headers: { Authorization: `Bearer ${token}` } })).ok()).toBeTruthy();
  const errors = await open(page, "/money/mutual-funds", "Your mutual funds", sessionAs(token, id, email));
  await settle(page);
  await expect(page.getByText("No funds yet")).toBeVisible();
  if (info.project.name === "phone") await touchable(page);

  // the first time the costs are asked for, the TER disclosure is still being read: the card says so, then fills in
  let costCalls = 0;
  await page.route((u) => u.pathname === "/money/mutual-funds/costs", (r) => (costCalls++ === 0
    ? r.fulfill({ json: { state: "reading", full: true, plan: "Basic", schemes: [], unmatched: [], total: null, read_at: null, assumptions: [], disclaimer: "", as_of: "2026-10-04" } })
    : r.fallback()));

  // a synthetic statement (made-up investor and funds), locked with a password: first the wrong one
  await page.locator("input[type=file]").setInputFiles(MF + "synthetic_cas.pdf");
  await page.getByLabel("PDF password").fill("WRONG");
  await page.getByRole("button", { name: "Read my funds" }).click();
  await expect(page.getByText(/That password didn't open the PDF/)).toBeVisible({ timeout: 30_000 });
  await page.getByLabel("PDF password").fill("ABCDE1234F");
  await page.getByRole("button", { name: "Read my funds" }).click();
  await expect(page.getByText(/5 transactions and 2 stamp duty or tax lines added/)).toBeVisible({ timeout: 60_000 });
  // (changed on purpose, web246: the schemes are drawn first and their list is always open under the picture; the totals, the costs and the year's gains are its tabs)
  const costs1 = await openRow(page, "mf-costs");
  await expect(costs1.getByText("Costs are being read; check back shortly.")).toBeVisible();
  await expect(page.getByLabel("PDF password")).toHaveCount(0);              // the password field goes with the file

  // MF-1 (RC2B-047): each scheme is one row of one list; its units, costs, return and sales are folded under it. (web246: how many are held is
  // beside the list's name, their value the first figure of the picture)
  await expect(page.getByTestId("mf-schemes").locator(".behind-n")).toHaveText("2");
  // (changed on purpose, 30 Dec 2026, Mutual funds as approved: the figures are the first card's, a scheme is a row of the shared blocks, and its redemptions, costs and story are a press further)
  await expect(page.getByTestId("mf-worth")).toContainText("₹42,500");
  const schemes = page.getByTestId("mf-schemes");
  const flexi = schemes.getByTestId("mf-scheme").filter({ hasText: "Example Flexi Cap Fund" });
  await expect(flexi).toHaveCount(1);
  await expect(schemes.getByText("Sample Short Duration Fund", { exact: true })).toBeVisible();
  await expect(page.getByText("₹42,500").first()).toBeVisible();             // 1,100 units at 25 and 500 at 30
  await expect((await openRow(page, "mf-hold")).getByText("Share of the current value, by each scheme's official category.")).toBeVisible();
  await expect(page.getByRole("table", { name: "Schemes" }), "no second table of the same schemes").toHaveCount(0);

  await openRow(page, "mf-gains");
  await page.getByRole("combobox", { name: "Financial year" }).selectOption("2025");
  // (changed on purpose, 30 Dec 2026, Mutual funds as approved: the rates are rows of the shared blocks, a named group)
  await expect(page.getByRole("group", { name: "Gains by rate" }).getByText("Short-term at your slab rate (debt and other funds)")).toBeVisible();
  await page.getByRole("combobox", { name: "Financial year" }).selectOption("2024");
  await expect(page.getByTestId("mf-sales-pointer")).toContainText("Each is listed under its scheme");
  // the year's sales are under their scheme, with every year it sold in
  await flexi.getByRole("button", { name: /^Example Flexi/ }).click();
  await expect(flexi.getByTestId("mf-full-name")).toHaveText("Example Flexi Cap Fund - Direct Plan - Growth");
  await flexi.getByRole("button", { name: "See redemptions" }).click();
  await expect(flexi.getByRole("table", { name: "Redemptions matched to purchases" }).getByText("grandfathered")).toBeVisible();

  // what the funds cost: the totals once, each fund's TER and rupees a year in its row, and both plans, the TER since bought and a category change in its fold
  await expect((await openRow(page, "mf-costs")).getByText("₹185").first()).toBeVisible({ timeout: 30_000 });   // 143 + 42 a year
  await expect(flexi.getByRole("list", { name: /^Figures/ })).toContainText("₹143");
  await flexi.getByRole("button", { name: "What it costs" }).click();
  const costs = flexi.getByRole("region", { name: "What it costs" });
  await expect(costs.getByText("₹352")).toBeVisible();                       // the 1.28-point plan gap on ₹27,500
  await costs.getByText("Parts of the TER").first().click();
  await expect(costs.getByRole("row", { name: /^Brokerage and transaction costs 0\.08%/ })).toBeVisible();          // TABLE-SWEEP: a row of the parts' table
  const short = schemes.getByTestId("mf-scheme").filter({ hasText: "Sample Short Duration Fund" });
  await short.getByRole("button", { name: /^Sample Short/ }).click();
  await short.getByRole("button", { name: "What it costs" }).click();
  await expect(short.getByText(/Category changed on 16 Mar 2026 \(2026 recategorisation\)/)).toBeVisible();

  const text = await page.locator("main").innerText();
  expect(text).not.toMatch(/you should|we suggest|recommend|better fund|switch to|rating/i);
  expect(text).not.toMatch(/yahoo|finnhub|kite|screener/i);
  await sane(page, errors);
  if (info.project.name === "phone") await touchable(page);

  // the tax report counts the same gains
  await page.goto(REPORT);
  // (changed on purpose, 30 Dec 2026, Tax report as approved: the funds' sales are in a box, and their count is a figure of its own)
  await openRow(page, "tax-other");
  await expect(page.getByRole("region", { name: "Mutual funds" }).getByText("Redemptions", { exact: true })).toBeVisible({ timeout: 30_000 });

  await page.goto("/money/mutual-funds");
  await expect(schemes.getByText("Example Flexi Cap Fund", { exact: true })).toBeVisible({ timeout: 30_000 });
  await (await openRow(page, "mf-yours")).getByRole("button", { name: "Delete my fund data" }).click();
  await page.getByRole("dialog", { name: "Delete my mutual fund data?" }).getByRole("button", { name: "Delete my fund data" }).click();
  await expect(page.getByText("Your mutual fund data is deleted.")).toBeVisible();
  await expect(page.getByText("No funds yet")).toBeVisible();
});

test("money tax tools: dividends from a file into the estimate, advance tax by date with reminders, and the long-term exemption", async ({ page, request }, info) => {
  // Pro in both projects: the amounts due by each date are a Pro feature (the phone project's own Pro user, load-299),
  // starting from no tax data
  const [token, id, email] = info.project.name === "phone" ? ["load-299", "u-load-299", "load299@example.com"] : ["pro-token", "u-pro", "pro@example.com"];
  const auth = { Authorization: `Bearer ${token}` };
  expect((await request.delete(`${API}/tax`, { headers: auth })).ok()).toBeTruthy();
  expect((await request.post(`${API}/tax/import?filename=zerodha_console_tradebook.csv&mode=add`, {
    headers: { ...auth, "Content-Type": "application/octet-stream" }, data: readFileSync(TRADEBOOKS + "zerodha_console_tradebook.csv") })).ok()).toBeTruthy();
  const now = worldDate();
  const fy = now.getMonth() >= 3 ? now.getFullYear() : now.getFullYear() - 1;
  expect((await request.put(`${API}/tax/inputs`, { headers: auth, data: { fy, regime: "new", other: 2000000, salary: 2000000, deductions: 0 } })).ok()).toBeTruthy();

  const errors = await open(page, "/money/tax-tools?tab=dividends", "Tax tools", sessionAs(token, id, email));          // (changed on purpose, web246: the page opens on what is due; the uploads and forms are boxes under their buttons)
  await settle(page);
  await expect(page.getByText(/not tax advice/).first()).toBeVisible();
  if (info.project.name === "phone") await touchable(page);

  // dividends: a CSV of this year's, by company with the TDS the rule gives
  const csv = `Date,Symbol,Amount\n${fy}-04-06,INFY,12000\n${fy}-04-06,TCS,3000\n`;
  await (await dividendBox(page)).getByLabel("Dividend file").setInputFiles({ name: "dividends.csv", mimeType: "text/csv", buffer: Buffer.from(csv) });
  await expect(page.getByText("2 dividends added.")).toBeVisible({ timeout: 30_000 });
  const year = page.locator("main");
  // the page opens on the year being filed now (the one before this year) when it has dividends; these are this year's
  await page.getByTestId("tools-year").selectOption(String(fy));
  await expect(page.locator('[id="div-year"]').getByText("From your files")).toBeVisible();
  await expect(year.getByLabel("Dividend income")).toHaveText("₹15,000");
  // (changed on purpose, 30 Dec 2026, Tax tools as approved: a box a company, the estimate's choice a switch, the due dates and instalments four boxes)
  const byCompany = page.getByTestId("dividend-bars").getByRole("listitem");
  await expect(byCompany.filter({ hasText: "INFY" })).toContainText("TDS ₹1,200");        // 10% once over the threshold
  await expect(byCompany.filter({ hasText: "TCS" })).toContainText("no TDS");             // under it
  const inEstimate = page.getByRole("switch", { name: /Count these dividends in your tax estimate/ });
  await expect(inEstimate).toHaveAttribute("aria-checked", "true");
  await inEstimate.click();
  await expect(page.getByText("Left out of the total tax estimate.")).toBeVisible();
  await inEstimate.click();
  await expect(page.getByText("Included in the total tax estimate.")).toBeVisible();
  if (info.project.name === "phone") await touchable(page);

  // advance tax: the four dates, the amounts after TDS and a payment, and reminders
  await page.getByRole("radio", { name: "Advance tax" }).click();
  const dates = page.getByTestId("tools-dates").getByRole("listitem");
  await expect(dates).toHaveCount(4);
  await expect(page.getByRole("list", { name: "What is left for the year", exact: true })).toContainText("Tax for the year");
  // (changed on purpose, tax106: TDS is a line with its section and deductor, and each payment is added on its own and saved at once)
  await page.getByTestId("tools-tds").click();          // each opens under the sum it is in
  const paidCard = page.getByRole("group", { name: "TDS and TCS", exact: true });
  await paidCard.getByLabel("TDS or TCS amount").fill("50000");
  await paidCard.getByRole("button", { name: "Add line" }).click();
  await expect(page.getByText("Line added. Still to pay is updated.")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByTestId("tools-paid").click();
  const paidOn = page.getByRole("group", { name: "Tax already paid", exact: true });
  await paidOn.getByRole("textbox", { name: "Date paid" }).fill(`${fy}-06-15`);
  await paidOn.getByLabel("Amount paid").fill("20000");
  await paidOn.getByRole("button", { name: "Add payment" }).click();
  await expect(page.getByText("Payment added. Still to pay is updated.")).toBeVisible();
  await expect(dates.first()).toContainText("₹20,000 paid by then");
  await page.keyboard.press("Escape");
  const reminders = (await remindBox(page)).getByRole("radiogroup", { name: "Advance tax reminders" });
  await reminders.getByRole("radio", { name: "On" }).click();
  await expect(page.getByText(/Reminders on: 7 days and 1 day before each date/)).toBeVisible();
  if (info.project.name === "phone") await touchable(page);
  await page.reload();
  await settle(page);
  await expect((await remindBox(page)).getByRole("radiogroup", { name: "Advance tax reminders" }).getByRole("radio", { name: "On" })).toHaveAttribute("aria-checked", "true");
  await page.keyboard.press("Escape");
  await page.getByTestId("tools-tds").click();
  await expect(page.getByRole("table", { name: "TDS and TCS lines" }).getByRole("row").filter({ hasText: "₹50,000" }).first()).toBeVisible();   // (changed on purpose, tax106)

  // the long-term exemption, with the lots below cost next to it
  await page.keyboard.press("Escape");
  await page.getByRole("radio", { name: "Tax-free gains" }).click();
  const ex = await openRow(page, "lots-year");
  await expect(ex.getByText(/doesn't carry forward/)).toBeVisible();
  await expect(ex.getByLabel("Exemption used")).toBeVisible();
  await expect(await openRow(page, "lots-below")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Turning long-term" }).first()).toBeVisible();
  const text = await page.locator("main").innerText();
  expect(text).not.toMatch(/you should|we suggest|recommend|book (your )?gains|sell to|harvest/i);
  await sane(page, errors);
  if (info.project.name === "phone") await touchable(page);

  // the tax report links here, and its estimate for the year now counts the dividends
  await page.goto("/tax-report");
  await settle(page);
  await expect((await openRow(page, "tax-steps")).getByRole("link", { name: "Tax tools" })).toBeVisible();      // a line in the working's box, no card of its own (LIVE1B-011)
  await page.getByRole("combobox", { name: "Tax year" }).selectOption(String(fy));
  const steps = await openRow(page, "tax-steps");
  await openWorking(steps);          // LIVE1C-056
  await expect(steps.getByText(/Dividends of ₹15,000 are income from other sources/)).toBeVisible();
  expect((await request.delete(`${API}/tax`, { headers: auth })).ok()).toBeTruthy();
});
