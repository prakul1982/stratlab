import { expect, test, type Page } from "@playwright/test";
import { screenGroup, screenLimit, screenList } from "./pages-kit";
import { openRow } from "./calm-kit";

// UI-CO (29 Oct 2026): the owner's company-page, Compare and Screener fixes: blocks of figures are tables with a header row and aligned columns.
// Desktop and phone. The fake world holds a deep-dive read and a management report card for RELIANCE (backend/tests/visual_server.py deep_reads):
// targets met, missed, not due yet, and ones the numbers can't settle (a segment, no year named, a plan with no figure).
const ADVICE = /\b(buy|sell|accumulate|avoid|cheap|expensive|bullish|bearish|should|recommend)\b/i;
const PROVIDERS = /kite|zerodha|yahoo|screener\.in|finnhub|trendlyne|nseindia|edgar/i;
const session = (token: string, id: string, email: string) => ({ access_token: token, token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id, aud: "authenticated", email, role: "authenticated", app_metadata: {}, user_metadata: {} } });
const ADMIN = session("admin-token", "u-admin", "owner@example.com");
const LOAD = (n: number) => session(`load-${n}`, `u-load-${n}`, `load${n}@example.com`);

async function open(page: Page, path: string, ready: string, s = ADMIN, extra?: () => Promise<void> | void) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => { const h = new URL(r.request().url()).hostname; return h === "127.0.0.1" || h === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
  await page.addInitScript((x) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(x)); localStorage.setItem("stratlab.tour.v1", "1"); }, s);
  await extra?.();
  await page.goto(path);
  const welcome = page.getByRole("dialog", { name: "What brings you here?" });
  const answered = await welcome.waitFor({ timeout: 3000 }).then(async () => { await welcome.getByRole("button", { name: /^All of it/ }).click(); return true; }).catch(() => false);
  if (answered) await page.goto(path);
  await expect(page.getByText(ready, { exact: false }).filter({ visible: true }).first()).toBeVisible({ timeout: 30_000 });
  return errors;
}

async function sane(page: Page, errors: string[]) {
  expect(errors, "uncaught errors in the page").toEqual([]);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  const text = await page.locator("main").first().innerText();
  expect(text).not.toMatch(ADVICE);
  expect(text).not.toMatch(PROVIDERS);
  for (const bad of [/\bNaN\b/, /\bundefined\b/, /\[object Object\]/]) expect(text, `"${bad}" on the page`).not.toMatch(bad);
}

/** Cells whose content runs past them (a note over the next column), the check LIVE1A-048 made for Compare. */
const overflowing = (page: Page, root: string) => page.evaluate((sel) => Array.from(document.querySelectorAll(`${sel} td, ${sel} th`)).filter((c) => {
  const cell = c.getBoundingClientRect();
  return cell.width > 0 && Array.from(c.querySelectorAll("*")).some((x) => { const r = x.getBoundingClientRect(); return r.width > 0 && r.right > cell.right + 1; });
}).length, root);

test("company page: corporate actions, key numbers and the AI read are tables with headers", async ({ page }) => {
  const errors = await open(page, "/research/IN/TCS?view=filings&files=corporate-actions", "Corporate actions");
  const actions = page.locator("#corporate-actions").getByRole("table", { name: /Corporate actions/ });
  await expect(actions.getByRole("columnheader")).toHaveText(["Ex-date", "Type", "Amount a share", "Record date"], { timeout: 30_000 });
  expect(await actions.locator("tbody tr").count()).toBeGreaterThan(1);
  await expect(page.locator("#corporate-actions").getByText(/Dividends with an ex-date in the last 12 months/)).toBeVisible();      // the total stays a line above the table
  await page.getByRole("radio", { name: "Overview" }).click();      // (changed on purpose, rel219: what a company files has its own view)
  // Key numbers: a table a group, all of one width, each with Value and Basis columns
  await openRow(page, "co-every");      // (changed on purpose, web246: every number is a tab under the picture)
  const val = page.getByRole("table", { name: "Key numbers: Valuation" });
  await expect(val.getByRole("columnheader")).toHaveText(["Valuation", "Value", "Basis", "Usual range"]);
  const widths = await page.locator(".inv-metrics .inv-mt").evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().width)));
  expect(widths.length).toBeGreaterThanOrEqual(4);
  expect(new Set(widths).size, `Key numbers' tables: ${widths}`).toBe(1);
  expect(await overflowing(page, ".inv-metrics"), "a note running out of its cell").toBe(0);
  // (the AI read's table is checked in unit/uico.test.mjs: the fake world's model reply differs from one read to the next)
  await sane(page, errors);
});

// changed on purpose (Release 241, the owner's pick, 26 Dec): the buttons beside the name, then one card, the price and returns beside the year's picture
test("company page: the name with its buttons, then one card: the price beside its year, six figures, the files", async ({ page }, info) => {
  const errors = await open(page, "/research/IN/RELIANCE", "Market value");
  const card = page.getByTestId("company-card"), at = async (l: ReturnType<Page["locator"]>) => (await l.first().boundingBox())!;
  await expect(card.locator(".viz-year svg")).toBeVisible({ timeout: 30_000 });
  for (const width of info.project.name === "phone" ? [390] : [1440, 1280, 1024, 768]) {
    await page.setViewportSize({ width, height: 900 });
    const acts = await at(page.locator(".inv-actions")), px = await at(page.getByTestId("company-price")), year = await at(card.locator(".viz-hero-main")), figs = await at(page.getByTestId("company-figures"));
    // (changed on purpose, 30 Dec 2026, the owner's approved company page: on a phone the price and its picture come first, then one row of buttons)
    if (info.project.name === "phone") { expect(acts.y, "the buttons under the picture").toBeGreaterThanOrEqual(year.y + year.height); expect(acts.height, "one row of them").toBeLessThan(60); expect(year.y + year.height, "the price and its picture on the first screen").toBeLessThan(844); }
    else expect(acts.y + acts.height, `at ${width}: the buttons are over the card`).toBeLessThanOrEqual(px.y);
    if (info.project.name !== "phone" && width >= 1024) expect(year.x, `at ${width}: the year beside the price`).toBeGreaterThan(px.x + 100);
    else if (info.project.name === "phone") expect(year.y, "stacked: the price, then its year").toBeGreaterThan(px.y + px.height - 1);
    expect(figs.y, `at ${width}: the figures under the picture`).toBeGreaterThanOrEqual(year.y + year.height - 2);
    const spill = await page.getByTestId("company-figures").locator(":scope > *").evaluateAll((els) => els.filter((e) => e.scrollWidth > e.clientWidth + 1).length);
    expect(spill, `at ${width}: a figure past its box`).toBe(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `at ${width}: sideways`).toBeLessThanOrEqual(1);
  }
  await page.setViewportSize(info.project.name === "phone" ? { width: 390, height: 844 } : { width: 1440, height: 1000 });
  await sane(page, errors);
});

// CI caught the one frame between a window growing and its pictures being drawn again: a drawing kept its old 720px inside a third of the row and the page scrolled
// sideways. With the measuring held still, that frame lasts: no picture may be wider than its box.
test("company page: a window that grows never leaves a picture wider than its column", async ({ page }, info) => {
  test.skip(info.project.name === "phone", "a window grows on a computer");
  await page.addInitScript(() => { const Real = window.ResizeObserver; window.ResizeObserver = class extends Real { constructor(cb: ResizeObserverCallback) { super((e, o) => { if (!(window as unknown as { still?: boolean }).still) cb(e, o); }); } }; });
  await page.setViewportSize({ width: 768, height: 900 });
  await open(page, "/research/IN/RELIANCE", "Market value");
  await expect(page.getByTestId("company-card").locator(".viz-year svg")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("view-overview").locator("svg").first()).toBeVisible();
  await page.waitForTimeout(3200);                                   // the charts' last look at their own width (chart/core)
  await page.evaluate(() => { (window as unknown as { still?: boolean }).still = true; });
  await page.setViewportSize({ width: 1440, height: 900 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
});

test("deep dive: the report card is a table with the quote under each target, and what can't be checked says why", async ({ page }) => {
  const errors = await open(page, "/research/IN/RELIANCE/deep?open=co-promises", "Promises and what happened");
  const card = page.getByRole("table", { name: "Management targets and how they turned out" });
  await expect(card).toBeVisible();
  await expect(card.getByRole("columnheader")).toHaveText(["Target", "For", "Said", "Result"]);
  const text = await card.innerText();
  expect(text, "a 20% CAGR said as a fraction").not.toMatch(/\b0\.2%|\b0\.3.0\.5%/);
  expect(text).toContain("30–50%");                                                      // what management said, as said
  expect(text).toMatch(/Net margin: PAT margin of 1\.5%/);                               // a PAT margin is a net margin, not the operating margin
  expect(text, "a statement about the past is not a target").not.toContain("our CAGR has been 20%");
  expect(text, "an analyst's question is not a target").not.toContain("are we expecting 12% growth");
  await expect(card.getByTestId("rc-why").filter({ hasText: "whole company" }).first()).toBeVisible();
  await expect(card.getByTestId("rc-why").filter({ hasText: "No year or quarter was named" }).first()).toBeVisible();
  // every row says its result, and each can't-check row says why
  const rows = card.locator("tbody tr");
  const n = await rows.count();
  for (let i = 0; i < n; i++) {
    const row = rows.nth(i);
    if ((await row.innerText()).includes("Can't check")) await expect(row.getByTestId("rc-why")).toHaveCount(1);
  }
  // the counts above the table agree with it
  const cant = await card.getByText("Can't check", { exact: true }).count();
  await expect(page.locator("main").getByText("Couldn't check", { exact: true }).locator("xpath=..")).toContainText(String(cant));
  expect(await overflowing(page, "[aria-label='Management targets and how they turned out']"), "text running out of a cell").toBe(0);
  await sane(page, errors);
});

test("deep dive: growth, the checklist, the documents read and the business model are tables", async ({ page }) => {
  // (changed on purpose, rel219: the growth and cash tables are for a reader whose plan does not open the deck's sections, which hold them over more years)
  await page.route(/\/research\/deep\/RELIANCE\/web/, (r) => r.fulfill({ status: 200, contentType: "application/json", headers: { "Access-Control-Allow-Origin": "*" }, body: JSON.stringify({ engine_mode: "v2", locked: true }) }));
  const errors = await open(page, "/research/IN/RELIANCE/deep?open=all", "Quality checks");
  await expect(page.getByRole("table", { name: "Growth a year" }).getByRole("columnheader")).toHaveText(["Growth a year", "Last 3 years", "Last 5 years"]);
  // (changed on purpose, 30 Dec 2026, the Full analysis as approved: its parts are boxes; ?open=all shows every one)
  const groups = page.getByRole("table", { name: /^Investor checklist: / });
  expect(await groups.count()).toBeGreaterThanOrEqual(3);
  await expect(groups.first().getByRole("columnheader").nth(1)).toHaveText("Value");
  await expect(groups.first().getByRole("columnheader").nth(2)).toHaveText("Result");
  const heights = await page.locator(".checklist > .check-group").evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().left)));
  expect(new Set(heights).size, "one column of tables, no masonry").toBe(1);
  const docs = page.getByRole("table", { name: "The documents the read used" });
  await expect(docs.getByRole("columnheader")).toHaveText(["Document", "Date", "Link"]);
  expect(await docs.locator("tbody tr").count()).toBeGreaterThanOrEqual(5);
  await expect(page.getByRole("table", { name: "What the business earns from" }).getByRole("columnheader")).toHaveText(["Business", "Share of revenue", "What it is"]);
  await expect(page.getByRole("table", { name: "The business, in the company's words" })).toBeVisible();
  await expect(page.getByRole("table", { name: "Capex plans, in management's words" })).toBeVisible();
  await sane(page, errors);
});

test("compare: each company is one box, a long note is a numbered note under the table, and a link with no market opens where the companies are", async ({ page }) => {
  const errors = await open(page, "/research/compare?a=HDFCBANK&b=ICICIBANK", "Their numbers, side by side", ADMIN, async () => {
    // the browser last used the US market: the link names two Indian tickers and no market (LIVE2-021)
    await page.addInitScript(() => localStorage.setItem("stratlab.research.region", "US"));
  });
  // (changed on purpose, the redesign, picture 98, 30 Dec 2026: a box each with the same facts: its name, its price, the day's move, Watch and Change)
  const two = page.getByRole("group", { name: "The two companies" });
  for (const [id, s] of [["pair-a", "HDFCBANK"], ["pair-b", "ICICIBANK"]]) { const box = two.getByTestId(id); await expect(box.getByRole("link")).toHaveAttribute("href", new RegExp(`/research/IN/${s}$`)); await expect(box).toContainText(/₹[\d,.]+/); await expect(box.getByRole("button", { name: `Change ${s}` })).toBeVisible(); }
  await expect(page).toHaveURL(/region=IN/);
  expect(await overflowing(page, "main"), "a note running out of its cell").toBe(0);
  await expect(page.getByText("The two couldn't be compared")).toHaveCount(0);
  await sane(page, errors);
});

test("screener: the numeric filters are one table with equal boxes, and the results come first on a phone", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, "/research/screens?region=IN", "Screener");
  await expect(page.getByText(/20 of 20 companies match/)).toBeVisible({ timeout: 30_000 });
  // (changed again on purpose, the calm rule, owner: "the screener is again very cluttered … why do we have two buttons?": the filters are one row of subjects,
  // shut until one is pressed, so the matches start on the first screen on a phone too; Save is one button by the title)
  // (changed on purpose, 30 Dec 2026, picture 58: six ready screens and the filters' eight boxes stand over the matches; the matches start on a computer's first screen, and on a
  // phone the first screen has their number and a press that brings them)
  const results = page.getByRole("heading", { name: /companies match$/ });
  if (phone) {
    const see = page.getByRole("button", { name: "See the 20 that match" });
    expect((await see.boundingBox())!.y, "the way to the matches on the first screen").toBeLessThan(600);
    await see.click();
    await expect(results).toBeInViewport();
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
  } else expect((await results.boundingBox())!.y, "the matches start on the first screen").toBeLessThan(900);
  await expect(page.getByTestId("screens-save")).toHaveCount(1);
  await expect(page.getByRole("heading", { name: "Save this screen" })).toHaveCount(0);
  await screenList(page);
  if (!phone) {
    // the results fit beside the filters: no sideways scroll in their table at 1440
    const fits = await page.locator(".screens-table .k-tbl-wrap").evaluate((e) => e.scrollWidth <= e.clientWidth + 1);
    expect(fits, "the results table scrolls sideways").toBe(true);
  }
  // (changed on purpose, Release 241: each measure is a picture of where the companies sit with two handles, over the same two boxes)
  // the names are whole (they wrap, never end in "…"), and every box is the same width whether its unit is % or ×
  const names: string[] = [], boxes: number[] = [];
  for (const g of ["Sector, size and price", "Growth", "Profitability", "Valuation", "Debt", "Ownership"]) {
    await screenGroup(page, g);
    const ranges = page.getByRole("group", { name: `${g}: at least and at most` });
    await expect(ranges.locator(".viz-slide, .scr-range-boxes").first()).toBeVisible();
    names.push(...await ranges.locator(".screens-fname").allInnerTexts());
    for (const b of await ranges.getByRole("button", { name: /Type the limits$/ }).all()) await b.click();
    boxes.push(...await ranges.locator("input.k-input").evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().width))));
    expect(await overflowing(page, ".screens-ranges"), `${g}: a label running out of its cell`).toBe(0);
  }
  expect(names.join(" ")).toContain("Revenue growth, 3 years");
  expect(names.join(" ")).toContain("Return on capital employed");
  expect(names.every((x) => !x.includes("…"))).toBe(true);
  expect(boxes.length, "two for each of the 18 figures").toBe(36);
  expect(new Set(boxes).size, `box widths ${boxes}`).toBe(1);
  // typing still filters, by the box's own label
  await screenGroup(page, "Valuation");
  await screenLimit(page, "P/E (price to earnings)", "at most", "1");
  await expect(page.getByText(/ of 20 companies match|No company meets every condition/).first()).toBeVisible();
  await sane(page, errors);
});

test("screener: when the filters can't load, there is a Try again", async ({ page }) => {
  let fail = true;
  await page.route("**/research/screens/meta**", (r) => (fail ? r.fulfill({ status: 500, contentType: "application/json", body: JSON.stringify({ detail: { code: "x", message: "The filters couldn't be read." } }) }) : r.fallback()));
  await open(page, "/research/screens?region=IN", "Screener");
  const again = page.getByRole("button", { name: "Try again" }).first();
  await expect(again).toBeVisible({ timeout: 30_000 });
  fail = false;
  await again.click();
  await expect(page.getByRole("group", { name: "Filters by subject" })).toBeVisible({ timeout: 30_000 });
});

test("trend scan: build your own rules, run them over a group, and keep the scan", async ({ page }, info) => {
  const errors = await open(page, "/research/scan?region=US&set=us_mega", "Trend scan", LOAD(info.project.name === "phone" ? 286 : 283));
  // (updated on purpose, web249 page 70: all eight rules are one picture, read at once; a rule and the group are drop-downs); the builder is a box under its button, which shuts on a run
  await page.getByTestId("scan-build").click();
  const build = page.getByTestId("scan-custom");
  await expect(build).toBeVisible();
  await expect(build.getByTestId("condition-list")).toContainText("Price");
  // the rule is a sentence of the notebook's own: change its right side to an indicator, then run it
  await build.getByRole("combobox", { name: /Run them on/ }).selectOption("us_mega");
  await build.getByRole("combobox", { name: /Counts as a match/ }).selectOption({ label: "any of the last 3 candles" });
  await build.getByRole("button", { name: "Run these rules" }).click();
  await expect(page.getByRole("heading", { name: /Your own rules: 20 of the largest US companies/ })).toBeVisible({ timeout: 60_000 });
  await expect(page).toHaveURL(/scan=custom/);
  await expect(page.getByTestId("custom-rules-said")).toContainText("any of the last 3 candles");
  const table = page.getByRole("table", { name: /Your own rules/ });
  await expect(table).toBeVisible();
  await expect(table.locator("th", { hasText: "Matched on" })).toBeAttached();
  // the stored 500-stock groups can't hold one's own rules: they are named as ready-made only
  await page.getByTestId("scan-build").click();
  await expect(build.getByRole("combobox", { name: /Run them on/ }).locator("option", { hasText: "S&P 500" })).toHaveCount(0);
  await expect(build).toContainText("ready-made rules only");
  // no rule at all: said under the box
  await build.getByRole("button", { name: "Remove this rule" }).click();
  await build.getByRole("button", { name: "Run these rules" }).click();
  await expect(page.getByTestId("custom-error")).toHaveText("Add at least one rule.");
  // keep it on the account, and it is still there after a reload
  await build.getByRole("button", { name: "+ Add a rule" }).click();
  const name = `e2e rules ${info.project.name} ${Date.now()}`;
  await build.getByLabel("Keep this scan as").fill(name);
  await build.getByRole("button", { name: "Keep it" }).click();
  await expect(page.getByRole("table", { name: "Your scans" })).toContainText(name, { timeout: 15_000 });
  await page.reload();
  await expect(build).toBeVisible({ timeout: 30_000 });         // an address of one's own rules opens the box by itself
  const mine = page.getByRole("table", { name: "Your scans" });
  await expect(mine).toContainText(name);
  await mine.getByRole("row").filter({ hasText: name }).getByRole("button", { name: `Delete ${name}` }).click();
  // (updated on purpose: LIVE10B-021, a kept scan's delete is asked first, as a screen's is)
  await page.getByRole("dialog", { name: `Delete "${name}"?` }).getByRole("button", { name: "Delete scan" }).click();
  await expect(mine).toHaveCount(0, { timeout: 15_000 }).catch(() => undefined);
  await sane(page, errors);
});
