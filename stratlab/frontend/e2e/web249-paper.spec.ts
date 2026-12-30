import { expect, test, type Page } from "@playwright/test";
import { clearFilters, moreFilters, openRow, typeCustom } from "./calm-kit";

// Paper trading as a picture (owner's pages, web249: 62): every session's value together, each beside simply holding its share, and one table under them. Drawn from saved answers at a fixed
// moment, Friday 9 Oct 2026 at 13:00 in India: two Indian sessions running, one American, one stopped.
const NOW = "2026-10-09T07:30:00+00:00", DAYS = ["2026-10-05", "2026-10-06", "2026-10-07", "2026-10-08", "2026-10-09"];
test.use({ timezoneId: "Asia/Kolkata" });
const session = { token_type: "bearer", expires_in: 86400, expires_at: 4102444800, refresh_token: "r", access_token: "admin-token",
  user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };
const inst = (symbol: string, us = false) => ({ id: `${us ? "US" : "NSE"}:${symbol}`, symbol, exchange: us ? "NASDAQ" : "NSE", market: us ? "US" : "IN", currency: us ? "USD" : "INR", type: "EQ" });
interface One { id: string; name: string; sym: string; us?: boolean; status?: string; eq: number[]; hold: number[]; trades: number; wins: number; entry?: number }
const ALL: One[] = [
  { id: "p1", name: "Reliance breakout", sym: "RELIANCE", eq: [100000, 100500, 100200, 101000, 102000], hold: [1000, 1010, 1005, 1020, 1030], trades: 2, wins: 1, entry: 1005 },
  { id: "p2", name: "ITC dip", sym: "ITC", eq: [100000, 99500, 99000, 99200, 98800], hold: [400, 396, 398, 402, 404], trades: 3, wins: 1 },
  { id: "p3", name: "Apple trend", sym: "AAPL", us: true, eq: [10000, 10050, 10020, 10100, 10150], hold: [250, 252, 251, 254, 255], trades: 1, wins: 1, entry: 251 },
  { id: "p4", name: "Old idea", sym: "TCS", status: "stopped", eq: [100000, 99000], hold: [3000, 2990], trades: 1, wins: 0 },
];
const row = (s: One) => ({ id: s.id, name: s.name, instrument: inst(s.sym, s.us), status: s.status ?? "running", started_at: "2026-10-05T03:50:00+00:00", stopped_at: s.status ? "2026-10-06T10:00:00+00:00" : null, stop_reason: s.status ? "Stopped by you." : null });
const facts = (s: One) => { const cap = s.eq[0], eq = s.eq[s.eq.length - 1], px = s.hold[s.hold.length - 1];
  return { id: s.id, kind: "single", tf: "1d", capital: cap, equity: eq, pnl: eq - cap, holding: !!s.entry && !s.status, qty: s.entry ? 50 : 0, open: 0, side: "long", entry: s.entry ?? null, price: px, stop: s.entry ? s.entry * 0.95 : null, target: null, unrealised: s.entry ? 50 * (px - s.entry) : 0,
    open_value: s.entry && !s.status ? 50 * px : 0, trades: s.trades, wins: s.wins, charges: 120, since: "2026-10-07", days: s.eq.map((v, i) => [DAYS[i], v]), recent: [], hold: s.hold.map((v, i) => [DAYS[i], v]) }; };
const snap = (s: One) => { const f = facts(s); return { ...row(s), kind: "single", feed_connected: true, last_tick_at: NOW, last_price: f.price, charges: 120, strategy: { name: s.name, tf: "1d", text: "", entry: [], exit: [], entryJoin: "all", risk: { capital: f.capital, sl: 5, slippage: 0.05, brokerage: 20 } },
  bars: s.hold.map((c, i) => ({ t: `${DAYS[i]}T09:15:00+05:30`, o: c, h: c * 1.01, l: c * 0.99, c })), overlays: {}, oscillators: {}, orders: [], events: s.entry ? [{ t: `${DAYS[2]}T15:30:00+05:30`, side: "buy", qty: 50, px: s.entry, why: "Entry rule" }] : [],
  equity_curve: f.days.map(([t, eq]) => ({ t: `${t}T15:30:00+05:30`, eq })), account: { capital: f.capital, equity: f.equity, cash: 50000, qty: f.qty, side: "long", entry: f.entry, stop: f.stop, target: null, unrealised: f.unrealised, realised: 0, trades: s.trades, wins: s.wins } }; };
const cur = (code: string, of: One[]) => { const f = of.map(facts), sum = (k: "capital" | "equity" | "pnl" | "open_value") => f.reduce((n, x) => n + x[k], 0);
  return { currency: code, sessions: of.length, capital: sum("capital"), equity: sum("equity"), pnl: sum("pnl"), today: 600, open_value: sum("open_value"), worst_day: { date: DAYS[2], pnl: -800 }, best_day: { date: DAYS[3], pnl: 1000 }, max_drawdown_pct: -0.4,
    deepest_fall: { pnl: -800, pct: -0.4, date: DAYS[2] }, curve: DAYS.map((t, i) => ({ t, pnl: of.reduce((n, x) => n + (x.eq[i] ?? 0) - x.eq[0], 0) })) }; };

async function open(page: Page, path: string, of = ALL) {
  const errors: string[] = [], sent: string[] = [], on = of.filter((s) => !s.status);
  page.on("pageerror", (e) => errors.push(e.message));
  await page.clock.setFixedTime(new Date(NOW));
  await page.route("**/*", (r) => {
    const u = new URL(r.request().url()), api = ["fetch", "xhr"].includes(r.request().resourceType()), id = u.pathname.match(/\/live\/sessions\/(p\d)(\/stop)?$/);
    const json = (x: unknown) => r.fulfill({ status: 200, body: JSON.stringify(x), contentType: "application/json" });
    if (api && r.request().method() !== "GET" && id) { sent.push(`${r.request().method()} ${id[1]}${id[2] ?? ""}`); return json({ ok: true }); }
    if (api && u.pathname.endsWith("/live/sessions")) return json(of.map(row));
    if (api && u.pathname.endsWith("/live/overview")) return json({ currencies: [cur("INR", on.filter((s) => !s.us)), ...(on.some((s) => s.us) ? [cur("USD", on.filter((s) => s.us))] : [])],
      sessions: on.map((s) => { const f = facts(s); return { id: s.id, name: s.name, kind: "single", currency: s.us ? "USD" : "INR", open_value: f.open_value, today: 300, pnl: f.pnl, capital: f.capital }; }), ...(u.searchParams.get("rows") ? { rows: of.map(facts) } : {}) });
    if (api && id) return json(snap(of.find((s) => s.id === id[1])!));
    return u.hostname === "127.0.0.1" || u.hostname === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  await page.getByText("What brings you here?").waitFor({ timeout: 4000 }).then(() => page.getByRole("button", { name: /All of it/ }).first().click()).catch(() => undefined);
  return { errors, sent };
}
async function sane(page: Page, errors: string[]) {
  expect(errors).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), "the page scrolls sideways").toBeLessThanOrEqual(1);
  expect(await page.locator("main").innerText()).not.toMatch(/\bNaN\b|\bundefined\b|\[object Object\]/);
}

test("every session together: the value, the figures, a box each against holding, and the table", async ({ page }) => {
  const { errors } = await open(page, "/paper"), pic = page.getByTestId("paper-picture");
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: each session stands in a box of its own with what it holds and its Stop; the same rows as a table are the other half of the switch, and the stopped ones are in a box)
  await expect(pic).toContainText("Two running sessions together", { timeout: 30_000 });
  await expect(pic).toContainText("₹2,00,800");
  await expect(pic).toContainText("+₹800 (+0.40%)");
  await expect(pic).toContainText("1 of 2");                          // holding now
  await expect(pic.getByRole("list", { name: "Totals in INR" })).toContainText("from the high point to the low on 7 Oct");
  const boxes = page.getByTestId("paper-boxes");
  await expect(boxes.locator("> li")).toHaveCount(3);                 // the American one too: a box is in percent
  await expect(boxes.locator("> li", { hasText: "Apple trend" })).toContainText("+1.5%");
  await expect(boxes.locator("> li", { hasText: "Apple trend" })).toContainText("holding +2.0%");
  await expect(boxes.locator("[data-session=p1]")).toContainText("Holding");
  await expect(boxes.locator("[data-session=p2]")).toContainText("Waiting");
  await page.getByRole("radio", { name: "Table" }).click();
  const table = page.getByTestId("behind-sessions");
  await expect(table.locator("[data-session]")).toHaveCount(3);
  await expect(table.locator("[data-session=p1]")).toContainText("Holding");
  await expect(table.locator("[data-session=p2]")).toContainText("Waiting");
  await expect(page.locator('[data-row="stopped"]')).toContainText("1");
  await pic.getByRole("combobox", { name: "Money" }).selectOption({ label: "Dollars" });
  await expect(pic).toContainText("$10,150");
  await sane(page, errors);
});

test("the filters act on the picture and on the table; a typed return is a chip like any other", async ({ page }) => {
  const { errors } = await open(page, "/paper"), table = page.getByTestId("behind-sessions");
  await expect(table.locator("[data-session]")).toHaveCount(3, { timeout: 30_000 });
  await page.getByRole("combobox", { name: "Market" }).selectOption({ label: "United States" });
  await expect(table.locator("[data-session]")).toHaveCount(1);
  await expect(page.getByTestId("paper-picture")).toContainText("$10,150");
  await clearFilters(page);
  await moreFilters(page);
  await typeCustom(page, "paper-return", "-2", "0");
  await expect(table.locator("[data-session]")).toHaveCount(1);
  await expect(table.locator("[data-session=p2]")).toBeVisible();
  await expect(page.getByTestId("filter-chips")).toContainText("Return");
  await clearFilters(page);
  await page.getByRole("combobox", { name: "Show", exact: true }).selectOption({ label: "All sessions" });
  await expect(table.locator("[data-session=p4]")).toContainText("Stopped");
  await page.getByRole("combobox", { name: "Draw", exact: true }).selectOption({ label: "Each session" });
  await expect(page.getByTestId("paper-picture")).toContainText("Return of each session");
  await sane(page, errors);
});

test("a session is stopped or deleted from its row, after a yes; a new one starts from the page", async ({ page }) => {
  const { sent } = await open(page, "/paper?show=all"), table = page.getByTestId("behind-sessions");
  await table.getByRole("button", { name: "Stop Reliance breakout" }).click({ timeout: 30_000 });
  await page.getByRole("dialog", { name: 'Stop "Reliance breakout"?' }).getByRole("button", { name: "Stop session" }).click();
  await expect.poll(() => sent).toEqual(["POST p1/stop"]);
  await table.getByRole("button", { name: "Delete Old idea" }).click();
  await page.getByRole("dialog", { name: 'Delete "Old idea"?' }).getByRole("button", { name: "Delete session" }).click();
  await expect.poll(() => sent).toEqual(["POST p1/stop", "DELETE p4"]);
  await page.getByRole("button", { name: "New session" }).click();
  await expect(page.getByRole("link", { name: "Paper trade a notebook" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Build an options strategy" })).toBeVisible();
});

test("one session opens the same picture, larger, with its account, chart, orders and rules", async ({ page }) => {
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the figures are tiles over the picture, the rules stand open beside it, the chart, the orders and the account's table are boxes)
  const { errors } = await open(page, "/paper/p3"), pic = page.getByTestId("session-picture");
  await expect(page.getByTestId("paper-account")).toContainText("$10,150", { timeout: 30_000 });
  await expect(pic).toContainText("against holding the share");
  await expect(pic).toContainText("+2.00%");                          // holding instead
  await openRow(page, "account");
  await expect(page.locator("#account")).toContainText("Equity $10,150.00");
  const account = page.getByRole("table", { name: "Paper account" });
  for (const k of ["Cash", "Open position", "Unrealised P&L", "Realised P&L", "Closed trades", "Charges so far"]) await expect(account).toContainText(k);
  await expect(account).toContainText("50 at $251.00");
  await openRow(page, "chart");
  await expect(page.getByTestId("sess-chart").locator("[data-bars]")).toHaveAttribute("data-bars", "5", { timeout: 30_000 });       // its candles are drawn
  await openRow(page, "orders");
  await expect(page.getByTestId("sess-rules")).toContainText("A 5% stop, no target; $10,000 of fake money.");
  await sane(page, errors);
  await page.getByTestId("session-switch").selectOption({ label: "Reliance breakout" });
  await expect(page).toHaveURL(/\/paper\/p1$/);
  await expect(page.getByTestId("paper-account")).toContainText("₹1,02,000");
});
