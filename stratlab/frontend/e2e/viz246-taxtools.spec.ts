import { expect, test } from "@playwright/test";
import { clearFilters, moreFilters, openAll, openRow, rowCount, typeCustom } from "./calm-kit";
import { API, open, sane, sessionAs, settle, touchable } from "./pages-kit";
import { dividendBox, giveTools, giveTrades, remindBox } from "./tax-kit";

// (Changed on purpose, 30 Dec 2026, Tax tools as approved: the same figures and filters in boxes; what each test checks is the same.) web246, page 61: Tax tools with each tab's picture first. Every figure is the server's own (GET /money/advance-tax, /money/dividends, /money/ltcg).
const who = (phone: boolean, d: number, p: number) => (phone ? p : d);
const as = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`);
const rupees = (v: number) => `${v < 0 ? "−" : ""}₹${Math.abs(Math.round(v)).toLocaleString("en-IN")}`;

test("advance tax: what is due by each date and what was paid, the income and payments in the row over it, and a look at the other regime", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = who(phone, 185, 188), read = async (q = "") => (await request.get(`${API}/money/advance-tax${q}`, { headers: { Authorization: `Bearer load-${n}` } })).json();
  await giveTools(request, `load-${n}`);
  const v = await read(), s = v.schedule;
  const errors = await open(page, "/money/tax-tools", "Tax tools", as(n));
  await settle(page);
  const pic = page.getByTestId("tools-picture"), dates = page.getByTestId("tools-dates").getByRole("listitem"), next = s.instalments[s.next];
  await expect(dates).toHaveCount(4, { timeout: 30_000 });
  for (const [i, x] of s.instalments.entries()) await expect(dates.nth(i)).toContainText(rupees(x.required));
  await expect(page.getByRole("heading", { name: `Pay ${rupees(next.to_pay)} by ` })).toBeVisible(); await expect(pic).toContainText(`Pay ${rupees(next.to_pay)}`);
  await expect(page.getByTestId("tools-exemption")).toContainText("of ₹1,25,000 used");
  await expect(page.getByTestId("tools-notes")).toContainText("Estimate only.");
  // each date by itself adds up to the same year
  await page.getByTestId("tools-show").selectOption("each");
  await expect(dates.nth(1)).toContainText(rupees(s.instalments[1].required - s.instalments[0].required));
  // the parts always open
  for (const id of ["due-dates", "what-due"]) await expect(page.locator(`[id="${id}"]`), id).toBeVisible();
  for (const [i, x] of s.instalments.entries()) if (x.interest_234c) await expect(dates.nth(i)).toContainText(`${rupees(x.interest_234c)} of 234C interest`);
  await expect((await openRow(page, "filed-return")).getByRole("button", { name: "Enter by hand" })).toBeVisible();
  await expect((await openRow(page, "advance-working"))).toContainText("TDS");
  // the other regime is a look: the server's own figure, said to be one, and nothing saved
  const old = await read("?regime=old");
  await page.getByTestId("tools-regime").selectOption("old");
  await expect(page.getByTestId("tools-look")).toContainText("your saved choice is the new one");
  await expect(dates.nth(3)).toContainText(rupees(old.schedule.instalments[3].required - old.schedule.instalments[2].required));
  expect((await read()).income.regime).toBe("new");
  // (changed on purpose, 30 Dec 2026, Tax tools as approved: two picks beside the title and no row of chips over them; the look says itself, with the way back beside it)
  await page.getByTestId("tools-look").getByRole("button", { name: "Back to the new regime" }).click(); await page.getByTestId("tools-show").selectOption("total");
  await expect(page.getByTestId("tools-look")).toHaveCount(0);
  // a payment added in its box counts at once
  await page.getByTestId("tools-paid").click();
  const box = page.getByRole("group", { name: "Tax already paid", exact: true });
  await box.getByRole("textbox", { name: "Date paid" }).fill("2026-10-20"); await box.getByLabel("Amount paid").fill("30000");
  await box.getByRole("button", { name: "Add payment" }).click();
  await expect(page.getByRole("list", { name: "What is left for the year", exact: true })).toContainText("₹75,000");
  await expect(pic).toContainText(rupees(next.to_pay - 30000));
  await page.keyboard.press("Escape");
  // the income box is the tax report's own form
  await page.getByTestId("tools-income").click();
  const income = page.getByRole("group", { name: "Your income", exact: true });
  await income.getByRole("textbox", { name: "Salary and other income", exact: true }).fill("2400000");
  await income.getByRole("button", { name: "Save and update" }).click();
  await expect(income).toHaveCount(0);
  await expect(page.locator('[id="what-due"]')).toContainText("On ₹24,00,000 of other income");
  await expect(page.locator('[id="what-due"]')).not.toContainText(rupees(s.tax));
  // reminders and the calendar file sit under one button
  const remind = await remindBox(page);
  await expect(remind.getByRole("radiogroup", { name: "Advance tax reminders" })).toBeVisible(); await expect(remind.getByTestId("tax-cal-tools")).toBeVisible();
  await page.keyboard.press("Escape");
  await sane(page, errors);
  if (phone) await touchable(page);
});

test("dividends: by company and by year, the filters work on both the bars and the list, and the upload is one box", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = who(phone, 191, 194);
  await giveTools(request, `load-${n}`);
  const v = await (await request.get(`${API}/money/dividends`, { headers: { Authorization: `Bearer load-${n}` } })).json(), y = v.years.find((x: { fy: number }) => x.fy === 2026);
  const errors = await open(page, "/money/tax-tools?tab=dividends&fy=2026", "Tax tools", as(n));
  await settle(page);
  const pic = page.getByTestId("tools-picture"), bars = page.getByTestId("dividend-bars").getByRole("listitem");
  await expect(bars).toHaveCount(y.companies_count, { timeout: 30_000 });
  await expect(pic).toContainText(rupees(y.total)); await expect(pic).toContainText(rupees(y.tds.expected)); await expect(bars.first()).toContainText("HAL");
  await expect(page.getByTestId("dividend-years")).toBeVisible();
  await expect(rowCount(page, "div-companies")).toHaveText(String(y.companies_count));
  await page.getByTestId("tools-cut").selectOption("yes");
  await expect(bars).toHaveCount(1); await expect(rowCount(page, "div-companies")).toHaveText("1");
  await expect(pic).toContainText(rupees(y.total));          // the year's own figures don't follow the filters
  await clearFilters(page);
  await moreFilters(page);
  await typeCustom(page, "tools-amount", "400", "2500");
  await expect(bars).toHaveCount(3);
  await clearFilters(page);
  await page.getByRole("searchbox", { name: "Find a company" }).or(page.getByRole("textbox", { name: "Find a company" })).first().fill("no such company");
  await page.locator('[id="div-companies"]').getByRole("button", { name: "Clear filters" }).last().click();
  await page.locator('[id="div-companies"]').getByRole("combobox", { name: "Sort" }).selectOption("name");
  await expect(bars.first()).toContainText("BHARTIARTL");
  // another year, by the one pick
  await page.getByTestId("tools-year").selectOption("2025");
  await expect(page.getByRole("heading", { name: "Dividends, FY 2025-26" })).toBeVisible();
  await expect(bars).toHaveCount(3);
  await expect((await dividendBox(page)).getByRole("button", { name: "Delete uploaded dividends" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(await openRow(page, "div-made")).toBeVisible();
  await sane(page, errors);
  if (phone) await touchable(page);
});

test("long-term exemption: what is used, the lots by the day they turn long-term, and every open lot", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = who(phone, 197, 200);
  await giveTools(request, `load-${n}`);
  const v = await (await request.get(`${API}/money/ltcg`, { headers: { Authorization: `Bearer load-${n}` } })).json();
  const errors = await open(page, "/money/tax-tools?tab=ltcg", "Tax tools", as(n));
  await settle(page);
  await openRow(page, "lots-all");
  const soon = page.getByTestId("tools-soon").getByRole("listitem"), lots = page.getByTestId("tools-lots").getByRole("listitem"), all = v.long.length + v.soon.length;
  const within = (d: number) => v.soon.filter((r: { days_left: number }) => r.days_left <= d).length;
  await expect(lots).toHaveCount(all, { timeout: 30_000 });
  await expect(soon).toHaveCount(within(90)); expect(within(90)).toBe(v.soon_counts["90"]);
  await expect(page.getByTestId("tools-exemption")).toContainText(new RegExp(`${rupees(v.exemption.used)}\\s*of ${rupees(v.exemption.limit)}`));
  await page.getByTestId("tools-within").selectOption("");
  await expect(soon).toHaveCount(v.soon.length); await expect(rowCount(page, "lots-soon")).toHaveText(String(v.soon.length));
  await typeCustom(page, "tools-within", "20");
  await expect(soon).toHaveCount(within(20));
  await clearFilters(page);
  await page.getByTestId("tools-term").selectOption("LT");
  await expect(lots).toHaveCount(v.long.length); await expect(page.locator('[id="lots-long"]')).toBeVisible();
  await clearFilters(page);
  await page.getByTestId("tools-gain").selectOption("down");
  await expect(lots).toHaveCount([...v.long, ...v.soon].filter((r: { gain: number }) => r.gain < 0).length);
  await clearFilters(page);
  await expect((await openRow(page, "lots-below")).locator("tbody tr").first()).toBeVisible();
  await openAll(page);
  await expect(page.locator('[id="lots-year"]')).toContainText("doesn't carry forward");
  await sane(page, errors);
  if (phone) await touchable(page);
});

test("a Free account sees its own shares by date and the locks; an empty one is told what to add, never the example", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", free = who(phone, 186, 189), none = who(phone, 203, 206);
  await giveTools(request, `load-${free}`); await giveTrades(request, `load-${none}`, null);
  await request.delete(`${API}/money/dividends`, { headers: { Authorization: `Bearer load-${none}` } });
  const errors = await open(page, "/money/tax-tools", "Tax tools", as(free));
  await settle(page);
  await expect(page.getByTestId("tools-dates").getByRole("listitem")).toHaveCount(4, { timeout: 30_000 });
  await expect(page.getByTestId("tools-picture")).toContainText("before TDS and what you paid");
  await expect(page.getByTestId("tools-paid")).toHaveCount(0);
  await expect(page.locator("main")).toContainText("are on the Pro plan");
  await page.getByRole("radio", { name: /Tax-free/i }).click();
  await expect(page.getByTestId("tools-exemption")).toBeVisible({ timeout: 30_000 }); await expect(page.getByTestId("tools-lots")).toHaveCount(0);
  await open(page, "/money/tax-tools", "Tax tools", as(none));
  await expect(page.getByText("Add your income and trades first").first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("tools-dates")).not.toContainText("₹");          // the four days stand, with no amount on any
  await page.getByRole("radio", { name: "Dividends" }).click();
  await expect(page.getByText(/^No dividends (yet|in FY)/).first()).toBeVisible({ timeout: 30_000 });
  await expect((await dividendBox(page)).getByLabel("Dividend file")).toBeAttached();
  await page.keyboard.press("Escape");
  await page.getByRole("radio", { name: /Tax-free/i }).click();
  await expect(page.getByText("No trades yet").first()).toBeVisible({ timeout: 30_000 });
  await sane(page, errors);
});
