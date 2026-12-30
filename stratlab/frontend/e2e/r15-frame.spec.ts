import { expect, test, type Locator, type Page } from "@playwright/test";
import { openRow } from "./calm-kit";

// Release 15, the page frame (owner, 7 Nov), in the fake world: sections that close and move, remembered across a reload; "Show less"
// after "Show all"; the "Estimate only" note at the top; one click that acts at once everywhere; the kit's calendar; no light stripe
// at a table's edge.
const base = { token_type: "bearer", expires_in: 86400, expires_at: 4102444800, refresh_token: "r" };

async function open(page: Page, where: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const u = new URL(r.request().url());
    return u.hostname === "127.0.0.1" || u.hostname === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  const session = { ...base, access_token: "admin-token", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: { provider: "google" }, user_metadata: {} } };
  await page.addInitScript((s) => {
    localStorage.setItem("sb-demo-auth-token", JSON.stringify(s));
    localStorage.setItem("stratlab.tour.v1", "1");
    localStorage.setItem("stratlab.onboarding.v1", "done");
  }, session);
  await page.goto(where);
  await expect(page.locator("main h1").first()).toBeVisible({ timeout: 30_000 });
  return errors;
}

const section = (page: Page, key: string) => page.locator(`main [data-section="${key}"]`);
const top = async (l: Locator) => (await l.boundingBox())!.y;

// ---------- 1: every section closes to its header, and stays closed ----------
// (changed on purpose, web246: the tax report and Tax tools are pages with a picture now, whose parts are cards and tabs, so these two are done on
// pages that keep sections: US stocks tax and ITR export)
test("a section closes to its header row with one click and stays closed after a reload; it opens again the same way", async ({ page }) => {
  const errors = await open(page, "/money/us-tax");
  const card = section(page, "deadlines-and-rules");
  await expect(card).toBeVisible({ timeout: 30_000 });
  const fold = card.getByRole("button", { name: "Close section" });
  await expect(fold).toHaveAttribute("aria-expanded", "true");
  const tall = (await card.boundingBox())!.height;
  await fold.click();
  await expect(card.getByRole("button", { name: "Open section" })).toHaveAttribute("aria-expanded", "false");
  await expect(card).toHaveClass(/k-folded/);
  expect((await card.boundingBox())!.height).toBeLessThan(Math.min(tall, 90));
  await expect(card.getByRole("heading", { level: 2 })).toBeVisible();          // the header row stays
  await page.reload();
  await expect(section(page, "deadlines-and-rules")).toHaveClass(/k-folded/, { timeout: 30_000 });
  // another page's sections are its own
  await page.goto("/money/itr");
  await expect(section(page, "schedules")).toBeVisible({ timeout: 30_000 });
  await expect(page.locator("main .k-folded")).toHaveCount(0);
  await page.goto("/money/us-tax");
  const again = section(page, "deadlines-and-rules");
  await again.getByRole("button", { name: "Open section" }).click();
  await expect(again).not.toHaveClass(/k-folded/);
  await page.reload();
  await expect(section(page, "deadlines-and-rules").getByRole("button", { name: "Close section" })).toBeVisible({ timeout: 30_000 });
  expect(errors).toEqual([]);
});

// ---------- 2: sections move up and down, and keep their place ----------
// (no page has both movable sections and "On this page" any more: a company's sections stand in fixed places since it was redesigned)
test("Move up puts a section above its neighbour, kept after a reload; Reset order puts it back", async ({ page }) => {
  const errors = await open(page, "/money/us-tax");
  const up = "your-us-trades", low = "deadlines-and-rules";
  // the section that starts first among the two, and the order a screen reader meets them in
  const first = async () => ((await top(section(page, low))) < (await top(section(page, up))) ? low : up);
  await expect(section(page, low)).toBeVisible({ timeout: 30_000 });
  await expect.poll(first).toBe(up);
  await section(page, low).getByRole("button", { name: "Move section" }).click();
  await expect(page.getByRole("menu", { name: "Move section" })).toBeVisible();
  await expect(page.getByRole("menuitem", { name: "Reset order" })).toHaveAttribute("aria-disabled", "true");
  // a year's cards may stand between the two: one step up at a time
  for (let i = 0; i < 8 && (await first()) === up; i++) {
    if (!(await page.getByRole("menu").count())) await section(page, low).getByRole("button", { name: "Move section" }).click();
    await page.getByRole("menuitem", { name: "Move up" }).click();
    await expect(page.getByRole("menu")).toHaveCount(0);
  }
  await expect.poll(first).toBe(low);
  await page.reload();
  await expect(section(page, low)).toBeVisible({ timeout: 30_000 });
  await expect.poll(first).toBe(low);
  // by keyboard: Enter opens the menu on its first item, the arrows move, Enter chooses
  await section(page, low).getByRole("button", { name: "Move section" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("menuitem", { name: "Move up" })).toBeFocused();
  await page.keyboard.press("ArrowUp");
  await expect(page.getByRole("menuitem", { name: "Reset order" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect.poll(first).toBe(up);
  await page.reload();
  await expect(section(page, low)).toBeVisible({ timeout: 30_000 });
  await expect.poll(first).toBe(up);
  expect(errors).toEqual([]);
});

// ---------- 3: Show less after Show all ----------
// (changed on purpose, site87, owner: no "Show more", "Show all" or "+N more" on any list, so no "Show less" either: every list shows every
// item in a block sized to the screen, scrolling inside itself past that)
test("the company page has no Show all and no Show less: every list is whole, each block no taller than the screen", async ({ page }) => {
  // (changed on purpose, web246: the page's parts are tabs, so each of them is opened, every part under its picture open too)
  const errors = await open(page, "/research/IN/RELIANCE");
  for (const part of ["chart", "numbers", "trend", "about", "news"]) {
    await page.goto(`/research/IN/RELIANCE?part=${part}&open=all`);
    await expect(page.getByTestId("co-tabs")).toBeVisible({ timeout: 30_000 });
    await page.waitForTimeout(800);
    await expect(page.getByRole("button", { name: /^(Show all \d+|Show less|Show more)$/ })).toHaveCount(0);
    const tall = await page.locator(".k-tbl-wrap[data-over], .k-scroll[data-over]").evaluateAll((els) => els.map((e) => e.getBoundingClientRect().height).filter((h) => h > innerHeight + 2));
    expect(tall, `${part}: no scrolling block taller than the screen`).toEqual([]);
  }
  expect(errors).toEqual([]);
});

// ---------- 4: the standing note at the top ----------
// (changed on purpose, web246: the tax report says it in its title line and under the picture, unit/tax60; the pages still in the old frame keep the box)
// (changed on purpose, 30 Dec 2026, US stocks tax as approved: the note stands at the foot of the page, as on the tax report and Tax tools: still one, in full, open, and outside every section, so closing one never hides it)
test("the Estimate only note stands open on the page, once, outside every section", async ({ page }) => {
  for (const [path, first] of [["/money/us-tax", "your-us-trades"]] as const) {
    await open(page, path);
    const note = page.getByRole("note", { name: "Estimate only" });
    await expect(note).toBeVisible({ timeout: 30_000 });
    await expect(note).toHaveCount(1); await expect(note).toContainText("not tax advice");
    await expect(section(page, first)).toBeVisible({ timeout: 30_000 });
    await expect(page.locator("main [data-section]").filter({ has: note })).toHaveCount(0);
    // measured once the page has settled (its figures arriving move everything down together)
    await expect.poll(async () => (await note.boundingBox())!.y > (await top(section(page, first)))).toBe(true);
  }
});

// ---------- 5: one click acts, everywhere ----------
test("a click on a page whose code is still on its way shows its loading bar at once, not the old page standing still", async ({ page }) => {
  await open(page, "/money/tax-tools");
  await expect(page.locator("main h1").first()).toHaveText("Tax tools", { timeout: 30_000 });
  await page.route(/\/assets\/.*\.js$/, async (r) => { await new Promise((ok) => setTimeout(ok, 2500)); await r.fallback(); });
  // (changed on purpose, Release 249: with nothing entered the page's one link there is "Add them in the tax report", which opens its income boxes)
  await page.locator('main a[href^="/tax-report"]').filter({ visible: true }).first().click();
  await expect(page.locator(".k-loading").filter({ hasText: "Opening" })).toBeVisible({ timeout: 700 });
  await expect(page.locator("main h1").filter({ visible: true }).first()).toHaveText("Capital gains tax", { timeout: 30_000 });
});

test("with a menu open, a click on something else both closes the menu and acts, the page not jumping back to the menu", async ({ page }) => {
  const errors = await open(page, "/money/us-tax");          // (changed on purpose, web246: a page that keeps sections)
  const low = section(page, "deadlines-and-rules"), up = section(page, "your-us-trades");
  await expect(low).toBeVisible({ timeout: 30_000 });
  await low.getByRole("button", { name: "Move section" }).click();
  await expect(page.getByRole("menu")).toBeVisible();
  const fold = up.getByRole("button", { name: "Close section" });
  await fold.scrollIntoViewIfNeeded();
  const b = (await fold.boundingBox())!;
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2);
  await page.mouse.down(); await page.mouse.up();
  await expect(page.getByRole("menu")).toHaveCount(0);
  await expect(up).toHaveClass(/k-folded/);
  expect(errors).toEqual([]);
});

/** What a click can change: the address, open menus and dialogs, chosen options, the text, the focus, the scroll. */
const state = (page: Page) => page.evaluate(() => {
  const attrs = (sel: string, a: string) => Array.from(document.querySelectorAll(sel)).map((e) => e.getAttribute(a)).join("");
  const f = document.activeElement;
  return [location.href, document.querySelectorAll('[role=dialog], dialog[open], [role=menu], .info-pop').length, attrs("[aria-expanded]", "aria-expanded"),
    attrs("[aria-checked]", "aria-checked"), attrs("[aria-pressed]", "aria-pressed"), attrs("[aria-selected]", "aria-selected"),
    document.querySelectorAll("details[open], :checked, .k-folded").length, document.querySelector("main")?.textContent?.length,
    f ? `${f.tagName}${f.getAttribute("aria-label") ?? ""}${f.textContent?.slice(0, 30)}` : "", Math.round(window.scrollY)].join("|");
});

test("every button, link and fold on the tax and money pages acts on its first click", async ({ page }, info) => {
  test.setTimeout(240_000);
  const phone = info.project.name === "phone";
  await open(page, "/money/tax-tools");
  let acted = 0;
  page.on("download", () => { acted++; });
  page.on("filechooser", () => { acted++; });
  page.on("popup", (p) => { acted++; void p.close(); });
  const dead: string[] = [];
  for (const path of ["/money/tax-tools", "/tax-report", "/money"]) {
    await page.goto(path);
    await expect(page.locator("main h1").first()).toBeVisible({ timeout: 30_000 });
    await page.waitForTimeout(1500);
    const mark = () => page.evaluate(() => {
      const els = Array.from(document.querySelectorAll<HTMLElement>("main button, main a[href], main summary, main [role=radio], main [role=tab]"))
        .filter((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && !(e as HTMLButtonElement).disabled && !e.closest("tbody"); });
      els.forEach((e, i) => e.setAttribute("data-one", String(i)));
      return els.length;
    });
    const n = Math.min(await mark(), 45);
    for (let i = 0; i < n; i++) {
      const el = page.locator(`[data-one="${i}"]`);
      if (!(await el.count()) || !(await el.isVisible())) continue;
      const name = await el.evaluate((e) => `${(e.getAttribute("aria-label") || e.textContent || "").trim().slice(0, 40)} <${e.tagName.toLowerCase()}>`);
      if (/delete|remove|sign out|revoke|forget/i.test(name)) continue;
      await el.scrollIntoViewIfNeeded();
      const before = await state(page), was = acted;
      if (phone) await el.tap();
      else {
        const b = (await el.boundingBox())!;
        await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2);
        await page.mouse.down(); await page.mouse.up();
      }
      const moved = await expect.poll(async () => acted > was || (await state(page)) !== before, { timeout: 1500 }).toBe(true).then(() => true, () => false);
      if (!moved) dead.push(`${path}: ${name}`);
      if (new URL(page.url()).pathname !== path) {
        await page.goto(path);
        await expect(page.locator("main h1").first()).toBeVisible({ timeout: 30_000 });
        await page.waitForTimeout(800);
        await mark();
      } else {
        await page.keyboard.press("Escape");
        if (await page.locator("[role=dialog]").count()) await page.keyboard.press("Escape");
      }
    }
  }
  expect(dead, "controls that did nothing on their first click").toEqual([]);
});

// ---------- 6: the kit's calendar ----------
test("a date box opens the kit's calendar on its first click; a day picks; Esc and a click outside close it", async ({ page }) => {
  const errors = await open(page, "/money/calendar");
  const box = page.locator("main .k-date").first();
  await expect(box).toBeVisible({ timeout: 30_000 });
  const input = box.locator("input");
  await input.click();
  const cal = box.getByRole("dialog");
  await expect(cal).toBeVisible();
  await expect(cal.getByRole("grid")).toBeVisible();
  await expect(input).toBeFocused();                       // typing still works while it is open
  const title = (await cal.locator(".k-dp-title").textContent())!;
  await cal.getByRole("button", { name: "Next month" }).click();
  await expect(cal.locator(".k-dp-title")).not.toHaveText(title);
  const day = cal.locator(".k-dp-day:not(.out):not(:disabled)").nth(10);
  const said = (await day.getAttribute("aria-label"))!;      // "Tuesday 10 November 2026"
  await day.click();
  await expect(cal).toHaveCount(0);
  const [, d, m, y] = said.match(/(\d+) (\w+) (\d{4})$/)!;
  await expect(input).toHaveValue(`${d} ${m.slice(0, 3)} ${y}`);
  // its button opens it with focus on the chosen day; the arrows move; Esc closes and goes back to the box
  await box.getByRole("button", { name: /on a calendar$/ }).click();
  await expect(cal).toBeVisible();
  await expect(cal.locator(".k-dp-day.on")).toBeFocused();
  await page.keyboard.press("ArrowRight");
  await expect(cal.locator(".k-dp-day:focus")).not.toHaveClass(/\bon\b/);
  await page.keyboard.press("Escape");
  await expect(cal).toHaveCount(0);
  await expect(input).toBeFocused();
  await input.click();
  await expect(cal).toBeVisible();
  await page.locator("main h1").first().click();
  await expect(cal).toHaveCount(0);
  expect(errors).toEqual([]);
});

// ---------- 7: no light stripe ----------
test("a table that does not scroll has no painted edge or fade at its right side", async ({ page }) => {
  await open(page, "/tax-report");
  await openRow(page, "tax-steps");          // (changed on purpose, 30 Dec 2026, Tax report as approved: its tables stand in the boxes under the year)
  await expect(page.locator("main .k-tbl-wrap").first()).toBeVisible({ timeout: 30_000 });
  const edges = await page.evaluate(() => Array.from(document.querySelectorAll<HTMLElement>(".k-tbl-wrap, .table-wrap"))
    .filter((w) => w.scrollWidth <= w.clientWidth + 1)
    .map((w) => { const s = getComputedStyle(w); return `${s.backgroundImage} ${s.maskImage === "none" ? "" : s.getPropertyValue("--k-edge").trim()}`; }));
  expect(edges.length).toBeGreaterThan(0);
  for (const e of edges) expect(e.trim()).toMatch(/^none( 0px)?$/);
});
