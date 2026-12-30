import { expect, test, type Page } from "@playwright/test";
import { openRow, typeCustom } from "./calm-kit";

// feat118: "Backtest this screen" on the Screener's Formula view: a formula screen run as a rebalanced equal-weight basket on made-up prices
// (tests/fake_screen_bt.py), after costs, with the plan's limits. Users load-71/74 are Pro, load-72/75 Free (load-N is Free, Basic or Pro by N % 3).
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const base = { token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r" };

async function signIn(page: Page, n: number) {
  await page.request.put(`${API}/me/prefs`, { headers: { Authorization: `Bearer load-${n}` }, data: { level: "some", focus: "both" } });
  const session = { ...base, access_token: `load-${n}`, user: { id: `u-load-${n}`, aud: "authenticated", email: `load${n}@example.com`, role: "authenticated", app_metadata: {}, user_metadata: {} } };
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
}
const who = (plan: "free" | "pro", phone: boolean) => (plan === "pro" ? 71 : 72) + (phone ? 3 : 0);

// (changed on purpose, Release 241 picture 73: the backtest is the Screener's third view, with the settings in drop-downs, the test drawn and its tables closed under it)
async function openBacktest(page: Page, formula: string) {
  await page.goto("/research/screens?view=formula");
  const box = page.getByRole("textbox", { name: "Formula", exact: true });
  await box.fill(formula);
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.getByText(formula).first()).toBeVisible();      // the answer for this formula, not the starting one's
  await page.getByRole("radio", { name: "Backtest" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "What this screen would have done" })).toBeVisible();
  await expect(page.getByTestId("screen-backtest")).toBeVisible();
  await expect(page.getByTestId("bt-formula")).toHaveText(formula);
}

test("Pro backtests a price screen quarterly: verdict, chart, numbers, costs, tax, checks and expandable holdings", async ({ page }, info) => {
  await signIn(page, who("pro", info.project.name === "phone"));
  await openBacktest(page, "Close > SMA(100) AND RSI(14) < 75");
  await expect(page.getByTestId("screen-bt-left")).toContainText("no daily limit");
  await page.getByTestId("bt-every").selectOption({ label: "Quarterly" });
  await page.getByRole("button", { name: "Run the backtest" }).click();
  const res = page.getByTestId("screen-bt-result");
  await expect(res).toBeVisible({ timeout: 90_000 });
  await expect(page.getByTestId("screen-bt-verdict")).toBeVisible();
  await expect(res.getByText("Past results of a rule, after costs; not a recommendation.").first()).toBeVisible();
  await expect(res.getByText("A year, after costs", { exact: true })).toBeVisible();
  await expect(res.getByText("In your pocket")).toBeVisible();
  for (const c of ["Unseen data", "Nearby settings", "Excess over the benchmark", "What it held, rebalance by rebalance", "Year by year", "What you'd keep"]) await expect(res.getByRole("heading", { name: c })).toBeVisible();
  await expect(res.getByText(/price index returns, with no dividends added/)).toBeVisible();
  await expect(page.getByTestId("held-grid").getByRole("img")).toHaveAccessibleName(/companies over \d+ rebalances\. Held longest: Fake Company/);
  // the figures behind it are parts under the picture; each opens to its table
  await openRow(page, "numbers");
  const every = page.getByRole("table", { name: "Every figure" });
  for (const k of ["CAGR after costs", "Worst fall", "Volatility, a year", "Turnover, a year", "Held on average"]) await expect(every.getByRole("rowheader", { name: k, exact: true })).toBeVisible();
  await openRow(page, "keep");
  await expect(page.getByRole("rowheader", { name: "Tax estimate" })).toBeVisible();
  await openRow(page, "nearby");
  await expect(page.getByRole("table", { name: /nearby settings/ })).toContainText("(yours)");
  // the holdings: a header sorts, a row opens to its names, and every name is there in full
  await openRow(page, "changes");
  const table = page.getByRole("table", { name: "Holdings at each rebalance" });
  if (info.project.name !== "phone") await table.getByRole("button", { name: "Sort Held", exact: true }).click();
  await table.getByRole("button", { name: /Names/ }).first().click();
  await expect(page.getByTestId("screen-bt-names").first()).toBeVisible();
  await openRow(page, "made");
  await expect(page.getByTestId("screen-bt-caveats")).toContainText("delisted since are not in the list at all");
  expect(await page.locator("main").innerText()).not.toMatch(/\b(buy|best stocks|you will get)\b/i);
});

test("any dates, gap, number and cost can be typed; Run again is strong only when a setting changed, and each Reset is its own", async ({ page }, info) => {
  await signIn(page, who("pro", info.project.name === "phone") + 6);
  await openBacktest(page, "Close > SMA(100)");
  await typeCustom(page, "bt-every", "45");
  await typeCustom(page, "bt-hold", "7");
  await typeCustom(page, "bt-period", "10 Mar 2021", "18 Aug 2023");
  await page.getByRole("button", { name: /^More settings/ }).click();
  await typeCustom(page, "bt-slip", "0.35");
  await expect(page.getByTestId("filter-chips")).toContainText("Slippage 0.35%");
  const run = page.getByTestId("bt-run"), sent = page.waitForRequest((r) => r.method() === "POST" && r.url().endsWith("/research/formula/backtest"));
  await run.click();
  expect((await sent).postDataJSON()).toMatchObject({ every: "days", gap: 45, cap: 7, from_day: "2021-03-10", to_day: "2023-08-18", slip: 0.35 });
  const res = page.getByTestId("screen-bt-result");
  await expect(res).toBeVisible({ timeout: 90_000 });
  await expect(res).toContainText("Up to 7 companies, equal amounts, picked again every 45 days from 10 Mar 2021 to 18 Aug 2023.");
  // nothing new to run: a quiet button; a setting changed: the strong one, and the page says what the figures are for
  await expect(run).toHaveText("Run again"); await expect(run).toHaveClass(/quiet/);
  await page.getByTestId("bt-hold").selectOption("10");
  await expect(run).not.toHaveClass(/quiet/);
  await expect(page.getByText("A setting has changed since the last run.")).toBeVisible();
  // Run again and Reset: one height, one line, side by side after the last setting
  const reset = page.getByRole("button", { name: "Reset", exact: true }), a = (await run.boundingBox())!, b = (await reset.boundingBox())!, more = (await page.getByRole("button", { name: /^More settings/ }).boundingBox())!;
  expect(Math.abs(a.y + a.height / 2 - (b.y + b.height / 2))).toBeLessThan(2);
  expect(b.x - (a.x + a.width)).toBeLessThan(16);
  if (info.project.name !== "phone") { expect(Math.abs(more.y - a.y)).toBeLessThan(2); expect(Math.abs(more.height - a.height)).toBeLessThan(2); expect(a.x - (more.x + more.width)).toBeLessThan(16); }
  // the table's own filter and Reset leave the settings alone
  await openRow(page, "changes");
  await page.getByTestId("bt-has").fill("nobody");
  await expect(page.getByText("No rebalance held a company named “nobody”.")).toBeVisible();
  await page.getByRole("button", { name: "Reset table" }).click();
  await expect(page.getByTestId("bt-has")).toHaveValue("");
  await expect(page.getByTestId("bt-every")).toHaveValue("c:45");
  // the settings are in the address: a link opens the same test's settings
  await expect(page).toHaveURL(/every=c(%3A|:)45/);
  await reset.click();
  await expect(page.getByTestId("bt-every")).toHaveValue("month");
  await expect(reset).toHaveCount(0);
  // a day outside what is held is answered, never changed
  await typeCustom(page, "bt-period", "1 Jan 1999", "1 Jan 2003");
  await expect(page.getByRole("alert").filter({ hasText: /^Pick a day from/ })).toBeVisible();
});

test("Backtest on the filters takes them along as a formula, and the formula comes back when it is changed", async ({ page }, info) => {
  await signIn(page, who("pro", info.project.name === "phone") + 12);
  await page.goto("/research/screens?region=IN&roce_min=15");
  await expect(page.getByRole("heading", { level: 2, name: /companies match$/ })).toBeVisible();      // (the count is the results card's title, 30 Dec 2026, picture 58: the page's is "Screener")
  await page.getByRole("radio", { name: "Backtest" }).click();
  await expect(page.getByTestId("bt-formula")).toContainText("ROCE");
  await page.getByRole("link", { name: "Change the formula" }).click();
  await expect(page.getByRole("textbox", { name: "Formula", exact: true })).toHaveValue(/ROCE/);
});

// (changed on purpose, val154: ROCE, ROE, P/E, P/B, debt to equity and market cap are kept as of each day now; dividend yield is not)
test("a screen using dividend yield is refused plainly, not tested on today's value", async ({ page }, info) => {
  await signIn(page, who("pro", info.project.name === "phone"));
  await openBacktest(page, "Dividend yield > 2 AND Close > SMA(200)");
  await expect(page.getByTestId("screen-bt-refused")).toContainText("looking ahead");
  await expect(page.getByRole("button", { name: "Run the backtest" })).toHaveCount(0);
});

test("Free gets one screen backtest a day, monthly only, and the server refuses quarterly and longer periods", async ({ page }, info) => {
  const n = who("free", info.project.name === "phone");
  await signIn(page, n);
  const f = info.project.name === "phone" ? "Close > SMA(150)" : "Close > SMA(100)";      // an answer kept for the same screen costs nothing, so each project has its own
  await openBacktest(page, f);
  await expect(page.getByTestId("screen-bt-left")).toContainText("1 of 1 screen backtest left today (Free plan)");
  const quarterly = await page.request.post(`${API}/research/formula/backtest`, { headers: { Authorization: `Bearer load-${n}` }, data: { region: "IN", formula: f, every: "quarter" } });
  expect(quarterly.status()).toBe(402);
  const long = await page.request.post(`${API}/research/formula/backtest`, { headers: { Authorization: `Bearer load-${n}` }, data: { region: "IN", formula: f, years: 8 } });
  expect(long.status()).toBe(402);
  await page.getByRole("button", { name: "Run the backtest" }).click();
  await expect(page.getByTestId("screen-bt-result")).toBeVisible({ timeout: 90_000 });
  await expect(page.getByTestId("screen-bt-left")).toContainText("0 of 1 screen backtest left today (Free plan)");
  await expect(page.getByRole("button", { name: "Run again" })).toBeDisabled();
  await expect(page.getByText(/You've used all 1 screen backtest today on the Free plan/)).toBeVisible();
});
