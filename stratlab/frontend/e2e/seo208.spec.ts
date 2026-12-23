import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { serious } from "./a11y-kit";
import { open as openApp, sane } from "./pages-kit";

// seo208: the public IPO pages, an Indian company's sub-pages and India's market data pages, as the API draws them (no app script) against
// the fake world (its IPO lists, corporate actions, surveillance lists, cash flows, India VIX and breadth run are stored there). Each opens
// without signing in, at a phone's 390 px and at 1440 px, light and dark: no sideways scroll, no text under 12 px, 44 px taps on a phone,
// readable contrast, axe finds nothing serious; a table sorts from its headings; the company page links its sub-pages; and the app's IPO
// page offers the issue's public page to share. E2E_SHOTS=<dir> keeps a picture of each page.
const SHOTS = process.env.E2E_SHOTS;
const ADVICE = /\b(buy|sell|hold|accumulate|avoid|should|cheap|expensive|bullish|bearish|undervalued|overvalued)\b/i;
const PROVIDERS = /kite|zerodha|yahoo|screener\.in|finnhub/i;
const MARKET = ["/market/in", "/market/in/fo-ban-list", "/market/in/fii-dii", "/market/in/india-vix", "/market/in/52-week-high",
  "/market/in/results-calendar", "/market/in/ex-dividend", "/market/in/bulk-block-deals"];
const IPO = ["/ipo/in", "/ipo/in/bonfiglioli-transmissions", "/ipo/in/tonbo-imaging", "/ipo/in/listed"];

async function load(page: Page, path: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/status of 404/.test(m.text())) errors.push(m.text()); });
  const r = await page.goto(path, { waitUntil: "networkidle" });
  return { status: r?.status() ?? 0, errors };
}

/** The drawn page measured: sideways scroll, text under 12 px, tap targets under 44 px, and text under 4.5:1 against what it sits on. */
async function measure(page: Page) {
  return page.evaluate(() => {
    const lum = (c: number[]) => { const f = (v: number) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
    const parse = (s: string) => { const m = s.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,/]+/).map(Number); return { rgb: p.slice(0, 3), a: p.length > 3 ? p[3] : 1 }; };
    const under = (el: Element) => { for (let e: Element | null = el; e; e = e.parentElement) { const b = parse(getComputedStyle(e).backgroundColor); if (b && b.a > 0.9) return b.rgb; } return [255, 255, 255]; };
    const shown = (el: Element) => { const r = el.getBoundingClientRect(), s = getComputedStyle(el); return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none"; };
    const small: string[] = [], tiny: string[] = [], low: string[] = [];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      const el = n.parentElement!;
      if (!n.textContent!.trim() || !shown(el) || el.closest("script,style,noscript,[hidden],.skip,caption")) continue;
      const s = getComputedStyle(el), px = parseFloat(s.fontSize);
      if (px < 12) small.push(`${el.tagName} ${px}px "${n.textContent!.trim().slice(0, 30)}"`);
      const fg = parse(s.color), bg = under(el);
      if (fg) {
        const a = lum(fg.rgb) + 0.05, b = lum(bg) + 0.05, ratio = Math.max(a, b) / Math.min(a, b);
        if (ratio < 4.5) low.push(`${ratio.toFixed(2)} ${el.tagName} "${n.textContent!.trim().slice(0, 30)}"`);
      }
    }
    for (const el of Array.from(document.querySelectorAll("button, summary, .btn, .nav a, footer a, .links a, ul.dir a"))) {
      if (!shown(el) || el.closest("[hidden]")) continue;
      const r = el.getBoundingClientRect();
      if (r.height < 43.5) tiny.push(`${el.tagName} ${Math.round(r.height)}px "${(el.textContent || "").trim().slice(0, 25)}"`);
    }
    return { sideways: document.documentElement.scrollWidth - document.documentElement.clientWidth, small, tiny, low };
  });
}

/** The company sub-pages the fake world's RELIANCE has, as its own page links them. */
async function subPages(page: Page): Promise<string[]> {
  await page.goto("/stocks/in/RELIANCE");
  const nav = page.locator("nav[data-subpages]");
  await expect(nav).toBeVisible();
  return (await nav.locator("a").evaluateAll((as) => as.map((a) => a.getAttribute("href") || ""))).filter((h) => h.split("/").length === 5);
}

test("the IPO pages read without signing in: each stage, an issue's terms and bids, how one listed, and no grey market figure", async ({ page }) => {
  test.setTimeout(240_000);          // several server pages read in turn: generous on a busy machine
  let r = await load(page, "/ipo/in");
  expect(r.status).toBe(200);
  await expect(page.getByRole("heading", { level: 1, name: "IPOs in India" })).toBeVisible();
  for (const h of ["Open for bidding now", "Upcoming", "Closed, awaiting listing", "Listed recently"]) await expect(page.getByRole("heading", { level: 2, name: h })).toBeVisible();
  await expect(page.getByText(/No grey market premium is shown/).first()).toBeVisible();
  await page.getByRole("link", { name: "Bonfiglioli Transmissions", exact: true }).first().click();
  await expect(page).toHaveURL(/\/ipo\/in\/bonfiglioli-transmissions$/);
  await expect(page.getByRole("heading", { level: 1, name: "Bonfiglioli Transmissions IPO" })).toBeVisible();
  await expect(page.locator("dl.kf")).toContainText("₹558 to ₹586 a share");
  await expect(page.getByRole("heading", { level: 2, name: /Subscription/ })).toBeVisible();
  await expect(page.getByRole("link", { name: "Sign in for the summary and alerts" })).toHaveAttribute("rel", /nofollow/);
  const text = await page.locator("main").innerText();
  expect(text).not.toMatch(ADVICE);
  expect(text).not.toMatch(PROVIDERS);
  r = await load(page, "/ipo/in/tonbo-imaging");
  await expect(page.getByRole("heading", { level: 2, name: "How it has traded since listing" })).toBeVisible();
  await expect(page.locator("main")).toContainText("▲ 65.71%");
  expect(r.errors).toEqual([]);
});

test("a table sorts from its headings, both ways, with the page's own small script", async ({ page }, info) => {
  // a phone shows each row as a card of label and value (the theme pages' stacked tables): there are no headings to sort from there
  test.skip(info.project.name === "phone", "the stacked rows have no headings on a phone");
  await load(page, "/ipo/in/listed");
  const table = page.locator("[data-sortable] table").first();
  const firstCell = () => table.locator("tbody tr").first().locator("td").nth(3).innerText();
  const heading = table.getByRole("button", { name: "Issue price" });
  await heading.click();
  await expect(table.locator("th").nth(3)).toHaveAttribute("aria-sort", "ascending");
  const low = await firstCell();
  await heading.click();
  await expect(table.locator("th").nth(3)).toHaveAttribute("aria-sort", "descending");
  const high = await firstCell();
  const num = (s: string) => Number(s.replace(/[₹,]/g, ""));
  expect(num(high)).toBeGreaterThanOrEqual(num(low));
  // the scripts the page runs: the site's sorting and pageview beacon only, no app bundle
  const scripts = await page.locator("script[src]").evaluateAll((s) => s.map((x) => x.getAttribute("src")));
  expect(scripts.every((s) => /^\/stocks\/(sort|pv)\.js/.test(s || ""))).toBe(true);
});

test("a company's page links its sub-pages, and each answers its own question with a table and the way back", async ({ page }) => {
  test.setTimeout(240_000);          // several server pages read in turn: generous on a busy machine
  const subs = await subPages(page);
  expect(subs.length).toBeGreaterThanOrEqual(2);
  for (const href of subs) {
    const r = await load(page, href);
    expect(r.status, href).toBe(200);
    await expect(page.locator("h1")).toContainText("Reliance Industries");
    await expect(page.locator("nav[data-subpages] a[aria-current=page]")).toHaveAttribute("href", href);
    await expect(page.locator("table").first()).toBeVisible();
    await expect(page.locator("[data-source]")).toContainText("Facts, not advice.");
    await expect(page.getByRole("link", { name: /Reliance Industries Ltd share price, financials and filings/ })).toBeVisible();
    const text = await page.locator("main").innerText();
    expect(text, href).not.toMatch(ADVICE);
    expect(r.errors, href).toEqual([]);
  }
  const missing = await page.goto("/stocks/in/RELIANCE/no-such-part");
  expect(missing?.status()).toBe(404);
});

test("the market data pages read without signing in, each with its date and a link to the others", async ({ page }) => {
  test.setTimeout(240_000);          // several server pages read in turn: generous on a busy machine
  for (const path of MARKET) {
    const r = await load(page, path);
    expect(r.status, path).toBe(200);
    await expect(page.locator("h1")).toBeVisible();
    if (path !== "/market/in") {
      // its date, or (nothing stored yet in this world) a page kept out of search results
      const robots = await page.locator('meta[name="robots"]').getAttribute("content");
      if (robots === "index,follow") await expect(page.locator("[data-as-of]")).toContainText(/As of \d+ \w{3} \d{4}/);
      else expect(robots, path).toBe("noindex,follow");
      await expect(page.getByRole("navigation", { name: "More market data" })).toBeVisible();
    }
    const text = await page.locator("main").innerText();
    expect(text, path).not.toMatch(ADVICE);
    expect(text, path).not.toMatch(PROVIDERS);
    expect(r.errors, path).toEqual([]);
  }
  await page.goto("/market/in");
  await page.getByRole("link", { name: "India VIX", exact: true }).first().click();
  await expect(page).toHaveURL(/\/market\/in\/india-vix$/);
  await expect(page.getByRole("heading", { level: 1, name: "India VIX today" })).toBeVisible();
});

test("the app's IPO page offers the issue's public page to share", async ({ page }) => {
  const errors = await openApp(page, "/invest/ipos/in-bonfig", "Bonfiglioli");
  const link = page.getByTestId("ipo-public-page").getByRole("link", { name: "its public page" });
  await expect(link).toHaveAttribute("href", "/ipo/in/bonfiglioli-transmissions");
  await sane(page, errors);
});

for (const scheme of ["light", "dark"] as const) {
  test(`every new page on a phone and a desktop (${scheme}): no sideways scroll, no small text, 44 px taps, contrast, axe`, async ({ browser }, info) => {
    test.skip(info.project.name !== "desktop", "makes its own 390 px and 1440 px windows");
    test.setTimeout(900_000);
    const found: string[] = [];
    for (const [w, h, phone] of [[390, 844, true], [1440, 900, false]] as const) {
      const ctx = await browser.newContext({ viewport: { width: w, height: h }, hasTouch: phone, isMobile: phone, colorScheme: scheme });
      const page = await ctx.newPage();
      const pages = [...IPO, ...(await subPages(page)), ...MARKET];
      for (const path of pages) {
        const r = await load(page, path);
        const m = await measure(page);
        if (r.status !== 200) found.push(`${path}: ${r.status}`);
        if (m.sideways > 0) found.push(`${path} ${w}: scrolls sideways by ${m.sideways}px`);
        for (const x of m.small) found.push(`${path} ${w}: text under 12px: ${x}`);
        if (phone) for (const x of m.tiny) found.push(`${path} ${w}: tap target under 44px: ${x}`);
        for (const x of m.low) found.push(`${path} ${w}: contrast under 4.5: ${x}`);
        for (const x of r.errors) found.push(`${path} ${w}: browser error: ${x}`);
        const ax = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
        found.push(...serious(ax, `${path} [${scheme} ${w}]`));
        if (SHOTS) await page.screenshot({ path: `${SHOTS}/${path.replace(/\//g, "_").replace(/^_/, "")}-${w}-${scheme}.png`, fullPage: true });
      }
      await ctx.close();
    }
    expect(found, found.join("\n")).toEqual([]);
  });
}

