import { expect, test } from "@playwright/test";
import { API, open, sane, sessionAs } from "./pages-kit";

// The review of 31 Dec 2026, checked on the page as it is drawn: every figure here is read from the server and then looked for on the screen, and every size is measured, never read from the code.
const who = sessionAs("load-2", "u-load-2", "load2@example.com"), H = { Authorization: "Bearer load-2" };

test("India VIX shows the day's open, its low and high and the year's low and high, each in its own box with its bar", async ({ page }) => {
  // the test world's exchange gives no opening value: one is put into the server's own answer, so all three are drawn
  await page.route(/\/trade\/vix$/, async (r) => { const res = await r.fetch(), v = await res.json(); v.quote.open = 14.61; await r.fulfill({ response: res, json: v }); });
  const errors = await open(page, "/trade/positioning?open=india-vix", "India VIX", who);
  const q = (await (await page.request.get(`${API}/trade/vix`, { headers: H })).json()).quote as { value: number; low: number; high: number; year_low: number; year_high: number };
  const tile = (id: string) => page.getByTestId("vix-panel").getByTestId(id);
  await expect(tile("vix-open")).toContainText("14.61", { timeout: 30_000 });
  for (const [id, lo, hi] of [["vix-day-range", q.low, q.high], ["vix-year-range", q.year_low, q.year_high]] as const) {
    await expect(tile(id)).toContainText(`${lo.toFixed(2)} – ${hi.toFixed(2)}`);
    // the dot stands on the bar where the value stands in the range
    const at = await tile(id).locator(".kb-range").evaluate((b) => { const r = b.getBoundingClientRect(), u = b.querySelector("u")!.getBoundingClientRect(); return (u.x + u.width / 2 - r.x) / r.width; });
    expect(Math.abs(at - (q.value - lo) / (hi - lo)), `${id}: the dot's place`).toBeLessThan(0.06);
  }
  await sane(page, errors);
});

test("Positioning's history draws each recorded day's index level and max pain, and lists them", async ({ page }) => {
  const errors = await open(page, "/trade/positioning?open=pos-history", "History", who);
  const points = (await (await page.request.get(`${API}/trade/positioning/history?kind=chain&range=all&name=NIFTY`, { headers: H })).json()).points as { spot: number; max_pain: number }[];
  const c = page.getByTestId("chain-pain"), last = points[points.length - 1], n = (v: number) => v.toLocaleString("en-IN");
  await expect(c.locator("svg.ch-svg path").first()).toBeVisible({ timeout: 30_000 });
  await c.getByRole("button", { name: "Table" }).click();
  const row = c.getByRole("table").getByRole("row").filter({ hasText: n(last.max_pain) }).first();
  await expect(row).toContainText(n(Math.round(last.spot)));
  await sane(page, errors);
});

test("the option chain shows each side's last price and volume, and on a phone its strike stays in view", async ({ page }, info) => {
  const errors = await open(page, "/options?open=opt-more", "Options", who);
  const table = page.getByTestId("chain-quotes").getByRole("table");
  await expect(table.locator("tbody tr").first()).toBeVisible({ timeout: 30_000 });
  const heads = (await table.locator("thead th").allInnerTexts()).map((t) => t.trim()), rows = await table.locator("tbody tr").evaluateAll((rs) => rs.map((r) => [...r.children].map((c) => (c as HTMLElement).innerText.trim())));
  const col = (h: string) => rows.map((r) => Number((r[heads.indexOf(h)] ?? "").replace(/,/g, "")));
  for (const h of ["Call last", "Put last", "Call volume", "Put volume", "Strike"]) { expect(heads, h).toContain(h); expect(col(h).every((v) => v > 0), h).toBe(true); }
  const bids = rows.map((r) => r[heads.indexOf("Call bid / ask")].split(" / ").map(Number)), last = col("Call last");
  bids.forEach(([bid, ask], i) => { expect(last[i]).toBeGreaterThanOrEqual(bid - 0.01); expect(last[i]).toBeLessThanOrEqual(ask + 0.01); });
  if (info.project.name === "phone") {
    const at = await page.getByTestId("chain-quotes").evaluate((b) => {
      const w = [b, ...b.querySelectorAll("*")].find((x) => x.scrollWidth > x.clientWidth + 40) as HTMLElement; w.scrollLeft = w.scrollWidth;
      const k = b.querySelector("tbody th")!.getBoundingClientRect(), o = w.getBoundingClientRect(); return { moved: w.scrollLeft, x: k.x - o.x, w: k.width };
    });
    expect(at.moved).toBeGreaterThan(100); expect(at.x).toBeGreaterThanOrEqual(-1); expect(at.x).toBeLessThan(3); expect(at.w).toBeGreaterThan(40);
  }
  await sane(page, errors);
});
