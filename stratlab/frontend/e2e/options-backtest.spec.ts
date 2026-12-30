import { expect, test, type Page } from "@playwright/test";
import { openRow, typeCustom } from "./calm-kit";

// feat109: options backtests on end-of-day prices. Pro runs a fixture backtest from the builder's structure and sees the
// verdict, the four checks, the cycle table and the end-of-day line; Free sees the lock and the one sample result.
const session = (token: string, id: string, email: string) => ({ access_token: token, token_type: "bearer", expires_in: 86400,
  expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r", user: { id, aud: "authenticated", email, role: "authenticated", app_metadata: {}, user_metadata: {} } });

async function open(page: Page, who: ReturnType<typeof session>, path: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, who);
  await page.goto(path);
  const ask = page.getByText("What brings you here?");
  await ask.waitFor({ timeout: 3000 }).then(() => page.getByRole("button", { name: /All of it/ }).first().click()).catch(() => undefined);
  return errors;
}

test("Pro: the builder's structure backtests on end-of-day prices and shows the verdict", async ({ page }, info) => {
  const errors = await open(page, session("pro-token", "u-pro", "pro@example.com"), "/options");
  await page.getByTestId("opt-backtest-link").click();
  await expect(page).toHaveURL(/\/options\/backtest$/);
  await expect(page.getByTestId("options-bt-legs")).toBeVisible({ timeout: 30_000 });
  // (updated on purpose, web249: the settings are the page's drop-downs; the two days are typed under Period's Custom…)
  await typeCustom(page, "obt-period", "2026-08-03", "2026-10-27");
  await page.getByTestId("options-bt-run").click();
  await expect(page.getByTestId("options-bt-result")).toBeVisible({ timeout: 120_000 });
  await expect(page.getByTestId("options-bt-verdict")).not.toBeEmpty();
  await expect(page.getByText("End-of-day prices: entries and exits fill at the day's close. Not intraday.").first()).toBeVisible();
  await expect(page.getByTestId("four-checks").locator(":scope > li")).toHaveCount(4);
  // the cycle table sorts from its header (a phone lays rows out as cards with their own sort control)
  if (info.project.name === "desktop") {
  const table = page.getByRole("table", { name: "Each expiry cycle" });
  await table.getByRole("button", { name: /After costs/ }).click();
  await expect(table.getByRole("columnheader", { name: /After costs/ })).toHaveAttribute("aria-sort", /ascending|descending/);
  }
  await expect(page.getByTestId("options-bt-lock")).toHaveCount(0);
  expect(errors).toEqual([]);
  const text = await page.locator("main").innerText();
  expect(text).not.toMatch(/\bNaN\b|\bundefined\b|\[object Object\]/);
  expect(text).not.toMatch(/\b(you should|buy now|sell now|accumulate)\b/i);
});

test("Free: the lock with the standard words and one sample result", async ({ page }) => {
  const errors = await open(page, session("free-token", "u-free", "free@example.com"), "/options/backtest");
  await expect(page.getByTestId("options-bt-lock")).toContainText("Options backtests are on the Pro plan", { timeout: 30_000 });
  await expect(page.getByTestId("options-bt-result")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("options-bt-run")).toHaveCount(0);
  await expect(page.getByText("Sample", { exact: true })).toBeVisible();
  // the picture, every expiry, and each older table and list one tab away
  await expect(page.getByTestId("obt-bars")).toHaveAttribute("data-n", "147");
  await expect(page.getByTestId("obt-expiries")).toContainText("Net premium");
  for (const [id, words] of [["trades", "Ended by"], ["figures", "Average trade"], ["costs", "STT"], ["account", "start"], ["checks", "Bad luck"]] as const) { await openRow(page, id); await expect(page.locator(`#${id}`)).toContainText(words === "Bad luck" ? /reshuffles/ : words); }
  await openRow(page, "made");          // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: "What this does and doesn't cover" is the box "What it cannot see")
  await expect(page.locator("#made")).toContainText("Margin isn't modelled");
  expect(errors).toEqual([]);
});

test("the settings are part of what is asked, the picture is drawn by expiry, month or trade, and a changed setting says the result is older", async ({ page }) => {
  const errors = await open(page, session("pro-token", "u-pro", "pro@example.com"), "/options/backtest");
  await expect(page.getByTestId("options-bt-legs")).toBeVisible({ timeout: 30_000 });
  await typeCustom(page, "obt-period", "2026-08-03", "2026-10-27");
  await page.getByTestId("obt-stop").selectOption("50");
  await page.getByTestId("obt-hold").selectOption("2");
  await page.getByRole("button", { name: /^More settings/ }).click();
  await typeCustom(page, "obt-slip", "1.5", "");
  const asked = page.waitForRequest((r) => r.url().endsWith("/options/backtest") && r.method() === "POST");
  await page.getByTestId("options-bt-run").click();
  const body = (await asked).postDataJSON();
  expect([body.start, body.end, body.slip, body.exit.hold, body.strategy.risk.stopType, body.strategy.risk.stop]).toEqual(["2026-08-03", "2026-10-27", 1.5, 2, "credit_pct", 50]);
  const bars = page.getByTestId("obt-bars");
  await expect(bars).toBeVisible({ timeout: 120_000 });
  const n = Number(await bars.getAttribute("data-n"));
  expect(n).toBeGreaterThan(5);
  await expect(page.getByTestId("obt-old")).toHaveCount(0);
  await page.getByTestId("obt-group").selectOption("month");
  await expect(bars).toHaveAttribute("data-n", "3");
  await page.getByTestId("obt-measure").selectOption("pct");
  await expect(bars.locator(".viz-run-end")).toContainText("%");
  await expect(page.getByTestId("obt-moves")).toBeVisible();
  await page.getByTestId("obt-stop").selectOption("");
  await expect(page.getByTestId("obt-old")).toContainText("Press Run again");
  // back from the builder the last result is still here
  await page.getByRole("link", { name: "Change the structure" }).click();
  await expect(page).toHaveURL(/\/options$/);
  await page.getByTestId("opt-backtest-link").click();
  await expect(page.getByTestId("options-bt-result")).toBeVisible({ timeout: 30_000 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
  expect(errors).toEqual([]);
});
