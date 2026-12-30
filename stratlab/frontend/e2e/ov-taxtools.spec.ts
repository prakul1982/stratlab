import { expect, test, type Page } from "@playwright/test";
import { moreFilters, openRow } from "./calm-kit";
import { API, open, sane, sessionAs, settle, touchable } from "./pages-kit";
import { dividendBox, giveTools, remindBox } from "./tax-kit";

// Tax tools as approved (30 Dec 2026). The owner's rule: nothing is lost. Every figure, column, filter, choice, download, note and state the page had is found here, open or one press away, and the
// figures are the server's (GET /money/advance-tax, /money/dividends, /money/ltcg).
const rupees = (v: number) => `${v < 0 ? "−" : ""}₹${Math.abs(Math.round(v)).toLocaleString("en-IN")}`, digits = (s: string) => Number(s.replace(/[^\d]/g, ""));
const as = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`), WHO = { phone: 332, desktop: 335 } as Record<string, number>;
const part = (page: Page, id: string) => page.locator(`[id="${id}"]`);
const holds = async (page: Page, id: string, words: string[]) => { const p = await openRow(page, id); for (const w of words) await expect(p, `${id}: ${w}`).toContainText(w); return p; };

test("advance tax: four dates and one sum that adds up to the server's figure, each entry in place, and every box", async ({ page, request }, info) => {
  const n = WHO[info.project.name], auth = { Authorization: `Bearer load-${n}` };
  await giveTools(request, `load-${n}`);
  const errors = await open(page, "/money/tax-tools", "Tax tools", as(n));
  await settle(page);
  const v = await (await request.get(`${API}/money/advance-tax`, { headers: auth })).json(), s = v.schedule, st = v.standing, dates = page.getByTestId("tools-dates").getByRole("listitem");
  await expect(dates).toHaveCount(4, { timeout: 30_000 });
  for (const [i, x] of s.instalments.entries()) { await expect(dates.nth(i)).toContainText(rupees(x.required)); await expect(dates.nth(i)).toContainText(`${rupees(x.paid)} paid by then`); if (x.interest_234c) await expect(dates.nth(i)).toContainText(`${rupees(x.interest_234c)} of 234C interest`); }
  await expect(page.getByRole("heading", { name: new RegExp(`^Pay ${rupees(s.instalments[s.next].to_pay)} by \\d+ \\w+$`) })).toBeVisible();
  // the sum: what is left is the tax less what was cut and paid, plus the interest
  const [left, tax, cut, own, interest] = (await page.getByRole("list", { name: "What is left for the year", exact: true }).locator(".kb-big").allInnerTexts()).map(digits);
  expect(left).toBe(Math.round(st.amount)); expect(tax).toBe(Math.round(st.tax)); expect(own).toBe(Math.round(st.advance + st.self_assessment)); expect(Math.abs(tax - cut - own + interest - left)).toBeLessThanOrEqual(3);
  await expect(page.getByTestId("tools-234b")).toContainText(rupees(s.b234.interest));
  const due = part(page, "what-due");
  for (const x of [s.net, s.interest_234c, v.dividends_in_estimate]) await expect(due).toContainText(rupees(x));
  await expect(page.getByTestId("tools-exemption")).toContainText("of ₹1,25,000 used");
  // the three entries open under it, one at a time
  for (const [id, name, has] of [["tools-income", "Your income", "Save and update"], ["tools-tds", "TDS and TCS", "Add line"], ["tools-paid", "Tax already paid", "Add payment"]]) {
    await page.getByTestId(id).click();
    await expect(page.getByRole("group", { name, exact: true }).getByRole("button", { name: has })).toBeVisible();
  }
  await expect(page.locator(".tt-form")).toHaveCount(1);
  await page.getByTestId("tools-paid").click();
  await expect(page.locator(".tt-form")).toHaveCount(0);
  // the 234B line leads to its working; then the other boxes
  await page.getByTestId("tools-234b").getByRole("button", { name: "See the working" }).click();
  await expect(part(page, "advance-working")).toContainText("234B");
  await holds(page, "tax-paid-tools", ["AIS"]); await holds(page, "filed-return", ["Enter by hand"]);
  await holds(page, "advance-rules", ["Section 234C: 1% a month", "Section 234B: when advance tax", "404 (who pays), 424 (234B) and 425 (234C)", "Assumptions", "Worked out"]);
  for (const id of ["tools-fy", "tools-regime", "tools-show"]) await expect(page.getByTestId(id)).toBeAttached();
  await expect(part(page, "due-dates").getByTestId("column-pick")).toBeAttached(); await expect(part(page, "due-dates").getByRole("button", { name: /CSV/ })).toBeAttached();
  await expect(due).toContainText("not tax advice"); await expect(page.getByText(/paid today|by today/)).toHaveCount(0);
  await expect((await remindBox(page)).getByTestId("tax-cal-tools")).toBeVisible();
  await page.keyboard.press("Escape");
  await sane(page, errors);
  if (info.project.name === "phone") await touchable(page);
});

test("dividends and tax-free gains: every figure is the server's, the switch holds, and every list, filter and download is there", async ({ page, request }, info) => {
  const n = WHO[info.project.name], auth = { Authorization: `Bearer load-${n}` };
  await giveTools(request, `load-${n}`);
  const errors = await open(page, "/money/tax-tools?tab=dividends&fy=2026", "Tax tools", as(n));
  await settle(page);
  const d = await (await request.get(`${API}/money/dividends`, { headers: auth })).json(), y = d.years.find((x: { fy: number }) => x.fy === 2026), bars = page.getByTestId("dividend-bars").getByRole("listitem");
  await expect(bars).toHaveCount(y.companies_count, { timeout: 30_000 });
  for (const c of y.companies) await expect(bars.filter({ hasText: c.symbol }).first()).toContainText(rupees(c.amount));
  await expect(page.getByLabel("Dividend income", { exact: true })).toHaveText(rupees(y.total)); await expect(page.getByTestId("tools-picture")).toContainText(rupees(y.tds.expected));
  for (const x of d.years.filter((q: { count: number }) => q.count > 0)) await expect(page.getByTestId("dividend-years")).toContainText(rupees(x.total));
  const count = page.getByRole("switch", { name: /Count these dividends/ }), was = await count.getAttribute("aria-checked");
  await count.click(); await expect(count).toHaveAttribute("aria-checked", was === "true" ? "false" : "true"); await count.click(); await expect(count).toHaveAttribute("aria-checked", was!);
  const by = part(page, "div-companies");
  for (const id of ["tools-year", "tools-cut"]) await expect(page.getByTestId(id)).toBeAttached();
  await expect(by.getByRole("combobox", { name: "Sort" })).toBeAttached(); await expect(by.getByTestId("column-pick")).toBeAttached(); await expect(by.getByRole("button", { name: /CSV/ })).toBeAttached();
  await moreFilters(page); await expect(page.getByTestId("tools-amount")).toBeAttached();
  await expect((await dividendBox(page)).getByRole("button", { name: "Delete uploaded dividends" })).toBeVisible();
  await page.keyboard.press("Escape");
  await openRow(page, "div-made");

  await page.getByRole("radio", { name: "Tax-free gains" }).click();
  const g = await (await request.get(`${API}/money/ltcg`, { headers: auth })).json(), x = g.exemption, soon = page.getByTestId("tools-soon").getByRole("listitem"), long = page.getByTestId("tools-long").getByRole("listitem");
  await expect(long).toHaveCount(g.long.length, { timeout: 30_000 }); await expect(soon).toHaveCount(g.soon_counts["90"]);
  for (const t of [rupees(x.used), rupees(x.left), rupees(x.realised_lt_net), rupees(x.realised_st_net), rupees(g.open_lt.gains), "doesn't carry forward"]) await expect(part(page, "lots-year")).toContainText(t);
  await expect(soon.first()).toContainText(`${g.soon[0].days_left} days left`);
  await expect((await openRow(page, "lots-all")).getByTestId("tools-lots").getByRole("listitem")).toHaveCount(g.long.length + g.soon.length);
  await expect((await openRow(page, "lots-below")).locator("tbody tr")).toHaveCount(g.below_cost.rows.length);
  for (const id of ["lots-soon", "lots-long"]) { await expect(part(page, id).getByTestId("column-pick")).toBeAttached(); await expect(part(page, id).getByRole("button", { name: /CSV/ })).toBeAttached(); }
  await openRow(page, "lots-made");
  await expect(page.getByTestId("tools-notes")).toContainText("Estimate only.");
  await sane(page, errors);
  if (info.project.name === "phone") await touchable(page);
});
