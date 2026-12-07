import { expect, test, type Page } from "@playwright/test";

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

async function openBacktest(page: Page, formula: string) {
  await page.goto("/research/screens?view=formula");
  const box = page.getByRole("textbox", { name: "Formula", exact: true });
  await box.fill(formula);
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.getByText(formula).first()).toBeVisible();      // the answer for this formula, not the starting one's
  await page.getByTestId("screen-bt-open").click();
  await expect(page.getByTestId("screen-backtest")).toBeVisible();
}

test("Pro backtests a price screen quarterly: verdict, chart, numbers, costs, tax, checks and expandable holdings", async ({ page }, info) => {
  await signIn(page, who("pro", info.project.name === "phone"));
  await openBacktest(page, "Close > SMA(100) AND RSI(14) < 75");
  await expect(page.getByTestId("screen-bt-left")).toContainText("no daily limit");
  await page.getByRole("radio", { name: "Quarterly" }).click();
  await page.getByRole("button", { name: "Run the backtest" }).click();
  const res = page.getByTestId("screen-bt-result");
  await expect(res).toBeVisible({ timeout: 90_000 });
  await expect(page.getByTestId("screen-bt-verdict")).toBeVisible();
  await expect(res.getByText("Past results of a rule, after costs; not a recommendation.").first()).toBeVisible();
  await expect(res.getByText("CAGR after costs", { exact: true })).toBeVisible();
  await expect(res.getByText("Turnover", { exact: true })).toBeVisible();
  await expect(res.getByRole("rowheader", { name: "Tax estimate" })).toBeVisible();
  await expect(res.getByText("In your pocket")).toBeVisible();
  await expect(res.getByRole("heading", { name: "Unseen data" })).toBeVisible();
  await expect(res.getByRole("heading", { name: "Nearby settings" })).toBeVisible();
  await expect(res.getByRole("heading", { name: "Excess over the benchmark" })).toBeVisible();
  await expect(res.getByText(/price index returns, with no dividends added/)).toBeVisible();
  // the holdings: a header sorts, a row opens to its names
  const table = res.getByRole("table", { name: "Holdings at each rebalance" });
  if (info.project.name !== "phone") await table.getByRole("button", { name: /Held/ }).click();      // a phone stacks the rows as cards
  await table.getByRole("button", { name: /Names/ }).first().click();
  await expect(page.getByTestId("screen-bt-names").first()).toBeVisible();
  await page.getByTestId("screen-bt-caveats").scrollIntoViewIfNeeded();
  await expect(page.getByTestId("screen-bt-caveats")).toContainText("delisted since are not in the list at all");
  expect(await res.innerText()).not.toMatch(/\b(buy|best stocks|you will get)\b/i);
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
  await expect(page.getByRole("button", { name: "Run the backtest" })).toBeDisabled();
  await expect(page.getByText(/You've used all 1 screen backtest today on the Free plan/)).toBeVisible();
});
