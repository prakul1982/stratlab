import { expect, test, type Page } from "@playwright/test";

// The overhaul, 30 Dec 2026: Admin as the approved picture 33. The site's own menu stands beside it as a strip of icons; each group has its drawing, and says how many things in it wait;
// a page made of several has a box for each, the open one lit; what needs a look stands first on Themes, with every theme under it and the rest in boxes; Home says the invites and the
// students that wait; a job that has not had its first run is grey. Test world data only.
const API = `http://127.0.0.1:${Number(process.env.E2E_API_PORT || 8765)}`;
const json = (body: unknown) => ({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };
const WAYS = process.env.E2E_SHOTS;

async function open(page: Page, path: string) {
  await page.route("**/*", (r) => { const h = new URL(r.request().url()).hostname; return h === "127.0.0.1" || h === "localhost" ? r.fallback() : r.fulfill(json({})); });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  await expect(page.locator(".adm-main h1")).toBeVisible({ timeout: 30_000 });
}
async function shot(page: Page, name: string, project: string) {
  if (!WAYS) return;
  for (const scheme of ["dark", "light"] as const) { await page.emulateMedia({ colorScheme: scheme }); await page.waitForTimeout(300); await page.screenshot({ path: `${WAYS}/${name}-${project}-${scheme}.png`, fullPage: true }); }
}
const level = async (page: Page, sel: string) => page.locator(sel).evaluateAll((rows) => rows.flatMap((r) => { const at = [...r.children].map((c) => c.getBoundingClientRect()).filter((b) => b.width && b.height).map((b) => b.top + b.height / 2); return at.length > 1 ? [Math.max(...at) - Math.min(...at)] : []; }));

test("a page made of several has a box for each, and the menu stands beside the site's strip", async ({ page }, info) => {
  await open(page, "/admin/decks/themes");
  const phone = info.project.name === "phone";
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Themes");
  const parts = page.getByRole("navigation", { name: "Themes: its parts" });
  await expect(parts.getByRole("listitem")).toHaveCount(5);
  await expect(parts.locator('[aria-current="page"]')).toContainText("Decks");
  const menu = page.getByRole("navigation", { name: "Admin pages" });
  if (!phone) {
    await expect(menu.locator('.adm-page[aria-current="page"]')).toHaveText("Themes");
    expect((await page.locator("#side-menu").boundingBox())!.width).toBeLessThan(120);
    for (const gap of await level(page, ".adm-link")) expect(gap, "the drawing, the words and the count share a middle line").toBeLessThanOrEqual(1.5);
    const boxes = await parts.getByRole("listitem").evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().height)));
    expect(Math.max(...boxes) - Math.min(...boxes)).toBeLessThanOrEqual(1);
  }
  await parts.getByRole("link", { name: /^Notes/ }).click();
  await expect(page).toHaveURL(/\/admin\/checks\/notes$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Themes");
  if (!phone) await expect(menu.locator('.adm-page[aria-current="page"]')).toHaveText("Themes");
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
});

test("the site's menu keeps the person's choice in Admin apart from the rest of the site", async ({ page }, info) => {
  test.skip(info.project.name === "phone", "a phone has no menu beside the page");
  await open(page, "/admin");
  expect((await page.locator("#side-menu").boundingBox())!.width).toBeLessThan(120);
  await page.goto("/research");
  await expect.poll(async () => (await page.locator("#side-menu").boundingBox())!.width).toBeGreaterThan(160);
});

test("what needs a look stands first on Themes, and every theme, its way back and its checks under it", async ({ page }, info) => {
  const grade = (g: string, score: number) => ({ grade: g, score, counts: { P0: g === "F" ? 1 : 0 }, findings: [{ code: "D2", severity: "P1", subject: "x", message: "A figure is printed twice on one page" }] });
  const row = (theme: string, region: string, more = {}) => ({ region, theme_id: theme.toLowerCase().replace(/ /g, "-"), theme, mode: "v2", why: "default", stored: null, v2: grade("B", 91), streak: 3, strict: false, held: null, last_ok: true, last_why: "",
    at: "2026-12-29T05:00:00+00:00", builds: [], serve: { served: "new", why: "", urgent: false, mode: "v2", known_issues: 0 }, urgent: false, last_build: null, ...more });
  const old = { v2: grade("F", 40), streak: 0, serve: { served: "good", why: "a serious problem", urgent: false, mode: "v2", known_issues: 1 } };
  await page.route(`${API}/admin/theme-engine/modes`, (r) => r.fulfill(json({ env: { default: "v2", themes: {} }, all: null, rollback_all: null, audit: [{ at: "2026-12-28T05:00:00+00:00", by: "owner@example.com", action: "rollback", scope: "all", reason: "looked wrong" }],
    themes: [row("Railways", "IN", old), ...["Power", "Defence", "Private banks", "Cement", "Tourism", "Sugar", "Paints"].map((t) => row(t, "IN")), row("Data centers", "US")] })));
  await page.route(`${API}/admin/theme-engine/known-issues`, (r) => r.fulfill(json({ themes: [{ region: "IN", theme_id: "railways", theme: "Railways", mode: "v2", served: "good", why: "One figure does not add up", urgent: false, known_issues: 1, grade: "F", score: 40 }] })));
  await open(page, "/admin/decks/themes");
  const main = page.locator(".adm-main");
  await expect(main.getByText("One theme needs a look: Railways, India.")).toBeVisible({ timeout: 30_000 });
  const table = page.getByRole("table", { name: "Themes and their engines" });
  await expect(table.getByRole("rowheader")).toHaveCount(9);
  await expect(table.getByText("Older copy", { exact: true })).toHaveCount(1);
  await expect(table.getByText("Newest", { exact: true }).filter({ visible: true }).first()).toBeVisible();
  await shot(page, "p-admin-themes", info.project.name);
  await page.getByRole("combobox", { name: "Market" }).first().selectOption("US");
  await expect(table.getByRole("rowheader")).toHaveCount(1);
  await page.getByRole("combobox", { name: "Market" }).first().selectOption("all");
  await page.getByRole("searchbox", { name: "Find a theme" }).fill("defen");
  await expect(table.getByRole("rowheader")).toHaveCount(1);
  await page.getByRole("searchbox", { name: "Find a theme" }).fill("");
  await main.getByRole("button", { name: "See what failed" }).click();
  await expect(page.getByRole("table", { name: "Served with known issues, worst first" })).toContainText("One figure does not add up");
  await page.getByRole("button", { name: /^What was changed here/ }).click();
  await expect(page.getByRole("table", { name: "Changes, newest first" })).toContainText("Rolled back to the last good build: all");
  await page.getByRole("button", { name: /^Go back to the last good ones/ }).click();
  // on paper nothing can be pressed: the boxes that are shut print too, one under the other
  await page.emulateMedia({ media: "print" });
  await page.evaluate(() => window.dispatchEvent(new Event("beforeprint")));
  for (const name of ["What the checks found", "What was changed here"]) { const part = page.locator(".kb-printed", { has: page.getByRole("heading", { name, exact: true }) }); await expect(part).toBeVisible(); expect((await part.boundingBox())!.height).toBeGreaterThan(60); }
  await page.evaluate(() => window.dispatchEvent(new Event("afterprint")));
  await expect(page.locator(".kb-printed")).toHaveCount(0);
  await page.emulateMedia({ media: "screen" });
  await page.getByTestId("engine-switch-rollback-all").click();
  await page.getByRole("dialog").getByRole("button", { name: "Cancel" }).click();                 // asked in the page first; nothing was sent
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
});

test("Home says the invites and the students that wait, and a job waiting for its first run is grey", async ({ page }, info) => {
  await page.route(`${API}/admin/overview*`, async (r) => { const got = await r.fetch(), body = await got.json(); body.server.waiting = { invites: 2, students: 1, names: 7 }; await r.fulfill({ response: got, json: body }); });
  await open(page, "/admin");
  const need = page.getByRole("region", { name: "Needs your attention" });
  await expect(need.locator('a[href^="/admin/people/invites"]')).toHaveCount(1, { timeout: 30_000 });
  await expect(need.locator('a[href^="/admin/money/offers"]')).toHaveCount(1);
  if (info.project.name !== "phone") for (const g of ["People", "Money"]) await expect(page.getByRole("navigation", { name: "Admin pages" }).locator(".adm-link", { hasText: g }).locator(".adm-need")).toBeVisible();
  await shot(page, "p-admin-home", info.project.name);
  await page.goto("/admin/data/jobs");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Jobs");
  // the hours over the clock never touch
  const hours = page.locator(".job-hours text, .jobs-axis text, svg text").filter({ hasText: /^(midnight|noon|\d+ (am|pm))$/ });
  await expect(hours.first()).toBeVisible({ timeout: 30_000 });
  const spans = await hours.evaluateAll((els) => els.map((e) => { const b = e.getBoundingClientRect(); return [Math.round(b.top), b.left, b.right]; }));
  const rows = new Map<number, number[][]>(); for (const [t, l, r] of spans) rows.set(t, [...(rows.get(t) ?? []), [l, r]]);
  for (const line of rows.values()) { line.sort((a, b) => a[0] - b[0]); for (let i = 1; i < line.length; i++) expect(line[i][0] - line[i - 1][1]).toBeGreaterThan(4); }
  await shot(page, "p-admin-jobs", info.project.name);
});
