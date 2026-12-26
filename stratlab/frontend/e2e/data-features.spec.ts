import { expect, test, type Page } from "@playwright/test";
import { openRow } from "./calm-kit";

// The trend scan's preset rule sets, red-flag filings across every company, US holders above 5%, and the US corporate-actions
// list, on desktop and phone. The fake world (tests/visual_server.py) holds what the evening jobs would have stored: the
// scans' matches for NIFTY 500 and the S&P 500 (worked out from made-up wavy prices), a made-up exchange list of flagged
// filings for every day of the last 45, made-up 8-K items and 13D/13G filings for the S&P 500, and dividends and splits
// read from made-up price histories. The prices move with the date, so what a scan finds changes from day to day: these
// tests check what is drawn, not which stocks happen to match today.
const ADVICE = /\b(buy|sell|accumulate|avoid|cheap|expensive|bullish|bearish|should|recommend)\b/i;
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
  for (const bad of [/\bNaN\b/, /\bundefined\b/, /\[object Object\]/, /\bInfinity\b/]) expect(text, `"${bad}" on the page`).not.toMatch(bad);
}

const user = (info: { project: { name: string } }) => (info.project.name === "phone" ? 286 : 283);
const shot = async (page: Page, name: string, info: { project: { name: string } }) => { if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}-${info.project.name}.png`, fullPage: true }); };

test("trend scan: pick a preset rule set, scan NIFTY 500 and the S&P 500, each match a dated fact", async ({ page }, info) => {
  const errors = await open(page, "/research/scan?region=IN", "Trend scan", user(info));
  const chips = page.getByRole("group", { name: "Scan rule sets", exact: true });
  for (const name of ["Stage 2 + Supertrend", "52-week high breakout", "Golden cross (50/200)", "RSI oversold bounce", "Volume surge", "Bollinger squeeze breakout", "Near 52-week low", "Pullback in an uptrend"]) {
    await expect(chips.getByRole("button", { name, exact: true })).toBeVisible();
  }
  await chips.getByRole("button", { name: "52-week high breakout", exact: true }).click();
  await expect(page).toHaveURL(/scan=high52/);
  await expect(page.getByTestId("scan-rule")).toContainText("highest high of the previous 252 trading days");
  await expect(page.getByTestId("scan-rule")).toContainText("Counts as a match when it held on any of the last 3 candles");
  const group = page.getByLabel("Group to scan");
  await group.selectOption("nifty500");
  const checked = Number(((await group.locator("option:checked").innerText()).match(/\((\d+)\)/) ?? [])[1]);
  expect(checked, "the group says how many stocks the daily read checked").toBeGreaterThan(5);
  let found = 0;
  let shotTaken = false;
  for (const name of ["52-week high breakout", "Golden cross (50/200)", "RSI oversold bounce", "Near 52-week low", "Pullback in an uptrend", "Stage 2 + Supertrend"]) {
    await chips.getByRole("button", { name, exact: true }).click();
    await page.getByRole("button", { name: "Scan", exact: true }).click();
    const st2 = name === "Stage 2 + Supertrend";
    if (st2) {                       // the same stored answer, in the layout every group's Stage 2 + Supertrend scan has (DE-003)
      await expect(page.getByRole("heading", { name: "NIFTY 500", exact: true })).toBeVisible();
    } else {
      await expect(page.getByRole("heading", { name: new RegExp(`${name.replace(/[()/]/g, ".")}: NIFTY 500`) })).toBeVisible();
    }
    await expect(page.getByText("Stocks checked").first().locator("xpath=..")).toContainText(String(checked));
    const table = page.getByRole("table", { name: st2 ? "NIFTY 500: stage and Supertrend" : new RegExp(`NIFTY 500: ${name.slice(0, 6)}`) });
    const rows = await table.locator("tbody tr").count();
    const none = await table.getByText(/No stock matches this rule right now\.|Nothing matches right now\./).count();
    found += none ? 0 : rows;
    if (!none && rows && !shotTaken) { shotTaken = true; await shot(page, "scan-india", info); }
  }
  expect(found, "some rule matches some stock").toBeGreaterThan(0);
  await sane(page, errors);

  // the S&P 500, from the committed list, on the same page
  await page.getByRole("radio", { name: "$ United States" }).click();
  await expect(page.getByLabel("Group to scan")).toContainText("S&P 500");
  await page.getByLabel("Group to scan").selectOption("sp500");
  await chips.getByRole("button", { name: "Volume surge", exact: true }).click();
  await expect(page.getByTestId("scan-rule")).toContainText("2 times");
  await chips.getByRole("button", { name: "Pullback in an uptrend", exact: true }).click();
  await page.getByRole("button", { name: "Scan", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Pullback in an uptrend: S&P 500/ })).toBeVisible();
  const us = page.getByRole("table", { name: /S&P 500: Pullback/ });
  await expect(us).toBeVisible();
  if (await us.locator("tbody tr").count() > 0 && !(await us.getByText("No stock matches").count())) {
    await expect(us.locator("tbody tr").first()).toContainText(/\$/);                      // dollars, with the date it matched on
    await expect(us.locator("tbody tr").first()).toContainText(/\d{4}/);
  }
  await shot(page, "scan-us", info);
  await sane(page, errors);
});

test("trend scan: the Stage 2 + Supertrend scan of a small group keeps its columns and its alert", async ({ page }, info) => {
  const errors = await open(page, "/research/scan?region=US&set=us_mega", "Trend scan", user(info));
  await page.getByRole("button", { name: "Scan", exact: true }).click();
  await expect(page.getByRole("table", { name: /stage and Supertrend/ })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Supertrend" })).toBeVisible();
  await expect(page.getByText("Alert me after each close")).toBeVisible();
  await page.getByRole("group", { name: "Scan rule sets", exact: true }).getByRole("button", { name: "Golden cross (50/200)", exact: true }).click();
  await expect(page.getByText("Alert me after each close")).toHaveCount(0);                  // the alert belongs to ST S2 only
  await page.getByRole("button", { name: "Scan", exact: true }).click();
  await expect(page.getByRole("heading", { name: /Golden cross \(50\/200\): 20 of the largest US companies/ })).toBeVisible();
  await expect(page.getByText("Stocks checked").first()).toBeVisible();
  await sane(page, errors);
});

// (updated on purpose, web246: each kind of flag week by week is the page, the list a row under it; the flag chips are the Kind drop-down, the date chips Dates, whose
// "Pick dates" is "Custom…"; the counts are said under the title)
test("red flags across every company: newest first, paged, filtered by type and dates, India and the US", async ({ page }, info) => {
  const errors = await open(page, "/research/filings?view=all&region=IN&open=filings", "Red flags across companies", user(info));
  const table = page.getByRole("table", { name: "Red-flag filings, newest first" });
  await expect(table.locator("tbody tr")).toHaveCount(25);
  const dates = await table.locator("tbody tr td:first-child").allInnerTexts();
  const ms = dates.map((d) => new Date(d.replace(/^Filed\s*/, "").replace(/\s+/g, " ").trim()).getTime());
  expect(ms.every(Number.isFinite), "each row has its day").toBe(true);
  expect(ms, "newest first").toEqual([...ms].sort((a, b) => b - a));
  // (changed on purpose, site87, owner: "double scrolls, then next page, worst UI": no Next page; the next 25 load on their own as the reader
  // nears the end of the block, which says "Loaded N of M")
  await expect(page.getByTestId("k-loaded")).toContainText(/Loaded 25 of \d/);
  await expect(page.getByRole("button", { name: /Next →|← Previous/ })).toHaveCount(0);
  await shot(page, "redflags-india", info);

  // a kind: every row is that flag, and the count beside its name matches the one under the title
  const kinds = page.getByTestId("filings-kinds"), said = page.getByTestId("filings-count");
  const pickKind = async (name: RegExp): Promise<number> => {
    await kinds.locator("summary").click();
    const box = kinds.locator("label", { hasText: name });
    const n = Number((await box.innerText()).match(/\((\d+)\)\s*$/)![1]);
    await box.click();
    await page.keyboard.press("Escape");
    return n;
  };
  const count = async () => Number((await said.innerText()).replace(/\D.*/s, "").replace(/,/g, ""));
  const every = await count();
  const n = await pickKind(/^Auditor resigned/);
  await expect(page).toHaveURL(/flag=auditor_resign/);
  await expect(said).toHaveText(new RegExp(`^${n} filings? from`));
  for (const label of await table.locator("tbody tr td:nth-child(3)").allInnerTexts()) expect(label).toContain("Auditor resigned");
  // the picture holds what the list does: that kind alone, its weeks adding up to it
  const rows = page.getByTestId("heat-weeks").locator("tbody tr");
  // its dates: none cut by the picture's edge, none on another, at any width
  const dates = await page.getByTestId("heat-weeks").evaluate((e) => ({ from: e.getBoundingClientRect().left, at: Array.from(e.querySelectorAll("tfoot span")).map((x) => x.getBoundingClientRect()).filter((b) => b.width > 0).map((b) => [b.left, b.right]) }));
  expect(dates.at.length).toBeGreaterThan(1);
  dates.at.forEach(([l], k) => expect(l).toBeGreaterThanOrEqual(k ? dates.at[k - 1][1] + 4 : dates.from - 0.5));
  await expect(rows).toHaveCount(1);
  const squares = (await rows.first().locator("td button").allInnerTexts()).map(Number);
  expect(squares.reduce((a, b) => a + b, 0)).toBe(n);
  // dates: the last 7 days holds fewer than the 90 days did
  await page.getByTestId("filter-bar").getByRole("button", { name: "Clear", exact: true }).click();
  await expect(async () => { expect(await count()).toBe(every); }).toPass({ timeout: 10_000 });
  await page.getByRole("combobox", { name: "Dates" }).selectOption("7");
  await expect(page).toHaveURL(/range=7/);
  await expect(async () => { expect(await count()).toBeLessThan(every); }).toPass({ timeout: 10_000 });
  // picking dates, and finding a company
  await page.getByRole("combobox", { name: "Dates" }).selectOption("custom");
  await page.getByRole("textbox", { name: /^Dates, from/ }).fill("1 Oct 2026");
  await page.getByRole("textbox", { name: /^Dates, to/ }).fill("10 Oct 2026");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/range=custom/);
  await expect(page).toHaveURL(/frm=2026-10-01/);
  await expect(said).toContainText("1 Oct 2026 to 10 Oct 2026");
  await page.getByLabel("Find a company").fill("tcs");
  await expect(async () => { for (const c of await table.locator("tbody tr th").allInnerTexts()) expect(c).toContain("TCS"); }).toPass({ timeout: 10_000 });
  await sane(page, errors);

  // the US: 8-K items, from the SEC
  await page.getByRole("radio", { name: "US", exact: true }).click();
  await expect(page.getByText("Form 8-K", { exact: false }).filter({ visible: true }).first()).toBeVisible();
  await expect(table.locator("tbody tr").first()).toContainText(/Item \d\.\d\d/);
  const usN = await pickKind(/^Change of auditor/);
  await expect(said).toHaveText(new RegExp(`^${usN} filings? from`));
  for (const label of await table.locator("tbody tr td:nth-child(3)").allInnerTexts()) expect(label).toContain("Change of auditor");
  await openRow(page, "made");
  await expect(page.locator("#made")).toContainText(/S&P 500.*Read through/s);
  await shot(page, "redflags-us", info);
  await sane(page, errors);
});

test("web246: a square of the red flags' picture says its filings and shows them in the list", async ({ page }, info) => {
  const errors = await open(page, "/research/filings?view=all&region=IN", "Red flags across companies", user(info));
  const pic = page.getByTestId("heat-weeks"), row = pic.locator("tbody tr").first(), name = (await row.locator("th").innerText()).trim();
  const square = row.locator("td button").last(), n = Number(await square.innerText());
  await square.click();
  const says = page.getByTestId("filings-cell");
  await expect(says).toContainText(name);
  await expect(says).toContainText(new RegExp(`${n} filings? from \\d+ compan`));
  await says.getByRole("button", { name: /in the list/ }).click();
  await expect(page.getByTestId("filings-count")).toHaveText(new RegExp(`^${n} filings? from`));
  await expect(page.getByRole("table", { name: "Red-flag filings, newest first" }).locator("tbody tr")).toHaveCount(n);
  // the arrow keys walk the squares, one stop for the whole picture
  await page.getByTestId("filter-bar").getByRole("button", { name: "Clear", exact: true }).click();
  await expect(pic.locator("tbody tr")).not.toHaveCount(1);
  await expect(pic.locator("button[tabindex='0']")).toHaveCount(1);
  await pic.locator("button[tabindex='0']").focus();
  await page.keyboard.press("ArrowLeft");
  await expect(pic.locator("button[tabindex='0']")).toBeFocused();
  // sectors, sizes and companies as the rows
  await page.getByRole("combobox", { name: "Rows" }).selectOption("company");
  await expect(pic.locator("tbody tr", { hasText: /Tata Consultancy/ })).toHaveCount(1);
  await page.getByRole("combobox", { name: "Columns", exact: true }).selectOption("month");
  await expect(page.getByRole("heading", { name: "Each company, month by month" })).toBeVisible();
  await sane(page, errors);
});

test("red flags: your stocks in the US read the same stored list", async ({ page }, info) => {
  const errors = await open(page, "/research/filings?region=US&view=mine", "Filings and red flags", user(info));
  await expect(page.getByText(/No United States stocks yet|compan(y|ies) of yours/).first()).toBeVisible();
  // one name for the tab in both markets (DE-036), the same words as every page's switch (owner, 5 Nov: every company is the default)
  await expect(page.getByRole("radio", { name: "My stocks" })).toBeChecked();
  await sane(page, errors);
});

test("US holders above 5%: the latest 13D and 13G filings, by company and by kind", async ({ page }, info) => {
  const errors = await open(page, "/invest/holders?region=US", "Holders above 5%", user(info));
  // (changed on purpose, web246: the filings by month are drawn first; the table is the first row of "The figures behind it", the count one line)
  await openRow(page, "filings");
  const table = page.getByRole("table", { name: "13D and 13G filings, newest first" });
  await expect(table.locator("tbody tr").first()).toBeVisible();
  await expect(table.locator("tbody tr").first()).toContainText(/Schedule 13[DG]/);
  await expect(table.locator("tbody tr").first()).toContainText(/\d+\.\d\d%/);
  await expect(page.getByRole("columnheader", { name: "Share of the class" })).toBeVisible();
  const heading = page.getByTestId("us-holders-count").filter({ hasText: /\d+ filings? across companies/ });
  const total = Number((await heading.innerText()).replace(/\D.*/, "").replace(/,/g, ""));
  await shot(page, "holders-us", info);
  await page.getByLabel("Kind of filing", { exact: true }).selectOption({ label: "13D · active" });
  await expect(page).toHaveURL(/form=13D/);
  await expect(async () => {
    const t = Number((await heading.innerText()).replace(/\D.*/, "").replace(/,/g, ""));
    expect(t).toBeGreaterThan(0);
    expect(t).toBeLessThan(total);
    for (const f of await table.locator("tbody tr td:nth-child(5)").allInnerTexts()) expect(f).toContain("Schedule 13D");
  }).toPass({ timeout: 10_000 });
  await page.getByLabel("Kind of filing", { exact: true }).selectOption({ label: "13D and 13G" });
  await expect(page).not.toHaveURL(/form=/);
  await expect(table.locator("tbody tr").first()).toBeVisible();
  // one company
  const first = (await table.locator("tbody tr th").first().innerText()).split("\n")[0].trim();
  await page.goto(`/invest/holders?region=US&symbol=${encodeURIComponent(first)}`);
  await expect(page.getByTestId("us-holders-count")).toContainText(`for ${first}.`);
  await openRow(page, "filings");
  for (const c of await table.locator("tbody tr th").allInnerTexts()) expect(c).toContain(first);
  await sane(page, errors);
  // a holder across companies, not a company of that name (DF-018)
  await page.goto("/invest/holders?region=US");
  await expect(page.getByRole("heading", { name: "US holders above 5%: S&P 500 companies" })).toBeVisible();
  await page.getByRole("searchbox", { name: "Holder's name" }).fill("zzzz nobody");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page).toHaveURL(/holder=zzzz/);
  await expect(page.getByTestId("us-holders-count")).toContainText("0 filings across companies by holders named like");
  // India is still the shareholding-pattern search
  await page.getByRole("radio", { name: "India" }).click();
  await expect(page.getByRole("heading", { name: "Named holders", exact: true })).toBeVisible();
});

test("US corporate actions: every company's dividends and splits for the last four weeks, with the source's limit in the (i)", async ({ page }, info) => {
  // (changed on purpose, Release 241, the calm rule: what has gone ex is a tab under the picture)
  const errors = await open(page, "/research/corporate-actions?region=US&scope=all", "How these figures are made", user(info));
  const fold = page.getByTestId("behind-gone");
  await openRow(page, "gone");
  await expect(fold).toHaveAccessibleName("Last four weeks");
  await expect(fold).toContainText("MSFT");
  await expect(fold).toContainText("Dividend");
  await expect(fold).toContainText(/\$\d+\.\d+/);                 // a dividend's amount, in its own column
  await expect(fold).toContainText("Split");
  await expect(fold).toContainText("10 for 1");
  await page.getByRole("button", { name: "About the US list" }).click();
  await expect(page.getByText(/price history/).first()).toBeVisible();
  await expect(page.getByText(/companies read/).first()).toBeVisible();
  await shot(page, "corp-actions-us", info);
  await sane(page, errors);
});
