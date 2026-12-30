import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { openRow } from "./calm-kit";

// Release 226, notebooks and options: the trader's review of 24 Dec 2026, as drawn. An old verdict's buttons act on its own rules and market, a
// verdict lists its rules, a number box takes the focus and says its range, a test runs between two dates, the builder says same-day only.
// With E2E_SHOTS=<folder> it also saves pictures.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const SHOTS = process.env.E2E_SHOTS;
const pro = { Authorization: "Bearer pro-token" };
const session = { access_token: "pro-token", token_type: "bearer", expires_in: 86400, expires_at: 4102444800, refresh_token: "r",
  user: { id: "u-pro", aud: "authenticated", email: "pro@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };
const RSI = (v: number) => ({ l: { t: "rsi", p: 14 }, op: "lt", r: { t: "num", v } });
const NAME = (v: number, on: string) => `RSI 14 below ${v} · ${on}`;
const strategy = (v: number, on: string) => ({ name: NAME(v, on), tf: "1d", text: "Buy Bitcoin when RSI 14 is below 40, sell above 55", entry: [RSI(v)],
  exit: [{ l: { t: "rsi", p: 14 }, op: "xa", r: { t: "num", v: 55 } }], risk: { capital: 10000, sl: 2, tgt: 0, brokerage: 0, slippage: 0.05 } });

async function open(page: Page, path: string, signed = true) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => {
    if (s) localStorage.setItem("sb-demo-auth-token", JSON.stringify(s));
    localStorage.setItem("stratlab.tour.v1", "1");
    localStorage.setItem("stratlab.onboarding.v1", "done");
  }, signed ? session : null);
  await page.goto(path);
  return errors;
}
const snap = async (page: Page, info: { project: { name: string } }, name: string) => { if (SHOTS) { await page.waitForTimeout(400); await page.screenshot({ path: `${SHOTS}/${info.project.name}-${name}.png`, fullPage: true }); } };
const saved = async (request: APIRequestContext, id: string) => (await request.get(`${API}/notebooks/${id}`, { headers: pro })).json();

/** v1: RSI 40 on Bitcoin. The notebook then moves on to RSI 45 on Ether, tested as v2. */
async function movedOn(request: APIRequestContext) {
  const nb = await (await request.post(`${API}/notebooks`, { headers: pro, data: { name: NAME(40, "BTC/USD"), strategy: strategy(40, "BTC/USD"), instrument: "CRYPTO:BTC-USD" } })).json();
  expect((await request.post(`${API}/notebooks/${nb.id}/experiments`, { headers: pro, data: { days: 1825 } })).ok()).toBeTruthy();
  await request.put(`${API}/notebooks/${nb.id}`, { headers: pro, data: { name: NAME(45, "ETH/USD"), strategy: strategy(45, "ETH/USD"), instrument: "CRYPTO:ETH-USD" } });
  expect((await request.post(`${API}/notebooks/${nb.id}/experiments`, { headers: pro, data: { days: 730 } })).ok()).toBeTruthy();
  return nb.id as string;
}

test("4, 5, 8, 12 and 18: an old verdict shows its own rules, and its buttons bring them back first", async ({ page, request }, info) => {
  test.setTimeout(120_000);
  const id = await movedOn(request);
  const errors = await open(page, `/n/${id}/e/1`);
  await expect(page.getByTestId("run-picture")).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".calm-head .k-lede")).toContainText(NAME(40, "BTC/USD"));             // the name it ran under (web249: under the verdict, which is the title)
  const rules = await openRow(page, "rules");             // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: a box that opens)
  await expect(rules).toContainText("RSI 14 is below 40");
  await expect(rules).toContainText("BTC/USD, daily candles");
  await expect(page.getByTestId("old-run-note")).toContainText("These buttons use v1's own rules on BTC/USD");
  await openRow(page, "checks");
  await expect(page.getByTestId("unseen-basis")).toContainText("as a share of the starting $10,000");
  await expect(page.getByTestId("unseen-account")).toContainText("the account itself went from $");
  await expect((await openRow(page, "numbers")).getByRole("row").filter({ hasText: "Buy and hold's worst fall" })).toContainText("−");
  await snap(page, info, "verdict-old");

  // use them again: the notebook has v1's rules, market and name, and what it held can be put back
  await (await openRow(page, "rules")).getByRole("button", { name: "Use these rules again" }).click();      // its box shut when the numbers' opened: one is open at a time
  await expect(page.getByTestId("brought-back")).toContainText("v1's rules and market again (BTC/USD)", { timeout: 20_000 });
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the name is in the box "Name and question")
  await expect((await openRow(page, "about")).getByRole("textbox", { name: "Notebook name" })).toHaveValue(NAME(40, "BTC/USD"));
  await snap(page, info, "brought-back");
  let nb = await saved(request, id);
  expect([nb.strategy.entry[0].r.v, nb.instrument.id, nb.name]).toEqual([40, "CRYPTO:BTC-USD", NAME(40, "BTC/USD")]);
  await page.getByRole("button", { name: "Put back what was here" }).click();
  await expect(page.getByTestId("brought-back")).toHaveCount(0);
  await expect.poll(async () => { nb = await saved(request, id); return [nb.strategy.entry[0].r.v, nb.instrument.id, nb.name]; }, { timeout: 10_000 }).toEqual([45, "CRYPTO:ETH-USD", NAME(45, "ETH/USD")]);
  // a reload doesn't bring v1 back again
  await page.reload();
  await expect((await openRow(page, "about")).getByRole("textbox", { name: "Notebook name" })).toHaveValue(NAME(45, "ETH/USD"), { timeout: 20_000 });
  await expect(page.getByTestId("brought-back")).toHaveCount(0);

  // a button on v1 acts on v1's rules and market, not on what the notebook holds now
  await page.goto(`/n/${id}/e/1`);
  await page.getByRole("toolbar", { name: "Next step" }).getByRole("button", { name: "Try another market" }).click();
  await expect(page).toHaveURL(new RegExp(`/n/${id}/market$`), { timeout: 20_000 });
  nb = await saved(request, id);
  expect([nb.strategy.entry[0].r.v, nb.instrument.id]).toEqual([40, "CRYPTO:BTC-USD"]);
  // now v1 is what the notebook holds: its page says so and offers to change them
  await page.goto(`/n/${id}/e/1`);
  await expect(page.getByText("The notebook still holds these rules.")).toBeVisible({ timeout: 20_000 });
  await expect(page.getByRole("button", { name: "Change the rules" })).toBeVisible();
  await expect(page.getByTestId("old-run-note")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("13: a number box has the focus, says its range, and Enter closes it only on a number it took", async ({ page, request }, info) => {
  const nb = await (await request.post(`${API}/notebooks`, { headers: pro, data: { name: "Boxes", strategy: strategy(40, "BTC/USD"), instrument: "CRYPTO:BTC-USD" } })).json();
  const errors = await open(page, `/n/${nb.id}`);
  const chip = page.getByRole("button", { name: /^Risk per trade \(% of your capital\)/ });
  await chip.click({ timeout: 30_000 });
  await page.keyboard.type("500");
  const box = page.getByRole("spinbutton", { name: /^Risk per trade/ });
  await expect(box).toBeFocused();
  await expect(box).toHaveValue("500");                                                       // the old 1 was picked out, so typing replaced it
  await expect(page.locator(".k-popover")).toContainText("Enter 0.1 to 100. Until then it stays 1%.");
  await snap(page, info, "risk-range");
  await page.keyboard.press("Enter");
  await expect(box).toBeVisible();
  await box.fill("2");
  await page.keyboard.press("Enter");
  await expect(box).toHaveCount(0);
  await expect(chip).toHaveText("2%");
  // the settings form's boxes too: 700 is said and leaves nothing of itself behind
  await page.getByText("More settings", { exact: true }).click();
  const max = page.getByRole("spinbutton", { name: "Max capital per trade (%)" });
  await max.fill("");
  await max.pressSequentially("700");
  await expect(page.getByText("Enter 1 to 100. Until then it stays 100.")).toBeVisible();
  await expect(max).toHaveValue("700");
  await max.blur();
  await expect(max).toHaveValue("100");
  // a capital past what is kept is refused here, not "Not saved" later
  await page.getByRole("button", { name: /^Capital:/ }).click();
  await page.keyboard.type("99999999999999");
  await expect(page.locator(".k-popover")).toContainText("Enter 1 to 10,00,00,00,000.");
  await page.keyboard.press("Escape");
  await expect.poll(async () => (await saved(request, nb.id)).strategy.risk.riskPct, { timeout: 10_000 }).toBe(2);
  expect((await saved(request, nb.id)).strategy.risk.capital).toBe(10000);
  expect(errors).toEqual([]);
});

test("16 and 21: 1.5 years is 18 months, and a test runs between two dates", async ({ page, request }, info) => {
  test.setTimeout(120_000);
  const nb = await (await request.post(`${API}/notebooks`, { headers: pro, data: { name: "Dates", strategy: strategy(40, "BTC/USD"), instrument: "CRYPTO:BTC-USD" } })).json();
  const errors = await open(page, `/n/${nb.id}`);
  const row = page.locator('[data-section="exp-h"]')          /* (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the card is "Test it again", its button "Run test 1") */;
  await row.getByRole("button", { name: "+ Custom" }).click({ timeout: 30_000 });
  await row.getByRole("textbox", { name: "How many" }).fill("1.5y");
  await row.getByRole("button", { name: "Use this" }).click();
  await expect(row.getByRole("button", { name: "18 months", exact: true })).toHaveAttribute("aria-pressed", "true");
  await row.getByRole("button", { name: "+ Custom" }).click();
  await row.getByRole("combobox", { name: "Unit" }).selectOption("dates");
  await row.getByRole("textbox", { name: "From" }).fill("1 Mar 2024");
  await row.getByRole("textbox", { name: "To" }).fill("1 Feb 2024");
  await row.getByRole("button", { name: "Use this" }).click();
  await expect(row).toContainText("The end date is before the start date.");
  await row.getByRole("textbox", { name: "To" }).fill("30 Nov 2024");
  await snap(page, info, "dates-form");
  await row.getByRole("button", { name: "Use this" }).click();
  await expect(row.getByRole("button", { name: "1 Mar 2024 to 30 Nov 2024", exact: true })).toHaveAttribute("aria-pressed", "true");
  await row.getByRole("button", { name: "Run test 1" }).click();
  await expect(page).toHaveURL(new RegExp(`/n/${nb.id}/e/1$`), { timeout: 60_000 });
  await expect(page.locator(".k-page")).toContainText("1 Mar 2024 to 30 Nov 2024");
  const e = (await saved(request, nb.id)).experiments[0];
  expect([e.range.from.slice(0, 10), e.range.to.slice(0, 10)]).toEqual(["2024-03-01", "2024-11-30"]);
  await snap(page, info, "dates-verdict");
  expect(errors).toEqual([]);
});

test("6, 14 and 19: the builder says same-day only and reads 0 as no stop; the backtest says it drops the times", async ({ page }, info) => {
  const errors = await open(page, "/options");
  await expect(page.getByTestId("opt-same-day")).toContainText("Same-day only", { timeout: 30_000 });
  await expect(page.getByTestId("opt-words")).toContainText("stopping out if the loss reaches 30% of the premium");
  await openRow(page, "opt-when");          // (Release 241, the calm layout: a part)
  await page.getByRole("spinbutton", { name: "Stop value" }).fill("0");
  await expect(page.getByTestId("opt-words")).not.toContainText("stopping out");
  await expect(page.getByTestId("stop-off")).toContainText("0 is no stop");
  await snap(page, info, "options-zero");
  await page.getByRole("spinbutton", { name: "Stop value" }).fill("25");
  await page.getByTestId("opt-backtest-link").click();
  await expect(page.getByTestId("options-bt-times")).toContainText("Your 09:30 to 15:15 times aren't used", { timeout: 20_000 });
  await expect(page.locator(".k-page, [data-testid=options-backtest]").first()).toContainText("a stop at a loss of 25% of the premium and no target");
  await snap(page, info, "options-backtest");
  expect(errors).toEqual([]);
});

test("9: with the AI away, rules built by hand keep the stock and say the words couldn't be read", async ({ page }, info) => {
  await page.route("**/ai/strategy", (r) => r.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ detail: { code: "ai_busy", message: "busy" } }) }));
  const errors = await open(page, "/new");
  await page.getByRole("textbox", { name: "Describe your trading idea" }).fill("Buy INFY when supertrend turns up, sell when supertrend turns down");
  await page.getByRole("button", { name: "Build my notebook" }).click();
  await expect(page.getByTestId("converter-read")).toContainText("Price crosses above Supertrend 10,3", { timeout: 20_000 });
  await snap(page, info, "supertrend-read");
  await page.getByRole("button", { name: "Build the rules by hand" }).click();
  await expect(page).toHaveURL(/\/n\//, { timeout: 20_000 });
  const read = page.getByTestId("read-as");
  await expect(read).toContainText("When to buy or sell: yours to write under The rules", { timeout: 20_000 });      // the words were read; the person chose to write them
  await expect(read).not.toContainText("your words name none");
  await expect(read).not.toContainText("your words give no rule");
  await expect(page.getByTestId("nb-market")).toContainText("INFY");          // (changed on purpose, 30 Dec, the overhaul: what it is tested on is the line under the name)
  await snap(page, info, "by-hand");
  expect(errors).toEqual([]);
});
