import { worldDate, expect, test, type Page } from "@playwright/test";
import { GROUPS, pagesOf, PLACES, placePath } from "../src/pages/admin/places";
import { openRow } from "./calm-kit";

// Admin as an area: its own left menu, a page per job at /admin/..., the old ?tab= links still working, a health light with
// a word for every service and feed, "Run now" and a log for every job, a confirm box in the page (never the browser's),
// and the 25 emails shown in a sandboxed frame at a desktop or a phone width. Signed in as the fake world's site owner.
const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };
const SHOTS = process.env.E2E_SHOTS;

async function open(page: Page, path: string, ready: string) {
  const errors: string[] = [];
  // the test's own sign-in script also runs inside the email frame, whose sandbox rightly refuses it localStorage: not the page's error
  page.on("pageerror", (e) => { if (!/allow-same-origin/.test(e.message)) errors.push(e.message); });
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  const ask = page.getByText("What brings you here?");
  await ask.waitFor({ timeout: 4000 }).then(() => page.getByRole("button", { name: /All of it/ }).first().click()).catch(() => undefined);
  await expect(page.getByText(ready, { exact: false }).filter({ visible: true }).first()).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(300);
  return errors;
}

// the jobs table shows a page of rows at a time on a phone: open them all before looking for one by name
async function allJobs(page: Page) {
  const more = page.getByRole("button", { name: /^Show \d+ more$/ });
  for (let i = 0; i < 10 && (await more.count()); i++) await more.first().click();
}

async function sane(page: Page, errors: string[]) {
  expect(errors, "uncaught errors in the page").toEqual([]);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  const text = await page.locator("main").innerText();
  for (const bad of [/\bNaN\b/, /\bundefined\b/, /\[object Object\]/, /\bInfinity\b/]) expect(text, `"${bad}" on the page`).not.toMatch(bad);
}

async function shot(page: Page, name: string, info: { project: { name: string } }) {
  if (!SHOTS) return;
  const phone = info.project.name === "phone";
  await page.emulateMedia({ colorScheme: phone ? "light" : "dark" });
  await page.waitForTimeout(250);
  await page.screenshot({ path: `${SHOTS}/${name}-${phone ? "400-light" : "1300-dark"}.png`, fullPage: true });
}

// (changed on purpose, the Admin redesign, 26 Dec 2026, owner: "redesign admin", "every fucking data point"): seven groups of pages, each page one job; the menu, the
// search box and Home all read the same list (src/pages/admin/places.ts), and unit/admin245.test.mjs holds every tool to a page of its own
test("admin: a left menu of seven groups, every page its own address under its own name, and the old links still land", async ({ page }, info) => {
  test.setTimeout(240_000);
  const phone = info.project.name === "phone";
  const errors = await open(page, "/admin", "Everything in Admin");
  const menu = page.getByRole("navigation", { name: "Admin pages" });
  await expect(menu.locator(".adm-link")).toHaveText(["Home", ...GROUPS.map((g) => g.label)].map((l) => new RegExp(`^${l}`)));
  await expect(menu.getByRole("link", { name: /^Home/ })).toHaveAttribute("aria-current", "page");
  // Home lists every page there is
  for (const p of PLACES) await expect(page.getByRole("region", { name: "Everything in Admin" }).getByRole("link", { name: p.label, exact: true })).toHaveAttribute("href", placePath(p));
  // (changed on purpose, 30 Dec 2026, the overhaul, the approved picture 33: the menu lists the joined pages, and each part of one is a box at its top with its own address and name)
  const h1 = page.getByRole("heading", { level: 1 });
  for (const g of GROUPS) {
    await menu.locator(".adm-link", { hasText: g.label }).click();
    for (const [i, p] of pagesOf(g.id).entries()) {
      if (i && phone) { await page.getByTestId("admin-pages").selectOption({ label: p.label }); }
      else if (i) await menu.locator(".adm-page").getByText(p.label, { exact: true }).click();
      await expect(h1).toHaveText(p.label, { timeout: 30_000 });
      const parts = page.getByRole("navigation", { name: `${p.label}: its parts` });
      for (const [k, t] of p.parts.entries()) {
        const place = PLACES.find((x) => `${x.group}/${x.path}` === t.at)!;
        if (k) await parts.getByRole("link", { name: new RegExp(`^${t.name}`) }).click();
        await expect(page).toHaveURL(new RegExp(`${placePath(place)}(\\?|$)`));
        await expect(page.getByRole("heading", { level: p.parts.length > 1 ? 2 : 1, name: place.label, exact: true }).first()).toBeVisible({ timeout: 30_000 });
        if (p.parts.length > 1) await expect(parts.locator('[aria-current="page"]')).toHaveCount(1);
      }
    }
  }
  // the old addresses and the ?tab= links open the page that took over
  for (const [old, now] of [["/admin?tab=services", "/admin/system/services"], ["/admin?tab=checks", "/admin/data/jobs"], ["/admin?tab=users", "/admin/people/users"], ["/admin?tab=billing", "/admin/money/payments"],
    ["/admin/users", "/admin/people/users"], ["/admin/money", "/admin/money/payments"], ["/admin/data", "/admin/data/jobs"], ["/admin/quality", "/admin/checks/market"], ["/admin/library", "/admin/decks/kept"], ["/admin/engines", "/admin/decks/themes"],
    ["/admin/feedback", "/admin/people/feedback"], ["/admin/social", "/admin/posts/linkedin"], ["/admin/emails/market_in", "/admin/posts/emails/market_in"]]) {
    await page.goto(old);
    await expect(page).toHaveURL(new RegExp(`${now}$`), { timeout: 30_000 });
  }
  await page.goto("/admin?tab=overview");
  await expect(page).toHaveURL(/\/admin\?tab=overview$/);
  await expect(page.getByText("Everything in Admin")).toBeVisible();
  await page.goto("/admin/nowhere");
  await expect(page).toHaveURL(/\/admin$/);
  await sane(page, errors);
});

test("admin: Find in Admin opens a page, a job or a source by its name, from the keyboard", async ({ page }) => {
  const errors = await open(page, "/admin", "Everything in Admin");
  const box = page.getByRole("combobox", { name: "Find in Admin" });
  await page.keyboard.press("/");
  await expect(box).toBeFocused();
  await expect(page.getByRole("dialog")).toHaveCount(0);      // the site's own search doesn't open over it
  await box.fill("refund");
  await expect(page.getByRole("listbox", { name: "Found in Admin" }).getByRole("option").first()).toContainText("Refund check");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/admin\/money\/refunds$/);
  await box.fill("market breadth");
  await page.getByRole("option", { name: /Market breadth\s*Job/ }).click();
  await expect(page.getByRole("dialog", { name: "Market breadth: log" })).toBeVisible({ timeout: 30_000 });
  await page.keyboard.press("Escape");
  await box.fill("nothing-is-called-this");
  await expect(page.getByText("Nothing in Admin has that name.")).toBeVisible();
  await sane(page, errors);
});

test("admin: the breadcrumb says Mine > Admin, and only an admin gets in", async ({ page }) => {
  const errors = await open(page, "/admin/data/updates", "Business updates");
  await expect(page.getByRole("navigation", { name: /breadcrumb/i }).getByText("Admin")).toBeVisible();
  // the NIFTY 100's business updates coverage line, from what is stored (LO1-3)
  await expect(page.getByTestId("adm-biz-coverage")).toContainText(/NIFTY 100(: \d+ of \d+ have a business update read in the last 120 days|'s list of stocks)/, { timeout: 30_000 });
  // the IPO offer documents' queue as a table, in sight (SECMEM 4): today's summaries against the cap, the backlog and its days
  // (a table on a desktop, the kit's two-column stack on a phone: read by its words either way)
  await page.goto("/admin/data/ipos");
  const ipo = page.getByLabel("IPO offer documents: today and the backlog");
  await expect(ipo.getByText("Summaries today, catch-up")).toBeVisible({ timeout: 30_000 });
  await expect(ipo.getByText(/^\d+ of 120$/)).toBeVisible();
  for (const row of ["Summaries today, asked for", "Waiting for a summary", "Still to read"]) await expect(ipo.getByText(row).first()).toBeVisible();
  await expect(ipo.getByText(/(About \d+ days? at 120 a day|None waiting)/).first()).toBeVisible();
  // how far the company pages are rebuilt to the current facts version, per market (owner, 13 Nov): N of M, or not counted yet
  await page.goto("/admin/decks/rebuild");
  const rebuild = page.getByLabel(/^Company pages at facts version \d+$/);
  // (on a phone the note sits under the market's name in the same cell: read by how the cell starts)
  for (const market of [/^India/, /^US/]) await expect(rebuild.getByText(market).first()).toBeVisible({ timeout: 30_000 });
  await expect(rebuild.getByText(/^(\d[\d,]* of \d[\d,]*|Not counted yet)$/).first()).toBeVisible();
  await sane(page, errors);
});

test("admin home: what needs you, four key numbers, every job and source at a glance, and the rest of the numbers closed under them", async ({ page }, info) => {
  const errors = await open(page, "/admin", "Everything in Admin");
  const phone = info.project.name === "phone";
  // what needs the owner comes first, counted in the title, each with its way there
  const need = page.getByRole("region", { name: "Needs your attention" });
  const words = ["Nothing needs", "One thing needs", "Two things need", "Three things need", "Four things need", "Five things need", "Six things need", "Seven things need", "Eight things need", "Nine things need"];
  const n = await need.getByRole("listitem").count();
  expect(n).toBeGreaterThan(1);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(`${words[n] ?? `${n} things need`} you`);
  await expect(need.getByRole("link")).toHaveCount(n);
  const key = page.getByRole("region", { name: "Key numbers" });
  expect(await need.evaluate((el) => el.getBoundingClientRect().top)).toBeLessThan(await key.evaluate((el) => el.getBoundingClientRect().top));
  // four across on a desktop, two on a phone, each a way to its page
  await expect(key.getByRole("link")).toHaveCount(4);
  for (const label of ["People", "Paying", "Money in 30 days", "AI spend this month"]) await expect(key.getByText(label, { exact: true })).toBeVisible();
  const tops = await key.getByRole("link").evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().top)));
  expect(new Set(tops).size).toBe(phone ? 2 : 1);
  await expect(page.getByTestId("key-users").getByRole("img", { name: /^Sign-ups by week, oldest first: (\d+, ){7}\d+$/ })).toBeVisible();
  await expect(page.getByTestId("key-users")).toContainText(/\d+ joined this week/);
  // paid plans the owner gave are told apart from paying users (no payments are connected in the fake world)
  await expect(page.getByTestId("key-paid")).toContainText(/\d+ on a plan you gave, not paying/);
  // every job is a square and every source a line
  await expect(page.getByTestId("feeds-summary")).toHaveText(/^\d+ of \d+ fine$/, { timeout: 30_000 });
  const jobs = page.getByRole("region", { name: "Jobs that run by themselves" }), of = Number((await page.getByTestId("feeds-summary").innerText()).match(/of (\d+)/)![1]);
  await expect(jobs.locator('a[href*="?job="]')).toHaveCount(of);
  await expect(page.getByRole("region", { name: "Where the data comes from" }).getByRole("listitem")).toHaveCount(10);
  // the rest of the numbers: the figures are always open, the lights are tabs
  const table = page.getByLabel("Today and this month");
  for (const row of ["Money today", "Joined today", "Joined this week", "Active in 7 days", "On Free, Basic and Pro", "Experiments this month", "AI builds this month", "AI reads this month", "Emails sent today", "Paper trading sessions now",
    "Server errors since the restart", "Jobs and sources that are fine", "Jobs failing", "AI spend"]) await expect(table.getByRole("rowheader").filter({ hasText: new RegExp(`^${row}`) }).first()).toBeVisible();      // on a phone its note is in the same cell
  const services = page.getByRole("list", { name: "Services" }), feeds = page.getByRole("list", { name: "Every job" });
  for (const [id, list] of [["services", services], ["feeds", feeds]] as const) {
    await openRow(page, id);
    const items = await list.getByRole("listitem").all();
    expect(items.length).toBeGreaterThan(3);
    for (const item of items) await expect(item, "every light carries its word").toContainText(/(OK|Check|Problem|Not run yet)/);      // (30 Dec 2026: a job that waits for its first hour says so)
  }
  for (const feed of ["Market breadth", "ETF price against NAV", "Fund costs (TER)", "Exchange holidays"]) await expect(feeds.getByText(feed)).toBeVisible();
  await expect(page).toHaveURL(/open=feeds/);
  await openRow(page, "services");
  await expect(services.getByText("AI providers")).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Admin pages" })).toBeVisible();
  await sane(page, errors);
  await shot(page, "admin-home", info);
});

test("admin jobs: last run, next run, Run now and a log for each job; the ETF 'Read now' calls the new route", async ({ page }, info) => {
  const sent: string[] = [];
  await page.route((u) => u.pathname === "/admin/etf-gaps/refresh", async (r) => {
    sent.push(r.request().method());
    await r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ etfs: 5, as_of: "2026-10-05", job: {} }) });
  });
  const boxes: string[] = [];
  page.on("dialog", (d) => { boxes.push(d.message()); void d.dismiss(); });
  const errors = await open(page, "/admin/data/jobs?open=all-jobs", "All jobs");
  const table = page.getByRole("table", { name: "Background jobs" });
  await allJobs(page);
  await expect(table.getByRole("columnheader", { name: "Last finished run" })).toBeVisible();      // (LIVE3-006: not the running run's time)
  await expect(table.getByText(/Next run: Every day, and every 12 hours/)).toBeVisible();      // (Release 242: read each day, not only on a visit)
  for (const job of ["Market breadth", "Positioning", "ETF price against NAV", "Fund costs (TER)", "Exchange holidays", "Results calendar", "Corporate actions", "F&O contract changes"])
    await expect(table.getByRole("rowheader", { name: new RegExp(`^${job.replace(/[()&]/g, "\\$&")}`) })).toBeVisible();
  const etf = table.getByRole("row", { name: /ETF price against NAV/ });
  await etf.getByRole("button", { name: "Read now: ETF price against NAV" }).click();
  await expect.poll(() => sent).toEqual(["POST"]);
  await expect(page.getByRole("status").filter({ hasText: "read 5 ETFs" })).toBeVisible();
  await etf.getByRole("button", { name: "Log of ETF price against NAV" }).click();
  const log = page.getByRole("dialog", { name: "ETF price against NAV: log" });
  await expect(log).toContainText("Next run");
  await expect(log).toContainText("Run from here, this visit");
  await shot(page, "admin-data-log", info);
  await log.getByRole("button", { name: "Close" }).click();
  await expect(log).toHaveCount(0);
  await page.goto("/admin/data/holidays");
  // five columns, a row per market: cards on a phone (CK-2, R18: no figure behind a sideways swipe), a table on a laptop
  await expect(page.getByRole("region", { name: info.project.name === "phone" ? "Holidays by market, as cards" : "Holidays by market, scrolls sideways" })).toBeVisible();
  expect(boxes).toEqual([]);
  await sane(page, errors);
  await shot(page, "admin-data", info);
});

test("admin users: search by email, and the launch offer asks in the page, never with a browser box", async ({ page }, info) => {
  const boxes: string[] = [];
  page.on("dialog", (d) => { boxes.push(d.message()); void d.dismiss(); });
  const queries: string[] = [];
  await page.route((u) => u.pathname === "/admin/users", (r) => { queries.push(new URL(r.request().url()).searchParams.get("q") ?? ""); return r.fallback(); });
  const errors = await open(page, "/admin/people/users", "Everyone with an account");
  const box = page.getByRole("searchbox", { name: "Search users by email" });
  await expect(box).toBeVisible();
  await box.fill("owner");
  await expect.poll(() => queries.at(-1)).toBe("owner");
  await expect(page.getByRole("table", { name: "Users" }).getByRole("rowheader", { name: /owner@example\.com/ }).first()).toBeVisible({ timeout: 30_000 });
  await box.fill("nobody-matches-this");
  await expect(page.getByText("No users match")).toBeVisible({ timeout: 30_000 });
  await box.fill("");
  // the launch offer: Start now opens a question in the page; Cancel changes nothing
  await page.goto("/admin/money/offers");
  const card = page.getByRole("region", { name: "Launch offer" });
  await expect(card).toBeVisible({ timeout: 30_000 });
  const start = card.getByRole("button", { name: "Start now" });
  if (await start.count()) {
    await start.click();
    const ask = page.getByRole("dialog", { name: /Start the launch offer for \d+ days\?/ });
    await expect(ask).toBeVisible();
    await ask.getByRole("button", { name: "Cancel" }).click();
    await expect(ask).toHaveCount(0);
  }
  expect(boxes, "no browser box opened").toEqual([]);
  await sane(page, errors);
  await shot(page, "admin-users", info);
});

test("admin users: a calm table filtered by plan, a … button per row, and deleting data asks for the email typed in", async ({ page }, info) => {
  const boxes: string[] = [];
  page.on("dialog", (d) => { boxes.push(d.message()); void d.dismiss(); });
  const queries: string[] = [];
  await page.route((u) => u.pathname === "/admin/users", (r) => { queries.push(new URL(r.request().url()).search); return r.fallback(); });
  const erased: string[] = [];
  await page.route((u) => /\/admin\/users\/[^/]+\/delete-data$/.test(u.pathname), async (r) => {        // nobody's data is really deleted
    erased.push(new URL(r.request().url()).pathname);
    await r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, failed: [], done: [] }) });
  });
  const errors = await open(page, "/admin/people/users", "Everyone with an account");
  const table = page.getByRole("table", { name: "Users" });
  await expect(table.getByRole("rowheader").first()).toBeVisible({ timeout: 30_000 });
  // no red button on every row: one … button opens the user's actions
  await expect(table.getByRole("button", { name: /Delete|Change plan/ })).toHaveCount(0);
  await expect(table.getByRole("button", { name: /^Actions for / }).first()).toBeVisible();
  // (changed on purpose, site87, owner 21 Nov: no paging on a list; every user is in the table, which scrolls inside a block no taller
  // than the screen, its header row in view)
  await expect(page.getByRole("navigation", { name: "Pages", exact: true })).toHaveCount(0);
  // (changed on purpose, admin245 and the phone lists rule, scrollRows.ts: the list is the last thing on its page now, so on a phone it moves with the page)
  const usersBox = info.project.name === "phone" ? 0 : await table.evaluate((t) => { let el: HTMLElement | null = t as HTMLElement; while (el && getComputedStyle(el).overflowY !== "auto" && getComputedStyle(el).overflowY !== "scroll") el = el.parentElement; return el ? el.getBoundingClientRect().height : t.getBoundingClientRect().height; });
  expect(usersBox, "the users' block fits the screen").toBeLessThanOrEqual(page.viewportSize()!.height);
  // filter by plan, sent to the server
  await page.getByRole("radiogroup", { name: "Plan" }).getByRole("radio", { name: "Pro" }).click();
  await expect.poll(() => queries.at(-1)).toContain("plan=pro");
  await expect(table.locator("tbody tr").first()).toContainText("Pro");
  for (const row of await table.locator("tbody tr").all()) await expect(row).toContainText(/Pro/);
  await expect(table).not.toContainText("2099");
  await shot(page, "admin-users-pro", info);
  // search too, then the row's actions
  await page.getByRole("searchbox", { name: "Search users by email" }).fill("load2@");
  await expect(table.getByRole("rowheader")).toHaveText(["load2@example.com"], { timeout: 30_000 });
  await table.getByRole("button", { name: "Actions for load2@example.com" }).click();
  const box = page.getByRole("dialog", { name: "load2@example.com" });
  await expect(box).toContainText("Given · no end date");
  await box.getByRole("button", { name: "Delete data…" }).click();
  const ask = page.getByRole("dialog", { name: "Delete the data of load2@example.com?" });
  const go = ask.getByRole("button", { name: "Delete this user's data" });
  await expect(go).toBeDisabled();
  await ask.getByLabel("Type their email to confirm").fill("load2@example");
  await expect(go).toBeDisabled();
  await shot(page, "admin-users-delete", info);
  await ask.getByLabel("Type their email to confirm").fill("load2@example.com");
  await expect(go).toBeEnabled();
  await go.click();
  await expect(page.getByRole("status").first()).toContainText("The app data of load2@example.com is deleted.");
  expect(erased).toEqual(["/admin/users/u-load-2/delete-data"]);
  await expect(ask).toHaveCount(0);
  // R15 (owner: "can you give a option to delete user"): Delete user asks for the email typed in, then deletes (mocked: nobody is deleted)
  const removed: { path: string; body: unknown }[] = [];
  await page.route((u) => /\/admin\/users\/[^/]+\/delete-account$/.test(u.pathname), async (r) => {
    removed.push({ path: new URL(r.request().url()).pathname, body: r.request().postDataJSON() });
    await r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, closed: true, failed: [], done: [] }) });
  });
  await table.getByRole("button", { name: "Actions for load2@example.com" }).click();
  await page.getByRole("dialog", { name: "load2@example.com" }).getByRole("button", { name: "Delete user…" }).click();
  const del = page.getByRole("dialog", { name: "Delete the user load2@example.com?" });
  const kill = del.getByRole("button", { name: "Delete this user" });
  await expect(kill).toBeDisabled();
  await del.getByLabel("Type their email to confirm").fill("load2@example.co");
  await expect(kill).toBeDisabled();
  await shot(page, "admin-users-delete-user", info);
  await del.getByLabel("Type their email to confirm").fill("load2@example.com");
  await kill.click();
  await expect(page.getByRole("status").first()).toContainText("load2@example.com is deleted.");
  // (the message about their app data, still up, holds the same words, so the request itself is waited for)
  await expect.poll(() => removed.length).toBe(1);
  expect(removed).toEqual([{ path: "/admin/users/u-load-2/delete-account", body: { confirm: "load2@example.com" } }]);
  await expect(del).toHaveCount(0);
  // Change plan opens in the same box, and Back returns to the user's facts
  await table.getByRole("button", { name: "Actions for load2@example.com" }).click();
  await page.getByRole("dialog", { name: "load2@example.com" }).getByRole("button", { name: "Change plan" }).click();
  const plan = page.getByRole("dialog", { name: "Change plan: load2@example.com" });
  await expect(plan.getByRole("radiogroup", { name: "Plan" })).toBeVisible();
  await plan.getByRole("button", { name: "Back" }).click();
  await expect(page.getByRole("dialog", { name: "load2@example.com" })).toBeVisible();
  await page.keyboard.press("Escape");
  expect(boxes, "no browser box opened").toEqual([]);
  await sane(page, errors);
});

test("admin: Home, Broker login, Jobs and Services tell a service's state in the same words", async ({ page }, info) => {
  const errors = await open(page, "/admin?open=services", "Everything in Admin");
  const services = page.getByRole("list", { name: "Services" });
  await expect(services.getByRole("listitem").first()).toBeVisible({ timeout: 30_000 });
  const tile = async (label: string) => {
    const t = services.getByRole("listitem").filter({ hasText: label });
    return { word: (await t.locator(".k-light").innerText()).trim(), detail: (await t.locator(".k-health-d").innerText()).trim() };
  };
  const feed = await tile("Live price feed"), broker = await tile("Broker data (India)"), mail = await tile("Alert emails");
  await expect(page.getByRole("region", { name: "Needs your attention" })).not.toContainText("(SMTP) settings are missing");
  await page.goto("/admin/data/broker");
  const rows = page.getByRole("list", { name: "India broker data" });
  for (const [label, t] of [["Live price feed", feed], ["Broker data (India)", broker]] as const) {
    const row = rows.getByRole("listitem").filter({ hasText: label });
    await expect(row.locator(".k-light")).toHaveText(t.word, { timeout: 30_000 });
    await expect(row).toContainText(t.detail);
  }
  // a job's problem is in words: no raw error class, and the SQL for storage is folded away
  await page.goto("/admin/data/jobs?open=all-jobs");
  const jobs = page.getByRole("table", { name: "Background jobs" });
  await expect(jobs.getByRole("rowheader").first()).toBeVisible({ timeout: 30_000 });
  await allJobs(page);
  await expect(jobs).not.toContainText(/\(\w*(Error|Exception)\)/);
  await expect(jobs.getByRole("row", { name: /^Market events/ })).not.toContainText("Problem");
  await page.goto("/admin/system/storage");
  await expect(page.getByRole("region", { name: "Storage" }).first()).toBeVisible({ timeout: 30_000 });
  if (await page.getByRole("button", { name: "Copy SQL" }).count()) {
    await expect(page.getByLabel("The SQL to run")).toBeHidden();
    await page.getByTestId("storage-sql").locator("summary").click();
    await expect(page.getByLabel("The SQL to run")).toBeVisible();
  }
  await page.goto("/admin/system/services");
  const mailRow = page.getByRole("list", { name: "Other services" }).getByRole("listitem").filter({ hasText: "Alert emails" });
  await expect(mailRow.locator(".k-light")).toHaveText(mail.word, { timeout: 30_000 });
  if (mail.word !== "OK") for (const v of ["RESEND_API_KEY", "BREVO_API_KEY", "SMTP_HOST"]) await expect(mailRow).toContainText(v);
  await sane(page, errors);
  await shot(page, "admin-system-after", info);
});

test("admin emails: 36 kinds listed, each shown in a frame with no scripts at a desktop or a phone width, or as text", async ({ page }, info) => {
  const errors = await open(page, "/admin/posts/emails", "Confirm your email");
  const list = page.getByRole("list", { name: "Emails", exact: true });
  await expect(list.getByRole("listitem")).toHaveCount(36, { timeout: 30_000 });   // (changed on purpose, admin209: follow211 added the follow email; rel188: mail188 adds the results-day note and the weekly Portfolio X-ray, owner "keep sending mails"; rel105: auto105 adds four emails that stay off until the owner approves them: growth welcome, growth day 2, founding reminder, free deck)
  await shot(page, "admin-emails", info);
  await list.getByRole("link", { name: /Market brief, India \(daily\)/ }).click();
  await expect(page).toHaveURL(/\/admin\/posts\/emails\/market_in$/);
  const frame = page.locator("iframe.adm-mail-frame");
  await expect(frame).toBeVisible({ timeout: 30_000 });
  expect(await frame.getAttribute("sandbox"), "a sandbox with no permissions: no scripts, no same-origin").toBe("");
  expect(await frame.getAttribute("srcdoc")).toContain("<html");
  await expect(frame).toHaveClass(/desktop/);
  const wide = (await frame.boundingBox())!.width;
  await page.getByRole("radio", { name: "Phone" }).click();
  await expect(frame).toHaveClass(/phone/);
  const narrow = (await frame.boundingBox())!.width;
  if (info.project.name === "desktop") expect(narrow).toBeLessThan(wide);
  else expect(narrow, "on a phone both widths fit the screen").toBeLessThanOrEqual(wide);
  expect(narrow).toBeLessThanOrEqual(375);
  // the email really renders inside it
  await expect(page.frameLocator("iframe.adm-mail-frame").locator("body")).not.toBeEmpty();
  await shot(page, "admin-email-phone-width", info);
  await page.getByRole("radio", { name: "Text" }).click();
  await expect(page.locator("iframe.adm-mail-frame")).toHaveCount(0);
  await expect(page.getByLabel("Plain text of the email")).not.toBeEmpty();
  await page.getByRole("link", { name: "All emails" }).click();
  await expect(page).toHaveURL(/\/admin\/posts\/emails$/);
  await sane(page, errors);
});

test("admin system: 'Error alerts (Sentry)' says on or off, and 'Send a test error' answers on the card (owner, 4 Nov)", async ({ page }) => {
  const errors = await open(page, "/admin/system/services", "Error alerts (Sentry)");
  const row = page.getByRole("list", { name: "Other services" }).getByRole("listitem").filter({ hasText: "Error alerts (Sentry)" });
  // the test world sets no SENTRY_DSN, so the server's SDK is off and the row says so in a word
  await expect(row.locator(".k-light")).toHaveText("Off", { timeout: 30_000 });
  await expect(row).toContainText("SENTRY_DSN isn't set");
  await row.getByRole("button", { name: "Send a test error" }).click();
  // nothing to send to with Sentry off; the line stays on the card with the time. The throttle (3 an hour, the same admin on both
  // projects and on a retry) answers on the same line, so either answer is the card telling the press what happened
  await expect(page.getByTestId("sentry-sent")).toHaveText(/^Not sent \(\d\d:\d\d:\d\d\): (Sentry is off on the server\. Add SENTRY_DSN|You've sent 3 test errors this hour)/, { timeout: 30_000 });
  await sane(page, errors);
});

test("admin: the market check, services, AI, features, build and payments open with their cards", async ({ page }, info) => {
  let errors = await open(page, "/admin/checks/market", "Whole market: India");
  await expect(page.getByRole("radio", { name: "US" })).toBeVisible();
  await page.getByRole("radio", { name: "US" }).click();
  await expect(page.getByText("Whole market: US").first()).toBeVisible({ timeout: 30_000 });
  await sane(page, errors);
  await shot(page, "admin-quality", info);
  for (const [path, card] of [["checks/reported", "Reported strategies"], ["system/services", "Other services"], ["system/ai", "AI"], ["checks/features", "Check every feature"], ["system/build", "Real prices for testing"], ["money/prices", "Prices outside India"]]) {
    await page.goto(`/admin/${path}`);
    await expect(page.getByRole("region", { name: card }).first()).toBeVisible({ timeout: 30_000 });
    await sane(page, errors);
  }
  errors = await open(page, "/admin/money/payments", "Money in, by what was bought");
  await expect(page.getByText("People on each plan").first()).toBeVisible();
  await expect(page.getByRole("region", { name: "Razorpay" }).or(page.getByTestId("behind")).first()).toBeVisible();     // read from Razorpay (DJ-016), or why it couldn't be
  await sane(page, errors);
  await shot(page, "admin-money", info);
});

test("admin payments: what Razorpay gave is drawn by month and listed in full, a line each until opened, and any two days can be asked for", async ({ page }) => {
  const day = (back: number) => worldDate(-back * 864e5).toISOString().slice(0, 10), at = (back: number) => `${day(back)}T06:00:00+00:00`;
  const sub = { plan: "basic", amount: 4999, currency: "INR", paid_count: 1, user: "asha@example.com", created_at: at(3), current_end: `${day(-4)}T06:00:00+00:00` };
  await page.route(/\/admin\/billing\/activity/, (r) => r.fulfill({ json: { enabled: true, mode: "live", errors: {}, last_webhook: { at: at(1), event: "payment.captured" }, currency_plans: [], revenue_by_month: [],
    payments: [{ number: "SL-2", date: day(3), email: "asha@example.com", bought: "basic", total: 4999, currency: "INR" }, { number: "SL-1", date: day(5), email: "ravi@example.com", bought: "deck_pass", total: 99, currency: "INR" }],
    subscriptions: [{ id: "sub_1", status: "active", ...sub }, { id: "sub_2", status: "created", ...sub, user: "meena@example.com" }],
    refunds: [{ id: "rfnd_1", payment_id: "pay_9", amount: 99, currency: "INR", status: "processed", created_at: at(4) }], failed: [{ id: "pay_8", amount: 499, currency: "INR", why: "The bank said no", created_at: at(2) }] } }));
  const errors = await open(page, "/admin/money/payments", "Money in, by what was bought");
  await expect(page.getByLabel("Money in, by what was bought")).toContainText("₹5,098", { timeout: 30_000 });
  const now = page.getByLabel("Payments now");
  await expect(now).toContainText(/Renew this week\s*1/);
  await expect(now).toContainText(/Payment failed\s*1/);
  await expect(now).toContainText(/Checkouts not paid\s*1/);
  const behind = page.getByTestId("behind");
  for (const [row, words] of [["Payments", "ravi@example.com"], ["Subscriptions", "asha@example.com"], ["Unpaid checkouts", "meena@example.com"], ["Failed payments", "The bank said no"], ["Refunds", "pay_9"], ["Money by month", "₹5,098"]]) {
    // (an important part is a card that is always open; another is a box that opens: 30 Dec, the approved boxes)
    const box = behind.getByRole("button", { name: new RegExp(`^${row}`), expanded: false });
    if (await box.count()) await box.first().click();
    await expect(behind).toContainText(words);
  }
  // one plan alone, as it is in the address
  await page.goto("/admin/money/payments?plan=deck_pass");
  await expect(page.getByLabel("Money in, by what was bought")).toContainText("₹99", { timeout: 30_000 });
  await expect(page.getByLabel("Money in, by what was bought")).not.toContainText("₹5,098");
  // and two days typed: only what came in between them
  await page.goto(`/admin/money/payments?period=${encodeURIComponent(`c:${day(4)}..${day(2)}`)}`);
  await expect(page.getByLabel("Money in, by what was bought")).toContainText("₹4,999", { timeout: 30_000 });
  await sane(page, errors);
});
