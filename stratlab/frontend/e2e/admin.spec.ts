import { expect, test, type Page } from "@playwright/test";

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

// Feedback added (owner, 4 Nov: the Help & feedback inbox); Social added (changed on purpose, social103: the daily X and LinkedIn post)
// (changed on purpose, admin209: the sections in four groups, Customers, Outreach, Data and decks and Site, and Decks and engines added)
const SECTIONS = ["Overview", "Users and growth", "Money", "Feedback", "Social", "Emails", "Data and jobs", "Quality", "Library", "Decks and engines", "System"];

test("admin: a left menu of grouped sections, each its own address, and the old tab links still land", async ({ page }) => {
  const errors = await open(page, "/admin", "Needs your attention");
  const menu = page.getByRole("navigation", { name: "Admin sections" });
  await expect(menu.getByRole("link")).toHaveText(SECTIONS.map((s) => new RegExp(`^${s}`)));
  await expect(menu.getByRole("link", { name: /^Overview/ })).toHaveAttribute("aria-current", "page");
  for (const [name, path, heading] of [["Users and growth", "/admin/users", "Paper trading now"], ["Money", "/admin/money", "Prices outside India"], ["Data and jobs", "/admin/data", "Background jobs"],
    ["Quality", "/admin/quality", "Rates and rules"], ["System", "/admin/system", "Check every feature"], ["Library", "/admin/library", "Kept for everyone"], ["Decks and engines", "/admin/engines", "Themes: how each is served"], ["Feedback", "/admin/feedback", "Feedback ("], ["Social", "/admin/social", "Last posts"], ["Emails", "/admin/emails", "Confirm your email"]] as const) {
    await menu.getByRole("link", { name }).click();
    await expect(page).toHaveURL(new RegExp(`${path}$`));
    await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
    await expect(page.getByText(heading, { exact: false }).first()).toBeVisible({ timeout: 30_000 });
  }
  // the old ?tab= links redirect to the section that took over
  for (const [old, now] of [["services", "/admin/system"], ["checks", "/admin/data"], ["users", "/admin/users"], ["billing", "/admin/money"]]) {
    await page.goto(`/admin?tab=${old}`);
    await expect(page).toHaveURL(new RegExp(`${now}$`), { timeout: 30_000 });
  }
  await page.goto("/admin?tab=overview");
  await expect(page).toHaveURL(/\/admin\?tab=overview$/);
  await expect(page.getByText("Needs your attention")).toBeVisible();
  await page.goto("/admin/nowhere");
  await expect(page).toHaveURL(/\/admin$/);
  await sane(page, errors);
});

test("admin: the breadcrumb says Mine > Admin, and only an admin gets in", async ({ page }) => {
  const errors = await open(page, "/admin/data", "Background jobs");
  await expect(page.getByRole("navigation", { name: /breadcrumb/i }).getByText("Admin")).toBeVisible();
  // the NIFTY 100's business updates coverage line, from what is stored (LO1-3)
  await expect(page.getByTestId("adm-biz-coverage")).toContainText(/NIFTY 100(: \d+ of \d+ have a business update read in the last 120 days|'s list of stocks)/, { timeout: 30_000 });
  // the IPO offer documents' queue as a table, in sight (SECMEM 4): today's summaries against the cap, the backlog and its days
  // (a table on a desktop, the kit's two-column stack on a phone: read by its words either way)
  const ipo = page.getByLabel("IPO offer documents: today and the backlog");
  await expect(ipo.getByText("Summaries today, catch-up")).toBeVisible({ timeout: 30_000 });
  await expect(ipo.getByText(/^\d+ of 120$/)).toBeVisible();
  for (const row of ["Summaries today, asked for", "Waiting for a summary", "Still to read"]) await expect(ipo.getByText(row).first()).toBeVisible();
  await expect(ipo.getByText(/(About \d+ days? at 120 a day|None waiting)/).first()).toBeVisible();
  // how far the company pages are rebuilt to the current facts version, per market (owner, 13 Nov): N of M, or not counted yet
  const rebuild = page.getByLabel(/^Company pages at facts version \d+$/);
  // (on a phone the note sits under the market's name in the same cell: read by how the cell starts)
  for (const market of [/^India/, /^US/]) await expect(rebuild.getByText(market).first()).toBeVisible({ timeout: 30_000 });
  await expect(rebuild.getByText(/^(\d[\d,]* of \d[\d,]*|Not counted yet)$/).first()).toBeVisible();
  await sane(page, errors);
});

test("admin overview: what needs you, a light with a word on every service and feed, and today's numbers", async ({ page }, info) => {
  const errors = await open(page, "/admin", "Needs your attention");
  // (changed on purpose, admin209: the key numbers come first as eight tiles; today's revenue and the server errors sit in Today and this month)
  const key = page.getByRole("list", { name: "Key numbers" });
  await expect(key.getByRole("listitem")).toHaveCount(8);
  for (const label of ["Users", "Sign-ups by week", "Active users, last 7 days", "Paying users", "Revenue, last 30 days", "Claude spend", "Data freshness", "Jobs failing"])
    await expect(key.getByText(label, { exact: true })).toBeVisible();
  await expect(page.getByTestId("key-weeks")).toContainText(/\d+\s*this week · \d+ last week/);         // (R210: the count, its words beneath it)
  await expect(page.getByTestId("key-fresh")).toContainText(/\d+ of \d+ OK/, { timeout: 30_000 });
  // paid plans the owner gave are told apart from paying users (no payments are connected in the fake world)
  await expect(page.getByTestId("key-paid")).toContainText(/\d+ on a plan you gave, not paying/);
  await expect(page.getByRole("region", { name: "Today and this month" }).getByText(/Revenue today|Server errors/)).toHaveCount(2);
  const services = page.getByRole("list", { name: "Services" });
  await expect(services.getByRole("listitem").first()).toBeVisible({ timeout: 30_000 });
  // the feeds that need a look are in view; the OK ones are one line until opened (DJ-008)
  const feeds = page.getByRole("region", { name: "Data feeds" });
  await expect(feeds.getByTestId("feeds-summary")).toContainText(/\d+ (OK|Check|Problem)/, { timeout: 30_000 });
  const fold = feeds.getByTestId("feeds-ok");
  if (await fold.count()) {
    await expect(fold).not.toHaveAttribute("open", /.*/);
    await fold.locator("summary").click();
  }
  await expect(feeds.getByRole("listitem").first()).toBeVisible({ timeout: 30_000 });
  for (const list of [services, feeds]) {
    const items = await list.getByRole("listitem").all();
    expect(items.length).toBeGreaterThan(3);
    for (const item of items) await expect(item, "every light carries its word").toContainText(/(OK|Check|Problem)/);
  }
  for (const feed of ["Market breadth", "ETF price against NAV", "Fund costs (TER)", "Exchange holidays"]) await expect(feeds.getByText(feed)).toBeVisible();
  await expect(services.getByText("AI providers")).toBeVisible();
  if (info.project.name === "phone") await expect(page.getByRole("navigation", { name: "Admin sections" })).toBeVisible();
  await sane(page, errors);
  await shot(page, "admin-overview", info);
});

test("admin data and jobs: last run, next run, Run now and a log for each job; the ETF 'Read now' calls the new route", async ({ page }, info) => {
  const sent: string[] = [];
  await page.route((u) => u.pathname === "/admin/etf-gaps/refresh", async (r) => {
    sent.push(r.request().method());
    await r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ etfs: 5, as_of: "2026-10-05", job: {} }) });
  });
  const boxes: string[] = [];
  page.on("dialog", (d) => { boxes.push(d.message()); void d.dismiss(); });
  const errors = await open(page, "/admin/data", "Background jobs");
  const table = page.getByRole("table", { name: "Background jobs" });
  await allJobs(page);
  await expect(table.getByRole("columnheader", { name: "Last finished run" })).toBeVisible();      // (LIVE3-006: not the running run's time)
  await expect(table.getByText(/Next run: Every day, and every 12 hours/)).toBeVisible();      // (Release 242: read each day, not only on a visit)
  for (const job of ["Market breadth", "Positioning", "ETF price against NAV", "Fund costs (TER)", "Exchange holidays", "Results calendar", "Corporate actions", "F&O contract changes"])
    await expect(table.getByRole("rowheader", { name: new RegExp(`^${job.replace(/[()&]/g, "\\$&")}`) })).toBeVisible();
  const etf = table.getByRole("row", { name: /ETF price against NAV/ });
  await etf.getByRole("button", { name: "Read now: ETF price against NAV" }).click();
  await expect.poll(() => sent).toEqual(["POST"]);
  await expect(page.getByRole("status").first()).toContainText("read 5 ETFs");
  await etf.getByRole("button", { name: "Log of ETF price against NAV" }).click();
  const log = page.getByRole("dialog", { name: "ETF price against NAV: log" });
  await expect(log).toContainText("Next run");
  await expect(log).toContainText("Run from here, this visit");
  await shot(page, "admin-data-log", info);
  await log.getByRole("button", { name: "Close" }).click();
  await expect(log).toHaveCount(0);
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
  const errors = await open(page, "/admin/users", "Paper trading now");
  const box = page.getByRole("searchbox", { name: "Search users by email" });
  await expect(box).toBeVisible();
  await box.fill("owner");
  await expect.poll(() => queries.at(-1)).toBe("owner");
  await expect(page.getByRole("table", { name: "Users" }).getByRole("rowheader", { name: /owner@example\.com/ }).first()).toBeVisible({ timeout: 30_000 });
  await box.fill("nobody-matches-this");
  await expect(page.getByText("No users match")).toBeVisible({ timeout: 30_000 });
  await box.fill("");
  // the launch offer: Start now opens a question in the page; Cancel changes nothing
  const card = page.getByRole("region", { name: "Launch offer" });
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
  const errors = await open(page, "/admin/users", "Paper trading now");
  const table = page.getByRole("table", { name: "Users" });
  await expect(table.getByRole("rowheader").first()).toBeVisible({ timeout: 30_000 });
  // no red button on every row: one … button opens the user's actions
  await expect(table.getByRole("button", { name: /Delete|Change plan/ })).toHaveCount(0);
  await expect(table.getByRole("button", { name: /^Actions for / }).first()).toBeVisible();
  // (changed on purpose, site87, owner 21 Nov: no paging on a list; every user is in the table, which scrolls inside a block no taller
  // than the screen, its header row in view)
  await expect(page.getByRole("navigation", { name: "Pages" })).toHaveCount(0);
  const usersBox = await table.evaluate((t) => { let el: HTMLElement | null = t as HTMLElement; while (el && getComputedStyle(el).overflowY !== "auto" && getComputedStyle(el).overflowY !== "scroll") el = el.parentElement; return el ? el.getBoundingClientRect().height : t.getBoundingClientRect().height; });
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

test("admin: Overview, Data and jobs and System tell a service's state in the same words", async ({ page }, info) => {
  const errors = await open(page, "/admin", "Needs your attention");
  const services = page.getByRole("list", { name: "Services" });
  await expect(services.getByRole("listitem").first()).toBeVisible({ timeout: 30_000 });
  const tile = async (label: string) => {
    const t = services.getByRole("listitem").filter({ hasText: label });
    return { word: (await t.locator(".k-light").innerText()).trim(), detail: (await t.locator(".k-health-d").innerText()).trim() };
  };
  const feed = await tile("Live price feed"), broker = await tile("Broker data (India)"), mail = await tile("Alert emails");
  await expect(page.getByRole("region", { name: "Needs your attention" })).not.toContainText("(SMTP) settings are missing");
  await page.getByRole("navigation", { name: "Admin sections" }).getByRole("link", { name: "Data and jobs" }).click();
  const rows = page.getByRole("list", { name: "India broker data" });
  for (const [label, t] of [["Live price feed", feed], ["Broker data (India)", broker]] as const) {
    const row = rows.getByRole("listitem").filter({ hasText: label });
    await expect(row.locator(".k-light")).toHaveText(t.word, { timeout: 30_000 });
    await expect(row).toContainText(t.detail);
  }
  // a job's problem is in words: no raw error class, and the SQL for storage is folded away
  const jobs = page.getByRole("table", { name: "Background jobs" });
  await expect(jobs.getByRole("rowheader").first()).toBeVisible({ timeout: 30_000 });
  await allJobs(page);
  await expect(jobs).not.toContainText(/\(\w*(Error|Exception)\)/);
  await expect(jobs.getByRole("row", { name: /^Market events/ })).not.toContainText("Problem");
  if (await page.getByRole("button", { name: "Copy SQL" }).count()) {
    await expect(page.getByLabel("The SQL to run")).toBeHidden();
    await page.getByTestId("storage-sql").locator("summary").click();
    await expect(page.getByLabel("The SQL to run")).toBeVisible();
  }
  await page.getByRole("navigation", { name: "Admin sections" }).getByRole("link", { name: "System" }).click();
  const mailRow = page.getByRole("list", { name: "Other services" }).getByRole("listitem").filter({ hasText: "Alert emails" });
  await expect(mailRow.locator(".k-light")).toHaveText(mail.word, { timeout: 30_000 });
  if (mail.word !== "OK") for (const v of ["RESEND_API_KEY", "BREVO_API_KEY", "SMTP_HOST"]) await expect(mailRow).toContainText(v);
  await sane(page, errors);
  await shot(page, "admin-system-after", info);
});

test("admin emails: 36 kinds listed, each shown in a frame with no scripts at a desktop or a phone width, or as text", async ({ page }, info) => {
  const errors = await open(page, "/admin/emails", "Confirm your email");
  const list = page.getByRole("list", { name: "Emails", exact: true });
  await expect(list.getByRole("listitem")).toHaveCount(36, { timeout: 30_000 });   // (changed on purpose, admin209: follow211 added the follow email; rel188: mail188 adds the results-day note and the weekly Portfolio X-ray, owner "keep sending mails"; rel105: auto105 adds four emails that stay off until the owner approves them: growth welcome, growth day 2, founding reminder, free deck)
  await shot(page, "admin-emails", info);
  await list.getByRole("link", { name: /Market brief, India \(daily\)/ }).click();
  await expect(page).toHaveURL(/\/admin\/emails\/market_in$/);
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
  await expect(page).toHaveURL(/\/admin\/emails$/);
  await sane(page, errors);
});

test("admin system: 'Error alerts (Sentry)' says on or off, and 'Send a test error' answers on the card (owner, 4 Nov)", async ({ page }) => {
  const errors = await open(page, "/admin/system", "Server errors");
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

test("admin quality and system open with their cards", async ({ page }, info) => {
  let errors = await open(page, "/admin/quality", "Reported strategies");
  await expect(page.getByRole("radio", { name: "US" })).toBeVisible();
  await page.getByRole("radio", { name: "US" }).click();
  await expect(page.getByText("Whole market: US").first()).toBeVisible({ timeout: 30_000 });
  await sane(page, errors);
  await shot(page, "admin-quality", info);
  errors = await open(page, "/admin/system", "Server errors");
  for (const card of ["Other services", "AI", "Check every feature", "Real prices for testing"]) await expect(page.getByRole("region", { name: card }).first()).toBeVisible();
  await sane(page, errors);
  await shot(page, "admin-system", info);
  errors = await open(page, "/admin/money", "Prices outside India");
  await expect(page.getByRole("region", { name: "Payments", exact: true })).toBeVisible();
  await expect(page.getByRole("region", { name: "Subscriptions and payments" })).toBeVisible();     // read from Razorpay (DJ-016)
  await sane(page, errors);
  await shot(page, "admin-money", info);
});
