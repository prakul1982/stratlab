import { expect, test, type Page } from "@playwright/test";
import { open as openPage, sane, session } from "./pages-kit";

// Release 225, the review's speed findings on the fake world: a theme and a company's full analysis are drawn in pieces (F5, F6), and until the last
// is in, the page ends in one loading bar (the owner, 24 Dec); a contents link, an address and printing still reach every section. A read that fails
// while a release swaps the servers is asked again before anything is said (F7). Each page downloads its own file only (S3).
const THEME_URL = "/research/themes?region=IN&q=" + encodeURIComponent("India steel and mining");
const ANALYSIS = "/research/IN/TATASTEEL?view=analysis";
const SHOTS = process.env.E2E_SHOTS;

test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });

/** The browser is never free until the test says so: each `free()` lets one lot be drawn. */
async function held(page: Page, url: string, id: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route("**/*", (r) => (["127.0.0.1", "localhost"].includes(new URL(r.request().url()).hostname) ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" })));
  await page.addInitScript((s) => {
    localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); localStorage.setItem("stratlab.welcome.v1", "1");
    const w = window as unknown as { __waiting: Map<number, () => void>; __n: number; __open: boolean };
    w.__waiting = new Map(); w.__n = 0; w.__open = false;
    const real = window.requestIdleCallback.bind(window);
    window.requestIdleCallback = ((f: IdleRequestCallback, o?: IdleRequestOptions) => { if (w.__open || o?.timeout !== 250) return real(f, o); w.__waiting.set(++w.__n + 1e6, () => f({ didTimeout: false, timeRemaining: () => 10 })); return w.__n + 1e6; }) as typeof window.requestIdleCallback;
    const cancel = window.cancelIdleCallback.bind(window);
    window.cancelIdleCallback = (n: number) => { if (!w.__waiting.delete(n)) cancel(n); };
  }, session);
  await page.goto(url);
  const welcome = page.getByRole("dialog", { name: "What brings you here?" });
  if (await welcome.waitFor({ timeout: 4000 }).then(() => true).catch(() => false)) { await welcome.getByRole("button", { name: /^All of it/ }).click(); await page.goto(url); }
  await expect(page.getByTestId(id)).toBeVisible({ timeout: 90_000 });
  return errors;
}
const free = (page: Page, all = false) => page.evaluate((all) => { const w = window as unknown as { __waiting: Map<number, () => void>; __open: boolean }; if (all) w.__open = true; const go = [...w.__waiting.values()]; w.__waiting.clear(); go.forEach((f) => f()); }, all);
const cards = (page: Page) => page.locator(".te-page > .k-card");
const left = (page: Page) => page.getByTestId("pieces-left");

test("a theme: its first sections and one bar at the page's end, nothing under it, then every section in its order", async ({ page }, info) => {
  test.setTimeout(150_000);
  const errors = await held(page, THEME_URL, "theme-v2");
  await expect(cards(page)).toHaveCount(2);
  await expect(left(page).getByRole("status")).toHaveCount(1);
  await expect(left(page).getByRole("status")).toContainText(/Loading the rest of the page: \d+ more sections/);
  await expect(page.locator("main").getByTestId("theme-v2-live")).toHaveCount(0);
  const order = await left(page).locator("[data-pending]").evaluateAll((els) => els.map((e) => e.id));
  // the bar is the last thing on the page: nothing half-empty beneath it
  expect(await page.evaluate(() => { const b = document.querySelector("[data-pieces-left]")!.getBoundingClientRect(), p = document.querySelector(".k-page")!.getBoundingClientRect(); return Math.round(p.bottom - b.bottom); })).toBeLessThanOrEqual(1);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/rel225-theme-pieces-${info.project.name}.png`, fullPage: true });
  await free(page);
  await expect.poll(() => cards(page).count()).toBeGreaterThan(2);
  await expect(left(page)).toHaveCount(1);
  await free(page, true);
  await expect(left(page)).toHaveCount(0, { timeout: 60_000 });
  const ids = await cards(page).evaluateAll((els) => els.map((e) => e.id));
  expect(ids.slice(2)).toEqual(order.filter((x) => x.startsWith("te-")));
  await expect(page.getByTestId("theme-v2-live")).toBeVisible();
  for (const id of order) await expect(page.locator(`[id="${id}"]`)).toHaveCount(1);
  await sane(page, errors);
});

test("a contents link to a section not drawn yet draws it next and stays with it while the rest come in", async ({ page }, info) => {
  test.setTimeout(150_000);
  const errors = await held(page, THEME_URL, "theme-v2");
  const bar = page.getByRole("navigation", { name: "On this page" });
  if (info.project.name === "phone") await bar.getByRole("button").click(); else await bar.getByRole("button", { name: "News and notes" }).click();
  await page.getByRole("link", { name: "Appendix", exact: true }).click();
  const at = page.locator('[id="te-appendix"]');
  await expect(at.locator("h2")).toBeInViewport({ timeout: 10_000 });
  await expect(cards(page)).toHaveCount(3);
  await expect(at).toBeFocused();
  await free(page, true);
  await expect(left(page)).toHaveCount(0, { timeout: 60_000 });
  await expect(at.locator("h2")).toBeInViewport();
  await sane(page, errors);
});

test("an address that names a section opens there, on a theme and on a company", async ({ page }) => {
  test.setTimeout(200_000);
  let errors = await held(page, `${THEME_URL}#te-claims`, "theme-v2");
  await free(page, true);
  await expect(page.locator('[id="te-claims"] h2')).toBeInViewport({ timeout: 20_000 });
  await sane(page, errors);
  errors = await openPage(page, "/research/IN/TATASTEEL#filings", "Tata Steel");
  await expect(page.locator("#filings .behind-bar")).toBeInViewport({ timeout: 20_000 });
  await openPage(page, "/research/IN/TATASTEEL#co-statements", "Tata Steel");
  await expect(page.locator("#co-statements").first()).toBeInViewport({ timeout: 40_000 });
});

test("printing draws the whole page first", async ({ page }) => {
  test.setTimeout(150_000);
  await held(page, THEME_URL, "theme-v2");
  await expect(cards(page)).toHaveCount(2);
  const n = await page.evaluate(() => { const want = document.querySelectorAll("[data-pending]").length; window.dispatchEvent(new Event("beforeprint")); return { want, left: document.querySelectorAll("[data-pieces-left]").length, cards: document.querySelectorAll(".te-page > .k-card").length }; });
  expect(n.left).toBe(0);
  expect(n.cards).toBeGreaterThanOrEqual(n.want);
});

test("a company's analysis is ready but not drawn until its view is opened, with its tables' rows above its sections", async ({ page }) => {
  test.setTimeout(150_000);
  const asked: string[] = [];
  page.on("request", (r) => { if (/\/deep\/TATASTEEL\/web/.test(r.url())) asked.push(r.url()); });
  const errors = await openPage(page, "/research/IN/TATASTEEL", "Key numbers");
  await expect.poll(() => asked.length).toBeGreaterThan(0);
  await expect(page.getByTestId("ask-open")).toBeAttached({ timeout: 60_000 });           // the analysis is in (its question button shows)
  await expect(page.getByTestId("company-web")).toHaveCount(0);
  await page.getByRole("radiogroup", { name: "Show" }).getByRole("radio", { name: /analysis/i }).click();
  await expect(page.getByTestId("company-web")).toBeVisible();
  await expect(left(page)).toHaveCount(0, { timeout: 60_000 });
  await expect(page.locator("#co-statements").first()).toBeAttached({ timeout: 30_000 });
  await sane(page, errors);
});

test("the Ask button's place is held: its row doesn't move when it comes", async ({ page }, info) => {
  test.skip(info.project.name === "phone");
  test.setTimeout(120_000);
  // held until the place has been measured, however long the page takes to draw on a busy machine
  let release!: () => void;
  const held = new Promise<void>((ok) => { release = ok; });
  await page.route(/\/research\/deep\/TATASTEEL\/web/, async (r) => { await held; await r.fallback(); });
  await openPage(page, "/research/IN/TATASTEEL", "Key numbers");
  await expect(page.getByTestId("ask-place")).toHaveCount(1);
  const row = page.locator(".inv-actions"), was = await row.boundingBox();
  release();
  await expect(page.getByTestId("ask-open")).toBeVisible({ timeout: 60_000 });
  expect((await row.boundingBox())!.height).toBe(was!.height);
});

test("a release swaps the servers: the page's reads fail twice, are asked again, and nothing is said", async ({ page }) => {
  test.setTimeout(120_000);
  const tries = new Map<string, number>(); let posts = 0;
  await page.route(/127\.0\.0\.1:\d+\/(research\/company\/IN\/TATASTEEL\?lean|holdings$|feedback$)/, async (r) => {
    if (r.request().method() === "POST") { posts++; return r.abort("connectionrefused"); }
    const k = r.request().url(), n = (tries.get(k) ?? 0) + 1; tries.set(k, n);
    return n < 3 ? r.abort("connectionrefused") : r.fallback();
  });
  await openPage(page, "/research/IN/TATASTEEL", "Key numbers");
  await expect(page.getByText(/couldn't be opened|Couldn't open/)).toHaveCount(0);
  expect([...tries.values()][0]).toBe(3);
  expect(posts).toBe(0);
});

test("the screener doesn't download the Research page", async ({ page }) => {
  const js: string[] = [];
  page.on("request", (r) => { const m = /\/assets\/([A-Za-z]+)-[^/]*\.js$/.exec(r.url()); if (m) js.push(m[1]); });
  await openPage(page, "/research/screens", "Screener");
  expect(js.filter((x) => x === "Screens").length).toBeGreaterThan(0);
  expect(js).not.toContain("DocSpecView");
  expect(js).not.toContain("DeckPass");
});

test("while the analysis loads, the Ask button is seen but can't be pressed: no hole in the row of buttons", async ({ page }) => {
  test.setTimeout(120_000);
  let release!: () => void;
  const held = new Promise<void>((ok) => { release = ok; });
  await page.route(/\/research\/deep\/TATASTEEL\/web/, async (r) => { await held; await r.fallback(); });
  await openPage(page, "/research/IN/TATASTEEL", "Key numbers");
  if (test.info().project.name === "phone") await page.getByTestId("company-more").click();      // (changed on purpose, 30 Dec 2026, the company page's redesign: on a phone it is under More, its place held there too)
  const place = page.getByTestId("ask-place");
  await expect(place).toBeVisible();
  await expect(place).toBeDisabled();
  release();
  await expect(page.getByTestId("ask-open")).toBeEnabled({ timeout: 60_000 });
});
