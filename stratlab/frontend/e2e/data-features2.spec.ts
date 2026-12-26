import { expect, test, type Page } from "@playwright/test";

// Market breadth while the market is open, business updates across sectors (My stocks, month-by-month comparison, both
// exchanges) and StratLab's own strategies in the library, on desktop and phone. The fake world (tests/visual_server.py) holds
// today's live points for two Indian groups (a third has none), a made-up year of cement updates, Maruti's and TVS Motor's real
// September filings, holdings and a watchlist for the business-updates users, and StratLab's strategies run on the fake market.
const ADVICE = /\b(buy now|sell now|accumulate|avoid|cheap|expensive|bullish|bearish|you should|recommend\w*|worth paper trading)\b/i;
const PROVIDERS = /kite|zerodha|yahoo|screener\.in|finnhub|trendlyne|nseindia|edgar/i;
const SHOTS = process.env.E2E_SHOTS;

function sessionFor(n: number) {
  return { access_token: `load-${n}`, token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r",
    user: { id: `u-load-${n}`, aud: "authenticated", email: `load${n}@example.com`, role: "authenticated", app_metadata: {}, user_metadata: {} } };
}

async function open(page: Page, path: string, ready: string, n: number) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, sessionFor(n));
  await page.goto(path);
  const welcome = page.getByRole("dialog", { name: "What brings you here?" });
  const answered = await welcome.waitFor({ timeout: 4000 }).then(async () => {
    await welcome.getByRole("button", { name: /^All of it/ }).click();
    await expect(welcome).toHaveCount(0);
    return true;
  }).catch(() => false);
  if (answered) await page.goto(path);
  await expect(page.getByText(ready, { exact: false }).filter({ visible: true }).first()).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(400);
  return errors;
}

async function sane(page: Page, errors: string[]) {
  expect(errors, "uncaught errors in the page").toEqual([]);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  const text = await page.locator("main").first().innerText();
  expect(text).not.toMatch(ADVICE);
  expect(text).not.toMatch(PROVIDERS);
}

test("market breadth: live while the market is open, and what it says when live prices are missing", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  await page.addInitScript(() => localStorage.setItem("stratlab.breadth", JSON.stringify({ group: "nifty500", range: "1y" })));
  const errors = await open(page, "/invest/breadth?open=live,today", "Today, live as of", phone ? 295 : 298);
  const live = page.getByTestId("breadth-live");          // (changed on purpose, Release 241, owner: a page's tables start closed; the address opens the ones read here)
  // the card is "live as of" the demo's last quarter hour: the points run up to the market's last trade, never past it
  // (tests/test_demo_world.py checks that against the clock), so any quarter hour of a session is right whenever this runs
  const heading = live.getByText(/^Today, live as of \d\d:\d\d$/).first();
  await expect(heading).toBeVisible();
  const liveAt = (await heading.innerText()).match(/(\d\d):(\d\d)$/)!;
  const liveTime = `${liveAt[1]}:${liveAt[2]}`;
  expect(liveTime >= "09:15" && liveTime <= "15:30", "a time in the session").toBeTruthy();
  const points = Math.min(6, 1 + Math.floor((Number(liveAt[1]) * 60 + Number(liveAt[2]) - (9 * 60 + 15)) / 15));
  await expect(live.getByText("Live", { exact: true })).toBeVisible();                       // the pulsing badge, with its word
  await expect(live.getByText("Above 50-day average")).toBeVisible();
  await expect(live.getByText("Above 200-day average")).toBeVisible();
  // up to 6 points (a quarter hour apart, the last six): the day's two lines
  await expect(live.getByRole("heading", { name: "Rose and fell through the day" })).toBeVisible();
  await expect(live.getByRole("heading", { name: "Above their averages today" })).toBeVisible();
  await expect(live.locator("svg[role=img]")).toHaveCount(2);
  // the daily numbers stay, labelled as the last close; between the close and the evening's count it says when
  // today's comes ("Latest close 15 Oct · today's count comes after …"), and after the close until that count it says when
  // it is due ("Latest: 22 Oct · 23 Oct due about 18:30 IST"; CI ran at 15:40 IST and failed without it), so any wording,
  // whenever this runs
  await expect(page.getByTestId("breadth-today").getByText(/^(Last close · |Latest close |Latest: |Previous session · )/).first()).toBeVisible();
  // the Table switch has the same numbers
  await live.getByRole("button", { name: "Table" }).first().click();
  await expect(live.getByRole("table", { name: "Rose and fell through the day" }).locator("tbody tr")).toHaveCount(points);
  await live.getByRole("button", { name: "Table" }).first().click();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/breadth-live-${info.project.name}.png`, fullPage: true });
  await sane(page, errors);

  // a group with no points today: said plainly, and the last close stays
  await page.getByLabel("Group of stocks").selectOption({ label: "NIFTY Midcap 150" });
  const off = page.getByTestId("breadth-live-off");
  await expect(off.getByText(/Live prices aren't available right now/)).toBeVisible();
  await expect(off.getByText(/last close/)).toBeVisible();
  await expect(page.getByTestId("breadth-today")).toBeVisible();
  await expect(page.getByTestId("breadth-live")).toHaveCount(0);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/breadth-live-off-${info.project.name}.png`, fullPage: true });
  await sane(page, errors);

  // the US groups have no live view
  await page.getByLabel("Group of stocks").selectOption({ label: "US large caps" });
  await expect(page.getByTestId("breadth-today")).toBeVisible();
  await expect(page.getByTestId("breadth-live")).toHaveCount(0);
  await expect(page.getByTestId("breadth-live-off")).toHaveCount(0);
});

test("business updates: my stocks first, more sectors, month by month with the change on the year", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, "/invest/business-updates", "My stocks", phone ? 292 : 289);
  // (updated on purpose, Release 241: the kinds of update are a drop-down, and each table starts closed on its own row)
  const mine = page.getByTestId("biz-mine");
  await mine.getByRole("button", { name: /^My stocks/ }).click();
  const rows = mine.getByRole("table", { name: "My stocks' latest business updates" }).locator("tbody tr");
  await expect(rows).toHaveCount(3);
  await expect(rows.nth(0)).toHaveAttribute("data-company", "MARUTI");              // holdings first
  await expect(rows.nth(0)).toContainText("Holding");
  await expect(rows.nth(0)).toContainText("2,36,013 units");
  await expect(rows.nth(1)).toHaveAttribute("data-company", "TVSMOTOR");            // then the watchlist
  await expect(rows.nth(1)).toContainText("Watchlist");
  await expect(rows.nth(2)).toHaveAttribute("data-company", "JSWSTEEL");
  // a holding with nothing read is named (updated on purpose (fix9b, LIVE9B-007): by the name the stock screens give it, not its symbol)
  await expect(mine.getByText(/Not read yet: Tata Consultancy Services/)).toBeVisible();
  await expect(rows.nth(0).getByRole("link", { name: /NSE/ })).toHaveAttribute("href", /nsearchives\.nseindia\.com/);   // each figure links to its filing
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/business-updates-mine-${info.project.name}.png`, fullPage: true });

  // the sectors offered: only lists whose companies file such updates (DF-013: no cement, telecom or airline list)
  const kinds = page.getByRole("combobox", { name: "Kind of update" });
  for (const name of ["Ports and airports: traffic", "Power: capacity and generation",
    "Metals and mining: production and sales", "Retail: quarterly business updates", "Banks' and lenders' quarterly updates"]) {
    await expect(kinds.getByRole("option", { name })).toHaveCount(1);
  }
  for (const name of ["Cement: volumes", "Telecom: quarterly operating numbers"]) await expect(kinds.getByRole("option", { name })).toHaveCount(0);
  await kinds.selectOption({ label: "Metals and mining: production and sales" });
  await page.getByRole("button", { name: /^Every company's latest figure/ }).click();
  await page.getByRole("button", { name: /^Month by month/ }).click();
  await expect(page.getByRole("table", { name: "Metals and mining: production and sales", exact: true }).locator("tbody tr")).toHaveCount(2);
  // month by month: each company's own column, alphabetical, with the change on the same month a year earlier
  const cmp = page.getByTestId("biz-compare");
  const table = cmp.getByRole("table", { name: "Metals and mining: production and sales, month by month" });
  await expect(table.locator("thead th")).toHaveCount(3);
  await expect(table.locator("thead th").nth(1)).toContainText("JSW Steel");
  await expect(table.locator("thead th").nth(2)).toContainText("NMDC");
  await expect(table.locator("tbody tr")).toHaveCount(13);
  const sep = table.locator("tbody tr").first();
  await expect(sep).toContainText("Sep 2026");
  await expect(sep).toContainText("1,26,000 units");
  await expect(sep).toContainText("+23.5% on the year");
  await expect(sep.getByRole("link", { name: "1,26,000 units" }).first()).toHaveAttribute("href", /SAMPLE_2026-09\.pdf/);
  await expect(table.locator("tbody tr").last()).toContainText("Sep 2025");
  await expect(table.locator("tbody tr").last()).toContainText("no year-ago figure");
  await expect(cmp.getByText(/Each column is one company's own headline figure/)).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/business-updates-compare-${info.project.name}.png`, fullPage: true });
  await sane(page, errors);

  // a sector with nothing read says so
  await kinds.selectOption({ label: "Power: capacity and generation" });
  await expect(page.getByText("No update in this list has been read into numbers yet.")).toBeVisible();
  await expect(page.getByText("No month to compare yet")).toBeVisible();
  await sane(page, errors);
});

// (changed on purpose, site87, owner: no "Show 12 more": every row is drawn on a phone too, in a block sized to the screen; nothing to open)
async function showAllCards(page: import("@playwright/test").Page) {
  await expect(page.getByTestId("lib-show-more")).toHaveCount(0);
}
// TABLES EVERYWHERE (owner, 4 Nov: "make tables?"): the library is one table, a row a strategy (a compact card on a phone)
const libRows = (page: import("@playwright/test").Page) => page.getByRole("table", { name: "Strategies" }).locator("tbody tr:not(.k-detail-row)");

// (changed on purpose, rel106 merging lane-site115 LIVE20B-009: on a phone the library's Whose, Verdict, Sort and Market choices are in the "Filters" sheet: `sheeted` opens it, runs the step, and closes it with "Show results")
async function sheeted(page: import("@playwright/test").Page, phone: boolean, step: () => Promise<void>) {
  if (phone) { await page.getByTestId("filters-button").click(); await expect(page.getByTestId("filters-sheet")).toBeVisible(); }
  await step();
  if (phone) await page.getByRole("button", { name: "Show results" }).click();
}

test("strategy library: StratLab's own strategies, each with the verdict it earned", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, "/library", "Strategy library", phone ? 292 : 289);
  await sheeted(page, phone, async () => { await page.getByRole("radio", { name: "StratLab's own" }).click(); });
  const cards = libRows(page);
  await expect(cards.first()).toBeVisible({ timeout: 20_000 });
  await showAllCards(page);
  expect(await cards.count()).toBeGreaterThanOrEqual(10);
  for (const name of ["Stage 2 + Supertrend", "20/50 EMA cross", "RSI(2) mean reversion", "52-week breakout with ATR stop", "Bollinger squeeze breakout",
    "Opening-range breakout (intraday)", "Golden cross", "Donchian 20/10 (turtle-style)"]) {
    await expect(page.getByRole("rowheader", { name: new RegExp(`^${name.replace(/[()+/]/g, "\\$&")}`) }).first()).toBeVisible();
  }
  const first = cards.first();
  await expect(first.getByText("By StratLab", { exact: true })).toBeVisible();      // one author line: no badge beside "by" (MO-5a)
  await expect(first.locator("th b")).not.toContainText(" · ");                      // the strategy's name; where it was tested is its own column
  await expect(first.getByText(/checks passed|checks run|Lost money after costs · its checks are shown for reference|Not run/).first()).toBeVisible();
  // honest results, whatever they are, as facts about the checks (R5O-014: no "Likely a real edge"): one of the five
  const verdicts = await cards.locator(".verdict-badge, [data-verdict]").count();
  expect(verdicts + (await page.getByText(/Passed the checks|Mixed check results|Failed a robustness check|Too few trades|Lost money after costs/).count())).toBeGreaterThan(0);
  await expect(first.getByRole("button", { name: /^Copy and re-test/ })).toBeVisible();
  await expect(first.getByRole("button", { name: "Take down" })).toHaveCount(0);       // not anyone's to take down
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/library-stratlab-${info.project.name}.png`, fullPage: true });
  await sane(page, errors);
  // R15 (owner: "in everyone don't show stratlab ones"): Everyone's is what people published, none of StratLab's own.
  // R16 changed this on purpose (owner, 7 Nov: "remove the all option"): two choices, StratLab's own first and picked when the page opens
  await sheeted(page, phone, async () => {
    await page.getByRole("radio", { name: "Everyone's" }).click();
    const whose = page.getByRole("radiogroup", { name: "Whose" });
    await expect(whose.getByRole("radio")).toHaveText(["StratLab's own", "Everyone's"]);
    await expect(whose.getByRole("radio", { name: "All" })).toHaveCount(0);
  });
  await expect(page.getByText("By StratLab", { exact: true })).toHaveCount(0, { timeout: 20_000 });
  await page.reload();
  await sheeted(page, phone, async () => { await expect(page.getByRole("radio", { name: "StratLab's own" })).toBeChecked({ timeout: 30_000 }); });
  await expect(cards.first()).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText("By StratLab", { exact: true }).first()).toBeVisible();
});

test("strategy library: one table, the same facts once, sortable columns, and a market filter with samples for every market (MO-5)", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, "/library", "Strategy library", phone ? 296 : 295);
  await sheeted(page, phone, async () => { await page.getByRole("radio", { name: "StratLab's own" }).click(); });
  const cards = libRows(page);
  await expect(cards.first()).toBeVisible({ timeout: 20_000 });
  // the market filter lists only markets that have samples, each with its count, and every market the backtester reads has some
  const filter = page.getByRole("group", { name: "Market" });
  await showAllCards(page);
  const all = await cards.count();
  await sheeted(page, phone, async () => {
    await expect(filter.getByRole("button", { name: "All markets" })).toHaveAttribute("aria-pressed", "true");
    for (const m of ["India", "United States", "United Kingdom", "Europe", "Japan", "Crypto", "Forex", "Indian commodities", "Indian currency futures", "Global commodities"])
      await expect(filter.getByRole("button", { name: new RegExp(`^${m} · \\d+$`) }), m).toBeVisible();
    await filter.getByRole("button", { name: /^Japan · / }).click();
    await expect(filter.getByRole("button", { name: /^Japan · / })).toHaveAttribute("aria-pressed", "true");
  });
  await expect.poll(async () => cards.count(), { timeout: 20_000 }).toBeLessThan(all);
  for (const t of await cards.locator('td[data-label="Market"]').allTextContents()) expect(t).toMatch(/^Japan · .* candles/);
  // the columns, each figure once; the gap to buy and hold in points, once
  const table = page.getByRole("table", { name: "Strategies" });
  await expect(table.getByRole("columnheader")).toHaveText(["Strategy", "Market", /After costs/, /Buy and hold/, /vs hold \(pts\)/, /Worst fall/, /Unseen period/, /Checks/, "Actions"]);
  const card = cards.first();
  await expect(card.locator("th b")).not.toContainText(" · ");
  const text = await card.innerText();
  expect(text.match(/Behind buy and hold by/g)).toBeNull();
  expect(text.match(/Tested /g)).toBeNull();                     // the dates, the check results and the rules are in the row's details
  await card.getByRole("button", { name: /Rules and details/ }).click();
  const details = table.locator("tr.k-detail-row").first();
  await expect(details.getByTestId("lib-window")).toContainText(/^Tested \d+ \w+ \d{4} to \d+ \w+ \d{4}/);
  await expect(details.getByText("Buy when").first()).toBeVisible();
  await expect(card.getByRole("button", { name: /Rules and details/ })).toHaveAttribute("aria-expanded", "true");
  // a column's name sorts by it: highest first, again for lowest first
  if (!phone) {
    await filter.getByRole("button", { name: "All markets" }).click();
    await expect(cards.nth(2)).toBeVisible();
    const sortBtn = table.getByRole("columnheader", { name: /^After costs/ }).locator("button.k-th-sort");
    await sortBtn.click();
    await expect(table.getByRole("columnheader", { name: /^After costs/ })).toHaveAttribute("aria-sort", "descending");
    const num = (s: string) => Number(s.replace(/[−–]/g, "-").replace(/[^\d.-]/g, ""));
    const vals = (await cards.locator('td[data-label="After costs"]').allTextContents()).filter((t) => /\d/.test(t)).map(num);
    expect(vals).toEqual([...vals].sort((a, b) => b - a));
    await sortBtn.click();
    await expect(table.getByRole("columnheader", { name: /^After costs/ })).toHaveAttribute("aria-sort", "ascending");
  }
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/library-card-${info.project.name}.png`, fullPage: false });
  await sane(page, errors);
});
