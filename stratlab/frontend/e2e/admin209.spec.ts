import { expect, test, type Page } from "@playwright/test";

// Lane admin209 (owner, 23 Dec: "check the whole admin too and update everything to latest and remove old bs"): Admin's menu in groups,
// Overview's needs first then its key numbers, Decks and engines as its own section (moved out of Library), and the retired parts gone: the comparison
// with v1 and the automatic promotion switches. Signed in as the fake world's site owner, on a desktop and a phone.
const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };

async function open(page: Page, path: string, ready: string) {
  const errors: string[] = [];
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

async function sane(page: Page, errors: string[]) {
  expect(errors, "uncaught errors in the page").toEqual([]);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  const text = await page.locator("main").innerText();
  for (const bad of [/\bNaN\b/, /\bundefined\b/, /\[object Object\]/, /\bInfinity\b/]) expect(text, `"${bad}" on the page`).not.toMatch(bad);
}

test("admin209: Overview opens on what needs you, then eight key numbers, two rows of four on a desktop and two across on a phone", async ({ page }, info) => {
  const errors = await open(page, "/admin", "Key numbers");
  const key = page.getByRole("list", { name: "Key numbers" });
  const tiles = key.getByRole("listitem");
  await expect(tiles).toHaveCount(8);
  // what needs the owner today comes first, then the key numbers
  const [keyTop, needTop] = await Promise.all([page.getByRole("region", { name: "Key numbers" }), page.getByRole("region", { name: "Needs your attention" })]
    .map((l) => l.evaluate((el) => el.getBoundingClientRect().top)));
  expect(needTop).toBeLessThan(keyTop);
  await expect(page.getByTestId("key-weeks").getByRole("img", { name: /^Sign-ups by week, oldest first: (\d+, ){7}\d+$/ })).toBeVisible();
  await expect(page.getByTestId("key-failing")).toContainText(/^Jobs failing\s*\d+/, { timeout: 30_000 });
  // the tiles sit in rows of equal count: four across on a desktop, two on a phone
  const tops = await tiles.evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().top)));
  const rows = new Map<number, number>();
  for (const t of tops) rows.set(t, (rows.get(t) ?? 0) + 1);
  expect([...rows.values()]).toEqual(info.project.name === "phone" ? [2, 2, 2, 2] : [4, 4]);
  await sane(page, errors);
});

test("admin209: the menu names its groups on a desktop; a phone's pills go without them", async ({ page }, info) => {
  const errors = await open(page, "/admin", "Key numbers");
  const menu = page.getByRole("navigation", { name: "Admin sections" });
  const groups = menu.locator(".adm-group");
  if (info.project.name === "phone") await expect(groups.first()).toBeHidden();
  else await expect(groups).toHaveText(["Customers", "Outreach", "Data and decks", "Site"]);
  await expect(menu.getByRole("link", { name: /^Decks/ })).toHaveAttribute("href", "/admin/engines");
  await sane(page, errors);
});

test("admin209: Decks and engines holds the themes' and companies' switches; Library keeps what is stored", async ({ page }) => {
  const errors = await open(page, "/admin/engines", "Themes: how each is served");
  await expect(page.getByRole("heading", { level: 1, name: "Decks and engines" })).toBeVisible();
  await expect(page.getByTestId("engine-switch-global")).toContainText(/^Every theme/, { timeout: 30_000 });
  await expect(page.getByTestId("company-decks-global")).toContainText(/^Every company: (Newest|Last good)/, { timeout: 30_000 });
  // the retired parts are gone: the automatic promotion menu and switch, the comparison with v1
  const main = page.locator("main");
  for (const gone of [/Automatic promotion/i, /automatic switch/i, /Engine comparison/, /\bv1\b/]) await expect(main).not.toContainText(gone);
  await expect(page.getByLabel("Automatic promotion")).toHaveCount(0);
  await sane(page, errors);
  const lib = await open(page, "/admin/library", "Kept for everyone");
  for (const moved of ["Themes: how each is served", "Company decks", "Engine comparison", "Engine switch-over"])
    await expect(page.getByRole("region", { name: moved })).toHaveCount(0);
  await sane(page, lib);
});

const shots = process.env.SHOTS;
async function shot(page: Page, name: string, sel: string, project: string) {
  if (!shots) return;
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    await page.waitForTimeout(400);
    await page.locator(sel).screenshot({ path: `${shots}/${name}-${project}-${scheme}.png` });
  }
  await page.emulateMedia({ colorScheme: "light" });
}
const json = (body: unknown) => ({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
const API = "http://127.0.0.1:" + (process.env.E2E_API_PORT ?? "8765");

test("admin209: a kind no longer used is named, asked about and removed in batches; nothing goes on its own", async ({ page }, info) => {
  let left = 1200;
  const posts: string[] = [];
  const store = (kind: string, label: string, entries: number, more = {}) => ({ kind, label, entries, bytes: entries * 9000, hits: 0, misses: 0, hit_rate: null, refreshes: 0,
    by: {}, oldest: "2026-11-02T04:00:00+00:00", newest: "2026-12-22T04:00:00+00:00", saved_seconds: 0, saved_ai_calls: 0, counted: true, retired: null, ...more });
  await page.route(`${API}/admin/stored**`, (r) => {
    if (r.request().method() === "POST") {
      posts.push(r.request().postDataJSON().kind);
      const n = Math.min(500, left);
      left -= n;
      return r.fulfill(json({ removed: n, left }));
    }
    return r.fulfill(json({ themes: [], decks: [], stored: [], saved: null, stores: [store("theme", "Theme library", 40, { hits: 90, hit_rate: 80 }),
      store("engine:model", "Themes and companies: built models (what a page and its deck are drawn from)", 210, { counted: false }),
      ...(left ? [store("engine:figures", "Themes: one company's figures, kept for each day", left, { counted: false,
        retired: "No longer used: each build works these out itself, in a few milliseconds a company" })] : [])] }));
  });
  // (open's own catch-all is added after this route, and falls back to it)
  const errors = await open(page, "/admin/library", "Kept for everyone");
  const row = page.getByTestId("retired-kind");
  await expect(row).toContainText("No longer used");
  await expect(page.getByRole("button", { name: /^Remove all/ })).toHaveCount(1);          // only the kind that is no longer used
  await expect(page.locator("main")).not.toContainText("engine:");
  await shot(page, "library-retired", ".k-card[aria-label='Kept for everyone'], [aria-label='Kept for everyone']", info.project.name);
  await sane(page, errors);
  await page.waitForTimeout(1000);
  expect(posts).toEqual([]);                                                              // nothing is removed on its own
  await page.getByRole("button", { name: /^Remove all/ }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Remove all 1,200 from");
  expect(posts).toEqual([]);
  await dialog.getByRole("button", { name: "Remove all" }).click();
  await expect(page.getByTestId("retired-kind")).toHaveCount(0, { timeout: 15_000 });
  expect(posts).toEqual(["engine:figures", "engine:figures", "engine:figures"]);           // 500, 500 and 200
});

test("admin209: the fund houses say their months, funds read, sheets not used and what went wrong", async ({ page }, info) => {
  const now = Math.floor(Date.parse("2026-10-28T05:00:00Z") / 1000);
  const house = (name: string, months: string[], funds: number, unused: [string, string][], error: string | null = null) => ({ name, page: "https://example.com/portfolio", months,
    schemes: Object.fromEntries(months.map((m) => [m, funds])), skipped: Object.fromEntries(months.map((m, i) => [m, i === months.length - 1 ? unused : []])), try: now - 7200, ok: now - 7200, error });
  await page.route(`${API}/admin/funds`, (r) => r.fulfill(json({ schemes: { running: false, report: "27-Oct-2026", funds_in_table: 1712, schemes_in_list: 8421 }, check: {},
    portfolios: { running: false, sources: { ppfas: house("PPFAS", ["2026-08-31", "2026-09-30"], 6, []), dsp: house("DSP", ["2026-08-31", "2026-09-30"], 61, [["Overnight Fund", "no holdings table on the sheet"], ["DSP Notes", "no fund of this house by that name in AMFI's lists"]]),
      mirae: house("Mirae Asset", ["2026-08-31"], 48, [], "2026-09-30: HTTPStatusError: Client error '404 Not Found' for url"), invesco: house("Invesco", [], 0, [], "ValueError: no monthly portfolio link found on the page") } } })));
  const errors = await open(page, "/admin/data", "Mutual fund houses");
  const card = page.getByTestId("fund-houses");
  await expect(card.getByTestId("fund-lists")).toContainText("1,712 funds in its performance table of 27-Oct-2026");
  await expect(card).toContainText("Sep 2026");
  await expect(card).toContainText("No monthly portfolio link found on the page");
  await card.getByText("Sheets not used in the months kept (2)").click();
  await expect(card).toContainText("Overnight Fund");
  await shot(page, "fund-houses", '[data-testid="fund-houses"]', info.project.name);
  await sane(page, errors);
});

test("admin209: a theme's row says what its last build took, and the decks people opened are counted", async ({ page }, info) => {
  const grade = { grade: "B", score: 91, counts: { P0: 0 }, findings: [{ code: "D2", severity: "P1", subject: "x", message: "A figure is printed twice on one page" }] };
  const row = (theme: string, id: string, more = {}) => ({ region: "IN", theme_id: id, theme, mode: "v2", why: "default", stored: null, v2: grade, streak: 3, strict: false, held: null, last_ok: true, last_why: "",
    at: "2026-10-27T05:00:00+00:00", builds: [], serve: { served: "new", why: "", urgent: false, mode: "v2", known_issues: 0 }, urgent: false, last_build: null, ...more });
  await page.route(`${API}/admin/theme-engine/modes`, (r) => r.fulfill(json({ env: { default: "v2", themes: {} }, all: null, rollback_all: null,
    themes: [row("Defence", "defence", { last_build: { at: 1, outcome: "built", line: "built in 94s (companies 61s, waiting, saving and grading 21s, model 9s): model sha256:0a1b2c3d4e5f, graded B (91): passed; streak 3" } }), row("Private banks", "private-banks")],
    audit: [{ at: "2026-10-26T05:00:00+00:00", by: "owner@example.com", action: "lift_rollback", scope: "all", reason: "checked" }] })));
  await page.route(`${API}/admin/decks`, (r) => r.fulfill(json({ since: "2026-10-01T00:00:00+05:30", theme: 41, company: 128, compare: 9 })));
  const errors = await open(page, "/admin/engines", "Themes: how each is served");
  await expect(page.getByTestId("decks-compare")).toContainText(/Comparisons\s*9/);
  await expect(page.getByTestId("last-build")).toHaveText("Built in 94s (companies 61s, waiting, saving and grading 21s, model 9s): graded B (91): passed");
  await expect(page.getByTestId("engine-switch")).toContainText("Rollback lifted: all");
  await expect(page.getByTestId("admin-ask-deck")).toContainText("Free 2 · Basic 15 · Pro 40 a day each");
  for (const code of [/\bv2\b/, /\bP0\b/, /\bshadow\b/i, /sha256/, /lift_rollback/]) await expect(page.locator("main")).not.toContainText(code);
  await shot(page, "engines-filled", '[data-testid="engine-switch"]', info.project.name);
  await shot(page, "decks-month", '[data-testid="decks-month"]', info.project.name);
  await sane(page, errors);
});

test("admin209: a job's buttons stay inside its row, a row's menu shows its whole choice", async ({ page }) => {
  const errors = await open(page, "/admin/data", "Background jobs");
  const jobs = page.locator(".adm-jobs");
  await expect(jobs.getByRole("button", { name: /^Run now: IPOs/ })).toBeVisible({ timeout: 30_000 });
  const out = await jobs.evaluate((el) => { const box = el.getBoundingClientRect();
    return [...el.querySelectorAll("button")].filter((b) => { const r = b.getBoundingClientRect(); return r.width > 0 && (r.left < box.left - 1 || r.right > box.right + 1); }).map((b) => b.textContent); });
  expect(out).toEqual([]);
  await sane(page, errors);
});

test("admin209: follow emails sit with the emails; the holidays are said by year", async ({ page }) => {
  let errors = await open(page, "/admin/emails", "Confirm your email");
  await expect(page.getByTestId("admin-follows")).toContainText("Companies followed");
  await sane(page, errors);
  errors = await open(page, "/admin/data", "Exchange holidays");
  const years = page.getByRole("table", { name: /holidays by year/ });
  await expect(years).toContainText("2026");
  await expect(years).toContainText("2027");
  await sane(page, errors);
});
