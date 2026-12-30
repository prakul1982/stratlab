import { expect, test, type Page } from "@playwright/test";
// (changed on purpose, R211, the owner 24 Dec: the full analysis has its own view of the company page, so these open it there)

// web203 (owner, 21 Dec: "white screenshots everywhere", "not work in dark mode", "make it a proper visual, not a photo", "proper sizing"):
// on the engine's theme page and company page, in light and dark, desktop and phone, every visual is a web chart drawn from its block's
// data (data-native), never the scene's picture or an image; chart text is 11 to 13 px; each chart's plot is a sensible height (no sliver,
// no block taller than a screen's share); no chart sits on a white panel in dark mode; no findings card leaves an empty band under its words.
const THEME_URL = "/research/themes?region=IN&q=" + encodeURIComponent("India steel and mining") + "&open=all";      // (changed on purpose, 30 Dec 2026, the Theme page as approved: its sections stand in boxes: these measure every one)
const COMPANY_URL = "/research/IN/TATASTEEL?view=analysis&open=all";      // (changed on purpose, 30 Dec 2026, the Full analysis as approved: its sections stand in boxes; these measure every one)
const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };

test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });

async function open(page: Page, url: string, ready: string, scheme: "light" | "dark") {
  await page.emulateMedia({ colorScheme: scheme });
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(url);
  const welcome = page.getByRole("dialog", { name: "What brings you here?" });
  if (await welcome.waitFor({ timeout: 4000 }).then(() => true).catch(() => false)) { await welcome.getByRole("button", { name: /^All of it/ }).click(); await page.goto(url); }
  await expect(page.getByTestId(ready)).toBeVisible({ timeout: 90_000 });
  // (changed on purpose, F5/F6, Release 225: the page is drawn in pieces; these measure the whole of it)
  await expect(page.getByTestId("pieces-left")).toHaveCount(0, { timeout: 60_000 });
}

type Fig = { scene: string; native: string; fallback: boolean; imgs: number; texts: number[]; plots: number[]; bg: string; band: number };

async function measure(page: Page): Promise<Fig[]> {
  return page.locator("figure.te-visual").evaluateAll((els) => els.map((el) => {
    const texts: number[] = [];
    for (const svg of el.querySelectorAll("svg")) {
      const r = svg.getBoundingClientRect(), vb = svg.viewBox.baseVal;
      const k = vb && vb.width ? r.width / vb.width : 1;
      for (const t of svg.querySelectorAll("text")) if (t.textContent?.trim()) texts.push(Math.round(parseFloat(getComputedStyle(t).fontSize) * k * 10) / 10);
    }
    const plots = [...el.querySelectorAll(".wc-plot")].map((p) => Math.round(p.getBoundingClientRect().height));
    // the empty band under a list of cards: the list's height less its tallest column of cards
    const cards = el.querySelector(".wc-cards");
    let band = 0;
    if (cards) {
      const b = cards.getBoundingClientRect();
      const bottom = Math.max(...[...cards.children].map((c) => c.getBoundingClientRect().bottom));
      band = Math.round(b.bottom - bottom);
    }
    const art = el.querySelector(".te-visual-art, .wc");
    return { scene: (el as HTMLElement).dataset.scene ?? "", native: (el as HTMLElement).dataset.native ?? "", fallback: (el as HTMLElement).dataset.fallback != null,
      imgs: el.querySelectorAll("img, canvas, image").length, texts, plots, bg: art ? getComputedStyle(art).backgroundColor : "", band };
  }));
}

for (const [name, url, ready] of [["theme", THEME_URL, "theme-v2"], ["company", COMPANY_URL, "company-web"]] as const) {
  for (const scheme of ["light", "dark"] as const) {
    test(`the ${name} page's visuals are web charts, sized for the page, in ${scheme}`, async ({ page }) => {
      test.setTimeout(150_000);
      await open(page, url, ready, scheme);
      const figs = await measure(page);
      expect(figs.length, "the page has visuals").toBeGreaterThan(8);
      for (const f of figs) {
        expect(f.fallback, `${f.scene} is drawn as a web chart, not the scene's picture`).toBe(false);
        expect(f.native, `${f.scene} names its chart kind`).not.toBe("");
        expect(f.imgs, `${f.scene} has no image`).toBe(0);
        for (const px of f.texts) expect(px, `${f.scene}: chart text ${px}px`).toBeGreaterThanOrEqual(11);
        for (const px of f.texts) expect(px, `${f.scene}: chart text ${px}px`).toBeLessThanOrEqual(13);
        // (30 Dec 2026: small panels are small beside each other; one alone is drawn as large as any chart, WebCharts.tsx Multiples `one`. A company opened before
        // its closes were ever read has the results-day moves alone, in place of the price line it has from then on)
        for (const h of f.plots) {
          expect(h, `${f.scene}: plot height ${h}px`).toBeGreaterThanOrEqual(20);
          expect(h, `${f.scene}: plot height ${h}px`).toBeLessThanOrEqual(f.native === "small_multiples" && f.plots.length > 1 ? 180 : 340);
        }
        expect(f.bg, `${f.scene} sits on the card, no panel of its own`).not.toMatch(/rgb\(255, 255, 255\)/);
        expect(f.band, `${f.scene}: no empty band under its cards`).toBeLessThanOrEqual(2);
      }
      // the kinds the page draws are charts of their own kind (a scatter, columns, a line ...), not one picture
      const kinds = new Set(figs.map((f) => f.native));
      expect(kinds.size).toBeGreaterThan(6);
    });
  }
}

// rel218 (the live Paper theme, 24 Dec: an arrow's words ran over the box beside it): in every visual, at every width, no words are drawn past
// the box they are in, nor over other words. Pictures (svg) have their own rules; a box that scrolls sideways may hold more than it shows.
async function spilled(page: Page): Promise<string[]> {
  return page.locator("figure.te-visual").evaluateAll((els) => els.flatMap((el) => {
    const out: string[] = [], lines: { l: number; r: number; t: number; b: number; own: Element; words: string }[] = [];
    const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      const own = n.parentElement!, words = (n.textContent ?? "").trim();
      if (!words || own.closest("svg, .sr-only, [hidden], details:not([open]) > :not(summary)") || !own.checkVisibility()) continue;
      let box: Element = own;
      while (getComputedStyle(box).display === "inline") box = box.parentElement!;
      let scrolls = false;
      for (let p: Element | null = box; p && p !== el.parentElement; p = p.parentElement) if (/auto|scroll|hidden/.test(getComputedStyle(p).overflowX)) scrolls = true;
      const b = box.getBoundingClientRect(), range = document.createRange();
      range.selectNodeContents(n);
      for (const r of range.getClientRects()) {
        if (r.width < 2) continue;
        if (!scrolls && (r.right > b.right + 2 || r.left < b.left - 2)) out.push(`${(el as HTMLElement).dataset.native}: "${words.slice(0, 60)}" runs ${Math.round(Math.max(r.right - b.right, b.left - r.left))}px past its box`);
        if (!scrolls) lines.push({ l: r.left, r: r.right, t: r.top, b: r.bottom, own, words });
      }
    }
    lines.forEach((a, i) => lines.slice(i + 1).forEach((c) => {
      if (a.own !== c.own && Math.min(a.r, c.r) - Math.max(a.l, c.l) > 3 && Math.min(a.b, c.b) - Math.max(a.t, c.t) > 0.4 * Math.min(a.b - a.t, c.b - c.t))
        out.push(`${(el as HTMLElement).dataset.native}: "${a.words.slice(0, 40)}" is drawn over "${c.words.slice(0, 40)}"`);
    }));
    return out;
  }));
}

for (const [name, url, ready] of [["theme", THEME_URL, "theme-v2"], ["company", COMPANY_URL, "company-web"]] as const) {
  test(`no words on the ${name} page's visuals run past their box or over other words, at any width`, async ({ page }) => {
    test.setTimeout(180_000);
    await page.setViewportSize({ width: 1280, height: 900 });
    await open(page, url, ready, "light");
    if (name === "theme") await expect(page.locator('figure.te-visual[data-native="money_flow"]')).toHaveCount(1);
    for (const width of [1280, 1024, 900, 768, 390]) {
      await page.setViewportSize({ width, height: 900 });
      await page.waitForTimeout(400);
      expect(await spilled(page), `at ${width}px`).toEqual([]);
      // four tiles stand four or two by two, five five or three and two: none alone on the last line of a tablet or a desktop
      const rows = await page.locator('.te-tiles[data-n="4"], .te-tiles[data-n="5"]').evaluateAll((els) => els.map((e) => {
        const tops = [...e.children].map((c) => Math.round(c.getBoundingClientRect().top));
        return tops.filter((y) => y === Math.max(...tops)).length;
      }));
      if (width > 640) for (const last of rows) expect(last, `tiles on the last line at ${width}px`).toBeGreaterThan(1);
    }
  });
}
