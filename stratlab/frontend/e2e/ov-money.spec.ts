import { expect, test } from "@playwright/test";
import { openRow } from "./calm-kit";
import { API, open, sane, touchable } from "./pages-kit";

// Money home as approved (29 Dec 2026): what the year made and where it goes, a bar for each stock, the tax as bars that climb, and every date opens in place. Each figure is the server's own.
const ADMIN = { Authorization: "Bearer admin-token" }, whole = (v: number) => new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(Math.abs(v));

test("the tax card, the stocks, the climbing tax and the dates carry the server's figures, and each opens where it stands", async ({ page, request }, info) => {
  const get = async (p: string) => (await request.get(`${API}${p}`, { headers: ADMIN })).json();
  const [held, tax, dates] = [await get("/holdings"), await get("/tax"), await get("/money/calendar?days=400")];
  const errors = await open(page, "/money", "Your money"), year = tax.years.find((y: { count: number }) => y.count > 0);
  const h = await openRow(page, "holdings"), rows = h.getByTestId("money-stocks").getByRole("listitem");
  await expect(rows).toHaveCount(held.rows.length, { timeout: 30_000 });
  await expect(h.getByTestId("holdings-summary")).toContainText(whole(held.totals.value));
  const t = await openRow(page, "tax"), total = year.total.available ? year.total.total : year.tax_with_cess;
  if (total >= 1) await expect(t.getByTestId("money-climb").getByRole("listitem").filter({ hasText: /^.*Tax(:|₹|$)/ }).or(t.getByTestId("money-climb")).first()).toContainText(whole(total));
  if (year.other_regime?.total != null && year.total.available) await expect(t.getByTestId("money-regimes")).toContainText(Math.abs(year.total.total - year.other_regime.total) < 0.5 ? "the same" : whole(year.total.total - year.other_regime.total));
  if (year.audit) { await expect(t.getByText(year.audit)).toHaveCount(0); await t.getByTestId("tax-audit").getByRole("button").first().click(); await expect(t.getByText(year.audit)).toBeVisible(); }
  // a date opens in place with its whole detail, and an instalment names its own day
  const d = await openRow(page, "dates"), last = dates.events.find((e: { title: string }) => e.title.startsWith("Advance tax, last instalment"));
  if (last) expect(last.detail).toMatch(/paid by 15 March|none due|still due|worked out/);
  await expect(d).not.toContainText("paid by today");
  await d.getByRole("button", { name: /ITR due date for FY 2025-26 \(audit cases\)/ }).first().click();
  await expect(d.getByRole("link", { name: "Open the calendar" })).toBeVisible();
  // the year's dividends, a bar a month: no bar on its neighbour, and the last month's name inside the box (on a phone they ran together)
  const bars = page.getByRole("list", { name: "Dividends by month" }).first();
  if (await bars.count()) expect(await bars.evaluate((ul) => { const at = [...ul.querySelectorAll("li > .kb-col")].map((x) => x.getBoundingClientRect()), name = ul.querySelector("li:last-child > [aria-hidden]:not(.kb-col)")!.getBoundingClientRect();
    return at.every((b, i) => !i || b.left >= at[i - 1].right) && name.right <= ul.getBoundingClientRect().right + 1; })).toBe(true);
  if (info.project.name === "phone") await touchable(page);
  await sane(page, errors);
});
