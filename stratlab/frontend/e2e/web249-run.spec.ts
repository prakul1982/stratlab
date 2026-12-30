import { readFileSync } from "node:fs";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { openAll, openRow, typeCustom } from "./calm-kit";

// A backtest's result as a picture (owner's pages, web249: 64): the rule's line against holding with a mark where each trade closed, the figures, the four checks side by side and what is
// kept, then every trade, the rules and the numbers. Another candle size or period opens the notebook's run that has it, or tests the same rules again after a yes.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765", admin = { Authorization: "Bearer admin-token" };
const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };
const rsi = (capital: number) => ({ name: "Dips", tf: "1d", entry: [{ l: { t: "rsi", p: 14 }, op: "lt", r: { t: "num", v: 40 } }], exit: [{ l: { t: "rsi", p: 14 }, op: "gt", r: { t: "num", v: 55 } }], risk: { capital, sl: 5, tgt: 0, brokerage: 20, slippage: 0.05 } });

async function made(request: APIRequestContext, name: string, instrument: string, days: number[], strategy: object = rsi(100000)) {
  const nb = await (await request.post(`${API}/notebooks`, { headers: admin, data: { name, strategy, instrument } })).json();
  for (const d of days) { const r = await request.post(`${API}/notebooks/${nb.id}/experiments`, { headers: admin, data: { days: d } }); expect(r.ok(), await r.text()).toBeTruthy(); }
  return nb.id as string;
}
const runs = async (request: APIRequestContext, id: string) => (await (await request.get(`${API}/notebooks/${id}`, { headers: admin })).json()).experiments;
async function open(page: Page, path: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => (["127.0.0.1", "localhost"].includes(new URL(r.request().url()).hostname) ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" })));
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  await page.getByText("What brings you here?").waitFor({ timeout: 3000 }).then(() => page.getByRole("button", { name: /All of it/ }).first().click()).catch(() => undefined);
  await expect(page.getByTestId("run-picture")).toBeVisible({ timeout: 30_000 });
  return errors;
}
async function sane(page: Page, errors: string[]) {
  expect(errors).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), "the page scrolls sideways").toBeLessThanOrEqual(1);
  expect(await page.locator("main").innerText()).not.toMatch(/\bNaN\b|\bundefined\b|\[object Object\]/);
}

for (const [where, instrument, money] of [["India", "IN:RELIANCE", "₹"], ["US", "US:AAPL", "$"]] as const) {
  test(`${where}: the verdict is the title, the picture has every trade's mark, the figures, four checks and what is kept`, async ({ page, request }, info) => {
    const id = await made(request, `Run ${where} ${info.project.name}`, instrument, [1825]), [e] = await runs(request, id), errors = await open(page, `/n/${id}/e/1`), pic = page.getByTestId("run-picture");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(/buy and hold|costs|trades/i);
    const closed = e.trades.filter((t: { exit_t: string | null }) => t.exit_t);
    await expect(pic.locator(".viz-ldots > *")).toHaveCount(closed.length);
    await expect(pic.getByRole("list", { name: "Figures of this run" }).getByRole("listitem")).toHaveCount(6);
    await expect(page.getByTestId("four-checks").locator("> li")).toHaveCount(4);
    await expect(page.getByTestId("keep-steps")).toContainText("Before costs");
    await expect(page.getByTestId("keep-steps")).toContainText(money);
    await expect(page.getByTestId("cost-bars").getByRole("listitem")).toHaveCount(e.costs.items.filter((x: { amount: number }) => x.amount > 0).length);
    // the marks, the scale, the fall and what it is held against
    await page.getByTestId("run-marks").selectOption("lost");
    await expect(pic.locator(".viz-ldots > *")).toHaveCount(closed.filter((t: { pnl: number }) => t.pnl < 0).length);
    await page.getByTestId("run-marks").selectOption("off");
    await expect(pic.locator(".viz-ldots > *")).toHaveCount(0);
    await page.getByTestId("run-scale").selectOption("pct");
    await expect(page.getByTestId("run-lines")).toContainText("%");
    await page.getByTestId("run-show").selectOption("fall");
    await page.getByTestId("run-vs").selectOption("none");
    await expect(page.getByTestId("run-lines")).not.toContainText("Buy and hold");
    await page.getByTestId("run-costs").selectOption("out");
    await expect(page).toHaveURL(/cost=out/);
    await sane(page, errors);
  });
}

test("every trade has its part and its costs, the list can be cut, and each older section is a tab", async ({ page, request }, info) => {
  const id = await made(request, `Run parts ${info.project.name}`, "IN:RELIANCE", [1825]), [e] = await runs(request, id), errors = await open(page, `/n/${id}/e/1`), t = page.getByTestId("run-trades");
  const lost = e.trades.filter((x: { pnl: number; exit_t: string | null }) => x.pnl < 0 && x.exit_t).length;
  if (info.project.name === "phone") await t.getByRole("radio", { name: "Every detail" }).click();
  else for (const h of ["Opened", "Closed", "Qty", "In", "Out", "Why it closed", "Part", "Costs", "P&L", "Return"]) await expect(t.getByRole("columnheader", { name: h, exact: true })).toHaveCount(1);
  await expect(t).toContainText("Unseen"); await expect(t).toContainText("Built on");
  await page.getByTestId("run-list").selectOption("lost");
  await expect(t.locator("tbody tr")).toHaveCount(lost);
  await openAll(page);
  await expect(page.getByTestId("run-trades")).toBeVisible();          // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: it stands open over the boxes)
  for (const id of ["how", "rules", "numbers", "chart", "account", "checks", "keep", "forward", "similar"]) await expect(page.getByTestId("behind").locator(`[id="${id}"]`), id).toHaveAttribute("data-open", "");
  await sane(page, errors);
});

test("the report is a file with the verdict, the figures, the checks, the rules and the money", async ({ page, request }, info) => {
  const id = await made(request, `Run report ${info.project.name}`, "IN:RELIANCE", [1825]), errors = await open(page, `/n/${id}/e/1`);
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("toolbar", { name: "Next step" }).getByRole("button", { name: /Report/ }).click()]);
  expect(file.suggestedFilename()).toMatch(/v1-report.*\.csv$/);
  const text = readFileSync((await file.path())!, "utf8");
  for (const part of ["Verdict", "Figures", "Checks", "Rules", "Money"]) expect(text, part).toMatch(new RegExp(`^"?${part}"?,`, "m"));
  await sane(page, errors);
});

test("another version, and another period: a run that has it opens; one that no run has is tested after a yes", async ({ page, request }, info) => {
  test.setTimeout(90_000);
  const id = await made(request, `Run again ${info.project.name}`, "IN:RELIANCE", [1825, 1095]), errors = await open(page, `/n/${id}/e/1`);
  await page.getByTestId("run-period").selectOption("1095");
  await expect(page).toHaveURL(new RegExp(`/n/${id}/e/2$`));
  await page.getByTestId("run-version").selectOption("1");
  await expect(page).toHaveURL(new RegExp(`/n/${id}/e/1$`));
  await page.getByTestId("run-period").selectOption("730");
  const ask = page.getByRole("dialog", { name: "Test it again?" }).or(page.getByRole("alertdialog", { name: "Test it again?" }));
  await expect(ask).toContainText("counts as one experiment");
  await ask.getByRole("button", { name: "Cancel" }).click();
  expect(await runs(request, id)).toHaveLength(2);
  await page.getByTestId("run-period").selectOption("730");
  await ask.getByRole("button", { name: "Run the test" }).click();
  await expect(page).toHaveURL(new RegExp(`/n/${id}/e/3$`), { timeout: 40_000 });
  // two typed dates
  await typeCustom(page, "run-period", "1 Jan 2025", "30 Jun 2026");
  await expect(ask).toContainText("1 Jan 2025 to 30 Jun 2026");
  await ask.getByRole("button", { name: "Run the test" }).click();
  await expect(page).toHaveURL(new RegExp(`/n/${id}/e/4$`), { timeout: 40_000 });
  await openRow(page, "rules");
  await sane(page, errors);
});
