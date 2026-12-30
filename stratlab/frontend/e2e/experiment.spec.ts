import { expect, test, type Page } from "@playwright/test";
import { openRow } from "./calm-kit";

// An experiment's page tells one consistent story: one block of next steps, the open trade counted the same way in the
// header and the trade list, the unseen-data parts adding up to the trades, forex quoted to 5 decimals without a volume
// panel, and the "All" range keeping the daily candles the rules ran on. Signed in as the site owner, tour seen.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const admin = { Authorization: "Bearer admin-token" };
const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };
const SMA = (p: number) => ({ name: "Experiment page", tf: "1d", entry: [{ l: { t: "price" }, op: "xa", r: { t: "sma", p } }],
  exit: [{ l: { t: "price" }, op: "xb", r: { t: "sma", p } }], risk: { capital: 10000, sl: 0, tgt: 0, brokerage: 0, slippage: 0.05 } });

async function open(page: Page, path: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  const ask = page.getByText("What brings you here?");
  await ask.waitFor({ timeout: 3000 }).then(() => page.getByRole("button", { name: /All of it/ }).first().click()).catch(() => undefined);
  return errors;
}

test("experiment page: one next-step block, counts that add up, forex decimals and no forex volume", async ({ page, request }, info) => {
  const nb = await (await request.post(`${API}/notebooks`, { headers: admin,
    data: { name: `FX page ${info.project.name}`, strategy: SMA(20), instrument: "FX:EURUSD=X" } })).json();
  const run = await request.post(`${API}/notebooks/${nb.id}/experiments`, { headers: admin, data: { days: 730 } });
  expect(run.ok(), await run.text()).toBeTruthy();
  const exp = (await run.json()).experiment;
  // no weekend candles for a weekday market
  for (const t of exp.trades) expect(new Date(`${t.entry_t.slice(0, 10)}T12:00:00Z`).getUTCDay() % 6, `${t.entry_t} is a weekend`).not.toBe(0);
  const errors = await open(page, `/n/${nb.id}/e/1`);
  // (updated on purpose, web249: the verdict is the page's title)
  await expect(page.getByTestId("run-picture")).toBeVisible({ timeout: 30_000 });

  // one place for what to do next
  await expect(page.getByRole("toolbar", { name: "Next step" })).toHaveCount(1);
  await expect(page.getByText("What to try next")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Next experiment →" })).toHaveCount(0);

  // the verdict states the comparison with buying and holding once, in its headline (VR1-062: the sentence under it said it again), and The numbers give both figures
  // (a run that lost money says that in the title and the comparison on the line under it)
  await expect(page.getByTestId("verdict-line").or(page.getByRole("heading", { level: 1 })).filter({ hasText: /buy and hold/i })).toHaveCount(1);
  await expect(page.getByRole("region", { name: "The verdict", exact: true })).not.toContainText("buying and holding over the same period");
  await expect(await openRow(page, "numbers")).toContainText("Buy and hold");          // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: a box that opens)

  // the open trade is counted the same way in the header and the trade list
  const open_ = exp.trades.filter((t: { exit_t: string | null }) => !t.exit_t).length;
  const closed = exp.trades.length - open_;
  const counted = `${closed} trade${closed === 1 ? "" : "s"}${open_ ? ` + ${open_} still open` : ""}`;
  await expect(page.locator(".k-page").first()).toContainText(counted);
  const trades = page.getByRole("region", { name: "Every trade", exact: true });
  await expect(trades).toContainText(`${closed} closed${open_ ? ` + ${open_} still open` : ""}`);
  await expect(trades).toContainText("P&L and Return after costs");

  // how the test filled its orders, with its own slippage, under the trades (Instinct, 2 Nov: the execution model said on the result)
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: in the box "How the test works")
  const how = await openRow(page, "how");
  await expect(how.getByTestId("trades-fills")).toContainText(`fills at the next candle's open, ${exp.strategy?.risk?.slippage ?? 0.05}% worse for slippage`);
  await expect(how.getByTestId("trades-fills")).toContainText("at that candle's open when the price gapped past it");

  // the unseen-data parts add up to the closed trades
  const unseen = exp.verdict.checks.find((c: { id: string }) => c.id === "unseen").data;
  expect(unseen.built_trades + unseen.unseen_trades).toBe(closed);

  // forex quoted to 5 decimals, and no volume for spot forex (a phone's short trade cards show every figure on a tap, DA-027)
  const full = trades.getByRole("radio", { name: "Every detail" });
  if (await full.isVisible()) await full.click();
  await expect(trades.locator("td").filter({ hasText: /^\$\d\.\d{5}$/ }).first()).toBeVisible();
  await openRow(page, "chart");
  const chart = page.locator(".pc-foot").first();
  await expect(chart.getByRole("button", { name: "Vol" })).toHaveCount(0);

  // "All" keeps the daily candles the rules ran on
  await page.getByRole("radio", { name: "All" }).click();
  await expect(page.locator(".pc-legend").first()).toContainText("Daily");
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  expect(errors).toEqual([]);
});

test("running an unchanged experiment again is refused without spending one", async ({ request }, info) => {
  const nb = await (await request.post(`${API}/notebooks`, { headers: admin,
    data: { name: `Rerun ${info.project.name}`, strategy: SMA(10), instrument: "CRYPTO:BTC-USD" } })).json();
  expect((await request.post(`${API}/notebooks/${nb.id}/experiments`, { headers: admin, data: { days: 365 } })).ok()).toBeTruthy();
  const again = await request.post(`${API}/notebooks/${nb.id}/experiments`, { headers: admin, data: { days: 365 } });
  expect(again.status()).toBe(409);
  expect((await again.json()).detail.code).toBe("unchanged");
});
