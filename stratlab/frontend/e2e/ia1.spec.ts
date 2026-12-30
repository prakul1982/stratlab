import { expect, test, type Page } from "@playwright/test";
import { boxOpen, cardOf, openRow } from "./calm-kit";
import { ALL_PAGES, NAV } from "../src/lib/nav";

// IA-1 (owner, 29 Oct): 42 menu entries became 14, each a page of tabs, nothing removed. Every address the menu had opens its
// page as the right tab of the right entry; the one Calendar's All dates lists every type of date with its filters, each space's
// Calendar entry opens it pre-filtered for that space; Market today has a Flows tab; Help lists every page by its old name.
// Signed in as the fake world's owner; the space choices are kept out of the shared account.
const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };

async function open(page: Page, path: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/me/prefs", (r) => (r.request().method() === "PUT" ? r.fulfill({ json: { prefs: {} } }) : r.fallback()));
  await page.route(/\/me(\?.*)?$/, async (r) => {
    if (r.request().method() !== "GET") return r.fallback();
    const res = await r.fetch();
    const me = await res.json();
    await r.fulfill({ response: res, json: { ...me, prefs: { ...(me.prefs || {}), level: "some", focus: "invest" } } });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  return errors;
}

// a /me read still in flight when a test ends must not fail it: its route callback would fetch on a closed page (CI #323)
test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });

// (changed on purpose, Release 241, the owner: "Filters are always on show, look like drop-downs": on a phone the Calendar's "Which dates" is a drop-down in its
// filter row, no longer a row of chips behind a Filters button; on a computer the chips stay. These read and press the choice on either)
const picked = (page: Page) => page.getByRole("combobox", { name: "Which dates" });
async function shows(page: Page, phone: boolean, on: string | RegExp, why?: string) {
  if (phone) await expect(picked(page).locator("option:checked"), why).toHaveText(on, { timeout: 30_000 });
  // (changed on purpose, 30 Dec 2026, the approved Calendar: eight boxes, each with its count, so the box's name is read)
  else await expect(page.getByRole("group", { name: "Which dates" }).locator('[aria-pressed="true"] > b'), why).toHaveText(on, { timeout: 30_000 });
}
async function choose(page: Page, phone: boolean, name: string) {
  if (phone) await picked(page).selectOption({ label: name });
  else await page.getByRole("group", { name: "Which dates" }).getByRole("button", { name, exact: true }).click();
}

test("every page of the menu opens at its own address as the right tab of its entry", async ({ page }) => {
  test.setTimeout(240_000);
  const errors = await open(page, "/invest");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 30_000 });
  for (const { group, page: p } of ALL_PAGES) {
    await page.goto(p.to);
    await expect(page.getByRole("heading", { level: 1 }).first(), p.to).toBeVisible({ timeout: 30_000 });
    await expect(page, `${p.to} stays at its address`).toHaveURL(new RegExp(`${p.to.replace(/[/]/g, "\\/")}(\\?.*)?$`));
    // (changed on purpose, cal94, owner 26 Nov: one Calendar fixed in the sidebar): the Calendar's addresses are its filters, a row inside it, not tabs
    if (group.pages.length > 1 && !group.fixed) {
      const tabs = page.getByTestId("hub-tabs");
      await expect(tabs, p.to).toHaveAttribute("aria-label", group.label);
      // (updated on purpose, R43: a tab may carry a shorter name where its entry's name says the rest, NavPage.tab, so the row of tabs
      // stays on the breadcrumb's line at 1280 (ui-lint R17); the breadcrumb and the menu keep the full name)
      await expect(tabs.locator("a")).toHaveText(group.pages.map((t) => t.tab ?? t.label));
      await expect(tabs.locator("[aria-current=page]"), p.to).toHaveText(p.tab ?? p.label);
    } else await expect(page.getByTestId("hub-tabs"), p.to).toHaveCount(0);
  }
  expect(errors).toEqual([]);
});

// (changed on purpose, cal94, owner 26 Nov: one Calendar fixed in the sidebar): one Calendar entry in the sidebar's top part in every
// space and none inside the spaces' menus; it opens on the dates for where you are; one row of filters inside it switches, the choice in
// the address and remembered per space; its old addresses land on their filter; search still finds it.
test("the one Calendar: fixed in the sidebar, opening on each space's dates; its filters are the address, kept per space; All has every type", async ({ page }, info) => {
  test.setTimeout(180_000);
  const phone = info.project.name === "phone";
  const errors = await open(page, "/trade");
  const side = page.locator("aside.sidebar");
  const menu = async () => { if (phone) await page.getByRole("button", { name: "Open menu" }).click(); };
  // each space: one entry, fixed above the menu, none in the space's own list; it opens that space's dates
  for (const [space, label, url, on] of [["trade", "Trade", /\/trade\/events(\?.*)?$/, /^Market events, expiries$/], ["invest", "Invest", /\/calendar$/, /^(My stocks|Every date)$/],
    ["money", "Money", /\/money\/calendar(\?.*)?$/, /^My money dates$/]] as const) {
    await page.goto(NAV[space].home);
    await menu();
    await expect(side.getByRole("group", { name: "Space" }).getByRole("button", { name: label })).toHaveAttribute("aria-pressed", "true", { timeout: 30_000 });
    await expect(side.getByTestId("side-calendar")).toHaveCount(1);
    // (changed on purpose, side97, owner 26 Nov: "b looks good") the one entry is in the menu, pinned under the space's home
    await expect(side.locator(".side-pin").getByTestId("side-calendar")).toHaveText(/^[A-Z][a-z]{2}\d{1,2}Calendar$/);     // (changed on purpose, the "Contents" menu, owner 29 Dec 2026): with today's date for its icon; its name is still "Calendar"
    await expect(side.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Calendar", exact: true })).toHaveCount(1);
    await expect(side.locator('[data-group="calendar"]')).toHaveCount(0);
    await side.getByTestId("side-calendar").click();
    await expect(page).toHaveURL(url);
    await shows(page, phone, on);
    await expect(page.getByRole("navigation", { name: "Breadcrumb" })).toHaveText(new RegExp(`^${label}\\s*›\\s*Calendar`));
    await expect(page.getByTestId("hub-tabs")).toHaveCount(0);
    await menu();
    await expect(side.getByTestId("side-calendar")).toHaveAttribute("aria-current", "page");
    if (phone) await page.getByRole("button", { name: "Close menu" }).click();
  }
  // My space too: one entry, the same place
  await page.goto("/mine");
  await menu();
  await expect(side.getByTestId("side-calendar")).toHaveCount(1, { timeout: 30_000 });
  await expect(side.getByTestId("side-calendar")).toHaveAttribute("href", "/calendar");
  if (phone) await page.getByRole("button", { name: "Close menu" }).click();

  // All: one table, a header row, every type of date the fake world has this week and next, in date order
  await page.goto("/calendar?show=all");
  const all = page.getByTestId("cal-all");
  // (changed on purpose, 30 Dec 2026, the approved Calendar: one day is read under the two weeks, and every date is a switch away)
  const every = () => page.getByRole("radiogroup", { name: "Dates shown" }).getByRole("radio", { name: /^All / }).click({ timeout: 30_000 });
  await every();
  await expect(all.getByRole("row").nth(1)).toBeVisible({ timeout: 30_000 });
  await shows(page, phone, "Every date");
  await expect(page.getByTestId("cal-count")).toContainText(/\d+ dates?, \w/);
  const types = phone ? null : await all.locator("tbody tr td:nth-child(2)").allInnerTexts();
  if (types) for (const t of ["Results", "Corporate action", "IPO", "Market event"]) expect(types, t).toContain(t);
  if (!phone) expect((await all.locator("tbody tr th, tbody tr td:first-child").allInnerTexts()).length).toBeGreaterThan(3);
  // every company: size and sector are there
  await expect(page.getByRole("combobox", { name: "Company size" })).toBeVisible({ timeout: 30_000 });   // (a drop-down since Release 241)
  // a filter narrows it, and is the address: IPOs only, linking to the IPOs table
  await choose(page, phone, "IPOs");
  await expect(page).toHaveURL(/\/calendar\?show=ipos(&open=dates)?$/);
  await expect(page.getByRole("heading", { level: 1, name: "IPO dates" })).toBeVisible();
  await every();
  if (!phone) await expect.poll(async () => [...new Set(await all.locator("tbody tr td:nth-child(2)").allInnerTexts())]).toEqual(["IPO"]);
  await expect(page.getByTestId("cal-count").getByRole("link", { name: "IPOs" })).toHaveAttribute("href", "/invest/ipos");
  // a row opens its own page: an IPO's detail page
  await all.getByRole("link").first().click();
  await expect(page).toHaveURL(/\/invest\/ipos\/[^/]+$/);
  await page.goBack();
  // My stocks: your companies' dates, no size or sector
  await choose(page, phone, "My stocks");
  await expect(page).toHaveURL(/\/calendar\?show=mine(&open=dates)?$/);
  await expect(page.getByRole("heading", { level: 1, name: "My stocks' dates" })).toBeVisible();
  await expect(page.getByTestId("cal-count")).toContainText(/\d+ dates?, \w/, { timeout: 30_000 });
  await expect(page.getByRole("combobox", { name: "Company size" })).toHaveCount(0);
  // remembered per space: Invest's Calendar opens on My stocks now, Trade's still on the market events
  await page.goto("/calendar");
  await shows(page, phone, "My stocks");
  await page.goto("/invest");
  await menu();
  await expect(side.getByTestId("side-calendar")).toHaveAttribute("href", "/calendar?show=mine", { timeout: 30_000 });
  if (phone) await page.getByRole("button", { name: "Close menu" }).click();
  await page.goto("/trade");
  await menu();
  await expect(side.getByTestId("side-calendar")).toHaveAttribute("href", "/trade/events", { timeout: 30_000 });
  if (phone) await page.getByRole("button", { name: "Close menu" }).click();
  // the old addresses land on their filter
  for (const [to, on] of [["/trade/events", "Market events, expiries"], ["/money/calendar", "My money dates"], ["/calendar?type=ipo", "IPOs"], ["/calendar?scope=all", "Every date"]] as const) {
    await page.goto(to);
    await shows(page, phone, on, to);
  }
  // the filter stays in the address, so a link shares it
  await page.goto("/calendar?show=actions");
  await shows(page, phone, "Dividends and splits");
  await expect(page.getByRole("heading", { level: 1, name: "Dividends and splits" })).toBeVisible();
  // search still finds it: "calendar", "expiry", "tax due"
  for (const [q, name] of [["calendar", /^Calendar/], ["expiry", /Market events & expiries/], ["tax due", /My money dates/]] as const) {
    if (!(await page.getByRole("dialog", { name: "Ask or do anything" }).count())) await page.getByRole("button", { name: phone ? "Search or ask anything" : /Ask or do anything/ }).first().click();
    const box = page.getByRole("dialog", { name: "Ask or do anything" });
    await box.getByLabel("Search or ask anything").fill(q);
    await expect(box.getByRole("option", { name }).first(), q).toBeVisible({ timeout: 15_000 });
  }
  expect(errors).toEqual([]);
});

// cal94: each space home has a small "Coming up" card with a "See calendar" link to the Calendar on that home's filter
test("Coming up on every home: Trade, Invest, Money and My space each link to the Calendar on their own dates", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  test.setTimeout(120_000);
  const errors = await open(page, "/trade");
  // (changed on purpose, inv96: Invest's card lists the person's own stocks' dates, so its link opens the Calendar on My stocks, in the
  // market picked on the home)
  // (changed on purpose, Release 241, owner: Trade's dates are under the picture too)
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: Trade's dates stand open as tiles, in a box of their own)
  for (const [home, card, to] of [["/trade", "trade-coming", "/trade/events"], ["/invest?open=coming", "invest-events", "/calendar?show=mine&region=IN"], ["/money", "money-coming", "/money/calendar"], ["/mine", "mine-coming", "/calendar"]] as const) {
    await page.goto(home);
    const c = page.getByTestId(card);
    await expect((/open=/.test(home) ? page.locator(".behind-card, .kb-panel", { has: c }).last() : c).getByRole("heading", { name: home.startsWith("/invest") ? "Your companies ahead" : "Coming up" }), home).toBeVisible({ timeout: 30_000 });
    // (a part under the picture has its link on its own title line, beside its name)
    const link = /open=/.test(home) ? page.locator(".behind-card, .kb-panel", { has: c }).last().getByTestId("see-calendar") : c.getByTestId("see-calendar");
    await expect(link, home).toHaveAttribute("href", to);
    await expect(link).toHaveText("Calendar");       // (30 Dec 2026: the same outlined button on every home; the Invest home's card says whose dates they are)
  }
  // following Money's lands on the money dates, inside Money's menu
  await page.getByTestId("mine-coming").getByTestId("see-calendar").click();
  await expect(page).toHaveURL(/\/calendar$/);
  await page.goto("/money");
  await page.getByTestId("money-coming").getByTestId("see-calendar").click();
  await expect(page).toHaveURL(/\/money\/calendar$/);
  await shows(page, phone, "My money dates");
  // inv96: following Invest's lands on My stocks
  await page.goto("/invest?open=coming");          // (changed on purpose, Release 241, owner: the address picks the part read here)
  await cardOf(page, "coming").getByTestId("see-calendar").click();
  await shows(page, phone, "My stocks");
  expect(errors).toEqual([]);
});

test("Market today's Flows tab: the latest day's FII and DII figures as a table, with every recorded day", async ({ page }, info) => {
  const errors = await open(page, "/research/pulse");
  // the tabs: beside the breadcrumb on a laptop, in the breadcrumb's menu on a phone
  if (info.project.name === "phone") {
    await expect(page.getByTestId("hub-tabs")).toBeHidden({ timeout: 30_000 });
    await page.getByRole("navigation", { name: "Breadcrumb" }).locator(".k-crumb-btn").click();
    await page.getByRole("menuitem", { name: "Flows", exact: true }).click();
  } else await page.getByRole("navigation", { name: "Market today" }).getByRole("link", { name: "Flows" }).click();
  await expect(page).toHaveURL(/\/invest\/flows$/);
  await expect(page.getByRole("heading", { level: 1, name: "Flows" })).toBeVisible({ timeout: 30_000 });
  // (changed on purpose, Release 241, owner: both tables are parts under the picture; opened here from their rows)
  await openRow(page, "latest"); await openRow(page, "days");
  const latest = page.getByTestId("flows-latest");
  // (changed on purpose, 30 Dec 2026, Flows as approved: a box a side with what it bought and sold as one bar; a table before)
  for (const w of ["Bought", "Sold", "Net"]) await expect(latest.getByText(w, { exact: true })).toHaveCount(2);
  await expect(latest.getByRole("region", { name: /FII\/FPI/ })).toContainText(/[▲▼] [+−]₹[\d,]+ cr/);
  // the fake world's owner is on Pro: every recorded day, with a total row
  const days = page.getByTestId("flows-days");
  await expect(days.getByRole("row").last()).toContainText(/days?, total/);
  expect(errors).toEqual([]);
});

test("Help lists every page by the name it had and where it is now, and the one box narrows it", async ({ page }) => {
  const errors = await open(page, "/help");
  const places = page.getByTestId("help-places");
  // (changed on purpose, 30 Dec 2026, Help as approved: a box a space opens to its pages, and the search on top shows what matches instead of narrowing a table)
  const seen = new Set<string>();
  for (const id of ["mine", "trade", "invest", "money"]) {
    await boxOpen(page, `where-${id}`);
    await expect(places.getByRole("group", { name: / pages$/ }).getByRole("link").first()).toBeVisible({ timeout: 30_000 });
    for (const a of await places.getByRole("group", { name: / pages$/ }).getByRole("link").all()) seen.add((await a.getAttribute("href"))!);
  }
  expect(ALL_PAGES.map((l) => l.page.to).filter((to) => !seen.has(to)), "pages Help leaves out").toEqual([]);
  await page.getByLabel("Search help").fill("screener");
  const found = page.getByTestId("help-found").getByTestId("help-page").filter({ hasText: "Invest › Find stocks › Screener" });          // (site115 LIVE20B-008: one name per tool)
  await found.getByRole("link").click();
  await expect(page).toHaveURL(/\/research\/screens$/);
  expect(errors).toEqual([]);
});
