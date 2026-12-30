import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { API, open, sane, sessionAs, TAXPNL } from "./pages-kit";
import { openRow } from "./calm-kit";

// The Trade pages as the owner approved them on 29 Dec 2026 (one test a page: what is new on it, on a phone and a computer).
test("New notebook: two numbered steps, the examples as rows, the classic ideas drawn, the import and the other tools", async ({ page }) => {
  const errors = await open(page, "/new", "What trading idea do you want to test?");
  await page.getByRole("button", { name: /I've done a bit/ }).click({ timeout: 1500 }).catch(() => undefined);
  const main = page.locator("main"), where = page.getByRole("region", { name: "Where to test" }), say = page.getByRole("region", { name: "Describe your idea" });
  await expect(where.locator(".step-no")).toHaveText("1");
  await expect(say.locator(".step-no")).toHaveText("2");
  // what is picked in the first step is what the examples of the second name
  await where.getByRole("button", { name: "NIFTY BANK", exact: true }).click();
  await expect(say.locator(".idea-ex > button")).toHaveCount(5);
  await expect(say.locator(".idea-ex > button").first()).toContainText(/BANK/i);
  await where.getByRole("button", { name: "Pick another" }).click();
  await expect(say.getByRole("link", { name: "Read a company first" })).toHaveAttribute("href", "/research");
  const classic = page.locator("#classic-ideas");
  await expect(classic.locator("svg.nn-sketch")).toHaveCount(3);
  for (const level of ["Easiest", "Easy", "Moderate"]) await expect(classic.getByText(level, { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Import a strategy" }).click();
  await expect(page.getByRole("region", { name: "Import a strategy" })).toBeVisible();
  await openRow(page, "explore");          // the count on the box is of the tools in it, one that came in late too
  await expect.poll(async () => (await main.locator(".k-more-link").count()) - Number((await page.locator('[data-row="explore"]').innerText()).match(/(\d+) other tools/)![1])).toBe(0);
  await sane(page, errors);
});

const as = { Authorization: "Bearer admin-token" };          // (the account the pages open as)
const RSI = { name: "Dips", tf: "1d", text: "Buy when RSI 14 is below 40, sell above 55", entry: [{ l: { t: "rsi", p: 14 }, op: "lt", r: { t: "num", v: 40 } }], exit: [{ l: { t: "rsi", p: 14 }, op: "gt", r: { t: "num", v: 55 } }],
  risk: { capital: 100000, riskPct: 1, sl: 5, tgt: 0, brokerage: 0, slippage: 0.05 } };
/** A notebook of the account the pages open as, tested once. */
async function book(request: import("@playwright/test").APIRequestContext, name: string) {
  const nb = await (await request.post(`${API}/notebooks`, { headers: as, data: { name, question: "Does it beat holding?", strategy: RSI, instrument: "IN:RELIANCE" } })).json();
  const run = await request.post(`${API}/notebooks/${nb.id}/experiments`, { headers: as, data: { days: 730, label: "First try" } });
  expect(run.ok(), await run.text()).toBeTruthy();
  return { id: nb.id as string, e: (await run.json()).experiment };
}

test("Inside a notebook: the last result on top with the run's own figures, the rules in three boxes, testing again, and four boxes that open", async ({ page, request }, info) => {
  const { id, e } = await book(request, `Dips ${info.project.name}`);
  const errors = await open(page, `/n/${id}`, `Dips ${info.project.name}`);
  const last = page.getByTestId("last-result"), sign = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}%`;
  await expect(last).toContainText("First try", { timeout: 30_000 });
  await expect(last.locator("dl, ul, [role=list]").filter({ hasText: "Worst fall" }).first()).toContainText(sign(e.stats.ret));
  await expect(last).toContainText(sign(e.stats.buy_hold_ret));
  await expect(last.getByRole("list", { name: "The four checks" }).getByRole("listitem")).toHaveCount(e.verdict.checks.length);
  await expect(last.getByRole("link", { name: "Open the full result" })).toHaveAttribute("href", `/n/${id}/e/1`);
  // the rules are three boxes, and a change of one says the last test is of other rules
  for (const name of ["When it buys", "When it sells", "How much, and how often it looks"]) await expect(page.getByRole("region", { name, exact: true })).toBeVisible();
  await expect(last.getByTestId("last-older")).toHaveCount(0);
  await page.getByRole("region", { name: "When it buys" }).getByRole("button", { name: /^Right side: 40/ }).click();
  await page.locator(".k-popover").getByRole("spinbutton").first().fill("35");
  await page.keyboard.press("Escape");
  await expect(last.getByTestId("last-older")).toBeVisible();
  await expect(page.getByRole("button", { name: "Run test 2" })).toBeEnabled();
  const tests = await openRow(page, "tests");
  await expect(tests.getByRole("link", { name: "First try" })).toBeVisible();
  await expect((await openRow(page, "about")).getByRole("textbox", { name: "Notebook name" })).toHaveValue(`Dips ${info.project.name}`);
  await expect((await openRow(page, "sip")).getByRole("link", { name: "Test as a SIP" })).toHaveAttribute("href", /\/money\/sip-test\?symbol=RELIANCE/);
  await sane(page, errors);
});

test("A test's result: the picture with its six figures, four same boxes for skill or luck, what is kept beside the costs, every trade, and nine boxes", async ({ page, request }, info) => {
  const { id, e } = await book(request, `Result ${info.project.name}`), phone = info.project.name === "phone";
  const errors = await open(page, `/n/${id}/e/1`, "The rule against buying and holding");
  const figure = (name: string) => page.getByRole("list", { name: "Figures of this run" }).getByRole("listitem").filter({ hasText: name }), sign = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}%`;
  await expect(figure("The rule")).toContainText(sign(e.stats.ret));
  await expect(figure("Buy and hold")).toContainText(sign(e.stats.buy_hold_ret));
  await expect(figure("Worst fall").first()).toContainText(sign(e.stats.mdd));
  const checks = page.getByTestId("four-checks").locator(":scope > li");
  await expect(checks).toHaveCount(e.verdict.checks.length);
  if (!phone) { const sizes = await checks.evaluateAll((els) => els.map((x) => Math.round(x.getBoundingClientRect().width))); expect(Math.max(...sizes) - Math.min(...sizes), "four boxes of one width").toBeLessThan(2); }
  // what is kept and the costs say one total
  const costs = `₹${Math.round(e.costs.total).toLocaleString("en-IN")}`;
  await expect(page.getByRole("region", { name: "Where the costs went" })).toContainText(costs);
  await expect(page.getByRole("region", { name: "What you would keep" })).toContainText(costs);
  await expect(page.getByTestId("run-trades").locator("tbody tr")).toHaveCount(e.trades.length);
  for (const row of ["chart", "account", "checks", "forward", "similar", "rules", "numbers", "keep", "how"]) await expect(page.locator(`[data-row="${row}"]`), row).toBeVisible();
  await expect(await openRow(page, "rules")).toContainText("RSI 14 is below 40");
  const numbers = (await openRow(page, "numbers")).getByRole("row").filter({ hasText: "Total return" });
  await expect(numbers).toContainText(sign(e.stats.ret));
  await sane(page, errors);
});

test("Strategy library: five figures that agree with the rules drawn, each row with its figures, and an opened row with the rule in words", async ({ page, request }) => {
  const { entries } = await (await request.get(`${API}/library?sort=hold&whose=official`, { headers: as })).json() as { entries: { id: string; name: string; ran?: boolean; stats: { ret: number | null; buy_hold: number | null; trades: number | null }; vs_hold?: { gap: number } | null }[] };
  const drawn = entries.filter((e) => e.ran !== false && (e.stats.trades ?? 1) > 0 && e.stats.ret != null), compared = drawn.filter((e) => e.vs_hold || e.stats.buy_hold != null);
  const errors = await open(page, "/library", "Every rule against simply holding");
  const figure = (name: string) => page.getByRole("list", { name: "What the rules add up to" }).getByRole("listitem").filter({ hasText: name });
  await expect(figure("Lost money")).toContainText(`${drawn.filter((e) => e.stats.ret! < 0).length} of ${drawn.length}`, { timeout: 30_000 });
  await expect(figure("Ahead of holding")).toContainText(`${compared.filter((e) => (e.vs_hold?.gap ?? e.stats.ret! - e.stats.buy_hold!) >= 0.05).length} of ${compared.length}`);
  const rows = page.getByTestId("lib-rows").locator("li");
  await expect(rows).toHaveCount(drawn.length);
  const first = drawn[0], v = Math.round(Math.abs(first.stats.ret!));
  await expect(rows.first().locator(".lib-figs")).toContainText(`${v}%`);
  await rows.first().locator("button").first().click();
  await expect(rows.first().getByRole("button", { name: /^Copy and re-test/ })).toHaveText("Copy and change it");
  await expect(rows.first()).toContainText("Buys when");
  await sane(page, errors);
});

test("Import: drop or paste side by side, what is read, the three places it can end up; plain words with nothing in them are refused in the page", async ({ page }, info) => {
  const errors = await open(page, "/import", "Where it ends up");
  const box = page.getByRole("region", { name: "Bring it in" });
  await expect(box.getByRole("button", { name: "Choose a file" })).toBeVisible();
  const paste = box.getByLabel("Or paste the strategy"), drop = box.locator(".k-drop");
  const [a, b] = [(await drop.boundingBox())!, (await paste.boundingBox())!];
  if (info.project.name === "phone") expect(b.y).toBeGreaterThanOrEqual(a.y + a.height);
  else { expect(Math.abs(a.y - b.y)).toBeLessThan(2); expect(Math.abs(a.height - b.height)).toBeLessThan(2); }
  for (const kind of ["Pine Script", "Python", "MetaTrader", "AmiBroker", "StratLab export", "Config file", "Plain words"]) await expect(box.getByText(kind, { exact: true })).toBeVisible();
  await expect(page.getByRole("region", { name: "Where it ends up" }).getByRole("listitem")).toHaveCount(3);
  await box.getByRole("button", { name: "Import and build my notebook" }).click();
  await expect(box.getByRole("status")).toContainText("Choose a file or paste your strategy first.");
  await sane(page, errors);
});

test("Options backtest: the sample's six figures come from its trades, the checks stand under it, every expiry beside the big moves, and the rest are boxes", async ({ page }, info) => {
  const errors = await open(page, "/options/backtest", "Running profit, and every expiry under it", sessionAs("load-219", "u-load-219", "load219@example.com"));
  const { result: r } = await page.evaluate(async (api) => (await fetch(`${api}/options/backtest/sample`, { headers: { Authorization: "Bearer load-219" } })).json(), API) as { result: { trades: { pnl: number; exit_t: string | null; expiry: string }[]; stats: { n: number; win: number }; verdict: { checks: unknown[] } } };
  const tile = (name: string) => page.getByRole("list", { name: "Figures of this test" }).getByRole("listitem").filter({ hasText: name });
  const won = r.trades.filter((t) => t.exit_t && t.pnl > 0).length;
  await expect(tile("Made money")).toContainText(`${won} of ${r.stats.n} trades`);
  await expect(tile("After costs")).toContainText(Math.round(r.trades.reduce((a, t) => a + t.pnl, 0)).toLocaleString("en-IN").slice(0, -1));   // the last rupee is a rounding
  await expect(page.getByRole("region", { name: "The four checks" }).getByTestId("options-bt-verdict")).toBeVisible();
  const table = page.getByTestId("obt-expiries"), move = page.getByTestId("obt-move-part");
  expect(await table.locator("tbody tr:not(.k-detail-row)").count()).toBe(new Set(r.trades.map((t) => t.expiry)).size);
  const [a, b] = [(await table.boundingBox())!, (await move.boundingBox())!];
  if (info.project.name === "phone") expect(b.y).toBeGreaterThanOrEqual(a.y + a.height); else if ((page.viewportSize()!.width) >= 1360) expect(Math.abs(a.y - b.y)).toBeLessThan(2);
  for (const id of ["trades", "figures", "costs", "account", "checks", "made"]) { await openRow(page, id); await expect(page.locator(`[id="${id}"][data-open]`)).toBeVisible(); }
  await sane(page, errors);
});

test("Paper trading: every running session has its box with its Stop, the same rows as a table, and the figures add up to what the server gave", async ({ page }) => {
  const at = "2026-10-21T03:50:00+00:00", inst = (symbol: string) => ({ id: `NSE:${symbol}`, symbol, exchange: "NSE", market: "IN", currency: "INR", type: "EQ" });
  const list = ["Reliance breakout", "ITC dip", "Old idea"].map((name, i) => ({ id: `s${i}`, name, status: i === 2 ? "stopped" : "running", started_at: at, stopped_at: i === 2 ? "2026-10-22T10:00:00+00:00" : null, stop_reason: null, instrument: inst(["RELIANCE", "ITC", "TCS"][i]), strategy: { tf: "1d" } }));
  await page.route(/\/live\/sessions$/, (r) => r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(list) }));
  const now = [
    { id: "s0", name: "Reliance breakout", kind: "notebook", currency: "INR", capital: 100000, pnl: 2000, today: 300, open_value: 51500, holding: true, qty: 50, entry: 1005, price: 1030, stop: 954.75, unrealised: 1250, trades: 2, wins: 1, charges: 90 },
    { id: "s1", name: "ITC dip", kind: "notebook", currency: "INR", capital: 100000, pnl: -1200, today: 0, open_value: 0, holding: false, qty: 0, price: 404, unrealised: 0, trades: 3, wins: 1, charges: 60 }];
  const rows = now.map((x, i) => ({ ...x, status: "running", market: "IN", symbol: ["RELIANCE", "ITC"][i], tf: "1d", started_at: at, equity: x.capital + x.pnl, realised: x.pnl - x.unrealised, days: [], recent: [], hold: [] }));
  await page.route(/\/live\/overview/, (r) => r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ currencies: [], sessions: now, rows }) }));
  const errors = await open(page, "/paper", "Two running sessions together"), pic = page.getByTestId("paper-picture"), boxes = page.getByTestId("paper-boxes");
  await expect(pic).toContainText("₹2,00,800");
  await expect(pic).toContainText("+₹800 (+0.40%)");
  await expect(pic).toContainText("5, and 2 made money");
  await expect(boxes.locator("[data-session]")).toHaveCount(2);
  await expect(boxes.locator("[data-session=s0]")).toContainText("₹1,005.00, ₹1,030.00");
  await expect(boxes.locator("[data-session=s1]")).toContainText("nothing open");
  await boxes.getByRole("button", { name: "Stop Reliance breakout" }).click();
  await page.getByRole("dialog", { name: 'Stop "Reliance breakout"?' }).getByRole("button", { name: /Cancel|Close|Keep/ }).first().click();
  await page.getByRole("radio", { name: "Table" }).click();
  await expect(page.getByRole("table", { name: "Your sessions" }).locator("[data-session]")).toHaveCount(2);
  await openRow(page, "stopped");
  await expect(page.locator("#stopped")).toContainText("Old idea");
  await sane(page, errors);
});

test("An open paper session: six figures, what is open beside the line, every closed trade with the charges of its two orders, and the rest in boxes", async ({ page }, info) => {
  const day = (n: number, h = "15:30") => `2026-10-${n}T${h}:00+05:30`, o = (t: string, side: string, qty: number, px: number, why: string, pnl?: number) => ({ t, side, qty, px, why, sym: "RELIANCE", ...(pnl != null ? { pnl } : {}) });
  const row = { id: "ov1", name: "Reliance breakout", status: "running", started_at: day(12, "09:20"), stopped_at: null, stop_reason: null, instrument: { id: "NSE:RELIANCE", symbol: "RELIANCE", exchange: "NSE", market: "IN", currency: "INR", type: "EQ" } };
  const events = [o(day(13), "buy", 50, 1000, "Entry rule"), o(day(14), "sell", 50, 1040, "Exit rule", 1940), o(day(15), "buy", 50, 1030, "Entry rule"), o(day(16), "sell", 50, 1010, "Stop loss", -1050), o(day(19), "buy", 50, 1005, "Entry rule")];
  const snap = { ...row, kind: "single", feed_connected: true, last_tick_at: "2026-10-28T05:29:00Z", last_price: 1030, charges: 140, strategy: { ...RSI, tf: "1d" }, bars: [], overlays: {}, oscillators: {}, orders: [], events,
    equity_curve: [14, 15, 16, 19, 20, 21].map((d, i) => ({ t: day(d), eq: [101940, 101900, 100890, 101000, 101500, 102140][i] })),
    account: { capital: 100000, equity: 102140, cash: 50640, qty: 50, side: "long", entry: 1005, stop: 955, target: 1055, unrealised: 1250, realised: 890, trades: 2, wins: 1 } };
  await page.route(/\/live\/sessions$/, (r) => r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify([row]) }));
  await page.route(/\/live\/sessions\/ov1$/, (r) => r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(snap) }));
  const errors = await open(page, "/paper/ov1", "Reliance breakout"), now = page.getByTestId("sess-now"), closed = page.getByTestId("sess-closed");
  await expect(page.getByTestId("paper-account").getByRole("listitem")).toHaveCount(6);
  await expect(page.getByTestId("paper-account")).toContainText("₹1,02,140");
  await expect(now).toContainText("₹1,005");
  await expect(now).toContainText("₹955");
  await expect(now).toContainText("₹1,055");
  await expect(now).toContainText("+₹1,250");
  // the gain between the two prices, less what the trade made: 50 × 40 − 1,940 and 50 × −20 + 1,050
  const rows = closed.locator("tbody tr");
  await expect(rows).toHaveCount(2);
  await expect(rows.first()).toContainText("Stop loss");
  await expect(rows.first()).toContainText("−₹1,050");
  await expect(rows.nth(1)).toContainText("+₹1,940");
  if (info.project.name === "desktop") { await expect(rows.first()).toContainText("₹50"); await expect(rows.nth(1)).toContainText("₹60"); }
  await openRow(page, "orders");
  await expect(page.locator("#orders")).toContainText("Entry rule");
  await openRow(page, "account");
  await expect(page.locator("#account").getByRole("table")).toContainText("₹50,640");
  await sane(page, errors);
});

test("Trade journal: the sum beside the running result, three breakdowns that each add up to it, the checks and every trade open, the rest in boxes", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 307 : 304, headers = { Authorization: `Bearer load-${n}` };
  expect((await request.delete(`${API}/trade/journal`, { headers })).ok()).toBeTruthy();
  const up = await request.post(`${API}/trade/journal/import?filename=z.zip&mode=add`, { headers: { ...headers, "Content-Type": "application/octet-stream" }, data: readFileSync(`${TAXPNL}zerodha_taxpnl_2024_2025.zip`) });
  expect(up.ok(), await up.text()).toBeTruthy();
  const j = (await up.json()).journal, rs = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}₹${Math.abs(Math.round(v)).toLocaleString("en-IN")}`, num = (t: string) => Number(t.replace(/[^\d−-]/g, "").replace("−", "-"));
  const errors = await open(page, "/trade/journal", "Running profit", sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`)), sums = page.getByRole("region", { name: "Figures of these trades" });
  await expect(sums).toContainText(rs(j.summary.net));
  await expect(sums).toContainText(`${j.summary.wins} of ${j.summary.n}`);
  for (const by of ["instrument", "weekday", "hold"]) {
    const figs = await page.getByTestId(`j-by-${by}`).locator("li > b").allInnerTexts();
    expect(figs.length).toBeLessThanOrEqual(8);
    expect(Math.abs(figs.reduce((a, t) => a + num(t), 0) - j.summary.net), `${by} adds up to the whole`).toBeLessThanOrEqual(figs.length);
  }
  await expect(page.locator("#checks [data-check]")).toHaveCount(j.verdict.checks.length);
  await expect(page.locator("#checks [data-check=costs]")).toContainText(rs(j.verdict.checks.find((c: { id: string }) => c.id === "costs").data.doubled));
  // a breakdown's own line opens the table broken down the same way, every line of it
  await page.getByRole("button", { name: /^All \d+, with trades won$/ }).click();
  await expect(page.getByRole("table", { name: "P&L by instrument" }).locator("tbody tr")).toHaveCount(j.breakdowns.instrument.length);
  await page.getByLabel("Break the P&L down by").selectOption("");
  await openRow(page, "figures");
  await expect(page.locator("#figures").getByRole("list", { name: "Stats" })).toContainText("Longest streaks");
  await openRow(page, "risk");
  await expect(page.locator("#risk")).toContainText("R-multiples");
  await sane(page, errors);
  await request.delete(`${API}/trade/journal`, { headers });
});

test("Chart replay: what came next is hidden, a trade with its stop and target in one order, the account beside it, and the list of practice trades adds up", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 313 : 310, headers = { Authorization: `Bearer load-${n}` };
  expect((await request.delete(`${API}/trade/journal`, { headers })).ok()).toBeTruthy();
  expect((await request.delete(`${API}/trade/replay`, { headers })).ok()).toBeTruthy();
  // one replay played before, so the list has a trade to add to
  const first = await (await request.post(`${API}/trade/replay`, { headers, data: { random: true, tf: "1d" } })).json();
  expect((await request.post(`${API}/trade/replay/${first.id}/finish`, { headers, data: { cursor: first.first + 5, save: true, orders: [{ i: first.first - 1, action: "short", qty: 3 }, { i: first.first + 2, action: "flat" }] } })).ok()).toBeTruthy();
  await request.post(`${API}/trade/replay`, { headers, data: { random: true, tf: "1d" } });
  const errors = await open(page, "/trade/replay", "Hidden stock", sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`)), box = page.getByTestId("rp-player");
  await expect(box).toContainText("What came next is hidden");          // the one left unfinished stands open where it was left
  if (phone) { await page.getByRole("button", { name: /^Start another replay/ }).click(); await expect(page.getByTestId("rp-new")).toBeVisible(); }
  const buy = box.getByRole("button", { name: /^Buy at the last close/ }), at = Number((await buy.innerText()).replace(/[^\d.]/g, "")), round = (v: number) => Math.round(v * 100) / 100;
  await box.getByLabel("Quantity").fill("10");
  await box.getByLabel("Stop price").fill(String(round(at * 1.1)));          // on the wrong side: said, and nothing is bought
  await buy.click();
  await expect(page.getByText(/^After buying, a stop goes below the last close/)).toBeVisible();
  await expect(page.getByTestId("rp-position")).toHaveText("Nothing");
  await box.getByLabel("Stop price").fill(String(round(at * 0.5)));
  await box.getByLabel("Target price").fill(String(round(at * 2)));
  await buy.click();
  await expect(page.getByTestId("rp-position")).toHaveText("10 shares");
  await box.getByRole("button", { name: "Remove target" }).click();
  await expect(box.getByRole("button", { name: "Remove target" })).toHaveCount(0);
  await expect(box.getByRole("button", { name: "Remove stop" })).toBeVisible();
  await box.getByRole("button", { name: "Next candle" }).click();
  await box.getByRole("button", { name: "Close the trade" }).click();
  await expect(page.getByTestId("rp-closed")).toHaveText(/^1, (1|none) made money$/);
  await box.getByRole("radio", { name: "Sell" }).or(box.getByRole("button", { name: "Sell", exact: true })).first().click();
  await expect(box).toContainText("no limit to what it can lose");
  await sane(page, errors);
  await box.getByRole("button", { name: "Finish and save to journal" }).click();
  await expect(page.getByTestId("rp-done")).toContainText("1 practice trade saved to your");
  const p = (await (await request.get(`${API}/trade/replay`, { headers })).json()).practice, list = page.getByTestId("rp-practice-box");
  expect(p.trades.length).toBe(2);
  expect(Math.abs(p.trades.reduce((a: number, t: { net: number }) => a + t.net, 0) - p.net)).toBeLessThan(0.02);
  await expect(list.getByRole("table", { name: "Practice trades" }).locator("tbody tr").filter({ hasText: /₹/ })).toHaveCount(2);
  await expect(list).toContainText(p.trades[0].symbol);
  await expect(page.getByTestId("rp-practice")).toContainText("2 practice trades in your journal");
  await openRow(page, "how");
  await expect(page.locator("#how")).toContainText("the stop counts first");
  await sane(page, errors);
  await request.delete(`${API}/trade/journal`, { headers });
});

test("Stock futures: five boxes count the stocks of the picture and pick them, the plain names with the market's own in the notes, one stock's own card", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 317 : 311, headers = { Authorization: `Bearer load-${n}` };
  const errors = await open(page, "/trade/positioning/stocks", "Price across, open contracts up", sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`));
  const t = (await (await request.get(`${API}/trade/stock-futures`, { headers })).json()) as { rows: { symbol: string; b: string | null; m: number | null }[]; watch_at: number };
  const count = async (id: string) => Number((await page.getByTestId(`pick-${id}`).innerText()).trim().split(/\s+/).at(-1)), dots = page.getByTestId("sf-scatter"), table = page.getByRole("table", { name: "Stock futures by stock" });
  for (const b of ["LB", "SB", "SC", "LU"]) expect(await count(b), b).toBe(t.rows.filter((r) => r.b === b).length);
  const near = t.rows.filter((r) => (r.m ?? 0) >= t.watch_at).length;
  expect(await count("near")).toBe(near);
  const all = Number(await dots.getAttribute("data-n"));
  await page.getByTestId("pick-near").click();
  await expect(dots).toHaveAttribute("data-n", String(near));
  await expect(table.locator("tbody tr[data-stock]")).toHaveCount(near);
  expect(await count("LB"), "the other boxes still count every stock").toBe(t.rows.filter((r) => r.b === "LB").length);
  await page.getByTestId("pick-near").click();
  await expect(dots).toHaveAttribute("data-n", String(all));
  await openRow(page, "made");
  await expect(page.locator("#made")).toContainText("Sellers leaving, the market's short covering");
  await table.getByRole("link", { name: "RELIANCE" }).click();
  const one = page.locator("#sf-detail");
  await expect(one.getByRole("button", { name: /^Alert on MWPL use/ })).toBeVisible();
  await expect(one.getByRole("list", { name: "RELIANCE figures" })).toContainText(/% a year, share ₹/);
  await sane(page, errors);
});

test("Closing auction: five figures counted from the shares, the boxes shut until pressed, and an expiry day's own box with the person's legs", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 319 : 313, headers = { Authorization: `Bearer load-${n}` };
  const got = await (await request.get(`${API}/trade/closing-auction`, { headers })).json() as { stocks: { symbol: string; gap: number | null }[]; expiry: object };
  // an expiry day, in this page only: two series, and one practice trade with a sold call
  await page.route((u) => u.pathname === "/trade/closing-auction", async (r) => (r.request().resourceType() === "document" ? r.fallback() : r.fulfill({ json: { ...got, expiry: { ...got.expiry, series: ["NIFTY", "BANKNIFTY"],
    positions: [{ session: "x1", name: "Iron condor", underlying: "NIFTY", settle_on: 25000, basis: "the index's indicative close", open_pnl: 1500, closed_pnl: -200, legs: [{ sym: "NIFTY25100CE", side: "sell", opt: "CE", strike: 25100, qty: 75, entry: 20, value: 0, pnl: 1500 }] }] } } })));
  const errors = await open(page, "/trade/closing-auction", "Final price against the reference", sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`));
  const gaps = got.stocks.map((s) => s.gap).filter((g): g is number => g != null), tiles = page.getByRole("list", { name: "The auction in figures" });
  await expect(page.getByTestId("cas-up")).toContainText(String(gaps.filter((g) => g > 0.005).length));
  await expect(page.getByTestId("cas-down")).toContainText(String(gaps.filter((g) => g < -0.005).length));
  await expect(tiles.getByRole("listitem")).toHaveCount(5);
  await expect(tiles).toContainText(got.stocks.reduce((a, s) => ((s.gap ?? -9) > (a.gap ?? -9) ? s : a)).symbol);
  await expect(page.locator("#cas-times, #cas-past, #cas-expiry")).toHaveCount(0);
  const expiry = page.locator('[data-row="cas-expiry"]');
  await expect(expiry).toContainText("Expiry today: NIFTY, BANKNIFTY");
  await expiry.click();
  const legs = page.locator("#cas-expiry");
  await expect(legs.getByRole("link", { name: "Iron condor" })).toHaveAttribute("href", "/options/s/x1");
  await expect(legs).toContainText("Sold 25100 CE");
  await expect(legs).toContainText("Open legs ₹1,500 before charges");
  const kept = await openRow(page, "cas-past");
  await expect(kept.locator("tr[data-cas-day]").first()).toBeVisible();
  await sane(page, errors);
});

test("Trend scan: the eight rules and how it is made are boxes, a rule pressed in one draws it, Filters keeps the first line on a phone, and a plan without scans reads the rules", async ({ page }, info) => {
  const phone = info.project.name === "phone", n = phone ? 322 : 316;
  const errors = await open(page, "/research/scan?region=IN&set=nifty50", "Rules down, companies across", sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`));
  await expect(page.locator("#scan-rules, #scan-made")).toHaveCount(0);
  if (phone) { const a = (await page.getByTestId("scan-group").boundingBox())!, b = (await page.getByTestId("filters-fold").boundingBox())!; expect(Math.abs(a.y + a.height / 2 - b.y - b.height / 2), "one line").toBeLessThan(4); }
  // a small laptop keeps every figure beside the company, and the table still fits its card
  if (!phone) { await page.setViewportSize({ width: 1280, height: 900 });
    for (const c of ["Under its high", "Over 200-day", "Volume", "1 year"]) await expect(page.getByRole("columnheader", { name: c }).first(), c).toBeVisible();
    await page.setViewportSize({ width: 1440, height: 1000 }); }
  const rules = await openRow(page, "scan-rules"), now = Number(await rules.locator('tr[data-rule="rsi_bounce"] td').last().innerText().then((t) => t.match(/\d+$/)![0]));
  await rules.getByRole("button", { name: "RSI oversold bounce" }).click();
  await expect(page.getByTestId("scan-grid")).toHaveAttribute("data-n", String(now));
  await expect(page.getByTestId("scan-n")).toHaveText(String(now));
  await sane(page, errors);
  const free = await page.context().browser()!.newContext({ baseURL: info.project.use.baseURL, viewport: page.viewportSize() }), p2 = await free.newPage();
  const f = phone ? 321 : 315, e2 = await open(p2, "/research/scan", "The eight rules", sessionAs(`load-${f}`, `u-load-${f}`, `load${f}@example.com`));
  await expect(p2.getByTestId("scan-rules").locator("tr[data-rule]")).toHaveCount(8);
  await sane(p2, e2);
  await free.close();
});

test("Compare two tests: the two in blue and orange, eight figures that are the server's own, and the notebook's other test put beside either", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 328 : 319, auth = { Authorization: `Bearer load-${n}` };
  const rule = (a: number, b: number) => ({ name: "Two tests", tf: "1d", entry: [{ l: { t: "ema", p: a }, op: "xa", r: { t: "ema", p: b } }], exit: [{ l: { t: "ema", p: a }, op: "xb", r: { t: "ema", p: b } }],
    risk: { capital: 100000, riskPct: 2, sl: 4, tgt: 0, brokerage: 0, slippage: 0.05 } });
  const nb = await (await request.post(`${API}/notebooks`, { headers: auth, data: { name: "Two tests", question: "q", strategy: rule(10, 30), instrument: "IN:RELIANCE" } })).json();
  for (const [a, b] of [[10, 30], [8, 24], [15, 45]]) {
    await request.put(`${API}/notebooks/${nb.id}`, { headers: auth, data: { strategy: rule(a, b) } });
    expect((await request.post(`${API}/notebooks/${nb.id}/experiments`, { headers: auth, data: { days: 1095 } })).ok()).toBeTruthy();
  }
  const got = (await (await request.get(`${API}/notebooks/${nb.id}`, { headers: auth })).json()).experiments as { v: number; stats: { ret: number; n: number; win: number } }[];
  const errors = await open(page, `/n/${nb.id}/compare?a=1&b=2`, "Two tests of", sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`));
  const pick = page.getByRole("region", { name: "Pick two runs" }), moved = page.getByTestId("moved");
  await expect(pick.locator(".kb-row")).toHaveCount(2);
  await expect(page.getByTestId("what-changed")).toContainText("EMA 10 crosses above EMA 30 → EMA 8 crosses above EMA 24");
  await expect(page.locator("main h1")).toHaveText(/^Test 2 returned (more than|less than|the same as) test 1, and fell (further|less|as far)$/);
  await expect(moved.locator(".kb-tile")).toHaveCount(8);
  const say = (v: number) => `${v < 0 ? "−" : "+"}${Math.abs(v).toFixed(1)}%`, of = (v: number) => got.find((e) => e.v === v)!.stats;
  await expect(moved.locator(".kb-tile").first()).toContainText(`${say(of(1).ret)} to ${say(of(2).ret)}`);
  await expect(moved.locator(".kb-tile").nth(2)).toContainText(`${of(1).n} to ${of(2).n}`);
  await sane(page, errors);
  // the third test beside the first, from its row, and the list of them all in "Change"
  await page.getByTestId("not-compared").getByRole("button", { name: "Compare with test 1" }).click();
  await expect(page).toHaveURL(/a=1&b=3/);
  await expect(moved.locator(".kb-tile").first()).toContainText(`${say(of(1).ret)} to ${say(of(3).ret)}`);
  await pick.getByRole("combobox", { name: "Before" }).selectOption("2");
  await expect(page).toHaveURL(/a=2&b=3/);
  const all = await openRow(page, "numbers");
  await expect(all.locator("tbody tr")).toHaveCount(12);
  await expect(await openRow(page, "found")).toContainText("Test 2");
  await sane(page, errors);
  await pick.getByRole("combobox", { name: "Before" }).selectOption("3");
  await expect(page.getByText("Pick two different runs: test 3 is on both sides.")).toBeVisible();
});

test("Full chart: the company's name with where it trades, the range and the candles as named boxes, and its three ways on carry the company", async ({ page }, info) => {
  const phone = info.project.name === "phone", n = phone ? 325 : 331;
  const errors = await open(page, "/chart/IN/INFY", "INFY on NSE", sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`)), chart = page.getByTestId("price-chart");
  await expect(page.locator("main h1")).toHaveText(/Infosys/);
  await expect(page.getByRole("navigation", { name: "Breadcrumb" })).toContainText(/Infosys.*Chart/);
  await expect(page.locator(".chart-px")).toHaveText(/^₹[\d,]+\.\d\d$/, { timeout: 30_000 });
  await expect(chart).toHaveAttribute("data-at", /\d/, { timeout: 30_000 });
  await expect(chart.getByRole("combobox", { name: "Range" })).toHaveValue("1Y");
  await chart.getByRole("combobox", { name: "Range" }).selectOption("6M");
  await expect(chart.getByRole("combobox", { name: "Range" })).toHaveValue("6M");
  await chart.getByRole("button", { name: "Indicators" }).click();
  await chart.getByRole("menuitem").first().click();
  await expect(chart.getByRole("button", { name: /^Indicators/ })).toHaveText("Indicators1 on");
  if (!phone) await expect(chart.getByRole("button", { name: "Save picture" })).toBeVisible();
  await page.getByRole("button", { name: "Set alert" }).click();
  await expect(page.getByRole("dialog", { name: "Alert on INFY" })).toBeVisible();
  await page.keyboard.press("Escape");
  await sane(page, errors);
  const next = page.getByRole("navigation", { name: "More with this chart" });
  await expect(next.getByRole("link", { name: "Company page" })).toHaveAttribute("href", "/research/IN/INFY");
  await expect(next.getByRole("link", { name: "Test a rule on it" })).toHaveAttribute("href", "/new?market=IN&symbol=INFY");
  await next.getByRole("link", { name: "Practise on it" }).click();
  await expect(page.locator(".rpl-picked")).toContainText("INFY", { timeout: 30_000 });
  await expect(page.getByRole("button", { name: "Start replay" })).toBeEnabled();
});

test("Change market: a press picks and the last row uses it, a group with its limits, and your own candles", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 322 : 316, auth = { Authorization: `Bearer load-${n}` };       // Basic: up to 25 in a group here
  const rules = { name: "Dip", tf: "1d", text: "", entry: [{ l: { t: "rsi", p: 14 }, op: "lt", r: { t: "num", v: 40 } }], exit: [{ l: { t: "rsi", p: 14 }, op: "gt", r: { t: "num", v: 60 } }], entryJoin: "all",
    risk: { capital: 500000, riskPct: 1, maxAlloc: 100, sl: 4, tgt: 0, brokerage: 20, slippage: 0.05 } };
  const nb = await (await request.post(`${API}/notebooks`, { headers: auth, data: { name: "Dip buyer", strategy: rules, instrument: "CRYPTO:BTC-USD" } })).json(), now = async () => (await (await request.get(`${API}/notebooks/${nb.id}`, { headers: auth })).json());
  const errors = await open(page, `/n/${nb.id}/market`, "Pick a market, a group", sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`)), use = page.getByTestId("market-use"), boxes = page.getByTestId("market-boxes");
  await expect(use).toContainText("This notebook tests on BTC/USD");
  await expect(use.getByRole("link", { name: "Keep the old market" })).toHaveAttribute("href", `/n/${nb.id}`);
  const markets = await (await request.get(`${API}/markets`, { headers: auth })).json();
  await expect(boxes.getByRole("button")).toHaveCount(markets.length + 1);          // and the indices
  // a press on a name changes nothing until it is used
  await boxes.getByRole("button", { name: /^Crypto/ }).click();
  await page.getByRole("button", { name: "ETH/USD", exact: true }).click();
  // coins have one ready-made group: the limits stand under it, never beside a hole
  const above = (await page.getByRole("region", { name: "Test on a group" }).boundingBox())!, under = (await page.getByTestId("group-limits").boundingBox())!;
  expect(under.y).toBeGreaterThan(above.y + above.height - 1); expect(Math.abs(under.width - above.width)).toBeLessThan(2);
  await expect(use).toContainText("ETH/USD, Crypto"); await expect(use).toContainText(/Daily candles, up to \d+ years back/);
  expect((await now()).instrument.id).toBe("CRYPTO:BTC-USD");
  await sane(page, errors);
  await use.getByRole("button", { name: "Use this market" }).click();
  await expect(page).toHaveURL(new RegExp(`/n/${nb.id}$`), { timeout: 20_000 });
  expect((await now()).instrument.id).toBe("CRYPTO:ETH-USD");
  // a group of my own: two shares, one open at a time, a fifth of the money
  await page.goto(`/n/${nb.id}/market#group`);
  await boxes.getByRole("button", { name: /^Indian shares/ }).click();
  const group = page.getByRole("region", { name: "Test on a group" }), limits = page.getByTestId("group-limits");
  await group.getByRole("button", { name: "Build my own" }).click();
  for (const s of ["RELIANCE", "TCS"]) { await group.getByRole("combobox").fill(s); await page.getByRole("option", { name: new RegExp(`^${s}\\b`) }).first().click(); }
  await expect(group.getByRole("button", { name: /^Remove / })).toHaveCount(2);
  await expect(limits.getByTestId("group-money")).toContainText("Each trade gets at most 50% of the money: an equal share of the pot for 2 trades");
  await limits.getByLabel("Most open at once").fill("9");
  await expect(use.getByRole("button", { name: "Use this group" })).toBeDisabled();
  await limits.getByLabel("Most open at once").fill("1"); await limits.getByLabel("Most money in each").fill("20");
  await expect(limits.getByTestId("group-money")).toContainText("Each trade gets at most 20% of the money.");
  await use.getByRole("button", { name: "Use this group" }).click();
  await expect(page).toHaveURL(new RegExp(`/n/${nb.id}$`), { timeout: 20_000 });
  const kept = await now();
  expect([kept.group.maxOpen, kept.group.members.map((m: { symbol: string }) => m.symbol), kept.strategy.risk.maxAlloc]).toEqual([1, ["RELIANCE", "TCS"], 20]);
  // my own candles
  await page.goto(`/n/${nb.id}/market`);
  await boxes.getByRole("button", { name: /^Your own candles/ }).click();
  const rows = Array.from({ length: 60 }, (_, i) => `${new Date(Date.UTC(2026, 0, 1) + i * 86400_000).toISOString().slice(0, 10)},${100 + i},${103 + i},${98 + i},${101 + i},1000`);
  await page.getByLabel("Choose a CSV file of candles").setInputFiles({ name: "copper.csv", mimeType: "text/csv", buffer: Buffer.from(`date,open,high,low,close,volume\n${rows.join("\n")}`) });
  await expect(page.getByRole("region", { name: "Upload candles" })).toContainText("60 candles from 01/01/2026 to 01/03/2026");
  await expect(page.getByRole("region", { name: "Upload candles" })).toContainText("Your own session hours · Costs: Brokerage you set");
  await sane(page, errors);
  await use.getByRole("button", { name: "Use this market" }).click();
  await expect(page).toHaveURL(new RegExp(`/n/${nb.id}$`), { timeout: 20_000 });
  expect(errors).toEqual([]);
});

test("A menu entry's own page: a card a page, the whole of it a press, with your own count, and the space's other entries beside the trail", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 337 : 334, auth = { Authorization: `Bearer load-${n}` };
  const errors = await open(page, "/trade/g/practise", "Nothing here sends a real order", sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`)), cards = page.getByTestId("group-card");
  const me = await (await request.get(`${API}/me`, { headers: auth })).json();
  await expect(cards.getByRole("heading", { level: 2 })).toHaveText(["Paper trading", "Options builder", "Forward test", "Chart replay"]);
  await expect(cards.first()).toContainText(`${me.live_running} of ${me.live_limit} running`);
  await sane(page, errors);
  if (phone) await page.getByRole("navigation", { name: "Breadcrumb" }).getByRole("button", { name: /Practise/ }).click();
  const desk = phone ? page.getByRole("menuitem", { name: "F&O desk" }) : page.getByTestId("group-tabs").getByRole("link", { name: "F&O desk" });
  if (!phone) await expect(page.getByTestId("group-tabs").locator('[aria-current="page"]')).toHaveText("Practise");
  await desk.click();
  await expect(page).toHaveURL(/\/trade\/g\/fo-desk$/);
  await expect(cards).toHaveCount(3);
  // a press low in the card, on its sentence, opens the page as its name does
  const box = (await cards.filter({ hasText: "F&O changes" }).locator(".nav-card-line").boundingBox())!;
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await expect(page).toHaveURL(/\/trade\/fo-changes$/);
  expect(errors).toEqual([]);
});

test("A free account's plan note stands under the title and its buttons, never between them", async ({ browser }, info) => {
  test.skip(info.project.name !== "desktop", "a phone has the title, the note and the buttons one under another");
  for (const width of [1280, 1440]) for (const path of ["/trade/positioning", "/trade/fo-changes"]) {
    const ctx = await browser.newContext({ viewport: { width, height: 900 } }), page = await ctx.newPage();
    await open(page, path, "Part of this page is on the Basic plan", sessionAs("load-9", "u-load-9", "load9@example.com"));
    const at = async (sel: string) => (await page.locator(`main .calm-head > ${sel}`).boundingBox())!, head = await at(".k-page-head"), tools = await at(".calm-actions"), note = await at(".page-lock-slot");
    expect(tools.y, `${path} ${width}: the buttons start on the title's row`).toBeLessThan(head.y + 40);
    expect(tools.x + tools.width, `${path} ${width}: and end where the note does`).toBeCloseTo(note.x + note.width, 0);
    expect(note.y, `${path} ${width}: the note is under both`).toBeGreaterThan(Math.max(head.y + head.height, tools.y + tools.height) - 1);
    await ctx.close();
  }
});

test("Boxes that stand open close to their title and move, kept after a reload, on every Trade page that has them; Reset order puts them back; the menu ends the title's line", async ({ page, request }) => {
  const nb = await (await request.post(`${API}/notebooks`, { headers: as, data: { name: "Boxes that move", question: "Does it?", strategy: RSI, instrument: "IN:RELIANCE" } })).json();
  const at: [path: string, first: string, second: string][] = [["/import", "bring", "ends"], ["/trade", "rules", "dates"], ["/trade/signals", "sample", "setup"], [`/n/${nb.id}`, "rules-h", "exp-h"], [`/n/${nb.id}/market`, "group-h", "limits"]];
  for (const [path, a, b] of at) {
    if (path === at[0][0]) await open(page, path, "Bring it in"); else await page.goto(path);
    const kept = page.locator("main [data-section]"), one = (id: string) => page.locator(`main [data-section="${id}"]`);
    // a page with sessions of its own shows them where the sample stood
    const first = path === "/trade/signals" && await (async () => { await expect(one(b)).toBeVisible({ timeout: 30_000 }); return await one("sessions").count(); })() ? one("sessions") : one(a), second = one(b);
    await expect(first, path).toBeVisible({ timeout: 30_000 });
    await expect(second, path).toBeVisible();
    for (const s of await kept.all()) {
      const h = (await s.locator("h2").first().boundingBox())!, m = (await s.locator(".k-sec").first().boundingBox())!;
      expect(m.y - h.y, `${path}: the menu stands on the title's first line`).toBeLessThan(12);
    }
    const above = async () => { const [x, y] = [(await first.boundingBox())!, (await second.boundingBox())!]; return x.y < y.y || (x.y === y.y && x.x < y.x); };
    const wasAbove = await above();
    await second.getByRole("button", { name: "Close section" }).click();
    await expect(second.getByRole("button", { name: "Open section" })).toBeVisible();
    await page.reload();
    await expect(second.getByRole("button", { name: "Open section" }), `${path}: closed is kept`).toBeVisible({ timeout: 30_000 });
    await second.getByRole("button", { name: "Open section" }).click();
    const menu = (s: typeof first) => s.getByRole("button", { name: /^(Move section|Section menu)$/ }).first();
    await menu(wasAbove ? second : first).click();
    await page.getByRole("menuitem", { name: "Move up" }).click();
    await expect.poll(above, { message: `${path}: it moved` }).toBe(!wasAbove);
    await page.reload();
    await expect(second).toBeVisible({ timeout: 30_000 });
    await expect.poll(above, { message: `${path}: the order is kept` }).toBe(!wasAbove);
    await menu(first).click();
    await page.getByRole("menuitem", { name: "Reset order" }).click();
    await expect.poll(above, { message: `${path}: put back` }).toBe(wasAbove);
  }
});
