import { expect, test } from "@playwright/test";
import { openRow } from "./calm-kit";
import { heard, open, sane, touchable } from "./pages-kit";

// Holdings under its picture, as approved (29 Dec 2026): what made the gain, the sectors, the dividends by month and by date, the filings by kind, and the file with its two buttons.
const whole = (v: number) => new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(Math.abs(v));

interface Held { rows: unknown[]; totals: { pnl: number | null; no_cost?: number; count: number }; allocation: { sector: string; value: number }[] }
interface Acts { ahead: unknown[]; received: { total: number }[]; received_total: number }

test("under the picture every figure is the server's, and each part does what it says", async ({ page }, info) => {
  const view = heard<Held>(page, "/holdings"), dividends = heard<Acts>(page, "/holdings/corp-actions");
  const errors = await open(page, "/holdings", "What made your gain"), held = await view(), acts = await dividends();
  const gain = await openRow(page, "h-summary"), bars = page.getByTestId("h-gains");
  await expect(bars.getByRole("listitem")).toHaveCount(held.rows.length, { timeout: 30_000 });
  // the page reads its prices again while the market is open: each figure is held against its latest answer
  if (held.totals.pnl != null) await expect(async () => { await expect(bars).toContainText(whole((await view()).totals.pnl!), { timeout: 500 }); }).toPass({ timeout: 15_000 });
  if (held.totals.no_cost) await expect(gain).toContainText("Not in these totals");
  const sectors = await openRow(page, "h-sectors");
  await expect(async () => { for (const a of (await view()).allocation) await expect(sectors).toContainText(whole(a.value), { timeout: 500 }); }).toPass({ timeout: 15_000 });
  if (acts.ahead.length + acts.received.length) { const d = await openRow(page, "holdings-dividends"); await expect(d.getByRole("list", { name: "Dividends in total" })).toContainText(whole(acts.received_total)); if (acts.ahead.length) await expect(page.getByTestId("div-ahead").locator("time")).toHaveCount(acts.ahead.length); }
  // the orders their tables could be sorted in are a pick now
  const paid = [...acts.received].sort((a, b) => b.total - a.total);
  if (paid.length > 1) { await page.getByTestId("h-div-sort").selectOption({ label: "Largest first" }); await expect(page.getByTestId("div-paid").locator("time")).toHaveCount(paid.length); await expect(page.getByTestId("div-paid").locator(".kb-row").first()).toContainText(paid[0].symbol); }
  const names = held.allocation.map((a: { sector: string }) => a.sector).sort((a: string, b: string) => a.localeCompare(b, "en-IN", { numeric: true }));
  if (names.length > 1) { await page.getByTestId("h-sector-sort").selectOption({ label: "By name" }); await expect(page.getByTestId("h-sector-rows").locator(".kb-row").first()).toContainText(names[0]); }
  const file = await openRow(page, "h-file");
  await expect(page.getByTestId("h-file-row")).toContainText(`${held.totals.count} stock`);
  await file.getByRole("button", { name: "Delete my holdings" }).click();
  await expect(page.getByRole("dialog").getByText("Your broker account isn't touched.")).toBeVisible();
  await page.keyboard.press("Escape");
  await file.getByRole("button", { name: "Import again" }).click();
  await expect(page.getByRole("group", { name: "Import from your broker" }).getByLabel("Holdings file", { exact: true })).toBeAttached();
  await page.keyboard.press("Escape");
  if (info.project.name === "phone") await touchable(page);
  await sane(page, errors);
});
