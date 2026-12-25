import { expect, test, type Locator, type Page } from "@playwright/test";

// Release 241: the pictures that lead nine Invest pages (IPOs, the Calendar, corporate actions, mutual funds, business updates, business groups, ETF
// prices, stock lending fees, margin funding). One test a page: the picture draws from the page's own figures, every filter, table and download the page had is
// still there and works, a filter moves the picture and the table together, nothing scrolls sideways, and nothing goes to the console.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const basic = (phone: boolean) => (phone ? 106 : 103);

function sessionFor(n: number) {
  return { access_token: `load-${n}`, token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r",
    user: { id: `u-load-${n}`, aud: "authenticated", email: `load${n}@example.com`, role: "authenticated", app_metadata: {}, user_metadata: {} } };
}
/** Open a page signed in, with every error it logs kept. `answers`: live-shaped answers for addresses the fake world has no figures for. */
async function open(page: Page, where: string, who: number, answers: Record<string, unknown> = {}) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errors.push(m.text()); });
  await page.route("**/*", (r) => {
    const u = new URL(r.request().url());
    if (u.hostname !== "127.0.0.1" && u.hostname !== "localhost") return r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
    const a = u.port === new URL(API).port && r.request().method() === "GET" ? answers[u.pathname + u.search] ?? answers[u.pathname] : undefined;
    return a === undefined ? r.fallback() : r.fulfill({ status: 200, body: JSON.stringify(a), contentType: "application/json", headers: { "access-control-allow-origin": "*" } });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, sessionFor(who));
  await page.goto(where);
  const welcome = page.getByRole("dialog", { name: "What brings you here?" });
  if (await welcome.waitFor({ timeout: 3000 }).then(() => true).catch(() => false)) { await welcome.getByRole("button", { name: /^All of it/ }).click(); await page.goto(where); }
  return errors;
}
async function sane(page: Page, errors: string[]) {
  expect(errors, "errors in the page").toEqual([]);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: document.documentElement.clientWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  const text = await page.locator("main").innerText();
  for (const bad of [/\bNaN\b/, /\bundefined\b/, /\[object Object\]/, /\bInfinity\b/, /†|‡/]) expect(text, `"${bad}" on the page`).not.toMatch(bad);
}
/** A drop-down of the filter row or of a picture's own controls, by its name. */
const pick = (page: Page, name: string, scope: Page | Locator = page) => scope.getByRole("combobox", { name, exact: true });
const bar = (page: Page) => page.getByTestId("filter-bar").first();
const circles = async (box: Locator) => Number(await box.getAttribute("data-n"));

test("6 IPOs: the timeline and the listed ones over the four tabs, every filter on both, the alert by its name", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, "/invest/ipos?m=IN", basic(phone));
  const pic = page.getByTestId("ipo-picture");
  await expect(pic).toBeVisible({ timeout: 30_000 });
  // a row an issue that is open, next or waiting to list, as many as the three tabs hold
  const stage = page.getByRole("radiogroup", { name: "Stage" });
  const held = async (name: RegExp) => Number((await stage.getByRole("radio", { name }).innerText()).match(/\d+/)![0]);
  const rows = pic.locator(".ipo-rows > li");
  await expect(rows).toHaveCount(await held(/^Upcoming/) + await held(/^Open/) + await held(/^Closed/));
  await expect(pic.locator('[data-row="in-bonfig"]')).toContainText("46x");
  expect(await circles(pic.getByTestId("ipo-spread"))).toBeGreaterThan(1);
  // the facts of a row, and of a circle, on a press or under the pointer
  if (phone) await pic.locator('[data-row="in-bonfig"] .ipo-run').tap(); else await pic.locator('[data-row="in-bonfig"]').hover();
  await expect(pic.locator('[data-row="in-bonfig"] .viz-tip')).toContainText("smallest bid ₹14,650");
  const dot = pic.locator('[data-id="in-tonbo"] circle').first();
  if (phone) await dot.tap(); else await dot.hover();
  await expect(pic.getByTestId("ipo-spread").locator(".viz-tip")).toContainText("+62.1% on the issue price now");
  // today's page, all of it: the four tabs, their table, its download, the alert and the folds
  await expect(stage.getByRole("radio")).toHaveCount(4);
  await stage.getByRole("radio", { name: /^(Recently listed|Listed)/ }).click();
  await expect(page.locator("tr[data-ipo=in-tonbo]")).toContainText("₹1,160");
  await expect(page.getByTestId("ipo-list").getByRole("button", { name: /Download CSV/ }).first()).toBeVisible();
  await expect(page.getByTestId("ipo-alert-link")).toHaveText(/IPO alert/);
  await expect(page.getByTestId("ipo-alerts")).toContainText("Message me when an IPO I picked below does something");
  for (const id of ["ipo-withdrawn", "ipo-social"]) await expect(page.getByTestId(id)).toBeVisible();
  await expect(page.getByTestId("ipo-note")).toContainText("Facts, not advice");
  // a filter moves the picture, the tabs' counts and the table together, stands in the address, and Reset clears it
  await pick(page, "Since listing").selectOption("below");
  await expect(page.locator("tr[data-ipo=in-tonbo]")).toHaveCount(0);
  await expect(page.locator("tr[data-ipo=in-zetwerk]")).toHaveCount(1);
  await expect(pic.locator('[data-id="in-tonbo"]')).toHaveCount(0);
  await expect(page).toHaveURL(/since=below/);
  await bar(page).getByRole("button", { name: "Reset" }).click();
  await expect(page.locator("tr[data-ipo=in-tonbo]")).toHaveCount(1);
  await page.getByTestId("ipo-find").fill("bonfig");
  await expect(rows).toHaveCount(1);
  await expect(bar(page)).toContainText(/^.*1 of \d+ IPOs/s);
  await bar(page).getByRole("button", { name: "Reset" }).click();
  await pick(page, "Board").selectOption("sme");
  await expect(rows.filter({ hasNotText: "SME" })).toHaveCount(0);
  // kept for the next visit, the search never
  await page.goto("/invest/ipos?m=IN");
  await expect(pick(page, "Board")).toHaveValue("sme", { timeout: 30_000 });
  await bar(page).getByRole("button", { name: "Reset" }).click();
  await sane(page, errors);
  await page.getByRole("radiogroup", { name: "Market" }).getByRole("radio", { name: "US" }).click();
  await expect(page.getByTestId("ipo-us-note")).toBeVisible();
  await expect(pic).toContainText("expected to price");
  await expect(pick(page, "Board")).toHaveCount(0);
  await sane(page, errors);
});
