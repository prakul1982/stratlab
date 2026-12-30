import { expect, test, type APIRequestContext } from "@playwright/test";
import { sessionAs, open, sane, touchable, API } from "./pages-kit";

// tax106 (owner, 2 Dec: "is there any option to put how much is paid, and can someone upload their old ITR for tax calc"): on the
// Tax report, taxes paid typed in change "still to pay"; a filed return's JSON (a SYNTHETIC ITR-2 shaped after the published schema,
// backend/tests/fixtures/tax106) shows "what we read" first, and once confirmed its losses carried forward change the set-off.
// Each project signs in as its own Pro user of the fake database (254 desktop, 257 phone), starting from no tax data.
const ITR = "../backend/tests/fixtures/tax106/itr2_ay2025.json";

function who(project: string): [string, string, string] {
  const n = project === "phone" ? 257 : 254;
  return [`load-${n}`, `u-load-${n}`, `load${n}@example.com`];
}

/** No tax data, then a short-term gain of ₹80,000 in FY 2025-26 and ₹20 lakh of other income for the year. */
async function seed(request: APIRequestContext, token: string) {
  const headers = { Authorization: `Bearer ${token}` };
  expect((await request.delete(`${API}/tax`, { headers })).ok()).toBeTruthy();
  const csv = "Date,Symbol,ISIN,Type,Quantity,Price\n2025-05-02,INFY,INE009A01021,BUY,10,1000\n2025-08-01,INFY,INE009A01021,SELL,10,9000\n";
  expect((await request.post(`${API}/tax/import`, { headers, data: { filename: "trades.csv", data: Buffer.from(csv).toString("base64"), mode: "replace" } })).ok()).toBeTruthy();
  expect((await request.put(`${API}/tax/inputs`, { headers, data: { fy: 2025, regime: "new", other: 2000000, salary: 2000000, deductions: 0 } })).ok()).toBeTruthy();
}

test("tax106: taxes paid typed in on the Tax report change still to pay, step by step", async ({ page, request }, info) => {
  const [token, id, email] = who(info.project.name);
  await seed(request, token);
  const errors = await open(page, "/tax-report?open=all", "Taxes paid and still to pay", sessionAs(token, id, email));
  const card = page.getByRole("region", { name: "Taxes paid" });
  await expect(card.getByRole("heading", { name: "Taxes paid and still to pay, FY 2025-26" })).toBeVisible({ timeout: 30_000 });
  const figure = card.getByTestId("tax-standing-sum").locator(".kb-big");      // (changed on purpose, 30 Dec 2026, the tax report as approved: the sum's blue box; each form comes on its own button)
  await expect(figure).toBeVisible();
  const before = await figure.innerText();

  // a TDS line: the deductor, the section and the amount
  await card.getByRole("button", { name: "Add TDS or TCS" }).click();
  await card.getByRole("textbox", { name: /^Section/ }).fill("192");
  await card.getByRole("textbox", { name: /^Deductor/ }).fill("Example Employer Ltd");
  await card.getByLabel("TDS or TCS amount").fill("100000");
  await card.getByRole("button", { name: "Add line" }).click();
  await expect(page.getByText("Line added. Still to pay is updated.")).toBeVisible();
  await expect(figure).not.toHaveText(before);
  const lines = card.getByRole("table", { name: "TDS and TCS lines" });
  await expect(lines.getByRole("row").filter({ hasText: "Example Employer Ltd" })).toContainText("₹1,00,000");
  const afterTds = await figure.innerText();

  // an advance tax payment with its challan
  await card.getByRole("button", { name: "Add a payment" }).click();
  await card.getByRole("textbox", { name: "Date paid" }).fill("2025-09-15");
  await card.getByLabel("Amount paid").fill("50000");
  await card.getByRole("textbox", { name: /^BSR code/ }).fill("0510308");
  await card.getByRole("button", { name: "Add payment" }).click();
  await expect(page.getByText("Payment added. Still to pay is updated.")).toBeVisible();
  await expect(figure).not.toHaveText(afterTds);
  await expect(card.getByRole("table", { name: "Tax payments" }).getByRole("row").filter({ hasText: "0510308" })).toContainText("Advance tax");
  await expect(card.getByRole("list", { name: "How still to pay is worked out" })).toContainText("₹50,000 of advance tax");

  // a self-assessment payment after the year; every header sorts; payments can be removed again
  await card.getByRole("button", { name: "Add a payment" }).click();
  await card.getByRole("textbox", { name: "Date paid" }).fill("2026-07-10");
  await card.getByLabel("Amount paid").fill("10000");
  await card.getByLabel("Kind of payment").selectOption("self");
  await card.getByRole("button", { name: "Add payment" }).click();
  const pays = card.getByRole("table", { name: "Tax payments" });
  await expect(pays.getByRole("row").filter({ hasText: "10 Jul 2026" })).toContainText("Self-assessment tax");
  if (info.project.name !== "phone") {            // a phone sorts a long table by its select, so its headers aren't buttons
    await pays.getByRole("button", { name: "Sort Amount" }).click();
    await expect(pays.locator("tbody tr").first()).toContainText("₹50,000");
    await pays.getByRole("button", { name: "Sort Amount" }).click();
    await expect(pays.locator("tbody tr").first()).toContainText("₹10,000");
  }
  await card.getByRole("button", { name: "Remove the payment of 10 Jul 2026" }).click();
  await expect(pays.getByRole("row").filter({ hasText: "10 Jul 2026" })).toHaveCount(0);
  await card.getByRole("button", { name: "Remove the payment of 15 Sep 2025" }).click();
  await expect(page.getByText("Payment removed. Still to pay is updated.").first()).toBeVisible();
  await expect(figure).toHaveText(afterTds);
  await expect(page.getByText(/not tax advice/i).first()).toBeVisible();
  await sane(page, errors);
  if (info.project.name === "phone") await touchable(page);
});

test("tax106: a filed ITR's JSON shows what was read, and once confirmed its losses change the set-off", async ({ page, request }, info) => {
  const [token, id, email] = who(info.project.name);
  await seed(request, token);
  const errors = await open(page, "/tax-report?open=all", "Losses brought forward from your filed return", sessionAs(token, id, email));
  await expect(page.getByRole("heading", { name: "How FY 2025-26 adds up" })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("tax-filed-used")).toHaveCount(0);

  const card = page.getByRole("region", { name: "Last year's return" });
  await card.getByLabel("Filed ITR JSON file").setInputFiles(ITR);
  const read = card.getByTestId("filed-read");
  await expect(read.getByRole("heading", { name: "What we read: ITR-2, FY 2024-25 (AY 2025-26)" })).toBeVisible({ timeout: 30_000 });
  const losses = read.getByRole("table", { name: "Losses carried forward" });
  await expect(losses.getByRole("row").filter({ hasText: "FY 2018-19" }).filter({ hasText: "Short-term" })).toContainText("₹2,000");     // set off in that return
  await expect(losses.getByText("Expired")).toBeVisible();                       // FY 2016-17's 8 years ended with that return
  await expect(read.getByRole("table", { name: "Taxes paid read" })).toContainText("BSR 0510308");
  // nothing is kept until confirmed
  const plain = await request.get(`${API}/tax/filed`, { headers: { Authorization: `Bearer ${token}` } });
  expect((await plain.json()).returns).toEqual([]);

  await read.getByRole("button", { name: "Confirm and use for FY 2025-26 onwards" }).click();
  await expect(page.getByText(/Saved\. The losses carried forward from FY 2024-25 are in the report/)).toBeVisible();
  await expect(card.getByRole("table", { name: "Returns kept" })).toContainText("FY 2024-25");
  await expect(page.getByTestId("tax-filed-used")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/Brought forward from FY 2023-24 \(from your filed return for FY 2024-25\): short-term loss of ₹40,000 set off/)).toBeVisible();
  // its taxes paid became FY 2024-25's
  const paid = await (await request.get(`${API}/money/advance-tax?fy=2024`, { headers: { Authorization: `Bearer ${token}` } })).json();
  expect(paid.standing.advance).toBe(40000);
  await sane(page, errors);
  if (info.project.name === "phone") await touchable(page);
});
