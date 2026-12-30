import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

// site85 (Release 85) on the fake world. Every start-up check holds the app's code back on purpose (2.5 s), so the page's own HTML frame is
// on screen long enough to be measured on any machine: the frame must be right, not merely short.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
// S85_SHOTS=<folder>: also save the frames (the lane's before/after; never in CI)
const SHOTS = process.env.S85_SHOTS;

async function signedIn(page: Page, token: string, theme?: "light" | "dark") {
  const known: Record<string, [string, string]> = { "free-token": ["u-free", "free@example.com"], "pro-token": ["u-pro", "u-pro@example.com"] };
  const [id, email] = known[token] ?? [`u-${token}`, `${token.replace("-", "")}@example.com`];
  const user = { id, aud: "authenticated", email, role: "authenticated", app_metadata: {}, user_metadata: {} };
  await page.addInitScript(([t, u, th]) => {
    try {
      localStorage.setItem("sb-demo-auth-token", JSON.stringify({ access_token: t, token_type: "bearer", expires_in: 3600, expires_at: 4102444800, refresh_token: "r", user: u }));
      localStorage.setItem("stratlab.tour.v1", "1");
      localStorage.setItem("stratlab.consent.v1", "no");
      if (th) localStorage.setItem("stratlab-theme", th);
    } catch { /* none */ }
  }, [token, user, theme ?? ""] as const);
  await page.route(`${API}/me`, async (r) => { const res = await r.fetch(); await r.fulfill({ response: res, json: { ...(await res.json()), established: true } }); });
}

/** An address as production serves it: the build's own page (dist/<path>/index.html), which vite preview serves only with the slash. */
async function servedAsLive(page: Page, p: string) {
  await page.route((u) => u.pathname === p, (r) => r.request().resourceType() === "document"
    ? r.fulfill({ status: 200, contentType: "text/html", body: readFileSync(new URL(`../dist${p}/index.html`, import.meta.url), "utf8") })
    : r.fallback());
}

/** What the page shows now, for the start-up frame's checks. */
const frame = (page: Page) => page.evaluate(() => {
  const seen = (el: Element | null) => { if (!el) return false; const r = el.getBoundingClientRect(); const s = getComputedStyle(el); return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none" && Number(s.opacity) > 0; };
  const signIn = [...document.querySelectorAll("a, button")].filter((b) => /^\s*Sign in\s*$/.test((b as HTMLElement).innerText || b.textContent || "") && seen(b)).length;
  const landingH1 = [...document.querySelectorAll("h1")].filter((h) => /skill or luck/i.test(h.textContent || "")).length;
  const publicHead = document.querySelectorAll("[data-boot-head], .lp-nav, .boot-head").length;
  const shell = document.querySelector(".boot-shell");
  const appShell = document.querySelector(".shell:not(.boot-shell)");
  const load = shell?.querySelector(".k-loading") as HTMLElement | null;
  const col = shell?.querySelector("main") as HTMLElement | null;
  let off = null as number | null, font = "", text = "";
  if (load && col && seen(load)) {
    // the words' own box (a range), against the page column's centre
    const range = document.createRange(); range.selectNodeContents(load);
    const r = range.getBoundingClientRect(), c = col.getBoundingClientRect();
    off = Math.round(Math.abs((r.left + r.right) / 2 - (c.left + c.right) / 2));
    font = getComputedStyle(load).fontFamily; text = load.innerText.trim();
  }
  const side = shell?.querySelector(".sidebar"), top = shell?.querySelector(".topbar");
  return { signIn, landingH1, publicHead, shell: seen(shell), appShell: !!appShell, off, font, text, sidebar: seen(side ?? null), topbar: seen(top ?? null),
    // the logo, its mark's gradients its own (a fill naming another copy's, in a hidden top bar, is drawn empty)
    logo: !!shell?.querySelector(".logo") && [...(shell?.querySelectorAll('[fill^="url(#"]') ?? [])].every((el) => {
      const id = (el.getAttribute("fill") || "").slice(5, -1);
      const def = document.getElementById(id);
      return !!def && def.closest("svg") === el.closest("svg");
    }), paper: getComputedStyle(document.body).backgroundColor, h1s: document.querySelectorAll("h1").length };
});

// LIVE21B-001 (High): a signed-in full load showed the PUBLIC header ("Library … Contact" and a "Sign in" button) and "Opening StratLab…" in an
// unstyled serif against the page's left edge for ~2.9 s, with the landing's heading "Is your trading idea skill or luck?" in the DOM. Now the
// first frame is the app's own: the menu's panel (the top bar on a phone) with the logo, "Opening StratLab…" centred in the page column, in the
// app's own type and the reader's theme, and no landing header, button or heading at any moment.
for (const theme of ["dark", "light"] as const) {
  test(`a signed-in full load never shows the public header or the landing (${theme})`, async ({ page }, info) => {
    const phone = info.project.name === "phone";
    await page.emulateMedia({ colorScheme: theme === "dark" ? "dark" : "light" });
    await signedIn(page, "pro-token", theme);
    // the app's code held back: the page's own HTML frame is what shows meanwhile
    await page.route(/\/assets\/index-[^/]+\.js$/, async (r) => { await new Promise((ok) => setTimeout(ok, 2500)); await r.fallback(); });
    const t0 = Date.now();
    await page.goto("/mine", { waitUntil: "commit" });
    const frames: Awaited<ReturnType<typeof frame>>[] = [];
    for (const at of [200, 600, 1200, 2000]) {
      await page.waitForTimeout(Math.max(0, at - (Date.now() - t0)));
      const f = await frame(page).catch(() => null);
      if (SHOTS) await page.screenshot({ path: `${SHOTS}/${info.project.name}-${theme}-${at}.png` }).catch(() => undefined);
      if (f) frames.push(f);
    }
    expect(frames.length).toBeGreaterThan(2);
    for (const [i, f] of frames.entries()) {
      const at = `frame ${i}`;
      expect(f.signIn, `${at}: no "Sign in" button`).toBe(0);
      expect(f.publicHead, `${at}: no public header`).toBe(0);
      expect(f.landingH1, `${at}: no landing heading in the DOM`).toBe(0);
      if (f.appShell) continue;              // the app has drawn its own Shell
      expect(f.shell, `${at}: the app's frame`).toBe(true);
      expect(f.logo, `${at}: the logo`).toBe(true);
      expect(phone ? f.topbar : f.sidebar, `${at}: ${phone ? "the top bar" : "the menu's panel"}`).toBe(true);
      expect(f.text, `${at}: its words`).toBe("Opening StratLab…");
      expect(f.off ?? 99, `${at}: centred in the page column`).toBeLessThanOrEqual(2);
      expect(f.font, `${at}: the app's type, not a stand-in serif`).toMatch(/IBM Plex Sans/);
      expect(f.font).not.toMatch(/Georgia|(^|,\s*)serif$/);
      expect(f.paper, `${at}: the ${theme} paper`).toBe(theme === "dark" ? "rgb(20, 19, 17)" : "rgb(245, 241, 232)");
      expect(f.h1s, `${at}: one heading`).toBe(1);
    }
    // the HTML frame was really seen (the hold works), and the page then opens as usual
    expect(frames.some((f) => f.shell), "the HTML frame was measured").toBe(true);
    await expect(page.locator("main h1").first()).toBeVisible({ timeout: 30_000 });
    await expect(page.getByRole("link", { name: /^Sign in$/ })).toHaveCount(0);
  });
}

// the Plans page's own HTML (dist/plans/index.html: the landing's header with its "Sign in" button and the plan cards) and the sign-in page's
test("a signed-in load of /plans or /login starts in the app's frame too", async ({ page }) => {
  await signedIn(page, "pro-token", "dark");
  await page.route(/\/assets\/index-[^/]+\.js$/, async (r) => { await new Promise((ok) => setTimeout(ok, 2500)); await r.fallback(); });
  for (const p of ["/plans", "/login"]) {
    await servedAsLive(page, p);
    await page.goto(p, { waitUntil: "commit" });
    await page.waitForTimeout(700);
    const f = await frame(page);
    expect(f.signIn, `${p}: no "Sign in" button`).toBe(0);
    expect(f.publicHead, `${p}: no public header`).toBe(0);
    expect(f.shell || f.appShell, `${p}: the app's frame`).toBe(true);
    await expect(page.locator("main h1").first()).toBeVisible({ timeout: 30_000 });
  }
});

// a visitor (nothing saved) keeps the landing's frame, and a signed-in reader's policy page keeps its own words
test("a visitor's load and a policy page are unchanged", async ({ page }) => {
  await page.route(/\/assets\/index-[^/]+\.js$/, async (r) => { await new Promise((ok) => setTimeout(ok, 1500)); await r.fallback(); });
  await page.goto("/", { waitUntil: "commit" });
  await page.waitForTimeout(500);
  expect(await page.locator("[data-boot-head]").count()).toBe(1);
  expect(await page.locator(".boot-shell").count()).toBe(0);
  await signedIn(page, "pro-token");
  await servedAsLive(page, "/terms");
  await page.goto("/terms", { waitUntil: "commit" });
  await page.waitForTimeout(500);
  expect(await page.locator(".boot-shell").count()).toBe(0);
});

// LIVE21A-003 (High): on Safari, clicking "Themes" 4.4-6.2 s after the landing opened reloaded the landing instead (5 of 5), each time with a
// failed load of the pwa chunk: WebKit stops the page's loads as a navigation starts and reports each as failed, and the start-up script took
// that for a broken download and reloaded the page over the reader's click. In WebKit itself (this machine's build; skipped where none runs).
test("Safari: a link followed while a late file is still downloading opens that page, not the landing again", async ({}, info) => {
  test.skip(info.project.name !== "desktop", "one browser is enough");
  const { webkit } = await import("playwright");
  const browser = await webkit.launch({ executablePath: process.env.PW_WEBKIT ?? "/opt/pw-browsers/webkit-2359/pw_run.sh" }).catch(() => null);
  test.skip(!browser, "no WebKit on this machine");
  try {
    const page = await browser!.newPage({ baseURL: info.project.use.baseURL, viewport: { width: 1440, height: 900 } });
    // the install helper's code (asked ~4 s after load) never answers, as on a slow link; the next page takes 1.5 s to answer
    await page.route(/\/assets\/pwa-[^/]+\.js$/, () => undefined);
    let served = 0;
    await page.route((u) => u.pathname === "/themes", async (r) => {
      served += 1;
      await new Promise((ok) => setTimeout(ok, 1500));
      await r.fulfill({ status: 200, contentType: "text/html", body: "<!doctype html><title>Themes</title><h1>Themes, the next page</h1>" });
    });
    let homes = 0;
    page.on("request", (q) => { if (q.isNavigationRequest() && new URL(q.url()).pathname === "/") homes += 1; });
    await page.goto("/");
    await expect(page.locator("header").getByRole("link", { name: "Themes", exact: true }).first()).toBeVisible({ timeout: 20_000 });
    await page.waitForFunction(() => performance.getEntriesByType("resource").some((e) => /\/assets\/pwa-/.test(e.name)) || document.querySelector('link[href*="/assets/pwa-"]'), null, { timeout: 15_000 });
    await page.locator("header").getByRole("link", { name: "Themes", exact: true }).first().click();
    await expect(page.getByRole("heading", { name: "Themes, the next page" })).toBeVisible({ timeout: 10_000 });
    await page.waitForTimeout(2500);
    expect(new URL(page.url()).pathname, "still on the page the reader opened").toBe("/themes");
    expect(homes, "the landing was not loaded again").toBe(1);
    expect(served).toBe(1);
  } finally { await browser?.close(); }
});

async function countShifts(page: Page) {
  await page.addInitScript(() => {
    const w = window as unknown as { __moves: number; __shifted: string[] };
    w.__moves = 0; w.__shifted = [];
    new PerformanceObserver((l) => {
      for (const e of l.getEntries() as unknown as { value: number; hadRecentInput: boolean; sources?: { node?: Node; previousRect: DOMRect; currentRect: DOMRect }[] }[]) {
        if (e.hadRecentInput) continue;
        w.__moves += e.value;
        for (const s of e.sources ?? []) w.__shifted.push(`${e.value.toFixed(4)} ${(s.node as Element | undefined)?.className ?? s.node?.nodeName ?? "?"} ${Math.round(s.previousRect.y)}->${Math.round(s.currentRect.y)}`);
      }
    }).observe({ type: "layout-shift", buffered: true });
  });
}
const shifts = (page: Page) => page.evaluate(() => { const w = window as unknown as { __moves: number; __shifted: string[] }; return { __moves: w.__moves, __shifted: w.__shifted }; });

// LIVE21B-008 (Medium): a Free account's /money/net-worth moved everything under the lede 33 px (CLS 0.116) when the "Prices as of" pill and the
// "Add an entry" row came with the totals at 4.9-5.5 s. The row is drawn with the first frame now; the totals are held back 2.5 s here.
test("net worth on Free: the button's row is there from the first frame, and nothing moves when the totals come", async ({ page, request }, info) => {
  test.skip(info.project.name !== "desktop", "measured at 1440 as live");
  const token = "site85-12", h = { Authorization: `Bearer ${token}` };
  const file = new URL("../../backend/tests/fixtures/holdings/zerodha_console_holdings.xlsx", import.meta.url);
  const r = await request.post(`${API}/holdings/import`, { headers: h, data: { filename: "zerodha_console_holdings.xlsx", data: readFileSync(file).toString("base64") } });
  expect(r.ok() || r.status() === 409).toBeTruthy();
  await signedIn(page, token);
  await countShifts(page);
  await page.route(/\/money\/net-worth(\?|$)/, async (q) => { await new Promise((ok) => setTimeout(ok, 2500)); await q.fallback(); });
  await page.goto("/money/net-worth");
  await expect(page.getByRole("heading", { level: 1, name: "Net worth" })).toBeVisible({ timeout: 30_000 });
  // while the totals are still being added up: the row is there, and the placeholder card sits where the totals card will
  await expect(page.getByText("Adding up your net worth")).toBeVisible();
  const first = await page.evaluate(() => {
    const card = [...document.querySelectorAll(".k-card")].find((e) => /Adding up your net worth/.test(e.textContent || ""));
    const add = [...document.querySelectorAll(".calm-head button")].some((b) => /Add an entry/.test(b.textContent || ""));
    return { add, top: card ? Math.round(card.getBoundingClientRect().top + scrollY) : null };
  });
  expect(first.add, "the Add an entry row with the first frame").toBe(true);
  // (changed on purpose, Release 241, the owner's calm rule: the picture stands where the totals card stood, and takes its placeholder's place)
  // (changed again, 30 Dec 2026, Net worth as approved: the sum is the first card)
  await expect(page.getByTestId("nw-net")).toBeVisible({ timeout: 15_000 });
  const after = await page.locator(".k-card").filter({ hasText: "Where you stand" }).first().evaluate((e) => Math.round(e.getBoundingClientRect().top + scrollY));
  expect(Math.abs(after - (first.top ?? -99)), `the totals card at ${after} px, its placeholder at ${first.top} px`).toBeLessThanOrEqual(1);

  await expect(page.getByText(/Prices as of/)).toBeVisible();
  await page.waitForTimeout(1500);
  const s = await shifts(page);
  expect(s.__moves, `nothing moved when the totals came: ${s.__shifted.join("; ")}`).toBeLessThan(0.01);
});
