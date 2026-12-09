import { expect, test, type Page } from "@playwright/test";
import { gunzipSync } from "node:zlib";

// perf159 (owner, 9 Dec): the tax landing says how long a visitor stayed and how far down they read, as they leave, so the ad's
// short visits can be told apart from a slow page. One event, sent by the browser's beacon when the page is hidden.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const HEADLINE = "Advance tax due 15 December: see what your share sales owe";

async function open(page: Page, path: string, config: string) {
  await page.route("**/config.js", (r) => r.fulfill({ contentType: "application/javascript", body: config }));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" || host === "demo.supabase.co" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(HEADLINE, { timeout: 30_000 });
}

test("leaving the tax page sends tax_landing_leave once, with seconds on the page, how far down and whether the estimate was tried", async ({ browser }) => {
  const ctx = await browser.newContext();
  const page = await ctx.newPage();
  await page.addInitScript(() => {
    Object.defineProperty(Navigator.prototype, "webdriver", { get: () => false });
    Object.defineProperty(Navigator.prototype, "userAgentData", { get: () => undefined });
    Object.defineProperty(Navigator.prototype, "userAgent", { get: () => "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0 Safari/537.36" });
    // the browser's beacon, recorded as it is handed over (a test browser may not show a beacon as a request)
    const w = window as unknown as { __beacons: string[] };
    w.__beacons = [];
    const send = navigator.sendBeacon.bind(navigator);
    navigator.sendBeacon = (url: string | URL, data?: BodyInit | null) => {
      if (typeof data === "string") w.__beacons.push(data);
      else if (data instanceof Blob) void data.text().then((t) => w.__beacons.push(t));
      return send(url, data);
    };
    // ...and a request kept alive past the page's end (its body is not shown on the request either)
    const go = window.fetch.bind(window);
    window.fetch = (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.keepalive && typeof init.body === "string") w.__beacons.push(init.body);
      return go(input, init);
    };
  });
  const said: string[] = [];
  ctx.on("request", (r) => {
    if (!/posthog/i.test(r.url())) return;
    const buf = r.postDataBuffer();
    if (buf) { try { said.push(gunzipSync(buf).toString("utf8")); } catch { said.push(buf.toString("utf8")); } }
  });
  await page.route("https://demo.supabase.co/**", (r) => r.fulfill({ status: 204, body: "" }));
  await open(page, "/tax/advance-tax?utm_source=facebook&utm_campaign=adv-tax-dec",
    `window.STRATLAB_CONFIG = {API_BASE:"${API}",SUPABASE_URL:"https://demo.supabase.co",SUPABASE_ANON_KEY:"demo",POSTHOG_KEY:"phc_test"};`);
  await expect.poll(() => said.join("\n"), { timeout: 20_000 }).toContain("tax_landing_view");
  expect(said.join("\n")).not.toContain("tax_landing_leave");
  await page.mouse.wheel(0, 1200);
  await page.waitForTimeout(1200);
  const hide = () => page.evaluate(() => {
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "hidden" });
    document.dispatchEvent(new Event("visibilitychange"));
    window.dispatchEvent(new Event("pagehide"));
  });
  await hide();
  // a beacon's body is base64 (PostHog's beacon form, "data=<base64>"), read back here as the JSON it carries
  const plain = (t: string) => {
    if (t.includes("{")) return t;
    try { return Buffer.from(decodeURIComponent(t.replace(/^data=/, "")), "base64").toString("utf8"); } catch { return t; }
  };
  const sent = async () => [...said, ...(await page.evaluate(() => (window as unknown as { __beacons: string[] }).__beacons)).map(plain)];
  await expect.poll(async () => (await sent()).join("\n"), { timeout: 10_000 }).toContain("tax_landing_leave");
  const leave = (await sent()).find((s) => s.includes("tax_landing_leave"))!;
  const body = JSON.parse(leave.slice(Math.min(...["{", "["].map((c) => leave.indexOf(c)).filter((i) => i >= 0))));
  const props = [body, ...(Array.isArray(body) ? body : body.batch ?? [])].find((e) => e?.event === "tax_landing_leave")?.properties;
  expect(props.secs).toBeGreaterThanOrEqual(1);
  expect(props.scroll_pct).toBeGreaterThan(0);
  expect(props.tried).toBe(false);
  expect(props.campaign).toBe("adv-tax-dec");
  await hide();
  await page.waitForTimeout(800);
  expect((await sent()).filter((s) => s.includes("tax_landing_leave"))).toHaveLength(1);
  await ctx.close();
});
