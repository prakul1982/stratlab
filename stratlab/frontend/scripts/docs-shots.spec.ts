import { expect, test, type Browser, type Page } from "@playwright/test";
import { resolve } from "node:path";

// The README's pictures, light and dark, 1280px wide: the landing page, My space, the Trade, Invest and Money homes, a verdict, the options
// builder, a company page, the heatmap, a theme, a person's holdings and their net worth. Run with scripts/docs-shots.config.ts (see there); the
// files land in docs/screenshots. The fake world's data is synthetic, so nothing here is real market data or a real person's money.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const OUT = resolve(process.env.DOCS_SHOTS_DIR ?? "../../docs/screenshots");
const WHO = "load-2", THEMES = ["light", "dark"] as const;
type Theme = (typeof THEMES)[number];
const headers = { Authorization: `Bearer ${WHO}` };
const session = { access_token: WHO, token_type: "bearer", expires_in: 86400, expires_at: 4102444800, refresh_token: "r",
  user: { id: `u-${WHO}`, aud: "authenticated", email: "reader@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };
const WHAT = "Refines oil and makes petrochemicals, and runs India's largest mobile network and retail chain";
let notebook = "";

/** A browser window at 1280px in one theme, signed in (or signed out). */
async function open(browser: Browser, theme: Theme, signedIn: boolean, height: number) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height }, colorScheme: theme, reducedMotion: "reduce", timezoneId: "Asia/Kolkata", locale: "en-IN" });
  await ctx.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await ctx.clock.install({ time: new Date("2026-10-28T11:00:00+05:30") });     // the fake world's own day
  // the fake world reads no encyclopedia, so its company has no line on what it does: the one its page has on the real site stands here
  await ctx.route(/\/research\/company\/IN\/RELIANCE|\/research\/company\?.*RELIANCE|\/research\/IN\/RELIANCE/, async (r) => {
    if (r.request().resourceType() === "document" || !r.request().url().startsWith(API)) return r.fallback();
    const got = await r.fetch(), body = await got.json().catch(() => null);
    return body && typeof body === "object" && body.symbol === "RELIANCE" ? r.fulfill({ response: got, json: { ...body, what: body.what || WHAT } }) : r.fulfill({ response: got });
  });
  await ctx.addInitScript(([s, on, look]) => {
    if (on) localStorage.setItem("sb-demo-auth-token", JSON.stringify(s));
    localStorage.setItem("stratlab.tour.v1", "1");
    localStorage.setItem("stratlab-theme", look as string);
  }, [session, signedIn, theme] as const);
  return { ctx, page: await ctx.newPage() };
}

/** Wait until the page has stopped loading: no grey lines, no spinners, fonts in, and what comes in on scrolling is in. */
async function settle(page: Page) {
  await page.waitForLoadState("networkidle", { timeout: 15_000 }).catch(() => undefined);
  await expect(page.locator(".spinner, main .k-skel")).toHaveCount(0, { timeout: 30_000 });
  await page.evaluate(async () => {
    await document.fonts.ready;
    for (let y = 0; y < Math.min(document.body.scrollHeight, 3000); y += 600) { scrollTo(0, y); await new Promise((r) => setTimeout(r, 120)); }
    scrollTo(0, 0);
  });
  await page.waitForTimeout(600);
}

/** A moving-average cross, the same rules the browser tests use. */
const cross = (name: string, fast: number, slow: number) => ({ name, tf: "1d", entry: [{ l: { t: "ema", p: fast }, op: "xa", r: { t: "ema", p: slow } }],
  exit: [{ l: { t: "ema", p: fast }, op: "xb", r: { t: "ema", p: slow } }], risk: { capital: 10000, riskPct: 2, sl: 4, tgt: 0, brokerage: 0, slippage: 0.05 } });

test.beforeAll(async ({ request }) => {
  const send = async (method: "post" | "put", path: string, data: object) => {
    const r = await request[method](API + path, { headers, data });
    expect(r.ok(), `${path}: ${await r.text()}`).toBeTruthy();
    return r.json().catch(() => null);
  };
  await send("put", "/me/prefs", { level: "some", focus: "both", space: "all" });
  await send("put", "/research/watchlist", { items: ["RELIANCE", "TCS", "INFY", "HDFCBANK", "ICICIBANK", "LT"].map((symbol) => ({ region: "IN", symbol })) });
  const held = [["RELIANCE", 30, 1200], ["TCS", 12, 3100], ["INFY", 20, 1420], ["HDFCBANK", 40, 870], ["ITC", 80, 402], ["SBIN", 25, 790], ["TATASTEEL", 150, 158], ["NESTLEIND", 5, 2300]];
  await send("post", "/holdings/import", { filename: "holdings.csv", mode: "replace", data: Buffer.from("symbol,quantity,average price\n" + held.map((h) => h.join(",")).join("\n")).toString("base64") });
  for (const item of [{ kind: "cash", name: "Savings account", value: 400000 }, { kind: "epf", name: "EPF", balance: 900000, monthly: 14400, as_of: "2026-10-01" },
    { kind: "fd", name: "Bank deposit", principal: 300000, rate: 7, compounding: "quarterly", start: "2026-01-01", maturity: "2027-12-01" },
    { kind: "gold", name: "Gold", grams: 40, purity: 22 }, { kind: "loan", name: "Home loan", loan_type: "home", lender: "Example Bank", principal: 1500000, rate: 8.5, tenure_months: 180, start: "2024-04-01" }])
    await send("post", "/money/net-worth/items", item);
  for (const [name, inst, fast, slow] of [["Trend follower on Bitcoin", "CRYPTO:BTC-USD", 10, 30], ["EMA 20/50 on Ethereum", "CRYPTO:ETH-USD", 20, 50]] as const) {
    const nb = await send("post", "/notebooks", { name, question: "Does the cross hold up after costs?", strategy: cross(name, fast, slow), instrument: inst });
    await send("post", `/notebooks/${nb.id}/experiments`, { days: 1500 });
    notebook = nb.id;
  }
  await send("post", "/live/sessions", { strategy: cross("Trend follower on Bitcoin", 10, 30), instrument: "CRYPTO:BTC-USD" });
});

/** Every picture of a signed-in page: its file, its address, and words that are there once it is drawn. */
const PAGES: [file: string, path: () => string, ready: RegExp, height?: number][] = [
  ["my-space", () => "/mine", /watchlist/i],
  ["trade-home", () => "/trade", /paper trading/i],
  ["verdict", () => `/n/${notebook}/e/1`, /unseen data/i, 1000],
  ["options-builder", () => "/options", /expiry/i, 1000],
  ["invest-home", () => "/invest", /watchlist/i],
  ["company", () => "/research/IN/RELIANCE", /market value/i, 1100],
  ["heatmap", () => "/invest/heatmap", /change over/i, 1100],
  ["theme", () => "/research/themes?region=IN&q=India%20steel%20and%20mining", /companies/i, 1100],
  ["money-home", () => "/money", /net worth/i],
  ["holdings", () => "/holdings", /money put in/i, 1100],
  ["net-worth", () => "/money/net-worth", /what you own|own/i, 1000],
];

for (const theme of THEMES) {
  test(`landing, ${theme}`, async ({ browser }) => {
    const { ctx, page } = await open(browser, theme, false, 800);
    await page.goto("/");
    await expect(page.locator(".lp:not([data-boot])").getByRole("heading", { level: 1 })).toBeVisible({ timeout: 30_000 });
    await settle(page);
    await page.screenshot({ path: `${OUT}/landing-${theme}.png` });
    await ctx.close();
  });
  for (const [file, path, ready, height = 900] of PAGES)
    test(`${file}, ${theme}`, async ({ browser }) => {
      const { ctx, page } = await open(browser, theme, true, height);
      await page.goto(path());
      await expect(page.locator("main").getByText(ready).first()).toBeVisible({ timeout: 45_000 });
      await settle(page);
      await page.screenshot({ path: `${OUT}/${file}-${theme}.png` });
      await ctx.close();
    });
}
