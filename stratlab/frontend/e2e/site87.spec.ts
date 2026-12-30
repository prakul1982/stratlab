import { expect, test, type Page } from "@playwright/test";

// site87 (Release 87): the owner's rules, proved on the fake world.
// 1. SCROLL BY SCREEN ("it works on screen size, how much of the block a person can see on screen. Then you give a scroll"): a list or table
//    block is never taller than the screen; content that fits is drawn whole (Mood's 16 sectors at 1440x900), only content taller than the
//    screen scrolls inside its block, with its header row sticky (the owner's reference: Movers), never for fewer than three hidden rows.
// 2. Every side-by-side layout ends level (±2 px): Invest home's watchlist beside the column of Coming up and Results today, /mine's pair.
// 3. No "Show more", "Show all", "+N more" or paging button on any list; long server lists load more on their own (Filings).
// 4. Themes: compact chips, never the same theme twice, the "updated" day inside the chip (no hover box over the next chips), India and the
//    US strictly apart: switching market never maps India's "India defence" in the US.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
// S87_SHOTS=<folder>: also save the screenshots (the lane's before/after; never in CI)
const SHOTS = process.env.S87_SHOTS;
const TAG = process.env.S87_TAG ?? "after";
const SYMS = ["RELIANCE", "TCS", "INFY", "HDFCBANK", "ICICIBANK", "SBIN", "ITC", "LT", "AXISBANK", "KOTAKBANK", "BHARTIARTL", "MARUTI", "TITAN", "ONGC", "WIPRO",
  "SUNPHARMA", "NTPC", "POWERGRID", "TATASTEEL", "HINDALCO"];

async function signIn(page: Page, theme: "dark" | "light" = "dark") {
  const user = { id: "u-pro", aud: "authenticated", email: "u-pro@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} };
  await page.addInitScript(([u, th]) => {
    try {
      localStorage.setItem("sb-demo-auth-token", JSON.stringify({ access_token: "pro-token", token_type: "bearer", expires_in: 3600, expires_at: 4102444800, refresh_token: "r", user: u }));
      localStorage.setItem("stratlab.tour.v1", "1");
      localStorage.setItem("stratlab.consent.v1", "no");
      localStorage.setItem("stratlab-theme", th);
    } catch { /* none */ }
  }, [user, theme] as const);
  await page.route(`${API}/me`, async (r) => { const res = await r.fetch(); await r.fulfill({ response: res, json: { ...(await res.json()), established: true } }); });
}

async function watchWorld(page: Page, watch: number) {
  await signIn(page);
  const items = SYMS.slice(0, watch).map((s) => ({ region: "IN", symbol: s, name: `${s} Ltd` }));
  await page.route((u) => u.pathname === "/research/watchlist", (r) => (r.request().method() === "GET" ? r.fulfill({ json: { items } }) : r.fallback()));
  await page.route((u) => u.pathname === "/research/quotes", (r) => {
    const asked = (new URL(r.request().url()).searchParams.get("symbols") ?? "").split(",").filter(Boolean);
    return r.fulfill({ json: Object.fromEntries(asked.map((s) => [s, { price: 100 + SYMS.indexOf(s) * 7.5, change_pct: (SYMS.indexOf(s) % 5) - 2, at: "2026-10-28T05:30:00Z" }])) });
  });
}

const shot = async (page: Page, name: string, sel?: string) => {
  if (!SHOTS) return;
  if (sel) await page.locator(sel).first().screenshot({ path: `${SHOTS}/${TAG}-${name}.png` }).catch(() => undefined);
  else await page.screenshot({ path: `${SHOTS}/${TAG}-${name}.png`, fullPage: false }).catch(() => undefined);
};

/** Invest home's watchlist, measured in its opened row. (Changed on purpose, Release 246, owner: the important cards are always open and the rest are tabs; what site87 asks of the card itself, every stock in it, no See all, no box in a box, its CSV in its menu, is checked as before.) */
const investWatch = (page: Page) => page.evaluate(() => {
  const row = document.querySelector('[data-testid="invest-watch-row"]')!, body = row.querySelector(".behind-body")!.getBoundingClientRect();
  const card = row.querySelector(".k-card")!, r = card.getBoundingClientRect(), wrap = card.querySelector<HTMLElement>(".k-scroll");
  return { left: r.left - body.left, right: body.right - r.right, width: r.width, both: (() => { const all = document.querySelector('[data-testid="behind"]')!.getBoundingClientRect(), beside = document.getElementById("coming")!.getBoundingClientRect(); return Math.abs(all.right - beside.right) + Math.abs(all.left - row.getBoundingClientRect().left); })(),
    rows: card.querySelectorAll('[data-testid="watch-box"]').length, over: !!wrap?.hasAttribute("data-over"), boxH: wrap?.clientHeight ?? 0, boxSh: wrap?.scrollHeight ?? 0,
    csvInBody: !!card.querySelector(".k-tbl-tools [data-csv]"), border: wrap ? getComputedStyle(wrap).borderTopWidth : "", seeAll: !!card.querySelector('[data-testid="watch-see-all"]') };
});

for (const width of [1280, 1440, 1700]) {
  for (const watch of [4, 12]) {
    test(`LEVEL: Invest home at ${width} with ${watch} stocks: the watchlist and what is coming fill the page's width, every stock in the card`, async ({ page }, info) => {
      test.skip(info.project.name !== "desktop", "a desktop width");
      await page.setViewportSize({ width, height: 900 });
      await watchWorld(page, watch);
      await page.goto("/invest?open=all");
      const row = page.getByTestId("invest-watch-row");
      await expect(row.locator(".k-card").first().getByTestId("watch-box")).toHaveCount(watch, { timeout: 30_000 });          // (30 Dec 2026, as approved: a box a company, a table row before)
      await expect(page.getByTestId("invest-events")).toBeVisible({ timeout: 30_000 });
      await page.waitForTimeout(600);                // the blocks are sized a frame after the rows draw
      const m = await investWatch(page);
      await shot(page, `invest-${width}-${watch}`, '[data-testid="invest-watch-row"]');
      expect(Math.abs(m.left - m.right), "the same room at both sides").toBeLessThanOrEqual(2);
      expect(m.both, "with what is coming beside it, the page's width is used").toBeLessThanOrEqual(2);
      expect(m.rows).toBe(watch);
      expect(m.csvInBody, "no Download CSV button in the card's body").toBe(false);
      expect(m.seeAll, "no See all: every stock is in the card").toBe(false);
      expect(m.border, "no box inside the card: the card is the frame").toBe("0px");
      if (m.over) expect(m.boxSh - m.boxH, "a scroll hides at least three rows").toBeGreaterThan(80);
      // (changed on purpose, Release 241: a table's CSV is on its own row, at the right; it was in the card's ⋯ menu)
      const dl = page.waitForEvent("download");
      await row.locator(".behind-bar").getByRole("button", { name: /CSV/ }).click();
      expect((await dl).suggestedFilename()).toMatch(/^stratlab-watchlist-/);
    });
  }
}

/** A block's scroll state: whether it scrolls inside itself, its height, the screen's, its rows hidden below, its header row in view. */
const blockOf = (page: Page, sel: string) => page.evaluate((sel) => {
  const el = document.querySelector<HTMLElement>(sel)!;
  const r = el.getBoundingClientRect(), top = r.top + el.clientTop;
  const rows = Array.from(el.querySelectorAll<HTMLElement>(":scope > table > tbody > tr, :scope li, :scope > div > ul > li")).filter((x) => x.getBoundingClientRect().height > 0);
  const hidden = rows.filter((x) => x.getBoundingClientRect().top >= r.bottom - 1).length;
  const th = el.querySelector("thead th");
  return { over: el.hasAttribute("data-over"), h: r.height, top, vh: innerHeight, rows: rows.length, hidden, sh: el.scrollHeight, ch: el.clientHeight,
    overscroll: getComputedStyle(el).overscrollBehaviorY, tab: el.tabIndex, headTop: th ? th.getBoundingClientRect().top - top : null,
    whole: rows.some((x) => Math.abs(x.getBoundingClientRect().bottom - (top + el.clientHeight)) <= 1.5) };
}, sel);

test("SCREEN: Mood's 16 sectors are drawn whole at 1440x900 and scroll inside their block, header sticky, at 1280x600", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "desktop sizes");
  await signIn(page);
  await page.route((u) => u.pathname === "/research/pulse/mood", async (r) => {
    const res = await r.fetch(), body = await res.json();
    const base = body.sectors?.rows?.[0] ?? { name: "Nifty Bank", change_pct: 0.5 };
    const rows = Array.from({ length: 16 }, (_, i) => ({ ...base, name: `Nifty Sector ${String(i + 1).padStart(2, "0")}`, change_pct: 2 - i * 0.25 }));
    await r.fulfill({ response: res, json: { ...body, sectors: { ...(body.sectors ?? {}), rows, up: 8, down: 8, unchanged: 0, of: 16, leader: rows[0].name, laggard: rows[15].name } } });
  });
  const sel = '[aria-label="Sector indices, best first, scrolls sideways"]';
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/research/pulse?open=sectors");          // (changed on purpose, Release 241, owner: the address picks the part read here)
  await expect(page.locator(sel).locator("tbody tr")).toHaveCount(16, { timeout: 30_000 });
  await page.waitForTimeout(500);
  const big = await blockOf(page, sel);
  await shot(page, "mood-1440x900", sel);
  expect(big.over, `16 rows fit a 900px screen: no scroll (block ${big.h}px)`).toBe(false);
  expect(big.hidden).toBe(0);
  await page.setViewportSize({ width: 1280, height: 600 });
  await page.waitForTimeout(600);
  const small = await blockOf(page, sel);
  await page.locator(sel).scrollIntoViewIfNeeded();
  await shot(page, "mood-1280x600");
  expect(small.over, "on a 600px screen the 16 rows scroll inside their block").toBe(true);
  expect(small.h, "the block is no taller than the screen").toBeLessThanOrEqual(600);
  expect(small.hidden, "a scroll hides three rows or more").toBeGreaterThanOrEqual(3);
  expect(small.whole, "it ends on a whole row").toBe(true);
  expect(small.overscroll).toBe("contain");
  expect(small.tab).toBe(0);
  await page.locator(sel).evaluate((el) => { el.scrollTop = 120; });
  await page.waitForTimeout(100);
  const scrolled = await blockOf(page, sel);
  expect(Math.abs(scrolled.headTop ?? 99), "the header row stays at the top of the block while it scrolls").toBeLessThanOrEqual(1);
});

test("SCREEN: Movers' table (the owner's reference): the block fits the screen, header sticky, rows scroll inside with the fade", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "desktop sizes");
  await signIn(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/invest/movers?open=lists");          // (updated on purpose, Release 241: the table is under the picture)
  const sel = '[data-testid="movers"] .k-tbl-wrap';
  await expect(page.locator(sel).locator("tbody tr").first()).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(500);
  const b = await blockOf(page, sel);
  await page.getByTestId("movers").scrollIntoViewIfNeeded();
  await shot(page, "movers-1440");
  expect(b.h).toBeLessThanOrEqual(900);
  if (b.over) { expect(b.hidden).toBeGreaterThanOrEqual(3); expect(b.whole).toBe(true); }
});

test("AUTO-LOAD: Filings is one block the screen's height, its rows scroll inside it, more load near its end with no button, header sticky", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "desktop sizes");
  await signIn(page);
  const TOTAL = 1406, SIZE = 25, asked: number[] = [];
  await page.route((u) => u.pathname === "/research/redflags", async (r) => {
    const res = await r.fetch(), body = await res.json();
    const pg = Number(new URL(r.request().url()).searchParams.get("page") ?? "1");
    asked.push(pg);
    const items = Array.from({ length: SIZE }, (_, i) => {
      const n = (pg - 1) * SIZE + i;
      return { id: `f-${n}`, at: `2026-10-${String(28 - (n % 27)).padStart(2, "0")}T10:00:00Z`, symbol: SYMS[n % SYMS.length], company: `${SYMS[n % SYMS.length]} Ltd`, severity: n % 3 ? "amber" : "red", label: "Pledge", subject: `Filing number ${n + 1}`, url: null, copies: 1 };
    });
    await r.fulfill({ response: res, json: { ...body, items, total: TOTAL, page: pg, pages: Math.ceil(TOTAL / SIZE), companies: 20 } });
  });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/research/filings?region=IN&view=all&open=filings");          // (web246: the list is a row under the picture)
  const sel = '[aria-label="Red-flag filings, newest first, scrolls sideways"]';
  await expect(page.locator(sel).locator("tbody tr")).toHaveCount(SIZE, { timeout: 30_000 });
  await page.waitForTimeout(500);
  const b = await blockOf(page, sel);
  await page.locator(sel).scrollIntoViewIfNeeded();
  await shot(page, "filings-1440");
  expect(b.over, "the rows scroll inside the block").toBe(true);
  expect(b.h, "the block is no taller than the screen").toBeLessThanOrEqual(900);
  expect(b.h, "and takes most of it").toBeGreaterThan(900 * 0.5);
  // no paging button anywhere on the page
  await expect(page.getByRole("button", { name: /^(Next|Previous|Show more|Load more|Next page)/ })).toHaveCount(0);
  await expect(page.locator(".k-pager")).toHaveCount(0);
  await expect(page.getByTestId("k-loaded")).toContainText(`Loaded 25 of ${TOTAL.toLocaleString("en-IN")}`);
  // scroll the block to its end: the next 25 load on their own
  await page.locator(sel).evaluate((el) => { el.scrollTop = el.scrollHeight; });
  await expect(page.locator(sel).locator("tbody tr")).toHaveCount(SIZE * 2, { timeout: 15_000 });
  await page.locator(sel).evaluate((el) => { el.scrollTop = el.scrollHeight; });
  await expect(page.locator(sel).locator("tbody tr")).toHaveCount(SIZE * 3, { timeout: 15_000 });
  expect(asked.slice(0, 3)).toEqual([1, 2, 3]);
  await expect(page.getByTestId("k-loaded")).toContainText(`Loaded 75 of ${TOTAL.toLocaleString("en-IN")}`);
  const after = await blockOf(page, sel);
  expect(Math.abs(after.headTop ?? 99), "the header row stays at the top of the block").toBeLessThanOrEqual(1);
  // one scroll for the content: the page around the block barely scrolls
  const pageScroll = await page.evaluate(() => document.documentElement.scrollHeight - innerHeight);
  const rowsH = await page.locator(sel).evaluate((el) => el.scrollHeight);
  expect(pageScroll, "the page itself scrolls little: about a screen (the filters above the block), never the rows' length").toBeLessThan(900 * 1.25);
  expect(pageScroll).toBeLessThan(rowsH / 2);
});

const PAGING = /^(show\s+(all|more|less|\d[\d,]*\s+more)\b|load\s+more\b|more ideas$|fewer\s+\w+$|all\s+\d[\d,]*\s+themes$|see\s+all\s+\d|next\s+page\b|previous\s+page\b|← previous$|next →$)/i;
for (const path of ["/library", "/research/themes?region=IN", "/research/results", "/research/filings?region=IN&view=all", "/calendar", "/invest", "/mine", "/research/screens", "/invest/etf-gaps", "/admin"]) {
  test(`NO SHOW-MORE: ${path} has no paging or show-more control`, async ({ page }, info) => {
    test.skip(info.project.name !== "desktop", "one size is enough for the words");
    await signIn(page);
    await page.goto(path);
    await page.waitForLoadState("networkidle").catch(() => undefined);
    await page.waitForTimeout(800);
    const bad = await page.evaluate((src) => {
      const re = new RegExp(src, "i");
      return Array.from(document.querySelectorAll("button, a, summary, [role=button]")).map((e) => (e.textContent ?? "").replace(/\s+/g, " ").trim())
        .filter((t) => t && t.length <= 60 && re.test(t));
    }, PAGING.source);
    expect(bad, `paging or show-more controls on ${path}`).toEqual([]);
    await expect(page.locator(".k-pager")).toHaveCount(0);
  });
}

// ---------- Themes ----------
const LIB = ["Specialty chemicals", "Metals and mining", "Cement", "Steel", "Defence", "Railways", "Banks", "Automobiles", "Auto components", "Pharmaceuticals",
  "Hospitals", "Insurance", "Capital markets", "Power", "Renewable energy", "Oil and gas", "Telecom", "IT services", "FMCG", "Retail", "Real estate", "Hotels",
  "Aviation", "Logistics", "Ports", "Shipbuilding", "Fertilisers", "Agrochemicals", "Textiles", "Paints", "Electronics manufacturing"];
async function themeWorld(page: Page) {
  await signIn(page);
  await page.route((u) => u.pathname === "/research/theme-library/suggest", (r) => {
    const u = new URL(r.request().url()), region = u.searchParams.get("region") ?? "IN", typed = (u.searchParams.get("q") ?? "").toLowerCase();
    const names = region === "US" ? ["Aerospace and defense", "AI data centers", "Semiconductors", "Banks"] : LIB;
    const items = names.filter((n) => !typed || n.toLowerCase().includes(typed)).map((n, i) => ({ name: n, q: n.toLowerCase(), region, at: "2026-11-08T10:00:00Z", day: `2026-11-${String(1 + (i % 20)).padStart(2, "0")}`, members: 20, searched: 50 - i }));
    return r.fulfill({ json: { items } });
  });
}

test("THEMES: compact chips, never the same theme twice, the updated day inside the chip, no box over the next chips", async ({ page }, info) => {
  await themeWorld(page);
  await page.goto("/research/themes?region=IN");
  const ready = page.getByTestId("theme-already");
  // (changed on purpose, the redesign of 30 Dec 2026: every ready theme is a box of its own; the chips are the short row a theme that is open keeps above it)
  const boxes = ready.getByTestId("theme-open");
  await expect(boxes).toHaveCount(LIB.length, { timeout: 30_000 });
  await page.waitForTimeout(400);
  await shot(page, `themes-${info.project.name}`);
  // every theme once, ideas included ("Specialty chemicals" was in "Ready to open" and again in "More ideas")
  const names = await page.locator("[data-testid=theme-open] .kb-cover, .theme-box .theme-chip").evaluateAll((els) => els.map((e) => e.textContent!.trim().toLowerCase()));
  expect(new Set(names).size, `duplicates in ${names.join(", ")}`).toBe(names.length);
  await expect(page.getByText("More ideas")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /^(Fewer themes|All \d+ themes)$/ })).toHaveCount(0);
  // the day inside each chip, no title tooltip that would open over the next row
  // (changed on purpose, site88, owner: no date on the chips at all)
  expect(await ready.locator("button[title]").count()).toBe(0);
  // (changed on purpose, site89, owner: no "updated" date in the chip's spoken name either)
  await expect(boxes.filter({ hasText: "updated" })).toHaveCount(0);
  // hovering a chip covers no other chip
  const chip = boxes.nth(3);
  await chip.hover();
  const covered = await page.evaluate(() => {
    const chips = Array.from(document.querySelectorAll<HTMLElement>("[data-testid=theme-open]"));
    const box = document.querySelector("[data-testid=theme-already]")!.getBoundingClientRect();
    return chips.filter((c) => { const r = c.getBoundingClientRect(); if (r.bottom < 0 || r.top > innerHeight || r.top < box.top || r.bottom > box.bottom) return false; const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!top && !c.contains(top); }).length;
  });
  expect(covered, "no hover box over another chip").toBe(0);
  // chips never overlap one another
  const overlap = await boxes.evaluateAll((els) => {
    const rs = els.map((e) => e.getBoundingClientRect());
    return rs.some((a, i) => rs.some((b, j) => j > i && a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1));
  });
  expect(overlap).toBe(false);
});

test("THEMES BUG: India's \"India defence\" open, then \"$ United States\": never mapped in the US; the chooser comes back, or the US's own Aerospace and defense", async ({ page }) => {
  await themeWorld(page);
  const usAsks: string[] = [];
  page.on("request", (rq) => {
    const u = new URL(rq.url());
    if (/\/research\/(sector|theme-dive)/.test(u.pathname) && u.searchParams.get("region") === "US") usAsks.push(u.searchParams.get("q") ?? "");
  });
  // this world's stand-in for the map calls every theme "India steel and mining"; a real map carries the theme's own name, and so does this one
  await page.route((u) => u.pathname === "/research/sector" && u.searchParams.get("q") === "India defence" && u.searchParams.get("region") !== "US", async (r) => {
    const got = await r.fetch(), body = await got.json(); await r.fulfill({ response: got, json: body.sector ? { ...body, sector: "India defence" } : body });
  });
  await page.goto("/research/themes?region=IN&q=India%20defence");
  // (changed on purpose, 30 Dec 2026, the Theme page as approved: an open theme's name is the page's title; the field is for another one)
  await expect(page.getByRole("heading", { level: 1, name: "India defence" })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("textbox", { name: "Theme" })).toHaveValue("");
  await page.getByRole("radio", { name: /United States/ }).or(page.getByRole("button", { name: /United States/ })).first().click();
  await page.waitForTimeout(1500);
  expect(usAsks.filter((q) => /india/i.test(q)), "no India theme asked for in the US").toEqual([]);
  const url = new URL(page.url());
  expect(url.searchParams.get("region")).toBe("US");
  expect(url.searchParams.get("q") ?? "", "the US's own theme or the chooser").toMatch(/^(|Aerospace and defense)$/);
  await expect(page.getByText("India defence", { exact: true })).toHaveCount(0);
  // the US's ideas, never India's
  await expect(page.locator(".theme-box")).not.toContainText(/India defence|Railways capex/);
  // the API refuses one too, for an old link
  const r = await page.request.get(`${API}/research/sector?q=India%20defence&region=US`, { headers: { Authorization: "Bearer pro-token" } });
  expect(r.status()).toBe(400);
});

// ---------- Search filings form ----------
// (changed on purpose, web246, the owner's pick 51: the words and Search on one line, the market by the title, and the filters in the row every page has)
test("FORM: Search inside filings is one line of words and Search, the filters in one row under it, no dashed chips, no e.g. in a box", async ({ page }, info) => {
  await signIn(page);
  await page.goto("/research/search");
  const form = page.locator("form.ds-form");
  await expect(form).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(500);
  await shot(page, `filings-form-${info.project.name}`, "form.ds-form");
  await expect(form.locator("button.ds-go")).toHaveText("Search");
  await expect(page.locator(".calm-actions").getByRole("radiogroup").or(page.locator(".calm-actions .k-seg")).first()).toBeVisible();
  const level = await form.evaluate((f) => { const box = (sel: string) => f.querySelector(sel)!.getBoundingClientRect(), a = box(".ds-words"), b = box(".ds-go"); return { top: a.top - b.top, bottom: a.bottom - b.bottom }; });
  expect(Math.abs(level.top), "Search is level with the words, on a phone too").toBeLessThanOrEqual(2);
  expect(Math.abs(level.bottom), "Search is level with the words, on a phone too").toBeLessThanOrEqual(2);
  const row = page.getByTestId("filter-bar");
  for (const name of ["Companies", "Kind", "Sector", "Filed", "Match"]) await expect(row.locator(".viz-pick-k", { hasText: new RegExp(`^${name}$`) })).toBeVisible();
  const main = page.locator("main").first();
  expect(await row.evaluate((f) => Array.from(f.querySelectorAll("*")).some((e) => getComputedStyle(e).borderTopStyle === "dashed"))).toBe(false);
  expect(await main.locator("input[placeholder^='e.g.']").count()).toBe(0);
});
