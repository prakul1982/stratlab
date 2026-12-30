import { expect, test } from "@playwright/test";
import { boxOpen } from "./calm-kit";
import { API, open, sane, sessionAs, touchable } from "./pages-kit";

// Rates as approved (30 Dec 2026): the menus, the chart and its figures as they were; under them the deposits, a box each, and three boxes with the two full tables and how it is worked out.
// Every figure is the server's own (GET /money/rates).
type R = { key: string; name: string; rate: number; after_tax: number | null; tax: string; how: string; effective?: number | null };
const pct = (v: number) => `${v.toFixed(2)}%`, rupees = (v: number) => `₹${Math.round(v).toLocaleString("en-IN")}`;

test("the deposits, the two tables and the method are the server's own, and a bar goes to its row", async ({ page, request }, info) => {
  test.setTimeout(150_000);
  const phone = info.project.name === "phone", n = phone ? 353 : 356, auth = { Authorization: `Bearer load-${n}` };
  expect((await request.delete(`${API}/money/net-worth`, { headers: auth })).ok()).toBeTruthy();
  for (const data of [{ kind: "fd", name: "Bank FD", principal: 300000, rate: 7, compounding: "quarterly", start: "2025-12-01", maturity: "2027-12-01" }, { kind: "rd", name: "Monthly RD", monthly: 5000, rate: 6.8, start: "2026-02-01", maturity: "2028-02-01" }]) {
    const r = await request.post(`${API}/money/net-worth/items`, { headers: auth, data }); expect(r.ok(), await r.text()).toBeTruthy();
  }
  const errors = await open(page, "/money/rates", "Rates and your yield after tax", sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`));
  await expect(page.getByTestId("rates-tables")).toBeVisible({ timeout: 60_000 });
  const d = await (await request.get(`${API}/money/rates`, { headers: auth })).json() as { market: R[]; bonds: R[]; small_savings: { rows: R[] }; notes: string[]; tax_text: Record<string, string>; disclaimer: string;
    deposits: { id: string; name: string; rate: number; after_tax: number; interest: number; interest_after_tax: number }[] };

  expect(d.deposits.length).toBe(2);
  for (const x of d.deposits) await expect(page.getByRole("list", { name: `${x.name}, in figures` })).toHaveText(`Rate${pct(x.rate)}You keep${pct(x.after_tax)}Interest${rupees(x.interest)}After tax${rupees(x.interest_after_tax)}`);
  await expect(page.getByTestId("rates-deposits").getByRole("link", { name: "Add a deposit" })).toHaveAttribute("href", "/money/net-worth");

  // each table has every row, its rate, what is kept and what goes in tax, and how it is taxed is said under it
  for (const [id, label, rows, csv] of [["market", "Market rates", d.market, "market-rates"], ["small", "Small savings rates", [...d.small_savings.rows, ...d.bonds], "small-savings-rates"]] as const) {
    await boxOpen(page, id);
    const table = page.getByRole("table", { name: label });
    await expect(table.locator("tbody tr[data-rate]")).toHaveCount(rows.length);
    for (const r of rows) {
      const row = table.locator(`tr[data-rate="${r.key}"]`);
      await expect(row).toContainText(pct(Number(r.rate.toFixed(2)))); await expect(row).toContainText(r.how);
      if (r.after_tax != null) { await expect(row).toContainText(pct(r.after_tax)); await expect(row).toContainText(r.tax === "eee" ? "No tax" : pct(Number((r.rate - r.after_tax).toFixed(2)))); }
      if (r.effective != null) await expect(row).toContainText(`${pct(r.effective)} a year compounded`);
    }
    for (const t of new Set(rows.map((r) => r.tax))) await expect(page.locator(`#${id}`)).toContainText(d.tax_text[t]);
    const got = page.waitForEvent("download"); await page.locator(`#${id}`).getByRole("button", { name: /CSV/ }).click(); expect((await got).suggestedFilename()).toContain(csv);
  }
  // names and values each on one line on a computer
  if (!phone) {
    const tall = await page.evaluate(() => Array.from(document.querySelectorAll<HTMLElement>("main .mp-name, main .viz-figures .k-stat-k, main tr[data-rate] th b, main tr[data-rate] td.k-num")).filter((e) => { const r = document.createRange(); r.selectNodeContents(e); return new Set(Array.from(r.getClientRects(), (b) => Math.round(b.top / 6))).size > 1; }).map((e) => e.textContent));
    expect(tall, "names or values on two lines").toEqual([]);
  }
  await boxOpen(page, "how");
  for (const t of d.notes) await expect(page.locator("#how")).toContainText(t);
  await expect(page.getByText(d.disclaimer)).toBeVisible();

  // a bar of each kind goes to its own row
  for (const [key, place] of [["scss", "small"], ["gs2036", "market"]] as const) { await page.locator(`.mp-row[data-key="${key}"]`).click(); await expect(page.locator(`#${place} tr[data-rate="${key}"]`)).toBeInViewport({ timeout: 10_000 }); }
  await page.locator(`.mp-row[data-key="${d.deposits[0].id}"]`).click(); await expect(page.locator(`.rates-dep[data-rate="${d.deposits[0].id}"]`)).toBeInViewport({ timeout: 10_000 });
  if (phone) await touchable(page);
  await sane(page, errors);
});
