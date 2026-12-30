import { readFileSync } from "node:fs";
import { expect, test, type Locator, type Page } from "@playwright/test";
import { cardOf, openRow, rowCount } from "./calm-kit";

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

test("6 IPOs: each stage under its heading with its count, every name, bar and circle opening its own page, Custom in the filters, the alert by its name", async ({ page }, info) => {
  test.setTimeout(150_000);
  const phone = info.project.name === "phone";
  const errors = await open(page, "/invest/ipos?m=IN", basic(phone));
  const pic = page.getByTestId("ipo-picture"), behind = page.getByTestId("behind");
  await expect(pic).toBeVisible({ timeout: 30_000 });
  // the stages, each with its count: the count is the rows drawn under its heading, and the same in the control and in the closed tables
  const stage = phone ? pick(page, "Stage") : page.getByRole("radiogroup", { name: "Stage" });
  const names = phone ? await stage.locator("option").allInnerTexts() : await stage.getByRole("radio").allInnerTexts();
  const held = Object.fromEntries(names.map((t) => [t.replace(/ \d+$/, ""), Number(t.match(/\d+$/)![0])]));
  expect(Object.keys(held)).toEqual(["All", "Upcoming", "Open now", "Closed", "Listed"]);
  expect(held.Upcoming + held["Open now"] + held.Closed + held.Listed).toBe(held.All);
  for (const [part, name, row] of [["upcoming", "Upcoming", "Upcoming"], ["open", "Open now", "Open now"], ["closed", "Closed", "Closed, waiting to list"]] as const) {
    await expect(pic.locator(`[data-part=${part}] h2`)).toHaveText(`${row} ${held[name]}`);
    await expect(pic.locator(`[data-part=${part}] .ipo-rows > li`)).toHaveCount(held[name]);
    await expect(rowCount(page, part)).toHaveText(String(held[name]));
  }
  const newest = pic.getByTestId("ipo-newest").locator(".ipo-rows > li");
  await expect(newest).toHaveCount(held.Listed);
  await expect(rowCount(page, "listed")).toHaveText(String(held.Listed));
  const placed = await circles(pic.getByTestId("ipo-spread"));
  expect(placed).toBeGreaterThan(1);
  // (30 Dec 2026, IPOs as approved: the sentence is the part's own title now)
  await expect(pic.getByTestId("ipo-since").getByRole("heading")).toContainText(`of ${placed} trade above their issue price`);      // the sentence counts the circles, and says where the rest are
  if (placed < held.Listed) await expect(pic.getByTestId("ipo-since-line")).toContainText(`The other ${held.Listed - placed} ha`);
  await expect(pic.locator('[data-row="in-bonfig"]')).toContainText("46x");
  if (!phone) {
    await pic.locator('[data-row="in-bonfig"]').hover();
    await expect(pic.locator('[data-row="in-bonfig"] .viz-tip')).toContainText("smallest bid ₹14,650");
  }
  // a bar opens the issue's page, a circle opens it (on a phone the first press says its figures), a name opens it
  const back = async () => { await page.goBack(); await expect(pic).toBeVisible({ timeout: 30_000 }); };
  const bar1 = pic.locator('[data-row="in-bonfig"] .ipo-run');
  if (phone) await bar1.tap({ force: true }); else await bar1.click({ force: true });
  await expect(page).toHaveURL(/\/invest\/ipos\/in-bonfig$/); await back();
  const dot = pic.locator('[data-id="in-tonbo"] circle').first();
  if (phone) await dot.tap(); else await dot.hover();
  await expect(pic.getByTestId("ipo-spread").locator(".viz-tip")).toContainText("+62.1% on the issue price now");
  if (phone) { await expect(pic.getByTestId("ipo-spread").locator(".viz-tip")).toContainText("Press it again for its page"); await dot.tap(); } else await dot.click();
  await expect(page).toHaveURL(/\/invest\/ipos\/in-tonbo$/); await back();
  await newest.first().getByRole("link").click();
  await expect(page).toHaveURL(/\/invest\/ipos\/in-/); await back();
  // what is open for bidding is always shown; another stage is a tab, with its columns to pick, its download, and stays in the address
  await expect(page.locator("#open")).toHaveAttribute("data-open", "");
  await openRow(page, "listed");
  await expect(page.locator("[data-ipo=in-tonbo]").filter({ visible: true }).first()).toContainText("₹1,160");
  await expect(page).toHaveURL(/open=listed/);
  await expect(cardOf(page, "listed").getByRole("button", { name: /Download CSV/ }).first()).toBeVisible();
  await expect(behind.locator("#listed").getByTestId("column-pick")).toBeVisible();
  await openRow(page, "made"); await openRow(page, "filed"); await openRow(page, "aside");
  for (const id of ["ipo-withdrawn", "ipo-social"]) await expect(page.getByTestId(id)).toBeVisible();
  await expect(page.getByTestId("ipo-note")).toContainText("Facts, not advice");
  // a filter moves the picture, the counts and the table together, stands in the address with a chip, and Clear takes it off
  await bar(page).getByRole("button", { name: /^More filters/ }).click();
  await pick(page, "Since listing").selectOption("below");
  await expect(page.locator("tr[data-ipo=in-tonbo], [data-row=in-tonbo], [data-id=in-tonbo]")).toHaveCount(0);
  await expect(newest.filter({ hasText: "Zetwerk" })).toHaveCount(1);
  await expect(page).toHaveURL(/since=below/);
  await expect(rowCount(page, "listed")).toHaveText(String(await newest.count()));
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear" }).click();
  await expect(newest).toHaveCount(held.Listed);
  // Custom: any size within what the lists hold; one outside it is answered in words and never changed
  await pick(page, "Issue size").selectOption("custom");
  const size = page.getByRole("form", { name: "Issue size, custom" });
  await size.getByRole("textbox").first().fill("9000000");
  await size.getByRole("button", { name: "Apply" }).click();
  await expect(size.getByRole("alert")).toContainText("The largest here is ");
  await size.getByRole("textbox").first().fill("300");
  await size.getByRole("button", { name: "Apply" }).click();
  await expect(page.getByTestId("filter-chips")).toContainText("₹300 cr or more");
  await expect(page).toHaveURL(/size=c(%3A|:)300/);
  await page.getByTestId("filter-chips").getByRole("button", { name: "Remove Issue size" }).click();
  await page.getByTestId("ipo-find").fill("bonfig");
  await expect(pic.locator(".ipo-rows > li")).toHaveCount(1);
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear" }).click();
  // one stage alone
  if (phone) await stage.selectOption("closed"); else await page.getByRole("radiogroup", { name: "Stage" }).getByRole("radio", { name: /^Closed/ }).click();
  await expect(pic.locator(".ipo-rows > li")).toHaveCount(held.Closed);
  await expect(page).toHaveURL(/t=closed/);
  // the board is kept for the next visit; the search and the stage are not
  await pick(page, "Board").selectOption("sme");
  await page.goto("/invest/ipos?m=IN");
  await expect(pick(page, "Board")).toHaveValue("sme", { timeout: 30_000 });
  await expect(pic.locator(".ipo-rows > li").filter({ hasNotText: "SME" })).toHaveCount(0);
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear" }).click();
  // the alert, by its name, its settings in the box under the button
  await expect(page.getByTestId("ipo-alert-link")).toHaveText(/IPO alert/);
  await page.getByTestId("ipo-alert-link").click();
  await expect(page.getByTestId("ipo-alerts")).toContainText("Message me when an IPO I picked below does something");
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("ipo-alerts")).toHaveCount(0);
  await sane(page, errors);
  await page.getByRole("radiogroup", { name: "Market" }).getByRole("radio", { name: "US" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("expected to price");
  await expect(page.getByTestId("ipo-us-note")).toBeVisible();
  await expect(pick(page, "Board")).toHaveCount(0);
  await sane(page, errors);
});

test("7 Calendar: a cell a day with every date in it, the filters on the picture and the table, company calls, a week to eight or any two days", async ({ page }, info) => {
  test.setTimeout(120_000);
  const phone = info.project.name === "phone";
  const errors = await open(page, "/calendar?show=all", basic(phone));
  // (changed on purpose, 30 Dec 2026, the approved Calendar, picture 48: a day is a box with its count and first lines, the day pressed is read whole under them, and every date
  // is one table a switch away)
  const pic = page.getByTestId("cal-weeks"), under = page.getByTestId("cal-under"), table = page.getByTestId("cal-all"), one = page.getByTestId("cal-day");
  const every = () => under.getByRole("radio", { name: /^All / }).click(), days = pic.locator(".cal-day");
  // a date in the day's own list: its name and its words
  const names = one.locator(".kb-words > b, .day-words b");
  await expect(pic).toBeVisible({ timeout: 30_000 });
  const total = async () => Number((await page.getByTestId("cal-count").innerText()).match(/^[\d,]+/)![0].replace(/,/g, ""));
  const inPicture = async () => (await pic.locator(".cal-n").allInnerTexts()).reduce((n, t) => n + Number(t.replace(/,/g, "")), 0);
  expect(await total()).toBeGreaterThan(3);
  expect(await inPicture(), "the cells hold every date the page counts").toBe(await total());
  expect(await pic.locator(".cal-day").count()).toBeGreaterThanOrEqual(10);
  // (30 Dec 2026: the words beside a card's title stand after the heading, on its line, not inside it)
  // the day pressed is read whole: as many dates as its box says, each a link to its own page with its words
  const busiest = await days.evaluateAll((els) => { const n = els.map((e) => Number(e.querySelector(".cal-n")?.textContent?.replace(/,/g, "") ?? 0)); return n.indexOf(Math.max(...n)); });
  await days.nth(busiest).click();
  await expect(days.nth(busiest)).toHaveAttribute("aria-pressed", "true");
  const most = Number((await days.nth(busiest).locator(".cal-n").innerText()).replace(/,/g, ""));
  await expect(names).toHaveCount(most, { timeout: 30_000 });
  await expect(one.getByRole("link").first()).toHaveAttribute("href", /^\//);
  expect(await names.evaluateAll((els) => els.filter((e) => e.scrollWidth > e.clientWidth + 1).length), "no name is cut").toBe(0);
  await expect(under.locator(".k-card-titlerow")).toContainText(`${most.toLocaleString("en-IN")} date`);
  // every date as one table, with its download, and a filter moves both
  await every();
  await expect(table).toBeVisible();
  await expect(under.getByRole("button", { name: /CSV/ })).toBeVisible();
  await expect(under.locator(".k-card-titlerow")).toContainText((await total()).toLocaleString("en-IN"));
  const before = await total();
  await expect(page.getByRole("heading", { level: 1, name: "The next two weeks" })).toBeVisible();
  await pick(page, "Days").selectOption("4");
  await expect(page.getByRole("heading", { level: 1, name: "The next four weeks" })).toBeVisible();
  await expect(pic).toBeVisible({ timeout: 30_000 });
  expect(await total()).toBeGreaterThanOrEqual(before);
  await expect(page).toHaveURL(/span=4/);
  const name = (await table.getByRole("link").first().innerText()).split(" ").slice(0, 2).join(" ");
  // (changed on purpose, 30 Dec 2026: on a phone the Calendar's row is one row, so its search waits with the other filters while it is empty)
  const fold = page.getByTestId("filters-fold"); if (await fold.count() && await fold.getAttribute("aria-expanded") === "false") await fold.click();
  await page.getByTestId("cal-find").fill(name);
  await expect.poll(async () => { const all = await table.getByRole("link").allInnerTexts(); return all.length > 0 && all.every((t) => t.includes(name.split(" ")[0])); }, { timeout: 20_000 }).toBe(true);
  await expect(table).toContainText(name);
  await expect.poll(total).toBeLessThan(before + 1);
  const clear = () => page.getByTestId("filter-chips").getByRole("button", { name: "Clear" }).click();
  await clear();
  await expect(page).not.toHaveURL(/span=4|q=/);
  await expect(pic).toBeVisible({ timeout: 30_000 });
  // two days typed: the picture covers those days and no others
  const start = Date.parse(`${await pic.locator(".cal-day").first().getAttribute("data-day")}T00:00:00Z`);       // the world's own days, not this machine's
  const iso = (n: number) => new Date(start + n * 864e5).toISOString().slice(0, 10), shown = (d: string) => d.split("-").reverse().join("/");
  await pick(page, "Days").selectOption("custom");
  const two = page.getByRole("form", { name: "Days, custom" });
  const boxes = two.locator("input");
  const put = async (k: number, d: string) => { const type = await boxes.nth(k).getAttribute("type"); await boxes.nth(k).fill(type === "date" ? d : shown(d)); await boxes.nth(k).blur(); };
  await put(0, iso(3)); await put(1, iso(400));
  await two.getByRole("button", { name: "Apply" }).click();
  await expect(two.getByRole("alert")).toContainText("Pick a day up to");
  await put(1, iso(12));
  await two.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(new RegExp(`span=c(%3A|:)${iso(3)}\\.\\.${iso(12)}`));
  await expect(pic).toBeVisible({ timeout: 30_000 });
  expect((await pic.locator(".cal-day").evaluateAll((els) => els.map((e) => (e as HTMLElement).dataset.day!))).every((d) => d >= iso(3) && d <= iso(12))).toBe(true);
  expect(await inPicture()).toBe(await total());
  await clear();
  await expect(pic).toBeVisible({ timeout: 30_000 });
  // one kind of several, and Clear puts them all back
  await page.getByTestId("cal-kinds").locator("summary").click();
  await page.getByTestId("cal-kinds").getByLabel("IPOs").check();
  await expect.poll(async () => [...new Set(await pic.locator(".cal-bar > i").evaluateAll((els) => els.map((e) => (e as HTMLElement).dataset.tint)))]).toEqual(["purple"]);
  await expect(page.getByTestId("filter-chips")).toContainText("IPOs");
  await page.keyboard.press("Escape");
  await clear();
  await expect(pic).toBeVisible({ timeout: 30_000 });
  await pick(page, "Company size").selectOption("large,mid");
  await expect(page).toHaveURL(/size=large%2Cmid/);
  await expect(page.getByTestId("cal-count")).toContainText("narrow the companies'", { timeout: 30_000 });
  await clear();
  // company calls are a kind of date of their own
  if (phone) await pick(page, "Which dates").selectOption("calls"); else await page.getByRole("group", { name: "Which dates" }).getByRole("button", { name: "Company calls" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Company calls" })).toBeVisible();
  await expect(page.getByTestId("cal-count").getByRole("link", { name: "Earnings calls" })).toBeVisible({ timeout: 30_000 });
  await sane(page, errors);
  await page.getByTestId("cal-phone").click();
  await expect(page.locator("#feed")).toBeInViewport({ timeout: 30_000 });
  // the US
  await page.goto("/calendar?show=all");
  await page.getByRole("radio", { name: "US", exact: true }).click();
  await expect(pic).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("viz-key")).not.toContainText("calls");
  await sane(page, errors);
});

test("23 Dividends and splits: every action on its ex-date with its exact terms, the tables closed with whole files, any two days, one company's whole record", async ({ page, request }, info) => {
  test.setTimeout(150_000);
  const phone = info.project.name === "phone", who = basic(phone), headers = { Authorization: `Bearer load-${who}` };
  const errors = await open(page, "/research/corporate-actions?region=IN&scope=all", who);
  const pic = page.getByTestId("actions-picture"), line = page.getByTestId("actions-line"), title = page.getByRole("heading", { level: 1 });
  await expect(pic).toBeVisible({ timeout: 30_000 });
  const truth = await (await request.get(`${API}/research/corp-actions?region=IN&scope=all`, { headers })).json();
  await expect(title).toHaveText(`${truth.ahead_total} ex-date${truth.ahead_total === 1 ? "" : "s"} ahead, ${truth.recent_total || "none"} just gone`);
  await expect(line).toHaveAttribute("data-n", String(truth.ahead_total + truth.recent_total));
  // (changed on purpose, the redesign, picture 93, 30 Dec 2026: a box a day; the marks still come to every action, and a day pressed lists its companies)
  expect((await line.locator("i[data-n]").evaluateAll((els) => els.map((e) => Number(e.getAttribute("data-n"))))).reduce((a, b) => a + b, 0)).toBe(truth.ahead_total + truth.recent_total);
  await line.getByRole("button").first().click();
  await expect(line.getByRole("status").getByRole("link").first()).toBeVisible();
  await line.getByRole("button").first().click();
  await expect(page.getByTestId("act-cards").locator("[data-id]")).toHaveCount(truth.ahead.length);
  for (const r of truth.ahead.slice(0, 4)) await expect(page.getByTestId("act-cards")).toContainText(r.text);       // the terms in the server's own words, never rounded
  // what is coming is always open and what has gone is a tab, each with its count; each row has the exact figure
  const ahead = page.getByTestId("behind-ahead"), gone = page.getByTestId("behind-gone");
  await expect(rowCount(page, "ahead")).toHaveText(String(truth.ahead_total));
  await expect(rowCount(page, "gone")).toHaveText(String(truth.recent_total));
  await expect(ahead).toHaveAttribute("data-open", "");
  await openRow(page, "gone");
  await expect(gone).toHaveAccessibleName("Last two weeks");
  for (const [box, rows] of [[ahead, truth.ahead], [gone, truth.recent]] as const) for (const r of rows.slice(0, 4)) await expect(box).toContainText(r.amount ? (Number.isInteger(r.amount) ? String(r.amount) : r.amount.toFixed(2)) : r.symbol);
  await expect(page.getByTestId("actions-prices")).toContainText("The yield is one payment over the price now");
  await page.getByRole("button", { name: /^How these figures are made/ }).click();
  await expect(page.getByText(/The ex-date is the first day the shares trade without the entitlement/)).toBeVisible();
  // the alert's setting is in the box under its button
  await page.getByTestId("corp-alert").click();
  await expect(page.getByRole("checkbox", { name: /Message me when my stocks announce/ })).toBeVisible();
  await page.keyboard.press("Escape");
  for (const f of ["Kind", "Day", "Company size", "Sector"]) await expect(pick(page, f, bar(page))).toBeVisible();
  await expect(pick(page, "Order by")).toBeVisible();
  await page.getByRole("button", { name: "More filters" }).click();
  for (const f of ["Index", "F&O", "This payment's yield"]) await expect(pick(page, f)).toBeVisible();
  await page.keyboard.press("Escape");
  // a filter moves the picture and the tables together, stands in the address and as a chip, and Clear takes it off
  await pick(page, "Kind").selectOption("bonus");
  await expect(page).toHaveURL(/kind=bonus/);
  const n = [...truth.ahead, ...truth.recent].filter((r: { kind: string }) => r.kind === "bonus").length;
  await expect(line).toHaveAttribute("data-n", String(n));
  await expect(page.getByTestId("actions-count")).toContainText(`${n} of ${truth.total} actions shown`);
  await expect(page.getByTestId("filter-chips")).toContainText("Bonus issues");
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear" }).click();
  await expect(line).toHaveAttribute("data-n", String(truth.ahead_total + truth.recent_total));
  // any two days: the server keeps those and no others
  await page.goto(`/research/corporate-actions?region=IN&scope=all&open=ahead&on=c:${truth.today}..${truth.holds.to}`);
  await expect(line).toHaveAttribute("data-n", String(truth.ahead_total), { timeout: 30_000 });
  await expect(page.getByTestId("filter-chips")).toContainText("Day");
  await page.goto("/research/corporate-actions?region=IN&scope=all&open=ahead&on=");
  await expect(pic).toBeVisible({ timeout: 30_000 });
  // the columns a person picks are the columns shown
  await page.getByTestId("column-pick").first().locator("summary").click();
  await page.getByRole("checkbox", { name: "As filed" }).check();
  await page.getByRole("checkbox", { name: "Market value" }).uncheck();
  await page.keyboard.press("Escape");
  if (!phone) {
    const table = ahead.getByRole("table");
    await expect(table.getByRole("columnheader").filter({ hasText: "As filed" })).toBeVisible();
    await expect(table.getByRole("columnheader").filter({ hasText: "Market value" })).toHaveCount(0);
  }
  // one file with every action, ahead and gone, each with its symbol, ex-date and amount as a number
  const lines = async (press: () => Promise<void>) => { const [file] = await Promise.all([page.waitForEvent("download"), press()]); return readFileSync(await file.path(), "utf8").replace(/^\uFEFF/, "").trim().split(/\r?\n/); };
  const text = await lines(() => page.getByTestId("actions-all-csv").click());
  expect(text[0]).toContain("Ex-date"); expect(text[0]).toContain("Amount a share");
  expect(text.length - 1).toBe(truth.ahead_total + truth.recent_total);
  for (const r of truth.ahead.slice(0, 5)) expect(text.some((l) => l.includes(r.ex_date) && l.includes(r.symbol) && (!r.amount || l.includes(`,${r.amount},`))), r.id).toBeTruthy();
  expect((await lines(() => cardOf(page, "ahead").getByRole("button", { name: /Download CSV/ }).click())).length - 1).toBe(truth.ahead_total);
  await sane(page, errors);
  // one company's whole record: the server's own list, a financial year of it, and its file
  await page.goto("/research/corporate-actions?region=IN&scope=all&open=record");
  const box = page.getByTestId("behind-record");
  await expect(box).toContainText("Pick a company", { timeout: 30_000 });
  const typed = box.getByRole("combobox", { name: "Company" });
  await typed.fill("TCS"); await page.getByRole("option", { name: /TCS/ }).first().click();
  await expect(page).toHaveURL(/co=TCS/);
  const one = await (await request.get(`${API}/research/corp-actions/IN/TCS?whole=true`, { headers })).json(), all = [...one.ahead, ...one.past];
  await expect(rowCount(page, "record")).toHaveText(String(all.length), { timeout: 30_000 });
  const paid = all.filter((r: { kind: string; amount: number }) => r.kind === "dividend" && r.amount), sum = paid.reduce((t: number, r: { amount: number }) => t + r.amount, 0);
  await expect(page.getByTestId("record-sum")).toContainText(`${paid.length} dividend`);
  await expect(page.getByTestId("record-sum")).toContainText(`₹${sum.toFixed(2)}`);
  const file = await lines(() => cardOf(page, "record").getByRole("button", { name: /Download CSV/ }).click());
  expect(file.length - 1).toBe(all.length);
  for (const r of all.slice(0, 5)) expect(file.some((l) => l.startsWith(r.ex_date) && l.includes("TCS")), r.id).toBeTruthy();
  const year = pick(page, "Financial year"), newest = await year.locator("option").nth(1).getAttribute("value");
  await year.selectOption(newest!);
  await expect(page.getByTestId("record-sum")).toContainText(`of ${all.length} actions shown`);
  await sane(page, errors);
  await page.goto("/research/corporate-actions?scope=all");
  await page.getByRole("radio", { name: "US", exact: true }).click();
  await expect(pic).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "More filters" }).click();
  await expect(pick(page, "F&O")).toHaveCount(0);
  await sane(page, errors);
});

test("8 Mutual funds: each fund against its own index, the list closed until opened, every filter with a typed value, sorted over the whole list, columns and file", async ({ page, request }, info) => {
  test.setTimeout(120_000);
  const phone = info.project.name === "phone", who = basic(phone);
  const errors = await open(page, "/invest/funds", who);
  const pic = page.getByTestId("funds-picture"), title = page.getByRole("heading", { level: 1 }), row = page.getByTestId("behind-funds"), chips = page.getByTestId("filter-chips");
  const table = page.getByRole("table", { name: "Mutual funds" }), rows = table.locator("[data-fund]");
  await expect(pic).toBeVisible({ timeout: 30_000 });
  const read = async (qs: string) => (await request.get(`${API}/invest/funds?${qs}`, { headers: { Authorization: `Bearer load-${who}` } })).json();
  const flexi = await read("sub=Flexi Cap");
  const heading = async (d: { against: Record<string, { ahead: number; of: number }> }, y: string) => expect(title).toHaveText(d.against[y].of ? `${d.against[y].ahead} of ${d.against[y].of} flexi cap funds beat their index` : /^No flexi cap fund/);
  await heading(flexi, "5");
  await expect.poll(() => circles(pic.getByTestId("spread"))).toBe(flexi.against["5"].of);
  await expect(row.locator(".behind-n")).toHaveText(String(flexi.total));
  await pick(page, "Over").selectOption("1");
  await expect(page).toHaveURL(/years=1/);
  await heading(flexi, "1");
  await expect.poll(() => circles(pic.getByTestId("spread"))).toBe(flexi.against["1"].of);
  // the list, always open: the figures with the index beside them, the riskometer, the notes
  await expect(rows).toHaveCount(flexi.total);
  await expect(rows.first()).toContainText(/index [+−]/);
  await expect(table).toContainText("Very High");
  await page.getByRole("button", { name: /^How these figures are made/ }).click();
  await expect(page.getByText(/Returns are the direct plan's; a regular plan returns less/)).toBeVisible();
  // the filters, on the picture, the title and the list together
  await pick(page, "Against its index").selectOption("ahead");
  const ahead = await read("sub=Flexi Cap&against=ahead&years=1");
  await expect(rows).toHaveCount(ahead.total);
  await expect(title).toHaveText(`${ahead.total} flexi cap ${ahead.total === 1 ? "fund beat its" : "funds beat their"} index`);
  await expect.poll(() => circles(pic.getByTestId("spread"))).toBe(ahead.total);
  await expect(chips).toContainText("Ahead");
  await chips.getByRole("button", { name: "Clear" }).click();
  await expect(rows).toHaveCount(flexi.total);
  // any two figures: the largest fund's own size and above leaves it alone, and one past the largest is explained, not changed
  const sizes = flexi.rows.map((r: { aum_cr: number }) => r.aum_cr).sort((a: number, b: number) => b - a), least = Math.floor(sizes[1]) + 1;
  await pick(page, "Fund size").selectOption("custom");
  const form = page.getByRole("form", { name: "Fund size, custom" });
  await form.getByRole("textbox").first().fill(String(Math.ceil(sizes[0]) + 5000));
  await form.getByRole("button", { name: "Apply" }).click();
  await expect(form.getByRole("alert")).toContainText("The largest here is");
  await form.getByRole("textbox").first().fill(String(least));
  await form.getByRole("button", { name: "Apply" }).click();
  await expect(rows).toHaveCount(1);
  await expect(chips).toContainText("cr or more");
  await expect(page).toHaveURL(/size=c/);
  await page.reload();
  await expect(rows).toHaveCount(1, { timeout: 30_000 });
  await chips.getByRole("button", { name: "Clear" }).click();
  await expect(rows).toHaveCount(flexi.total);
  await page.getByRole("button", { name: "More filters" }).click();
  for (const f of ["Fund house", "Riskometer", "Return, 1 year"]) await expect(pick(page, f)).toBeVisible();
  await pick(page, "Fund house").selectOption(flexi.rows[1].amc);
  await expect(rows).toHaveCount(flexi.rows.filter((r: { amc: string }) => r.amc === flexi.rows[1].amc).length);
  await page.keyboard.press("Escape");
  await chips.getByRole("button", { name: "Clear" }).click();
  // sorted over the whole list, by name
  await pick(page, "Order by").selectOption("name");
  await expect(rows.first()).toHaveAttribute("data-fund", (await read("sub=Flexi Cap&sort=name")).rows[0].id);
  await page.getByTestId("column-pick").locator("summary").click();
  await page.getByRole("checkbox", { name: "Its index", exact: true }).check();
  await page.getByRole("checkbox", { name: "Riskometer" }).uncheck();
  await page.keyboard.press("Escape");
  await expect(rows.first()).toContainText("TRI");
  await expect(table).not.toContainText("Very High");
  // the file has every fund, whatever is open
  const [file] = await Promise.all([page.waitForEvent("download"), row.getByRole("button", { name: /Download CSV: Mutual funds/ }).click()]);
  expect(readFileSync(await file.path(), "utf8").trim().split(/\r?\n/).length - 1).toBe(flexi.total);
  await sane(page, errors);
});

test("8 Mutual funds: a list the server sends in pages is drawn whole, and its file has every fund", async ({ page }, info) => {
  const who = basic(info.project.name === "phone"), all = Array.from({ length: 700 }, (_, i) => ({ id: `f${i}`, name: `Fund ${i} Liquid Fund`, amc: `House ${i % 7} Mutual Fund`, category: "Debt", sub: "Liquid", aum_cr: 9000 - i * 10, benchmark: "Index",
    risk: "Low", nav_date: "2026-10-27", r1y: 6 + (i % 9) / 4, r3y: 6, r5y: 5 + (i % 11) / 3, r1y_bm: 7, r3y_bm: 6, r5y_bm: 6.5, plans: 2 }));
  await page.route((u) => u.href.startsWith(`${API}/invest/funds?`), (r) => {
    const at = Number(new URL(r.request().url()).searchParams.get("offset") ?? 0), ahead = (k: "r1y" | "r3y" | "r5y") => ({ ahead: all.filter((x) => x[k] > x[`${k}_bm`]).length, of: all.length });
    return r.fulfill({ json: { rows: all.slice(at, at + 300), total: all.length, shown: 300, offset: at, subs: [{ category: "Debt", name: "Liquid", funds: all.length }], houses: [], risks: [], against: { 1: ahead("r1y"), 3: ahead("r3y"), 5: ahead("r5y") },
      report: "2026-10-27", nav_read: "2026-10-28", reading: false, source: "", disclaimer: "", coverage: {} } });
  });
  const errors = await open(page, "/invest/funds?sub=all", who);
  await expect.poll(() => circles(page.getByTestId("spread")), { timeout: 30_000 }).toBe(700);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(`${all.filter((x) => x.r5y > x.r5y_bm).length} of 700 funds beat their index`);
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByTestId("behind-funds").getByRole("button", { name: /Download CSV/ }).click()]);
  expect(readFileSync(await file.path(), "utf8").trim().split(/\r?\n/).length - 1).toBe(700);
  await sane(page, errors);
});

test("9 Business updates: a small chart a company, kind, month and years as drop-downs, the tables closed until opened", async ({ page, request }, info) => {
  test.setTimeout(120_000);
  const who = basic(info.project.name === "phone");
  const errors = await open(page, "/invest/business-updates", who);
  const pic = page.getByTestId("updates-picture"), behind = page.getByTestId("behind");
  await expect(pic).toBeVisible({ timeout: 30_000 });
  const d = await (await request.get(`${API}/invest/business-updates?sector=autos`, { headers: { Authorization: `Bearer load-${who}` } })).json();
  const filed = d.rows.filter((r: { value: number | null }) => r.value != null), aged = filed.filter((r: { change_year: number | null }) => r.change_year != null);
  await expect(page.getByRole("heading", { level: 1 })).toContainText(aged.length ? `${aged.filter((r: { change_year: number }) => r.change_year > 0).length} of ${aged.length} vehicle makers grew` : `${filed.length} vehicle makers`);
  await expect(pic.locator("[data-company]")).toHaveCount(filed.length);
  // a bar for each month on file, none for a month with no figure
  const first = pic.locator(`[data-company="${filed[0].symbol}"]`);
  const bars = async () => first.locator(".upd-bars i").count();
  expect(await bars()).toBeLessThanOrEqual(24);
  await pick(page, "Charts").selectOption("6");
  await expect(first.locator(".upd-bars > span")).toHaveCount(6);
  // any number of months under "Custom…", and a value the data doesn't hold is explained, not changed
  await pick(page, "Charts").selectOption("custom");
  const months = page.getByRole("form", { name: "Charts, custom" });
  await months.getByRole("textbox").fill("60");
  await months.getByRole("button", { name: "Apply" }).click();
  await expect(months.getByRole("alert")).toContainText("The largest here is 24 months: 60 months is above it.");
  await months.getByRole("textbox").fill("9");
  await months.getByRole("button", { name: "Apply" }).click();
  await expect(first.locator(".upd-bars > span")).toHaveCount(9);
  await expect(page).toHaveURL(/span=c%3A9|span=c:9/);
  await expect(page.getByTestId("filter-chips")).toContainText("9 months");
  await openRow(page, "latest");
  await expect(page.getByRole("table", { name: d.label, exact: true }).locator("[data-company]")).toHaveCount(filed.length);
  // the filters act on both, each with its chip
  await page.getByRole("searchbox", { name: "Find a company" }).fill(filed[0].name.slice(0, 6));
  await expect(pic.locator("[data-company]")).toHaveCount(filed.filter((r: { name: string }) => r.name.includes(filed[0].name.slice(0, 6))).length);
  await expect(page.getByRole("table", { name: d.label, exact: true }).locator("[data-company]")).toHaveCount(await pic.locator("[data-company]").count());
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear" }).click();
  await expect(pic.locator("[data-company]")).toHaveCount(filed.length);
  await openRow(page, "how");
  await expect(behind).toContainText("Each filing is read once");
  await sane(page, errors);
  // your own stocks, and a link to a row opens its table
  await page.getByRole("radio", { name: "My stocks" }).click();
  await expect(page).toHaveURL(/whose=mine/);
  await page.goto("/invest/business-updates#months");
  await expect(page.locator("#months")).toHaveAttribute("data-open", "", { timeout: 20_000 });
  await sane(page, errors);
});

test("10 Business groups: every group by what it is worth, more periods and typed days, filters on the map and the list alike", async ({ page, request }, info) => {
  test.setTimeout(120_000);
  const who = basic(info.project.name === "phone"), get = async (q = "") => (await request.get(`${API}/invest/groups${q}`, { headers: { Authorization: `Bearer load-${who}` } })).json();
  const d = await get(), largest = d.groups[0], [first, last] = d.held as string[];
  const errors = await open(page, "/invest/groups", who);
  const map = page.getByTestId("groups-map"), behind = page.getByTestId("behind"), block = map.locator(`[data-block="${largest.slug}"]`);
  await expect(map.locator("[data-block]")).toHaveCount(d.groups.length, { timeout: 30_000 });
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(largest.name.length > 18 ? /^India's largest group is worth ₹[\d,.]+ (lakh )?cr/ : `${largest.name} is the largest of India's ${d.groups.length} groups`);
  const words = (v: number) => `${v < 0 ? "−" : "+"}${Math.abs(v).toFixed(1)}%`;
  await expect(block).toHaveAttribute("aria-label", new RegExp(`1 year ${words(largest.change["1y"]).replace("+", "\\+")}`));
  // more periods than the six, as far back as closes are held, each worked out on the server
  const six = (() => { const x = new Date(`${last}T00:00:00Z`); x.setUTCMonth(x.getUTCMonth() - 6); return x.toISOString().slice(0, 10); })();
  const half = (await get(`?start=${six}&end=${last}`)).groups.find((g: { slug: string }) => g.slug === largest.slug).change.own;
  await pick(page, "Period").selectOption("6m");
  await expect(block).toHaveAttribute("aria-label", new RegExp(`6 months ${words(half).replace("+", "\\+")}`));
  await expect(page.getByTestId("filter-chips")).toContainText("6 months");
  // two days typed: one before the closes held is answered in words, two that are held are drawn and stay in the address
  await pick(page, "Period").selectOption("custom");
  const days = page.getByRole("form", { name: "Period, custom" });
  const type = async (a: string, b: string) => { const dm = (x: string) => x.split("-").reverse().join("/"); const t = days.getByRole("textbox"); await t.nth(0).fill(dm(a)); await t.nth(1).fill(dm(b)); await days.getByRole("button", { name: "Apply" }).click(); };
  await type("2020-01-01", last);
  await expect(days.getByRole("alert")).toContainText("Pick a day from");
  await type(first, "2026-03-02");
  await expect(page).toHaveURL(new RegExp(`p=c(%3A|:)${first}..2026-03-02`));
  const own = (await get(`?start=${first}&end=2026-03-02`)).groups.find((g: { slug: string }) => g.slug === largest.slug).change.own;
  await expect(block).toHaveAttribute("aria-label", new RegExp(words(own).replace("+", "\\+")));
  // the table is always open under the map; the typed period is a column of it and of its file
  const table = page.getByRole("table", { name: "Business groups by combined market value" });
  await expect(table.locator("[data-group]")).toHaveCount(d.groups.length);
  await expect(table.locator(`[data-group="${largest.slug}"]`)).toContainText(words(own));
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByTestId("groups-table").getByRole("button", { name: /Download CSV/ }).click()]);
  const csv = readFileSync(await file.path(), "utf8").trim().split(/\r?\n/);
  expect(csv.length - 1).toBe(d.groups.length);
  for (const h of ["Group", "Companies", "Market value (₹ crore)", "1 day (%)", "1 week (%)", "1 month (%)", "3 months (%)", "Year to date (%)", "1 year (%)", "How sure" /* (30 Dec 2026, groups as approved: was "Confidence") */, "Sectors", "Every company"]) expect(csv[0]).toContain(h);
  // a company's name finds its group, on the map and in the list
  const other = d.groups[1], member = other.members[other.members.length - 1];
  await page.getByRole("searchbox", { name: "Group or company" }).fill(member.n);
  await expect(map.locator("[data-block]")).toHaveCount(1);
  await expect(table.locator("[data-group]")).toHaveCount(1);
  await expect(map.locator(`[data-block="${other.slug}"]`)).toBeVisible();
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear" }).click();
  await pick(page, "Companies").selectOption("custom");
  const n = page.getByRole("form", { name: "Companies, custom" });
  await n.getByRole("textbox").first().fill("4");
  await n.getByRole("button", { name: "Apply" }).click();
  await expect(map.locator("[data-block]")).toHaveCount(d.groups.filter((g: { companies: number }) => g.companies >= 4).length);
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear" }).click();
  await openRow(page, "made");
  await expect(page.getByTestId("groups-rule").locator("li")).toHaveCount(d.rule.length);
  await sane(page, errors);
  // a group's own page: its companies drawn the same way, the period the reader chose, every company listed under it
  await block.click();
  const group = await (await request.get(`${API}/invest/groups/${largest.slug}`, { headers: { Authorization: `Bearer load-${who}` } })).json();
  await expect(page.getByTestId("group-map").locator("[data-block]")).toHaveCount(group.companies.length);
  // (30 Dec 2026, one group as approved: the period stands in the filter row and the figures above the map)
  await pick(page, "Period").selectOption("fy");
  await expect(page.getByTestId("figure-strip")).toContainText("This financial year");
  await openRow(page, "companies");
  await expect(page.getByTestId("group-table").locator("[data-company]")).toHaveCount(group.companies.length);
  await expect(page.getByTestId("group-table").getByRole("table")).toContainText("This financial year");
  await sane(page, errors);
});

test("19 ETF prices: every ETF a dot a press opens, the gap and its days as typed, the list closed until asked for with its whole file", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", who = basic(phone);
  const get = async (q = "") => (await request.get(`${API}/invest/etf-gaps${q}`, { headers: { Authorization: `Bearer load-${who}` } })).json();
  const d = await get(), withGap = d.rows.filter((r: { gap: number | null }) => r.gap != null);
  const errors = await open(page, "/invest/etf-gaps", who);
  const pic = page.getByTestId("etf-picture"), dots = pic.locator(".viz-spread g[data-id]"), behind = page.getByTestId("behind");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(/ETFs? (trade within 1%|costs? far more)/);
  await expect(dots).toHaveCount(withGap.length);
  // the four furthest, by the order chosen
  await expect(page.getByTestId("etf-far").locator("[data-id]").first()).toContainText("SILVERBEES");
  await pick(page, "Order").selectOption("below");
  await expect(page.getByTestId("etf-far").locator("[data-id]").first()).toContainText("GOLDBEES");
  await pick(page, "Order").selectOption("wide");
  // a typed gap filters the dots and the list alike
  await pick(page, "Gap").selectOption("custom");
  const gap = page.getByRole("form", { name: "Gap, custom" });
  await gap.getByRole("textbox").first().fill("5");
  await gap.getByRole("button", { name: "Apply" }).click();
  await expect(dots).toHaveCount(withGap.filter((r: { gap: number }) => r.gap >= 5).length);
  await expect(rowCount(page, "etfs")).toHaveText(String(withGap.filter((r: { gap: number }) => r.gap >= 5).length));
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear" }).click();
  // the ranges over a typed number of trading days; more than are held is answered in words
  await pick(page, "Range over").selectOption("custom");
  const days = page.getByRole("form", { name: "Range over, custom" });
  await days.getByRole("textbox").fill(String(d.days_held + 5));
  await days.getByRole("button", { name: "Apply" }).click();
  await expect(days.getByRole("alert")).toBeVisible();
  await days.getByRole("textbox").fill("7");
  await days.getByRole("button", { name: "Apply" }).click();
  await openRow(page, "etfs");
  const table = page.getByRole("table", { name: "ETFs by gap to NAV" });
  await expect(table.locator("tbody tr")).toHaveCount(d.rows.length);
  await expect(table).toContainText("Up to 7 trading days");
  await expect(table.locator('[data-etf="SILVERBEES"]')).toContainText("7 days");
  expect((await get("?days=7")).rows.find((r: { symbol: string }) => r.symbol === "SILVERBEES").days.stored).toBe(7);
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByTestId("behind-etfs").getByRole("button", { name: /Download CSV/ }).click()]);
  const csv = readFileSync(await file.path(), "utf8").trim().split(/\r?\n/);
  expect(csv.length - 1).toBe(d.rows.length);
  for (const h of ["Kind", "Follows", "Average gap, up to 7 days (%)", "Lowest gap, up to 7 days (%)"]) expect(csv[0]).toContain(h);
  await sane(page, errors);
  // a dot opens that ETF's own view, and the chip's cross closes it
  await page.getByTestId("etf-far").getByRole("button", { name: /^GOLDBEES/ }).click();
  await expect(page).toHaveURL(/etf=GOLDBEES/);
  await expect(page.locator("#etf-gap")).toBeVisible();
  await page.getByTestId("filter-chips").getByRole("button", { name: "Remove Its own view" }).click();
  await expect(page.locator("#etf-gap")).toHaveCount(0);
  await sane(page, errors);
});

test("25 Stock lending fees: every share lent by its fee, the reader's own marked and named, any days kept, the lists closed with whole files", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", who = phone ? 292 : 289;      // the two accounts stock-desks.spec gives holdings and a watchlist
  const auth = { Authorization: `Bearer load-${who}` };
  expect((await request.post(`${API}/holdings/import`, { headers: auth, data: { filename: "zerodha_kite_holdings.csv", data: readFileSync("../backend/tests/fixtures/holdings/zerodha_kite_holdings.csv").toString("base64"), mode: "replace" } })).ok()).toBeTruthy();
  expect((await request.put(`${API}/research/watchlist`, { headers: auth, data: { items: [{ region: "IN", symbol: "RELIANCE" }, { region: "IN", symbol: "TCS" }] } })).ok()).toBeTruthy();
  const get = async (q = "") => (await request.get(`${API}/invest/stock-lending${q}`, { headers: auth })).json();
  const d = await get(), drawn = d.market.rows.filter((r: { ann: number | null }) => r.ann != null);
  const errors = await open(page, "/invest/stock-lending", who);
  const pic = page.getByTestId("slb-market"), dots = pic.locator(".viz-spread g[data-id]"), behind = page.getByTestId("behind"), yours = page.getByTestId("slb-yours");
  await expect(dots).toHaveCount(drawn.length);
  await expect(pic.locator('.viz-spread g[data-id="RELIANCE"]')).toHaveAttribute("data-tone", "gold");      // the reader's own
  await expect(yours.locator("[data-id=RELIANCE]")).toContainText("a year");
  // whose: only the reader's, in the picture and the list alike
  const own = d.rows.map((r: { symbol: string }) => r.symbol), mine = d.market.rows.filter((r: { symbol: string }) => own.includes(r.symbol)).length;
  await pick(page, "Whose").selectOption("mine");
  await expect(dots).toHaveCount(mine);
  await expect(rowCount(page, "market")).toHaveText(String(mine));
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear" }).click();
  // a typed fee
  await pick(page, "Fee").selectOption("custom");
  const fee = page.getByRole("form", { name: "Fee, custom" }), top = Math.floor(Math.max(...drawn.map((r: { ann: number }) => r.ann)));
  await fee.getByRole("textbox").first().fill(String(top));
  await fee.getByRole("button", { name: "Apply" }).click();
  await expect(dots).toHaveCount(drawn.filter((r: { ann: number }) => r.ann >= top).length);
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear" }).click();
  // two typed days: the server's own sums over them, in the picture's strip, the list and its file
  const last: string = d.status.as_of, back = new Date(Date.parse(last) - 20 * 864e5).toISOString().slice(0, 10), dm = (x: string) => x.split("-").reverse().join("/");
  await pick(page, "Period").selectOption("custom");
  const days = page.getByRole("form", { name: "Period, custom" });
  await days.getByRole("textbox").nth(0).fill("01/01/2020");
  await days.getByRole("textbox").nth(1).fill(dm(last));
  await days.getByRole("button", { name: "Apply" }).click();
  await expect(days.getByRole("alert")).toContainText("Pick a day from");
  await days.getByRole("textbox").nth(0).fill(dm(back));
  await days.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(new RegExp(`p=c(%3A|:)${back}..${last}`));
  const span = (await get(`?start=${back}&end=${last}`)).market;
  expect(span.trading_days).toBeGreaterThan(5);
  await expect(dots).toHaveCount(span.rows.filter((r: { ann: number | null }) => r.ann != null).length);
  await openRow(page, "market");
  const list = page.getByTestId("slb-list");
  await expect(list.locator("tr[data-stock], [data-stock]").first()).toBeVisible();
  const [file] = await Promise.all([page.waitForEvent("download"), cardOf(page, "market").getByRole("button", { name: /Download CSV/ }).click()]);
  const csv = readFileSync(await file.path(), "utf8").trim().split(/\r?\n/);
  expect(csv.length - 1).toBe(span.rows.length);
  for (const h of ["Stock", "Shares lent", "Worth at the close (₹)", "Fee a year (% of the price)", "Fee paid (₹)", "Trades", "Days with trades", "Lowest fee a year (%)", "Highest fee a year (%)", "Yours"]) expect(csv[0]).toContain(h);
  // the reader's own list, with the days they typed as a column
  await openRow(page, "mine");
  await expect(page.getByRole("table", { name: "Lending fees for your stocks" }).locator("[data-stock=RELIANCE]")).toContainText("Watchlist");
  await expect(page.getByTestId("slb-mine")).toContainText("of 30 days");
  await sane(page, errors);
  // one share's own view, from its tile; the chip's cross closes it
  await yours.getByRole("button", { name: /^RELIANCE/ }).click();
  const one = page.locator("#slb-one");
  await expect(one.getByRole("heading", { name: "RELIANCE: lending fees that traded" })).toBeVisible();
  await expect(one.getByRole("table", { name: /RELIANCE's lending fee over the last days/ })).toContainText("Last 90 days");
  await page.getByTestId("filter-chips").getByRole("button", { name: "Remove Its own view" }).click();
  await expect(one).toHaveCount(0);
  await sane(page, errors);
});

test("20 Margin funding: the market's book over any days, by week or month, the reader's own under it, and what a price move does to their money", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", who = phone ? 292 : 289, auth = { Authorization: `Bearer load-${who}` };
  expect((await request.post(`${API}/holdings/import`, { headers: auth, data: { filename: "zerodha_kite_holdings.csv", data: readFileSync("../backend/tests/fixtures/holdings/zerodha_kite_holdings.csv").toString("base64"), mode: "replace" } })).ok()).toBeTruthy();
  expect((await request.put(`${API}/research/watchlist`, { headers: auth, data: { items: [{ region: "IN", symbol: "RELIANCE" }, { region: "IN", symbol: "TCS" }] } })).ok()).toBeTruthy();
  const d = await (await request.get(`${API}/invest/margin-funding`, { headers: auth })).json(), hist: { day: string; end: number; fresh: number; liquidated: number }[] = d.market.history;
  const errors = await open(page, "/invest/margin-funding", who);
  const pic = page.getByTestId("mtf-market"), behind = page.getByTestId("behind"), row = rowCount(page, "book");
  await expect(page.locator("main h1")).toHaveText(/^₹[\d,.]+ (lakh )?cr of borrowed money$/);
  await expect(pic.getByRole("img", { name: /^Money lent by brokers to buy shares, by day/ })).toBeVisible();
  await openRow(page, "book");
  await expect(row).toHaveText(String(hist.length));
  // two typed days, on the picture, in the list and in its file
  const from = hist[3].day, to = hist[hist.length - 2].day, dm = (x: string) => x.split("-").reverse().join("/");
  await pick(page, "Period").selectOption("custom");
  const days = page.getByRole("form", { name: "Period, custom" });
  await days.getByRole("textbox").nth(0).fill("01/01/2001");
  await days.getByRole("textbox").nth(1).fill(dm(to));
  await days.getByRole("button", { name: "Apply" }).click();
  await expect(days.getByRole("alert")).toContainText("Pick a day from");
  await days.getByRole("textbox").nth(0).fill(dm(from));
  await days.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(new RegExp(`range=c(%3A|:)${from}..${to}`));
  await expect(row).toHaveText(String(hist.length - 4));
  await pick(page, "Show").selectOption("net");
  await expect(pic.getByRole("img", { name: /^New lending less what was paid back, by day/ })).toBeVisible();
  const [file] = await Promise.all([page.waitForEvent("download"), cardOf(page, "book").getByRole("button", { name: /Download CSV/ }).click()]);
  const csv = readFileSync(await file.path(), "utf8").trim().split(/\r?\n/);
  expect(csv.length - 1).toBe(hist.length - 4);
  for (const h of ["Day", "Funded (₹ cr)", "New (₹ cr)", "Closed (₹ cr)", "New less closed (₹ cr)"]) expect(csv[0]).toContain(h);
  expect(csv[1]).toContain(String(hist[hist.length - 2].end));
  await pick(page, "By").selectOption("month");
  await expect(row).toHaveText(String(new Set(hist.slice(3, -1).map((x) => x.day.slice(0, 7))).size));
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear" }).click();
  await expect(row).toHaveText(String(hist.length));
  // the reader's own: a tile for each funded one, narrowed under More filters, and the list with every column
  const yours = page.getByTestId("mtf-yours"), funded = d.rows.filter((r: { funded: boolean }) => r.funded);
  await expect(yours.locator("li[data-id], [data-id]")).toHaveCount(funded.length);
  await page.getByRole("button", { name: "More filters" }).click();
  await pick(page, "Whose").selectOption("held");
  await expect(yours.locator("[data-id]")).toHaveCount(funded.filter((r: { held: boolean }) => r.held).length);
  await page.keyboard.press("Escape");
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear" }).click();
  // the calculator: the columns agree with the server's own answer for a price now, at a step typed by hand
  const calc = page.locator("#mtf-cost"), moves = page.getByTestId("mtf-moves");
  await expect(moves.locator("li")).toHaveCount(5);
  await pick(page, "Price steps").selectOption("custom");
  const step = page.getByRole("form", { name: "Price steps, custom" });
  await step.getByRole("textbox").fill("15");
  await step.getByRole("button", { name: "Apply" }).click();
  const said = await (await request.post(`${API}/invest/margin-funding/cost`, { headers: auth, data: { buy: 1000, qty: 100, margin_pct: 25, rate_pct: 15, days: 30, charges: 0, price: 1150, maint_pct: 0 } })).json();
  await expect(moves.locator('[data-id="15"]')).toContainText(`+${said.pnl_pct_own.toFixed(1)}%`);      // (changed on purpose, the redesign 90, 30 Dec 2026: bars with one decimal, "Price up 30%")
  await expect(moves.locator('[data-id="30"]')).toContainText("Price up 30%");
  await calc.getByRole("textbox", { name: /^Shares/ }).fill("50");
  await expect(moves).toHaveCount(0);                                   // the old answer goes with the old figures
  await calc.getByRole("button", { name: "Work it out" }).click();
  await expect(moves.locator("li")).toHaveCount(5);
  await sane(page, errors);
  // one stock's own view, from its tile; the chip's cross closes it
  await yours.getByRole("button", { name: /^RELIANCE/ }).click();
  await expect(page.locator("#mtf-one").getByRole("heading", { name: "RELIANCE: margin funded" })).toBeVisible();
  await page.getByTestId("filter-chips").getByRole("button", { name: "Remove Its own view" }).click();
  await expect(page.locator("#mtf-one")).toHaveCount(0);
  await sane(page, errors);
});
