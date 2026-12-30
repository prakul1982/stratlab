import { E2E_NOW, E2E_NOW_CLOSED, expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { openRow } from "./calm-kit";

// RES-1: the results calendar as a table a day, narrowed by size, sector, index, F&O and the meeting's purpose. The fake world has twenty
// companies reporting over this week and next (four today), each with earlier results days and a made-up price history, so the
// "Past results-day moves" column fills in; the options-implied move comes from made-up option prices for the F&O stocks.
// each project signs in as its own Pro account of the fake world, set up here with RELIANCE as its one stock: the calendar puts a user's own stocks first,
// and admin's list is changed by other specs (a holding or a starred ITC left there put ITC first in "by name" when the files ran side by side)
const USERS: Record<string, number> = { desktop: 104, phone: 107 };
let session = sessionFor(104);
function sessionFor(n: number) {
  return { access_token: `load-${n}`, token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
    refresh_token: "r", user: { id: `u-load-${n}`, aud: "authenticated", email: `load${n}@example.com`, role: "authenticated", app_metadata: {}, user_metadata: {} } };
}
test.beforeEach(async ({ request, api }, info) => {
  const n = USERS[info.project.name] ?? 104;
  session = sessionFor(n);
  const headers = { Authorization: `Bearer load-${n}` };
  await request.put(`${api}/me/prefs`, { headers, data: { level: "some", focus: "both" } });
  await request.put(`${api}/research/watchlist`, { headers, data: { items: [{ region: "IN", symbol: "RELIANCE" }] } });
});
const SHOTS = process.env.E2E_SHOTS;

// the day the calendar opens on, from the API: today on a trading day; on a weekend or a holiday the exchange is shut, the world's
// "today" companies report on the next session and no day is marked today (the shut-market tests at the end, at E2E_NOW_CLOSED)
async function firstDay(request: APIRequestContext, api: string) {
  const n = Number(session.access_token.slice(5));
  const r = await request.get(`${api}/research/results?region=IN&scope=all`, { headers: { Authorization: `Bearer load-${n}` } });
  expect(r.ok()).toBeTruthy();
  const j = await r.json() as { today: string; weeks: { days?: { date: string }[] }[] };
  const first = j.weeks.flatMap((w) => w.days ?? []).map((d) => d.date.slice(0, 10)).filter((d) => d >= j.today).sort()[0];
  return { today: j.today, first, open: first === j.today };
}

async function open(page: Page, path: string, ready: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  const ask = page.getByText("What brings you here?");
  await ask.waitFor({ timeout: 4000 }).then(() => page.getByRole("button", { name: /All of it/ }).first().click()).catch(() => undefined);
  await expect(page.getByText(ready, { exact: false }).filter({ visible: true }).first()).toBeVisible({ timeout: 30_000 });
  return errors;
}

async function sane(page: Page, errors: string[]) {
  expect(errors, "uncaught errors in the page").toEqual([]);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  const text = await page.locator("main").innerText();
  for (const bad of [/\bNaN\b/, /\bundefined\b/, /\[object Object\]/, /\bInfinity\b/, /finnhub|yahoo|kite connect|screener\.in/i]) expect(text, `"${bad}" on the page`).not.toMatch(bad);
  expect(text).not.toMatch(/\b(you should|buy|accumulate|avoid|sell to|trade this)\b/i);
}

async function shot(page: Page, name: string, info: { project: { name: string } }) {
  if (!SHOTS) return;
  const phone = info.project.name === "phone";
  await page.screenshot({ path: `${SHOTS}/${name}-${phone ? "390" : "1440"}.png`, fullPage: true });
}

test("results calendar: a table a day with live prices, the latest quarter, earlier results-day moves and the options' implied move", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  // (changed on purpose, the redesign of 30 Dec 2026: the tables a day are the page's List, over both weeks here)
  const errors = await open(page, "/research/results?region=IN&scope=all&look=two&when=both", "Results this week and next");
  await expect(page.getByTestId("results-count")).toHaveText("20 companies", { timeout: 30_000 });
  // the picture first (web246): a cell a day, today marked, the world's four in it, each a link to its company; what sizes a circle is said
  const cells = page.getByTestId("week-circles").locator(".viz-week-day");
  await expect(cells).toHaveCount(14);
  const now = page.locator(".viz-week-day[data-today]");
  await expect(now.getByRole("link")).toHaveCount(4);
  await expect(now.getByRole("link", { name: /RELIANCE/ })).toHaveAttribute("href", "/research/IN/RELIANCE");
  await expect(now.getByRole("link", { name: /RELIANCE/ })).toContainText(/₹1\d\.\d\d lakh cr/);
  await page.getByRole("radio", { name: "List", exact: true }).click();
  const today = page.getByRole("table", { name: /^Results on .*/ }).first();
  await expect(today).toBeVisible();
  const days = page.getByTestId("results-day");
  // the world's fixed moment is a trading day (E2E_NOW): the first day is today, with the world's four
  await expect(days.first().locator(".k-eyebrow")).toContainText("today · 4 companies");
  expect(await page.evaluate(() => new Date().toISOString().slice(0, 10)), "the page's clock is the world's").toBe(E2E_NOW.slice(0, 10));
  if (!phone) {
    // LIVE4-010: short headers that fit one line at 1440 (the (i) says "year on year" and "past results-day moves"); LIVE5-002 (changed on
    // purpose): revenue and profit share one "Quarter" column, a line each, and "Options imply" is "Implied", so the table fits 1280
    for (const h of ["Company", "Market value", "Price", "Day", "Quarter", "Usual move", "Implied"])
      await expect(today.getByRole("columnheader").filter({ hasText: h }).first()).toBeVisible();
    await expect(today.getByRole("columnheader").filter({ hasText: /^(Revenue|Profit)$/ })).toHaveCount(0);
  }
  await expect(today.getByRole("row")).toHaveCount(5);                      // the header and four companies
  // the figures: a market value, the latest quarter against a year before with its sign, a usual move that was read in
  const reliance = today.getByRole("row", { name: /RELIANCE/ });
  await expect(reliance).toContainText(/₹1\d\.\d\d lakh cr/);
  await expect(reliance).toContainText(/[+−]\d/);
  await expect(reliance).toContainText("F&O");
  if (!phone) { await expect(reliance.locator(".res-q")).toContainText("Rev"); await expect(reliance.locator(".res-q")).toContainText("Profit"); }
  await expect(reliance.getByText(/^±\d+\.\d%$/).first()).toBeVisible({ timeout: 30_000 });      // the usual move, once the prices were read
  // the latest moves: arrow and figure (the heading says percent); a phone's two-line row keeps only their average (LIVE4-010)
  if (!phone) await expect(reliance.getByText(/^[▲▼]\d+\.\d$/).first()).toBeVisible();
  await expect(reliance.getByText(/^±\d+\.\d%$/)).toHaveCount(2, { timeout: 30_000 });             // ...and the move the options price in
  // LIVE4-001: every row's earlier moves and implied move end in a figure or a dash within 20 s, none left on its loading bar
  await expect(page.getByText("Reading earlier results days")).toHaveCount(0, { timeout: 20_000 });
  await expect(page.getByText("Reading the option prices")).toHaveCount(0, { timeout: 20_000 });
  // the price column says when it was read, or that it is the last close
  await expect(page.getByTestId("results-prices").first()).toContainText(/Prices as of \d|last close/);
  await sane(page, errors);
  await shot(page, "res1-india", info);
});

test("results calendar: size, sector, index, F&O and purpose narrow the table, the count says how many, and the choice is kept", async ({ page }, info) => {
  // (changed on purpose, the redesign of 30 Dec 2026: the tables a day are the page's List, over both weeks here)
  const errors = await open(page, "/research/results?region=IN&scope=all&look=list&when=both", "Results this week and next");
  const count = page.getByTestId("results-count");
  await expect(count).toHaveText("20 companies", { timeout: 30_000 });
  // (changed on purpose, web246: the shared filter row, a drop-down each, on a phone too)
  const filters = page.getByTestId("filter-bar");
  await filters.getByLabel("Sector", { exact: true }).selectOption("Information Technology");
  await expect(count).toHaveText("20 companies · 4 shown");
  await expect(filters.getByRole("button", { name: "Clear", exact: true })).toBeVisible();
  const links = page.getByTestId("results-day").locator("tbody th a");
  await expect(links.first()).toBeVisible();
  for (const sym of await links.allInnerTexts()) expect(["TCS", "INFY", "WIPRO", "HCLTECH"]).toContain(sym);
  // F&O only, on top of the sector
  await filters.getByRole("button", { name: /^More filters/ }).click();
  await page.getByLabel("F&O", { exact: true }).selectOption("1");
  await expect(count).toHaveText("20 companies · 1 shown");               // INFY: the one of the four with futures and options
  await expect(page.getByRole("table", { name: /^Results on/ })).toHaveCount(1);
  await shot(page, "res1-filtered", info);
  // a size none of them is: nothing matches, in words, with the way out
  await filters.getByLabel("Company size", { exact: true }).selectOption("micro");
  await expect(page.getByText("No company matches these filters")).toBeVisible();
  await expect(count).toHaveText("20 companies · 0 shown");
  // kept for the next visit on this device
  await page.reload();
  await expect(page.getByTestId("results-count")).toHaveText("20 companies · 0 shown", { timeout: 30_000 });
  await page.getByRole("button", { name: "Clear filters" }).first().click();
  await expect(page.getByTestId("results-count")).toHaveText("20 companies", { timeout: 30_000 });
  // the day and the meeting's purpose
  await filters.getByLabel("Day", { exact: true }).selectOption("today");        // today's four
  await expect(count).toHaveText("20 companies · 4 shown");
  await filters.getByLabel("Meeting", { exact: true }).selectOption("more");
  await expect(page.getByTestId("results-count")).toContainText("20 companies ·");
  await filters.getByLabel("Meeting", { exact: true }).selectOption("");
  await page.getByLabel("Order", { exact: true }).selectOption("name");
  // by name: the owner's own stock first (RELIANCE), then ICICI Bank, ITC and Oil and Natural Gas
  await expect(page.getByTestId("results-day").first().locator("tbody th a")).toHaveText(["RELIANCE", "ICICIBANK", "ITC", "ONGC"]);
  await sane(page, errors);
});

test("results calendar: the US has its own table without the options column", async ({ page }, info) => {
  // (changed on purpose, the redesign of 30 Dec 2026: the tables a day are the page's List, over both weeks here)
  const errors = await open(page, "/research/results?region=US&scope=all&look=list&when=both", "Results this week and next");
  await expect(page.getByTestId("results-count")).toContainText("compan", { timeout: 30_000 });
  await expect(page.getByRole("columnheader", { name: /^Options imply/ })).toHaveCount(0);
  await sane(page, errors);
  await shot(page, "res1-us", info);
});

test("corporate actions: a table a list with the price now, the payment's yield and the market value, narrowed like the results", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  // (changed on purpose, Release 241, the calm rule: the title counts the ex-dates, and the tables, one a list with the ex-date in a column, are parts under the picture)
  const errors = await open(page, "/research/corporate-actions?region=IN&scope=all&open=all", "How these figures are made");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(/\d+ ex-dates? ahead|just gone/, { timeout: 30_000 });
  const table = page.getByRole("table", { name: "Corporate actions, coming up" });
  if (!phone) for (const h of ["Company", "Ex-date", "Action", "Amount or ratio", "Record date", "Price now", "Yield of this payment", "Market value"])
    await expect(table.getByRole("columnheader").filter({ hasText: h }).first()).toBeVisible();
  // today: TCS's bonus 1:1 (the world's own row) and the dividends the world adds
  await expect(page.getByRole("table", { name: /^Corporate actions, / }).first()).toBeVisible();
  const tcs = page.getByRole("row", { name: /TCS/ }).filter({ hasText: "Bonus 1:1" }).first();
  await expect(tcs).toContainText("Bonus 1:1");
  await expect(tcs).toContainText("1:1");
  const icici = page.getByRole("row", { name: /ICICIBANK/ }).filter({ hasText: "₹11" }).first();
  await expect(icici).toContainText("₹11");
  await expect(icici).toContainText(/\d\.\d\d%/);              // the payment's yield: ₹11 over the price
  await expect(icici).toContainText(/₹\d/);                    // the price now (or the last close)
  await expect(icici).toContainText("lakh cr");                // the market value
  await expect(page.getByTestId("actions-prices")).toContainText(/Prices as of \d|last close/);
  // narrowed by the kind of action, by sector, and the count says how many
  // (changed on purpose, Release 241: the filters are drop-downs on show over the picture, on a phone too; every one the card had is here)
  const filters = page.getByTestId("filter-bar");
  // (updated on purpose, fix15 LIVE12A-008: with no filter on, a size no company has is not offered; once the table is narrowed every
  // size is, and picking one with none says so)
  await expect(filters.getByLabel("Company size").locator("option", { hasText: /^Micro \(0\)$/ })).toHaveCount(0);
  await filters.getByLabel("Kind").selectOption("split");
  await expect(page.getByRole("row", { name: /VEDL/ }).first()).toBeVisible();
  await expect(page.getByRole("row", { name: /ICICIBANK/ })).toHaveCount(0);
  await expect(page.getByTestId("actions-count")).toContainText("shown");
  await filters.getByLabel("Company size").selectOption("micro");
  await expect(page.getByText("No action matches these filters")).toBeVisible();
  await page.getByRole("button", { name: "Clear filters" }).first().click();
  await expect(page.getByRole("row", { name: /ICICIBANK/ }).first()).toBeVisible();
  await sane(page, errors);
  await shot(page, "res1-corp-india", info);
});

// the same two calendars with the exchange shut (E2E_NOW_CLOSED, a Sunday; they failed every weekend while they assumed a session
// today): the results calendar opens on the next session, not marked today, with the world's four; the actions "going ex today"
// went ex on the last session (an ex-date is a trading day), so they are under the earlier weeks, folded until opened
test.describe("with the market shut", () => {
  test.use({ moment: "closed" });

  test("results calendar and corporate actions on a shut day: the next session first, the last session's actions under the earlier weeks", async ({ page, request, api }, info) => {
    const cal = await firstDay(request, api);
    expect(cal.open, "the closed moment is not a trading day").toBeFalsy();
    expect(cal.first > cal.today, "a shut day's calendar opens on a later session").toBeTruthy();
    // (changed on purpose, the redesign of 30 Dec 2026: the tables a day are the page's List, over both weeks here)
    let errors = await open(page, "/research/results?region=IN&scope=all&look=list&when=both", "Results this week and next");
    const count = page.getByTestId("results-count");
    await expect(count).toHaveText("20 companies", { timeout: 30_000 });
    await expect(page.getByTestId("results-day").first().locator(".k-eyebrow")).toHaveText(/^[A-Z][a-z]{2},? \d{1,2} [A-Z][a-z]{2} · 4 companies$/);
    await expect(page.getByText("today ·")).toHaveCount(0);
    // the page's own clock is the closed world's (e2e/fixtures.ts), not the machine's
    expect(await page.evaluate(() => new Date().toISOString().slice(0, 10))).toBe(E2E_NOW_CLOSED.slice(0, 10));
    const filters = page.getByTestId("filter-bar");
    // (updated on purpose, rel1 LIVE9A-014: the day after today is the "Tomorrow" chip only, never again by its date, so the first
    // session on the day after a Sunday is picked as "tomorrow")
    const tomorrow = new Date(Date.parse(`${cal.today}T12:00:00Z`) + 86400_000).toISOString().slice(0, 10);
    await filters.getByLabel("Day", { exact: true }).selectOption(cal.first === tomorrow ? "tomorrow" : cal.first);        // the first session's four
    await expect(count).toHaveText("20 companies · 4 shown");
    await sane(page, errors);
    // (Release 241, the calm rule: what has gone ex is a tab under the picture)
    errors = await open(page, "/research/corporate-actions?region=IN&scope=all", "How these figures are made");
    await openRow(page, "gone");
    await expect(page.getByTestId("behind-gone")).toHaveAccessibleName(/^Last (two|four) weeks/, { timeout: 30_000 });
    await expect(page.getByRole("row", { name: /TCS/ }).filter({ hasText: "Bonus 1:1" }).first()).toBeVisible();
    await expect(page.getByRole("row", { name: /ICICIBANK/ }).filter({ hasText: "₹11" }).first()).toContainText(/\d\.\d\d%/);
    await sane(page, errors);
  });
});
