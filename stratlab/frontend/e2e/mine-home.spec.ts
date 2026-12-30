import { worldDate, expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { CARDS } from "../src/lib/mineLayout";

// R19: the saved searches and reads card is in the layout (and in Customise) but takes its place only once something is saved, so an account
// with nothing saved shows the other six
// (changed on purpose, Release 246: the mutual funds start switched off too)
const SHOWN = CARDS.filter((c) => c.id !== "saved" && c.id !== "funds").map((c) => c.id);

// "My space" (/mine, was "All"): a greeting with the date and one line on what is coming up, hero tiles (net worth, today's
// P&L, paper sessions), a strip of six markets, the dates ahead and the watchlist's movers. Every figure is from data the
// app already has; a card with nothing says so and offers the next step. Cards can be hidden and reordered. Desktop and phone.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const base = { token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r" };
const who = (n: number, phone: boolean) => { const i = n + (phone ? 1 : 0); return { token: `load-${i}`, id: `u-load-${i}`, email: `load${i}@example.com` }; };
const ADMIN = { token: "admin-token", id: "u-admin", email: "owner@example.com" };
type Who = ReturnType<typeof who>;
const auth = (u: Who) => ({ Authorization: `Bearer ${u.token}` });
const SHOTS = process.env.E2E_SHOTS;

async function signIn(page: Page, u: Who, path: string, meta: Record<string, unknown> = {}) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  const session = { ...base, access_token: u.token, user: { id: u.id, aud: "authenticated", email: u.email, role: "authenticated", app_metadata: {}, user_metadata: meta } };
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  return errors;
}
const answer = (request: APIRequestContext, u: Who, focus: string) => request.put(`${API}/me/prefs`, { headers: auth(u), data: { level: "some", focus, space: "all" } });

async function sane(page: Page, errors: string[], phone: boolean) {
  expect(errors, "uncaught errors in the page").toEqual([]);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  const text = await page.locator("main").innerText();
  for (const bad of [/\bNaN\b/, /\bundefined\b/, /\[object Object\]/, /yahoo|finnhub|screener\.in|kite|zerodha/i, /\byou should\b/i, /\b(buy|sell) (this|now)\b/i]) expect(text).not.toMatch(bad);
  if (!phone) return;
  const small = await page.evaluate(() => Array.from(document.querySelectorAll("main button, main a")).filter((el) => {
    const b = el.getBoundingClientRect();
    return b.width && b.height && !el.closest("p, li, .search-box") && !el.matches(".info-btn") && getComputedStyle(el).display !== "inline" && b.height < 32;
  }).map((el) => `${el.tagName} "${(el.textContent || "").trim().slice(0, 30)}"`));
  expect(small, "controls too small to tap").toEqual([]);
}

/** The cards on the page, in the order they show. */
const order = (page: Page) => page.locator(".mine-slot").evaluateAll((els) => els.map((e) => e.getAttribute("data-card")));

test("my space: opens from / for 'all of it', with a greeting, six cards and a friendly empty state where a new account has nothing", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  const u = who(250, phone);
  await answer(request, u, "both");
  const errors = await signIn(page, u, "/");
  await expect(page).toHaveURL(/\/mine$/, { timeout: 30_000 });
  const home = page.getByTestId("mine-home");
  // (changed on purpose, Release 246: the day is the title and the greeting stands over it; they were the other way round)
  await expect(home.locator(".k-eyebrow")).toContainText(/^(Good (morning|afternoon|evening)|Hello)/);
  // the date is India's (the test browser runs in UTC, which the page treats as no real zone), so it is right after midnight IST too
  const ist = (o: Intl.DateTimeFormatOptions) => worldDate().toLocaleDateString("en-GB", { ...o, timeZone: "Asia/Kolkata" });
  await expect(home.getByRole("heading", { level: 1 })).toHaveText(`${ist({ weekday: "long" })} ${ist({ day: "numeric" })} ${ist({ month: "long" })}`);     // "in India" when the reader's clock is elsewhere (DI-011)
  await expect(home.locator(".k-lede")).not.toBeEmpty();
  await expect.poll(() => order(page), { timeout: 15_000 }).toEqual(SHOWN);

  // a new account has no net worth, holdings or paper sessions: each card says so and offers the next step; nothing is invented
  for (const [id, name, link] of [["mine-networth", "Add what you own", "/money/net-worth"], ["mine-pnl", "Add your holdings", "/holdings"], ["mine-paper", "Start paper trading", "/paper"]] as const) {
    const card = page.getByTestId(id);
    await expect(card.getByRole("link", { name })).toHaveAttribute("href", link, { timeout: 30_000 });
    await expect(card).not.toContainText("₹");
  }
  await expect(page.getByTestId("mine-watch")).toContainText(/Your watchlist is empty|No prices yet/, { timeout: 30_000 });

  // the markets strip: the twelve names (30 Dec 2026: six before), each with a level or a plain "not available"; never a made-up number
  const strip = page.getByTestId("mine-markets");
  await expect(strip.locator(".mine-mkt")).toHaveText((await import("../src/lib/mineTiles")).tileRows((await import("../src/lib/mineTiles")).DEFAULT_TILES).flatMap((g) => g.tiles.map((t) => t.label)).map((n) => new RegExp(`^${n.replace("/", "\\/")}`)));
  await expect(strip.locator(".k-skel")).toHaveCount(0, { timeout: 30_000 });
  // coming up: dated rows from the calendars (the tax dates are the law's own), each with its day
  const coming = page.getByTestId("mine-coming");
  await expect(coming.getByTestId("mine-coming-row").first()).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".k-skel-box")).toHaveCount(0, { timeout: 30_000 });

  await sane(page, errors, phone);
  await page.emulateMedia({ colorScheme: "dark" });
  await sane(page, errors, phone);
  const bg = await page.evaluate(() => getComputedStyle(document.querySelector(".k-card")!).backgroundColor);
  expect(bg).not.toBe("rgb(255, 255, 255)");
  if (SHOTS) {
    await page.screenshot({ path: `${SHOTS}/mine-new-${phone ? "400" : "1300"}-dark.png`, fullPage: true });
  }
});

test("my space: the owner's net worth, holdings and sessions fill the tiles", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await signIn(page, ADMIN, "/mine");
  await page.getByRole("button", { name: /I've done a bit/ }).click({ timeout: 1500 }).catch(() => undefined);
  await page.getByRole("button", { name: /All of it/ }).click({ timeout: 2000 }).catch(() => undefined);
  await page.goto("/mine");
  await expect(page.getByTestId("mine-home")).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".k-skel-box")).toHaveCount(0, { timeout: 30_000 });
  // the holdings are loaded by the fake world: the tile shows a rupee figure, or says why it has none
  const pnl = page.getByTestId("mine-pnl");
  await expect(pnl).toContainText(/₹|needs live prices/);
  await expect(pnl.getByRole("link", { name: "Holdings" })).toHaveAttribute("href", "/holdings");
  // a link on every card leads to the page the figure comes from
  // (changed on purpose, cal94, owner 26 Nov: one Calendar fixed in the sidebar): "See calendar" opens the one Calendar
  await expect(page.getByTestId("mine-coming").getByRole("link", { name: "Open the calendar" })).toHaveAttribute("href", "/calendar");   // (30 Dec 2026: a button like the other cards')
  await expect(page.getByTestId("mine-watch").getByRole("link", { name: "Open the watchlist" })).toHaveAttribute("href", "/research/watchlist");
  await sane(page, errors, phone);
  if (SHOTS) {
    await page.screenshot({ path: `${SHOTS}/mine-owner-${phone ? "400" : "1300"}-light.png`, fullPage: true });
    await page.emulateMedia({ colorScheme: "dark" });
    await page.screenshot({ path: `${SHOTS}/mine-owner-${phone ? "400" : "1300"}-dark.png`, fullPage: true });
  }
});

// (changed on purpose, Release 246: Customise is called Arrange and opens as a box under its button)
test("my space: Arrange hides, shows and reorders the cards, and remembers it", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  const u = who(252, phone);
  await answer(request, u, "both");
  const errors = await signIn(page, u, "/mine");
  await expect(page.getByTestId("mine-home")).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Arrange", exact: true }).click();
  const panel = page.locator("#mine-customise");
  await expect(panel.getByRole("checkbox")).toHaveCount(CARDS.length);       // R19: seven, the saved card's included
  // hide Markets and move Coming up to the top
  await panel.getByRole("checkbox", { name: "Markets" }).uncheck();
  await expect(page.getByTestId("mine-markets")).toHaveCount(0);
  for (let i = 0; i < 4; i++) await panel.getByRole("button", { name: "Move Coming up up" }).click();
  expect((await order(page))[0]).toBe("coming");
  await expect(panel.getByRole("button", { name: "Move Coming up up" })).toBeDisabled();
  await panel.getByRole("button", { name: "Done" }).click();
  await expect(panel).toHaveCount(0);
  // kept: after a reload the cards are as left
  await page.reload();
  await expect(page.getByTestId("mine-home")).toBeVisible({ timeout: 30_000 });
  await expect.poll(() => order(page), { timeout: 15_000 }).toEqual(["coming", "pnl", "moved", "watch", "alerts", "paper", "networth"]);
  await expect(page.getByTestId("mine-markets")).toHaveCount(0);
  // reset puts everything back
  await page.getByRole("button", { name: "Arrange", exact: true }).click();
  await page.locator("#mine-customise").getByRole("button", { name: "Reset" }).click();
  await expect.poll(() => order(page), { timeout: 15_000 }).toEqual(SHOWN);
  // hiding every card leaves one calm message and a way back
  for (const c of CARDS) await page.locator("#mine-customise").getByRole("checkbox", { name: c.label }).uncheck();
  await expect(page.getByText("Every card is hidden")).toBeVisible();
  // (changed on purpose, Release 246: the box stands over the page, so it is shut first; Reset in it does the same)
  await page.locator("#mine-customise").getByRole("button", { name: "Done" }).click();
  await page.getByRole("button", { name: "Show the cards" }).click();
  await expect.poll(() => order(page), { timeout: 15_000 }).toEqual(SHOWN);
  // Escape closes it too, and focus goes back to its button (R86-010)
  await page.getByRole("button", { name: "Arrange", exact: true }).click();
  await expect(page.locator("#mine-customise")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator("#mine-customise")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Arrange", exact: true })).toBeFocused();
  await sane(page, errors, phone);
});

test("my space: the menu has My space, Pinned, Briefs, Watchlist, Stock alerts, Connected accounts, Settings and (on a plan with it) the AI assistant; a page pinned from its breadcrumb shows under Pinned", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  const u = who(254, phone);
  await answer(request, u, "money");
  const errors = await signIn(page, u, "/mine");
  await expect(page.getByTestId("mine-home")).toBeVisible({ timeout: 30_000 });
  if (phone) await page.getByRole("button", { name: "Open menu" }).click();
  const side = page.locator("aside.sidebar");
  await expect(side.getByRole("group", { name: "Space" }).getByRole("button", { name: "My space" })).toHaveAttribute("aria-pressed", "true");
  await expect(side.getByRole("link", { name: "My space" })).toHaveClass(/active/);
  await expect(side.locator('[data-group="pinned"]')).toContainText("Nothing pinned yet");
  await expect(side.getByRole("link", { name: "Today's brief" })).toHaveAttribute("href", "/news");
  await expect(side.getByRole("link", { name: "Connected accounts" })).toHaveAttribute("href", "/settings#accounts");
  await expect(side.getByRole("link", { name: "Watchlist" })).toHaveAttribute("href", "/research/watchlist");
  // IA-1: Stock alerts is the Watchlist entry's Alerts tab; the one Calendar is in My space's menu too
  await expect(side.getByRole("link", { name: "Calendar" })).toHaveAttribute("href", "/calendar");
  await expect(side.getByRole("link", { name: "Settings", exact: true })).toHaveAttribute("href", "/settings");
  // the assistant only for a plan that has it, not as a locked upsell (DI-018)
  const feats = (await (await request.get(`${API}/me`, { headers: auth(u) })).json()).plan_info.features;
  await expect(side.getByRole("link", { name: "AI assistant" })).toHaveCount(feats.assistant === false ? 0 : 1);
  if (phone) await page.getByRole("button", { name: "Close menu" }).click();

  // pin Margin funding from its own breadcrumb menu
  await page.goto("/invest/margin-funding");
  const crumb = page.getByRole("navigation", { name: "Breadcrumb" });
  await expect(crumb.getByRole("link", { name: "Invest", exact: true })).toHaveAttribute("href", "/invest");
  await expect(crumb.getByRole("link", { name: "Market data" })).toHaveAttribute("href", "/invest/g/market-data");
  await crumb.getByRole("button", { name: /Margin funding/ }).click();
  const menu = page.getByRole("menu", { name: /Pages near Margin funding/ });
  // IA-1: on a laptop the neighbours are the row of tabs beside the trail, so its menu is the pin; on a phone it lists the tabs too
  await expect(menu.getByRole("menuitem")).toHaveText(phone ? ["ETF vs NAV", "Mutual funds", "Margin funding", "Stock lending fees", "Pin to My space"] : ["Pin to My space"]);
  await expect(page.getByTestId("hub-tabs").locator("a", { hasText: "Margin funding" })).toHaveAttribute("aria-current", "page");
  await menu.getByRole("menuitem", { name: "Pin to My space" }).click();
  await expect(menu).toHaveCount(0);
  // Mine's menu lists it, and opening it keeps Mine's menu
  await page.goto("/mine");
  if (phone) await page.getByRole("button", { name: "Open menu" }).click();
  const pinned = side.locator('[data-group="pinned"]');
  await expect(pinned.getByRole("link", { name: "Margin funding" })).toHaveAttribute("href", "/invest/margin-funding");
  await pinned.getByRole("link", { name: "Margin funding" }).click();
  await expect(page).toHaveURL(/\/invest\/margin-funding$/);
  if (phone) await page.getByRole("button", { name: "Open menu" }).click();
  await expect(side.getByRole("group", { name: "Space" }).getByRole("button", { name: "My space" })).toHaveAttribute("aria-pressed", "true");
  await expect(side.locator('[data-group="pinned"]').getByRole("link", { name: "Margin funding" })).toHaveClass(/active/);
  if (phone) await page.getByRole("button", { name: "Close menu" }).click();
  // kept after a reload; unpin removes it
  await page.reload();
  await page.getByRole("navigation", { name: "Breadcrumb" }).getByRole("button", { name: /Margin funding/ }).click();
  await page.getByRole("menuitem", { name: "Unpin from My space" }).click();
  await page.goto("/mine");
  if (phone) await page.getByRole("button", { name: "Open menu" }).click();
  await expect(side.locator('[data-group="pinned"]')).toContainText("Nothing pinned yet");
  await sane(page, errors, phone);
});

test("my space: greets by first name, writes the dollar rate without a rupee sign, labels gold, and keeps room for the net worth history", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  // the owner's net worth with no history yet: the card keeps its space and says why
  await page.route((u) => u.pathname === "/money/net-worth", async (r) => {
    const res = await r.fetch();
    const body = await res.json();
    await r.fulfill({ response: res, json: { ...body, history: [], history_allowed: true } });
  });
  const errors = await signIn(page, ADMIN, "/mine", { full_name: "owner sharma" });
  await page.getByRole("button", { name: /I've done a bit/ }).click({ timeout: 1500 }).catch(() => undefined);
  await page.getByRole("button", { name: /All of it/ }).click({ timeout: 2000 }).catch(() => undefined);
  await page.goto("/mine");
  const home = page.getByTestId("mine-home");
  await expect(home.locator(".k-eyebrow")).toHaveText(/^(Good (morning|afternoon|evening)|Hello), Owner( · the date in India)?$/);       // (Release 246: the greeting stands over the day)
  await expect(page.locator(".k-skel-box")).toHaveCount(0, { timeout: 30_000 });
  // USD/INR is a rate, not an amount of rupees; gold says what it is priced in
  const fx = page.locator('.mine-mkt[data-market="usdinr"]');
  await expect(fx).not.toContainText("₹");
  const v = fx.locator(".mine-mkt-v");
  if (await v.count()) await expect(v).toHaveText(/^\d[\d,]*\.\d{2}$/);
  // (changed on purpose, 30 Dec 2026, the approved My space: gold is in rupees for 10 grams, India's own price, unless the person picks dollars)
  await expect(page.locator('.mine-mkt[data-market="gold"]')).toContainText(/₹[\d,]+\s*for 10 g|Not available/);
  // VR4-owner-1: the dollar and gold are coloured by their own direction like the indices: a green or red pill and line, never grey and blue
  for (const id of ["usdinr", "gold"]) {
    const tile = page.locator(`.mine-mkt[data-market="${id}"]`);
    if (!(await tile.locator(".k-delta").count())) continue;
    expect(await tile.locator(".k-delta").getAttribute("class"), id).toMatch(/\b(up|down)\b/);
    expect(await tile.locator("svg.k-spark").getAttribute("class"), id).toMatch(/\b(up|down)\b/);
  }
  const nw = page.getByTestId("mine-networth");
  // VR1-005: no boxed placeholder chart until there is a history to draw: the figure stands alone
  await expect(nw.getByTestId("mine-nw-placeholder")).toHaveCount(0);
  await expect(nw.locator("svg.k-spark")).toHaveCount(0);
  await sane(page, errors, phone);
  if (SHOTS) {
    await page.emulateMedia({ colorScheme: phone ? "light" : "dark" });
    await page.screenshot({ path: `${SHOTS}/my-space-${phone ? "400-light" : "1300-dark"}.png`, fullPage: true });
  }
});

test("the AI assistant, Get the app and Invite friends pages have no eyebrow repeating their title (the breadcrumb says My space)", async ({ page }) => {
  const errors = await signIn(page, ADMIN, "/assistant");
  for (const [path, title] of [["/assistant", "Connect an AI assistant"], ["/app", "Get the app"], ["/invite", "Invite friends"]]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible({ timeout: 30_000 });
    await expect(page.locator("main .k-page-head .k-eyebrow")).toHaveCount(0);           // DI-019: "SETTINGS / Settings"
    await expect(page.getByRole("navigation", { name: "Breadcrumb" })).toContainText("My space");
  }
  expect(errors).toEqual([]);
});
