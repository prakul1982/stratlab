import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { openRow } from "./calm-kit";

// VR-5 (28 Oct 2026): what a harsh phone-first visual review found, checked on the drawn pages. Each test sets its own width (390 or 360),
// so it is the same on the desktop and phone projects.
const session = (token: string, id: string, email: string) => ({ access_token: token, token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id, aud: "authenticated", email, role: "authenticated", app_metadata: {}, user_metadata: {} } });
const ADMIN = session("admin-token", "u-admin", "owner@example.com");

async function open(page: Page, path: string, s: object | null, width: number, extra?: (p: Page) => Promise<void>) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.setViewportSize({ width, height: 800 });
  await page.route("**/*", (r) => { const h = new URL(r.request().url()).hostname; return h === "127.0.0.1" || h === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
  if (extra) await extra(page);
  await page.addInitScript((x) => { if (x) localStorage.setItem("sb-demo-auth-token", JSON.stringify(x)); localStorage.setItem("stratlab.tour.v1", "1"); }, s);
  await page.goto(path);
  return errors;
}
const noSideways = async (page: Page) => {
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
};

test("VR5-006: Holdings' four totals are one table on a phone, and the breadth card's three go 2 + 1, not one under another", async ({ page }) => {
  await open(page, "/holdings", ADMIN, 390);
  // TABLE-SWEEP (owner, 29 Oct): the four totals are rows of one table now (they were four tiles, two across on a phone)
  await openRow(page, "h-summary");               // (changed on purpose, Release 246: a page's tables start closed under its picture)
  const totals = page.locator("#h-summary").getByRole("table", { name: "Where your stocks stand" });
  await expect(totals).toBeVisible({ timeout: 30_000 });
  await expect(totals.locator("tbody tr")).toHaveCount(4);
  await noSideways(page);
  await page.goto("/invest?open=breadth");          // (changed on purpose, Release 241, owner: a page's tables start closed; the address opens the ones read here)
  const card = page.getByTestId("breadth-card");
  await expect(card).toBeVisible({ timeout: 30_000 });
  // TABLE-SWEEP: the three figures are rows of one table (they were tiles, two rows of them on a phone)
  await expect(card.getByRole("table").locator("tbody tr")).toHaveCount(3);
  // each figure whole and on one line, at the smallest phone too
  await page.setViewportSize({ width: 360, height: 780 });
  // LIVE4-008: each row has the newest count and the close before it, each in its own dated column (two figures a row)
  const figs = card.getByRole("table").locator("tbody td.k-num");
  await expect(figs).toHaveCount(6);
  const cut = await figs.evaluateAll((els) => els.map((e) => [...e.childNodes].some((n) => n.nodeType === 3) ? (() => { const r = document.createRange(); r.selectNodeContents(e); return r.getClientRects().length; })() : 1));
  expect(Math.max(...cut), "a figure wraps").toBeLessThan(2);
  await noSideways(page);
});

test("VR5-001 and VR5-002: the Invest home's eyebrow is not its title again, and the live breadth line has no second Live pill", async ({ page }) => {
  await open(page, "/invest?open=breadth", ADMIN, 390);
  await expect(page.getByRole("heading", { level: 1, name: "Invest home" })).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".k-eyebrow", { hasText: /^Invest · companies and markets$/i })).toBeVisible();
  const card = page.getByTestId("breadth-card");
  await expect(card).toBeVisible({ timeout: 30_000 });
  await expect(card.locator(".k-badge.live")).toHaveCount(0);
});

test("VR5-003: at 360px the signed-out library's header has the logo whole beside the Menu and a one-line button, and nothing scrolls sideways", async ({ page }) => {
  await open(page, "/library", null, 360);
  const btn = page.locator(".pub-nav").getByRole("button", { name: "Continue with Google" });
  await expect(btn).toBeVisible({ timeout: 30_000 });
  await expect(btn).toHaveText(/Sign in/);
  const [logo, menu, b] = await Promise.all([page.locator(".pub-nav > a").first().boundingBox(), page.locator(".pub-nav summary").boundingBox(), btn.boundingBox()]);
  expect(logo!.x + logo!.width, "the logo ends before the Menu starts").toBeLessThanOrEqual(menu!.x);
  expect(menu!.x + menu!.width).toBeLessThanOrEqual(b!.x);
  expect(b!.height, "one line").toBeLessThan(50);
  await page.locator("details.pub-menu summary").click();
  await noSideways(page);
});

test("VR5-007: a research post's six-column tables are cards on a phone, and none runs past the screen", async ({ page }) => {
  await open(page, "/blog/classic-strategies-ten-markets-after-costs", null, 360);
  // (VR6-008: the post's first card table is now "The four checks"; the rule sets' tables are the ones with a Trades column)
  // (VR7-002: on a phone each market's tables are folded: the first market is opened, as e2e/blog.spec.ts opens it)
  await page.locator("details.mk").first().evaluate((e) => { (e as HTMLDetailsElement).open = true; });
  const table = page.locator('.btbl.wide:has(td[data-l="Trades"])').first();
  await expect(table).toBeVisible({ timeout: 30_000 });
  const clipped = await page.locator(".btbl").evaluateAll((els) => els.filter((e) => e.scrollWidth > e.clientWidth + 1).length);
  expect(clipped, "tables wider than their box").toBe(0);
  await expect(table.locator("tbody tr").first().locator("td").nth(0)).toBeVisible();
  const first = await table.locator("tbody tr").first().locator("td").nth(3).evaluate((e) => getComputedStyle(e, "::before").content);
  expect(first).toContain("Trades");
  await noSideways(page);
});

test("VR5-004: a long chip or badge wraps at 360px instead of pushing the page sideways (the US filings page's 8-K item names)", async ({ page }) => {
  await open(page, "/research/filings?region=US&view=all", ADMIN, 360);
  await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(1500);
  await noSideways(page);
});

test("VR5-011: the Free column's trial note in the plan table stays two lines at 390px", async ({ page }) => {
  await open(page, "/plans", ADMIN, 390);
  // (R11: the comparison tables are open under the cards; updated on purpose (nav3): the row is in the full comparison, one fold below
  // the 12 rows at a glance)
  await page.locator("#compare summary", { hasText: "The full comparison, row by row" }).click();
  const row = page.getByRole("row", { name: /Paper trading sessions at a time/ });
  await expect(row).toContainText("1 (5-market-day trial)", { timeout: 30_000 });
  const h = await row.locator(".k-sub-line").first().evaluate((e) => e.getBoundingClientRect().height);
  expect(h, "the note's height (two lines of 13px is about 36)").toBeLessThan(50);
  await noSideways(page);
});

test("VR5-013: the cookie question takes under a quarter of a 360x800 phone screen, its two answers one width", async ({ page }) => {
  await open(page, "/", null, 360, async (p) => {
    await p.route(/connect\.facebook\.net|clarity\.ms/, (r) => r.fulfill({ status: 200, contentType: "text/javascript", body: "" }));
    await p.route(/\/config\.js(\?|$)/, async (r) => { const real = await (await r.fetch()).text(); await r.fulfill({ status: 200, contentType: "text/javascript", body: `${real}\nObject.assign(window.STRATLAB_CONFIG, {CLARITY_PROJECT_ID:"abc123"});\n` }); });
  });
  const ask = page.getByTestId("consent");
  await expect(ask).toBeVisible({ timeout: 30_000 });
  const box = await ask.boundingBox();
  expect(box!.height, "the question's height").toBeLessThan(200);
  // (updated on purpose, R75: the card's own "Not now" close button is not one of the two answers)
  const w = await ask.locator(".consent-btns").getByRole("button").evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().width)));
  expect(new Set(w).size, `answer widths ${w}`).toBe(1);
});

test("VR5-014: Net worth's 'Add an entry' kinds are short rows on a phone (the picture beside the words), not 120px cards one under another", async ({ page }) => {
  await open(page, "/money/net-worth", ADMIN, 360);
  await page.getByRole("button", { name: /Add an entry/ }).first().click();
  const tiles = page.getByRole("dialog").locator(".k-tile");
  await expect(tiles.first()).toBeVisible({ timeout: 30_000 });
  const hs = await tiles.evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().height)));
  expect(Math.max(...hs), `tile heights ${hs}`).toBeLessThan(80);
  const dlg = await page.getByRole("dialog").evaluate((e) => e.scrollHeight);
  expect(dlg, "the dialog's whole height").toBeLessThan(1300);
});

// VR5-owner-1 (the owner's choice for VR4-016): the Invest home's watchlist shows its first six stocks and "See all" for the rest
// The two watchlist tests set the watchlist of a Pro user of the fake database, one per project: on the owner's own list the desktop and
// phone runs (two workers at once) set it under each other, so the phone one saw the other's three stocks, not its eight.
async function watcher(request: APIRequestContext, phone: boolean, API: string) {
  const n = phone ? 89 : 83;
  const head = { Authorization: `Bearer load-${n}` };
  await request.put(`${API}/me/prefs`, { headers: head, data: { focus: "both", level: "some", space: "all" } });
  return { head, who: session(`load-${n}`, `u-load-${n}`, `load${n}@example.com`) };
}

test("VR5-owner-1: the Invest home's watchlist card shows every stock of a longer list (scrolling inside the card), with See all to the full watchlist, and ends near its neighbour column", async ({ page, request }, info) => {
  const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
  const { head, who } = await watcher(request, info.project.name === "phone", API);
  const before = await (await request.get(`${API}/research/watchlist`, { headers: head })).json();
  const eight = ["RELIANCE", "TCS", "INFY", "HDFCBANK", "ITC", "SBIN", "WIPRO", "AXISBANK"].map((symbol) => ({ region: "IN", symbol }));
  try {
    await request.put(`${API}/research/watchlist`, { headers: head, data: { items: eight } });
    await open(page, "/invest?open=watch,results", who, info.project.name === "phone" ? 390 : 1440);
    const card = page.locator(".k-card", { has: page.getByRole("heading", { name: "Your watchlist" }) });
    // LIVE3-015: the six are rows of a table now (they were tiles)
    const rows = card.getByRole("table", { name: "Your watchlist" }).locator("tbody tr");
    await expect(rows.first()).toBeVisible({ timeout: 30_000 });
    await expect(rows).toHaveCount(8);                                 // (changed on purpose, site86 SCROLL, owner 21 Nov: every stock is in the card, which scrolls past six; it was the first six)
    // (changed on purpose, site87, owner: every stock is already in the card, so no "See all"; the card ends level with the column beside it)
    await expect(card.getByTestId("watch-see-all")).toHaveCount(0);
    await expect(card.getByText(/^India$/i)).toHaveCount(0);           // the market is the toggle above, not a label again over the stocks
    // (changed on purpose, Release 241, owner: the card opens in its own row, over the page's whole width, with nothing beside it to end level with; it was level with Results today)
    if (info.project.name !== "phone") {
      const [w, r] = [await page.locator("li#watch .behind-body").boundingBox(), await page.locator("li#results .behind-body").boundingBox()];
      expect(Math.abs(w!.width - r!.width)).toBeLessThanOrEqual(2);
      expect(r!.y).toBeGreaterThanOrEqual(w!.y + w!.height);
    }
    await card.getByRole("link", { name: "At a glance →" }).click();
    await expect(page).toHaveURL(/\/research\/investor/);
  } finally {
    await request.put(`${API}/research/watchlist`, { headers: head, data: { items: before.items ?? [] } });
  }
});

test("VR5-owner-1: a list of six or fewer has no See all", async ({ page, request }, info) => {
  const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
  const { head, who } = await watcher(request, info.project.name === "phone", API);
  const before = await (await request.get(`${API}/research/watchlist`, { headers: head })).json();
  try {
    await request.put(`${API}/research/watchlist`, { headers: head, data: { items: ["RELIANCE", "TCS", "INFY"].map((symbol) => ({ region: "IN", symbol })) } });
    await open(page, "/invest?open=watch,results", who, 390);
    await expect(page.getByRole("table", { name: "Your watchlist" }).locator("tbody tr")).toHaveCount(3, { timeout: 30_000 });
    await expect(page.getByTestId("watch-see-all")).toHaveCount(0);
  } finally {
    await request.put(`${API}/research/watchlist`, { headers: head, data: { items: before.items ?? [] } });
  }
});

// Owner (18 Nov, "what ui is this"): on a laptop Holdings' four totals are one row across the card (each amount under its heading,
// its change under it), not a half-width table of four rows with an empty half beside it
test("Holdings' totals on a laptop are one row across the card, nothing empty beside them", async ({ page }) => {
  await open(page, "/holdings", ADMIN, 1280);
  await openRow(page, "h-summary");               // (changed on purpose, Release 246: a page's tables start closed under its picture)
  const totals = page.locator("#h-summary").getByRole("table", { name: "Where your stocks stand" });
  await expect(totals).toBeVisible({ timeout: 30_000 });
  await expect(totals.locator("tbody tr")).toHaveCount(1);
  await expect(totals.locator("thead th")).toHaveText([/Current value/, /Invested/, /Unrealised P&L/, /Today|Last session|session/i]);
  const [t, c] = await Promise.all([totals.boundingBox(), page.locator("#h-summary").boundingBox()]);
  expect(t!.width / c!.width, "the totals fill the card's width").toBeGreaterThan(0.85);
  // owner: each total, its heading and its change centred in its column
  const off = await totals.evaluate((tb) => [...tb.querySelectorAll("tbody td")].map((td, i) => {
    const th = tb.querySelectorAll("thead th")[i] as HTMLElement; const c = (e: Element) => { const r = e.getBoundingClientRect(); return r.left + r.width / 2; };
    const v = td.querySelector(".h-total")!; const head = document.createRange(); head.selectNodeContents(th);
    return Math.max(Math.abs(c(v) - c(td)), Math.abs(c(head) - c(th)));
  }));
  expect(Math.max(...off), "a total or its heading off its column's centre").toBeLessThan(3);
  await page.locator("#h-summary").screenshot({ path: "test-results/holdings-totals.png" });
});
