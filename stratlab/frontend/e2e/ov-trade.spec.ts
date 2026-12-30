import { expect, test } from "@playwright/test";
import { API, open, sane } from "./pages-kit";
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
  const n = Number((await page.locator('[data-row="explore"]').innerText()).match(/(\d+) other tools/)![1]);
  await openRow(page, "explore");
  await expect(main.locator(".k-more-link")).toHaveCount(n);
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
  await expect((await openRow(page, "about")).getByLabel("Notebook name")).toHaveValue(`Dips ${info.project.name}`);
  await expect((await openRow(page, "sip")).getByRole("link", { name: "Test as a SIP" })).toHaveAttribute("href", /\/money\/sip-test\?symbol=RELIANCE/);
  await sane(page, errors);
});
