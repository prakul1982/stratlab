import { expect, test } from "@playwright/test";
import { API, open, sane, sessionAs, settle, touchable } from "./pages-kit";
import { BOOKS, TITLE, uploadTrades } from "./tax-kit";

// Real jobs of a person who has never invested (31 Dec 2026): where one stopped, or was told something else than what is so.
const as = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`), auth = (n: number) => ({ Authorization: `Bearer load-${n}` });

test("I sold shares: the file read says which years have sales, and ₹0 beside a tax on the sales says why", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 183 : 186;
  await request.delete(`${API}/tax`, { headers: auth(n) });
  const errors = await open(page, "/tax-report", TITLE, as(n));
  await uploadTrades(page, Object.entries(BOOKS).map(([name, t]) => ({ name, mimeType: "text/csv", buffer: Buffer.from(t) })));
  const years = page.getByTestId("tax-read-years");
  await expect(years).toContainText("This page shows FY 2025-26, being filed"); await expect(years).toContainText("8 sales in FY 2026-27 (this year)");
  await years.getByRole("button", { name: "Show FY 2026-27" }).click();
  await expect(page).toHaveURL(/fy=2026/); await expect(years).toContainText("This page shows FY 2026-27, this year");
  await expect(page.getByTestId("tax-year-total")).toContainText("₹0");
  await expect(page.getByTestId("tax-head-missing")).toContainText("your gain falls in the income that is not taxed");
  await expect(page.getByTestId("tax-head-missing")).toContainText("₹18,063");      // 20% of 700 and 12.5% of 1,37,826, with 4% cess
  await sane(page, errors);
  if (info.project.name === "phone") await touchable(page);
});

test("Remind me of an IPO: the reminder is found again on Alerts, with the date it waits for and the way back", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 184 : 187, set = (issues: string[]) => request.put(`${API}/invest/ipos/alerts`, { headers: auth(n), data: { on: false, events: ["open"], markets: ["IN"], sme: false, issues } });
  expect((await set([])).ok()).toBeTruthy();
  await open(page, "/alerts", "Your stock alerts", as(n));
  await expect(page.getByTestId("alerts-ipos")).toHaveCount(0);
  expect((await set(["in-mksons"])).ok()).toBeTruthy();
  const errors = await open(page, "/alerts", "Your stock alerts", as(n)), box = page.getByTestId("alerts-ipos");
  await expect(box).toContainText("M. K. Sons Fine Jewels Limited"); await expect(box).toContainText("Opens for bidding"); await expect(box).toContainText("in 3 days");
  await expect(page.getByText("No alert on a single share")).toBeVisible(); await expect(page.getByText("No alerts on", { exact: true })).toHaveCount(0);
  await sane(page, errors);
  if (info.project.name === "phone") await touchable(page);
  await box.getByRole("link", { name: /M\. K\. Sons/ }).click();
  await expect(page.getByTestId("ipo-remind")).toContainText("Reminder on");
  // an issue that has not opened: its dates have the whole width, the bids one line under them
  await expect(page.getByTestId("ipo-no-bids")).toContainText("Bidding has not opened");
  await set([]);
});

test("What do these numbers mean: a figure's name at the top of a company or an IPO opens its meaning where it stands", async ({ page }, info) => {
  const n = info.project.name === "phone" ? 189 : 192;
  for (const [to, ready, box, name, says] of [["/research/IN/RELIANCE", "Reliance Industries", "company-figures", "Debt to equity", "borrowed for each rupee"], ["/research/US/AAPL", "Apple", "company-figures", "P/E", "divided by one share's profit"], ["/invest/ipos/in-mksons", "M. K. Sons Fine Jewels", "ipo-picture", "Lot", "smallest number of shares"]]) {
    const errors = await open(page, to, ready, as(n)); await settle(page);
    // a label that opens its meaning stands level with the one beside it
    const tops = to.includes("RELIANCE") ? await page.getByTestId("day-facts").locator(".kb-k").evaluateAll((k) => k.slice(-2).map((e) => { const r = document.createRange(); r.selectNodeContents(e); const w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT).nextNode()!; r.selectNodeContents(w); return Math.round(r.getClientRects()[0].top); })) : [0, 0];
    expect(Math.abs(tops[0] - tops[1]), "the labels of a row are level").toBeLessThanOrEqual(1);
    const set = page.getByTestId(box), word = set.getByRole("button", { name, exact: true });
    await word.click(); await expect(word).toHaveAttribute("aria-expanded", "true"); await expect(set).toContainText(says);
    await sane(page, errors);
    await word.click(); await expect(set).not.toContainText(says);
  }
});

test("Buy at a 52-week high, with a trailing stop: the idea is tested as said, with no sell rule added", async ({ page, request }, info) => {
  test.setTimeout(90_000);
  const n = info.project.name === "phone" ? 193 : 196;
  await request.put(`${API}/me/prefs`, { headers: auth(n), data: { focus: "both", level: "new", space: "all" } });       // welcomed already: the welcome's answer leads to My space
  await open(page, "/trade", "A stock breaks its 52-week high", as(n));
  await page.getByRole("button", { name: "A stock breaks its 52-week high" }).click();
  await page.getByRole("button", { name: /^Test it/ }).first().click();
  await page.getByRole("button", { name: "Build my notebook" }).click();
  await page.getByRole("button", { name: "Build with these rules" }).click();
  await expect(page).toHaveURL(/\/n\//, { timeout: 30_000 });
  const main = page.locator("main");
  await expect(main).toContainText("Trailing stop 10%"); await expect(main).toContainText("No sell rule yet"); await expect(main).not.toContainText("it is the buy rule turning back");
});
