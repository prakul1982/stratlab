import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { remindBox } from "./tax-kit";

// feat207cal: "Add to my calendar" on the tax pages (the tax landing, Tax tools' advance-tax tab) and the exit survey ("What stopped you?") after a
// cancel, after deleting the account and on leaving Plans, with Admin's counts. The fake world stands at Wed 28 Oct 2026 (e2e/fixtures.ts), so the
// next four advance-tax dates are 15 Dec 2026, 15 Mar, 15 Jun and 15 Sep 2027 and the ITR date (FY 2026-27) is 31 Jul 2027.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const SHOTS = process.env.E2E_SHOTS;
const DATES = ["15 Dec 2026", "15 Mar 2027", "15 Jun 2027", "31 Jul 2027", "15 Sep 2027"];
const base = { token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r" };
// each test, project and repeat its own Free account (backend/tests/fake_db.py cal207-*)
// (CAL207_RUN=1 moves to a second set, for a rerun against a world kept running: the delete test deletes its account for real)
const RUN = Number(process.env.CAL207_RUN ?? 0) * 24;
const who = (n: number, phone: boolean, repeat: number) => { const i = n * 2 + (phone ? 1 : 0) + repeat * 12 + RUN; return { token: `cal207-${i}`, id: `u-cal207-${i}`, email: `cal207${i}@example.com` }; };
type Who = ReturnType<typeof who>;

async function quiet(page: Page) {
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" || host === "demo.supabase.co" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
}

async function signIn(page: Page, request: APIRequestContext, u: Who, path: string, theme?: "light" | "dark") {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await request.put(`${API}/me/prefs`, { headers: { Authorization: `Bearer ${u.token}` }, data: { level: "some", focus: "both" } });
  await quiet(page);
  const session = { ...base, access_token: u.token, user: { id: u.id, aud: "authenticated", email: u.email, role: "authenticated", app_metadata: { provider: "google" }, user_metadata: {} } };
  await page.addInitScript(([s, t]) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); if (t) localStorage.setItem("stratlab-theme", t); }, [session, theme ?? ""] as const);
  await page.goto(path);
  return errors;
}

async function noSideScroll(page: Page) {
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
}

async function shot(page: Page, name: string, phone: boolean, el?: string) {
  if (!SHOTS) return;
  const path = `${SHOTS}/${name}-${phone ? "phone" : "desktop"}.png`;
  if (el) await page.locator(el).first().screenshot({ path });
  else await page.screenshot({ path });
}

async function checkPanel(page: Page, where: string) {
  const box = page.getByTestId(where);
  await box.getByTestId("tax-cal-open").click();
  await expect(box.getByTestId("tax-cal-open")).toHaveAttribute("aria-expanded", "true");
  const rows = box.getByTestId("tax-cal-row");
  await expect(rows).toHaveCount(5, { timeout: 30_000 });
  for (let i = 0; i < 5; i++) await expect(rows.nth(i)).toContainText(DATES[i]);
  await expect(rows.nth(3)).toContainText("Income tax return (ITR)FY 2026-27");      // the FY after a " · " drawn by the stylesheet
  await expect(rows.nth(0)).toContainText("Advance tax, 3rd instalmentFY 2026-27");
  const g = rows.nth(1).getByRole("link", { name: /to Google Calendar/ });
  const href = await g.getAttribute("href");
  expect(href).toMatch(/^https:\/\/calendar\.google\.com\/calendar\/render\?action=TEMPLATE/);
  expect(new URL(href!).searchParams.get("dates")).toBe("20270315/20270316");
  expect(new URL(href!).searchParams.get("ctz")).toBe("Asia/Kolkata");
  await expect(g).toHaveAttribute("target", "_blank");
  // the file: all five, all-day, each with a reminder three days before and a link back
  const [dl] = await Promise.all([page.waitForEvent("download"), box.getByTestId("tax-cal-ics").click()]);
  expect(dl.suggestedFilename()).toBe("stratlab-tax-dates.ics");
  const text = (await (await import("node:fs/promises")).readFile((await dl.path())!, "utf8")).replace(/\r\n /g, "");
  expect(text.startsWith("BEGIN:VCALENDAR\r\n")).toBe(true);
  expect(text.match(/BEGIN:VEVENT/g)).toHaveLength(5);
  expect(text.match(/TRIGGER:-P2DT15H/g)).toHaveLength(5);
  expect([...text.matchAll(/DTSTART;VALUE=DATE:(\d{8})/g)].map((m) => m[1])).toEqual(["20261215", "20270315", "20270615", "20270731", "20270915"]);
  expect(text).toContain("UID:itr-due-fy2026@stratlab.studio");
  expect(text).toContain("URL:https://stratlab.studio/tax/advance-tax?utm_source=calendar");
}

test("tax calendar: the tax landing's Add to my calendar gives the five dates, a Google link each and the .ics file", async ({ page }, info) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await quiet(page);
  await page.goto("/tax/advance-tax?utm_source=facebook");
  const box = page.getByTestId("tax-cal-landing");
  await expect(box.getByTestId("tax-cal-open")).toBeVisible({ timeout: 30_000 });
  await expect(box.getByTestId("tax-cal-open")).toHaveAttribute("aria-expanded", "false");
  await checkPanel(page, "tax-cal-landing");
  await noSideScroll(page);
  await shot(page, "feat207cal-landing", info.project.name === "phone", "[data-testid=tax-cal-landing]");
  // closes again with the same button
  await box.getByTestId("tax-cal-open").click();
  await expect(box.getByTestId("tax-cal-row")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("tax calendar: in Tax tools' advance-tax tab, for a Free account too", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  const errors = await signIn(page, request, who(0, phone, info.repeatEachIndex), "/money/tax-tools?tab=advance");
  await remindBox(page);          // (changed on purpose, web246: under "Remind me" in the title row)
  await expect(page.getByTestId("tax-cal-tools")).toBeVisible({ timeout: 30_000 });
  await checkPanel(page, "tax-cal-tools");
  await noSideScroll(page);
  await shot(page, "feat207cal-tools", phone, "[data-testid=tax-cal-tools]");
  expect(errors).toEqual([]);
});

test("exit survey: after a cancel goes through, one tap answers; Missing a feature takes a few words; Skip closes it", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  const u = who(1, phone, info.repeatEachIndex);
  let cancelled = 0;
  const sent: unknown[] = [];
  await page.route(`${API}/billing/cancel`, async (r) => { cancelled++; await r.fulfill({ status: 200, contentType: "application/json", body: "{}" }); });
  await page.route(`${API}/me/exit-survey`, async (r) => { sent.push(r.request().postDataJSON()); await r.fallback(); });
  await page.route(`${API}/me`, async (r) => {          // this person pays for Basic, so Cancel subscription is offered
    const res = await r.fetch();
    const me = await res.json();
    await r.fulfill({ response: res, json: { ...me, paid_plan: "basic", billing: { ...me.billing, subscribed_plan: "basic", status: "active", cancel_at_period_end: false, renews_or_ends: "2026-11-05T00:00:00Z", given_by_owner: false } } });
  });
  const errors = await signIn(page, request, u, "/account");
  const main = page.locator("main");
  await expect(main.getByRole("button", { name: "Cancel subscription" })).toBeVisible({ timeout: 30_000 });
  await expect(main.getByTestId("exit-survey")).toHaveCount(0);           // never before the cancel
  await main.getByRole("button", { name: "Cancel subscription" }).click();
  await page.getByRole("dialog", { name: "Cancel your subscription?" }).getByRole("button", { name: "Cancel subscription" }).click();
  await expect.poll(() => cancelled).toBe(1);
  const q = main.getByTestId("exit-survey");
  await expect(q).toBeVisible();
  await expect(q).toContainText("What stopped you?");
  await expect(q.getByRole("radio")).toHaveText(["Too expensive", "Missing a feature", "Didn't trust the data", "Just exploring", "Other"]);
  await shot(page, "feat207cal-cancel-ask", phone, "#plan");
  await q.getByRole("radio", { name: "Missing a feature" }).click();
  expect(sent).toEqual([]);                                          // words first, then Send
  await q.getByTestId("exit-survey-text").fill("Options backtests on weekly expiries");
  await q.getByRole("button", { name: "Send" }).click();
  await expect(q).toContainText("Thanks.");
  expect(sent).toEqual([{ reason: "feature", text: "Options backtests on weekly expiries", where: "cancel" }]);
  await shot(page, "feat207cal-cancel-thanks", phone, "#plan");
  await q.getByRole("button", { name: "Close" }).click();
  await expect(main.getByTestId("exit-survey")).toHaveCount(0);
  await noSideScroll(page);
  expect(errors).toEqual([]);
});

test("exit survey: deleting the account is not held up; the page that says it is done asks once, without the account", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  const u = who(2, phone, info.repeatEachIndex);
  const errors = await signIn(page, request, u, "/account", phone ? "dark" : "light");
  const main = page.locator("main");
  await expect(main.locator("#data")).toBeVisible({ timeout: 30_000 });
  await main.getByRole("button", { name: "Delete my account…" }).click();
  const ask = page.getByRole("dialog", { name: "Delete your account?" });
  await expect(ask.getByTestId("exit-survey")).toHaveCount(0);           // nothing is asked before the delete
  await ask.getByLabel("Type your email to confirm").fill(u.email);
  await ask.getByRole("button", { name: "Delete my account" }).click();
  const done = page.getByRole("dialog", { name: "Your account is deleted" });
  await expect(done).toContainText("Your data and your sign-in account are gone.", { timeout: 30_000 });
  const q = done.getByTestId("exit-survey");
  await expect(q).toContainText("Kept without your account, which is deleted.");
  await shot(page, "feat207cal-deleted-ask", phone, "[role=dialog]");
  const [answer] = await Promise.all([page.waitForResponse((r) => r.url().endsWith("/public/exit-survey")), q.getByRole("radio", { name: "Too expensive" }).click()]);
  expect(answer.status()).toBe(200);
  expect(answer.request().postDataJSON()).toMatchObject({ reason: "price", text: "" });
  await expect(q).toContainText("Thanks.");
  await expect(done.getByRole("button", { name: "Done" })).toBeVisible();
  expect(errors.filter((e) => !/401|403|sign/i.test(e))).toEqual([]);
});

/** To another page inside the app, waited for until that page is drawn. The clock is moved by hand here: moved as soon as the address changed, it
 * ran before Plans had started counting, and the 13 seconds were nobody's (31 Dec). */
async function goTo(page: Page, path: "/plans" | "/account") {
  await page.evaluate((p) => { history.pushState(null, "", p); dispatchEvent(new PopStateEvent("popstate")); }, path);
  await expect(page).toHaveURL(new RegExp(`${path}$`));
  await expect(page.locator("main").getByRole("heading", { level: 1, name: path === "/plans" ? /^(your )?plans?$/i : "Account" })).toBeVisible({ timeout: 30_000 });
  await page.evaluate(() => new Promise<void>((ok) => requestAnimationFrame(() => requestAnimationFrame(() => ok()))));      // its effects have run
}

/** The page's clock moved on by `ms`, for good. Moved while it runs, it can go back: a round of the page's own timers under way when it is moved
 * sets it to the time that round began with (Playwright 1.56, clock _runTo), and the 13 seconds' look at Plans had lasted 85 ms (31 Dec). So it is
 * stopped at the later time, seen to stay there, and let run on. */
async function ahead(page: Page, ms: number) {
  const now = () => page.evaluate(() => Date.now()), to = (await now()) + ms;
  await expect(async () => {
    if ((await now()) < to) await page.clock.pauseAt(to);
    await page.waitForTimeout(250);
    expect(await now()).toBeGreaterThanOrEqual(to);
  }).toPass({ timeout: 15_000 });
  await page.clock.resume();
}

test("exit survey: a Free account that looks at Plans for a while and leaves is asked once; not again on this device for 30 days", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  const u = who(3, phone, info.repeatEachIndex);
  const me = page.waitForResponse((r) => new URL(r.url()).pathname === "/me");
  const errors = await signIn(page, request, u, "/plans");
  await me;                                                     // the account is known to be Free before the clock moves
  await page.waitForTimeout(1500);       // the page has drawn with the account (a busy machine is slow to)
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 30_000 });
  // a quick look and away: not asked
  await ahead(page, 4_000);
  await goTo(page, "/account");
  await ahead(page, 1_000);
  await expect(page.getByTestId("exit-survey-card")).toHaveCount(0);
  // back on Plans for 13 seconds, then away: asked, in a card that doesn't move the page
  await goTo(page, "/plans");
  await ahead(page, 13_000);
  await goTo(page, "/account");
  const card = page.getByTestId("exit-survey-card");
  await expect(card).toBeVisible({ timeout: 15_000 });
  await expect(card).toContainText("What stopped you?");
  expect(await card.evaluate((el) => getComputedStyle(el).position)).toBe("fixed");
  await shot(page, "feat207cal-plans-card", phone);
  const [answer] = await Promise.all([page.waitForResponse((r) => r.url().endsWith("/me/exit-survey")), card.getByRole("radio", { name: "Just exploring" }).click()]);
  expect(answer.status()).toBe(200);
  expect(answer.request().postDataJSON()).toEqual({ reason: "exploring", text: "", where: "plans" });
  await card.getByRole("button", { name: "Close" }).first().click();
  await expect(card).toHaveCount(0);
  // the device remembers: Plans again for a long look, and away: not asked
  const mark = await page.evaluate(() => localStorage.getItem("stratlab.exitAsk.plans"));
  expect(Number(mark)).toBeGreaterThan(0);
  await goTo(page, "/plans");
  await ahead(page, 20_000);
  await goTo(page, "/account");
  await ahead(page, 1_000);
  await expect(page.getByTestId("exit-survey-card")).toHaveCount(0);
  await noSideScroll(page);
  expect(errors).toEqual([]);
});

test("exit survey: StratLab's own account is never asked on leaving Plans", async ({ page, request }) => {
  const admin = { token: "admin-token", id: "u-admin", email: "owner@example.com" };
  await page.route(`${API}/me`, async (r) => {          // the owner, shown as a Free account that is StratLab's own
    const res = await r.fetch();
    const me = await res.json();
    await r.fulfill({ response: res, json: { ...me, paid_plan: "free", is_admin: false, internal: true } });
  });
  await signIn(page, request, admin, "/plans");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 30_000 });
  await page.clock.fastForward(20_000);
  await page.evaluate(() => { history.pushState(null, "", "/account"); dispatchEvent(new PopStateEvent("popstate")); });
  await expect(page).toHaveURL(/\/account$/);
  await page.clock.fastForward(1_000);
  await expect(page.getByTestId("exit-survey-card")).toHaveCount(0);
  expect(await page.evaluate(() => localStorage.getItem("stratlab.exitAsk.plans"))).toBeNull();
});

test("exit survey: Admin → Why people leave shows the answers by reason by week and the recent words", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  // one answer with words, from this test's own account
  const u = who(4, phone, info.repeatEachIndex);
  const r = await request.post(`${API}/me/exit-survey`, { headers: { Authorization: `Bearer ${u.token}` }, data: { reason: "other", where: "plans", text: `A screener for SME IPOs ${info.project.name}` } });
  expect(r.ok()).toBe(true);
  const admin = { token: "admin-token", id: "u-admin", email: "owner@example.com" };
  const errors = await signIn(page, request, admin, "/admin/people/leaving", phone ? "dark" : "light");
  const panel = page.getByTestId("admin-exit-survey");
  await expect(panel).toBeVisible({ timeout: 30_000 });
  await expect(panel).toContainText(/Exit survey: \d+ answers? in 12 weeks/);
  await expect(panel.getByRole("table", { name: "Exit survey answers by week" }).or(panel.getByRole("list", { name: "Exit survey answers by week" })).first()).toBeVisible();
  await expect(panel).toContainText(`A screener for SME IPOs ${info.project.name}`);
  await expect(panel).not.toContainText(u.email);
  await expect(panel).not.toContainText(u.id);
  await panel.scrollIntoViewIfNeeded();
  await shot(page, "feat207cal-admin", phone, "[data-testid=admin-exit-survey]");
  await noSideScroll(page);
  expect(errors).toEqual([]);
});

// screenshots for the lane's review (only with E2E_SHOTS): the phone at 390 and the desktop at 1280 and 1440, light and dark
const SIZES = [[390, 844, "light"], [390, 844, "dark"], [1280, 800, "dark"], [1440, 900, "light"]] as const;
test("feat207cal screenshots at 390, 1280 and 1440, light and dark", async ({ page, request }, info) => {
  test.skip(!SHOTS || info.project.name !== "desktop", "screenshots only, once");
  test.setTimeout(900_000);          // twelve pages and four sizes, on a busy machine
  // the landing, signed out
  await quiet(page);
  for (const [w, h, theme] of SIZES) {
    await page.setViewportSize({ width: w, height: h });
    await page.goto("/tax/advance-tax");
    await page.evaluate((t) => localStorage.setItem("stratlab-theme", t), theme);
    await page.reload();
    const land = page.getByTestId("tax-cal-landing");
    await land.getByTestId("tax-cal-open").click({ timeout: 30_000 });
    await expect(land.getByTestId("tax-cal-row")).toHaveCount(5, { timeout: 30_000 });
    await land.scrollIntoViewIfNeeded();
    await noSideScroll(page);
    await page.screenshot({ path: `${SHOTS}/landing-${w}-${theme}.png` });
  }
  // Tax tools and the card after leaving Plans, signed in
  const u = who(5, false, info.repeatEachIndex);
  await signIn(page, request, u, "/money/tax-tools?tab=advance");
  for (const [w, h, theme] of SIZES) {
    await page.setViewportSize({ width: w, height: h });
    await page.evaluate((t) => localStorage.setItem("stratlab-theme", t), theme);
    await page.goto("/money/tax-tools?tab=advance");
    await remindBox(page);
    const tools = page.getByTestId("tax-cal-tools");
    await tools.getByTestId("tax-cal-open").click({ timeout: 30_000 });
    await expect(tools.getByTestId("tax-cal-row")).toHaveCount(5, { timeout: 30_000 });
    await tools.scrollIntoViewIfNeeded();
    await noSideScroll(page);
    await page.screenshot({ path: `${SHOTS}/tools-${w}-${theme}.png` });
    await Promise.all([page.waitForResponse((r) => new URL(r.url()).pathname === "/me"), page.goto("/plans")]);     // the account known: Free
    await page.evaluate(() => localStorage.removeItem("stratlab.exitAsk.plans"));     // the device's mark cleared, for the picture
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 30_000 });
    await page.waitForTimeout(1500);       // the page has drawn with the account (a busy machine is slow to)
    await page.clock.fastForward(13_000);
    await page.evaluate(() => { history.pushState(null, "", "/money/tax-tools"); dispatchEvent(new PopStateEvent("popstate")); });
    await expect(page.getByTestId("exit-survey-card")).toBeVisible({ timeout: 15_000 });
    await page.getByTestId("exit-survey-card").getByRole("radio", { name: "Missing a feature" }).click();
    await noSideScroll(page);
    await page.screenshot({ path: `${SHOTS}/plans-card-${w}-${theme}.png` });
    await page.getByTestId("exit-survey-card").getByRole("button", { name: "Close" }).first().click();
  }
});
