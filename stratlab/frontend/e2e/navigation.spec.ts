import { expect, test, type Page } from "@playwright/test";
import { ALL_GROUPS, ALL_PAGES, NAV, groupPath } from "../src/lib/nav";
import { placeLabel } from "../src/lib/placeTrail";

// Navigation (IA-1): the sidebar is one short list of entries, each a page whose tools are its row of tabs; an entry's page of
// cards and the old groups' addresses open it; every page has a breadcrumb, "All features" lists every page, and ⌘K finds pages
// by everyday words and by their old names.
// Signed in as the owner; the choices of space are kept out of the shared account.
const SHOTS = process.env.E2E_SHOTS;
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

async function sideMenu(page: Page, phone: boolean) {
  if (phone && !(await page.locator("aside.sidebar.open").count())) await page.getByRole("button", { name: "Open menu" }).click();
  const side = page.locator("aside.sidebar");
  await expect(side.getByRole("navigation", { name: "Main" })).toBeVisible();
  return side;
}

/** On a phone, close the drawer if it is open. */
async function closeMenu(page: Page, phone: boolean) {
  if (phone && (await page.locator("aside.sidebar.open").count())) await page.getByRole("button", { name: "Close menu" }).click();
}

test("an entry's page has one card for each of its tabs, and an old group's address opens the entry that took it over", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  // IA-1: Market view's tools are now Market today's and Market data's tabs; its old address opens Market today
  const errors = await open(page, "/invest/g/market-view");
  await expect(page).toHaveURL(/\/invest\/g\/market-today$/, { timeout: 30_000 });
  await page.goto("/invest/g/market-data");
  const g = NAV.invest.groups.find((x) => x.id === "market-data")!;
  const cards = page.getByTestId("group-card");
  await expect(cards).toHaveCount(g.pages.length, { timeout: 30_000 });
  await expect(page.getByRole("heading", { name: "Market data", level: 1 })).toBeVisible();
  for (const p of g.pages) {
    const card = cards.filter({ has: page.getByRole("link", { name: p.label, exact: true }) });
    await expect(card, p.label).toHaveCount(1);
    await expect(card.getByRole("link", { name: p.label, exact: true })).toHaveAttribute("href", p.to);
    await expect(card.locator(".nav-card-line")).toHaveText(p.blurb);
    // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the whole card is the link, so it has no second "Open" one)
    await expect(card.getByRole("link")).toHaveCount(1);
  }
  // the breadcrumb ends at the entry, its menu entry is lit, and a card opens its page
  const crumb = page.getByRole("navigation", { name: "Breadcrumb" });
  await expect(crumb).toHaveText(/Invest\s*›\s*Market data/);
  await expect(crumb.getByRole("link", { name: "Invest", exact: true })).toHaveAttribute("href", "/invest");
  const side = await sideMenu(page, phone);
  // IA-2 (item 36): on the section's own page its heading is the selected item, its pages are listed open under it, the other sections fold
  await expect(side.locator('[data-group="market-data"] > .side-head > a')).toHaveClass(/active/);
  await expect(side.locator('[data-group="market-data"] > .side-head > a')).toHaveAttribute("aria-current", "page");
  await expect(side.locator('[data-group="market-data"] .side-toggle')).toHaveAttribute("aria-expanded", "true");
  await expect(side.locator("#side-sub-market-data a")).toHaveText(g.pages.map((p) => p.label));
  await expect(side.locator('.side-toggle[aria-expanded="true"]')).toHaveCount(1);
  if (SHOTS) {
    await closeMenu(page, phone);
    for (const scheme of ["dark", "light"] as const) {
      await page.emulateMedia({ colorScheme: scheme });
      await page.screenshot({ path: `${SHOTS}/group-${phone ? "400" : "1300"}-${scheme}.png`, fullPage: true });
    }
  }
  await closeMenu(page, phone);
  await cards.filter({ hasText: "Margin funding" }).getByRole("link", { name: "Margin funding" }).click();
  await expect(page).toHaveURL(/\/invest\/margin-funding$/);
  expect(errors).toEqual([]);
  // an unknown group goes to the list of every feature
  await page.goto("/invest/g/nothing-here");
  await expect(page).toHaveURL(/\/features$/);
});

test("every page has a breadcrumb: space, entry and tab; the entry's tabs are the row under it", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, "/invest/margin-funding");
  const crumb = page.getByRole("navigation", { name: "Breadcrumb" });
  await expect(crumb).toHaveText(/Invest\s*›\s*Market data\s*›\s*Margin funding/, { timeout: 30_000 });
  if (SHOTS) {
    await closeMenu(page, phone);
    for (const scheme of ["dark", "light"] as const) {
      await page.emulateMedia({ colorScheme: scheme });
      await crumb.getByRole("button", { name: /Margin funding/ }).click();
      await page.screenshot({ path: `${SHOTS}/breadcrumb-${phone ? "400" : "1300"}-${scheme}.png`, fullPage: false });
      await page.keyboard.press("Escape");
    }
  }
  // the menu opens on a click, moves with the arrow keys, closes with Esc and gives focus back
  const button = crumb.getByRole("button", { name: /Margin funding/ });
  await expect(button).toHaveAttribute("aria-expanded", "false");
  await button.click();
  await expect(button).toHaveAttribute("aria-expanded", "true");
  const menu = page.getByRole("menu", { name: /Pages near Margin funding/ });
  // IA-1: on a laptop the neighbours are the row of tabs beside the trail, so the menu holds the pin alone (said once, not twice);
  // on a phone, where that row is folded away, the menu lists the entry's tabs, as it listed a group's pages before
  await expect(menu.getByRole("menuitem")).toHaveText(phone ? ["ETF vs NAV", "Mutual funds", "Margin funding", "Stock lending fees", "Pin to My space"] : ["Pin to My space"]);
  await expect(menu.getByRole("menuitem").first()).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(menu).toHaveCount(0);
  await expect(button).toBeFocused();
  // a neighbour is one tab away, and the current tab is the one marked
  const tabs = page.getByTestId("hub-tabs");
  await expect(tabs.locator("a")).toHaveText(["ETF vs NAV", "Mutual funds", "Margin funding", "Stock lending fees"]);
  await expect(tabs.locator("a", { hasText: "Margin funding" })).toHaveAttribute("aria-current", "page");
  if (phone) {
    await expect(tabs).toBeHidden();
    await button.click();
    await menu.getByRole("menuitem", { name: "Stock lending fees" }).click();
  } else await tabs.getByRole("link", { name: "Stock lending fees" }).click();
  await expect(page).toHaveURL(/\/invest\/stock-lending$/);
  await expect(page.getByRole("navigation", { name: "Breadcrumb" })).toHaveText(/Market data\s*›\s*Stock lending fees/);
  await expect(page.getByTestId("hub-tabs").locator("a", { hasText: "Stock lending fees" })).toHaveAttribute("aria-current", "page");
  // the entry's name in the trail goes to its page of cards
  await page.getByRole("navigation", { name: "Breadcrumb" }).getByRole("link", { name: "Market data" }).click();
  await expect(page).toHaveURL(/\/invest\/g\/market-data$/);

  // a few pages from other spaces and ones that were tabs or deeper
  for (const [path, trail] of [
    ["/trade/signals", /Trade\s*›\s*Practise\s*›\s*Forward test/], ["/trade/positioning/stocks", /Trade\s*›\s*F&O desk\s*›\s*Positioning/],
    // (changed on purpose, rel106 merging lane-site115 LIVE20B-012: a company's page names the company; a phone's one line is "Invest › the company")
    ["/research/IN/TCS", phone ? /^Invest\s*›\s*(TCS|Tata Consultancy)/ : /Invest\s*›\s*Companies\s*›\s*Look up a company\s*›\s*(TCS|Tata Consultancy)/], ["/research/investor", /Invest\s*›\s*Watchlist\s*›\s*Stocks/],
    // (changed on purpose, cal94, owner 26 Nov: one Calendar fixed in the sidebar): /money/calendar's trail is "Money › Calendar"
    ["/money/calendar", /^Money\s*›\s*Calendar\s*▾/], ["/holdings", /Money\s*›\s*Portfolio\s*›\s*Holdings/], ["/notebooks", /Trade\s*›\s*Strategies\s*›\s*Notebooks/],
    ["/trade/journal", /^Trade\s*›\s*Trade journal\s*▾/], ["/research/themes", /^Invest\s*›\s*Themes\s*▾/],
  ] as const) {
    await page.goto(path);
    await expect(page.getByRole("navigation", { name: "Breadcrumb" }), path).toHaveText(trail, { timeout: 30_000 });
    await page.waitForLoadState("networkidle");      // let the page's own requests finish before the next address
  }
  expect(errors).toEqual([]);
});

test("one row of tabs, the entry's (IA-1): the old rows are gone, and Watchlist and Positioning switch views inside the page", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, "/research/pulse");
  await expect(page.getByRole("navigation", { name: "Breadcrumb" })).toBeVisible({ timeout: 30_000 });
  for (const [path, entry] of [["/research", "Companies"], ["/research/pulse", "Market today"], ["/research/scan", "Find stocks"], ["/research/screens", "Find stocks"], ["/research/rotation", "Market today"],
    // (changed on purpose, cal94, owner 26 Nov: one Calendar fixed in the sidebar): Results is a tab of Invest's Results & IPOs
    ["/research/results", "Results & IPOs"], ["/invest/breadth", "Market today"], ["/research/watchlist", "Watchlist"], ["/trade/positioning", "F&O desk"]] as const) {
    await page.goto(path);
    await expect(page.getByRole("navigation", { name: "Breadcrumb" }), path).toBeVisible({ timeout: 30_000 });
    await expect(page.locator(".research-nav, .sub-seg, .pos-tabs, nav.seg"), `${path} has no old row of tabs`).toHaveCount(0);
    await expect(page.getByTestId("hub-tabs"), `${path} has its entry's tabs`).toHaveCount(1);
    await expect(page.getByTestId("hub-tabs")).toHaveAttribute("aria-label", entry);
    await expect(page.getByTestId("hub-tabs").locator("[aria-current=page]")).toHaveCount(1);
  }
  // a tab's own detail pages keep the breadcrumb only; an entry of one page has no tabs
  for (const path of ["/research/IN/TCS", "/research/themes", "/trade/journal"]) {
    await page.goto(path);
    await expect(page.getByRole("navigation", { name: "Breadcrumb" }), path).toBeVisible({ timeout: 30_000 });
    await expect(page.getByTestId("hub-tabs"), path).toHaveCount(0);
  }
  // Positioning: index view and stock futures are two views of one page
  await page.goto("/trade/positioning");
  const pos = page.getByRole("radiogroup", { name: "Positioning view" });
  await expect(pos.getByRole("radio")).toHaveText(["Index and participants", "Stock futures"]);
  await expect(pos.getByRole("radio", { name: "Index and participants" })).toHaveAttribute("aria-checked", "true");
  await pos.getByRole("radio", { name: "Stock futures" }).click();
  await expect(page).toHaveURL(/\/trade\/positioning\/stocks$/);
  await expect(page.getByRole("radiogroup", { name: "Positioning view" }).getByRole("radio", { name: "Stock futures" })).toHaveAttribute("aria-checked", "true");
  await page.getByRole("radiogroup", { name: "Positioning view" }).getByRole("radio", { name: "Index and participants" }).click();
  await expect(page).toHaveURL(/\/trade\/positioning$/);
  if (phone) await expect(page.getByRole("radiogroup", { name: "Positioning view" })).toBeInViewport();
  // the market switch is a kit switch now, and keeps working
  await page.goto("/research/watchlist");
  const market = page.getByRole("radiogroup", { name: "Market" });
  await market.getByRole("radio", { name: "US" }).click();
  await expect(market.getByRole("radio", { name: "US" })).toHaveAttribute("aria-checked", "true");
  await expect(page.getByText(/United States watchlist/).first()).toBeVisible({ timeout: 30_000 });        // (updated on purpose, Release 246: the switch in the title row says India or US, the list under it the whole name)
  expect(errors).toEqual([]);
});

test("All features lists every page by space and group, is linked from the account menu and ⌘K, and narrows as you type", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, "/mine");
  const side = await sideMenu(page, phone);
  await side.getByRole("button", { name: /account menu$/ }).click();
  await side.getByRole("menuitem", { name: "All features" }).click();
  await expect(page).toHaveURL(/\/features$/);
  const features = page.getByTestId("features-page");
  await expect(features.getByRole("heading", { name: "All features", level: 1 })).toBeVisible();
  // (changed on purpose, 30 Dec 2026, All features as approved: a box a space, one open at a time; a page is a box under its entry)
  const openSpace = async (name: string) => { const box = features.getByRole("radio", { name, exact: true }); await box.click(); await expect(box).toBeChecked(); };
  const boxes = features.getByTestId("feature");
  // every page, each under its entry (the shared Calendar once, under Invest), linking to its address, with a line on what it is for
  let at = "";
  for (const { group, page: p } of ALL_PAGES) {
    const space = ALL_GROUPS.find((x) => x.group === group)!.space;
    if (space !== at) { at = space; await openSpace(NAV[space].label); }
    const section = features.getByRole("region", { name: `${NAV[space].label}: ${group.label}` });
    const row = section.getByTestId("feature").filter({ has: page.getByRole("link", { name: p.label, exact: true }) });
    await expect(row, `${p.label} under ${group.label}`).toHaveCount(1);
    await expect(row.getByRole("link", { name: p.label, exact: true })).toHaveAttribute("href", p.to);
    await expect(row).toContainText(p.line);
  }
  await openSpace("Invest");
  await expect(features.getByRole("link", { name: "Market data", exact: true })).toHaveAttribute("href", groupPath("invest", "market-data"));
  // no "New" tags: everything is new at launch (owner, 25 Oct)
  await expect(features.getByRole("region", { name: "Invest: Market data" }).getByTestId("feature").filter({ hasText: "Margin funding" })).not.toContainText(/\bNew\b/);
  // a renamed tab says its old name, and the list narrows by it
  await features.getByLabel("Narrow the list of features").fill("screener");
  await expect(features.getByRole("link", { name: "Screener", exact: true })).toBeVisible();   // (changed on purpose, site115 LIVE20B-008: one name per tool)
  await expect(boxes.filter({ hasText: "Screener" }).first()).toContainText("was Figures");
  // narrowing, and a friendly message when nothing matches
  await features.getByLabel("Narrow the list of features").fill("tax");
  await expect(features.getByRole("link", { name: "Tax report", exact: true })).toBeVisible();
  await expect(features.getByRole("link", { name: "Chart replay", exact: true })).toHaveCount(0);
  await features.getByLabel("Narrow the list of features").fill("zzzzzz");
  await expect(features.getByText("No page matches that")).toBeVisible();
  await features.getByRole("button", { name: "Show everything" }).click();
  await openSpace("Trade");
  await expect(features.getByRole("link", { name: "Chart replay", exact: true })).toBeVisible();

  // ⌘K: the empty box offers it, and typing finds it
  await page.getByRole("button", { name: phone ? "Search or ask anything" : /Ask or do anything/ }).first().click();
  const box = page.getByRole("dialog", { name: "Ask or do anything" });
  await expect(box.getByRole("option", { name: /^All features/ })).toBeVisible();
  await box.getByLabel("Search or ask anything").fill("all features");
  await box.getByRole("option", { name: /^All features/ }).first().click();
  await expect(page).toHaveURL(/\/features$/);
  expect(errors).toEqual([]);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/features-${phone ? "400" : "1300"}-light.png`, fullPage: true });
});

test("⌘K finds every page, including by everyday words: MTF and 'borrowed money' find Margin funding", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, "/mine");
  await expect(page.getByTestId("mine-home")).toBeVisible({ timeout: 30_000 });
  const ask = async (q: string) => {
    if (!(await page.getByRole("dialog", { name: "Ask or do anything" }).count())) await page.getByRole("button", { name: phone ? "Search or ask anything" : /Ask or do anything/ }).first().click();
    const box = page.getByRole("dialog", { name: "Ask or do anything" });
    await box.getByLabel("Search or ask anything").fill(q);
    return box;
  };
  for (const [q, name, space] of [["MTF", "Margin funding", "Invest"], ["borrowed money", "Margin funding", "Invest"], ["SLB", "Stock lending fees", "Invest"],
    ["advance tax", "Tax tools", "Money"], ["lot size", "F&O changes", "Trade"]] as const) {
    const box = await ask(q);
    const first = box.getByRole("option").filter({ has: page.locator(".space-tag") }).first();
    await expect(first, q).toContainText(name);
    await expect(first.locator(".space-tag")).toHaveText(space);
  }
  // every page opens from its own name, and from the name it had before IA-1; each says where it is now ("Find stocks › Figures (Screener)")
  const esc = (t: string) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  for (const l of ALL_PAGES) {
    for (const q of [l.page.label, ...(l.page.was ? [l.page.was] : [])]) {
      const box = await ask(q);
      // (changed on purpose, rel104: ui100 makes ⌘K say each part of a place once, "Calendar" not "Calendar › Calendar", via placeLabel)
      await expect(box.getByRole("option", { name: new RegExp(`^${esc(placeLabel(l, true))}`) }).first(), q).toBeVisible();
    }
  }
  // choosing a page by its everyday word opens it
  const box = await ask("MTF");
  await box.getByRole("option", { name: /^Market data › Margin funding/ }).first().click();
  await expect(page).toHaveURL(/\/invest\/margin-funding$/);
  expect(errors).toEqual([]);
});

test("Forward test explains itself in one plain line, and the old Signal forward test name is gone", async ({ page }) => {
  const errors = await open(page, "/trade/signals");
  await expect(page.getByRole("heading", { name: "Forward test", level: 1 })).toBeVisible({ timeout: 30_000 });
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: "Try a strategy on days…": the page speaks to the reader)
  await expect(page.locator(".k-lede")).toContainText("a strategy on days that have not happened yet");
  await expect(page.getByText("Signal forward test")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("Back lands where the page was left, and a new page opens at its top (R53-003)", async ({ page }) => {
  const errors = await open(page, "/features?space=invest");          // (changed on purpose, 30 Dec 2026, All features as approved: one space open at a time, which one is in the address; Invest is the longest)
  const features = page.getByTestId("features-page");
  await expect(features.getByRole("heading", { name: "All features", level: 1 })).toBeVisible({ timeout: 30_000 });
  const last = ALL_PAGES.filter((x) => x.space === "invest").slice(-1)[0];
  const section = features.getByRole("region", { name: `${NAV[last.space].label}: ${last.group.label}` });
  const link = section.getByRole("link").first();
  await link.hover();          // clear of the bar at the foot of a phone, where a press can land: the place it is left at
  const left = await page.evaluate(() => window.scrollY);
  expect(left).toBeGreaterThan(300);
  await link.click();                                                     // straight after scrolling: still kept
  await expect(page).not.toHaveURL(/\/features/);
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeLessThan(5);
  await page.goBack();
  await expect(page).toHaveURL(/\/features\?space=invest$/);
  const off = () => page.evaluate((y) => Math.abs(window.scrollY - y), left);
  await expect.poll(off, { timeout: 6_000 }).toBeLessThan(5);
  await page.waitForTimeout(700);                                         // and it stays there once the page above it has settled
  expect(await off()).toBeLessThan(5);
  expect(errors).toEqual([]);
});
