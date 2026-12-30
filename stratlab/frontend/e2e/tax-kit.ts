import { expect, type APIRequestContext, type Page } from "@playwright/test";
import { API } from "./pages-kit";

/** web246: share trades for the browser tests, uploaded as anybody would: made-up amounts, two brokers' own files, sales at a gain and at a loss, held for more and for less
 * than a year, with one sold in two lots, one bought before 31 Jan 2018 left out, and shares still held. */
const A = [
  ["ITC", "INE154A01025", "2022-06-20", "buy", 300, 270], ["ITC", "INE154A01025", "2026-09-15", "sell", 300, 412],
  ["INDIGO", "INE646L01027", "2023-06-12", "buy", 100, 2410], ["INDIGO", "INE646L01027", "2026-05-11", "sell", 100, 4299],
  ["HAL", "INE066F01020", "2024-08-16", "buy", 60, 4769], ["HAL", "INE066F01020", "2026-08-14", "sell", 60, 5029],
  ["TCS", "INE467B01029", "2026-01-05", "buy", 20, 3216], ["TCS", "INE467B01029", "2026-06-08", "sell", 20, 2151],
  ["RELIANCE", "INE002A01018", "2023-05-10", "buy", 20, 1200], ["RELIANCE", "INE002A01018", "2024-06-14", "sell", 8, 1450],
  ["INFY", "INE009A01021", "2025-02-10", "buy", 30, 1880], ["INFY", "INE009A01021", "2025-09-04", "sell", 30, 1490],
] as const;
const B = [
  ["BHARTI AIRTEL LTD", "BHARTIARTL", "2024-03-12", "Buy", 18, 1228], ["BHARTI AIRTEL LTD", "BHARTIARTL", "2025-02-20", "Buy", 12, 1610], ["BHARTI AIRTEL LTD", "BHARTIARTL", "2026-07-20", "Sell", 30, 1905],
  ["SUN PHARMACEUTICAL IND LTD", "SUNPHARMA", "2026-05-04", "Buy", 300, 1702], ["SUN PHARMACEUTICAL IND LTD", "SUNPHARMA", "2026-10-01", "Sell", 300, 1837],
  ["TATA STEEL LTD", "TATASTEEL", "2026-04-13", "Buy", 400, 168], ["TATA STEEL LTD", "TATASTEEL", "2026-09-09", "Sell", 400, 151],
] as const;
const dmy = (d: string) => d.split("-").reverse().join("-");
export const BOOKS: Record<string, string> = {
  "first-tradebook.csv": ["symbol,isin,trade_date,exchange,segment,series,trade_type,auction,quantity,price,trade_id,order_id,order_execution_time",
    ...A.map(([s, isin, d, side, q, p], i) => `${s},${isin},${d},NSE,EQ,EQ,${side},false,${q}.000000,${p}.000000,${40012231 + i},${1300000004785512 + i},${d}T10:05:11`)].join("\n"),
  "second-tradebook.csv": ["Date,Company,Amount,Exchange,Segment,Scrip Code,Instrument Type,Strike Price,Expiry,Trade Num,Trade Time,Side,Quantity,Price",
    ...B.map(([n, s, d, side, q, p], i) => `${dmy(d)},${n},${(q * p).toFixed(2)},NSE,EQ,${s},EQUITY,,,${300011 + i},10:02:11,${side},${q},${p}.00`)].join("\n"),
};
const auth = (token: string) => ({ Authorization: `Bearer ${token}` });
/** Starts an account again with these trades (or with none). `salary`: the year's income, entered as on the page. */
export async function giveTrades(request: APIRequestContext, token: string, books: Record<string, string> | null = BOOKS, salary?: number) {
  expect((await request.delete(`${API}/tax`, { headers: auth(token) })).ok()).toBeTruthy();
  for (const [name, text] of Object.entries(books ?? {})) {
    const r = await request.post(`${API}/tax/import?mode=add&filename=${encodeURIComponent(name)}`, { headers: { ...auth(token), "Content-Type": "application/octet-stream" }, data: Buffer.from(text) });
    expect(r.ok(), await r.text()).toBeTruthy();
  }
  if (salary) expect((await request.put(`${API}/tax/inputs`, { headers: auth(token), data: { fy: 2026, regime: "new", age: "below60", resident: true, other: salary, salary } })).ok()).toBeTruthy();
}

/** The tax report with every part under its picture shown, as "Show every part" keeps in the address. */
export const REPORT = "/tax-report?open=all", TITLE = "Capital gains tax";
/** Opens "Upload trades" if there are trades already (an empty account has the form on the page) and picks these files. */
export async function uploadTrades(page: Page, files: Parameters<ReturnType<Page["locator"]>["setInputFiles"]>[0]) {
  const box = page.getByLabel("Tradebook or tax P&L file");
  if (!(await box.count())) await page.getByTestId("tax-upload").click();
  await box.setInputFiles(files);
}
/** "Your income", opened. */
export async function incomeBox(page: Page) {
  const box = page.getByRole("group", { name: "Your income", exact: true });
  if (!(await box.count())) await page.getByTestId("tax-income").click();
  await expect(box).toBeVisible();
  return box;
}
/** The year's estimate as the page's own figure says it. */
export const yearTotal = (page: Page) => page.getByTestId("tax-year-total").locator(".kb-big").innerText();      // (changed on purpose, 30 Dec 2026, the tax report as approved: the total is the blue box of the sum)
/** One of the year's files. */
export async function download(page: Page, name: string) {
  if (!(await page.getByRole("group", { name: "Download the year" }).count())) await page.getByTestId("tax-download").click();
  const got = page.waitForEvent("download");
  await page.getByRole("group", { name: "Download the year" }).getByRole("button", { name }).click();
  return (await got).suggestedFilename();
}

/** Tax tools' own year (web246): the trades above and a few holdings still short-term, a salary with no TDS, two payments of advance tax and dividends over three years. */
const HELD = [["WIPRO", "INE075A01022", "2025-11-07", 200, 238], ["SBIN", "INE062A01020", "2025-12-22", 60, 980], ["HDFCBANK", "INE040A01034", "2026-02-16", 40, 921], ["RELIANCE", "INE002A01018", "2026-08-03", 15, 1512]] as const;
export const DIVIDENDS = ["Date,Symbol,Amount", "2024-08-12,ITC,2025", "2025-06-06,ITC,2355", "2025-06-27,INFY,660", "2025-08-14,RELIANCE,66", "2026-05-27,ITC,2400", "2026-06-05,INDIGO,1000", "2026-07-10,TCS,220", "2026-07-17,BHARTIARTL,480",
  "2026-08-10,RELIANCE,72", "2026-08-21,HAL,12600"].join("\n");
export async function giveTools(request: APIRequestContext, token: string) {
  await giveTrades(request, token, { ...BOOKS, "held.csv": ["symbol,isin,trade_date,exchange,segment,series,trade_type,auction,quantity,price,trade_id,order_id,order_execution_time",
    ...HELD.map(([s, isin, d, q, p], i) => `${s},${isin},${d},NSE,EQ,EQ,buy,false,${q}.000000,${p}.000000,${50012231 + i},${1400000004785512 + i},${d}T10:05:11`)].join("\n") }, 1600000);
  // free and Basic accounts have no amounts of their own: the payments are the Pro plan's
  await request.put(`${API}/money/advance-tax`, { headers: auth(token), data: { fy: 2026, tds: 0, lines: [], tds_none: true, paid: [{ d: "2026-06-12", amount: 20000, kind: "advance" }, { d: "2026-09-14", amount: 25000, kind: "advance" }] } });
  const r = await request.post(`${API}/money/dividends/import?filename=dividends.csv`, { headers: { ...auth(token), "Content-Type": "application/octet-stream" }, data: Buffer.from(DIVIDENDS) });
  expect(r.ok(), await r.text()).toBeTruthy();
}
/** Tax tools' "Upload dividends" box, opened (web246: under its button in the title row). */
export async function dividendBox(page: Page) {
  const box = page.getByRole("group", { name: "Upload dividends", exact: true });
  if (!(await box.count())) await page.getByTestId("tools-upload").click();
  await expect(box).toBeVisible();
  return box;
}
/** Tax tools' "Remind me" box, opened. */
export async function remindBox(page: Page) {
  const box = page.getByRole("group", { name: "Advance tax reminders", exact: true });
  if (!(await box.count())) await page.getByTestId("tools-remind").click();
  await expect(box).toBeVisible();
  return box;
}
