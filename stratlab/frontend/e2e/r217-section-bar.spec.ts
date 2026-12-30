import { expect, test, type Locator, type Page } from "@playwright/test";
import { openRow } from "./calm-kit";

// R217 (the owner, 24 Dec: the theme page's contents list is "still trash ui"): a section bar one line tall, held at the top of the screen,
// its groups marked as the page is read; on a phone one button and a sheet. On the fake world's theme and a company.
const THEME_URL = "/research/themes?region=IN&q=" + encodeURIComponent("India steel and mining");
/* (changed on purpose, 30 Dec 2026, the Theme page as approved: its sections stand in named boxes, one open at a time, so it has no bar any more. The bar's own ways are checked on the page that still
 * has one, a company that no longer trades; what the theme's bar did for a reader, every section by name, by a press, by the keys and by a link, is checked on its boxes) */
const OLD = "/research/IN/TATASTEEL";
const SHOTS = process.env.E2E_SHOTS;
const BAR = 46;

test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });

async function open(page: Page, phone: boolean, url = THEME_URL, scheme: "light" | "dark" = "light", admin = false, listed = true) {
  const n = phone ? 280 : 277, exp = Math.floor(Date.now() / 1000) + 86400;
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" });
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); },
    { access_token: admin ? "admin-token" : `load-${n}`, token_type: "bearer", expires_in: 86400, expires_at: exp, refresh_token: "r",
      user: { id: admin ? "u-admin" : `u-load-${n}`, aud: "authenticated", email: admin ? "owner@example.com" : `load${n}@example.com`, role: "authenticated", app_metadata: {}, user_metadata: {} } });
  if (url === OLD) await page.route(/\/research\/company\/IN\/TATASTEEL(\?|$)/, async (r) => { const res = await r.fetch(); await r.fulfill({ response: res, json: { ...(await res.json()), delisted: { on: "2026-09-30", how: "merged", into: "NTPC Ltd", into_symbol: "NTPC" } } }); });
  await page.goto(url);
  const welcome = page.getByRole("dialog", { name: "What brings you here?" });
  if (await welcome.waitFor({ timeout: 4000 }).then(() => true).catch(() => false)) { await welcome.getByRole("button", { name: /^All of it/ }).click(); await page.goto(url); }
  const bar = page.getByRole("navigation", { name: "On this page" });
  if (listed) await expect(bar).toBeVisible({ timeout: 90_000 });
  return { errors, bar };
}

const box = async (l: Locator) => (await l.boundingBox())!;
const headerH = (page: Page) => page.evaluate(() => { const t = document.querySelector(".topbar"); return t && getComputedStyle(t).display !== "none" ? t.getBoundingClientRect().height : 0; });
const sideways = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
/** A section's heading is on the screen, wholly under the bar and close to it. */
async function under(page: Page, bar: Locator, id: string) {
  await expect.poll(async () => {
    const b = await box(bar), h = await box(page.locator(`[id="${id}"] h2`).first());
    const d = h.y - (b.y + b.height);
    return d >= 0 && d < 90 ? "under the bar" : `${Math.round(d)}px from the bar`;
  }).toBe("under the bar");
}

test("a laptop: one line that stays at the top, goes to the section pressed and marks where the reader is", async ({ page }, info) => {
  test.skip(info.project.name === "phone", "the phone has its own below");
  await page.setViewportSize({ width: 1440, height: 900 });
  const { errors, bar } = await open(page, false, OLD, "light", true);
  const tab = (name: string) => bar.getByRole("link", { name, exact: true }).filter({ visible: true }), marked = bar.locator(".k-pagebar-t[aria-current]:visible");
  expect((await box(bar)).height).toBe(BAR);
  await expect(bar.locator(".k-pagebar-t:visible").first()).toHaveText("Key numbers"); await expect(marked).toHaveText(["Key numbers"]);
  // held at the top, and the page doesn't move as it becomes so
  const before = await box(page.locator("#co-numbers")), y0 = (await box(bar)).y;
  await page.evaluate((y) => window.scrollTo(0, y), y0 + 300);
  await expect(bar).toHaveAttribute("data-stuck", "true");
  expect((await box(bar)).y).toBe(0);
  // (web246: against where the page really is scrolled, part pixels and all, so rounding can't make a difference of its own)
  expect(Math.abs((await box(page.locator("#co-numbers"))).y + await page.evaluate(() => window.scrollY) - before.y)).toBeLessThan(1);
  await tab("Statements").click();
  await under(page, bar, "co-statements");
  await expect(page.locator("#co-statements")).toBeFocused();
  await expect(marked).toHaveText(["Statements"]);
  // a chart above it that draws late doesn't push the section away
  await page.locator("#co-numbers").evaluate((e) => { e.style.paddingBottom = "700px"; });
  await page.waitForTimeout(400);
  await under(page, bar, "co-statements");
  await expect(marked).toHaveText(["Statements"]);
  // by keyboard alone: along the bar, Enter
  const still = await page.evaluate(() => window.scrollY);
  await tab("Key numbers").focus();
  expect(await page.evaluate(() => window.scrollY), "a focus on the bar doesn't move the page").toBe(still);
  await page.keyboard.press("ArrowRight");
  await expect(bar.locator(".k-pagebar-t:visible").nth(1)).toBeFocused();
  const id = (await bar.locator(".k-pagebar-t:visible").nth(1).getAttribute("href"))!.slice(1);
  await page.keyboard.press("Enter");
  await under(page, bar, id);
  // read on by scrolling: the mark follows
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  await expect(marked).toHaveText(["News"]);
  await page.evaluate(() => window.scrollTo(0, 0));
  await expect(bar).not.toHaveAttribute("data-stuck", "true");
  await expect(marked).toHaveText(["Key numbers"]);
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  // printed without it
  await page.emulateMedia({ media: "print" });
  await expect(bar).toBeHidden();
  expect(errors).toEqual([]);
});

test("a narrower window keeps one line: what doesn't fit is behind More, and every section can still be reached", async ({ page }, info) => {
  test.skip(info.project.name === "phone", "a laptop's window");
  await page.setViewportSize({ width: 960, height: 800 });
  const { bar } = await open(page, false, OLD, "light", true);
  const right = async () => { const b = await box(bar); return Math.max(...await bar.locator(".k-pagebar-t:visible").evaluateAll((els) => els.map((e) => e.getBoundingClientRect().right))) - (b.x + b.width); };
  for (const width of [960, 760, 1200, 660]) {
    await page.setViewportSize({ width, height: 800 });
    await expect.poll(right, `at ${width}px`).toBeLessThanOrEqual(13);       // a tab's own padding may hang over the edge, its words don't
    expect((await box(bar)).height).toBe(BAR);
    expect(await sideways(page)).toBeLessThanOrEqual(0);
  }
  const more = bar.getByRole("button", { name: "More", exact: true }), menu = bar.locator(".k-pagebar-menu");
  await more.click();
  await expect(more).toHaveAttribute("aria-expanded", "true");
  const m = await box(menu), b = await box(bar);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/bar-660-light-more.png` });
  expect(m.x + m.width).toBeLessThanOrEqual(b.x + b.width + 1);
  // Escape closes it and gives the focus back; so does a press elsewhere close it
  await page.keyboard.press("Escape");
  await expect(menu).toHaveCount(0);
  await expect(more).toBeFocused();
  await more.click(); await expect(menu).toHaveCount(1);
  await page.mouse.click(640, 700);
  await expect(menu).toHaveCount(0);
  // down into the menu by the keys, round to the first
  await more.focus(); await page.keyboard.press("Enter"); await page.keyboard.press("ArrowDown");
  await expect(bar.locator(".k-navlist-a").first()).toBeFocused();
  await page.keyboard.press("End"); await page.keyboard.press("ArrowDown");
  await expect(bar.locator(".k-navlist-a").first()).toBeFocused();
  await page.emulateMedia({ reducedMotion: "no-preference" });                // the page glides there, and the sections flown past are never marked
  await page.evaluate(() => { const w = window as unknown as { __marks: Set<string> }; w.__marks = new Set();
    new MutationObserver(() => document.querySelectorAll(".k-pagebar-tabs > li:not([hidden]) > [aria-current]").forEach((e) => w.__marks.add(e.textContent || "")))
      .observe(document.querySelector(".k-pagebar")!, { subtree: true, attributes: true, childList: true }); });
  await bar.getByRole("link", { name: "News", exact: true }).click();
  await expect(menu).toHaveCount(0);
  await expect(more).toHaveAttribute("aria-current", "true");
  await page.waitForTimeout(400);
  expect(await page.evaluate(() => [...(window as unknown as { __marks: Set<string> }).__marks])).toEqual(["More"]);
});

test("a phone: one line with the section's name, held under the header, that opens the whole list", async ({ page }, info) => {
  test.skip(info.project.name !== "phone", "the laptop has its own above");
  await page.setViewportSize({ width: 390, height: 844 });
  const { errors, bar } = await open(page, true, OLD, "light", true);
  const now = bar.getByRole("button");
  await expect(now).toHaveText(/On this page\s*Key numbers/);
  expect((await box(now)).height).toBeGreaterThanOrEqual(44);
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  await now.click();
  const sheet = page.getByRole("dialog", { name: "On this page" });
  await expect(sheet).toBeVisible();
  const s = await box(sheet);
  expect([s.x, s.width, Math.round(s.y + s.height)]).toEqual([0, 390, 844]);
  for (const h of await sheet.locator(".k-navlist-a").evaluateAll((els) => els.map((e) => e.getBoundingClientRect().height))) expect(h).toBeGreaterThanOrEqual(44);
  await sheet.getByRole("link", { name: "Statements" }).click();
  await expect(sheet).toHaveCount(0);
  await under(page, bar, "co-statements");
  await expect(bar).toHaveAttribute("data-stuck", "true");
  expect(Math.abs((await box(bar)).y - await headerH(page)), "the bar sits on the header's edge").toBeLessThanOrEqual(1);
  await expect(now).toHaveText(/Statements/);
  // opened again, it starts on the section being read; Escape closes it
  await now.click();
  await expect(sheet.locator("[aria-current=location]")).toBeFocused();
  await expect(sheet.locator("[aria-current=location]")).toBeInViewport();
  await page.keyboard.press("Escape");
  await expect(sheet).toHaveCount(0);
  await expect(now).toBeFocused();
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
});

test("a theme's sections are boxes under their names: by a press, by the keys and by a link, the open one marked", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  await page.setViewportSize(phone ? { width: 390, height: 844 } : { width: 1440, height: 900 });
  const { errors, bar } = await open(page, phone, THEME_URL, "light", false, false), boxes = page.getByTestId("behind").locator(".behind-boxes [data-row]");
  await expect(boxes.first()).toBeVisible({ timeout: 90_000 });
  await expect(bar).toHaveCount(0);
  const names = (await boxes.allInnerTexts()).join(" | ");
  for (const n of ["How the parts earn", "Tailwinds and risks", "Size and valuation", "Latest quarters", "News and dated events"]) expect(names).toMatch(new RegExp(n, "i"));
  for (const h of await boxes.evaluateAll((els) => els.map((e) => e.getBoundingClientRect().height))) expect(h).toBeGreaterThanOrEqual(44);
  // by the keys alone
  const value = page.locator('[data-row="theme-value"]');
  await value.focus(); await page.keyboard.press("Enter");
  await expect(value).toHaveAttribute("aria-expanded", "true");
  await expect(page.locator("#te-balance")).toBeVisible({ timeout: 30_000 });
  // one at a time, and a link to a section opens its box and brings the section up
  await openRow(page, "theme-risks");
  await expect(value).toHaveAttribute("aria-expanded", "false");
  await page.goto(`${THEME_URL}#te-balance`);
  await expect(value).toHaveAttribute("aria-expanded", "true", { timeout: 60_000 });
  await expect(page.locator("#te-balance h2").first()).toBeInViewport({ timeout: 30_000 });
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  await expect(page.getByTestId("theme-blog")).toHaveCount(0);              // the admin's row is the admin's
  expect(errors).toEqual([]);
});

// (the tax report's bar, with a section moved, is in r15-frame.spec.ts)
test("a company's overview has tabs in the bar's place, and no list of sections beside them", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  // (changed on purpose, web246: the overview's parts are tabs, one open at a time, so it has no list of sections; a link to one opens its tab)
  const { errors, bar } = await open(page, phone, "/research/IN/RELIANCE", "light", false, false);
  const tabs = page.getByTestId("co-tabs");
  await expect(tabs.getByRole("tab")).toHaveCount(6, { timeout: 60_000 });      // (six since 30 Dec 2026, the company page as approved: its owners are one of them)
  await expect(bar.filter({ visible: true })).toHaveCount(0);
  await expect(page.locator("#co-numbers")).toBeVisible();
  await tabs.getByRole("tab", { name: "What they do" }).click();
  await expect(page.locator("#co-about h2").first()).toBeVisible();
  await expect(page.locator("#co-numbers")).toBeHidden();
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  await page.getByRole("radio", { name: "Full analysis" }).click();
  await expect(tabs).toBeHidden();
  expect(errors).toEqual([]);
});

test("the admin's row to draft a post is the theme page's very last, and no one else has it", async ({ page }, info) => {
  await open(page, info.project.name === "phone", THEME_URL, "light", true, false);
  const row = page.getByTestId("theme-blog");
  // (changed on purpose, F5, Release 225: the page is drawn in pieces, and this row comes under the last of them)
  await expect(page.getByTestId("pieces-left")).toHaveCount(0, { timeout: 60_000 });
  await expect(row).toContainText("Only you see this", { timeout: 60_000 });
  expect(await row.evaluate((e) => e.parentElement!.classList.contains("k-page") && !e.nextElementSibling), "nothing is under it").toBe(true);
  await row.scrollIntoViewIfNeeded();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/theme-admin-row-${info.project.name}.png` });
});

// pictures to look at: E2E_SHOTS=<folder>
for (const scheme of ["light", "dark"] as const) {
  test(`screenshots (${scheme})`, async ({ page }, info) => {
    test.skip(!SHOTS, "only when E2E_SHOTS names a folder");
    test.setTimeout(180_000);
    const phone = info.project.name === "phone";
    await page.setViewportSize(phone ? { width: 390, height: 844 } : { width: 1440, height: 900 });
    for (const [what, url] of [["company", OLD]] as const) {
      const { bar } = await open(page, phone, url, scheme);
      await page.waitForTimeout(1500);
      await page.mouse.move(700, 600);
      const shot = (s: string) => page.screenshot({ path: `${SHOTS}/${what}-${phone ? 390 : 1440}-${scheme}-${s}.png` });
      const y = (await box(bar)).y + await page.evaluate(() => window.scrollY);
      await page.evaluate((to) => window.scrollTo(0, to), y - 380);
      await page.waitForTimeout(200);
      await shot("1-top");
      await page.evaluate((to) => window.scrollTo(0, to), y + 2600);
      await page.waitForTimeout(300);
      await shot("2-held");
      const b = phone ? bar.getByRole("button") : bar.getByRole("button", { name: /^More$/ }).filter({ visible: true }).first();
      if (await b.count()) { await b.click(); await page.waitForTimeout(200); await shot("3-open"); }
    }
  });
}
