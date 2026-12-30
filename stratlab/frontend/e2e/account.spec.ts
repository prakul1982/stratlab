import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

// Account (/account), Settings (/settings), Get the app (/app): who you are, your plan and invoices, how you sign in and
// where your data lives; then where alerts and emails go, what you see first, the theme, the files StratLab reads and the
// connection check. Each run signs in as its own new user, on desktop and phone.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const SHOTS = process.env.E2E_SHOTS;
const PROVIDERS = /kite|yahoo|screener\.in|finnhub|amfi|nseindia/i;
const base = { token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r" };
const who = (n: number, phone: boolean) => { const i = n + (phone ? 3 : 0); return { token: `load-${i}`, id: `u-load-${i}`, email: `load${i}@example.com` }; };
type Who = ReturnType<typeof who>;
const auth = (u: Who) => ({ Authorization: `Bearer ${u.token}` });

async function signIn(page: Page, request: APIRequestContext, u: Who, path: string, provider: string | null = "google") {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("dialog", (d) => { errors.push(`a browser dialog opened: ${d.message()}`); void d.dismiss(); });     // the page asks in its own dialogs
  await request.put(`${API}/me/prefs`, { headers: auth(u), data: { level: "some", focus: "both" } });     // skip the welcome questions
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  const session = { ...base, access_token: u.token, user: { id: u.id, aud: "authenticated", email: u.email, role: "authenticated",
    app_metadata: provider ? { provider } : {}, user_metadata: { full_name: "Asha Rao" } } };
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  return errors;
}

async function sane(page: Page, errors: string[], phone: boolean) {
  expect(errors, "uncaught errors in the page").toEqual([]);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  const text = await page.locator("main").innerText();
  for (const bad of [/\bNaN\b/, /\bundefined\b/, /\[object Object\]/, PROVIDERS]) expect(text).not.toMatch(bad);
  if (!phone) return;
  const small = await page.evaluate(() => Array.from(document.querySelectorAll("main button, main a, main select, main input:not([type=checkbox])")).filter((el) => {
    const b = el.getBoundingClientRect();
    return b.width && b.height && !el.closest("p, li, .info-btn, .k-label-row, .k-linkcard, [aria-hidden=true]") && !el.matches(".info-btn") && getComputedStyle(el).display !== "inline" && b.height < 32;
  }).map((el) => `${el.tagName} "${(el.textContent || "").trim().slice(0, 30)}"`));
  expect(small, "controls too small to tap").toEqual([]);
}

const shot = async (page: Page, name: string, phone: boolean) => {
  if (!SHOTS) return;
  await page.waitForTimeout(300);
  await page.screenshot({ path: `${SHOTS}/${name}-${phone ? "400-light" : "1300-dark"}.png`, fullPage: true });
};

test("account: profile, plan and usage, invoices, sign-in and your data", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  if (!phone) await page.emulateMedia({ colorScheme: "dark" });
  const u = who(263, phone);
  const errors = await signIn(page, request, u, "/account");
  const main = page.locator("main");
  await expect(main.getByRole("heading", { level: 1, name: "Account" })).toBeVisible({ timeout: 30_000 });
  // (changed on purpose, 30 Dec 2026, Account as approved: "Plan and usage" is "Your plan", signing out is in Profile, the limits are the nearest four with the rest in Settings)
  for (const h of ["Profile", "Your plan", "Closest to a limit", "Invoices", "Shared research links", "Your data"]) await expect(main.getByRole("heading", { name: new RegExp(`^${h}`) })).toBeVisible();          // (a card's note is in its heading: "... no limit on your plan")

  // who you are, as the app knows it
  const profile = main.locator("#profile");
  await expect(profile).toContainText("Asha Rao");
  await expect(profile).toContainText(u.email);
  await expect(profile.getByText("Signed in with")).toBeVisible();
  await expect(profile).toContainText("Google");
  await expect(main.getByRole("link", { name: "See all usage" })).toHaveAttribute("href", "/settings#usage");
  await expect(main.getByText("Details on your invoices")).toBeVisible();

  // features that used to sit on this page have their own pages now
  for (const gone of [/Telegram/, /Newsletters/, /Emails from StratLab/, /On your phone/, /Invite friends/, /Connection check/, /What you see first/]) await expect(main).not.toContainText(gone);
  await expect(main.getByRole("heading", { name: "AI assistant" })).toHaveCount(0);

  // your data: each kind links to the page that holds its own delete button
  const data = main.locator("#data");
  for (const [title, href] of [["My Holdings", "/holdings"], ["Tax report", "/tax-report"], ["Mutual funds", "/money/mutual-funds"], ["Net worth", "/money/net-worth"], ["Notebooks and experiments", "/notebooks"], ["Stock alerts", "/alerts"]])
    await expect(data.getByRole("link", { name: new RegExp(`^${title}`) })).toHaveAttribute("href", href);
  await expect(main.getByRole("link", { name: "Settings" })).toHaveAttribute("href", "/settings");

  // sign out everywhere asks in the page, and Cancel leaves you signed in
  await main.getByRole("button", { name: "Sign out everywhere" }).click();
  const ask = page.getByRole("dialog", { name: "Sign out on every device?" });
  await expect(ask).toContainText("every other phone or computer");
  await ask.getByRole("button", { name: "Cancel" }).click();
  await expect(ask).toHaveCount(0);
  expect(await page.evaluate(() => localStorage.getItem("sb-demo-auth-token"))).not.toBeNull();
  await sane(page, errors, phone);
  await shot(page, "account", phone);

  // signing out everywhere ends the session on this device too
  await main.getByRole("button", { name: "Sign out everywhere" }).click();
  await page.getByRole("dialog", { name: "Sign out on every device?" }).getByRole("button", { name: "Sign out everywhere" }).click();
  await expect.poll(() => page.evaluate(() => localStorage.getItem("sb-demo-auth-token"))).toBeNull();
});

test("account: Sign out ends this session, and cancelling a plan asks in the page", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  const u = who(269, phone);
  let cancelled = 0;
  await page.route(`${API}/billing/cancel`, async (r) => { cancelled++; await r.fulfill({ status: 200, contentType: "application/json", body: "{}" }); });
  await page.route(`${API}/me`, async (r) => {          // this person pays for Basic, so Cancel subscription is offered
    const res = await r.fetch();
    const me = await res.json();
    await r.fulfill({ response: res, json: { ...me, paid_plan: "basic", billing: { ...me.billing, subscribed_plan: "basic", status: "active", cancel_at_period_end: false, renews_or_ends: "2026-11-05T00:00:00Z", given_by_owner: false } } });
  });
  const errors = await signIn(page, request, u, "/account");
  const main = page.locator("main");
  await expect(main.getByText("Renews on")).toBeVisible({ timeout: 30_000 });
  await main.getByRole("button", { name: "Cancel subscription" }).click();
  const ask = page.getByRole("dialog", { name: "Cancel your subscription?" });
  await expect(ask).toContainText("You keep your plan until the end of the period you've paid for (5 Nov 2026)");
  await ask.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(ask).toHaveCount(0);
  expect(cancelled, "nothing was cancelled yet").toBe(0);
  await main.getByRole("button", { name: "Cancel subscription" }).click();
  await page.getByRole("dialog", { name: "Cancel your subscription?" }).getByRole("button", { name: "Cancel subscription" }).click();
  await expect.poll(() => cancelled).toBe(1);
  await sane(page, errors, phone);

  await main.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect.poll(() => page.evaluate(() => localStorage.getItem("sb-demo-auth-token"))).toBeNull();
});

test("account: a plan the owner gave says so, with nothing to renew or cancel; the sign-in method comes from the server too", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  const u = who(236, phone);                 // a Pro account the fake world's owner gave by hand, with no end date
  const errors = await signIn(page, request, u, "/account", null);          // a session that doesn't say how they signed in
  const main = page.locator("main");
  const plan = main.locator("#plan");
  await expect(plan.locator("dt", { hasText: "Given by StratLab" })).toBeVisible({ timeout: 30_000 });
  await expect(plan.locator("dl > div", { hasText: "Given by StratLab" })).toContainText("No end date");
  await expect(plan).not.toContainText(/Renews on|Ends on|2099/);
  await expect(main.getByRole("button", { name: "Cancel subscription" })).toHaveCount(0);
  await expect(main.getByRole("link", { name: "Compare plans" })).toHaveAttribute("href", "/plans");
  const profile = main.locator("#profile");
  await expect(profile.locator("div", { hasText: "Signed in with" }).last()).toContainText("Google");
  await expect(profile).not.toContainText("–");
  await sane(page, errors, phone);
  await shot(page, "account-given", phone);
});

test("account: Free's limits match the Plans page, and deleting all your data asks for your email in the page", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  const u = who(240, phone);                 // a Free account
  const plans = await (await request.get(`${API}/plans`)).json();
  const sent: unknown[] = [];
  await page.route(`${API}/me/delete-data`, async (r) => {            // nothing is really deleted
    sent.push(r.request().postDataJSON());
    await r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, done: [], failed: [] }) });
  });
  const errors = await signIn(page, request, u, "/account");
  const main = page.locator("main");
  // (changed on purpose, 30 Dec 2026, Account as approved: the limits are rows of Settings' "Your usage")
  await expect(main.getByTestId("near-theme").or(main.locator("#usage li").first()).first()).toBeVisible({ timeout: 30_000 });
  await page.goto("/settings#usage");
  for (const [row, n] of [["deepdive", plans.free.deepdives_per_month], ["deck", plans.free.decks_per_month], ["theme", plans.free.themes_per_month]] as const)
    await expect(main.getByTestId(`usage-${row}`)).toContainText(new RegExp(`( of ${n}$|Free has ${n} a month)`), { timeout: 30_000 });
  // (changed on purpose, price102: the owner's GTM P2, Free makes one theme deck a month as a PDF, so the row counts it like the others)
  expect(plans.free.decks_per_month).toBe(1);
  await page.goto("/account");
  // "Contact us" once on the page
  await expect(main.getByRole("link", { name: "Contact us" })).toHaveCount(1);
  // your own copy of everything, as one JSON file, with no secrets in it
  const [file] = await Promise.all([page.waitForEvent("download"), main.getByRole("button", { name: "Download all my data" }).click()]);
  expect(file.suggestedFilename()).toBe("stratlab-my-data.json");
  const copy = JSON.parse(await (await import("node:fs/promises")).readFile((await file.path())!, "utf8"));
  expect(copy.profile.email).toBe(u.email);
  expect(copy).toHaveProperty("holdings");
  expect(JSON.stringify(copy)).not.toMatch(/"(token|password)"/);
  await main.getByRole("button", { name: "Delete all my data…" }).click();
  const ask = page.getByRole("dialog", { name: "Delete all your data?" });
  await expect(ask).toContainText("Your sign-in account, plan, payment records and usage counts stay.");
  const go = ask.getByRole("button", { name: "Delete all my data" });
  await expect(go).toBeDisabled();
  await ask.getByLabel("Type your email to confirm").fill("someone@else.com");
  await expect(go).toBeDisabled();
  await ask.getByLabel("Type your email to confirm").fill(u.email);
  await go.click();
  await expect(page.getByRole("status").filter({ hasText: "Your data is deleted." })).toBeVisible();
  expect(sent).toEqual([{ confirm: u.email }]);
  await expect(ask).toHaveCount(0);
  await sane(page, errors, phone);
  await shot(page, "account-free", phone);
});

test("account: Delete my account asks for your email, says why a billed plan stops it, and ends on a page that says it is done (RC2B-031)", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  const u = who(241, phone);                 // a Free account
  const sent: unknown[] = [];
  await page.route(`${API}/me/delete-account`, async (r) => {            // nothing is really deleted
    sent.push(r.request().postDataJSON());
    if (sent.length === 1) {
      await r.fulfill({ status: 409, contentType: "application/json", body: JSON.stringify({ detail: { code: "cancel_first", message: "Your plan is still billed. Cancel it first." } }) });
    } else {
      await r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, closed: true, done: [], failed: [] }) });
    }
  });
  const errors = await signIn(page, request, u, "/account");
  const main = page.locator("main");
  await expect(main.locator("#data")).toBeVisible({ timeout: 30_000 });
  await expect(main.locator("#data")).not.toContainText("done by us on request");
  await main.getByRole("button", { name: "Delete my account…" }).click();
  const ask = page.getByRole("dialog", { name: "Delete your account?" });
  const go = ask.getByRole("button", { name: "Delete my account" });
  await expect(go).toBeDisabled();
  await ask.getByLabel("Type your email to confirm").fill("someone@else.com");
  await expect(go).toBeDisabled();
  await ask.getByLabel("Type your email to confirm").fill(u.email);
  await go.click();
  await expect(ask).toContainText("Your plan is still billed. Cancel it first.");        // refused: the dialog stays, the account is open
  await go.click();
  await expect(page.getByRole("dialog", { name: "Your account is deleted" })).toContainText("Invoices and the payment records behind them are kept");
  expect(sent).toEqual([{ confirm: u.email }, { confirm: u.email }]);
  expect(errors.filter((e) => !/401|403|409|sign/i.test(e))).toEqual([]);
});

test("settings: each section is a step in the history, so Back returns to the one before", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  const errors = await signIn(page, request, who(275, phone), "/settings");
  const main = page.locator("main");
  const nav = main.getByRole("radiogroup", { name: "Settings sections" });
  await expect(nav.getByRole("radio", { name: "Notifications" })).toHaveAttribute("aria-checked", "true", { timeout: 30_000 });
  await nav.getByRole("radio", { name: "Experience" }).click();
  await expect(page).toHaveURL(/\/settings#experience$/);
  await nav.getByRole("radio", { name: "Connected accounts" }).click();
  await expect(page).toHaveURL(/\/settings#accounts$/);
  await nav.getByRole("radio", { name: "Connected accounts" }).click();            // the section already open adds no step
  await page.goBack();
  await expect(page).toHaveURL(/\/settings#experience$/);
  await expect(nav.getByRole("radio", { name: "Experience" })).toHaveAttribute("aria-checked", "true");
  await expect(main.getByRole("heading", { name: /^What you're here for/ })).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(/\/settings$/);
  await expect(nav.getByRole("radio", { name: "Notifications" })).toHaveAttribute("aria-checked", "true");
  await page.goForward();
  await expect(page).toHaveURL(/\/settings#experience$/);
  expect(errors).toEqual([]);
});

test("settings: notifications keep their settings, with the alerts, StratLab emails and newsletters in one place", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  if (!phone) await page.emulateMedia({ colorScheme: "dark" });
  const u = who(275, phone);
  const errors = await signIn(page, request, u, "/settings");
  const main = page.locator("main");
  await expect(main.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible({ timeout: 30_000 });
  const nav = main.getByRole("radiogroup", { name: "Settings sections" });
  for (const [i, name] of ["Notifications", "Experience", "Connected accounts", "Family", "Connection check", "Your usage"].entries()) await expect(nav.getByRole("radio").nth(i)).toHaveAccessibleName(name);       // (changed on purpose, the overhaul of 29 Dec 2026: each is a box with a line under its name)
  //        // (changed on purpose, rel106 merging lane-feat111: Settings has a Family section)
  await expect(nav.getByRole("radio", { name: "Notifications" })).toHaveAttribute("aria-checked", "true");
  for (const h of [/^Where messages go/, /^Newsletters/]) await expect(main.getByRole("heading", { name: h })).toBeVisible({ timeout: 30_000 });
  await expect(main.getByRole("heading", { name: /^What to send/ })).toBeVisible();

  // alerts: what to send and where, one Save, the same call as before
  // (changed on purpose, the overhaul of 29 Dec 2026: what to send is three switches, each kept as it is pressed; Save keeps the two addresses)
  await main.getByRole("switch", { name: "Daily report" }).click();
  await expect(page.getByRole("status").filter({ hasText: "The daily report is off." })).toBeVisible();
  await expect.poll(async () => (await (await request.get(`${API}/me`, { headers: auth(u) })).json()).alerts).toMatchObject({ daily_report: false });
  // (changed on purpose, 30 Dec 2026: Save keeps the two addresses, so it is there with a box to type one in, and waits for a change; this world's server sends no mail, so
  // the box is there once /me says it does)
  const save = main.getByRole("button", { name: "Save", exact: true });
  await expect(save).toHaveCount(0);
  await page.route(`${API}/me`, async (r) => {
    if (r.request().method() !== "GET") return r.fallback();
    const got = await r.fetch(), me = await got.json();
    await r.fulfill({ response: got, json: { ...me, alerts: { ...me.alerts, channels: { ...me.alerts.channels, email: true } } } });
  });
  await page.reload();
  await expect(save).toBeDisabled({ timeout: 30_000 });
  await main.locator("#alert-form").getByLabel(/^Email/).fill("reports@example.com");
  await save.click();
  await expect(page.getByRole("status").filter({ hasText: "Alert settings saved." })).toBeVisible();
  await expect(save).toBeDisabled();
  await expect.poll(async () => (await (await request.get(`${API}/me`, { headers: auth(u) })).json()).alerts).toMatchObject({ email: "reports@example.com", daily_report: false });
  await expect(main.getByRole("switch", { name: "Daily report" })).toHaveAttribute("aria-checked", "false");
  await expect(main.getByRole("link", { name: "Get the app" }).first()).toHaveAttribute("href", "/app");

  // StratLab emails: tips and reminders
  const tips = main.getByRole("switch", { name: "Tips and reminders" });
  await expect(tips).toHaveAttribute("aria-checked", "true");
  await tips.click();
  await expect(page.getByRole("status").filter({ hasText: "Tips and reminders are off." })).toBeVisible();
  await expect.poll(async () => (await (await request.get(`${API}/me/emails`, { headers: auth(u) })).json()).tips).toBe(false);

  // newsletters: a Seg per brief, saved on each change
  const india = main.getByRole("radiogroup", { name: "Market brief: India" });
  await expect(india.getByRole("radio")).toHaveCount(3);
  await india.getByRole("radio", { name: "Weekly" }).click();
  await expect(india.getByRole("radio", { name: "Weekly" })).toHaveAttribute("aria-checked", "true");
  await expect.poll(async () => (await (await request.get(`${API}/me/newsletters`, { headers: auth(u) })).json()).market_in).toBe("weekly");
  await expect(main.getByRole("link", { name: "Read past issues" })).toHaveAttribute("href", "/news");
  await sane(page, errors, phone);
  await shot(page, "settings-notifications", phone);

  // old links still land here: the newsletters card, and the section follows the address
  await page.goto("/settings#newsletters");
  await expect(main.getByRole("heading", { name: /^Newsletters/ })).toBeInViewport({ timeout: 30_000 });
  await expect(nav.getByRole("radio", { name: "Notifications" })).toHaveAttribute("aria-checked", "true");
});

test("settings: what you see first, theme, connected accounts and the connection check", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  if (!phone) await page.emulateMedia({ colorScheme: "dark" });
  const u = who(281, phone);
  const errors = await signIn(page, request, u, "/settings#experience");
  const main = page.locator("main");
  await expect(main.getByRole("heading", { name: /^What you're here for/ })).toBeVisible({ timeout: 30_000 });
  const nav = main.getByRole("radiogroup", { name: "Settings sections" });
  await expect(nav.getByRole("radio", { name: "Experience" })).toHaveAttribute("aria-checked", "true");

  // focus and experience save with the same call as before
  await main.getByRole("radiogroup", { name: "What you're here for" }).getByRole("radio", { name: "Invest" }).click();
  await expect.poll(async () => (await (await request.get(`${API}/me`, { headers: auth(u) })).json()).prefs).toMatchObject({ focus: "invest", space: "invest" });
  await main.getByRole("radiogroup", { name: "How experienced you are" }).getByRole("radio", { name: "I do this actively" }).click();
  await expect.poll(async () => (await (await request.get(`${API}/me`, { headers: auth(u) })).json()).prefs.level).toBe("pro");
  await expect(main).toContainText("Every tool in view");

  // theme
  const theme = main.getByRole("radiogroup", { name: "Theme" });
  await theme.getByRole("radio", { name: "Light" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await theme.getByRole("radio", { name: "Dark" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await theme.getByRole("radio", { name: "Same as my device" }).click();
  await expect(page.locator("html")).not.toHaveAttribute("data-theme", /.+/);
  await sane(page, errors, phone);
  await shot(page, "settings-experience", phone);

  // connected accounts: files you upload, with when each changed; no broker login
  await nav.getByRole("radio", { name: "Connected accounts" }).click();
  await expect(page).toHaveURL(/\/settings#accounts$/);
  const cards = main.locator("#accounts");
  await expect(cards.getByRole("link", { name: "Open holdings" })).toHaveAttribute("href", "/holdings");
  await expect(cards.getByRole("link", { name: "Open mutual funds" })).toHaveAttribute("href", "/money/mutual-funds");
  await expect(cards.getByRole("link", { name: /^(Upload a tradebook|Open the tax report)$/ })).toHaveAttribute("href", "/tax-report");
  await expect(cards).toContainText(/None yet|Updated/);
  await expect(cards).not.toContainText("Checking…", { timeout: 30_000 });
  await sane(page, errors, phone);
  await shot(page, "settings-accounts", phone);

  // connection check
  await nav.getByRole("radio", { name: "Connection check" }).click();
  await main.getByRole("button", { name: "Run check" }).click();
  for (const t of ["Signed in", "StratLab server", "Your account"]) await expect(main.getByTestId("check-row").filter({ hasText: t }).first()).toBeVisible({ timeout: 30_000 });
  await expect(main.getByRole("button", { name: "Run check" })).toBeEnabled({ timeout: 30_000 });
  await sane(page, errors, phone);
  await shot(page, "settings-check", phone);
});

test("get the app: install and phone notifications have their own page", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  if (!phone) await page.emulateMedia({ colorScheme: "dark" });
  const errors = await signIn(page, request, who(287, phone), "/app");
  const main = page.locator("main");
  await expect(main.getByRole("heading", { level: 1, name: "Get the app" })).toBeVisible({ timeout: 30_000 });
  await expect(main.getByRole("heading", { name: "StratLab on your phone" })).toBeVisible();
  await expect(main.getByRole("heading", { name: "Notifications on this device" })).toBeVisible();
  await expect(main.getByRole("button", { name: /Turn on notifications|Send a test/ })).toBeVisible();
  await sane(page, errors, phone);
  await shot(page, "app", phone);
});

test("the alerts page points at Settings for where alerts go and what to send", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  const errors = await signIn(page, request, who(245, phone), "/alerts");
  await expect(page.locator("main").getByRole("heading", { name: "Your stock alerts" })).toBeVisible({ timeout: 30_000 });
  await expect(page.locator("main").getByRole("link", { name: "Where alerts go and what to send" })).toHaveAttribute("href", "/settings#notifications");
  await page.locator("main").getByRole("link", { name: "Where alerts go and what to send" }).click();
  await expect(page).toHaveURL(/\/settings#notifications$/);
  await expect(page.locator("main").getByRole("heading", { name: /^Where messages go/ })).toBeVisible({ timeout: 30_000 });
  expect(errors).toEqual([]);
});

test("invite: the link has its own page", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  if (!phone) await page.emulateMedia({ colorScheme: "dark" });
  const errors = await signIn(page, request, who(239, phone), "/invite");
  await expect(page.locator("main").getByLabel("Your invite link")).toHaveValue(/\/\?ref=/, { timeout: 30_000 });
  // a Pro user (given by the owner) is told what they actually get: time kept for when Pro stops, never "a month of Basic" now
  const words = page.getByTestId("invite-reward-line");
  await expect(page.getByTestId("invite-start")).toContainText("You're on Pro, so it's kept for you and starts only if your Pro plan stops.");
  await expect(words).not.toContainText("You get a month of Basic");
  await expect(page.locator("main")).not.toContainText(/Use: \d|Extra: \d/);
  await sane(page, errors, phone);
  await shot(page, "invite", phone);
});

test("assistant: its own page, no longer a section of Account", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  if (!phone) await page.emulateMedia({ colorScheme: "dark" });
  const errors = await signIn(page, request, who(257, phone), "/assistant");
  const main = page.locator("main");
  await expect(main.getByRole("heading", { level: 1, name: "AI assistant" })).toBeVisible({ timeout: 30_000 });
  await expect(main).toContainText("No key can place a real order");
  await expect(main.getByRole("heading", { name: /^Your assistants/ })).toBeVisible({ timeout: 30_000 });
  await expect(main.getByRole("heading", { name: "What your assistants did" })).toBeVisible();
  await sane(page, errors, phone);
  await shot(page, "assistant", phone);
});

// FREE-TIER: an account made before the smaller Free plan sees a one-time notice on Account and My space, saying exactly what changes
// and when; "Got it" hides it on both. (The server's own notice is tested in backend/tests/test_free_tier.py; here /me carries one.)
test("account: the one-time notice of the Free plan's change, on Account and My space, until Got it", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  const u = phone ? who(291, true) : who(249, false);      // a Free account in no other spec: load-249, and load-294 on the phone
  const notice = { on: "2026-11-30T00:00:00+05:30", moves: ["The tax report's CSV and PDF downloads move to Basic (the report on screen stays free)"],
    rows: [{ key: "ai_reads_per_day", label: "Fresh AI reads a day", before: 60, after: 5 }, { key: "decks_per_month", label: "Slide decks a month", before: 1, after: 0 }] };
  await page.route(`${API}/me`, async (r) => {
    const res = await r.fetch();
    await r.fulfill({ response: res, json: { ...(await res.json()), free_change: notice } });
  });
  const errors = await signIn(page, request, u, "/account");
  const box = page.getByTestId("free-change");
  await expect(box).toBeVisible({ timeout: 30_000 });
  await expect(box).toContainText("Your Free plan changes on 30 Nov 2026.");
  // (updated on purpose, LIVE8B-006: a Limit / Now / From table on Account, not a sentence a limit; one line on My space)
  await expect(box.locator("thead th")).toHaveText(["Limit", "Now", "From 30 Nov 2026"]);
  await expect(box.locator("tbody tr")).toHaveText(["Fresh AI reads a day605", "Slide decks a month10"]);
  await expect(box.locator("li")).toHaveText(["The tax report's CSV and PDF downloads move to Basic (the report on screen stays free), from 30 Nov 2026"]);
  await page.goto("/mine");
  await expect(page.getByTestId("free-change")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("free-change").locator("table, li")).toHaveCount(0);
  await expect(page.getByTestId("free-change").getByRole("link", { name: "See what changes" })).toHaveAttribute("href", "/account#free-change");
  await page.getByTestId("free-change").getByRole("button", { name: "Got it" }).click();
  await expect(page.getByTestId("free-change")).toHaveCount(0);
  await page.goto("/account");
  await expect(page.locator("main #plan")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("free-change")).toHaveCount(0);              // once: not again on Account either
  await sane(page, errors, phone);
});
