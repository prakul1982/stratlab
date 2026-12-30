import { expect, test } from "@playwright/test";
import { open, sane, sessionAs, touchable } from "./pages-kit";

// Test a SIP as approved (30 Dec 2026). The menus, the chart and its figures are as they were; under them every figure, table, CSV, setting and note is found, open or one press away, and
// it is what the server answered (POST /invest/sip-test).
const as = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`), rupees = (v: number) => `₹${Math.round(v).toLocaleString("en-IN")}`, rate = (v: number) => `${(Math.abs(v) * 100).toFixed(1)}%`;

test("the settings, the ways the money went in, what it holds, every start month and the three boxes are the server's own", async ({ page }, info) => {
  test.setTimeout(150_000);
  const phone = info.project.name === "phone";
  const answers: { result: { [k: string]: never }; [k: string]: never }[] = [];
  page.on("response", async (r) => { if (r.url().endsWith("/invest/sip-test") && r.ok()) answers.push((await r.json())); });
  const errors = await open(page, "/money/sip-test?symbol=INFY&years=3&rule=only_dips&dip=5&high=60", "Test a SIP", as(phone ? 347 : 350));
  await expect(page.getByTestId("sip-more")).toBeVisible({ timeout: 90_000 });
  await expect.poll(() => answers.length).toBeGreaterThan(0);
  const v = answers.at(-1)! as unknown as { result: { invested: number; value: number; xirr: number; charges: number; stamp: number; start: string; instalments: number; cash_waiting: number; legs: { symbol: string; value: number; units: number; buys: number }[]; series: unknown[] };
    plain: { value: number; xirr: number }; lump_sum: { value: number; xirr: number }; spread: { count: number; worst: { xirr: number }; best: { xirr: number }; median: number; runs: unknown[]; dip: { beat: number; compared: number } }; words: string; assumptions: string[]; disclaimer: string };
  const r = v.result, tiles = page.getByTestId("sip-tiles");
  await expect(tiles).toContainText(/Buys on.*Day 1.*First instalment.*Valued on.*Brokerage.*₹0.*Dip rule.*Only on dips.*5% below its 60-day high/s);

  // three ways the same money went in, with what each came to
  for (const [key, w] of [["this", r], ["plain", v.plain], ["lump", v.lump_sum]] as const) for (const t of [rupees(w.value), rate(w.xirr), "Deepest fall", "Average cost"]) await expect(page.getByTestId(`sip-way-${key}`)).toContainText(t);
  // what it holds: the shares and the cash waiting come to the value
  const hold = page.getByTestId("sip-hold");
  expect(Math.abs(r.legs.reduce((a, l) => a + l.value, 0) + r.cash_waiting - r.value)).toBeLessThan(1);
  for (const t of [rupees(r.legs[0].value), r.legs[0].units.toLocaleString("en-IN"), "Purchases", `${r.instalments} instalments into INFY`, "Longest below the money put in", rupees(r.charges), `${rupees(r.stamp)} of it stamp duty`]) await expect(hold).toContainText(t);

  // every start month: a bar each, the three figures, and the dip rule against the plain SIP
  const starts = page.getByTestId("sip-starts"), s = v.spread;
  for (const t of [`${s.count} starts, 3 years each`, `${rate(s.worst.xirr)} a year`, `${rate(s.median)} a year`, `${rate(s.best.xirr)} a year`, `${s.dip.beat} of ${s.dip.compared}`]) await expect(starts).toContainText(t);
  await expect(starts.getByRole("list", { name: "What the same SIP made a year, by the month it began" }).getByRole("listitem")).toHaveCount(s.runs.length);
  for (const [id, button, table] of [["sip-ways", "As a table", "Side by side"], ["sip-hold", "As a table", "Each stock or ETF"], ["sip-starts", "Every start", "XIRR by start month"]] as const) {
    const card = page.getByTestId(id);
    await expect(card.getByRole("button", { name: /CSV/ })).toBeAttached();
    await card.getByRole("button", { name: button, exact: true }).click(); await expect(card.getByRole("table", { name: table })).toBeVisible(); await card.getByRole("button", { name: "Hide the table" }).click();
  }

  // three boxes, one at a time
  const more = page.getByTestId("sip-more"), press = (id: string) => more.locator(`[data-row="${id}"]`).click();
  await expect(more).toContainText(`${r.series.length} dates`);
  await press("days"); await expect(more.getByRole("table", { name: "The SIP's value and the money put in, by date" })).toBeVisible();
  const got = page.waitForEvent("download"); await more.getByRole("button", { name: /CSV/ }).last().click(); expect((await got).suggestedFilename()).toContain("sip-by-date");
  await press("rule"); await expect(page.getByTestId("sip-words")).toHaveText(v.words); await expect(more.getByRole("button", { name: "Copy the rule" })).toBeVisible();
  await press("how"); await expect(more.getByRole("list", { name: "Assumptions" }).getByRole("listitem")).toHaveCount(v.assumptions.length + 1);
  await expect(page.getByText(v.disclaimer)).toBeVisible();

  // the whole form, under its button
  await page.getByRole("button", { name: "Change settings" }).click();
  const form = page.locator("#sip-form");
  for (const l of ["How often", "Day of the month", "Step-up a year (%)", "Years", "Brokerage per order (₹)", "Dip rule", "Fall from the recent high (%)", "Recent high over (days)"]) await expect(form.getByLabel(l, { exact: true })).toBeVisible();
  await form.getByLabel("Dip rule", { exact: true }).selectOption("extra_on_dips"); await expect(form.getByLabel("Extra on a dip (%)")).toBeVisible();
  await form.getByRole("button", { name: "Run the test" }).click();
  await expect(tiles).toContainText("50% extra", { timeout: 60_000 });
  if (phone) await touchable(page);
  await sane(page, errors);
});

test("on a plan without the start months the lock stands in their place, and the rest of the result is there", async ({ page }, info) => {
  test.setTimeout(120_000);
  const errors = await open(page, "/money/sip-test", "Test a SIP", as(info.project.name === "phone" ? 354 : 357));
  await expect(page.getByTestId("sip-starts")).toContainText("are on the Basic plan", { timeout: 90_000 });
  for (const id of ["sip-ways", "sip-hold", "sip-more"]) await expect(page.getByTestId(id)).toBeVisible();
  await page.getByRole("button", { name: "Change settings" }).click();
  await expect(page.locator("#sip-form")).toContainText("are on the Basic plan");
  await expect(page.locator("#sip-form").getByLabel("Dip rule", { exact: true }).locator("option", { hasText: "Only on dips" })).toBeDisabled();
  await sane(page, errors);
});
