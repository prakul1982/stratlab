import { expect, test, type Page } from "@playwright/test";
import { NAV } from "../src/lib/nav";
import { sessionAs } from "./pages-kit";

// The menu "Contents" (owner, 29 Dec 2026): each entry says what is inside; one section open at a time in Invest; a strip of icons; a phone's
// bottom bar; plan locks; the keyboard; both themes. (That nothing of the old menu is gone: e2e/menu-parts.spec.ts.)
async function open(page: Page, path: string, o: { token?: string; scheme?: "light" | "dark"; reduced?: boolean } = {}) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  if (o.scheme || o.reduced) await page.emulateMedia({ ...(o.scheme ? { colorScheme: o.scheme } : {}), ...(o.reduced ? { reducedMotion: "reduce" as const } : {}) });
  await page.route("**/me/prefs", (r) => (r.request().method() === "PUT" ? r.fulfill({ json: { prefs: {} } }) : r.fallback()));
  await page.route(/\/me(\?.*)?$/, async (r) => {
    if (r.request().method() !== "GET") return r.fallback();
    const res = await r.fetch(), me = await res.json();
    await r.fulfill({ response: res, json: { ...me, prefs: { ...(me.prefs || {}), level: "some", focus: "both", companies: "all" } } });
  });
  const who = o.token ?? "pro";
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, sessionAs(`${who}-token`, `u-${who}`, `${who}@example.com`));
  await page.goto(path);
  await expect(page.locator("main h1").first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("plan-chip")).toBeAttached({ timeout: 30_000 });
  return errors;
}
const side = (page: Page) => page.locator("aside.sidebar");
const pages = (page: Page, label: string) => side(page).getByRole("button", { name: `${label} pages`, exact: true });
const openOnes = (page: Page) => side(page).locator('.side-entry[data-open="true"]').evaluateAll((els) => els.map((e) => e.getAttribute("data-group")));

test("each entry says what is inside on one line that is not cut, and its link keeps its own name", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  for (const space of ["trade", "invest", "money"] as const) {
    const errors = await open(page, `/${space}`);
    if (phone) await page.getByRole("button", { name: "Open menu" }).click();
    const rows = side(page).locator(".side-entry > .side-head > a");
    await expect(rows).toHaveText(NAV[space].groups.map((g) => g.label));
    const lines = await side(page).locator(".side-entry .side-what").evaluateAll((els) => els.map((e) => ({ says: e.getAttribute("data-what"), drawn: getComputedStyle(e, "::after").content.replace(/^"|"$/g, ""),
      cut: e.scrollWidth - e.clientWidth, tall: e.getBoundingClientRect().height, size: parseFloat(getComputedStyle(e).fontSize) })));
    expect(lines.map((l) => l.says)).toEqual(NAV[space].groups.map((g) => g.what));
    for (const l of lines) {
      expect(l.cut, `"${l.says}" is cut`).toBeLessThanOrEqual(0);
      expect(l.tall, `"${l.says}" is on one line`).toBeLessThan(l.size * 1.6);
      expect(l.size).toBeGreaterThanOrEqual(12);
    }
    // the menu's whole text is 12px or more, and nothing in it is cut
    const bad = await side(page).evaluate((aside) => Array.from(aside.querySelectorAll<HTMLElement>("*")).filter((e) => e.checkVisibility({ visibilityProperty: true }) && !e.closest(".sr-only, .logo"))
      .filter((e) => [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent!.trim())).flatMap((e) => [
        parseFloat(getComputedStyle(e).fontSize) < 12 ? `${e.textContent}: ${getComputedStyle(e).fontSize}` : "", e.clientWidth > 1 && e.scrollWidth > e.clientWidth + 1 ? `${e.textContent}: cut` : ""]).filter(Boolean));
    expect(bad).toEqual([]);
    expect(errors).toEqual([]);
  }
});

test("Invest has one section open at a time, over 200ms; its folded pages are out of the Tab order", async ({ page }, info) => {
  test.skip(info.project.name === "phone", "the phone has its own test below");
  const errors = await open(page, "/research/screens");
  expect(await openOnes(page)).toEqual(["find-stocks"]);
  await pages(page, "Market today").click();
  expect(await openOnes(page)).toEqual(["market-today"]);
  await expect(side(page).locator("#side-sub-find-stocks")).toBeHidden();
  const motion = await side(page).locator('[data-group="market-today"] .side-fold').evaluate((e) => { const c = getComputedStyle(e); return [c.transitionProperty, c.transitionDuration, c.transitionTimingFunction]; });
  expect(motion).toEqual(["grid-template-rows", "0.2s", "cubic-bezier(0.2, 0.7, 0.2, 1)"]);
  // fully open after it: every page of it can be seen and pressed
  await expect(side(page).getByRole("link", { name: "Today's brief" })).toBeInViewport();
  // the keyboard: Space folds it, and Tab then goes to the next entry, not into the folded pages
  await pages(page, "Market today").focus();
  await page.keyboard.press("Space");
  await expect(pages(page, "Market today")).toHaveAttribute("aria-expanded", "false");
  expect(await openOnes(page)).toEqual([]);
  await expect(side(page).locator("#side-sub-market-today")).toBeHidden();
  await page.keyboard.press("Tab");
  await expect(side(page).getByRole("link", { name: "Market data", exact: true })).toBeFocused();
  // the choice is kept over a reload; opening a page of another section opens that one
  await pages(page, "Watchlist").click();
  await page.reload();
  await expect(pages(page, "Watchlist")).toHaveAttribute("aria-expanded", "true", { timeout: 30_000 });
  expect(await openOnes(page)).toEqual(["watch"]);
  await side(page).getByRole("link", { name: "Companies", exact: true }).click();
  await expect(page).toHaveURL(/\/research$/);
  await expect(pages(page, "Companies")).toHaveAttribute("aria-expanded", "true");
  expect(await openOnes(page)).toEqual(["companies"]);
  expect(errors).toEqual([]);
});

test("Money and Trade show every section's pages when there is room, and folding one opens no other", async ({ page }, info) => {
  test.skip(info.project.name === "phone", "a laptop's menu");
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page, "/money");
  expect(await openOnes(page)).toEqual(["portfolio", "tax", "plan"]);
  await page.goto("/trade");
  await page.setViewportSize({ width: 1440, height: 800 });
  await expect.poll(() => openOnes(page)).toEqual(["strategies", "practise"]);
  await pages(page, "Practise").click();
  await expect(pages(page, "Practise")).toHaveAttribute("aria-expanded", "false");
  expect(await openOnes(page)).toEqual(["strategies"]);
  await expect(side(page).locator(".side-more")).toHaveCount(0);
});

test("no motion for a reader who asked for less", async ({ page }) => {
  await open(page, "/research/screens", { reduced: true });
  await side(page).dispatchEvent("pointerdown");
  const t = await page.evaluate(() => ["aside.sidebar", ".side-fold", ".side-sub", ".side-chev"].map((s) => getComputedStyle(document.querySelector(s)!).transitionDuration));
  expect(new Set(t)).toEqual(new Set(["0s"]));
});

test("the strip of icons: 76px, every entry over its word, a section's pages beside it, and back", async ({ page }, info) => {
  test.skip(info.project.name === "phone", "a laptop's menu");
  const errors = await open(page, "/research/screens");
  await side(page).getByRole("button", { name: "Hide the menu" }).click();
  expect((await side(page).boundingBox())!.width).toBeCloseTo(76, 0);
  const nav = side(page).getByRole("navigation", { name: "Main" });
  await expect(nav.locator(".side-entry > .side-head > a")).toHaveText(NAV.invest.groups.map((g) => g.label));
  await expect(side(page).getByRole("group", { name: "Space" }).getByRole("button")).toHaveText(["My space", "Trade", "Invest", "Money"]);
  for (const name of ["Look up a company", /^Ask or do anything/, /account menu$/, /^India (open|closed)/]) await expect(side(page).getByRole("button", { name })).toBeVisible();
  // its words are whole
  expect(await side(page).evaluate((a) => Array.from(a.querySelectorAll<HTMLElement>(".side-name, .side-home-label, .side-short, .space-switch button")).filter((e) => e.checkVisibility() && e.scrollWidth > e.clientWidth + 1).map((e) => e.textContent))).toEqual([]);
  // one section's pages beside the strip, on the screen; Esc puts them away and gives the button back
  await pages(page, "Market today").focus();
  await page.keyboard.press("Enter");
  const sub = side(page).locator("#side-sub-market-today");
  await expect(sub.getByRole("link")).toHaveText(NAV.invest.groups.find((g) => g.id === "market-today")!.pages.map((p) => p.label));
  const b = (await sub.boundingBox())!;
  expect(b.x).toBeGreaterThanOrEqual(76);
  expect(b.y + b.height).toBeLessThanOrEqual(page.viewportSize()!.height);
  await page.keyboard.press("Escape");
  await expect(sub).toBeHidden();
  await expect(pages(page, "Market today")).toBeFocused();
  await pages(page, "Companies").click();
  await side(page).getByRole("link", { name: "Compare", exact: true }).click();
  await expect(page).toHaveURL(/\/research\/compare$/);
  await expect(side(page).locator("#side-sub-companies")).toBeHidden();
  // the account's menu opens beside it, whole
  await side(page).getByRole("button", { name: /account menu$/ }).click();
  await expect(page.getByRole("menuitem", { name: "Sign out" })).toBeInViewport({ ratio: 1 });
  await page.keyboard.press("Escape");
  // kept over a reload, and back to the full menu
  await page.reload();
  await side(page).getByRole("button", { name: "Show the menu" }).click();
  expect((await side(page).boundingBox())!.width).toBeCloseTo(272, 0);
  await expect(pages(page, "Companies")).toHaveAttribute("aria-expanded", "true");
  expect(errors).toEqual([]);
});

test("a phone's bottom bar: the four spaces and Search on every page; a space opens its list over its home", async ({ page }, info) => {
  test.skip(info.project.name !== "phone", "the phone's bar");
  const errors = await open(page, "/research/screens");
  const bar = page.getByRole("navigation", { name: "Spaces and search" });
  await expect(bar.getByRole("button")).toHaveText(["My space", "Trade", "Invest", "Money", "Search"]);
  const vh = page.viewportSize()!.height, box = (await bar.boundingBox())!;
  expect(box.y + box.height).toBeCloseTo(vh, 0);
  for (const b of await bar.getByRole("button").all()) expect((await b.boundingBox())!.height).toBeGreaterThanOrEqual(44);
  // the end of the page is clear of it
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  expect(await page.evaluate(() => document.getElementById("main")!.getBoundingClientRect().bottom)).toBeLessThanOrEqual(box.y + 1);
  // the space showing opens its list; the same bar is at the same place under it
  await bar.getByRole("button", { name: "Invest, open menu" }).click();
  const menu = page.getByRole("dialog", { name: "Menu" });
  await expect(menu).toBeVisible();
  await expect(menu.locator(".side-where")).toHaveText("Invest7 groups");
  expect(await openOnes(page)).toEqual(["find-stocks"]);
  for (const h of await menu.locator(".side-entry > .side-head").all()) expect((await h.boundingBox())!.height).toBeCloseTo(62, 0);
  await pages(page, "Companies").click();
  await expect.poll(() => openOnes(page)).toEqual(["companies"]);
  const inMenu = (await menu.getByRole("group", { name: "Space" }).getByRole("button", { name: "Trade" }).boundingBox())!, inBar = (await bar.getByRole("button", { name: "Trade", exact: true }).boundingBox())!;
  expect(Math.abs(inMenu.x - inBar.x) + Math.abs(inMenu.y - inBar.y)).toBeLessThanOrEqual(3);
  // another space: its home, with its own list still open; the one showing again: its home, and the list goes
  await menu.getByRole("group", { name: "Space" }).getByRole("button", { name: "Money" }).click();
  await expect(page).toHaveURL(/\/money$/);
  await expect(menu.locator(".side-where")).toHaveText("Money3 groups");
  await menu.getByRole("group", { name: "Space" }).getByRole("button", { name: "Money" }).click();
  await expect(menu).toHaveCount(0);
  await bar.getByRole("button", { name: "Trade", exact: true }).click();
  await expect(page).toHaveURL(/\/trade$/);
  await expect(menu.locator(".side-where")).toHaveText("Trade4 groups");
  await page.keyboard.press("Escape");
  await expect(menu).toHaveCount(0);
  // Search, from the bar
  await bar.getByRole("button", { name: "Search or ask anything" }).click();
  await expect(page.locator(".palette")).toBeVisible();
  expect(errors).toEqual([]);
});

test("a page the plan lacks keeps its lock and its name, and opens", async ({ page }, info) => {
  await open(page, "/research/screens", { token: "free" });
  if (info.project.name === "phone") await page.getByRole("button", { name: "Open menu" }).click();
  const link = side(page).getByRole("link", { name: "Trend scan", exact: true });
  await expect(link.locator(".side-lock")).toHaveAttribute("data-plan", "Basic");
  await expect(link).toHaveAttribute("title", /on the Basic plan/);
  await link.click();
  await expect(page).toHaveURL(/\/research\/scan$/);
});

test("the menu stays still under a press: letters that arrive between the press and the release don't move it, and the page opens", async ({ page }, info) => {
  await page.setViewportSize({ width: info.project.name === "phone" ? 390 : 1280, height: 560 });
  // the page's letters are said to have arrived when the test says so
  await page.addInitScript(() => { const w = window as unknown as { arrive: () => void }; const ready = new Promise<FontFaceSet>((ok) => { w.arrive = () => ok(document.fonts); }); Object.defineProperty(document.fonts, "ready", { get: () => ready }); });
  await open(page, "/invest/ipos");
  if (info.project.name === "phone") await page.getByRole("button", { name: "Open menu" }).click();
  const link = side(page).getByRole("link", { name: "Results", exact: true }), at = () => link.evaluate((e) => Math.round(e.getBoundingClientRect().top));
  await expect(link).toBeInViewport();
  await page.addStyleTag({ content: ".sidebar .side-sub a { margin-bottom: 40px; }" });        // the rows grow, as they do with the page's own letters
  // the phone's menu has finished sliding in (on a slow machine it was still on its way)
  await page.locator(".sidebar").evaluate((e) => Promise.all(e.getAnimations({ subtree: true }).map((a) => a.finished.catch(() => null))));
  const box = (await link.boundingBox())!;
  await page.mouse.move(box.x + 30, box.y + box.height / 2);
  await page.mouse.down();
  const before = await at();
  await page.evaluate(() => (window as unknown as { arrive: () => void }).arrive());
  await page.waitForTimeout(200);
  expect(await at()).toBe(before);        // it used to jump 80
  await page.mouse.up();
  await expect(page).toHaveURL(/\/research\/results$/);
});

for (const scheme of ["light", "dark"] as const) test(`${scheme}: one blue outline, on the open page; every word is readable on its box`, async ({ page }, info) => {
  await open(page, "/research/screens", { scheme });
  if (info.project.name === "phone") { await page.getByRole("button", { name: "Open menu" }).click(); await page.waitForTimeout(300); }
  const m = await side(page).evaluate((aside) => {
    const c = document.createElement("canvas").getContext("2d", { willReadFrequently: true })!;
    const px = (v: string) => { c.clearRect(0, 0, 1, 1); c.fillStyle = v; c.fillRect(0, 0, 1, 1); return [...c.getImageData(0, 0, 1, 1).data]; };
    const blue = px(getComputedStyle(document.documentElement).getPropertyValue("--blue")).join();
    const lum = (p: number[]) => { const f = (x: number) => { x /= 255; return x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4; }; return .2126 * f(p[0]) + .7152 * f(p[1]) + .0722 * f(p[2]); };
    const back = (e: Element | null): number[] => { for (; e; e = e.parentElement) { const p = px(getComputedStyle(e).backgroundColor); if (p[3] > 250) return p; } return [255, 255, 255, 255]; };
    const all = Array.from(aside.querySelectorAll<HTMLElement>("*")).filter((e) => e.checkVisibility({ visibilityProperty: true }));
    const ring = all.filter((e) => { const s = getComputedStyle(e), sh = s.boxShadow.match(/rgba?\([^)]*\)/)?.[0]; return (sh && px(sh).join() === blue) || (parseFloat(s.borderTopWidth) > 0 && px(s.borderTopColor).join() === blue); });
    const dim = all.filter((e) => !e.closest(".sr-only, .logo") && ([...e.childNodes].some((n) => n.nodeType === 3 && n.textContent!.trim()) || e.dataset.what)).map((e) => {
      const a = lum(px(getComputedStyle(e).color)), b = lum(back(e));
      return { t: e.dataset.what ?? e.textContent, r: (Math.max(a, b) + .05) / (Math.min(a, b) + .05) };
    }).filter((x) => x.r < 4.5).map((x) => `${x.t}: ${x.r.toFixed(2)}`);
    return { ring: ring.map((e) => e.textContent), dim };
  });
  expect(m.ring).toEqual(["Screener"]);
  expect(m.dim).toEqual([]);
});
