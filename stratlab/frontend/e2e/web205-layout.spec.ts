import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
// (changed on purpose, R211, the owner 24 Dec: the full analysis has its own view of the company page, so these open it there)

// web205 (owner, the live HDFCBANK page, dark, 1440: "the UI still doesn't look good"): on the engine's company and theme pages, in light and
// dark, desktop and phone:
// - every history table's period columns run oldest first;
// - small multiples span their whole row (one measure the block's width; two or more evenly, with no empty quarter on the right);
// - no two labels of a chart overlap (the bounding boxes of its svg text);
// - a grid that promises a shading is shaded (the price's assumptions: a heatmap, its axes named, the darker the higher).
// The bank page is the production HDFCBANK page's own data (e2e/fixtures/web205-hdfcbank.json: its capital, asset quality, quarters, margins
// and price-grid sections, as the web205 backend lays them out); the theme and the other company are the fake world's.
const THEME_URL = "/research/themes?region=IN&q=" + encodeURIComponent("India steel and mining") + "&open=all";      // (changed on purpose, 30 Dec 2026, the Theme page as approved: its sections stand in boxes: these measure every one)
const BANK = readFileSync(new URL("./fixtures/web205-hdfcbank.json", import.meta.url), "utf8");
const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });

async function open(page: Page, url: string, ready: string, scheme: "light" | "dark") {
  await page.emulateMedia({ colorScheme: scheme });
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.route(/\/research\/deep\/HDFCBANK\/web/, (r) => r.fulfill({ status: 200, contentType: "application/json", body: BANK }));
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(url);
  const welcome = page.getByRole("dialog", { name: "What brings you here?" });
  if (await welcome.waitFor({ timeout: 4000 }).then(() => true).catch(() => false)) { await welcome.getByRole("button", { name: /^All of it/ }).click(); await page.goto(url); }
  await expect(page.getByTestId(ready)).toBeVisible({ timeout: 90_000 });
  // (changed on purpose, F5/F6, Release 225: the page is drawn in pieces; these measure the whole of it)
  await expect(page.getByTestId("pieces-left")).toHaveCount(0, { timeout: 60_000 });
  await page.waitForTimeout(300);
}

type Found = { periods: { table: string; heads: string[] }[]; multis: { scene: string; row: number; panels: number[]; left: number; right: number; cols: number }[];
  overlaps: string[]; heat: { cells: number; shades: number; corner: string; axis: string }[] };

// (changed on purpose, 30 Dec 2026, the Full analysis as approved: the deck's sections stand in boxes: ?open=all draws every one)
async function measure(page: Page, months: string[]): Promise<Found> {
  return page.locator('[data-testid="company-web"], [data-testid="theme-v2"]').first().evaluate((root, MONTHS) => {
    const out: Found = { periods: [], multis: [], overlaps: [], heat: [] };
    const my = new RegExp(`^(${MONTHS.join("|")}) (19|20)\\d{2}$`);
    for (const t of root.querySelectorAll("table")) {
      const heads = [...t.querySelectorAll("thead th")].map((th) => (th.textContent || "").trim()).filter((h) => my.test(h));
      if (heads.length >= 2) out.periods.push({ table: t.getAttribute("aria-label") || t.closest(".te-block")?.querySelector(".te-block-title")?.textContent || "", heads });
    }
    for (const m of root.querySelectorAll(".wc-multi")) {
      const r = m.getBoundingClientRect();
      const panels = [...m.querySelectorAll(":scope > .wc-multi-one")].map((p) => p.getBoundingClientRect());
      out.multis.push({ scene: (m.closest("figure") as HTMLElement | null)?.dataset.scene ?? "", row: Math.round(r.width), panels: panels.map((p) => Math.round(p.width)),
        left: Math.round(Math.min(...panels.map((p) => p.left)) - r.left), right: Math.round(r.right - Math.max(...panels.map((p) => p.right))), cols: Number((m as HTMLElement).dataset.cols || 0) });
    }
    for (const f of root.querySelectorAll("figure.te-visual")) {
      const boxes = [...f.querySelectorAll("svg text")].filter((t) => (t.textContent || "").trim()).map((t) => ({ t: (t.textContent || "").trim(), r: t.getBoundingClientRect() }));
      for (let a = 0; a < boxes.length; a++) for (let b = a + 1; b < boxes.length; b++) {
        const A = boxes[a].r, B = boxes[b].r;
        if (A.left < B.right - 1 && B.left < A.right - 1 && A.top < B.bottom - 1 && B.top < A.bottom - 1) out.overlaps.push(`${(f as HTMLElement).dataset.scene}: "${boxes[a].t}" × "${boxes[b].t}"`);
      }
    }
    for (const g of root.querySelectorAll(".wc-heatgrid")) {
      const cells = [...g.querySelectorAll("td.wc-heatcell")];
      out.heat.push({ cells: cells.length, shades: new Set(cells.map((c) => getComputedStyle(c).backgroundColor)).size,
        corner: (g.querySelector(".wc-corner")?.textContent || "").trim(), axis: (g.querySelector(".wc-colaxis")?.textContent || "").trim() });
    }
    return out;
  }, months);
}

const key = (h: string) => { const [m, y] = h.split(" "); return Number(y) * 12 + MONTHS.indexOf(m); };

for (const [name, url, ready] of [["theme", THEME_URL, "theme-v2"], ["company", "/research/IN/TATASTEEL?view=analysis&open=all", "company-web"], ["bank", "/research/IN/HDFCBANK?view=analysis&open=all", "company-web"]] as const) {
  for (const scheme of ["light", "dark"] as const) {
    test(`the ${name} page's tables run oldest first, its multiples fill their row, no chart label overlaps another (${scheme})`, async ({ page }) => {
      test.setTimeout(150_000);
      await open(page, url, ready, scheme);
      const f = await measure(page, MONTHS);
      for (const t of f.periods) {
        const ks = t.heads.map(key);
        expect(ks, `${t.table}: ${t.heads.join(", ")} run oldest first, one column a period`).toEqual([...new Set(ks)].sort((a, b) => a - b));
      }
      expect(f.multis.length, "the page draws small multiples").toBeGreaterThan(0);
      for (const m of f.multis) {
        expect(m.left, `${m.scene}: panels start at the row's left`).toBeLessThanOrEqual(1);
        expect(m.right, `${m.scene}: panels reach the row's right (${m.panels.join(", ")} in ${m.row})`).toBeLessThanOrEqual(2);
        const first = m.panels.slice(0, m.cols);
        expect(Math.max(...first) - Math.min(...first), `${m.scene}: panels of a row are the same width`).toBeLessThanOrEqual(2);
      }
      expect(f.overlaps, "no chart label overlaps another").toEqual([]);
      if (name === "bank") {
        expect(f.heat.length, "the price grid is a heatmap").toBe(1);
        for (const h of f.heat) {
          expect(h.cells).toBeGreaterThanOrEqual(4);
          expect(h.shades, "its cells are shaded by their figures").toBeGreaterThanOrEqual(Math.min(h.cells, 4));
          expect(h.corner).toBe("Discount rate");
          expect(h.axis).toBe("Exit multiple");
        }
        // one measure over its periods takes the block's width, with the family median drawn as the note says
        const cet1 = page.getByTestId("te-section-lenders_capital").locator('figure.te-visual[data-native="small_multiples"]');
        const w = await cet1.evaluate((el) => [el.getBoundingClientRect().width, el.querySelector(".wc-plot svg")!.getBoundingClientRect().width]);
        expect(w[1], "the CET1 chart spans its block").toBeGreaterThan(w[0] * 0.95);
        await expect(cet1.locator(".wc-medline")).toHaveCount(1);
        await expect(cet1).toContainText("Family median");
      }
    });
  }
}

// rel219 (Apple's twelve quarters at 1280: the newest three past the table's edge): a table of periods fits its card and opens on the newest
test("a table of many quarters shows the ones that fit, the newest first, with Earlier and Later", async ({ page }, info) => {
  test.skip(info.project.name === "phone", "on a phone its rows are cards");
  test.setTimeout(180_000);                     // its analysis is built on the first visit
  await page.setViewportSize({ width: 1024, height: 900 });       // (even the eight quarters of a fresh store don't fit)
  // (30 Dec 2026: Apple's figures are stored by the first visit to its analysis in a fresh world; run alone, the page said "not stored yet", which it doesn't ask again about)
  await page.goto("/research/US/AAPL?view=analysis&open=all");
  await expect.poll(async () => { const r = await page.request.get(`${process.env.E2E_API ?? "http://127.0.0.1:8765"}/research/deep/AAPL/web?region=US`, { headers: { Authorization: `Bearer ${session.access_token}` } }); return !!(await r.json()).docspec_web; }, { timeout: 120_000, intervals: [2000] }).toBe(true);
  await open(page, "/research/US/AAPL?view=analysis&open=all", "company-web", "light");
  const bar = page.getByTestId("te-window").first(), table = bar.locator("xpath=following-sibling::*[1]").getByRole("table");
  await expect(bar.getByRole("button", { name: "Later →" })).toBeDisabled();
  const heads = () => table.locator("thead th").allInnerTexts();
  const newest = await heads();
  expect(await table.evaluate((t) => { const w = t.closest(".k-tbl-wrap")!; return w.scrollWidth - w.clientWidth; }), "no column past the edge").toBeLessThanOrEqual(1);
  await bar.getByRole("button", { name: "← Earlier" }).click();
  expect((await heads()).slice(1).some((h) => !newest.includes(h)), "earlier quarters").toBe(true);
  await bar.getByRole("button", { name: "Later →" }).click();
  expect(await heads()).toEqual(newest);
});

test("a table of quarters is measured again when its card gets narrower or its letters wider (a font that arrives late)", async ({ page }, info) => {
  test.skip(info.project.name === "phone", "on a phone its rows are cards");
  test.setTimeout(180_000);
  await page.setViewportSize({ width: 1024, height: 900 });
  // small letters first: every quarter fits, so there is nothing to page through
  await page.addInitScript(() => document.addEventListener("DOMContentLoaded", () => {
    const s = document.createElement("style"); s.id = "narrow"; s.textContent = ".k-tbl-wrap :is(th, td, th *, td *) { font-size: 3px !important; padding: 0 !important; min-width: 0 !important } .k-tbl-wrap th button { display: none !important }";
    document.head.append(s);
  }));
  await open(page, "/research/US/AAPL?view=analysis&open=all", "company-web", "light");
  const bar = page.getByTestId("te-window"), table = page.locator(".k-tbl-wrap", { has: page.getByRole("table", { name: "Every quarter stored" }) });
  await expect(table).toBeAttached();
  await expect(bar).toHaveCount(0);
  await page.evaluate(() => document.getElementById("narrow")!.remove());
  await expect(bar.first()).toBeVisible();
  const past = () => table.evaluate((w) => w.scrollWidth - w.clientWidth);
  await expect.poll(past, "no column past the edge").toBeLessThanOrEqual(1);
  await page.setViewportSize({ width: 900, height: 900 });
  await expect.poll(past, "nor in a narrower window").toBeLessThanOrEqual(1);
});
